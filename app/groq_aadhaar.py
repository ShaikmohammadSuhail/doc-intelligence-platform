"""
groq_aadhaar.py — LLM-primary field extraction for Aadhaar cards.

Uses Groq Llama-3.3-70B to intelligently parse noisy OCR text and identify:
  name, dob, gender, aadhaar_number

The LLM understands context (e.g. "VERILY IDENTITY" is boilerplate, not a name)
and handles OCR garbling much better than pure regex on low-quality images.
"""

from __future__ import annotations

import json
import os
import re


# ── Regex helpers used for post-processing / fallback ─────────────────────────

_DOB_RE = re.compile(r'\b(\d{2})[/\-\.](\d{2})[/\-\.](\d{4})\b')
_AADHAAR_RE = re.compile(
    r'(?<!\d)([2-9][0-9]{3}[\s]?[0-9]{4}[\s]?[0-9]{4})(?!\d)'
)
_MASKED_RE = re.compile(
    r'(?:XXXX|xxxx|\*{4})[\s]?(?:XXXX|xxxx|\*{4})[\s]?(\d{4})'
)


def _parse_groq_json(raw: str) -> dict:
    """Extract JSON from Groq's response, stripping markdown fences."""
    text = raw.strip()
    # Strip ```json ... ``` or ``` ... ``` fences
    if text.startswith("```"):
        parts = text.split("```")
        # parts[1] contains the fenced block
        text = parts[1].lstrip("json").strip() if len(parts) > 1 else text
    # Find first { ... } block
    m = re.search(r'\{.*\}', text, re.DOTALL)
    if m:
        text = m.group(0)
    return json.loads(text)


def _clean_aadhaar(raw: str) -> str:
    """Normalize Aadhaar number: remove spaces/dashes, return 12-digit string."""
    return re.sub(r'[\s\-]', '', str(raw))


_SYSTEM_PROMPT = """\
You are an expert Aadhaar card field extractor.
Aadhaar cards are issued by UIDAI (Unique Identification Authority of India).

Rules you MUST follow:
1. Extract ONLY the cardholder's personal details — NOT boilerplate or organisation text.
2. NAME: The person's own name printed on the card.
   - NEVER return organisation names like "UNIQUE IDENTIFICATION AUTHORITY", "GOVERNMENT OF INDIA", "UIDAI".
   - NEVER return phrases like "VERILY IDENTITY", "AADHAAR IS A PROOF", "INFORMATION ENROLMENT".
   - The name is typically 2-4 words (e.g. "SUNPAL SINGH", "RAMESH KUMAR").
   - Ignore relationship indicators: W/O = Wife Of, S/O = Son Of, D/O = Daughter Of.
3. DOB: Date of birth in DD/MM/YYYY format. Look for a date near the word "DOB" or "Date of Birth".
4. GENDER: Exactly one of "Male", "Female", or "Transgender".
5. AADHAAR_NUMBER: 12-digit number (may be space-separated like "7169 7231 5846").
   - If masked (showing only last 4 digits like "XXXX XXXX 5846"), return the masked form.
6. If a field cannot be confidently determined, return an empty string "" for that field.

Return ONLY a valid JSON object — nothing else:
{
  "name": "<cardholder name>",
  "dob": "<DD/MM/YYYY>",
  "gender": "<Male|Female|Transgender>",
  "aadhaar_number": "<12-digit number or masked>"
}
"""


