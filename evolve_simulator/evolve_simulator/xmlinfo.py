# -*- coding: utf-8 -*-
# Copyright 2026 Zeroincombenze srls <https://www.zeroincombenze.it>
# License LGPL-3.0-or-later (https://www.gnu.org/licenses/lgpl).
"""Minimal FatturaPA reader: document type, number and date; e-bill parties"""

import re
import xml.etree.ElementTree as ET
from decimal import Decimal, InvalidOperation


def _local(tag):
    return tag.rsplit("}", 1)[-1]


def parse_invoice(content, file_name=""):
    """Return dict(valid, td, number, date) of a FatturaPA xml content.

    Signed files (.p7m) cannot be read and are assumed valid.
    """
    res = {"valid": True, "td": None, "number": None, "date": None}
    if (file_name or "").lower().endswith(".p7m"):
        return res
    try:
        root = ET.fromstring(content)
    except ET.ParseError:
        res["valid"] = False
        return res
    if _local(root.tag) != "FatturaElettronica":
        res["valid"] = False
        return res
    for elem in root.iter():
        if _local(elem.tag) == "DatiGeneraliDocumento":
            for child in elem:
                name = _local(child.tag)
                if name == "TipoDocumento":
                    res["td"] = (child.text or "").strip()
                elif name == "Numero":
                    res["number"] = (child.text or "").strip()
                elif name == "Data":
                    res["date"] = (child.text or "").strip()
            break
    return res


def normalize_date(value):
    """Return value as "%Y-%m-%dT%H:%M:%S" (Odoo sends "%Y-%m-%d")"""
    if not value:
        return None
    value = str(value).strip().replace(" ", "T")
    if len(value) == 10:
        value += "T00:00:00"
    return value[:19]


P7M_XML_RE = re.compile(
    rb"(?:<\?xml[^>]*\?>\s*)?<([\w.-]+:)?FatturaElettronica\b.*?"
    rb"</([\w.-]+:)?FatturaElettronica>",
    re.S,
)


def extract_xml(content, file_name=""):
    """Return the xml content; signed files (.p7m) are cut out of the envelope.

    A signed file with the xml split in chunks (BER indefinite length) cannot be
    read and returns None.
    """
    if not (file_name or "").lower().endswith(".p7m") and not content.startswith(
        b"\x30"
    ):
        return content
    match = P7M_XML_RE.search(content)
    return match.group(0) if match else None


def _find(node, *path):
    """First descendant of node following the local names in path"""
    for name in path:
        if node is None:
            return None
        node = next((c for c in node if _local(c.tag) == name), None)
    return node


def _text(node, *path):
    node = _find(node, *path)
    if node is None:
        return None
    return (node.text or "").strip() or None


def _party(header, role):
    """Name and VAT (IdPaese, IdCodice) of CedentePrestatore / Cessionario"""
    anagrafici = _find(header, role, "DatiAnagrafici")
    name = _text(anagrafici, "Anagrafica", "Denominazione")
    if not name:
        name = " ".join(
            x
            for x in (
                _text(anagrafici, "Anagrafica", "Nome"),
                _text(anagrafici, "Anagrafica", "Cognome"),
            )
            if x
        )
    return (
        name or None,
        _text(anagrafici, "IdFiscaleIVA", "IdPaese"),
        _text(anagrafici, "IdFiscaleIVA", "IdCodice"),
    )


def parse_inbound(content, file_name=""):
    """Return the dynamic fields Evolve shows for a received e-bill.

    Keys as Evolve CampiDinamici; missing values are None. Imponibile is the
    sum of DatiRiepilogo/ImponibileImporto of every body, Iva the sum of
    DatiRiepilogo/Imposta, Totale Imponibile + Iva, as Decimal (out archive
    shows Iva and Totale too).
    """

    res = dict.fromkeys(
        (
            "Mittente",
            "MittentePartitaIva",
            "Destinatario",
            "DestinatarioPartitaIva",
            "CodiceUfficio",
            "Imponibile",
            "Iva",
            "Totale",
            "Valuta",
        )
    )
    xml = extract_xml(content or b"", file_name)
    if not xml:
        return res
    try:
        root = ET.fromstring(xml)
    except ET.ParseError:
        return res
    header = _find(root, "FatturaElettronicaHeader")
    name, _country, vat = _party(header, "CedentePrestatore")
    res["Mittente"], res["MittentePartitaIva"] = name, vat
    name, country, vat = _party(header, "CessionarioCommittente")
    res["Destinatario"] = name
    # Real Evolve: sender VAT without country code, recipient VAT with it
    res["DestinatarioPartitaIva"] = (country or "") + vat if vat else None
    res["CodiceUfficio"] = _text(header, "DatiTrasmissione", "CodiceDestinatario")
    total = tax = None
    for body in root:
        if _local(body.tag) != "FatturaElettronicaBody":
            continue
        if not res["Valuta"]:
            res["Valuta"] = _text(
                body, "DatiGenerali", "DatiGeneraliDocumento", "Divisa"
            )
        beni = _find(body, "DatiBeniServizi")
        for riepilogo in beni if beni is not None else []:
            if _local(riepilogo.tag) != "DatiRiepilogo":
                continue
            try:
                amount = Decimal(_text(riepilogo, "ImponibileImporto") or "")
            except InvalidOperation:
                continue
            total = (total or Decimal(0)) + amount
            try:
                tax = (tax or Decimal(0)) + Decimal(_text(riepilogo, "Imposta") or "")
            except InvalidOperation:
                pass
    if total is not None:
        res["Imponibile"] = total.quantize(Decimal("0.01"))
        res["Iva"] = (tax or Decimal(0)).quantize(Decimal("0.01"))
        res["Totale"] = res["Imponibile"] + res["Iva"]
    return res
