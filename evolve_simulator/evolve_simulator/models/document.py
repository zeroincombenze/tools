# -*- coding: utf-8 -*-
# Copyright 2026 Zeroincombenze srls <https://www.zeroincombenze.it>
# License LGPL-3.0-or-later (https://www.gnu.org/licenses/lgpl).
import hashlib
import uuid
import zlib
from base64 import b64decode, b64encode
from datetime import datetime

from sqlalchemy import Boolean, Column, DateTime, Integer, String, Text

from ..xmlinfo import parse_inbound
from .db import Base

DATETIME_FMT = "%Y-%m-%dT%H:%M:%S"
# CampiDinamici of the in archive, in the order of the real Evolve Cerca answer
INBOUND_FIELDS = (
    "Uid",
    "NumeroFattura",
    "DataFattura",
    "Mittente",
    "MittentePartitaIva",
    "Destinatario",
    "DestinatarioPartitaIva",
    "CodiceUfficio",
    "Imponibile",
    "Valuta",
    "UtenteDownload",
    "DataDownload",
    "DataRicezione",
)
# CampiDinamici of the in archive, in the order of the real Evolve Recupera answer
RECUPERA_FIELDS = (
    "Uid",
    "NomeFile",
    "NumeroFattura",
    "DataFattura",
    "Mittente",
    "Destinatario",
    "DestinatarioPartitaIva",
    "CodiceUfficio",
    "Imponibile",
    "Valuta",
)
# CampiDinamici of the sent archive, in the order of the real Evolve Cerca and
# Recupera answers; other simulator fields follow them
SENT_FIELDS = (
    "NumeroFattura",
    "DataFattura",
    "StatoInvioSdi",
    "Note",
    "Uid",
    "DataCaricamento",
)
# CampiDinamici of the out archive, in the order of the real Evolve Cerca answer
OUT_FIELDS = (
    "NumeroFattura",
    "DataFattura",
    "Mittente",
    "Destinatario",
    "DestinatarioPartitaIva",
    "MittentePartitaIva",
    "Imponibile",
    "Iva",
    "Totale",
    "TipoDocumento",
    "Valuta",
    "StatoFattura",
    "Uid",
)
# Sent archive: other fields, when set, needed by Odoo (not yet seen on real Evolve)
# Namespace of the stored file name (Nome2) of the sent archive files
NOME2_NAMESPACE = uuid.UUID("5d0f8f3e-3c3a-4f7e-9a51-2b6f1c0e7d42")
# CampiDinamici of the out archive, in the order of the real Evolve Recupera answer
RECUPERA_OUT_FIELDS = (
    "Uid",
    "NomeFile",
    "NumeroFattura",
    "DataFattura",
    "Mittente",
    "Destinatario",
    "DestinatarioPartitaIva",
    "Imponibile",
    "TipoDocumento",
    "Valuta",
    "StatoFattura",
)
# SdI message files of the out archive Recupera, by StatoFattura
NOTIFICATIONS = {
    "Notifica di scarto": ("NS", "NotificaScarto"),
    "Notifica di mancata consegna": ("MC", "NotificaMancataConsegna"),
    "Ricevuta di consegna": ("RC", "RicevutaConsegna"),
}
NOTIFICATION_XML = """<?xml version="1.0" encoding="UTF-8"?><ns3:%(tag)s \
xmlns:ns3="http://ivaservizi.agenziaentrate.gov.it/docs/xsd/fattura/messaggi/v1.0" \
xmlns:ns2="http://www.w3.org/2000/09/xmldsig#" versione="1.0">
    <IdentificativoSdI>%(sdi_id)s</IdentificativoSdI>
    <NomeFile>%(file_name)s</NomeFile>
    <DataOraRicezione>%(received)s</DataOraRicezione>
    <Descrizione>%(note)s</Descrizione>
    <MessageId>%(message_id)s</MessageId>
</ns3:%(tag)s>"""
# Self invoices: sent by the company, delivered into its own in archive
SELF_INVOICE_TD = ("TD17", "TD18", "TD19")
DELIVERED = "Ricevuta di consegna"
DELIVERY_XML = """<?xml version="1.0" encoding="UTF-8"?><ns3:RicevutaConsegna \
xmlns:ns3="http://ivaservizi.agenziaentrate.gov.it/docs/xsd/fattura/messaggi/v1.0" \
xmlns:ns2="http://www.w3.org/2000/09/xmldsig#" versione="1.0">
    <IdentificativoSdI>%(sdi_id)s</IdentificativoSdI>
    <NomeFile>%(file_name)s</NomeFile>
    <Hash>%(hash)s</Hash>
    <DataOraRicezione>%(received)s</DataOraRicezione>
    <DataOraConsegna>%(delivered)s</DataOraConsegna>
    <Destinatario>
        <Codice>%(code)s</Codice>
        <Descrizione>Trasmesso su canale registrato dal cessionario/committente\
</Descrizione>
    </Destinatario>
    <MessageId>%(message_id)s</MessageId>
</ns3:RicevutaConsegna>"""
METADATA_XML = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<ns3:FileMetadati xmlns:ns2="http://www.w3.org/2000/09/xmldsig#" \
xmlns:ns3="http://ivaservizi.agenziaentrate.gov.it/docs/xsd/fattura/messaggi/v1.0" \
versione="1.0">
    <IdentificativoSdI>%(sdi_id)s</IdentificativoSdI>
    <NomeFile>%(file_name)s</NomeFile>
    <Hash>%(hash)s</Hash>
    <CodiceDestinatario>%(code)s</CodiceDestinatario>
    <Formato>%(format)s</Formato>
    <TentativiInvio>1</TentativiInvio>
    <MessageId>%(message_id)s</MessageId>
