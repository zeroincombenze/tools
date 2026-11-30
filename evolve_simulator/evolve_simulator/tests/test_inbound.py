# -*- coding: utf-8 -*-
# Copyright 2026 Zeroincombenze srls <https://www.zeroincombenze.it>
# License LGPL-3.0-or-later (https://www.gnu.org/licenses/lgpl).
"""In archive: dynamic fields read from the e-bill, as the real Evolve"""

import json
from collections import OrderedDict
from decimal import Decimal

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
      <DatiRiepilogo><ImponibileImporto>40.00</ImponibileImporto></DatiRiepilogo>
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


def test_recupera_inbound_extra_fields(client, headers):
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
    data = client.post("/rest/api/v1/Recupera", json=req, headers=headers).get_json()
    names = [c["Nome"] for c in data["Documenti"][0]["CampiDinamici"]]
    assert names[: len(REAL_ORDER)] == REAL_ORDER
    assert "NomeFile" in names and "DataDownload" in names
