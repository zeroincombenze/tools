# -*- coding: utf-8 -*-
# Copyright 2026 Zeroincombenze srls <https://www.zeroincombenze.it>
# License LGPL-3.0-or-later (https://www.gnu.org/licenses/lgpl).
"""Raw JSON typing, as observed on the real Evolve (ASP.NET Web API)"""

import json
import re
from collections import OrderedDict

from evolve_simulator.workflow import STATE_STAGED

from .conftest import cerca_request, salva_request

GUID_RE = re.compile(r"^[0-9A-F]{8}-[0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{12}$")


def post(client, action, body, headers):
    return client.post("/rest/api/v1/" + action, json=body, headers=headers)


def ordered(response):
    return json.loads(response.data.decode("utf-8"), object_pairs_hook=OrderedDict)


def test_raw_utf8(client, headers):
    response = post(client, "Salva", salva_request(), headers)
    assert response.status_code == 200
    assert response.headers["Content-Type"] == "application/json; charset=utf-8"
    raw = response.data
    assert STATE_STAGED.encode("utf-8") in raw
    assert b"\\u" not in raw
    assert not raw.endswith(b"\n")
    assert b'":' in raw and b'": ' not in raw


def test_key_order_and_uid(client, headers):
    data = ordered(post(client, "Salva", salva_request(), headers))
    assert list(data) == ["Documenti", "EsitoChiamata"]
    doc = data["Documenti"][0]
    assert list(doc) == ["CampiDinamici", "ID", "IdAzienda", "IdArchivio"]
    assert isinstance(doc["ID"], int) and doc["IdAzienda"] == 7
    campi = doc["CampiDinamici"]
    assert campi[0]["Nome"] == "Uid" and list(campi[0]) == ["Nome", "Valore"]
    assert GUID_RE.match(campi[0]["Valore"])


def test_error_format(client, headers):
    response = post(client, "Cerca", cerca_request(9999), headers)
    assert response.status_code == 500
    assert response.headers["Content-Type"] == "application/json"
    data = ordered(response)
    assert list(data) == [
        "EsitoChiamata",
        "ErrorMessage",
        "ErrorStack",
        "ErrorInnerExceptions",
    ]
    assert data["EsitoChiamata"] == 1
    assert data["ErrorMessage"] == (
        "Non si dispone del permesso View [Az: 7 - Ar: 9999 - ItemType: Archivio]"
    )


def test_filter_not_enabled(client, headers):
    filtri = [{"NomeCampo": "DataCaricamento", "Criterio": ">", "FromValue": "x"}]
    response = post(client, "Cerca", cerca_request(1, filtri=filtri), headers)
    assert response.status_code == 500
    assert ordered(response)["ErrorMessage"] == (
        "Filtro di ricerca [DataCaricamento] non abilitato o assente nel archivio."
    )
    # Enabled in sent archive
    response = post(client, "Cerca", cerca_request(3, filtri=filtri), headers)
    assert response.status_code == 200


def test_bad_criterio_raw_utf8(client, headers):
    filtri = [{"NomeCampo": "Uid", "Criterio": "?!", "FromValue": "x"}]
    response = post(client, "Cerca", cerca_request(2, filtri=filtri), headers)
    assert "prossimità di '?'".encode("utf-8") in response.data
