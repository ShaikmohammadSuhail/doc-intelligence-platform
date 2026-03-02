"""
app/address_extractor.py
Extract address components and PIN code from OCR text.
Supports Indian address formats and validates PIN codes.
"""
import re
import json
from typing import Dict, Any, Optional, List, Tuple


# Indian state/UT list
INDIAN_STATES = {
    "andhra pradesh", "arunachal pradesh", "assam", "bihar", "chhattisgarh",
    "goa", "gujarat", "haryana", "himachal pradesh", "jharkhand", "karnataka",
    "kerala", "madhya pradesh", "maharashtra", "manipur", "meghalaya", "mizoram",
    "nagaland", "odisha", "punjab", "rajasthan", "sikkim", "tamil nadu",
    "telangana", "tripura", "uttar pradesh", "uttarakhand", "west bengal",
    "andaman and nicobar islands", "chandigarh", "dadra and nagar haveli and daman and diu",
    "delhi", "jammu and kashmir", "ladakh", "lakshadweep", "puducherry",
    "nct of delhi", "new delhi", "daman & diu", "dadar & nagar haveli",
    "jammu & kashmir", "andaman & nicobar"
}

# Common address keywords
ADDRESS_KEYWORDS = [
    "address", "addr", "residence", "permanent", "present", "correspondence",
    "हेतु", "पता", "निवास", "ADDRESS", "पत्र व्यवहार का पता", "स्थायी पता"
]

# PIN code pattern (6 digits, first digit 1-9)
PINCODE_PATTERN = re.compile(r'\b[1-9][0-9]{5}\b')

# Hindi text pattern for filtering
HINDI_PATTERN = re.compile(r'[\u0900-\u097F]+')

# Common Hindi words that appear in addresses (to filter out)
HINDI_COMMON_WORDS = {
    'विभाग', 'भारत', 'सरकार', 'आयकर', 'स्थायी', 'लेखा', 'संख्या',
    'कार्ड', 'नाम', 'पिता', 'का', 'जन्म', 'तिथि', 'पता', 'निवास'
}

# Gibberish detection for addresses
ADDRESS_GIBBERISH_PATTERNS = [
    re.compile(r'[^\w\s,\-\./\\\u0900-\u097F]{3,}'),  # Too many special chars
    re.compile(r'\d{10,}'),  # Too many digits in a row
    re.compile(r'[a-z]{15,}'),  # Long lowercase strings
]


def extract_address(ocr_text: str, tokens: Optional[List[Dict]] = None) -> Dict[str, Any]:
    """
    Extract address and PIN code from OCR text.
    
    Returns:
        {
            "full_address": str,
            "pincode": str,
            "state": str,
            "district": str,
            "city": str,
            "confidence": float,
            "source_lines": List[int]
        }
    """
    if not ocr_text:
        return {
            "full_address": "",
            "pincode": "",
            "state": "",
            "district": "",
            "city": "",
            "confidence": 0.0,
            "source_lines": []
        }
    
    # Clean text
    lines = ocr_text.split('\n')
    
    # Try to find address block
    address_block = _extract_address_block(lines)
    
    # Extract PIN code
    pincode = _extract_pincode(ocr_text)
    
    # Extract state
    state = _extract_state(address_block or ocr_text)
    
    # Build result
    result = {
        "full_address": address_block or "",
        "pincode": pincode,
        "state": state,
        "district": "",
        "city": "",
        "confidence": _calculate_address_confidence(address_block, pincode, state),
        "source_lines": []
    }
    
    # If we have tokens with positions, find source lines
    if tokens and address_block:
        result["source_lines"] = _find_source_lines(address_block, tokens)
    
    # Clean and normalize
    if result["full_address"]:
        result["full_address"] = _clean_address(result["full_address"])
    
    return result


def _extract_address_block(lines: List[str]) -> str:
    """Extract the address block from OCR lines."""
    address_lines = []
    in_address_block = False
    
    for i, line in enumerate(lines):
        line_clean = line.strip()
        line_upper = line_clean.upper()
        
        if not line_clean:
            if in_address_block and len(address_lines) > 0:
                # End of address block
                break
            continue
        
        # Check for address label
        if any(keyword.upper() in line_upper for keyword in ADDRESS_KEYWORDS):
            in_address_block = True
            # Extract content after label
            for separator in [":", "-", ">"]:
                if separator in line_clean:
                    content = line_clean.split(separator, 1)[1].strip()
                    if content:
                        address_lines.append(content)
                    break
            continue
        
        # Check for PIN code - strong indicator of address
        if PINCODE_PATTERN.search(line_clean):
            in_address_block = True
            address_lines.append(line_clean)
            continue
        
        # Check for state name
        if _contains_state(line_clean):
            in_address_block = True
            address_lines.append(line_clean)
            continue
        
        # Common address patterns
        if in_address_block:
            # Continue collecting lines in address block
            # Stop if we hit certain keywords that indicate end of address
            stop_keywords = ["phone", "mobile", "email", "date", "signature", 
                           "name", "father", "dob", "document", "valid"]
            if any(kw in line_clean.lower() for kw in stop_keywords) and len(address_lines) > 2:
                break
            
            address_lines.append(line_clean)
        
        # Start address block if line looks like address
        if not in_address_block:
            # Check for address-like patterns
            if _looks_like_address_line(line_clean):
                in_address_block = True
                address_lines.append(line_clean)
    
    # If no address block found, try alternative method
    if not address_lines:
        address_lines = _extract_address_heuristic(lines)
    
    return " ".join(address_lines) if address_lines else ""


