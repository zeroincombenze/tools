# -*- coding: utf-8 -*-
# Copyright 2026 Zeroincombenze srls <https://www.zeroincombenze.it>
# License LGPL-3.0-or-later (https://www.gnu.org/licenses/lgpl).
"""Evolve REST API: Cerca, Salva, Recupera.

Every call is a POST with a JSON body; the reply has EsitoChiamata = 0 (ok),
1 (error) or 2 (authentication error).

The reply is typed as the original Evolve (ASP.NET Web API) does:
- non ASCII chars as raw UTF-8, compact separators, no trailing newline;
- keys in Evolve order, not sorted;
- EsitoChiamata = 1 comes with HTTP 500 and Content-Type without charset,
  plus ErrorStack and ErrorInnerExceptions.
"""

import hashlib
import json
import logging
import re
from base64 import b64decode
from datetime import datetime
from decimal import Decimal

import binascii
from flask import Blueprint, Response, abort, current_app, request

from .. import workflow
from ..auth import AuthError, check_authorization
from ..models import Call, Client, Document, session_scope
from ..models.document import new_uid
from ..xmlinfo import normalize_date, parse_invoice

_logger = logging.getLogger(__name__)

evolve_blueprint = Blueprint("evolve", __name__)

ESITO_OK = 0
ESITO_ERROR = 1
ESITO_AUTH = 2

DATE_FIELDS = ("DataFattura", "DataCaricamento", "DataRicezione", "DataDownload")
FILTER_FIELDS = (
    "Uid",
    "NumeroFattura",
    "DataFattura",
    "TipoDocumento",
    "NomeFile",
    "DataCaricamento",
    "StatoInvioSdi",
    "StatoFattura",
    "IdentificativoSdi",
    "DataRicezione",
    "DataDownload",
    "Note",
    "Mittente",
    "MittentePartitaIva",
    "Destinatario",
    "DestinatarioPartitaIva",
    "CodiceUfficio",
    "Imponibile",
    "Valuta",
)
CRITERI = ("=", "<>", "!=", ">", ">=", "<", "<=", "like", "contiene")
# "nullo" is used by Odoo 10 (not yet seen on real Evolve)
CRITERI += ("nullo",)
CT_OK = "application/json; charset=utf-8"
CT_ERROR = "application/json"
# Real Evolve replies with a .NET stack trace: simulated one line stack
ERROR_STACK = (
    "   in Evolve.CertDoc.WebApi.API.v1Controller.%s(Richiesta%s param)"
    " in C:\\Git\\CertDoc.WebApi\\Evolve.CertDoc.WebApi\\API\\v1Controller.cs"
)


DECIMAL_MARK = "\x00D:"
DECIMAL_RE = re.compile(r'"\\u0000D:(-?\d+(?:\.\d+)?)"')


def _decimal(value):
    if isinstance(value, Decimal):
        # Amounts are numbers with fixed decimals (47.90): marked, fixed below
        return DECIMAL_MARK + str(value)
    raise TypeError("%r is not JSON serializable" % value)


def evolve_response(data, status=200, content_type=CT_OK):
    """JSON reply typed as the original Evolve"""
    body = json.dumps(data, ensure_ascii=False, separators=(",", ":"), default=_decimal)
    body = DECIMAL_RE.sub(r"\1", body)
    return Response(body.encode("utf-8"), status=status, content_type=content_type)


def error_response(action, esito, message):
    data = {"EsitoChiamata": esito, "ErrorMessage": message}
    if esito == ESITO_AUTH:
        # Authentication error format not yet observed on real Evolve
        return evolve_response(data, content_type=CT_ERROR)
    data["ErrorStack"] = ERROR_STACK % (action, action)
    data["ErrorInnerExceptions"] = ""
    return evolve_response(data, status=500, content_type=CT_ERROR)


def decode_base64(value):
    """Decode base64 ignoring whitespace: Odoo 10 (python 2) splits it in lines"""
    if not isinstance(value, str):
        raise ValueError("base64 value must be a string")
    return b64decode(re.sub(r"\s+", "", value), validate=True)


class EvolveError(Exception):
    def __init__(self, message, esito=ESITO_ERROR):
        super(EvolveError, self).__init__(message)
        self.message = message
        self.esito = esito


def _authenticate(db, config):
    client_id = request.headers.get("From", "")
    client = db.query(Client).filter(Client.client_id == client_id).first()
    if not config["AUTH_CHECK"]:
        return client or db.query(Client).first()
    if not client:
        raise EvolveError("Client ID '%s' non registrato" % client_id, ESITO_AUTH)
    try:
        check_authorization(
            request.headers.get("Authorization", ""),
            client.client_key,
            config["AUTH_TOLERANCE"],
        )
    except AuthError as e:
        raise EvolveError("Autenticazione fallita: %s" % e, ESITO_AUTH)
    return client


