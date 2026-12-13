# -*- coding: utf-8 -*-
# Copyright 2026 Zeroincombenze srls <https://www.zeroincombenze.it>
# License LGPL-3.0-or-later (https://www.gnu.org/licenses/lgpl).
"""probe-evolve: query a real Evolve portal and analyze how it types the answers.

The goal is to compare the raw JSON produced by the original Evolve with the
one produced by the simulator: unicode escaping (\\u00e8 vs \\u00E8 vs raw
UTF-8), escaped ASCII chars (<, >, &, ', /), separators, key order, null
values, value types and date formats.

Only read calls are sent: Cerca (always) and Recupera (only with --recupera).
Salva is never called.

Credentials (Client ID, Client Key, Company ID) are asked interactively and
kept in memory only: they are never written to disk nor logged. The raw
answers are saved in --out-dir (without request headers) for later study.

Run:
    python -m evolve_simulator.scripts.probe_evolve [options]
Run it against the simulator too, then compare the two summaries:
    python -m evolve_simulator.scripts.probe_evolve --compare A.json B.json
"""

import argparse
import getpass
import json
import os
import re
import sys
from collections import Counter, OrderedDict
from datetime import datetime, timedelta

import requests

from ..auth import make_headers
from ..workflow import OUTCOMES

# StatoFattura seen on the real out archive: checks the filter works at all
KNOWN_STATI = (
    "Inviata a Sdi",
    "In attesa di risposta dopo aver inviato il documento",
)

UESC_RE = re.compile(rb"\\u([0-9a-fA-F]{4})")
SIMPLE_ESC_RE = re.compile(rb'\\([/"\\bfnrt])')
REDACT_HEADERS = ("set-cookie", "authorization", "from", "www-authenticate")


# ---------------------------------------------------------------- input
def ask(prompt, default=None):
    text = input("%s%s: " % (prompt, " [%s]" % default if default else "")).strip()
    return text or default


def ask_credentials(args):
    """Ask credentials: they live only in this process memory"""
    url = args.url or ask("Evolve Sender URL (e.g. https://host/rest/api/v1)")
    client_id = args.client_id or ask("Client ID")
    client_key = getpass.getpass("Client Key (not echoed): ")
    company_id = args.company_id or ask("Company ID (IdAzienda)")
    if not (url and client_id and client_key and company_id):
        sys.exit("Missing credentials")
    try:
        company_id = int(company_id)
    except ValueError:
        sys.exit("Company ID must be an integer")
    return url.rstrip("/"), client_id, client_key, company_id


# ---------------------------------------------------------------- calls
READ_ACTIONS = ("Cerca", "Recupera")


def load_requests(path, company_id):
    """Requests from a JSON file: list of {"label", "action", "request"}.

    Only read actions are allowed; IdAzienda is set from the credentials.
    Labels of Cerca start with "cerca_" so that --recupera can follow them.
    """
    with open(path) as fd:
        items = json.load(fd)
    res = []
    for num, item in enumerate(items, 1):
        action = item.get("action", "Cerca")
        if action not in READ_ACTIONS:
            sys.exit("%s: action %r not allowed (read only)" % (path, action))
        request = dict(item.get("request") or {})
        if isinstance(request.get("Documento"), dict):
            request["Documento"] = dict(request["Documento"], IdAzienda=company_id)
        else:
            request["IdAzienda"] = company_id
        label = item.get("label") or "%s_%02d" % (action.lower(), num)
        if not label.startswith(action.lower() + "_"):
            label = "%s_%s" % (action.lower(), label)
        res.append((re.sub(r"[^\w.-]+", "_", label), action, request))
    return res


