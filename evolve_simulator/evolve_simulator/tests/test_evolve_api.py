# -*- coding: utf-8 -*-
# Copyright 2026 Zeroincombenze srls <https://www.zeroincombenze.it>
# License LGPL-3.0-or-later (https://www.gnu.org/licenses/lgpl).
import hashlib
import json
import re
from base64 import b64decode
from collections import OrderedDict

from evolve_simulator.models.document import OUT_FIELDS
from evolve_simulator.workflow import STATE_INVALID, STATE_STAGED

from .conftest import (
    call,
    campi,
    cerca_request,
    run_workflow,
    salva_request,
    xml_invoice,
)


def test_salva_stages_document(client, headers):
    data = call(client, "Salva", salva_request(), headers)
    assert data["EsitoChiamata"] == 0
    doc = campi(data["Documenti"][-1])
    assert doc["StatoInvioSdi"] == STATE_STAGED
    assert doc["NumeroFattura"] == "INV/2026/0001"
    assert doc["DataFattura"] == "2026-11-04T00:00:00"
    assert doc["Uid"]
    # Found in sent archive, not yet in out archive
    assert (
        len(
            call(client, "Cerca", cerca_request(3, "INV/2026/0001"), headers)[
                "Documenti"
            ]
        )
        == 1
    )
    assert (
        call(client, "Cerca", cerca_request(1, "INV/2026/0001"), headers)["Documenti"]
        == []
    )


def test_workflow_delivered(client, headers):
    uid = campi(call(client, "Salva", salva_request(), headers)["Documenti"][0])["Uid"]
    run_workflow(client)
    docs = call(client, "Cerca", cerca_request(1, "INV/2026/0001"), headers)[
        "Documenti"
    ]
    assert len(docs) == 1
    doc = campi(docs[0])
    assert doc["Uid"] == uid
    assert doc["StatoFattura"] == "Ricevuta di consegna"
    # Real Evolve out archive: fields in this order (no IdentificativoSdi)
    # then Note, needed by Odoo, if set
    names = [c["Nome"] for c in docs[0]["CampiDinamici"]]
    assert names[-1] == "Note"
    names = names[:-1]
    assert names == [f for f in OUT_FIELDS if f in names]
    assert names[:2] == ["NumeroFattura", "DataFattura"] and names[-1] == "Uid"
    assert doc["DataFattura"] == "2026-11-04T00:00:00"


def test_workflow_by_delay(client, headers):
    client.put("/sim/api/settings", json={"SDI_DELAY": 0, "OUTCOME_DELAY": 0})
    call(client, "Salva", salva_request(), headers)
    # Due steps are run when the next request arrives
    docs = call(client, "Cerca", cerca_request(1), headers)["Documenti"]
    assert campi(docs[0])["StatoFattura"] == "Ricevuta di consegna"


def test_workflow_planned_outcome(client, headers):
    call(client, "Salva", salva_request(), headers)
    doc = client.get("/sim/api/documents?archive=3").get_json()[0]
    client.patch(
        "/sim/api/documents/%d" % doc["id"], json={"outcome": "Notifica di scarto"}
    )
    run_workflow(client)
    out = campi(call(client, "Cerca", cerca_request(1), headers)["Documenti"][0])
    assert out["StatoFattura"] == "Notifica di scarto"
    assert out["Note"]


def test_workflow_duplicate(client, headers):
    call(client, "Salva", salva_request(), headers)
    run_workflow(client)
    call(client, "Salva", salva_request(), headers)
    run_workflow(client)
    docs = [
        campi(d) for d in call(client, "Cerca", cerca_request(1), headers)["Documenti"]
    ]
    assert len(docs) == 2
    assert docs[0]["StatoFattura"] == "Ricevuta di consegna"
    assert docs[1]["StatoFattura"] == "Notifica di scarto"
    # Real Evolve note: "Fattura duplicata : Fattura duplicata numero ...[00404]"
    assert docs[1]["Note"].startswith("Fattura duplicata : Fattura duplicata numero")
    assert docs[1]["Note"].endswith("[00404]")
    # Real Evolve: discard shown in the sent archive too, Note after StatoInvioSdi
    sent = call(client, "Cerca", cerca_request(3), headers)["Documenti"][1]
    names = [c["Nome"] for c in sent["CampiDinamici"]]
    assert names[:4] == ["NumeroFattura", "DataFattura", "StatoInvioSdi", "Note"]
    assert campi(sent)["StatoInvioSdi"] == "Notifica di scarto"
    # Real Evolve Recupera on out archive: PDF, e-bill, SdI discard message
    req = {
        "Documento": {
            "IdAzienda": 7,
            "IdArchivio": 1,
            "CampiDinamici": [{"Nome": "Uid", "Valore": docs[1]["Uid"]}],
        },
        "Recupera": 2,
    }
    data = call(client, "Recupera", req, headers)
    assert list(data["Documenti"][0]) == ["CampiDinamici"]
    got = campi(data["Documenti"][0])
    assert list(got)[:3] == ["Uid", "NomeFile", "NumeroFattura"]
    assert got["StatoFattura"] == "Notifica di scarto"
    files = data["Files"]
    assert [f["Extension"] for f in files] == ["pdf", "xml", "xml"]
    assert files[2]["Nome"].endswith("_NS_001.xml")
    assert b"<ns3:NotificaScarto" in b64decode(files[2]["Bytes"])