def _ids(data):
    """IdAzienda and IdArchivio, either in Documento or at top level"""
    container = (
        data.get("Documento") if isinstance(data.get("Documento"), dict) else data
    )
    return container.get("IdAzienda"), container.get("IdArchivio")


def _campi(documento):
    res = {}
    for campo in documento.get("CampiDinamici") or []:
        if isinstance(campo, dict) and campo.get("Nome"):
            res[campo["Nome"]] = campo.get("Valore")
    return res


def _check_filtro(filtro, archive, config):
    name = filtro.get("NomeCampo")
    # Real Evolve: DataCaricamento is not a filter of the out archive
    if name not in FILTER_FIELDS or (
        name == "DataCaricamento" and archive == config["ARCHIVE_OUT"]
    ):
        raise EvolveError(
            "Filtro di ricerca [%s] non abilitato o assente nel archivio." % name
        )
    criterio = (filtro.get("Criterio") or "=").strip()
    if criterio.lower().startswith("non "):
        # Real Evolve: "non nullo" ends in the SQL statement too
        raise EvolveError(
            "Specificata espressione di tipo non booleano in un contesto in cui è"
            " prevista una condizione, in prossimità di '%s'." % criterio.split()[0]
        )
    if criterio.lower() not in CRITERI:
        # Real Evolve puts the criterio into a SQL statement
        raise EvolveError("Sintassi non corretta in prossimità di '%s'." % criterio[:1])


def _match(values, filtro):
    name = filtro.get("NomeCampo")
    criterio = (filtro.get("Criterio") or "=").strip().lower()
    value = values.get(name)
    expected = filtro.get("FromValue")
    if name in DATE_FIELDS:
        expected = normalize_date(expected)
    if criterio == "nullo":
        return value is None
    if value is None:
        return False
    value, expected = str(value), str(expected)
    if criterio == "=":
        return value == expected
    if criterio in ("<>", "!="):
        return value != expected
    if criterio == ">":
        return value > expected
    if criterio == ">=":
        return value >= expected
    if criterio == "<":
        return value < expected
    if criterio == "<=":
        return value <= expected
    if criterio in ("like", "contiene"):
        return expected.lower().strip("%") in value.lower()
    raise EvolveError("Criterio '%s' non supportato" % filtro.get("Criterio"))


def do_cerca(db, config, client, data, archive):
    filtri = data.get("Filtri") or []
    if not isinstance(filtri, list):
        raise EvolveError("Filtri deve essere una lista")
    for filtro in filtri:
        if not isinstance(filtro, dict):
            raise EvolveError("Filtri deve essere una lista di filtri")
        _check_filtro(filtro, archive, config)
    docs = (
        db.query(Document)
        .filter(Document.archive == archive, Document.company_id == client.company_id)
        .order_by(Document.loaded_at, Document.id)
        .all()
    )
    inbound = archive == config["ARCHIVE_IN"]
    sent = archive == config["ARCHIVE_SENT"]
    out = archive == config["ARCHIVE_OUT"]
    res = []
    for doc in docs:
        campi = doc.campi_dinamici(inbound=inbound)
        values = {c["Nome"]: c["Valore"] for c in campi}
        if all(_match(values, f) for f in filtri):
            # Real Evolve Cerca on in archive shows only its own fields
            res.append(doc.to_evolve(inbound=inbound, extra=False, sent=sent, out=out))
    return {"Documenti": res}, "%d documenti" % len(res)


def do_salva(db, config, client, data, archive):
    if archive != config["ARCHIVE_SENT"]:
        raise EvolveError("Archivio %s non abilitato al caricamento" % archive)
    documento = data.get("Documento")
    files = data.get("Files")
    if not isinstance(documento, dict):
        raise EvolveError("Documento mancante")
    if not files or not isinstance(files, list):
        raise EvolveError("Nessun file allegato")
    campi = _campi(documento)
    number = campi.get("NumeroFattura")
    if not number:
        raise EvolveError("Campo NumeroFattura obbligatorio")
    file = files[0]
    try:
        content = decode_base64(file.get("Bytes") or "")
    except (binascii.Error, ValueError, TypeError):
        raise EvolveError("Bytes del file non in formato base64")
    if not content:
        raise EvolveError("File vuoto")
    digest = hashlib.sha256(content).hexdigest()
    if file.get("Hash") and file["Hash"].lower() != digest:
        raise EvolveError("Hash del file non corrispondente")
    info = parse_invoice(content, file.get("Nome"))
    doc = Document(
        uid=new_uid(),
        company_id=client.company_id,
        archive=archive,
        number=number,
        date=normalize_date(campi.get("DataFattura") or info["date"]),
        td=info["td"],
        file_name=file.get("Nome") or "%s.xml" % number,
        file_bytes=file.get("Bytes"),
        file_hash=digest,
        file_ext=file.get("Extension"),
        xml_valid=info["valid"],
        **workflow.stage(config)
    )
    db.add(doc)
    db.commit()
    # Salva answer not observed on real Evolve (probe is read only): kept as is
    return {"Documenti": [doc.to_evolve()]}, "Salvato %s" % number