def build_requests(args, company_id):
    """List of (label, action, request) to send; all read only"""
    limit = (datetime.now() - timedelta(days=args.days)).strftime("%Y-%m-%dT%H:%M:%S")
    archives = [int(x) for x in args.archives.split(",") if x.strip()]
    res = []
    if args.only_requests and args.requests:
        archives_cerca = []
    else:
        archives_cerca = archives
    for archive in archives_cerca:
        req = {"IdAzienda": company_id, "IdArchivio": archive}
        filtri = []
        if args.number:
            filtri.append(
                {
                    "NomeCampo": "NumeroFattura",
                    "Criterio": "=",
                    "FromValue": args.number,
                }
            )
        for name, criterio, value in args.filter or []:
            filtri.append({"NomeCampo": name, "Criterio": criterio, "FromValue": value})
        if not filtri:
            # Same filter used by Odoo receive_via_evolve() (archive in);
            # sent archive: by load date; out archive refuses DataCaricamento
            field = {
                args.archive_in: "DataRicezione",
                args.archive_out: "DataFattura",
            }.get(archive, "DataCaricamento")
            filtri.append({"NomeCampo": field, "Criterio": ">", "FromValue": limit})
        req["Filtri"] = filtri
        res.append(("cerca_%d" % archive, "Cerca", req))
    if args.requests:
        res += load_requests(args.requests, company_id)
    if args.stati:
        # Final outcomes: Cerca on out archive filtered by StatoFattura
        stati = list(KNOWN_STATI) + list(OUTCOMES) + (args.stato or [])
        for num, stato in enumerate(OrderedDict.fromkeys(stati), 1):
            res.append(
                (
                    "cerca_%d_stato_%02d" % (args.archive_out, num),
                    "Cerca",
                    {
                        "IdAzienda": company_id,
                        "IdArchivio": args.archive_out,
                        "Filtri": [
                            {
                                "NomeCampo": "StatoFattura",
                                "Criterio": "=",
                                "FromValue": stato,
                            }
                        ],
                    },
                )
            )
    if args.error_probes:
        # Not existent archive: shows the real error answer format
        res.append(
            (
                "error_archive",
                "Cerca",
                {"IdAzienda": company_id, "IdArchivio": 9999, "Filtri": []},
            )
        )
        res.append(
            (
                "error_criterio",
                "Cerca",
                {
                    "IdAzienda": company_id,
                    "IdArchivio": archives[0],
                    "Filtri": [
                        {"NomeCampo": "Uid", "Criterio": "?!", "FromValue": "x"}
                    ],
                },
            )
        )
    return res


def post(url, action, client_id, client_key, request, timeout):
    """POST as Odoo l10n_it_fatturapa_evolve does: json.dumps(ensure_ascii=False)"""
    headers = make_headers(client_id, client_key)
    return requests.post(
        "%s/%s" % (url, action),
        headers=headers,
        data=json.dumps(request, ensure_ascii=False).encode("utf-8"),
        timeout=timeout,
    )


# ---------------------------------------------------------------- analysis
def _shape(value):
    """Pattern of a string value: digits -> 9, letters -> A/a"""
    return re.sub(r"[a-z]", "a", re.sub(r"[A-Z]", "A", re.sub(r"\d", "9", value)))


def _walk(node, path, info):
    if isinstance(node, list):
        for item in node:
            _walk(item, path + "[]", info)
        return
    if not isinstance(node, OrderedDict):
        return
    keys = tuple(node.keys())
    info["key_order"].setdefault(path or "/", Counter())[" , ".join(keys)] += 1
    if "Nome" in node and "Valore" in node:
        name, value = node["Nome"], node["Valore"]
        entry = info["campi"].setdefault(
            name, {"types": Counter(), "shapes": Counter()}
        )
        entry["types"][type(value).__name__] += 1
        if isinstance(value, str) and len(value) <= 40:
            entry["shapes"][_shape(value)] += 1
    for key, value in node.items():
        sub = "%s/%s" % (path, key)
        if value is None:
            info["nulls"][sub] += 1
        elif not isinstance(value, (dict, list)):
            info["types"].setdefault(sub, Counter())[type(value).__name__] += 1
        _walk(value, sub, info)