def _looks_like_address_line(line: str) -> bool:
    """Check if a line looks like part of an address."""
    line_lower = line.lower()
    
    # Contains numbers (house numbers, etc.)
    has_number = bool(re.search(r'\d', line))
    
    # Contains address-related words
    address_words = ["street", "road", "lane", "nagar", "colony", "society",
                     "apartment", "flat", "floor", "building", "complex",
                     "near", "beside", "opposite", "behind", "above", "below",
                     "district", "mandal", "village", "town", "city"]
    has_address_word = any(w in line_lower for w in address_words)
    
    # Contains floor numbers
    has_floor = bool(re.search(r'(\d+(st|nd|rd|th)\s+floor|ground\s+floor)', line_lower))
    
    return (has_number and has_address_word) or has_floor or _contains_state(line)


def _extract_address_heuristic(lines: List[str]) -> List[str]:
    """Alternative method to extract address using heuristics."""
    candidates = []
    
    for line in lines:
        line_clean = line.strip()
        score = 0
        
        # Contains PIN code
        if PINCODE_PATTERN.search(line_clean):
            score += 5
        
        # Contains state
        if _contains_state(line_clean):
            score += 3
        
        # Contains city indicators
        city_indicators = ["hyderabad", "bangalore", "mumbai", "chennai", "delhi",
                          "kolkata", "pune", "ahmedabad", "jaipur", "lucknow",
                          "visakhapatnam", "vijayawada", "guntur", "nellore"]
        if any(city in line_clean.lower() for city in city_indicators):
            score += 2
        
        # Contains street/house indicators
        if bool(re.search(r'(no\s*\d+|h\s*no|house|plot|survey|\d+\s*,)', line_clean.lower())):
            score += 2
        
        if score >= 2:
            candidates.append((line_clean, score))
    
    # Sort by score and return top lines
    candidates.sort(key=lambda x: x[1], reverse=True)
    
    # Return consecutive high-scoring lines
    if candidates:
        return [c[0] for c in candidates[:5]]
    
    return []


def _extract_pincode(text: str) -> str:
    """Extract 6-digit PIN code from text."""
    matches = PINCODE_PATTERN.findall(text)
    return matches[0] if matches else ""


def _extract_state(text: str) -> str:
    """Extract Indian state from text."""
    text_lower = text.lower()
    
    for state in INDIAN_STATES:
        if state in text_lower:
            # Return in title case
            return ' '.join(word.capitalize() for word in state.split())
    
    return ""


def _contains_state(text: str) -> bool:
    """Check if text contains a state name."""
    text_lower = text.lower()
    return any(state in text_lower for state in INDIAN_STATES)


def _clean_address(address: str) -> str:
    """Clean and normalize address string."""
    # First use the advanced cleaner
    cleaned, _ = clean_address_text(address)
    if not cleaned:
        return ""
    
    # Remove extra whitespace
    address = re.sub(r'\s+', ' ', cleaned).strip()
    
    # Remove common OCR artifacts
    address = re.sub(r'[_|•·]', '', address)
    
    # Normalize commas
    address = re.sub(r'\s*,\s*', ', ', address)
    
    # Capitalize properly
    words = address.split()
    cleaned_words = []
    
    for word in words:
        # Keep acronyms uppercase
        if word.isupper() and len(word) <= 4:
            cleaned_words.append(word)
        else:
            cleaned_words.append(word.capitalize())
    
    return ' '.join(cleaned_words)


def _find_source_lines(address_block: str, tokens: List[Dict]) -> List[int]:
    """Find which OCR tokens/lines contributed to the address."""
    # Simple heuristic: find tokens that appear in address
    source_indices = []
    address_words = set(address_block.lower().split())
    
    for i, token in enumerate(tokens):
        token_text = token.get("text", "").lower()
        if token_text in address_words:
            source_indices.append(i)
    
    return source_indices


def _calculate_address_confidence(address: str, pincode: str, state: str) -> float:
    """Calculate confidence score for address extraction."""
    score = 0.0
    
    if address:
        # Base score for having an address
        score += 0.4
        
        # Bonus for address length (more complete)
        words = address.split()
        if len(words) >= 4:
            score += 0.1
        if len(words) >= 8:
            score += 0.1
        
        # Bonus for PIN code
        if pincode:
            score += 0.2
            # Validate PIN format
            if re.match(r'^[1-9][0-9]{5}$', pincode):
                score += 0.1
        
        # Bonus for state detection
        if state:
            score += 0.1
    
    return round(min(score, 1.0), 2)


