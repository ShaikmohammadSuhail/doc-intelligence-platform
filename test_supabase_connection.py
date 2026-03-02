import os

from dotenv import load_dotenv


def main() -> None:
    load_dotenv()
    url = os.environ.get("SUPABASE_URL", "")
    key = os.environ.get("SUPABASE_KEY", "")

    print("SUPABASE_URL:", (url[:30] + "...") if len(url) > 30 else url)
    print("SUPABASE_KEY:", "Set" if key else "NOT SET")
    print()

    try:
        from supabase import create_client

        sb = create_client(url, key)
        result = sb.table("documents").select("count", count="exact").limit(1).execute()
        print("Supabase connection SUCCESSFUL")
        print("Response:", result)
    except Exception as exc:
        print("Supabase connection FAILED")
        print("Error:", str(exc))
        print()
        print("Possible fixes:")
        print("1. Check if SUPABASE_URL and SUPABASE_KEY are correct")
        print("2. Ensure the documents table exists in Supabase")
        print("3. Check network connectivity")


if __name__ == "__main__":
    main()