def analyze(response):
    raw = response.content
    info = {
        "status": response.status_code,
        "headers": {
            k: ("<redacted>" if k.lower() in REDACT_HEADERS else v)
            for k, v in response.headers.items()
        },
        "length": len(raw),
        "bom": raw.startswith(b"\xef\xbb\xbf"),
    }
    body = raw[3:] if info["bom"] else raw
    try:
        text = body.decode("utf-8")
        info["encoding"] = "utf-8"
    except UnicodeDecodeError as e:
        text = body.decode("cp1252", errors="replace")
        info["encoding"] = "NOT utf-8 (%s), decoded as cp1252" % e
    # \uXXXX escapes: which chars and hex case
    esc = Counter()
    hex_case = Counter()
    for m in UESC_RE.finditer(body):
        code = m.group(1).decode()
        char = chr(int(code, 16))
        esc["U+%04X %r" % (ord(char), char)] += 1
        letters = [c for c in code if c.isalpha()]
        if letters:
            hex_case["upper" if all(c.isupper() for c in letters) else "lower"] += 1
    info["u_escapes"] = dict(esc.most_common())
    info["u_escape_ascii"] = sorted(k for k in esc if int(k[2:6], 16) < 128)
    info["u_escape_hex_case"] = dict(hex_case)
    info["simple_escapes"] = dict(
        Counter(m.group(0).decode() for m in SIMPLE_ESC_RE.finditer(body))
    )
    info["raw_non_ascii"] = dict(Counter(c for c in text if ord(c) > 127).most_common())
    # Separators and layout (counted outside strings would need a tokenizer:
    # values rarely contain these exact sequences)
    info["layout"] = {
        "newlines": text.count("\n"),
        "colon_space": len(re.findall(r'":\s', text)),
        "colon_compact": len(re.findall(r'":[^\s]', text)),
        "comma_space": len(re.findall(r'[\]}"\d el],\s', text)),
        "comma_compact": len(re.findall(r'[\]}"\d el],[^\s]', text)),
    }
    try:
        data = json.loads(text, object_pairs_hook=OrderedDict)
    except ValueError as e:
        info["json_error"] = str(e)
        info["text_head"] = text[:500]
        return info, None
    walk = {"key_order": {}, "campi": {}, "nulls": Counter(), "types": {}}
    _walk(data, "", walk)
    info["key_order"] = {k: dict(v) for k, v in walk["key_order"].items()}
    info["campi"] = {
        k: {"types": dict(v["types"]), "shapes": dict(v["shapes"].most_common(5))}
        for k, v in sorted(walk["campi"].items())
    }
    info["nulls"] = dict(walk["nulls"])
    info["types"] = {k: dict(v) for k, v in walk["types"].items()}
    if isinstance(data, dict):
        info["esito"] = data.get("EsitoChiamata")
        info["error_keys"] = {
            k: data[k]
            for k in data
            if k.startswith("Error") or k not in ("Documenti", "Files", "EsitoChiamata")
        }
        info["documents"] = len(data.get("Documenti") or [])
    return info, data


def strip_bytes(data):
    """Shorten file contents in saved samples"""
    for file in (data or {}).get("Files") or []:
        if isinstance(file, dict) and isinstance(file.get("Bytes"), str):
            file["Bytes"] = file["Bytes"][:60] + "...<%d chars>" % len(file["Bytes"])
    return data


# ---------------------------------------------------------------- report
def print_report(label, info):
    print("\n=== %s: HTTP %s, %d bytes" % (label, info["status"], info["length"]))
    print("Content-Type     : %s" % info["headers"].get("Content-Type"))
    print("Server           : %s" % info["headers"].get("Server"))
    print("Encoding / BOM   : %s / %s" % (info["encoding"], info["bom"]))
    if info.get("json_error"):
        print("NOT JSON         : %s\n%s" % (info["json_error"], info["text_head"]))
        return
    print("EsitoChiamata    : %s, documents: %s" % (info["esito"], info["documents"]))
    if info["error_keys"]:
        print(
            "Other keys       : %s" % json.dumps(info["error_keys"], ensure_ascii=False)
        )
    print("\\u escapes       : %s" % (info["u_escapes"] or "none"))
    print("  ASCII escaped  : %s" % (info["u_escape_ascii"] or "none"))
    print("  hex case       : %s" % (info["u_escape_hex_case"] or "-"))
    print("Simple escapes   : %s" % (info["simple_escapes"] or "none"))
    print("Raw non-ASCII    : %s" % (info["raw_non_ascii"] or "none"))
    print("Layout           : %s" % info["layout"])
    print("Key order:")
    for path, orders in info["key_order"].items():
        for order, count in orders.items():
            print("  %-28s %4d x  %s" % (path, count, order))
    if info["nulls"]:
        print("Null values      : %s" % info["nulls"])
    if info["campi"]:
        print("CampiDinamici (Nome: types / value shapes):")
        for name, entry in info["campi"].items():
            print("  %-20s %s  %s" % (name, entry["types"], entry["shapes"]))


