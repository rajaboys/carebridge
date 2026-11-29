
import sqlite3
from pathlib import Path

# Store the database inside the backend directory
BASE_DIR = Path(__file__).resolve().parents[2]

DATABASE_PATH = BASE_DIR / "carebridge.db"


def get_db_connection():
    connection = sqlite3.connect(DATABASE_PATH)

    # Return query results as dictionary-like rows
    connection.row_factory = sqlite3.Row

    # Enforce foreign key constraints
    connection.execute("PRAGMA foreign_keys = ON")

    return connection

def initialize_database():
    connection = get_db_connection()

    try:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS workflow_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                event_id TEXT NOT NULL UNIQUE,
                service_request_id TEXT NOT NULL,
                task_id TEXT,
                event_type TEXT NOT NULL,
                previous_status TEXT,
                new_status TEXT,
                actor TEXT,
                event_timestamp TEXT NOT NULL,
                reason TEXT
            )
        """)

        connection.execute("""
            CREATE INDEX IF NOT EXISTS
            idx_workflow_events_referral
            ON workflow_events(service_request_id)
        """)

        connection.commit()

    finally:
        connection.close()
