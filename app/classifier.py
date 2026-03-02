"""
app/classifier.py
Rule-based document type classifier.
Supports all 6 document types across Central and State AP namespaces.
Returns the CLAUDE.md-compliant dict contract.
"""
import json
import os
import re

TEMPLATE_DIR = "./templates"

# ── Keyword tables — ordered by specificity (most-specific first) ─────────────
_RULES = [
    # (template_id, namespace, version, keywords[], min_score)
    (
        "central::passport_v1", "central", "1",
        ["passport", "republic of india", "ministry of external affairs",
         "passport no", "place of birth", "date of issue", "date of expiry",
         "p<ind", "mrz", "passport number", "nationality"],
        2,
    ),
    (
        "central::pan_v1", "central", "1",
        ["income tax", "permanent account", "pan card",
         "आयकर", "स्थायी लेखा", "permanent account number"],
        1,
    ),
    (
        "central::aadhaar_v1", "central", "1",
        ["aadhaar", "aadhar", "uidai", "आधार",
         "unique identification", "my aadhaar", "virtual id"],
        1,
    ),
    (
        "central::voter_id_v1", "central", "1",
        ["election commission", "epic", "voter", "electoral",
         "electors photo identity", "vote for india", "nvsp",
         "chief electoral officer"],
        2,
    ),
    (
        "state::AP::ration_card_v1", "state::AP", "1",
        ["ration card", "civil supplies", "epds", "fbms",
         "family benefit", "antyodaya", "phh", "aay",
         "public distribution", "andhra pradesh civil"],
        2,
    ),
    (
        "state::AP::caste_cert_v1", "state::AP", "1",
        ["caste certificate", "community certificate", "cgc",
         "meeseva", "tahsildar", "mro", "backward class",
         "scheduled caste", "scheduled tribe", "bc-", "sc cert",
         "revenue department", "certificate of caste"],
        2,
    ),
]


def _load_templates() -> list:
    templates = []
    for root, _, files in os.walk(TEMPLATE_DIR):
        for fname in files:
            if fname.endswith(".json"):
                try:
                    with open(os.path.join(root, fname)) as f:
                        templates.append(json.load(f))
                except Exception:
                    pass
    return templates


def classify_document(text: str) -> dict:
    """
    Score OCR text against keyword rules for all supported document types.
    Returns the highest-scoring match as a classification dict.
    """
    t = text.lower()

    best_template  = None
    best_score     = 0
    best_match_cnt = 0

    for template_id, namespace, version, keywords, min_score in _RULES:
        match_count = sum(1 for kw in keywords if kw in t)
        if match_count >= min_score and match_count > best_score:
            best_score     = match_count
            best_match_cnt = match_count
            best_template  = (template_id, namespace, version)

    # ── Tie-break: PAN number pattern gives PAN a strong signal ──────────────
    pan_num_found = bool(re.search(r'\b[A-Z]{5}[0-9]{4}[A-Z]\b', text.upper()))
    if pan_num_found and (best_template is None or best_template[0] != "central::pan_v1"):
        # Only override if PAN pattern is found but wasn't already winning
        if best_score < 3:
            best_template  = ("central::pan_v1", "central", "1")
            best_score     = max(best_score, 2)
            best_match_cnt = max(best_match_cnt, 2)

    # ── Aadhaar 12-digit number pattern ──────────────────────────────────────
    aadhaar_num_found = bool(re.search(r'\b[2-9]\d{3}\s?\d{4}\s?\d{4}\b', text))
    if aadhaar_num_found and best_template is None:
        best_template  = ("central::aadhaar_v1", "central", "1")
        best_score     = 2
        best_match_cnt = 2

    # ── EPIC number pattern ───────────────────────────────────────────────────
    epic_found = bool(re.search(r'\b[A-Z]{3}[0-9]{7}\b', text.upper()))
    if epic_found and best_template is None:
        best_template  = ("central::voter_id_v1", "central", "1")
        best_score     = 2
        best_match_cnt = 2

    if best_template is None:
        # Cannot classify — return unknown
        return {
            "template_id":      "unknown",
            "namespace":        "unknown",
            "template_version": "0",
            "confidence":       0.1,
            "match_count":      0,
            "doc_name":         "Unknown Document",
        }

    template_id, namespace, version = best_template
    confidence = min(1.0, best_score / 5.0)

    # Human-readable name
    doc_names = {
        "central::pan_v1":            "PAN Card",
        "central::aadhaar_v1":        "Aadhaar Card",
        "central::passport_v1":       "Indian Passport",
        "central::voter_id_v1":       "Voter ID (EPIC)",
        "state::AP::ration_card_v1":  "AP Ration Card",
        "state::AP::caste_cert_v1":   "AP Caste Certificate",
    }

    return {
        "template_id":      template_id,
        "namespace":        namespace,
        "template_version": version,
        "confidence":       round(confidence, 3),
        "match_count":      best_match_cnt,
        "doc_name":         doc_names.get(template_id, template_id),
    }


if __name__ == "__main__":
    tests = {
        "PAN":       "INCOME TAX DEPARTMENT PERMANENT ACCOUNT NUMBER AABCD1234E RAJESH KUMAR",
        "Aadhaar":   "AADHAAR UIDAI 1234 5678 9012 DOB 01/01/1990 MALE",
        "Passport":  "REPUBLIC OF INDIA PASSPORT NO A1234567 MINISTRY OF EXTERNAL AFFAIRS P<IND",
        "Voter":     "ELECTION COMMISSION OF INDIA EPIC SPA1234567 CHIEF ELECTORAL OFFICER",
        "Ration":    "ANDHRA PRADESH CIVIL SUPPLIES EPDS FBMS 01234567890 RATION CARD PHH",
        "Caste":     "CASTE CERTIFICATE CGC20240101234567 TAHSILDAR MEESEVA BACKWARD CLASS BC-D",
    }
    for name, text in tests.items():
        r = classify_document(text)
        print(f"{name:10s} → {r['template_id']:35s}  conf={r['confidence']:.2f}  matches={r['match_count']}")