</ns3:FileMetadati>
"""


def fmt_datetime(value, ms=False):
    """Evolve (.NET) datetime: ms=True adds milliseconds, trailing zeros dropped,
    i.e. 2026-11-16T07:04:40.853, 2026-11-16T07:04:40.85, 2026-11-16T07:04:40"""
    if not value:
        return None
    res = value.strftime(DATETIME_FMT)
    if ms and value.microsecond // 1000:
        res += (".%03d" % (value.microsecond // 1000)).rstrip("0")
    return res


def fmt_sdi_datetime(value):
    """SdI receipt datetime, i.e. 2026-09-12T21:39:50.000+02:00"""
    value = (value or datetime.now()).astimezone()
    res = value.strftime("%Y-%m-%dT%H:%M:%S.000%z")
    return res[:-2] + ":" + res[-2:]


def xml_escape(value):
    return str(value).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def simple_pdf(text):
    """Minimal one page PDF showing text (printable copy of the e-bill)"""
    text = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    stream = zlib.compress(
        ("BT /F1 12 Tf 50 780 Td (%s) Tj ET" % text).encode("latin-1", "replace")
    )
    objs = [
        b"<</Type/Catalog/Pages 2 0 R>>",
        b"<</Type/Pages/Kids[3 0 R]/Count 1>>",
        b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 595 842]"
        b"/Resources<</Font<</F1 5 0 R>>>>/Contents 4 0 R>>",
        b"<</Filter/FlateDecode/Length %d>>stream\n%s\nendstream"
        % (len(stream), stream),
        b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica/Encoding/WinAnsiEncoding>>",
    ]
    pdf = b"%PDF-1.7\n%\xe2\xe3\xcf\xd3\n"
    offsets = []
    for num, obj in enumerate(objs, 1):
        offsets.append(len(pdf))
        pdf += b"%d 0 obj\n%s\nendobj\n" % (num, obj)
    xref = len(pdf)
    pdf += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)
    pdf += b"".join(b"%010d 00000 n \n" % x for x in offsets)
    pdf += b"trailer\n<</Size %d/Root 1 0 R>>\nstartxref\n%d\n%%EOF\n" % (
        len(objs) + 1,
        xref,
    )
    return pdf


def file_entry(name, content=None, b64=None, digest=None, nome2=None, extension=None):
    """One item of Files, keys in the order of the real Evolve Recupera answer.

    nome2: stored file name, only in sent archive files;
    extension: as uploaded by Salva (sent archive), else from the file name.
    """
    if b64 is None:
        b64 = b64encode(content).decode("ascii")
    if digest is None:
        digest = hashlib.sha256(content).hexdigest()
    name_ext = name.split(".")[-1] if "." in name else ""
    res = {
        "Bytes": b64,
        "MimeType": {
            "pdf": "application/pdf",
            "xml": "application/xml",
            # Not yet observed on real Evolve
            "p7m": "application/pkcs7-mime",
        }.get(name_ext.lower(), "application/octet-stream"),
        "Nome": name,
    }
    if nome2:
        res["Nome2"] = nome2
    res["Extension"] = extension or name_ext.lower()
    res["Hash"] = (digest or "").upper()
    res["Sorgente"] = ""
    return res


def new_uid():
    """Evolve Uid is an upper case GUID, i.e. 0EA5D2D7-97A8-42C2-92A3-A2F1B3BCFDA0"""
    return str(uuid.uuid4()).upper()


class Document(Base):
    """One document stored in one Evolve archive.

    The same invoice has a row in the sent archive (staging) and, after SdI
    delivery, a row with the same Uid in the out archive (or in archive for
    self invoices).
    """

    __tablename__ = "documents"

    id = Column(Integer, primary_key=True)
    uid = Column(String(36), nullable=False, index=True)
    company_id = Column(Integer, nullable=False, index=True)
    archive = Column(Integer, nullable=False, index=True)
    number = Column(String(64), index=True)
    date = Column(String(19))
    td = Column(String(4))
    file_name = Column(String(128))
    file_bytes = Column(Text)
    file_hash = Column(String(64))
    # Extension as uploaded by Salva (real Evolve echoes it in Recupera)
    file_ext = Column(String(16))
    xml_valid = Column(Boolean, default=True)
    loaded_at = Column(DateTime, default=datetime.now)
    sdi_state = Column(String(128))
    invoice_state = Column(String(128))
    note = Column(Text)
    sdi_id = Column(Integer)
    received_at = Column(DateTime)
    downloaded_at = Column(DateTime)
    downloaded_by = Column(String(64))
    # Workflow (sent archive rows): 0=staged, 1=at SdI, 2=done
    step = Column(Integer, default=2, nullable=False)
    next_step_at = Column(DateTime)
    outcome = Column(String(128))

    def inbound_values(self):
        """Fields read from the e-bill xml (in archive), cached on the instance"""
        if not hasattr(self, "_inbound_values"):
            try:
                content = b64decode(self.file_bytes or "")
            except ValueError:
                content = b""
            self._inbound_values = parse_inbound(content, self.file_name)
        return self._inbound_values

    def campi_dinamici(
        self, inbound=False, extra=True, recupera=False, sent=False, out=False
    ):
        """Evolve dynamic fields, as returned by Cerca / Salva / Recupera.

        inbound: in archive document, fields and order of the real Evolve;
        extra: with inbound, append the other simulator fields after them;
        recupera: with inbound, only fields and order of the real Recupera;
        sent: sent archive document, real Evolve fields, then Note & C. if set;
        out: out archive document, real Evolve fields (from the e-bill too),
        then Note if set.
        """
        values = [
            ("Uid", self.uid),
            ("NumeroFattura", self.number),
            ("DataFattura", self.date),
            ("TipoDocumento", self.td),
            ("NomeFile", self.file_name),
            ("DataCaricamento", fmt_datetime(self.loaded_at)),
            ("StatoInvioSdi", self.sdi_state),
            ("StatoFattura", self.invoice_state),
            ("IdentificativoSdi", self.sdi_id),
            ("DataRicezione", fmt_datetime(self.received_at)),
            ("UtenteDownload", self.downloaded_by),
            ("DataDownload", fmt_datetime(self.downloaded_at, ms=True)),
            ("Note", self.note),
        ]
        if inbound:
            known = dict(values)
            known.update(self.inbound_values())
            if recupera:
                # Real Evolve Recupera: recipient VAT without country code
                vat = known.get("DestinatarioPartitaIva")
                if vat and vat[:2].isalpha():
                    known["DestinatarioPartitaIva"] = vat[2:]
                values = [(k, known[k]) for k in RECUPERA_FIELDS]
                return [{"Nome": k, "Valore": v} for k, v in values if v is not None]
            values = [(k, known[k]) for k in INBOUND_FIELDS]
            if extra:
                values += [(k, v) for k, v in known.items() if k not in INBOUND_FIELDS]
        elif sent:
            known = dict(values)
            values = [(k, known[k]) for k in SENT_FIELDS]
        elif out:
            known = dict(values)
            known.update(self.inbound_values())
            values = [(k, known[k]) for k in OUT_FIELDS + ("Note",)]
        return [{"Nome": k, "Valore": v} for k, v in values if v is not None]

    def to_evolve(self, inbound=False, extra=True, sent=False, out=False):
        # Same keys, in the same order, of the real Evolve answer
        return {
            "CampiDinamici": self.campi_dinamici(
                inbound=inbound, extra=extra, sent=sent, out=out
            ),
            "ID": self.id,
            "IdAzienda": self.company_id,
            "IdArchivio": self.archive,
        }

    def is_self_invoice(self):
        return self.td in SELF_INVOICE_TD

    def to_recupera(self, out=False):
        """Document of the real Evolve Recupera answer on the in/out archive.

        Self invoices show their SdI state too, as the real Evolve does.
        """
        if out:
            known = {c["Nome"]: c["Valore"] for c in self.campi_dinamici()}
            known.update(self.inbound_values())
            # Real Evolve Recupera: recipient VAT without country code
            vat = known.get("DestinatarioPartitaIva")
            if vat and vat[:2].isalpha():
                known["DestinatarioPartitaIva"] = vat[2:]
            values = [(k, known.get(k)) for k in RECUPERA_OUT_FIELDS]
            return {
                "CampiDinamici": [
                    {"Nome": k, "Valore": v} for k, v in values if v is not None
                ]
            }
        campi = self.campi_dinamici(inbound=True, recupera=True)
        if self.is_self_invoice() and self.invoice_state:
            campi.append({"Nome": "StatoFattura", "Valore": self.invoice_state})
        return {"CampiDinamici": campi}

    def nome2(self):
        """Stored file name of real Evolve: lower case GUID + extension"""
        ext = (self.file_name or ".xml").split(".")[-1].lower()
        return "%s.%s" % (uuid.uuid5(NOME2_NAMESPACE, self.uid or ""), ext)

    def to_files(self, inbound=False, sent=False, out=False):
        """Files of the Recupera answer.

        In archive, as the real Evolve: printable PDF, e-bill, SdI metadata.
        Sent archive, as the real Evolve: the uploaded e-bill, with Nome2.
        Out archive, as the real Evolve: printable PDF, e-bill and, once the
        outcome is known, its SdI message (i.e. _NS_001.xml for a discard).
        """
        file_name = self.file_name or "%s.xml" % self.number
        if sent:
            return [
                file_entry(
                    file_name,
                    b64=self.file_bytes or "",
                    digest=self.file_hash,
                    nome2=self.nome2(),
                    extension=self.file_ext or file_name.split(".")[-1].upper(),
                )
            ]
        ebill = file_entry(file_name, b64=self.file_bytes or "", digest=self.file_hash)
        if not inbound and not out:
            return [ebill]
        base = file_name
        for ext in (".p7m", ".xml"):
            if base.lower().endswith(ext):
                base = base[: -len(ext)]
        values = self.inbound_values()
        code = values.get("CodiceUfficio") or "0000000"
        metadata = METADATA_XML % {
            "sdi_id": self.sdi_id or self.id or 0,
            "file_name": xml_escape(file_name),
            "hash": (self.file_hash or "").lower(),
            "code": xml_escape(code),
            "format": "FPA12" if len(code) == 6 else "FPR12",
            "message_id": 40000000000 + (self.id or 0),
        }
        pdf = simple_pdf(
            "Fattura %s del %s - %s"
            % (self.number, (self.date or "")[:10], values.get("Mittente") or "")
        )
        if out:
            res = [file_entry(base + ".pdf", pdf), ebill]
            if self.invoice_state in NOTIFICATIONS:
                code, tag = NOTIFICATIONS[self.invoice_state]
                message = NOTIFICATION_XML % {
                    "tag": tag,
                    "sdi_id": self.sdi_id or self.id or 0,
                    "file_name": xml_escape(file_name),
                    "received": fmt_sdi_datetime(self.loaded_at),
                    "note": xml_escape(self.note or self.invoice_state),
                    "message_id": 40000000000 + (self.id or 0),
                }
                res.append(
                    file_entry("%s_%s_001.xml" % (base, code), message.encode("utf-8"))
                )
            return res
        if self.is_self_invoice() and self.invoice_state == DELIVERED:
            # Real Evolve: delivered self invoice comes with the SdI receipt
            receipt = DELIVERY_XML % {
                "sdi_id": self.sdi_id or self.id or 0,
                "file_name": xml_escape(file_name),
                "hash": (self.file_hash or "").lower(),
                "received": fmt_sdi_datetime(self.loaded_at),
                "delivered": fmt_sdi_datetime(self.received_at or self.loaded_at),
                "code": xml_escape(code),
                "message_id": 40000000000 + (self.id or 0),
            }
            last = file_entry(base + "_RC_002.xml", receipt.encode("utf-8"))
        else:
            last = file_entry(base + "_MT_001.xml", metadata.encode("utf-8"))
        return [file_entry(base + ".pdf", pdf), ebill, last]

    def to_dict(self):
        return {
            "id": self.id,
            "uid": self.uid,
            "company_id": self.company_id,
            "archive": self.archive,
            "number": self.number,
            "date": self.date,
            "td": self.td,
            "file_name": self.file_name,
            "xml_valid": self.xml_valid,
            "loaded_at": fmt_datetime(self.loaded_at),
            "sdi_state": self.sdi_state,
            "invoice_state": self.invoice_state,
            "note": self.note,
            "sdi_id": self.sdi_id,
            "received_at": fmt_datetime(self.received_at),
            "downloaded_at": fmt_datetime(self.downloaded_at, ms=True),
            "downloaded_by": self.downloaded_by,
            "step": self.step,
            "next_step_at": fmt_datetime(self.next_step_at),
            "outcome": self.outcome,
        }
