
import uuid
from datetime import datetime, timezone

from app.database.db import get_db_connection


def record_workflow_event(
    service_request_id: str,
    task_id: str | None,
    event_type: str,
    previous_status: str | None,
    new_status: str | None,
    actor: str | None = None,
    reason: str | None = None,
):
    event_id = str(uuid.uuid4())

    event_timestamp = datetime.now(timezone.utc).isoformat()

    connection = get_db_connection()

    try:
        connection.execute(
            """
            INSERT INTO workflow_events (
                event_id,
                service_request_id,
                task_id,
                event_type,
                previous_status,
                new_status,
                actor,
                event_timestamp,
                reason
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                event_id,
                service_request_id,
                task_id,
                event_type,
                previous_status,
                new_status,
                actor,
                event_timestamp,
                reason,
            ),
        )

        connection.commit()

        return {
            "event_id": event_id,
            "service_request_id": service_request_id,
            "task_id": task_id,
            "event_type": event_type,
            "previous_status": previous_status,
            "new_status": new_status,
            "actor": actor,
            "event_timestamp": event_timestamp,
            "reason": reason,
        }

    finally:
        connection.close()


def get_workflow_events(service_request_id: str):
    connection = get_db_connection()

    try:
        cursor = connection.execute(
            """
            SELECT *
            FROM workflow_events
            WHERE service_request_id = ?
            ORDER BY event_timestamp ASC, id ASC
            """,
            (service_request_id,),
        )

        return [dict(row) for row in cursor.fetchall()]

    finally:
        connection.close()
