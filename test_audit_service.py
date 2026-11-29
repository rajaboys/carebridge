
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
BACKEND_DIR = PROJECT_ROOT / "backend"

sys.path.insert(0, str(BACKEND_DIR))

from app.services.audit_service import (
    record_workflow_event,
    get_workflow_events,
)

event = record_workflow_event(
    service_request_id="TEST-REFERRAL-001",
    task_id="TEST-TASK-001",
    event_type="REFERRAL_ACKNOWLEDGED",
    previous_status="requested",
    new_status="in-progress",
    actor="demo-user",
    reason="Testing CareBridge audit service",
)

print("Event recorded:")
print(event)

print("\nRetrieved events:")

events = get_workflow_events("TEST-REFERRAL-001")

for item in events:
    print(item)