def clean_address_text(text: str) -> Tuple[str, float]:
    """
    Clean address text by removing Hindi words and gibberish.
    Returns (cleaned_text, confidence_score)
    """
    if not text:
        return "", 0.0
    
    original = text.strip()
    
    # Check for gibberish patterns
    for pattern in ADDRESS_GIBBERISH_PATTERNS:
        if pattern.search(original):
            return "", 0.1
    
    # Remove common Hindi words
    cleaned = original
    for hindi_word in HINDI_COMMON_WORDS:
        cleaned = cleaned.replace(hindi_word, '')
    
    # Remove standalone Hindi text (more than 3 consecutive Hindi chars)
    cleaned = HINDI_PATTERN.sub('', cleaned)
    
    # Clean up whitespace and special chars
    cleaned = re.sub(r'\s+', ' ', cleaned).strip()
    cleaned = re.sub(r'[@#$%^&*()_+=\[\]{}|;:"<>?/~`]', '', cleaned)
    
    # Remove excessive dots
    cleaned = re.sub(r'\.{2,}', '', cleaned)
    
    # Calculate confidence based on how much we had to remove
    if len(cleaned) < len(original) * 0.3:
        # Removed too much, likely mostly Hindi/gibberish
        return "", 0.2
    
    confidence = min(1.0, len(cleaned) / max(len(original), 1))
    
    return cleaned, confidence


def validate_pincode(pincode: str) -> Dict[str, Any]:
    """
    Validate PIN code and return region info if valid.
    
    Returns:
        {
            "valid": bool,
            "pincode": str,
            "state": str | None,
            "district": str | None,
            "region_type": str  # "urban" | "rural" | "unknown"
        }
    """
    if not pincode:
        return {"valid": False, "pincode": "", "state": None, "district": None, "region_type": "unknown"}
    
    # Clean PIN
    pin = re.sub(r'\D', '', pincode)
    
    # Validate format
    if not re.match(r'^[1-9][0-9]{5}$', pin):
        return {"valid": False, "pincode": pin, "state": None, "district": None, "region_type": "unknown"}
    
    # Determine state from first digit
    first_digit = pin[0]
    state_map = {
        "1": "Delhi, Haryana, Punjab, Himachal Pradesh, Jammu & Kashmir",
        "2": "Uttar Pradesh, Uttarakhand",
        "3": "Rajasthan, Gujarat, Daman & Diu, Dadra & Nagar Haveli",
        "4": "Maharashtra, Goa, Madhya Pradesh, Chhattisgarh",
        "5": "Telangana, Andhra Pradesh, Karnataka",
        "6": "Tamil Nadu, Kerala, Puducherry, Lakshadweep",
        "7": "West Bengal, Odisha, Assam, North Eastern states",
        "8": "Bihar, Jharkhand"
    }
    
    state = state_map.get(first_digit, "Unknown")
    
    # Determine region type from last digit
    last_digit = int(pin[-1])
    region_type = "urban" if last_digit % 2 == 0 else "rural"
    
    return {
        "valid": True,
        "pincode": pin,
        "state": state,
        "district": None,  # Would require PIN code database
        "region_type": region_type
    }


def extract_address_from_ration_card(ocr_text: str) -> Dict[str, Any]:
    """
    Specialized extractor for ration cards which have structured addresses.
    """
    lines = ocr_text.split('\n')
    address_parts = []
    
    for line in lines:
        line_clean = line.strip()
        line_upper = line_clean.upper()
        
        # Ration card specific patterns
        if any(x in line_upper for x in ["ADDRESS", "RESIDENCE", "पता", "निवास"]):
            # Found address label, next lines are address
            continue
        
        # Collect lines that look like address parts
        if _looks_like_address_line(line_clean):
            address_parts.append(line_clean)
    
    full_address = " ".join(address_parts) if address_parts else ""
    pincode = _extract_pincode(ocr_text)
    
    return {
        "full_address": _clean_address(full_address),
        "pincode": pincode,
        "state": _extract_state(full_address),
        "confidence": _calculate_address_confidence(full_address, pincode, _extract_state(full_address)),
        "source": "ration_card_extractor"
    }


if __name__ == "__main__":
    # Test
    sample_text = """
    Government of India
    
    Name: RAJESH KUMAR
    Father: SURESH KUMAR
    
    Address: 12-3-456, Gandhi Nagar,
    Near Bus Stand, Guntur,
    Andhra Pradesh - 522006
    
    Date: 01/01/2020
    """
    
    result = extract_address(sample_text)
    print(json.dumps(result, indent=2))
