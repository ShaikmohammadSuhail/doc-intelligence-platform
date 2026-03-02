import json
import os
import re

TEMPLATE_DIR = "./templates"
_PAN_CATEGORIES = {"P", "C", "H", "F", "A", "T", "B", "L", "J", "G"}


def _load_template_by_id(template_id: str) -> dict:
    for root, _, files in os.walk(TEMPLATE_DIR):
        for fname in files:
            if fname.endswith(".json"):
                try:
                    with open(os.path.join(root, fname)) as f:
                        tmpl = json.load(f)
                    if tmpl.get("template_id") == template_id:
                        return tmpl
                except Exception:
                    pass
    return {}


def _validate_pan_semantics(pan: str, full_name: str) -> list[str]:
    flags: list[str] = []
    p = (pan or "").strip().upper()
    if not re.fullmatch(r"[A-Z]{5}[0-9]{4}[A-Z]", p):
        flags.append("INVALID_PAN_FORMAT")
        return flags
    if p[3] not in _PAN_CATEGORIES:
        flags.append("INVALID_PAN_CATEGORY_CHAR")
    if p[3] == "P":
        # For individuals, 5th char should match surname initial when name is present.
        words = [w for w in re.sub(r"[^A-Za-z ]", " ", (full_name or "").upper()).split() if w]
        if words:
            surname_initial = words[-1][0]
            if p[4] != surname_initial:
                flags.append("PAN_SURNAME_INITIAL_MISMATCH")
    return flags


def validate_fields(mapped_fields: dict, template_id: str) -> dict:
    try:
        tmpl = _load_template_by_id(template_id)
        if not tmpl:
            return {
                "validation_results": {},
                "overall_valid": False,
                "flags": ["TEMPLATE_NOT_FOUND"],
            }

        validation_results = {}
        flags = []
        central_mapping = tmpl.get("central_mapping", {})

        for field_name, field_def in tmpl.get("fields", {}).items():
            central_key = central_mapping.get(field_name, field_name)
            value = str(mapped_fields.get(central_key, ""))
            required = field_def.get("required", False)
            regex = field_def.get("regex", "")

            if required and not value:
                flags.append(f"MISSING_REQUIRED_{field_name}")
                validation_results[field_name] = {
                    "valid": False,
                    "value": value,
                    "reason": "required field missing",
                }
            elif value and not re.search(regex, value):
                flags.append(f"INVALID_FORMAT_{field_name}")
                validation_results[field_name] = {
                    "valid": False,
                    "value": value,
                    "reason": "regex mismatch",
                }
            else:
                validation_results[field_name] = {
                    "valid": True,
                    "value": value,
                    "reason": "ok",
                }

        if template_id == "central::pan_v1":
            pan_value = str(mapped_fields.get("document_number", "")).upper().strip()
            full_name = str(mapped_fields.get("full_name", "")).strip()
            pan_flags = _validate_pan_semantics(pan_value, full_name)
            if pan_flags:
                flags.extend(pan_flags)
                validation_results["pan_number"] = {
                    "valid": False,
                    "value": pan_value,
                    "reason": ", ".join(pan_flags),
                }

        return {
            "validation_results": validation_results,
            "overall_valid": len(flags) == 0,
            "flags": flags,
        }
    except Exception as e:
        return {
            "validation_results": {},
            "overall_valid": False,
            "flags": [str(e)],
        }


if __name__ == "__main__":
    sample_fields = {
        "full_name": "RAJESH KUMAR",
        "parent_guardian_name": "SURESH KUMAR",
        "date_of_birth": "01/01/1985",
        "document_number": "AABCD1234E",
    }
    print(validate_fields(sample_fields, "central::pan_v1"))
