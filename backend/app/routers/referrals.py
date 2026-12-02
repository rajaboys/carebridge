
import sqlite3
from typing import Literal

import httpx
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services.fhir_service import (
    create_referral,
    get_referrals,
    get_referral_detail,
    acknowledge_referral,
    triage_referral,
    get_task_history,
    ReferralCreationError,
    ReferralStateError,
    record_information_received,
    create_referral_appointment,
    get_referral_appointments,
    reconcile_referral_appointment,
    complete_referral_consultation,
)

from app.services.audit_service import record_workflow_event


router = APIRouter(
    prefix="/api/referrals",
    tags=["Referrals"],
)


class ReferralCreate(BaseModel):
    patient_id: str = Field(min_length=1)
    reason: str = Field(min_length=3, max_length=500)

class ReferralTriage(BaseModel):
    decision: Literal[
        "accepted",
        "rejected",
        "more_information",
    ]

    reason: str = Field(min_length=3, max_length=500)


class ReferralInformationReceived(BaseModel):
    information_summary: str = Field(
        min_length=3,
        max_length=1000,
    )
    reason: str = Field(
        min_length=3,
        max_length=500,
    )

class ReferralAppointmentCreate(BaseModel):
    start: str = Field(min_length=20)
    end: str = Field(min_length=20)
    description: str = Field(
        min_length=3,
        max_length=500,
    )

# --------------------------------------------------
# Create referral
# --------------------------------------------------

@router.post("", status_code=201)
async def create_new_referral(request: ReferralCreate):
    try:
        result = await create_referral(
            patient_id=request.patient_id,
            reason=request.reason,
        )

        service_request_id = (
            result.get("service_request", {}).get("id")
        )

        task_id = result.get("task", {}).get("id")

        try:
            if service_request_id:
                record_workflow_event(
                    service_request_id=service_request_id,
                    task_id=task_id,
                    event_type="REFERRAL_CREATED",
                    previous_status=None,
                    new_status="active",
                    actor="demo-user",
                    reason=request.reason,
                )
            else:
                result["audit_warning"] = (
                    "Referral was created, but its ID was "
                    "unavailable for audit recording."
                )

        except sqlite3.Error:
            result["audit_warning"] = (
                "Referral was created successfully in FHIR, "
                "but the audit event could not be recorded."
            )

        return result

    except ReferralCreationError as exc:
        raise HTTPException(
            status_code=502,
            detail={
                "message": str(exc),
                "service_request_id": exc.service_request_id,
                "warning": (
                    "ServiceRequest was created, "
                    "but Task creation failed."
                ),
            },
        )

    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 404:
            raise HTTPException(
                status_code=404,
                detail="Patient not found on the FHIR server",
            )

        raise HTTPException(
            status_code=502,
            detail=(
                f"FHIR server returned HTTP "
                f"{exc.response.status_code}"
            ),
        )

    except (httpx.RequestError, RuntimeError):
        raise HTTPException(
            status_code=502,
            detail="Unable to complete the referral operation",
        )


# --------------------------------------------------
# List referrals
# --------------------------------------------------

@router.get("")
async def list_referrals(patient_id: str | None = None):
    try:
        return await get_referrals(patient_id=patient_id)

    except httpx.HTTPStatusError as exc:
        raise HTTPException(
            status_code=502,
            detail=(
                f"FHIR server returned HTTP "
                f"{exc.response.status_code}"
            ),
        )

    except (httpx.RequestError, RuntimeError):
        raise HTTPException(
            status_code=502,
            detail="Unable to retrieve referrals from FHIR server",
        )


# --------------------------------------------------
# Get referral details
# --------------------------------------------------

@router.get("/{service_request_id}")
async def referral_detail(service_request_id: str):
    try:
        return await get_referral_detail(service_request_id)

    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 404:
            raise HTTPException(
                status_code=404,
                detail="Referral not found",
            )

        raise HTTPException(
            status_code=502,
            detail=(
                f"FHIR server returned HTTP "
                f"{exc.response.status_code}"
            ),
        )

    except (httpx.RequestError, RuntimeError):
        raise HTTPException(
            status_code=502,
            detail="Unable to retrieve referral details",
        )


# --------------------------------------------------
# Acknowledge referral
# --------------------------------------------------

@router.post("/{service_request_id}/acknowledge")
async def acknowledge_referral_endpoint(
    service_request_id: str,
):
    try:
        result = await acknowledge_referral(
            service_request_id
        )

        # Only record a new event when FHIR actually
        # performed the acknowledgement.
        if result.get("message") == (
            "Referral acknowledged successfully"
        ):
            task_id = result.get("task", {}).get("id")

            try:
                record_workflow_event(
                    service_request_id=service_request_id,
                    task_id=task_id,
                    event_type="REFERRAL_ACKNOWLEDGED",
                    previous_status="requested",
                    new_status="in-progress",
                    actor="demo-user",
                    reason="Referral acknowledged",
                )

            except sqlite3.Error:
                result["audit_warning"] = (
                    "Referral was acknowledged successfully "
                    "in FHIR, but the audit event could not "
                    "be recorded."
                )

        return result

    except ReferralStateError as exc:
        raise HTTPException(
            status_code=409,
            detail=str(exc),
        )

    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 404:
            raise HTTPException(
                status_code=404,
                detail="Referral or linked Task not found",
            )

        raise HTTPException(
            status_code=502,
            detail=(
                f"FHIR server returned HTTP "
                f"{exc.response.status_code}"
            ),
        )

    except (httpx.RequestError, RuntimeError):
        raise HTTPException(
            status_code=502,
            detail="Unable to acknowledge referral",
        )

