import sqlite3
import uuid
import os
import json
from datetime import datetime, timezone

DB_PATH = "./data/offline_queue.db"

def init_db():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS offline_jobs (
            id TEXT PRIMARY KEY,
            created_at TEXT,
            file_path TEXT,
            operator_id TEXT,
            status TEXT,
            result_json TEXT
        )
    """)
    conn.commit()
    conn.close()

def queue_for_offline(file_path, operator_id):
    init_db()
    job_id = str(uuid.uuid4())
    created_at = datetime.now(timezone.utc).isoformat()
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO offline_jobs (id, created_at, file_path, operator_id, status) VALUES (?, ?, ?, ?, ?)",
        (job_id, created_at, file_path, operator_id, "pending")
    )
    conn.commit()
    conn.close()
    return job_id

def get_pending_jobs():
    init_db()
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM offline_jobs WHERE status = 'pending'")
    rows = cursor.fetchall()
    jobs = [dict(row) for row in rows]
    conn.close()
    return jobs

def mark_synced(job_id, result_json):
    init_db()
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute(
        "UPDATE offline_jobs SET status = 'synced', result_json = ? WHERE id = ?",
        (json.dumps(result_json), job_id)
    )
    conn.commit()
    conn.close()

def get_queue_count():
    init_db()
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) FROM offline_jobs WHERE status = 'pending'")
    count = cursor.fetchone()[0]
    conn.close()
    return count
