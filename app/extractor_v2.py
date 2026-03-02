"""
app/extractor_v2.py
Improved field extraction with better validation and gibberish detection.
"""
import re
from typing import Dict, List, Tuple, Optional

# Header words to exclude from names
HEADER_WORDS = {
    'INCOME', 'TAX', 'DEPARTMENT', 'GOVT', 'GOVERNMENT',
    'INDIA', 'OF', 'PERMANENT', 'ACCOUNT', 'NUMBER', 'CARD',
    'PAN', 'G', 'आयकर', 'विभाग', 'भारत', 'सरकार',
    'स्थायी', 'लेखा', 'संख्या', 'कार्ड', 'COVT', 'INDLA',
    'SIGNATURE', 'PHOTO', 'आय', 'कर', 'विभा', 'या'
}

LABEL_WORDS = {
    'name', 'naam', 'नाम', 'father', "father's", "father5",
    'father 5 name', "father's name", 'fathers name',
    'पिता', 'date', 'of', 'birth', 'जन्म', 'की', 'नारीख',
    'तारीख', 'dob', 'oale', 'binth', 'signature', 'नाम/',
    'पति', 'का', 'नाम', 'विभा', 'विभाग'
}

# Improved patterns
PAN_PATTERN = re.compile(r'[A-Z]{5}[0-9]{4}[A-Z]')
DOB_PATTERN = re.compile(r'\d{2}[/:\-\.]\d{2}[/:\-\.]\d{4}')
YEAR_PATTERN = re.compile(r'(19|20)\d{2}')

# Valid Hindi name patterns (common name parts)
HINDI_NAME_PATTERNS = re.compile(r'[\u0900-\u097F]+')
ENGLISH_NAME_PATTERN = re.compile(r'^[A-Z\s]{2,50}$')

# Gibberish detection - repeating patterns that indicate OCR noise
GIBBERISH_PATTERNS = [
    re.compile(r'(.{2,4})\1{2,}'),  # Repeating patterns like "abcabcabc"
    re.compile(r'[^A-Za-z\s\u0900-\u097F]{3,}'),  # Too many special chars
    re.compile(r'[A-Z]{20,}'),  # All caps too long
    re.compile(r'[a-z]{15,}'),  # All lowercase too long
]

# PAN holder type mapping
HOLDER_TYPES = {
    'P': 'Individual', 'C': 'Company', 'H': 'HUF',
    'F': 'Firm', 'A': 'AOP', 'T': 'Trust',
    'B': 'BOI', 'L': 'Local Authority',
    'J': 'Juridical Person', 'G': 'Government'
}


def is_gibberish(text: str) -> Tuple[bool, float]:
    """
    Detect if text is gibberish/OCR noise.
    Returns (is_gibberish, confidence_score)
    """
    if not text or len(text) < 3:
        return True, 0.0
    
    score = 1.0
    
    # Check for repeating patterns
    for pattern in GIBBERISH_PATTERNS:
        if pattern.search(text):
            score -= 0.3
    
    # Check vowel ratio (gibberish often has few vowels)
    vowels = sum(1 for c in text.lower() if c in 'aeiou')
    consonants = sum(1 for c in text if c.isalpha() and c.lower() not in 'aeiou')
    if consonants > 0:
        vowel_ratio = vowels / (vowels + consonants)
        if vowel_ratio < 0.15 or vowel_ratio > 0.6:  # Too few or too many vowels
            score -= 0.3
    
    # Check for reasonable word length distribution
    words = text.split()
    if words:
        avg_len = sum(len(w) for w in words) / len(words)
        if avg_len > 15:  # Words too long
            score -= 0.2
    
    # Check for common Indian name patterns
    common_suffixes = ['KUMAR', 'SINGH', 'SHARMA', 'PATEL', 'GUPTA', 'RAO', 'REDDY', 'NAIDU']
    common_prefixes = ['SHRI', 'SMT', 'MR', 'MRS', 'DR']
    
    text_upper = text.upper()
    has_common_pattern = any(s in text_upper for s in common_suffixes + common_prefixes)
    if has_common_pattern:
        score += 0.2
    
    return score < 0.5, max(0.0, min(1.0, score))


