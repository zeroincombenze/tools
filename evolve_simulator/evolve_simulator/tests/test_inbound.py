# -*- coding: utf-8 -*-
# Copyright 2026 Zeroincombenze srls <https://www.zeroincombenze.it>
# License LGPL-3.0-or-later (https://www.gnu.org/licenses/lgpl).
"""In archive: dynamic fields read from the e-bill, as the real Evolve"""

import hashlib
import json
from base64 import b64decode
from collections import OrderedDict
from datetime import datetime
from decimal import Decimal

from evolve_simulator.models.document import RECUPERA_FIELDS, fmt_datetime
from evolve_simulator.xmlinfo import parse_inbound

from .conftest import cerca_request

EBILL = """<?xml version="1.0" encoding="UTF-8"?>
<p:FatturaElettronica versione="FPR12"
    xmlns:p="http://ivaservizi.agenziaentrate.gov.it/docs/xsd/fatture/v1.2">
  <FatturaElettronicaHeader>
    <DatiTrasmissione><CodiceDestinatario>URCROKA</CodiceDestinatario>
    </DatiTrasmissione>
    <CedentePrestatore><DatiAnagrafici>
      <IdFiscaleIVA><IdPaese>IT</IdPaese><IdCodice>01573850516</IdCodice>
      </IdFiscaleIVA>
      <Anagrafica><Denominazione>Fornitore Città S.p.A.</Denominazione>
      </Anagrafica>
    </DatiAnagrafici></CedentePrestatore>
    <CessionarioCommittente><DatiAnagrafici>
      <IdFiscaleIVA><IdPaese>IT</IdPaese><IdCodice>10978280013</IdCodice>
      </IdFiscaleIVA>
      <Anagrafica><Nome>Mario</Nome><Cognome>Rossi</Cognome></Anagrafica>
    </DatiAnagrafici></CessionarioCommittente>
  </FatturaElettronicaHeader>
  <FatturaElettronicaBody>
    <DatiGenerali><DatiGeneraliDocumento>
      <TipoDocumento>TD01</TipoDocumento><Divisa>EUR</Divisa>
      <Data>2026-08-31</Data><Numero>{number}</Numero>
    </DatiGeneraliDocumento></DatiGenerali>
    <DatiBeniServizi>
      <DatiRiepilogo><ImponibileImporto>40.00</ImponibileImporto>
        <Imposta>8.80</Imposta></DatiRiepilogo>
      <DatiRiepilogo><ImponibileImporto>7.9</ImponibileImporto></DatiRiepilogo>
    </DatiBeniServizi>
  </FatturaElettronicaBody>
</p:FatturaElettronica>
"""

REAL_ORDER = [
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
    "DataRicezione",
]


def ebill(number="ACQ/9"):
    return EBILL.format(number=number).encode("utf-8")


def test_parse_inbound():
    res = parse_inbound(ebill())
    assert res == {
        "Mittente": "Fornitore Città S.p.A.",
        "MittentePartitaIva": "01573850516",
        "Destinatario": "Mario Rossi",
        "DestinatarioPartitaIva": "IT10978280013",
        "CodiceUfficio": "URCROKA",
        "Imponibile": Decimal("47.90"),
        "Iva": Decimal("8.80"),
        "Totale": Decimal("56.70"),
        "Valuta": "EUR",
    }


def test_parse_inbound_p7m():
    signed = b"\x30\x80\x06\x09*\x86H\x86\xf7\r\x01\x07\x02" + ebill() + b"\x00\x00"
    assert parse_inbound(signed, "IT01573850516_00001.xml.p7m")["Valuta"] == "EUR"
    # Not readable: no field, no error
    assert set(parse_inbound(b"\x30\x80garbage", "x.p7m").values()) == {None}


def test_cerca_inbound_fields(client, headers):
    client.post("/sim/api/inbox", json={"xml": ebill().decode("utf-8")})
    response = client.post("/rest/api/v1/Cerca", json=cerca_request(2), headers=headers)
    assert response.status_code == 200
    raw = response.data
    assert b'{"Nome":"Imponibile","Valore":47.90}' in raw
    assert "Fornitore Città S.p.A.".encode("utf-8") in raw
    doc = json.loads(raw, object_pairs_hook=OrderedDict)["Documenti"][0]
    assert [c["Nome"] for c in doc["CampiDinamici"]] == REAL_ORDER
    # Filters on new fields
    filtri = [{"NomeCampo": "MittentePartitaIva", "Criterio": "=", "FromValue": "x"}]
    response = client.post(
        "/rest/api/v1/Cerca", json=cerca_request(2, filtri=filtri), headers=headers
    )
    assert response.get_json()["Documenti"] == []


