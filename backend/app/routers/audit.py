
from fastapi import APIRouter, HTTPException

from app.services.audit_service import get_workflow_events

router = APIRouter(
    prefix="/api/audit",
    tags=["Audit"],
)


@router.get("/referrals/{service_request_id}")
async def referral_audit_history(service_request_id: str):
    try:
        events = get_workflow_events(service_request_id)

        return {
            "service_request_id": service_request_id,
            "total_events": len(events),
            "events": events,
        }

    except Exception:
        raise HTTPException(
            status_code=500,
            detail="Unable to retrieve referral audit history",
        )