def clean_name(text: str) -> Tuple[str, float]:
    """
    Clean and validate a name. Returns (cleaned_name, confidence)
    """
    if not text:
        return "", 0.0
    
    original = text.strip()
    
    # Remove common OCR artifacts
    cleaned = original
    cleaned = re.sub(r'[@#$%^&*()_+=\[\]{}|;:,.<>?/~`"\'\\]', '', cleaned)
    cleaned = re.sub(r'\d', '', cleaned)  # Remove digits from names
    cleaned = re.sub(r'\s+', ' ', cleaned).strip()
    
    # Check for mixed scripts (Hindi + English)
    has_hindi = bool(HINDI_NAME_PATTERNS.search(cleaned))
    has_english = bool(re.search(r'[A-Za-z]', cleaned))
    
    if has_hindi and has_english:
        # Mixed script - likely OCR error
        # Try to extract only English part
        english_only = re.sub(r'[\u0900-\u097F]+', '', cleaned).strip()
        if len(english_only) >= 3:
            cleaned = english_only
        else:
            # Too short after removing Hindi, likely garbage
            return "", 0.2
    
    # Check for gibberish
    is_gib, gib_score = is_gibberish(cleaned)
    if is_gib:
        return "", gib_score
    
    # Validate name format
    if len(cleaned) < 3:
        return "", 0.1
    
    if len(cleaned) > 50:
        cleaned = cleaned[:50]
    
    # Check for header words
    words = cleaned.upper().split()
    if any(w in HEADER_WORDS for w in words):
        # Remove header words
        cleaned_words = [w for w in cleaned.split() if w.upper() not in HEADER_WORDS]
        cleaned = ' '.join(cleaned_words)
    
    # Capitalize properly
    cleaned = ' '.join(word.capitalize() for word in cleaned.split())
    
    # Calculate confidence
    confidence = gib_score
    if ENGLISH_NAME_PATTERN.match(cleaned.upper()):
        confidence = max(confidence, 0.8)
    if len(cleaned.split()) >= 2:  # At least first + last name
        confidence = max(confidence, 0.7)
    
    return cleaned, min(1.0, confidence)


def clean_pan_number(text: str) -> Tuple[str, float]:
    """
    Extract and validate PAN number. Returns (pan, confidence)
    """
    if not text:
        return "", 0.0
    
    # Remove spaces and convert to uppercase
    cleaned = text.upper().replace(' ', '').replace('-', '')
    
    # Common OCR errors in PAN
    ocr_fixes = {
        '0': 'O',  # Zero to letter O (but only in first 5 and last char)
        '1': 'I',  # One to letter I
        '5': 'S',  # Five to letter S
        '8': 'B',  # Eight to letter B
    }
    
    # Try to find PAN pattern
    match = PAN_PATTERN.search(cleaned)
    if not match:
        return "", 0.0
    
    pan = match.group()
    
    # Apply OCR fixes to positions 0-4 and 9
    pan_list = list(pan)
    for i in [0, 1, 2, 3, 4, 9]:  # First 5 and last char should be letters
        if pan_list[i] in ocr_fixes:
            pan_list[i] = ocr_fixes[pan_list[i]]
    for i in [5, 6, 7, 8]:  # Middle 4 should be digits
        if pan_list[i] in ['O', 'I']:
            pan_list[i] = {'O': '0', 'I': '1'}[pan_list[i]]
    
    pan = ''.join(pan_list)
    
    # Validate PAN structure
    if not PAN_PATTERN.match(pan):
        return "", 0.3
    
    # Validate holder type (3rd char)
    holder_type = pan[3]
    if holder_type not in HOLDER_TYPES:
        # Still valid but unusual
        return pan, 0.7
    
    # Check for sequential letters that look like OCR errors
    suspicious_patterns = ['XXX', 'AAA', 'OOO', 'III']
    if any(p in pan for p in suspicious_patterns):
        return pan, 0.6
    
    return pan, 0.95


def clean_dob(text: str) -> Tuple[str, float]:
    """
    Extract and validate date of birth. Returns (dob, confidence)
    """
    if not text:
        return "", 0.0
    
    match = DOB_PATTERN.search(text)
    if not match:
        return "", 0.0
    
    raw = match.group()
    dob = re.sub(r'[:\-.]', '/', raw)
    
    # Validate date components
    try:
        parts = dob.split('/')
        if len(parts) != 3:
            return "", 0.2
        
        day, month, year = int(parts[0]), int(parts[1]), int(parts[2])
        
        # Basic range checks
        if not (1 <= day <= 31):
            return dob, 0.3
        if not (1 <= month <= 12):
            return dob, 0.3
        if not (1900 <= year <= 2025):
            return dob, 0.3
        
        # Check if date is in future
        from datetime import datetime
        birth_date = datetime(year, month, day)
        if birth_date > datetime.now():
            return dob, 0.2
        
        # Check if person is too old ( > 120 years)
        age = (datetime.now() - birth_date).days / 365.25
        if age > 120:
            return dob, 0.4
        
        return dob, 0.9
    except:
        return dob, 0.5