def print_hints(infos):
    """Summarize what the simulator (Flask jsonify) must imitate"""
    esc, case, ascii_esc, raw, slash = Counter(), Counter(), set(), 0, 0
    sorted_keys = True
    for info in infos:
        if info.get("json_error"):
            continue
        esc.update(info["u_escapes"])
        case.update(info["u_escape_hex_case"])
        ascii_esc.update(info["u_escape_ascii"])
        raw += sum(info["raw_non_ascii"].values())
        slash += info["simple_escapes"].get("\\/", 0)
        for orders in info["key_order"].values():
            for order in orders:
                keys = order.split(" , ")
                if keys != sorted(keys):
                    sorted_keys = False
    print("\n=== HINTS for the simulator")
    non_ascii_esc = sum(v for k, v in esc.items() if int(k[2:6], 16) >= 128)
    if raw and not non_ascii_esc:
        print("- Non-ASCII chars sent as raw UTF-8: use app.json.ensure_ascii = False")
    elif non_ascii_esc and not raw:
        print("- Non-ASCII chars sent as \\uXXXX escapes (ensure_ascii = True)")
    elif not raw and not non_ascii_esc:
        print("- No non-ASCII char found: query documents with accented text")
    else:
        print("- Mixed raw / escaped non-ASCII chars: look at u_escapes in detail")
    if case.get("upper") and not case.get("lower"):
        print("- \\u escapes use UPPER case hex (.NET style): Python emits lower case")
    if ascii_esc:
        print("- ASCII chars escaped as \\uXXXX: %s" % ", ".join(sorted(ascii_esc)))
    if slash:
        print("- '/' is escaped as '\\/'")
    print(
        "- Keys are %s (Flask sorts keys by default: app.json.sort_keys)"
        % ("sorted" if sorted_keys else "NOT sorted")
    )


def compare(path_a, path_b):
    with open(path_a) as fd:
        a = json.load(fd)
    with open(path_b) as fd:
        b = json.load(fd)
    keys = ("u_escape_hex_case", "u_escape_ascii", "simple_escapes", "key_order")
    keys += ("nulls", "campi", "layout", "encoding", "bom")
    for label in sorted(set(a) & set(b)):
        for key in keys:
            va, vb = a[label].get(key), b[label].get(key)
            if key == "layout":
                va = {k: bool(v) for k, v in (va or {}).items()}
                vb = {k: bool(v) for k, v in (vb or {}).items()}
            if va != vb:
                print("[%s] %s\n  A: %s\n  B: %s" % (label, key, va, vb))
        ca = (a[label].get("headers") or {}).get("Content-Type")
        cb = (b[label].get("headers") or {}).get("Content-Type")
        if ca != cb:
            print("[%s] Content-Type\n  A: %s\n  B: %s" % (label, ca, cb))


def recupera_documento(doc, archive, archive_in, archive_out):
    """Key of the Recupera request for document doc found by Cerca.

    Real Evolve finds the in archive document by Uid; the sent archive wants
    the document ID ("Indicare l'Id documento" if missing); the out archive
    fails with ID only ("La sequenza non contiene elementi corrispondenti"):
    send both ID and Uid.
    """
    uid = doc.get("Uid") or {
        c.get("Nome"): c.get("Valore") for c in doc.get("CampiDinamici") or []
    }.get("Uid")
    if archive == archive_in:
        return {"CampiDinamici": [{"Nome": "Uid", "Valore": uid}]} if uid else None
    if archive == archive_out:
        if not uid:
            return None
        res = {"CampiDinamici": [{"Nome": "Uid", "Valore": uid}]}
        if doc.get("ID"):
            res["ID"] = doc["ID"]
        return res
    return {"ID": doc["ID"]} if doc.get("ID") else None


