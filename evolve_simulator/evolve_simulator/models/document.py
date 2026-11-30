# -*- coding: utf-8 -*-
# Copyright 2026 Zeroincombenze srls <https://www.zeroincombenze.it>
# License LGPL-3.0-or-later (https://www.gnu.org/licenses/lgpl).
import uuid
from base64 import b64decode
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
    "DataRicezione",
)


def fmt_datetime(value):
    return value.strftime(DATETIME_FMT) if value else None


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
    xml_valid = Column(Boolean, default=True)
    loaded_at = Column(DateTime, default=datetime.now)
    sdi_state = Column(String(128))
    invoice_state = Column(String(128))
    note = Column(Text)
    sdi_id = Column(Integer)
    received_at = Column(DateTime)
    downloaded_at = Column(DateTime)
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

    def campi_dinamici(self, inbound=False, extra=True):
        """Evolve dynamic fields, as returned by Cerca / Salva / Recupera.

        inbound: in archive document, fields and order of the real Evolve;
        extra: with inbound, append the other simulator fields after them.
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
            ("DataDownload", fmt_datetime(self.downloaded_at)),
            ("Note", self.note),
        ]
        if inbound:
            known = dict(values)
            known.update(self.inbound_values())
            values = [(k, known[k]) for k in INBOUND_FIELDS]
            if extra:
                values += [(k, v) for k, v in known.items() if k not in INBOUND_FIELDS]
        return [{"Nome": k, "Valore": v} for k, v in values if v is not None]

    def to_evolve(self, inbound=False, extra=True):
        # Same keys, in the same order, of the real Evolve answer
        return {
            "CampiDinamici": self.campi_dinamici(inbound=inbound, extra=extra),
            "ID": self.id,
            "IdAzienda": self.company_id,
            "IdArchivio": self.archive,
        }

    def to_file(self):
        return {
            "Nome": self.file_name,
            "Bytes": self.file_bytes,
            "MimeType": "text/xml",
            "Extension": (self.file_name or ".XML").split(".")[-1].upper(),
            "Hash": self.file_hash,
        }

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
            "downloaded_at": fmt_datetime(self.downloaded_at),
            "step": self.step,
            "next_step_at": fmt_datetime(self.next_step_at),
            "outcome": self.outcome,
        }
