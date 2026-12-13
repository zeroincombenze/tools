# -*- coding: utf-8 -*-
# Copyright 2026 Zeroincombenze srls <https://www.zeroincombenze.it>
# License LGPL-3.0-or-later (https://www.gnu.org/licenses/lgpl).
from contextlib import contextmanager

from flask import current_app
from sqlalchemy import inspect, text

from .db import Base, make_engine, make_session
from .call import Call
from .client import Client
from .document import Document

__all__ = ["Base", "Call", "Client", "Document", "init_db", "session_scope"]


def init_db(database_url):
    engine = make_engine(database_url)
    SessionLocal = make_session(engine)
    Base.metadata.create_all(bind=engine)
    add_missing_columns(engine)
    return engine, SessionLocal


def add_missing_columns(engine):
    """create_all does not alter existing tables: add columns of new versions"""
    inspector = inspect(engine)
    with engine.begin() as conn:
        for table in Base.metadata.sorted_tables:
            existing = {c["name"] for c in inspector.get_columns(table.name)}
            for column in table.columns:
                if column.name not in existing:
                    conn.execute(
                        text(
                            "ALTER TABLE %s ADD COLUMN %s %s"
                            % (
                                table.name,
                                column.name,
                                column.type.compile(engine.dialect),
                            )
                        )
                    )


@contextmanager
def session_scope():
    """Database session of the current Flask app"""
    db = current_app.extensions["evolve_simulator"]["session"]()
    try:
        yield db
    finally:
        db.close()
