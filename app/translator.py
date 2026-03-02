"""
app/translator.py
Multilingual OCR text detection and translation.

Detects the language of OCR-extracted text (Telugu, Hindi, Tamil, etc.)
and translates non-English content to English using Groq Llama-3.3-70B.

Returns:
  - detected_language: ISO 639-1 code + label
  - original_text: raw OCR text as-is
  - translated_text: English translation (or original if already English)
  - translated_fields: per-field translations
  - is_multilingual: True if non-English content detected
"""
import os
import re
import json

# Unicode script ranges for language detection
_SCRIPTS = {
    "Telugu":    (0x0C00, 0x0C7F),   # te
    "Hindi":     (0x0900, 0x097F),   # hi  (Devanagari — also Marathi)
    "Tamil":     (0x0B80, 0x0BFF),   # ta
    "Kannada":   (0x0C80, 0x0CFF),   # kn
    "Malayalam": (0x0D00, 0x0D7F),   # ml
    "Bengali":   (0x0980, 0x09FF),   # bn
    "Gujarati":  (0x0A80, 0x0AFF),   # gu
    "Punjabi":   (0x0A00, 0x0A7F),   # pa
    "Odia":      (0x0B00, 0x0B7F),   # or
}

_LANG_CODES = {
    "Telugu": "te", "Hindi": "hi", "Tamil": "ta", "Kannada": "kn",
    "Malayalam": "ml", "Bengali": "bn", "Gujarati": "gu", "Punjabi": "pa", "Odia": "or",
}


def detect_script(text: str) -> dict:
    """
    Count characters per Unicode script in text.
    Returns the dominant non-ASCII script and its character fraction.
    """
    counts: dict[str, int] = {}
    total = len([c for c in text if c.strip()])

    for ch in text:
        cp = ord(ch)
        for lang, (lo, hi) in _SCRIPTS.items():
            if lo <= cp <= hi:
                counts[lang] = counts.get(lang, 0) + 1
                break

    if not counts or total == 0:
        return {"language": "English", "code": "en", "script_fraction": 0.0, "counts": {}}

    dominant = max(counts, key=counts.get)
    fraction = counts[dominant] / total

    # Threshold: at least 8% of non-whitespace chars are from that script
    if fraction < 0.08:
        return {"language": "English", "code": "en", "script_fraction": fraction, "counts": counts}

    return {
        "language":        dominant,
        "code":            _LANG_CODES.get(dominant, "xx"),
        "script_fraction": round(fraction, 3),
        "counts":          counts,
    }


def translate_with_groq(text: str, source_language: str) -> dict:
    """
    Use Groq Llama-3.3-70B to translate OCR text to English.
    Returns translated text and per-sentence segments.
    """
    groq_key = os.environ.get("GROQ_API_KEY", "").strip()
    if not groq_key:
        return {"translated_text": text, "error": "GROQ_KEY_MISSING", "used_llm": False}

    try:
        import groq as _groq
        client = _groq.Groq(api_key=groq_key)

        prompt = f"""You are a professional document translator.
The following text was extracted via OCR from an Indian government document written in {source_language}.
Translate it accurately to English, preserving all proper nouns (names, places) in Roman script.
Keep numbers, dates, and codes exactly as they appear.
Output ONLY the translated text — no explanations, no JSON wrappers.

OCR TEXT:
{text[:3000]}"""

        resp = client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=[{"role": "user", "content": prompt}],
            max_tokens=2000,
            temperature=0.1,
        )
        translated = resp.choices[0].message.content.strip()
        return {"translated_text": translated, "error": None, "used_llm": True}

    except Exception as e:
        return {"translated_text": text, "error": str(e), "used_llm": False}


def translate_fields(extracted_fields: dict, source_language: str) -> dict:
    """
    Translate individual extracted field values from source_language to English.
    Only translates text fields — numbers/dates/codes are passed through unchanged.
    """
    groq_key = os.environ.get("GROQ_API_KEY", "").strip()
    if not groq_key or source_language == "English":
        return {}

    # Build a compact JSON payload for batch translation
    to_translate = {}
    for field_name, field_data in extracted_fields.items():
        val = field_data.get("value", "") if isinstance(field_data, dict) else str(field_data)
        if val and len(val) > 1 and not re.match(r'^[\d/\-\.\s]+$', val):
            to_translate[field_name] = val

    if not to_translate:
        return {}

    try:
        import groq as _groq
        client = _groq.Groq(api_key=groq_key)

        prompt = f"""Translate these Indian government document field values from {source_language} to English.
Return ONLY a valid JSON object with the same keys, translated values.
Preserve names, codes, and numbers exactly.

{json.dumps(to_translate, ensure_ascii=False, indent=2)}"""

        resp = client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=[{"role": "user", "content": prompt}],
            max_tokens=1000,
            temperature=0.1,
        )
        content = resp.choices[0].message.content.strip()
        # Extract JSON from response
        json_match = re.search(r'\{.*\}', content, re.DOTALL)
        if json_match:
            return json.loads(json_match.group())
        return {}
    except Exception:
        return {}


def process_multilingual_ocr(
    ocr_text: str, extracted_fields: dict
) -> dict:
    """
    Full multilingual processing pipeline.
    Returns language info, translated text, and translated field values.

    Always called after OCR. If text is English, returns pass-through result.
    """
    script_info  = detect_script(ocr_text)
    lang         = script_info["language"]
    is_multilingual = lang != "English"

    translated_text   = ocr_text
    translated_fields = {}
    translation_error = None

    if is_multilingual:
        tx_result         = translate_with_groq(ocr_text, lang)
        translated_text   = tx_result.get("translated_text", ocr_text)
        translation_error = tx_result.get("error")
        translated_fields = translate_fields(extracted_fields, lang)

    return {
        "detected_language":   lang,
        "language_code":       script_info.get("code", "en"),
        "script_fraction":     script_info.get("script_fraction", 0.0),
        "is_multilingual":     is_multilingual,
        "original_text":       ocr_text,
        "translated_text":     translated_text if is_multilingual else ocr_text,
        "translated_fields":   translated_fields,
        "translation_error":   translation_error,
    }


if __name__ == "__main__":
    sample_telugu = "ఆధార్ సంఖ్య: 1234 5678 9012 పేరు: రాజేష్ కుమార్ జన్మ తేదీ: 01/01/1990"
    result = process_multilingual_ocr(sample_telugu, {})
    import json as _json
    print(_json.dumps(result, indent=2, ensure_ascii=False))
