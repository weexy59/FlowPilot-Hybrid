from datetime import datetime, timezone
from uuid import uuid4

from ..extensions import db


def identifier():
    return str(uuid4())


def now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def stamp(value):
    return value.isoformat(timespec="seconds") + "Z" if value else None


class Entity:
    id = db.Column(db.String(36), primary_key=True, default=identifier)
    created_at = db.Column(db.DateTime, nullable=False, default=now)


def ref(table, nullable=False, index=True):
    return db.Column(db.String(36), db.ForeignKey(f"{table}.id"), nullable=nullable, index=index)