# --------------------------------------------------
# Triage referral
# --------------------------------------------------

@router.post("/{service_request_id}/triage")
async def triage_referral_endpoint(
    service_request_id: str,
    request: ReferralTriage,
):
    try:
        return await triage_referral(
            service_request_id=service_request_id,
            decision=request.decision,
            reason=request.reason,
        )

    except ReferralStateError as exc:
        raise HTTPException(
            status_code=409,
            detail=str(exc),
        )

    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 404:
            raise HTTPException(
                status_code=404,
                detail="Referral or linked Task not found",
            )

        raise HTTPException(
            status_code=502,
            detail=(
                "FHIR server returned HTTP "
                f"{exc.response.status_code}"
            ),
        )

    except (httpx.RequestError, RuntimeError):
        raise HTTPException(
            status_code=502,
            detail="Unable to triage referral",
        )


@router.post("/{service_request_id}/information-received")
async def information_received(
    service_request_id: str,
    payload: ReferralInformationReceived,
):
    try:
        return await record_information_received(
            service_request_id=service_request_id,
            information_summary=payload.information_summary,
            reason=payload.reason,
        )
    except ReferralStateError as exc:
        raise HTTPException(
            status_code=409,
            detail=str(exc),
        )
    except httpx.HTTPStatusError as exc:
        raise HTTPException(
            status_code=502,
            detail=f"FHIR server returned HTTP {exc.response.status_code}",
        )
    except httpx.RequestError:
        raise HTTPException(
            status_code=502,
            detail="Unable to communicate with FHIR server",
        )


@router.post("/{service_request_id}/appointments", status_code=201)
async def schedule_referral_appointment(
    service_request_id: str,
    payload: ReferralAppointmentCreate,
):
    try:
        return await create_referral_appointment(
            service_request_id=service_request_id,
            start=payload.start,
            end=payload.end,
            description=payload.description,
        )
    except ReferralStateError as exc:
        raise HTTPException(
            status_code=409,
            detail=str(exc),
        )
    except httpx.HTTPStatusError as exc:
        raise HTTPException(
            status_code=502,
            detail=f"FHIR server returned HTTP {exc.response.status_code}",
        )
    except httpx.RequestError:
        raise HTTPException(
            status_code=502,
            detail="Unable to communicate with FHIR server",
        )


@router.get("/{service_request_id}/appointments")
async def list_referral_appointments(service_request_id: str):
    try:
        return await get_referral_appointments(service_request_id)
    except ReferralStateError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    except httpx.HTTPStatusError as exc:
        raise HTTPException(
            status_code=502,
            detail=f"FHIR server returned HTTP {exc.response.status_code}",
        )
    except (httpx.RequestError, RuntimeError):
        raise HTTPException(
            status_code=502,
            detail="Unable to retrieve appointments from FHIR server",
        )


# --------------------------------------------------
# Retrieve Task history
# --------------------------------------------------

@router.get("/tasks/{task_id}/history")
async def task_history(task_id: str):
    try:
        return await get_task_history(task_id)

    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 404:
            raise HTTPException(
                status_code=404,
                detail="Task history not found",
            )

        raise HTTPException(
            status_code=502,
            detail=(
                "FHIR server returned HTTP "
                f"{exc.response.status_code}"
            ),
        )

    except (httpx.RequestError, RuntimeError):
        raise HTTPException(
            status_code=502,
            detail="Unable to retrieve Task history",
        )


@router.post(
    "/{service_request_id}/appointments/{appointment_id}/reconcile"
)
async def reconcile_appointment(
    service_request_id: str,
    appointment_id: str,
):
    try:
        return await reconcile_referral_appointment(
            service_request_id=service_request_id,
            appointment_id=appointment_id,
        )
    except ReferralStateError as exc:
        raise HTTPException(
            status_code=409,
            detail=str(exc),
        )
    except httpx.HTTPStatusError as exc:
        raise HTTPException(
            status_code=502,
            detail=f"FHIR server returned HTTP {exc.response.status_code}",
        )
    except httpx.RequestError:
        raise HTTPException(
            status_code=502,
            detail="Unable to communicate with FHIR server",
        )

class ConsultationComplete(BaseModel):
    start: str = Field(min_length=20)
    end: str = Field(min_length=20)
    summary: str = Field(min_length=3, max_length=1000)


@router.post(
    "/{service_request_id}/appointments/{appointment_id}/complete"
)
async def complete_consultation(
    service_request_id: str,
    appointment_id: str,
    payload: ConsultationComplete,
):
    try:
        return await complete_referral_consultation(
            service_request_id=service_request_id,
            appointment_id=appointment_id,
            start=payload.start,
            end=payload.end,
            summary=payload.summary,
        )
    except ReferralStateError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 412:
            raise HTTPException(
                status_code=409,
                detail="FHIR conditional Encounter creation was ambiguous",
            )
        raise HTTPException(
            status_code=502,
            detail=f"FHIR server returned HTTP {exc.response.status_code}",
        )
    except httpx.RequestError:
        raise HTTPException(
            status_code=502,
            detail="Unable to communicate with FHIR server",
        )
