import json
import os
import re


_NAME_BLACKLIST = {
    "INCOME", "TAX", "DEPARTMENT", "GOVERNMENT", "INDIA", "PERMANENT",
    "ACCOUNT", "NUMBER", "CARD", "PAN", "NAME", "FATHER", "DATE", "BIRTH", "OF",
}


def _valid_name(value: str) -> bool:
    txt = re.sub(r"\s+", " ", value.strip().upper())
    if not re.fullmatch(r"[A-Z ]{3,60}", txt):
        return False
    words = [w for w in txt.split() if w]
    if len(words) < 2 or len(words) > 5:
        return False
    return not any(w in _NAME_BLACKLIST for w in words)


def _normalize_dob(value: str) -> str:
    m = re.search(r"\b(\d{2})[\s:/\-.](\d{2})[\s:/\-.](\d{4})\b|\b(\d{4})[\s:/\-.](\d{2})[\s:/\-.](\d{2})\b", value or "")
    if not m:
        return ""
    g = m.groups()
    if g[0]:
        return f"{g[0]}/{g[1]}/{g[2]}"
    return f"{g[5]}/{g[4]}/{g[3]}"


def _normalize_pan(value: str) -> str:
    raw = re.sub(r"[^A-Z0-9]", "", (value or "").upper())
    if len(raw) < 10:
        return ""
    alpha_map = str.maketrans({"0": "O", "1": "I", "2": "Z", "5": "S", "8": "B"})
    digit_map = str.maketrans({"O": "0", "Q": "0", "D": "0", "I": "1", "L": "1", "Z": "2", "S": "5", "B": "8"})
    for i in range(len(raw) - 9):
        c = raw[i:i + 10]
        fixed = c[:5].translate(alpha_map) + c[5:9].translate(digit_map) + c[9:].translate(alpha_map)
        if re.fullmatch(r"[A-Z]{5}[0-9]{4}[A-Z]", fixed):
            return fixed
    return ""


def _extract_json_object(text: str) -> dict:
    try:
        return json.loads(text)
    except Exception:
        pass
    match = re.search(r"\{[\s\S]*\}", text or "")
    if not match:
        return {}
    try:
        return json.loads(match.group(0))
    except Exception:
        return {}


def _groq_chat(prompt: str, temperature: float = 0.1) -> dict:
    try:
        from groq import Groq

        api_key = os.environ.get("GROQ_API_KEY", "").strip()
        if not api_key:
            return {"ok": False, "content": "", "error": "missing_groq_api_key"}
        client = Groq(api_key=api_key)
        response = client.chat.completions.create(
            model="llama3-70b-8192",
            temperature=temperature,
            messages=[{"role": "user", "content": prompt}],
        )
        content = response.choices[0].message.content if response.choices else ""
        return {"ok": True, "content": content or "", "error": None}
    except Exception as exc:
        return {"ok": False, "content": "", "error": str(exc)}


def clean_pan_ocr_with_llm(ocr_text: str) -> dict:
    prompt = (
        "This is OCR output from an Indian PAN card. Clean up OCR errors and return "
        "only: Name, Father Name, DOB, PAN Number in JSON. Raw text: "
        f"{ocr_text}"
    )
    result = _groq_chat(prompt, temperature=0.0)
    if not result["ok"]:
        return {"fields": {}, "raw": "", "error": result["error"]}
    fields = _extract_json_object(result["content"])
    return {"fields": fields if isinstance(fields, dict) else {}, "raw": result["content"], "error": None}


def apply_llm_pan_corrections(extraction: dict, llm_fields: dict) -> dict:
    try:
        field_map = {
            "Name": "name",
            "Father Name": "father_name",
            "DOB": "dob",
            "PAN Number": "pan_number",
        }
        central_map = {
            "name": "full_name",
            "father_name": "parent_guardian_name",
            "dob": "date_of_birth",
            "pan_number": "document_number",
        }
        extracted = extraction.get("extracted_fields", {})
        mapped = extraction.get("mapped_fields", {})
        used = []
        for llm_key, internal_key in field_map.items():
            candidate = str(llm_fields.get(llm_key, "")).strip()
            if internal_key in {"name", "father_name"}:
                if not _valid_name(candidate):
                    continue
                candidate = re.sub(r"\s+", " ", candidate.upper())
            elif internal_key == "dob":
                candidate = _normalize_dob(candidate)
                if not candidate:
                    continue
            elif internal_key == "pan_number":
                candidate = _normalize_pan(candidate)
                if not candidate:
                    continue
            current = extracted.get(internal_key, {"value": "", "confidence": 0.0})
            cur_value = str(current.get("value", "")).strip()
            cur_conf = float(current.get("confidence", 0.0) or 0.0)
            if candidate and (not cur_value or cur_conf < 0.8):
                extracted[internal_key] = {
                    "value": candidate,
                    "confidence": max(cur_conf, 0.82),
                    "source": "llm_cleanup",
                }
                mapped[central_map[internal_key]] = candidate
                used.append(internal_key)
        extraction["extracted_fields"] = extracted
        extraction["mapped_fields"] = mapped
        return {"extraction": extraction, "updated_fields": used, "error": None}
    except Exception as exc:
        return {"extraction": extraction, "updated_fields": [], "error": str(exc)}


