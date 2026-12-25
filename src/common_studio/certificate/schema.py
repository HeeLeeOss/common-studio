"""The certificate's schema, written as JSON Schema, and a checker for the part of JSON Schema it uses.

The project has no dependencies, so ``validate_certificate`` reads ``SCHEMA`` itself. It knows ``type``, ``const``,
``enum``, ``required``, ``properties``, ``additionalProperties``, ``minProperties``, ``items``, ``minItems``,
``minLength``, ``pattern`` (matched against the whole text), ``allOf`` and ``if`` with ``then``. A test holds the schema
to these words.

The schema describes shape. That a date is real, a checker a person and a file's hash true is for the writer to see to.
"""

from __future__ import annotations

import re
from typing import Any, Mapping

from ..assets import _ATTRIBUTION, ALLOWED_LICENCES
from ..ingest.sources import RECORDS

CERTIFICATE_SCHEMA_ID = "common-studio/certificate/1"


def _object(properties: dict, optional: tuple[str, ...] = (), **more: Any) -> dict:
    required = [name for name in properties if name not in optional]
    return {"type": "object", "required": required, "properties": properties, **more}


_TEXT = {"type": "string", "pattern": r"[\s\S]*\S[\s\S]*"}  # not blank
_SHA256 = {"type": "string", "pattern": "[0-9a-f]{64}"}
_DATE = {"type": "string", "pattern": r"\s*[0-9]{4}-[0-9]{2}-[0-9]{2}\s*"}

_EVIDENCE = _object({"source": _TEXT, "basis": _TEXT, "checked_at": _DATE, "checker": _TEXT})

_ASSET = _object(
    {
        "path": _TEXT,
        "source": _TEXT,
        "licence": {"enum": sorted(ALLOWED_LICENCES)},
        "basis": _TEXT,
        "checked_at": _DATE,
        "checker": _TEXT,
        "sha256": _SHA256,
        "attribution": _object({"creator": _TEXT, "notice": _TEXT, "modified": {"type": "boolean"}}),
    },
    optional=("basis", "attribution"),
    additionalProperties=False,
    allOf=[
        {"if": {"properties": {"licence": {"enum": sorted(_ATTRIBUTION)}}}, "then": {"required": ["attribution"]}},
        {"if": {"properties": {"licence": {"const": "public-domain"}}}, "then": {"required": ["basis"]}},
    ],
)

_WAIVER = _object({"check": _TEXT, "reason": _TEXT, "bars": {"type": "array"}, "by": {"type": ["string", "null"]}})

_RESULT = _object({
    "schema": _TEXT,
    "stage": _TEXT,
    "arrangement": _TEXT,
    "verdict": {"enum": ["pass", "warn", "waived"]},  # a blocked result clears nothing
    "counts": {"type": "object"},
    "checks": {"type": "array", "items": _object({"check": _TEXT, "severity": _TEXT, "passed": {"type": "boolean"}})},
    "findings": {"type": "array", "items": {"type": "object"}},
    "waivers": {"type": "array", "items": _WAIVER},
})

_FILE = _object({"file": _TEXT, "sha256": _SHA256}, additionalProperties=False)

_ENVIRONMENT = _object({
    name: _TEXT for name in (
        "operating_system", "architecture", "python_implementation", "python_version", "python_build",
        "project_version")
})

SCHEMA: dict = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "title": "Common Studio clearance certificate",
    **_object(
        {
            "schema": {"const": CERTIFICATE_SCHEMA_ID},
            "recording_id": _TEXT,
            "evidence": _object({name: _EVIDENCE for name in RECORDS}, additionalProperties=False),
            "assets": {"type": "array", "items": _ASSET},
            "configuration": {"type": "object", "required": ["seed"], "properties": {"seed": {"type": "integer"}}},
            "environment": _ENVIRONMENT,
            "results": {"type": "array", "minItems": 1, "items": _RESULT},
            "outputs": _object(
                {
                    "master": _FILE,
                    "midi": _FILE,
                    "stems": {"type": "object", "minProperties": 1, "additionalProperties": _FILE},
                },
                additionalProperties=False,
            ),
        },
        additionalProperties=False,
    ),
}

_TYPES = {
    "object": lambda v: isinstance(v, Mapping),
    "array": lambda v: isinstance(v, list),
    "string": lambda v: isinstance(v, str),
    "boolean": lambda v: isinstance(v, bool),
    "integer": lambda v: isinstance(v, int) and not isinstance(v, bool),
    "null": lambda v: v is None,
}


def _problems(value: Any, schema: Mapping[str, Any], where: str) -> list[str]:
    """What is wrong with ``value``. Messages name places in the schema's terms and never quote a value."""
    at = where or "the certificate"
    if "type" in schema:
        allowed = schema["type"] if isinstance(schema["type"], list) else [schema["type"]]
        if not any(_TYPES[name](value) for name in allowed):
            return [f"{at} must be of type {' or '.join(allowed)}"]
    found = []
    if "const" in schema and value != schema["const"]:
        found.append(f"{at} must be {schema['const']!r}")
    if "enum" in schema and value not in schema["enum"]:
        found.append(f"{at} must be one of {', '.join(map(repr, schema['enum']))}")
    if isinstance(value, str):
        if len(value) < schema.get("minLength", 0) or \
                ("pattern" in schema and not re.fullmatch(schema["pattern"], value)):
            found.append(f"{at} is blank or not in the form asked for")
    elif isinstance(value, list):
        if len(value) < schema.get("minItems", 0):
            found.append(f"{at} must not be empty")
        if "items" in schema:
            for index, item in enumerate(value):
                found += _problems(item, schema["items"], f"{where}[{index}]")
    elif isinstance(value, Mapping):
        if len(value) < schema.get("minProperties", 0):
            found.append(f"{at} must not be empty")
        found += [f"{at} lacks {name}" for name in schema.get("required", ()) if name not in value]
        properties, others = schema.get("properties", {}), schema.get("additionalProperties", True)
        for name, item in value.items():
            inner = f"{where}.{name}" if where else str(name)
            if name in properties:
                found += _problems(item, properties[name], inner)
            elif others is False:
                found.append(f"{at} has a field the schema does not know")
            elif others is not True:
                found += _problems(item, others, inner)
    for part in schema.get("allOf", ()):
        found += _problems(value, part, where)
    if "if" in schema and not _problems(value, schema["if"], where):
        found += _problems(value, schema["then"], where)
    return found


def validate_certificate(document: Any) -> list[str]:
    """The problems a certificate has against ``SCHEMA``; an empty list when it fits."""
    return _problems(document, SCHEMA, "")
