import re

HEADER_WORDS = {
    'INCOME', 'TAX', 'DEPARTMENT', 'GOVT', 'GOVERNMENT',
    'INDIA', 'OF', 'PERMANENT', 'ACCOUNT', 'NUMBER', 'CARD',
    'PAN', 'G', 'आयकर', 'विभाग', 'भारत', 'सरकार',
    'स्थायी', 'लेखा', 'संख्या', 'कार्ड', 'COVT', 'INDLA'
}

LABEL_WORDS = {
    'name', 'naam', 'नाम', 'father', "father's", "father5",
    'father 5 name', "father's name", 'fathers name',
    'पिता', 'date', 'of', 'birth', 'जन्म', 'की', 'नारीख',
    'तारीख', 'dob', 'oale', 'binth', 'signature', 'नाम/'
}

PAN_PATTERN = re.compile(r'^[A-Z]{5}[0-9]{4}[A-Z]$')
DOB_PATTERN = re.compile(r'\d{2}[/:\-\.]\d{2}[/:\-\.]\d{4}')

HOLDER_TYPES = {
    'P': 'Individual', 'C': 'Company', 'H': 'HUF',
    'F': 'Firm', 'A': 'AOP', 'T': 'Trust',
    'B': 'BOI', 'L': 'Local Authority',
    'J': 'Juridical Person', 'G': 'Government'
}

def is_header(text: str) -> bool:
    words = text.strip().upper().split()
    return any(w in HEADER_WORDS for w in words)

def is_label(text: str) -> bool:
    t = text.strip().lower()
    if t in LABEL_WORDS:
        return True
    # Catch OCR misreads of "Father's Name"
    if 'father' in t and len(t) < 20:
        return True
    if 'date of' in t or 'birth' in t:
        return True
    return False

def is_valid_name(text: str) -> bool:
    t = text.strip().upper()
    if len(t) < 3:
        return False
    if is_header(t):
        return False
    if is_label(text):
        return False
    if DOB_PATTERN.search(t):
        return False
    if PAN_PATTERN.match(t.replace(" ", "")):
        return False
    # Must be mostly letters and spaces
    alpha = sum(c.isalpha() or c == ' ' for c in t)
    if alpha < len(t) * 0.7:
        return False
    return True

def extract_pan_fields(tokens: list, text: str = "") -> dict:
    # Sort by Y coordinate top to bottom
    sorted_tokens = sorted(tokens, key=lambda t: t.get("y", 0))

    pan_number = ""
    pan_y = None

    # PASS 1: Find PAN number
    for token in sorted_tokens:
        clean = token["text"].strip().upper().replace(" ", "")
        if PAN_PATTERN.match(clean):
            pan_number = clean
            pan_y = token.get("y", 0)
            break

    # PASS 2: Find DOB anywhere in all tokens
    dob = ""
    for token in sorted_tokens:
        m = DOB_PATTERN.search(token["text"])
        if m:
            raw = m.group()
            dob = re.sub(r'[:\-\.]', '/', raw)
            break

    # PASS 3: Find name and father name
    # Only look BELOW the PAN number line
    name = ""
    father_name = ""
    name_y = None

    below_pan = [
        t for t in sorted_tokens
        if pan_y is None or t.get("y", 0) > pan_y
    ]

    for token in below_pan:
        raw = token["text"].strip()
        y = token.get("y", 0)

        # Skip empty
        if not raw or len(raw) < 2:
            continue

        # Skip labels
        if is_label(raw):
            continue

        # Skip headers
        if is_header(raw):
            continue

        # Skip DOB line
        if DOB_PATTERN.search(raw):
            continue

        # Skip PAN number
        if PAN_PATTERN.match(raw.upper().replace(" ", "")):
            continue

        # Skip numbers only
        if raw.replace(" ", "").isdigit():
            continue

        # Skip Hindi script tokens (labels like नाम, पिता का नाम)
        hindi_chars = sum(1 for c in raw if '\u0900' <= c <= '\u097F')
        if hindi_chars > len(raw) * 0.4:
            continue

        # Valid name candidate
        if is_valid_name(raw):
            if not name:
                name = raw.upper()
                name_y = y
            elif (father_name == "" and 
                  name_y is not None and 
                  y > name_y + 8):
                father_name = raw.upper()
                break

    # PAN metadata
    pan_valid = bool(pan_number and PAN_PATTERN.match(pan_number))
    holder_type = "Unknown"
    surname_initial = ""
    if len(pan_number) >= 5:
        holder_type = HOLDER_TYPES.get(pan_number[3], "Unknown")
        surname_initial = pan_number[4]

    return {
        "name": {
            "value": name,
            "confidence": 0.9 if name else 0.0
        },
        "father_name": {
            "value": father_name,
            "confidence": 0.85 if father_name else 0.0
        },
        "dob": {
            "value": dob,
            "confidence": 0.95 if dob else 0.0
        },
        "pan_number": {
            "value": pan_number,
            "confidence": 1.0 if pan_valid else 0.0
        },
        "pan_metadata": {
            "valid_structure": pan_valid,
            "holder_type": holder_type,
            "surname_initial": surname_initial
        }
    }

def extract_and_map(text: str, template_id: str,
                    tokens: list = None) -> dict:
    if tokens is None:
        tokens = []
    fields = extract_pan_fields(tokens, text)
    meta   = fields.pop("pan_metadata", {})
    mapped = {
        "full_name":            fields.get("name", {}).get("value", ""),
        "date_of_birth":        fields.get("dob", {}).get("value", ""),
        "document_number":      fields.get("pan_number", {}).get("value", ""),
        "parent_guardian_name": fields.get("father_name", {}).get("value", ""),
        **meta,
    }
    return {
        "extracted_fields": fields,
        "mapped_fields":    mapped,
        "source_template":  template_id,
    }
