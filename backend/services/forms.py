from base64 import b64decode
from binascii import Error
from datetime import date
from math import isfinite

from ..routes.auth import EMAIL


def validate_answers(form, answers, files=None):
    files = files or {}
    fields = {field["name"]: field for field in form["fields"]}
    errors = {key: "Unknown form field." for key in (answers.keys() | files.keys()) - fields.keys()}
    missing, values = [], {}
    for key, field in fields.items():
        raw = answers.get(key)
        kind = field["type"]
        if kind == "file":
            raw = files.get(key)
        if isinstance(raw, str):
            raw = raw.strip()
        if raw in (None, "") or (kind == "checkbox" and raw is False and field["required"]):
            if field["required"]:
                missing.append(key)
            continue
        try:
            if kind == "number":
                if type(raw) is bool:
                    raise ValueError
                raw = float(raw)
                if not isfinite(raw) or (field["min"] is not None and raw < field["min"]) or (field["max"] is not None and raw > field["max"]):
                    raise ValueError
            elif kind == "date":
                parsed = date.fromisoformat(raw)
                if parsed.isoformat() != raw:
                    raise ValueError
            elif kind in ("radio", "select"):
                if raw not in field["options"]:
                    raise ValueError
            elif kind == "checkbox":
                if type(raw) is not bool:
                    raise ValueError
            elif kind == "file":
                data = b64decode(raw["data"], validate=True)
                name = raw["name"]
                extensions = {"pdf": b"%PDF-", "png": b"\x89PNG\r\n\x1a\n", "jpg": b"\xff\xd8\xff", "jpeg": b"\xff\xd8\xff"}
                prefix = extensions.get(name.rsplit(".", 1)[-1].lower())
                if not prefix or not data.startswith(prefix) or len(data) > 1024 * 1024:
                    raise ValueError
                raw = {"name": name, "data": raw["data"]}
            elif not isinstance(raw, str) or len(raw) > field["max_length"] or (kind == "email" and not EMAIL.fullmatch(raw)):
                raise ValueError
            values[key] = raw
        except (ValueError, TypeError, OverflowError, KeyError, AttributeError, Error):
            errors[key] = "Upload a PDF, PNG or JPEG of up to 1 MB." if kind == "file" else "Enter a valid value."
    for start, end in form["date_ranges"]:
        if start in values and end in values and values[end] < values[start]:
            errors[end] = "End date must be on or after the start date."
    return values, missing, errors


def public_answers(values):
    return {key: ({"name": value["name"]} if isinstance(value, dict) else value)
            for key, value in values.items()}