def extract_pan_fields_v2(tokens: list, text: str = "") -> Dict:
    """
    Improved PAN field extraction with better validation.
    """
    # Sort by Y coordinate
    sorted_tokens = sorted(tokens, key=lambda t: t.get("y", 0))
    
    # Extract PAN number
    pan_number = ""
    pan_y = None
    pan_confidence = 0.0
    
    for token in sorted_tokens:
        raw = token.get("text", "")
        pan, conf = clean_pan_number(raw)
        if pan and conf > pan_confidence:
            pan_number = pan
            pan_y = token.get("y", 0)
            pan_confidence = conf
    
    # Extract DOB
    dob = ""
    dob_confidence = 0.0
    for token in sorted_tokens:
        raw = token.get("text", "")
        d, conf = clean_dob(raw)
        if d and conf > dob_confidence:
            dob = d
            dob_confidence = conf
    
    # Extract names (below PAN if found)
    name = ""
    father_name = ""
    name_confidence = 0.0
    father_confidence = 0.0
    
    candidates = []
    
    for token in sorted_tokens:
        raw = token.get("text", "").strip()
        y = token.get("y", 0)
        
        # Skip if above PAN
        if pan_y and y <= pan_y:
            continue
        
        # Skip headers and labels
        if is_header_or_label(raw):
            continue
        
        # Clean the name
        cleaned, conf = clean_name(raw)
        if cleaned and conf > 0.3:
            candidates.append({
                'name': cleaned,
                'confidence': conf,
                'y': y,
                'raw': raw
            })
    
    # Sort candidates by Y position and confidence
    candidates.sort(key=lambda x: (x['y'], -x['confidence']))
    
    # Assign best candidates
    for cand in candidates:
        if not name and cand['confidence'] > 0.5:
            name = cand['name']
            name_confidence = cand['confidence']
        elif not father_name and cand['confidence'] > 0.4 and cand['name'] != name:
            father_name = cand['name']
            father_confidence = cand['confidence']
        
        if name and father_name:
            break
    
    return {
        'pan_number': {'value': pan_number, 'confidence': pan_confidence},
        'dob': {'value': dob, 'confidence': dob_confidence},
        'name': {'value': name, 'confidence': name_confidence},
        'father_name': {'value': father_name, 'confidence': father_confidence},
        'raw_candidates': candidates[:5]  # For debugging
    }


def is_header_or_label(text: str) -> bool:
    """Check if text is a header or label, not a value."""
    if not text:
        return True
    
    t = text.strip().lower()
    words = text.strip().upper().split()
    
    # Check label words
    if t in LABEL_WORDS or any(word in LABEL_WORDS for word in t.split()):
        return True
    
    # Check header words
    if any(w in HEADER_WORDS for w in words):
        return True
    
    # Check if it's too short
    if len(text.strip()) < 3:
        return True
    
    # Check if it's mostly numbers (likely not a name)
    alpha_count = sum(c.isalpha() for c in text)
    if alpha_count < len(text) * 0.3:
        return True
    
    return False


def extract_and_map_v2(ocr_text: str, template_id: str, tokens: list = None) -> Dict:
    """
    Improved extraction with better field mapping.
    """
    if tokens is None:
        tokens = []
    
    # Use PAN-specific extraction
    if 'pan' in template_id.lower():
        fields = extract_pan_fields_v2(tokens, ocr_text)
    else:
        # Generic extraction for other docs
        fields = {}
    
    # Map to central schema
    mapped = {
        'full_name': fields.get('name', {}).get('value', ''),
        'date_of_birth': fields.get('dob', {}).get('value', ''),
        'document_number': fields.get('pan_number', {}).get('value', ''),
        'parent_guardian_name': fields.get('father_name', {}).get('value', ''),
    }
    
    return {
        'extracted_fields': fields,
        'mapped_fields': mapped,
        'template_id': template_id,
        'overall_confidence': calculate_overall_confidence(fields)
    }


def calculate_overall_confidence(fields: Dict) -> float:
    """Calculate overall extraction confidence."""
    confidences = []
    
    for field_name, field_data in fields.items():
        if isinstance(field_data, dict) and 'confidence' in field_data:
            if field_data.get('value'):  # Only count if has value
                confidences.append(field_data['confidence'])
    
    if not confidences:
        return 0.0
    
    # Weight PAN number and name higher
    weights = {
        'pan_number': 0.35,
        'name': 0.25,
        'father_name': 0.20,
        'dob': 0.20
    }
    
    weighted_sum = 0
    total_weight = 0
    
    for field_name, field_data in fields.items():
        if isinstance(field_data, dict) and field_data.get('value'):
            weight = weights.get(field_name, 0.1)
            weighted_sum += field_data['confidence'] * weight
            total_weight += weight
    
    if total_weight == 0:
        return sum(confidences) / len(confidences)
    
    return round(weighted_sum / total_weight, 2)


if __name__ == "__main__":
    # Test cases
    test_cases = [
        {
            'name': 'PEMAHONTACCOIHITHIABARCOD',
            'father': 'नमःILTAME',
            'pan': 'A0NMPS6425D',
            'dob': '20/07/2002'
        }
    ]
    
    for test in test_cases:
        print(f"\nTesting: {test}")
        print(f"Name: {clean_name(test['name'])}")
        print(f"PAN: {clean_pan_number(test['pan'])}")
        print(f"DOB: {clean_dob(test['dob'])}")
