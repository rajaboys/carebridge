import httpx
from datetime import date
from typing import Literal
from typing import NoReturn

from fastapi import APIRouter, HTTPException, Query, status
from pydantic import BaseModel, Field

from app.services.fhir_service import (
    create_patient,
    get_patient,
    get_patient_conditions,
    get_patient_medications,
    get_patient_vitals,
    get_patients,
    update_patient,
)


router = APIRouter(
    prefix="/api/patients",
    tags=["Patients"],
)


class PatientWrite(BaseModel):
    given_name: str = Field(min_length=1, max_length=100)
    family_name: str = Field(min_length=1, max_length=100)
    gender: Literal["male", "female", "other", "unknown"]
    birth_date: date


def validate_birth_date(birth_date: date):
    if birth_date > date.today():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Date of birth cannot be in the future",
        )


def validate_names(payload: PatientWrite):
    if not payload.given_name.strip() or not payload.family_name.strip():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Given and family names are required",
        )


def raise_fhir_error(
    exc: Exception,
    message: str,
    not_found_message: str = "Patient not found",
) -> NoReturn:
    if isinstance(exc, httpx.HTTPStatusError):
        response_status = exc.response.status_code
        if response_status == 404:
            raise HTTPException(status_code=404, detail=not_found_message)
        raise HTTPException(
            status_code=502,
            detail=f"FHIR server returned HTTP {response_status}",
        )
    if isinstance(exc, (httpx.RequestError, RuntimeError)):
        raise HTTPException(status_code=502, detail=message)
    raise exc


@router.get("")
async def list_patients(
    name: str | None = Query(default=None, max_length=100),
):
    try:
        bundle = await get_patients(name=name)
        patient_resources = [
            entry["resource"]
            for entry in bundle.get("entry", [])
            if entry.get("resource", {}).get("resourceType") == "Patient"
        ]
        return {
            "total": bundle.get("total", len(patient_resources)),
            "patients": patient_resources,
        }
    except (httpx.HTTPStatusError, httpx.RequestError, RuntimeError) as exc:
        raise_fhir_error(exc, "Unable to retrieve patients from FHIR server")


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_patient_endpoint(payload: PatientWrite):
    validate_names(payload)
    validate_birth_date(payload.birth_date)
    try:
        return await create_patient(
            given_name=payload.given_name.strip(),
            family_name=payload.family_name.strip(),
            gender=payload.gender,
            birth_date=payload.birth_date.isoformat(),
        )
    except (httpx.HTTPStatusError, httpx.RequestError, RuntimeError) as exc:
        raise_fhir_error(exc, "Unable to create patient on FHIR server")


@router.get("/{patient_id}")
async def patient_detail(patient_id: str):
    try:
        return await get_patient(patient_id)
    except (httpx.HTTPStatusError, httpx.RequestError, RuntimeError) as exc:
        raise_fhir_error(exc, "Unable to retrieve patient from FHIR server")


@router.put("/{patient_id}")
async def update_patient_endpoint(patient_id: str, payload: PatientWrite):
    validate_names(payload)
    validate_birth_date(payload.birth_date)
    try:
        return await update_patient(
            patient_id=patient_id,
            given_name=payload.given_name.strip(),
            family_name=payload.family_name.strip(),
            gender=payload.gender,
            birth_date=payload.birth_date.isoformat(),
        )
    except (httpx.HTTPStatusError, httpx.RequestError, RuntimeError) as exc:
        raise_fhir_error(exc, "Unable to update patient on FHIR server")


@router.get("/{patient_id}/vitals")
async def patient_vitals(patient_id: str):
    try:
        return await get_patient_vitals(patient_id)
    except (httpx.HTTPStatusError, httpx.RequestError, RuntimeError) as exc:
        raise_fhir_error(
            exc,
            "Unable to retrieve patient vital signs",
            "Vital-sign observations are unavailable from the FHIR server",
        )


@router.get("/{patient_id}/conditions")
async def patient_conditions(patient_id: str):
    try:
        return await get_patient_conditions(patient_id)
    except (httpx.HTTPStatusError, httpx.RequestError, RuntimeError) as exc:
        raise_fhir_error(
            exc,
            "Unable to retrieve patient conditions",
            "Condition search is unavailable from the FHIR server",
        )


@router.get("/{patient_id}/medications")
async def patient_medications(patient_id: str):
    try:
        return await get_patient_medications(patient_id)
    except (httpx.HTTPStatusError, httpx.RequestError, RuntimeError) as exc:
        raise_fhir_error(
            exc,
            "Unable to retrieve patient medications",
            "Medication search is unavailable from the FHIR server",
        )
