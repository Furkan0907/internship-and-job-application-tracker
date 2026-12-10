"""Input validation for application records."""

from datetime import date

STATUSES = ("applied", "interview", "offer", "rejected", "withdrawn")
LIMITS = {"company": 100, "position": 100, "notes": 2000}


class ValidationError(Exception):
    def __init__(self, fields: dict[str, str]):
        super().__init__("Invalid input")
        self.fields = fields


def _text(payload, name, errors, required):
    value = payload.get(name)
    if value is None or value == "":
        if required:
            errors[name] = "Required."
        return ""
    if not isinstance(value, str):
        errors[name] = "Must be text."
        return ""
    value = value.strip()
    if required and not value:
        errors[name] = "Required."
    elif len(value) > LIMITS[name]:
        errors[name] = f"At most {LIMITS[name]} characters."
    return value


def clean_application(payload) -> dict:
    """Return only the editable fields, validated. Unknown fields are dropped."""
    if not isinstance(payload, dict):
        raise ValidationError({"body": "Expected a JSON object."})

    errors: dict[str, str] = {}
    cleaned = {
        "company": _text(payload, "company", errors, required=True),
        "position": _text(payload, "position", errors, required=True),
        "notes": _text(payload, "notes", errors, required=False),
    }

    status = payload.get("status")
    if status not in STATUSES:
        errors["status"] = f"One of: {', '.join(STATUSES)}."
    cleaned["status"] = status

    applied = payload.get("appliedDate")
    try:
        if not isinstance(applied, str) or len(applied) != 10:
            raise ValueError
        date.fromisoformat(applied)
    except ValueError:
        errors["appliedDate"] = "Date in YYYY-MM-DD format."
    cleaned["appliedDate"] = applied

    if errors:
        raise ValidationError(errors)
    return cleaned
