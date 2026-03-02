import uuid
import os
import shutil
from fastapi import UploadFile
from dotenv import load_dotenv

load_dotenv()

UPLOAD_DIR = os.environ.get("UPLOAD_DIR", "./data/uploads")


async def ingest_document(file: UploadFile) -> dict:
    try:
        os.makedirs(UPLOAD_DIR, exist_ok=True)
        doc_id = str(uuid.uuid4())
        ext = os.path.splitext(file.filename)[-1].lower()

        if ext not in [".jpg", ".jpeg", ".png", ".pdf", ".webp"]:
            return {"error": f"Unsupported file type: {ext}"}

        file_type = "pdf" if ext == ".pdf" else "image"
        save_path = os.path.join(UPLOAD_DIR, f"{doc_id}{ext}")

        with open(save_path, "wb") as f:
            shutil.copyfileobj(file.file, f)

        return {
            "doc_id": doc_id,
            "file_path": save_path,
            "file_type": file_type,
            "original_filename": file.filename,
            "error": None,
        }
    except Exception as e:
        return {"error": str(e)}


if __name__ == "__main__":
    import asyncio
    from unittest.mock import MagicMock
    import io

    # Simulate a fake UploadFile with a real image
    sample_path = "./data/samples/Pan_Card/AALAE0983J.jpg"
    with open(sample_path, "rb") as f:
        content = f.read()

    mock_file = MagicMock(spec=UploadFile)
    mock_file.filename = "pan_sample_1.jpg"
    mock_file.file = io.BytesIO(content)

    result = asyncio.run(ingest_document(mock_file))
    print("ingest_document result:", result)
