
import sqlite3
from pathlib import Path

database_path = (
    Path(__file__).resolve().parent
    / "backend"
    / "carebridge.db"
)

print("Database path:", database_path)
print("Database exists:", database_path.exists())

connection = sqlite3.connect(database_path)
connection.row_factory = sqlite3.Row

cursor = connection.execute("""
    SELECT
        id,
        service_request_id,
        task_id,
        event_type,
        previous_status,
        new_status,
        event_timestamp
    FROM workflow_events
    ORDER BY id DESC
""")

events = cursor.fetchall()

print("\nTotal audit events:", len(events))

for event in events:
    print(dict(event))

connection.close()
