"""Bounded incomplete-request declaration inventory; not evidence qualification."""
from dataclasses import dataclass
from hashlib import sha256
from .interpretation import interpret, parse, walk
from ..domain.schemas import ParameterRecord

@dataclass(frozen=True, slots=True)
class Declaration:
    path: str
    record_json: str
    record_sha256: str

@dataclass(frozen=True, slots=True)
class Inventory:
    input_sha256: str
    missing: tuple[str, ...]
    errors: tuple[str, ...]
    declarations: tuple[Declaration, ...]
    property_resolution: str = 'NOT_AUTHORIZED'
    experimental_validity: str = 'NOT_VALIDATED'
    predictive_authorized: bool = False


def inventory(raw, fmt='json'):
    result = interpret(raw, fmt)
    entries = []
    errors = list(result.errors)
    if not errors and result.input_format in ('json', 'yaml', 'typed'):
        try:
            data = parse(result.original_input, 'json' if result.input_format == 'typed' else result.input_format)
            for path, obj in walk(data):
                if isinstance(obj, dict) and {'name', 'quantity', 'evidence'} <= obj.keys():
                    p = ParameterRecord.from_dict(obj)
                    record = p.to_json()
                    entries.append(Declaration(path, record, sha256(record.encode()).hexdigest()))
        except (ValueError, TypeError, KeyError, OverflowError, RecursionError) as exc:
            errors.append(str(exc))
            entries.clear()
    return Inventory(sha256(result.original_input.encode()).hexdigest(), result.missing, tuple(errors), tuple(entries))