# ---------------------------------------------------------------- main
def main(cli_args=None):
    parser = argparse.ArgumentParser(
        prog="probe-evolve",
        description="Read-only probe of an Evolve portal: analyze answer typing",
    )
    parser.add_argument("--url", help="Sender URL (asked if missing)")
    parser.add_argument("--client-id", help="Client ID (asked if missing)")
    parser.add_argument("--company-id", help="IdAzienda (asked if missing)")
    parser.add_argument("--archives", default="1,2,3", help="IdArchivio list")
    parser.add_argument("--archive-in", type=int, default=2, help="inbound archive")
    parser.add_argument("--archive-out", type=int, default=1, help="outbound archive")
    parser.add_argument("--days", type=int, default=30, help="search last # days")
    parser.add_argument("--number", help="search NumeroFattura = NUMBER")
    parser.add_argument(
        "--filter",
        nargs=3,
        action="append",
        metavar=("NAME", "CRITERIO", "VALUE"),
        help="custom filter, repeatable",
    )
    parser.add_argument(
        "--recupera",
        action="store_true",
        help="also Recupera first document of each archive (on inbound archive "
        "the portal may set DataDownload)",
    )
    parser.add_argument(
        "--requests",
        metavar="FILE",
        help="also send the requests of FILE (JSON list of label, action, request;"
        " only Cerca and Recupera)",
    )
    parser.add_argument(
        "--only-requests",
        action="store_true",
        help="with --requests, do not send the standard Cerca of --archives",
    )
    parser.add_argument(
        "--stati",
        action="store_true",
        help="also search out archive by StatoFattura, one Cerca per known state "
        "and final outcome (how real Evolve shows the final outcomes)",
    )
    parser.add_argument(
        "--stato",
        action="append",
        metavar="STATO",
        help="with --stati, one more StatoFattura value to search, repeatable",
    )
    parser.add_argument(
        "--error-probes",
        action="store_true",
        help="also send invalid requests to capture the error answer format",
    )
    parser.add_argument("--timeout", type=int, default=60)
    parser.add_argument(
        "--out-dir",
        default="evolve_probe_%s" % datetime.now().strftime("%Y%m%d_%H%M%S"),
        help="where raw answers and summary.json are saved",
    )
    parser.add_argument("--compare", nargs=2, metavar=("SUMMARY_A", "SUMMARY_B"))
    args = parser.parse_args(cli_args)

    if args.compare:
        compare(*args.compare)
        return 0

    url, client_id, client_key, company_id = ask_credentials(args)
    os.makedirs(args.out_dir, exist_ok=True)
    summary = {}
    infos = []
    todo = build_requests(args, company_id)
    while todo:
        label, action, request = todo.pop(0)
        try:
            response = post(url, action, client_id, client_key, request, args.timeout)
        except requests.exceptions.RequestException as e:
            print("\n=== %s: connection error %s" % (label, e))
            continue
        with open(os.path.join(args.out_dir, label + ".raw"), "wb") as fd:
            fd.write(response.content)
        info, data = analyze(response)
        info["request"] = request
        summary[label] = info
        infos.append(info)
        print_report(label, info)
        if data is not None:
            with open(os.path.join(args.out_dir, label + ".json"), "w") as fd:
                json.dump(strip_bytes(data), fd, ensure_ascii=False, indent=2)
        if (
            args.recupera
            and action == "Cerca"
            and isinstance(data, dict)
            and data.get("Documenti")
        ):
            documento = recupera_documento(
                data["Documenti"][0],
                request["IdArchivio"],
                args.archive_in,
                args.archive_out,
            )
            if documento:
                documento["IdAzienda"] = company_id
                documento["IdArchivio"] = request["IdArchivio"]
                todo.append(
                    (
                        label.replace("cerca", "recupera"),
                        "Recupera",
                        {"Documento": documento, "Recupera": 2},
                    )
                )
    # Forget the key as soon as possible
    client_key = None
    with open(os.path.join(args.out_dir, "summary.json"), "w") as fd:
        json.dump(summary, fd, ensure_ascii=False, indent=2)
    print_hints(infos)
    print("\nRaw answers and summary.json saved in %s" % os.path.abspath(args.out_dir))
    return 0


if __name__ == "__main__":
    sys.exit(main())
