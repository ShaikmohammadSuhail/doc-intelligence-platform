import os

from dotenv import load_dotenv
from supabase import create_client

load_dotenv()


def _get_supabase():
    url = os.environ["SUPABASE_URL"]
    key = os.environ.get("SUPABASE_SERVICE_ROLE_KEY", os.environ["SUPABASE_KEY"]).strip()
    return create_client(url, key)


def push_to_retrain_queue(
    doc_id: str,
    field_name: str,
    original: str,
    corrected: str,
    operator_id: str,
) -> dict:
    try:
        sb = _get_supabase()
        result = sb.table("retrain_queue").insert({
            "document_id": doc_id,
            "field_name": field_name,
            "original_value": original,
            "corrected_value": corrected,
            "operator_id": operator_id,
        }).execute()
        return {"status": "success", "row": result.data[0] if result.data else {}}
    except Exception as e:
        return {"status": "error", "error": str(e)}


if __name__ == "__main__":
    result = push_to_retrain_queue(
        "test-doc-id", "pan_number", "AABCD1234E", "AABCD1234F", "shaik"
    )
    print(result)