def do_recupera(db, config, client, data, archive):
    documento = data.get("Documento")
    if not isinstance(documento, dict):
        raise EvolveError("Documento mancante")
    inbound = archive == config["ARCHIVE_IN"]
    sent = archive == config["ARCHIVE_SENT"]
    out = archive == config["ARCHIVE_OUT"]
    query = db.query(Document).filter(
        Document.archive == archive, Document.company_id == client.company_id
    )
    doc_id = documento.get("ID")
    uid = _campi(documento).get("Uid")
    if out:
        # Real Evolve: out archive is searched by Uid; without it .NET First()
        # fails, even if ID is given
        if not uid:
            raise EvolveError("La sequenza non contiene elementi corrispondenti")
        key = uid
        query = query.filter(Document.uid == uid)
    elif doc_id:
        key = doc_id
        query = query.filter(Document.id == doc_id)
    elif uid and inbound:
        key = uid
        query = query.filter(Document.uid == uid)
    else:
        # Real Evolve: sent archive is searched by ID only, Uid is ignored
        raise EvolveError("Indicare l'Id documento\r\n")
    doc = query.first()
    if not doc:
        raise EvolveError("Documento %s non trovato nell'archivio %s" % (key, archive))
    if inbound:
        doc.downloaded_at = datetime.now()
        doc.downloaded_by = client.client_id
        db.commit()
    # Real Evolve: Files before Documenti; in archive document is CampiDinamici
    # only, with its own fields (NomeFile, used by Odoo, included)
    return {
        "Files": doc.to_files(inbound=inbound, sent=sent, out=out),
        "Documenti": [
            doc.to_recupera(out=out) if inbound or out else doc.to_evolve(sent=sent)
        ],
    }, "Recuperato %s" % key


ACTIONS = {
    "Cerca": do_cerca,
    "Salva": do_salva,
    "Recupera": do_recupera,
}


def _log(db, action, client_id, archive, esito, message):
    db.add(
        Call(
            action=action,
            client_id=client_id,
            archive=archive if isinstance(archive, int) else None,
            esito=esito,
            message=message,
        )
    )
    db.commit()


@evolve_blueprint.route("/<action>", methods=["POST"])
def evolve_call(action):
    if action not in ACTIONS:
        abort(404)
    config = current_app.config
    client_id = request.headers.get("From", "")
    with session_scope() as db:
        archive = None
        try:
            if config["FAULT"] == "http500":
                _log(db, action, client_id, None, -1, "Errore HTTP 500 simulato")
                abort(500)
            data = request.get_json(force=True, silent=True)
            if not isinstance(data, dict):
                raise EvolveError("Richiesta JSON non valida")
            company_id, archive = _ids(data)
            if config["FAULT"] == "auth":
                raise EvolveError("Autenticazione fallita (simulata)", ESITO_AUTH)
            client = _authenticate(db, config)
            if not client:
                raise EvolveError("Nessun cliente configurato", ESITO_AUTH)
            if config["FAULT"] == "esito1":
                raise EvolveError("Errore generico simulato")
            try:
                company_id = int(company_id)
                archive = int(archive)
            except (TypeError, ValueError):
                raise EvolveError("IdAzienda e IdArchivio obbligatori")
            if company_id != client.company_id:
                raise EvolveError("Azienda %s non abilitata" % company_id, ESITO_AUTH)
            if archive not in (
                config["ARCHIVE_OUT"],
                config["ARCHIVE_IN"],
                config["ARCHIVE_SENT"],
            ):
                raise EvolveError(
                    "Non si dispone del permesso View"
                    " [Az: %s - Ar: %s - ItemType: Archivio]" % (company_id, archive)
                )
            workflow.advance(db, config)
            result, message = ACTIONS[action](db, config, client, data, archive)
        except EvolveError as e:
            _logger.info("Evolve.%s -> %s %s", action, e.esito, e.message)
            _log(db, action, client_id, archive, e.esito, e.message)
            return error_response(action, e.esito, e.message)
        _log(db, action, client_id, archive, ESITO_OK, message)
        result["EsitoChiamata"] = ESITO_OK
        return evolve_response(result)