def test_recupera_inbound_real_format(client, headers):
    client.post("/sim/api/inbox", json={"xml": ebill().decode("utf-8")})
    uid = client.post(
        "/rest/api/v1/Cerca", json=cerca_request(2), headers=headers
    ).get_json()["Documenti"][0]["CampiDinamici"][0]["Valore"]
    req = {
        "Documento": {
            "IdAzienda": 7,
            "IdArchivio": 2,
            "CampiDinamici": [{"Nome": "Uid", "Valore": uid}],
        },
        "Recupera": 2,
    }
    response = client.post("/rest/api/v1/Recupera", json=req, headers=headers)
    data = json.loads(response.data, object_pairs_hook=OrderedDict)
    # Same keys, in the same order, of the real Evolve Recupera answer
    assert list(data) == ["Files", "Documenti", "EsitoChiamata"]
    assert list(data["Documenti"][0]) == ["CampiDinamici"]
    values = OrderedDict(
        (c["Nome"], c["Valore"]) for c in data["Documenti"][0]["CampiDinamici"]
    )
    assert list(values) == list(RECUPERA_FIELDS)
    # Recupera: recipient VAT without country code (Cerca: with it)
    assert values["DestinatarioPartitaIva"] == "10978280013"
    files = data["Files"]
    assert [f["Extension"] for f in files] == ["pdf", "xml", "xml"]
    for file in files:
        assert list(file) == [
            "Bytes",
            "MimeType",
            "Nome",
            "Extension",
            "Hash",
            "Sorgente",
        ]
        content = b64decode(file["Bytes"])
        assert file["Hash"] == hashlib.sha256(content).hexdigest().upper()
    assert files[0]["MimeType"] == "application/pdf"
    assert b64decode(files[0]["Bytes"]).startswith(b"%PDF-")
    assert files[1]["Nome"] == values["NomeFile"]
    assert files[1]["MimeType"] == "application/xml"
    assert files[2]["Nome"] == values["NomeFile"][:-4] + "_MT_001.xml"
    metadata = b64decode(files[2]["Bytes"]).decode("utf-8")
    assert "<Hash>%s</Hash>" % files[1]["Hash"].lower() in metadata
    assert "<CodiceDestinatario>URCROKA</CodiceDestinatario>" in metadata


def test_cerca_inbound_after_download(client, headers):
    client.post("/sim/api/inbox", json={"xml": ebill().decode("utf-8")})
    uid = client.post(
        "/rest/api/v1/Cerca", json=cerca_request(2), headers=headers
    ).get_json()["Documenti"][0]["CampiDinamici"][0]["Valore"]
    req = {
        "Documento": {
            "IdAzienda": 7,
            "IdArchivio": 2,
            "CampiDinamici": [{"Nome": "Uid", "Valore": uid}],
        },
        "Recupera": 2,
    }
    client.post("/rest/api/v1/Recupera", json=req, headers=headers)
    doc = client.post(
        "/rest/api/v1/Cerca", json=cerca_request(2), headers=headers
    ).get_json()["Documenti"][0]
    names = [c["Nome"] for c in doc["CampiDinamici"]]
    # Real Evolve: download user and date before DataRicezione
    assert names[-3:] == ["UtenteDownload", "DataDownload", "DataRicezione"]
    assert doc["CampiDinamici"][-3]["Valore"] == headers["From"]


def test_fmt_datetime_milliseconds():
    value = datetime(2026, 11, 16, 7, 4, 40, 853000)
    assert fmt_datetime(value) == "2026-11-16T07:04:40"
    assert fmt_datetime(value, ms=True) == "2026-11-16T07:04:40.853"
    assert fmt_datetime(value.replace(microsecond=850000), ms=True) == (
        "2026-11-16T07:04:40.85"
    )
    assert fmt_datetime(value.replace(microsecond=0), ms=True) == (
        "2026-11-16T07:04:40"
    )
