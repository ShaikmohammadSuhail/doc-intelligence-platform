from app.upscaler import smart_upscale, needs_upscaling
from app.multilang_ocr import run_multilang_ocr
from app.aadhaar import (
    validate_verhoeff,
    detect_masked_aadhaar,
    auto_mask_aadhaar
)

test_image = "data/samples/my_pan.jpg"

print("=== STEP 1: UPSCALING ===")
needs, reason = needs_upscaling(test_image)
print(f"Needs upscaling: {needs} ({reason})")

processed, info = smart_upscale(test_image)
print(f"Method used: {info['method_used']}")
print(f"Output: {processed}")

print("\n=== STEP 2: MULTI-ENGINE OCR ===")
result = run_multilang_ocr(processed)

print(f"\nBest engine: {result['engine_used']}")
print(f"Overall confidence: {result['confidence']}")
print(f"All engine confidences: {result.get('all_engines_confidence')}")

print("\n=== TOKENS FOUND ===")
for t in result["tokens"]:
    if t["confidence"] > 0.3:
        print(f"  [{t['confidence']:.2f}] y={t['y']:4d} | {t['text']}")

print("\n=== KEY FIELDS CHECK ===")
text = result["text"].upper()
checks = {
    "PAN Number": "ONMPS4325D",
    "Name": "SHAIK MOHAMMAD SUHAIL",
    "Father": "SHAIK MABU SAHEB",
    "DOB": "20/07/2003"
}
for field, value in checks.items():
    found = value in text
    print(f"  {'✅' if found else '❌'} {field}: {value}")

print("\n=== VERHOEFF ALGORITHM TEST ===")

# Test cases
test_numbers = [
    "234123412346",   # should pass (real format)
    "234123412345",   # should fail (wrong checksum)
    "123456789012",   # should fail (starts with 1)
    "XXXX XXXX 3456", # masked - skip checksum
]

for num in test_numbers:
    result = validate_verhoeff(num)
    print(f"\nNumber: {num}")
    print(f"Valid: {result['valid']}")
    print(f"Reason: {result['reason']}")

print("\n=== MASKING TEST ===")
sample = "234123412346"
masked = auto_mask_aadhaar(sample)
print(f"Original: {sample}")
print(f"Masked:   {masked}")
