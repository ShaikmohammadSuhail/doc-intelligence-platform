import os
from datetime import datetime, timezone

from dotenv import load_dotenv
from supabase import create_client

load_dotenv()


def _get_supabase():
    url = os.environ["SUPABASE_URL"]
    key = os.environ.get("SUPABASE_SERVICE_ROLE_KEY", os.environ["SUPABASE_KEY"]).strip()
    return create_client(url, key)


def log_audit(document_id: str, action: str, actor: str, detail: dict = {}) -> None:
    try:
        sb = _get_supabase()
        sb.table("audit_logs").insert({
            "document_id": document_id,
            "action": action,
            "actor": actor,
            "detail": detail,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }).execute()
    except Exception as e:
        # Audit must never crash the pipeline
        print(f"[audit] WARNING: failed to log — {e}")


if __name__ == "__main__":
    log_audit("test-doc-id", "verify", "shaik", {"template_id": "central::pan_v1"})
    print("Audit log inserted (check Supabase audit_logs table)")