def test_workflow_invalid_xml(client, headers):
    call(client, "Salva", salva_request(content=b"<not-an-invoice/>"), headers)
    run_workflow(client)
    sent = campi(call(client, "Cerca", cerca_request(3), headers)["Documenti"][0])
    assert sent["StatoInvioSdi"] == STATE_INVALID
    assert call(client, "Cerca", cerca_request(1), headers)["Documenti"] == []


def test_workflow_self_invoice(client, headers):
    req = salva_request("AUTO/0001", content=xml_invoice("AUTO/0001", td="TD17"))
    call(client, "Salva", req, headers)
    run_workflow(client)
    assert call(client, "Cerca", cerca_request(1), headers)["Documenti"] == []
    docs = call(client, "Cerca", cerca_request(2, "AUTO/0001"), headers)["Documenti"]
    # Cerca on in archive has not TipoDocumento (as real Evolve): see Recupera
    uid = campi(docs[0])["Uid"]
    req = {
        "Documento": {
            "IdAzienda": 7,
            "IdArchivio": 2,
            "CampiDinamici": [{"Nome": "Uid", "Valore": uid}],
        },
        "Recupera": 2,
    }
    data = call(client, "Recupera", req, headers)
    # Recupera on in archive has not TipoDocumento too: read it from the e-bill
    file = [
        f for f in data["Files"] if f["Nome"] == campi(data["Documenti"][0])["NomeFile"]
    ][0]
    assert b"<TipoDocumento>TD17</TipoDocumento>" in b64decode(file["Bytes"])
    # Real Evolve: delivered self invoice has StatoFattura and the SdI receipt
    assert campi(data["Documenti"][0])["StatoFattura"] == "Ricevuta di consegna"
    receipt = data["Files"][-1]
    assert receipt["Nome"].endswith("_RC_002.xml")
    assert b"<ns3:RicevutaConsegna" in b64decode(receipt["Bytes"])


def test_salva_hash_mismatch(client, headers):
    req = salva_request()
    req["Files"][0]["Hash"] = "0" * 64
    data = call(client, "Salva", req, headers)
    assert data["EsitoChiamata"] == 1
    assert "Hash" in data["ErrorMessage"]


def test_salva_wrong_archive(client, headers):
    assert (
        call(client, "Salva", salva_request(archive=1), headers)["EsitoChiamata"] == 1
    )


def test_salva_no_number(client, headers):
    req = salva_request()
    req["Documento"]["CampiDinamici"] = []
    assert call(client, "Salva", req, headers)["EsitoChiamata"] == 1


def test_cerca_filters(client, headers):
    client.post("/sim/api/inbox", json={"xml": xml_invoice("ACQ/1").decode()})
    filtri = [
        {"NomeCampo": "DataDownload", "Criterio": "nullo"},
        {
            "NomeCampo": "DataRicezione",
            "Criterio": ">",
            "FromValue": "2020-01-01T00:00:00",
        },
    ]
    docs = call(client, "Cerca", cerca_request(2, filtri=filtri), headers)["Documenti"]
    assert len(docs) == 1
    assert campi(docs[0])["NumeroFattura"] == "ACQ/1"
    bad = [{"NomeCampo": "Uid", "Criterio": "?", "FromValue": "x"}]
    assert (
        call(client, "Cerca", cerca_request(2, filtri=bad), headers)["EsitoChiamata"]
        == 1
    )