def extract_aadhaar_with_groq(ocr_text: str) -> dict:
    """
    Use Groq Llama-3.3-70B as the primary field extractor for Aadhaar OCR text.

    Returns a dict with keys: name, dob, gender, aadhaar_number.
    Each value is a dict: {"value": str, "confidence": float, "source": "groq"}.
    On failure returns an empty skeleton.
    """
    skeleton = {
        "name":           {"value": "", "confidence": 0.0, "source": "groq_failed"},
        "dob":            {"value": "", "confidence": 0.0, "source": "groq_failed"},
        "gender":         {"value": "", "confidence": 0.0, "source": "groq_failed"},
        "aadhaar_number": {"value": "", "confidence": 0.0, "source": "groq_failed"},
    }

    api_key = os.environ.get("GROQ_API_KEY", "").strip()
    if not api_key:
        print("[groq_aadhaar] GROQ_API_KEY not set — skipping")
        return skeleton

    try:
        from groq import Groq

        client = Groq(api_key=api_key)

        # Truncate to keep tokens reasonable (Aadhaar OCR is usually < 2000 chars)
        text_block = ocr_text[:2500]

        response = client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=[
                {"role": "system", "content": _SYSTEM_PROMPT},
                {"role": "user",   "content": f"OCR TEXT:\n{text_block}"},
            ],
            temperature=0.0,
            max_tokens=200,
        )

        raw = response.choices[0].message.content
        print(f"[groq_aadhaar] Raw response: {raw[:300]}")

        fields = _parse_groq_json(raw)

        result = {}

        # Name
        name_val = str(fields.get("name", "")).strip().upper()
        result["name"] = {
            "value":      name_val,
            "confidence": 0.88 if name_val else 0.0,
            "source":     "groq",
        }

        # DOB — validate format
        dob_raw = str(fields.get("dob", "")).strip()
        dob_m = _DOB_RE.search(dob_raw)
        dob_val = f"{dob_m.group(1)}/{dob_m.group(2)}/{dob_m.group(3)}" if dob_m else ""
        result["dob"] = {
            "value":      dob_val,
            "confidence": 0.92 if dob_val else 0.0,
            "source":     "groq",
        }

        # Gender — normalise
        gender_raw = str(fields.get("gender", "")).strip().lower()
        if "female" in gender_raw:
            gender_val = "Female"
        elif "male" in gender_raw:
            gender_val = "Male"
        elif "transgender" in gender_raw or "other" in gender_raw:
            gender_val = "Transgender"
        else:
            gender_val = ""
        result["gender"] = {
            "value":      gender_val,
            "confidence": 0.92 if gender_val else 0.0,
            "source":     "groq",
        }

        # Aadhaar number — clean and validate length
        aadhaar_raw = str(fields.get("aadhaar_number", "")).strip()
        clean_num = _clean_aadhaar(aadhaar_raw)
        # Accept 12-digit full number or masked XXXX XXXX NNNN
        if re.match(r'^[2-9]\d{11}$', clean_num):
            aadhaar_val = f"{clean_num[:4]} {clean_num[4:8]} {clean_num[8:]}"
            aadhaar_conf = 0.95
        elif _MASKED_RE.search(aadhaar_raw):
            aadhaar_val = aadhaar_raw  # keep as-is (masked)
            aadhaar_conf = 0.85
        elif len(clean_num) == 12:
            # Starts with 0 or 1 — might be OCR artefact; store but lower confidence
            aadhaar_val = f"{clean_num[:4]} {clean_num[4:8]} {clean_num[8:]}"
            aadhaar_conf = 0.60
        else:
            # Groq gave something weird — try regex on full OCR text as rescue
            m = _AADHAAR_RE.search(ocr_text)
            if m:
                raw_num = _clean_aadhaar(m.group(1))
                aadhaar_val  = f"{raw_num[:4]} {raw_num[4:8]} {raw_num[8:]}"
                aadhaar_conf = 0.75
            else:
                aadhaar_val  = ""
                aadhaar_conf = 0.0

        result["aadhaar_number"] = {
            "value":      aadhaar_val,
            "confidence": aadhaar_conf,
            "source":     "groq",
        }

        print(
            f"[groq_aadhaar] Extracted ->"
            f" name='{result['name']['value']}'"
            f" dob='{result['dob']['value']}'"
            f" gender='{result['gender']['value']}'"
            f" aadhaar='{result['aadhaar_number']['value']}'"
        )
        return result

    except Exception as exc:
        print(f"[groq_aadhaar] Extraction failed: {exc}")
        return skeleton


def merge_with_regex(groq_result: dict, regex_result: dict) -> dict:
    """
    Merge Groq (primary) and regex (fallback) results.
    Prefer Groq unless its value is empty, then use regex.
    """
    merged = {}
    for field in ("name", "dob", "gender", "aadhaar_number", "vid"):
        groq_val  = groq_result.get(field, {}).get("value", "")
        regex_val = regex_result.get(field, {}).get("value", "")
        if groq_val:
            merged[field] = groq_result[field]
        elif regex_val:
            merged[field] = regex_result[field]
        else:
            merged[field] = {"value": "", "confidence": 0.0, "source": "none"}
    return merged


if __name__ == "__main__":
    import sys

    sample_text = sys.stdin.read() if not sys.stdin.isatty() else (
        "Aadhaar Is A Proof Of Identity Not Of Citizenship "
        "Sunpal Singh 28/12/1991 Male 7169 7231 5846"
    )
    out = extract_aadhaar_with_groq(sample_text)
    print(json.dumps(out, indent=2, ensure_ascii=False))
