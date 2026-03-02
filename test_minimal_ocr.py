from app.ocr import run_ocr
from app.extractor import extract_and_map


def test_file(path: str, template_id: str):
    result = run_ocr(path, "image")
    print(f"\n=== {template_id} ===")
    print("engine:", result.get("engine_used"))
    print("ocr_confidence:", result.get("confidence"))
    print("ocr_error:", result.get("error"))
    extracted = extract_and_map(
        result.get("text", ""),
        template_id,
        tokens=result.get("tokens", []),
    )
    print("extract_error:", extracted.get("error"))
    print("mapped_fields:", extracted.get("mapped_fields"))
    print("extracted_fields:", extracted.get("extracted_fields"))


if __name__ == "__main__":
    # Update paths as needed.
    test_file("data/samples/my_pan.jpg", "central::pan_v1")
    # test_file("data/samples/my_aadhaar.jpg", "central::aadhaar_v1")