def llm_validation_verdict(fields: dict) -> dict:
    prompt = (
        "Given these extracted fields from a PAN card: "
        f"{json.dumps(fields, ensure_ascii=True)}\n"
        "Are these valid? Give a one-sentence human-readable verdict "
        "and APPROVE/REVIEW/REJECT decision. "
        "Format exactly as JSON with keys: verdict, decision."
    )
    result = _groq_chat(prompt, temperature=0.0)
    if not result["ok"]:
        return {"verdict": "LLM unavailable", "decision": "REVIEW", "error": result["error"]}
    data = _extract_json_object(result["content"])
    verdict = str(data.get("verdict", "")).strip() if isinstance(data, dict) else ""
    decision = str(data.get("decision", "REVIEW")).strip().upper() if isinstance(data, dict) else "REVIEW"
    if decision not in {"APPROVE", "REVIEW", "REJECT"}:
        decision = "REVIEW"
    if not verdict:
        verdict = (result["content"] or "LLM response unavailable").strip()
    return {"verdict": verdict, "decision": decision, "error": None}


def extract_pan_fields_with_llm(ocr_text: str) -> dict:
    """
    Use LLM to extract PAN fields from OCR text.
    This is a fallback when rule-based extraction fails.
    """
    prompt = (
        "Extract information from this PAN card OCR text. "
        "The OCR may contain errors, Hindi text, and garbage. "
        "Return ONLY valid English names and a properly formatted PAN number.\n\n"
        "Rules:\n"
        "1. Name should be 2-4 English words, max 30 characters\n"
        "2. Father Name should be 2-4 English words, max 30 characters\n"
        "3. PAN Number must be exactly 10 chars: 5 letters + 4 digits + 1 letter\n"
        "4. DOB should be DD/MM/YYYY format\n"
        "5. If a field is unclear or garbage, return empty string\n\n"
        "OCR Text:\n"
        f"{ocr_text}\n\n"
        "Return JSON with keys: name, father_name, pan_number, dob"
    )
    
    result = _groq_chat(prompt, temperature=0.1)
    if not result["ok"]:
        return {"fields": {}, "error": result["error"]}
    
    fields = _extract_json_object(result["content"])
    if not isinstance(fields, dict):
        return {"fields": {}, "error": "invalid_response_format"}
    
    # Validate and normalize
    cleaned = {}
    
    # Clean name
    name = fields.get("name", "")
    if name and len(name) <= 30 and re.match(r'^[A-Za-z\s]{3,30}$', name):
        words = name.split()
        if len(words) >= 2:
            cleaned["name"] = " ".join(word.capitalize() for word in words)
    
    # Clean father name
    father = fields.get("father_name", "")
    if father and len(father) <= 30 and re.match(r'^[A-Za-z\s]{3,30}$', father):
        words = father.split()
        if len(words) >= 2:
            cleaned["father_name"] = " ".join(word.capitalize() for word in words)
    
    # Clean PAN
    pan = fields.get("pan_number", "").upper().replace(" ", "")
    if re.match(r'^[A-Z]{5}[0-9]{4}[A-Z]$', pan):
        cleaned["pan_number"] = pan
    
    # Clean DOB
    dob = fields.get("dob", "")
    dob_match = re.search(r'(\d{2})[/\-](\d{2})[/\-](\d{4})', dob)
    if dob_match:
        cleaned["dob"] = f"{dob_match.group(1)}/{dob_match.group(2)}/{dob_match.group(3)}"
    
    return {"fields": cleaned, "raw": result["content"], "error": None}