def test_recupera_purchase_invoice(client, headers):
    client.post("/sim/api/inbox", json={"xml": xml_invoice("ACQ/2").decode()})
    doc = campi(call(client, "Cerca", cerca_request(2), headers)["Documenti"][0])
    req = {
        "Documento": {
            "IdAzienda": 7,
            "IdArchivio": 2,
            "CampiDinamici": [{"Nome": "Uid", "Valore": doc["Uid"]}],
        },
        "Recupera": 2,
    }
    data = call(client, "Recupera", req, headers)
    assert data["EsitoChiamata"] == 0
    got = campi(data["Documenti"][0])
    file = [f for f in data["Files"] if f["Nome"] == got["NomeFile"]][0]
    assert b"ACQ/2" in b64decode(file["Bytes"])
    # Real Evolve Recupera has not DataDownload: see Cerca
    doc = campi(call(client, "Cerca", cerca_request(2), headers)["Documenti"][0])
    assert doc["DataDownload"] and doc["UtenteDownload"]
    # Downloaded invoice no more matched by "DataDownload nullo"
    filtri = [{"NomeCampo": "DataDownload", "Criterio": "nullo"}]
    assert (
        call(client, "Cerca", cerca_request(2, filtri=filtri), headers)["Documenti"]
        == []
    )


def test_unknown_action(client, headers):
    assert (
        client.post("/rest/api/v1/Elimina", json={}, headers=headers).status_code == 404
    )


def test_bad_json(client, headers):
    response = client.post("/rest/api/v1/Cerca", data="no json", headers=headers)
    assert response.get_json()["EsitoChiamata"] == 1


def test_recupera_out_archive_by_uid(client, headers):
    call(client, "Salva", salva_request("OUT/0001"), headers)
    run_workflow(client)
    # Real Evolve: sent archive row "Inviato" once delivered to SdI
    sent = call(client, "Cerca", cerca_request(3, "OUT/0001"), headers)["Documenti"]
    assert campi(sent[0])["StatoInvioSdi"] == "Inviato"
    doc = call(client, "Cerca", cerca_request(1, "OUT/0001"), headers)["Documenti"][0]
    # Real Evolve: out archive fails with the document ID only
    req = {
        "Documento": {"ID": doc["ID"], "IdAzienda": 7, "IdArchivio": 1},
        "Recupera": 2,
    }
    data = call(client, "Recupera", req, headers)
    assert data["EsitoChiamata"] == 1
    assert data["ErrorMessage"] == "La sequenza non contiene elementi corrispondenti"
    req["Documento"]["CampiDinamici"] = [{"Nome": "Uid", "Valore": campi(doc)["Uid"]}]
    data = call(client, "Recupera", req, headers)
    assert data["EsitoChiamata"] == 0
    assert campi(data["Documenti"][0])["NumeroFattura"] == "OUT/0001"
    assert b"OUT/0001" in b64decode(data["Files"][1]["Bytes"])


def test_recupera_sent_archive_real_format(client, headers):
    call(client, "Salva", salva_request("SENT/0001"), headers)
    doc = call(client, "Cerca", cerca_request(3, "SENT/0001"), headers)["Documenti"][0]
    names = [c["Nome"] for c in doc["CampiDinamici"]]
    # Real Evolve sent archive: these fields first, in this order
    assert names[:5] == [
        "NumeroFattura",
        "DataFattura",
        "StatoInvioSdi",
        "Uid",
        "DataCaricamento",
    ]
    # Fields never seen in the real sent archive
    assert not {"TipoDocumento", "NomeFile", "IdentificativoSdi"} & set(names)
    req = {
        "Documento": {"ID": doc["ID"], "IdAzienda": 7, "IdArchivio": 3},
        "Recupera": 2,
    }
    response = client.post("/rest/api/v1/Recupera", json=req, headers=headers)
    data = json.loads(response.data, object_pairs_hook=OrderedDict)
    assert list(data) == ["Files", "Documenti", "EsitoChiamata"]
    assert list(data["Documenti"][0]) == [
        "CampiDinamici",
        "ID",
        "IdAzienda",
        "IdArchivio",
    ]
    file = data["Files"][0]
    assert list(file) == [
        "Bytes",
        "MimeType",
        "Nome",
        "Nome2",
        "Extension",
        "Hash",
        "Sorgente",
    ]
    assert file["MimeType"] == "application/xml"
    # Extension echoed as uploaded by Odoo ("XML"), Nome2 a lower case GUID
    assert file["Extension"] == "XML"
    assert re.match(r"^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}\.xml$", file["Nome2"])
    content = b64decode(file["Bytes"])
    assert file["Hash"] == hashlib.sha256(content).hexdigest().upper()


def test_cerca_criterio_non_nullo(client, headers):
    filtri = [{"NomeCampo": "StatoFattura", "Criterio": "non nullo", "FromValue": ""}]
    data = call(client, "Cerca", cerca_request(1, filtri=filtri), headers)
    # Real Evolve: the criterio ends in the SQL statement
    assert data["EsitoChiamata"] == 1
    assert data["ErrorMessage"].startswith(
        "Specificata espressione di tipo non booleano"
    )
    assert data["ErrorMessage"].endswith("in prossimità di 'non'.")
