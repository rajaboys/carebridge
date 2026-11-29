
import os
from pathlib import Path
from datetime import datetime, timezone
from urllib.parse import quote
from uuid import uuid4
from app.services.audit_service import record_workflow_event

import httpx
from dotenv import load_dotenv


# --------------------------------------------------
# FHIR configuration
# --------------------------------------------------

env_path = Path(__file__).resolve().parents[2] / ".env"
load_dotenv(dotenv_path=env_path)

FHIR_BASE_URL = os.getenv("FHIR_BASE_URL")
FHIR_TOKEN = os.getenv("FHIR_TOKEN")


def get_fhir_config():
    if not FHIR_BASE_URL or not FHIR_TOKEN:
        raise RuntimeError("FHIR configuration is missing")

    return (
        FHIR_BASE_URL.rstrip("/"),
        {
            "Authorization": f"Bearer {FHIR_TOKEN}",
            "Accept": "application/fhir+json",
            "Content-Type": "application/fhir+json",
            "Prefer": "return=representation",
        },
    )


# --------------------------------------------------
# Custom exceptions
# --------------------------------------------------

class ReferralCreationError(Exception):
    def __init__(self, message, service_request_id):
        super().__init__(message)
        self.service_request_id = service_request_id


class ReferralStateError(Exception):
    pass


# --------------------------------------------------
# Extract ID returned by FHIR
# --------------------------------------------------

def get_resource_id(response: httpx.Response):
    try:
        resource = response.json()

        if resource.get("id"):
            return resource["id"]

    except ValueError:
        pass

    location = response.headers.get("Location", "")

    if location:
        path = location.split("?")[0].rstrip("/")
        parts = path.split("/")

        if len(parts) >= 3 and parts[-2] == "_history":
            return parts[-3]

        return parts[-1] if parts else None

    return None


# --------------------------------------------------
# Format Task for API response
# --------------------------------------------------

def format_task(task):
    return {
        "id": task.get("id"),
        "status": task.get("status"),
        "business_status": (
            task.get("businessStatus", {}).get("text")
        ),
        "owner": (
            task.get("owner", {}).get("reference")
        ),
    }


# --------------------------------------------------
# Retrieve Patients
# --------------------------------------------------

async def get_patients(count: int = 100, name: str | None = None):
    base_url, headers = get_fhir_config()
    params = {"_count": count}
    if name and name.strip():
        params["name"] = name.strip()

    async with httpx.AsyncClient(timeout=20.0) as client:
        response = await client.get(
            f"{base_url}/Patient",
            params=params,
            headers=headers,
        )

        response.raise_for_status()
        return response.json()


async def get_patient(patient_id: str):
    base_url, headers = get_fhir_config()
    async with httpx.AsyncClient(timeout=20.0) as client:
        response = await client.get(
            f"{base_url}/Patient/{quote(patient_id, safe='')}",
            headers=headers,
        )
        response.raise_for_status()
        return response.json()


async def create_patient(
    given_name: str,
    family_name: str,
    gender: str,
    birth_date: str,
):
    base_url, headers = get_fhir_config()
    patient = {
        "resourceType": "Patient",
        "name": [
            {
                "use": "official",
                "family": family_name,
                "given": [given_name],
            }
        ],
        "gender": gender,
        "birthDate": birth_date,
    }

    async with httpx.AsyncClient(timeout=20.0) as client:
        response = await client.post(
            f"{base_url}/Patient",
            json=patient,
            headers=headers,
        )
        response.raise_for_status()
        return response.json()


async def update_patient(
    patient_id: str,
    given_name: str,
    family_name: str,
    gender: str,
    birth_date: str,
):
    base_url, headers = get_fhir_config()
    encoded_id = quote(patient_id, safe="")

    async with httpx.AsyncClient(timeout=20.0) as client:
        current_response = await client.get(
            f"{base_url}/Patient/{encoded_id}",
            headers=headers,
        )
        current_response.raise_for_status()
        patient = current_response.json()

        names = patient.get("name")
        if not isinstance(names, list):
            names = []
        if names and isinstance(names[0], dict):
            names[0] = {
                **names[0],
                "family": family_name,
                "given": [given_name],
            }
        else:
            names.insert(
                0,
                {
                    "use": "official",
                    "family": family_name,
                    "given": [given_name],
                },
            )

        patient["name"] = names
        patient["gender"] = gender
        patient["birthDate"] = birth_date

        response = await client.put(
            f"{base_url}/Patient/{encoded_id}",
            json=patient,
            headers=headers,
        )
        response.raise_for_status()
        return response.json()


async def search_patient_resource(resource_type: str, params: dict):
    base_url, headers = get_fhir_config()
    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.get(
            f"{base_url}/{resource_type}",
            params=params,
            headers=headers,
        )
        response.raise_for_status()
        bundle = response.json()
        resources = [
            entry["resource"]
            for entry in bundle.get("entry", [])
            if entry.get("resource", {}).get("resourceType") == resource_type
        ]
        return {
            "total": bundle.get("total", len(resources)),
            "resources": resources,
        }


async def get_patient_vitals(patient_id: str):
    return await search_patient_resource(
        "Observation",
        {
            "patient": patient_id,
            "category": "vital-signs",
            "_sort": "-date",
            "_count": 100,
        },
    )


async def get_patient_conditions(patient_id: str):
    return await search_patient_resource(
        "Condition",
        {
            "patient": patient_id,
            "clinical-status": "active",
            "_count": 100,
        },
    )


async def get_patient_medications(patient_id: str):
    base_url, headers = get_fhir_config()
    async with httpx.AsyncClient(timeout=30.0) as client:
        results = {}
        for resource_type in ("MedicationRequest", "MedicationStatement"):
            response = await client.get(
                f"{base_url}/{resource_type}",
                params={
                    "patient": patient_id,
                    "status": "active",
                    "_count": 100,
                },
                headers=headers,
            )
            response.raise_for_status()
            bundle = response.json()
            results[resource_type] = [
                entry["resource"]
                for entry in bundle.get("entry", [])
                if entry.get("resource", {}).get("resourceType") == resource_type
            ]
        return results


# --------------------------------------------------
# Find Tasks linked to a ServiceRequest
# --------------------------------------------------

async def get_linked_tasks(client, base_url, headers, service_request_id):
    response = await client.get(
        f"{base_url}/Task",
        params={
            "focus": f"ServiceRequest/{service_request_id}",
            "_count": 50,
        },
        headers=headers,
    )

    response.raise_for_status()

    bundle = response.json()

    return [
        entry["resource"]
        for entry in bundle.get("entry", [])
        if entry.get("resource", {}).get("resourceType") == "Task"
    ]


# --------------------------------------------------
# Format referral for API response
# --------------------------------------------------

def format_referral(service_request, tasks):
    return {
        "id": service_request.get("id"),
        "patient_reference": (
            service_request.get("subject", {}).get("reference")
        ),
        "reason": (
            service_request.get("code", {}).get("text")
        ),
        "status": service_request.get("status"),
        "priority": service_request.get("priority"),
        "authored_on": service_request.get("authoredOn"),
        "tasks": [
            format_task(task)
            for task in tasks
        ],
    }


# --------------------------------------------------
# Create a referral
# --------------------------------------------------

async def create_referral(patient_id: str, reason: str):
    base_url, headers = get_fhir_config()

    now = datetime.now(timezone.utc).isoformat()

    async with httpx.AsyncClient(timeout=30.0) as client:

        # Verify Patient
        patient_response = await client.get(
            f"{base_url}/Patient/{patient_id}",
            headers=headers,
        )
        patient_response.raise_for_status()

        # Create ServiceRequest
        service_request = {
            "resourceType": "ServiceRequest",
            "identifier": [
                {
                    "system": (
                        "https://carebridge.example/"
                        "identifiers/referral"
                    ),
                    "value": str(uuid4()),
                }
            ],
            "status": "active",
            "intent": "order",
            "priority": "routine",
            "code": {"text": reason},
            "subject": {
                "reference": f"Patient/{patient_id}"
            },
            "authoredOn": now,
        }

        sr_response = await client.post(
            f"{base_url}/ServiceRequest",
            json=service_request,
            headers=headers,
        )
        sr_response.raise_for_status()

        service_request_id = get_resource_id(sr_response)

        if not service_request_id:
            raise RuntimeError(
                "ServiceRequest was accepted, but its ID "
                "could not be extracted. Inspect the server "
                "before retrying."
            )

        # Create linked Task
        task = {
            "resourceType": "Task",
            "identifier": [
                {
                    "system": (
                        "https://carebridge.example/"
                        "identifiers/task"
                    ),
                    "value": str(uuid4()),
                }
            ],
            "status": "requested",
            "intent": "order",
            "priority": "routine",
            "code": {"text": "Process referral"},
            "businessStatus": {
                "text": "Awaiting acknowledgement"
            },
            "focus": {
                "reference": (
                    f"ServiceRequest/{service_request_id}"
                )
            },
            "for": {
                "reference": f"Patient/{patient_id}"
            },
            "authoredOn": now,
        }

        try:
            task_response = await client.post(
                f"{base_url}/Task",
                json=task,
                headers=headers,
            )
            task_response.raise_for_status()

        except (httpx.HTTPStatusError, httpx.RequestError) as exc:
            raise ReferralCreationError(
                "ServiceRequest was created, but Task creation failed",
                service_request_id,
            ) from exc

        task_id = get_resource_id(task_response)

        return {
            "message": "Referral created successfully",
            "patient_id": patient_id,
            "service_request": {
                "id": service_request_id,
                "status": "active",
            },
            "task": {
                "id": task_id,
                "status": "requested",
                "business_status": "Awaiting acknowledgement",
            },
        }


# --------------------------------------------------
# List referrals
# --------------------------------------------------

async def get_referrals(patient_id: str | None = None):
    base_url, headers = get_fhir_config()

    params = {"_count": 50}

    if patient_id:
        params["patient"] = patient_id

    async with httpx.AsyncClient(timeout=30.0) as client:

        response = await client.get(
            f"{base_url}/ServiceRequest",
            params=params,
            headers=headers,
        )
        response.raise_for_status()

        bundle = response.json()
        referrals = []

        for entry in bundle.get("entry", []):
            service_request = entry.get("resource", {})

            if service_request.get("resourceType") != "ServiceRequest":
                continue

            service_request_id = service_request.get("id")

            if not service_request_id:
                continue

            tasks = await get_linked_tasks(
                client,
                base_url,
                headers,
                service_request_id,
            )

            referrals.append(
                format_referral(service_request, tasks)
            )

        return {
            "total": len(referrals),
            "referrals": referrals,
        }


# --------------------------------------------------
# Retrieve one referral
# --------------------------------------------------

async def get_referral_detail(service_request_id: str):
    base_url, headers = get_fhir_config()

    async with httpx.AsyncClient(timeout=30.0) as client:

        response = await client.get(
            f"{base_url}/ServiceRequest/{service_request_id}",
            headers=headers,
        )
        response.raise_for_status()

        service_request = response.json()

        tasks = await get_linked_tasks(
            client,
            base_url,
            headers,
            service_request_id,
        )

        return format_referral(service_request, tasks)



# --------------------------------------------------
# Acknowledge a referral
# --------------------------------------------------

async def acknowledge_referral(service_request_id: str):
    base_url, headers = get_fhir_config()

    async with httpx.AsyncClient(timeout=30.0) as client:

        # Verify ServiceRequest exists
        sr_response = await client.get(
            f"{base_url}/ServiceRequest/{service_request_id}",
            headers=headers,
        )
        sr_response.raise_for_status()

        tasks = await get_linked_tasks(
            client,
            base_url,
            headers,
            service_request_id,
        )

        if not tasks:
            raise ReferralStateError(
                "No Task is linked to this referral"
            )

        # Find a Task awaiting acknowledgement
        task = next(
            (
                item for item in tasks
                if item.get("status") == "requested"
            ),
            None,
        )

        # Handle repeated acknowledgement safely
        if task is None:
            already_acknowledged = next(
                (
                    item for item in tasks
                    if item.get("status") == "in-progress"
                    and item.get("businessStatus", {}).get("text")
                    == "Acknowledged"
                ),
                None,
            )

            if already_acknowledged:
                return {
                    "message": "Referral was already acknowledged",
                    "service_request_id": service_request_id,
                    "task": format_task(already_acknowledged),
                }

            raise ReferralStateError(
                "No Task is currently awaiting acknowledgement"
            )

        task_id = task.get("id")

        if not task_id:
            raise RuntimeError(
                "Linked Task does not contain an ID"
            )

        # Capture the previous status before updating
        previous_status = task.get("status")

        # Update the existing FHIR Task
        task["status"] = "in-progress"
        task["businessStatus"] = {
            "text": "Acknowledged"
        }

        update_response = await client.put(
            f"{base_url}/Task/{task_id}",
            json=task,
            headers=headers,
        )
        update_response.raise_for_status()

        updated_task = update_response.json()

        # Record audit event only after successful FHIR update
        audit_event = record_workflow_event(
            service_request_id=service_request_id,
            task_id=task_id,
            event_type="REFERRAL_ACKNOWLEDGED",
            previous_status=previous_status,
            new_status=updated_task.get("status"),
            actor="demo-user",
            reason="Receiving department acknowledged referral",
        )

        return {
            "message": "Referral acknowledged successfully",
            "service_request_id": service_request_id,
            "task": format_task(updated_task),
            "clinical_referral_status": (
                sr_response.json().get("status")
            ),
            "audit_event": audit_event,
        }



# --------------------------------------------------
# Triage a referral
# --------------------------------------------------

async def triage_referral(
    service_request_id: str,
    decision: str,
    reason: str,
):
    base_url, headers = get_fhir_config()

    decision_mapping = {
        "accepted": {
            "status": "in-progress",
            "business_status": "Accepted",
        },
        "rejected": {
            "status": "rejected",
            "business_status": "Rejected",
        },
        "more_information": {
            "status": "on-hold",
            "business_status": "Awaiting information",
        },
    }

    if decision not in decision_mapping:
        raise ReferralStateError("Invalid triage decision")

    async with httpx.AsyncClient(timeout=30.0) as client:
        sr_response = await client.get(
            f"{base_url}/ServiceRequest/{service_request_id}",
            headers=headers,
        )
        sr_response.raise_for_status()

        tasks = await get_linked_tasks(
            client,
            base_url,
            headers,
            service_request_id,
        )

        if not tasks:
            raise ReferralStateError(
                "No Task is linked to this referral"
            )

        task = next(
            (
                item for item in tasks
                if item.get("status") == "in-progress"
                and item.get("businessStatus", {}).get("text")
                == "Acknowledged"
            ),
            None,
        )

        if task is None:
            raise ReferralStateError(
                "Referral must be acknowledged before triage"
            )

        task_id = task.get("id")

        if not task_id:
            raise RuntimeError(
                "Linked Task does not contain an ID"
            )

        previous_status = task.get("status")
        selected_decision = decision_mapping[decision]

        task["status"] = selected_decision["status"]
        task["businessStatus"] = {
            "text": selected_decision["business_status"]
        }

        update_response = await client.put(
            f"{base_url}/Task/{task_id}",
            json=task,
            headers=headers,
        )
        update_response.raise_for_status()

        updated_task = update_response.json()

        audit_event = record_workflow_event(
            service_request_id=service_request_id,
            task_id=task_id,
            event_type=f"REFERRAL_TRIAGED_{decision.upper()}",
            previous_status=previous_status,
            new_status=updated_task.get("status"),
            actor="demo-clinician",
            reason=reason,
        )

        return {
            "message": "Referral triaged successfully",
            "service_request_id": service_request_id,
            "decision": decision,
            "reason": reason,
            "task": format_task(updated_task),
            "audit_event": audit_event,
        }

# --------------------------------------------------
# Record receipt of additional referral information
# --------------------------------------------------

async def record_information_received(
    service_request_id: str,
    information_summary: str,
    reason: str,
):
    base_url, headers = get_fhir_config()

    async with httpx.AsyncClient(timeout=30.0) as client:

        # Verify that the ServiceRequest exists
        sr_response = await client.get(
            f"{base_url}/ServiceRequest/{service_request_id}",
            headers=headers,
        )
        sr_response.raise_for_status()

        # Find the linked Task
        tasks = await get_linked_tasks(
            client,
            base_url,
            headers,
            service_request_id,
        )

        if not tasks:
            raise ReferralStateError(
                "No Task is linked to this referral"
            )

        # Only accept additional information when Task is on hold
        task = next(
            (
                item for item in tasks
                if item.get("status") == "on-hold"
                and item.get("businessStatus", {}).get("text")
                == "Awaiting information"
            ),
            None,
        )

        if task is None:
            raise ReferralStateError(
                "Referral is not awaiting additional information"
            )

        task_id = task.get("id")

        if not task_id:
            raise RuntimeError(
                "Linked Task does not contain an ID"
            )

        previous_status = task.get("status")

        # Resume the operational workflow
        task["status"] = "in-progress"
        task["businessStatus"] = {
            "text": "Information received"
        }

        update_response = await client.put(
            f"{base_url}/Task/{task_id}",
            json=task,
            headers=headers,
        )
        update_response.raise_for_status()

        updated_task = update_response.json()

        # Record the event after successful FHIR update
        audit_event = record_workflow_event(
            service_request_id=service_request_id,
            task_id=task_id,
            event_type="REFERRAL_INFORMATION_RECEIVED",
            previous_status=previous_status,
            new_status=updated_task.get("status"),
            actor="demo-user",
            reason=(
                f"Information received: {information_summary}. "
                f"Reason: {reason}"
            ),
        )

        return {
            "message": "Additional information recorded successfully",
            "service_request_id": service_request_id,
            "information_summary": information_summary,
            "reason": reason,
            "task": format_task(updated_task),
            "audit_event": audit_event,
        }


# --------------------------------------------------
# Create an appointment for an accepted referral
# --------------------------------------------------

async def create_referral_appointment(
    service_request_id: str,
    start: str,
    end: str,
    description: str,
):
    base_url, headers = get_fhir_config()

    # Validate appointment date and time
    try:
        start_datetime = datetime.fromisoformat(
            start.replace("Z", "+00:00")
        )
        end_datetime = datetime.fromisoformat(
            end.replace("Z", "+00:00")
        )
    except ValueError:
        raise ReferralStateError(
            "Invalid appointment date/time format"
        )

    if (
        start_datetime.tzinfo is None
        or end_datetime.tzinfo is None
    ):
        raise ReferralStateError(
            "Appointment date/time must include a timezone"
        )

    if end_datetime <= start_datetime:
        raise ReferralStateError(
            "Appointment end time must be after start time"
        )

    async with httpx.AsyncClient(timeout=30.0) as client:

        # Retrieve the referral
        sr_response = await client.get(
            f"{base_url}/ServiceRequest/{service_request_id}",
            headers=headers,
        )
        sr_response.raise_for_status()

        service_request = sr_response.json()

        # Retrieve the patient reference
        patient_reference = (
            service_request.get("subject", {}).get("reference")
        )

        if not patient_reference:
            raise ReferralStateError(
                "Referral does not contain a patient reference"
            )

        # Find the linked Task
        tasks = await get_linked_tasks(
            client,
            base_url,
            headers,
            service_request_id,
        )

        accepted_task = next(
            (
                item for item in tasks
                if item.get("status") == "in-progress"
                and item.get("businessStatus", {}).get("text")
                == "Accepted"
            ),
            None,
        )

        if accepted_task is None:
            raise ReferralStateError(
                "Only accepted referrals can be scheduled"
            )

        # Build the FHIR R4 Appointment resource
        appointment = {
            "resourceType": "Appointment",
            "status": "booked",
            "description": description,
            "basedOn": [
                {
                    "reference": (
                        f"ServiceRequest/{service_request_id}"
                    )
                }
            ],
            "start": start_datetime.isoformat(),
            "end": end_datetime.isoformat(),
            "participant": [
                {
                    "actor": {
                        "reference": patient_reference
                    },
                    "status": "accepted",
                }
            ],
        }

        # Create Appointment in the FHIR server
        create_response = await client.post(
            f"{base_url}/Appointment",
            json=appointment,
            headers=headers,
        )
        create_response.raise_for_status()

        created_appointment = create_response.json()

        # Update the linked Task
        task_id = accepted_task.get("id")

        if not task_id:
            raise RuntimeError(
                "Accepted Task does not contain an ID"
            )

        previous_status = accepted_task.get("status")

        accepted_task["businessStatus"] = {
            "text": "Appointment scheduled"
        }

        task_response = await client.put(
            f"{base_url}/Task/{task_id}",
            json=accepted_task,
            headers=headers,
        )
        task_response.raise_for_status()

        updated_task = task_response.json()

        # Record appointment scheduling in the audit trail
        audit_event = record_workflow_event(
            service_request_id=service_request_id,
            task_id=task_id,
            event_type="REFERRAL_APPOINTMENT_SCHEDULED",
            previous_status=previous_status,
            new_status=updated_task.get("status"),
            actor="demo-user",
            reason=(
                f"Appointment {created_appointment.get('id')} "
                f"scheduled for {start_datetime.isoformat()}"
            ),
        )


        return {
            "message": "Appointment created successfully",
            "service_request_id": service_request_id,
            "appointment": {
                "id": created_appointment.get("id"),
                "status": created_appointment.get("status"),
                "start": created_appointment.get("start"),
                "end": created_appointment.get("end"),
                "description": created_appointment.get(
                    "description"
                ),
                "based_on": service_request_id,
                "patient_reference": patient_reference,
            },
            "task": format_task(updated_task),
            "audit_event": audit_event,
        }


# --------------------------------------------------
# Reconcile an existing appointment with its referral Task
# --------------------------------------------------

async def reconcile_referral_appointment(
    service_request_id: str,
    appointment_id: str,
):
    base_url, headers = get_fhir_config()

    async with httpx.AsyncClient(timeout=30.0) as client:

        # Retrieve the existing Appointment
        appointment_response = await client.get(
            f"{base_url}/Appointment/{appointment_id}",
            headers=headers,
        )
        appointment_response.raise_for_status()

        appointment = appointment_response.json()

        # Verify that the Appointment belongs to this referral
        based_on = appointment.get("basedOn", [])

        referral_reference = (
            f"ServiceRequest/{service_request_id}"
        )

        linked_to_referral = any(
            item.get("reference") == referral_reference
            for item in based_on
        )

        if not linked_to_referral:
            raise ReferralStateError(
                "Appointment is not linked to this referral"
            )

        if appointment.get("status") != "booked":
            raise ReferralStateError(
                "Only booked appointments can be reconciled"
            )

        # Find the linked Task
        tasks = await get_linked_tasks(
            client,
            base_url,
            headers,
            service_request_id,
        )

        task = next(
            (
                item for item in tasks
                if item.get("status") == "in-progress"
                and item.get("businessStatus", {}).get("text")
                in ["Accepted", "Appointment scheduled"]
            ),
            None,
        )

        if task is None:
            raise ReferralStateError(
                "No eligible Task found for appointment reconciliation"
            )

        task_id = task.get("id")

        if not task_id:
            raise RuntimeError(
                "Linked Task does not contain an ID"
            )

        # Make the operation idempotent
        if (
            task.get("businessStatus", {}).get("text")
            == "Appointment scheduled"
        ):
            return {
                "message": "Appointment is already reconciled",
                "service_request_id": service_request_id,
                "appointment_id": appointment_id,
                "task": format_task(task),
                "audit_event": None,
            }

        previous_status = task.get("status")

        task["businessStatus"] = {
            "text": "Appointment scheduled"
        }

        # Update the existing FHIR Task
        update_response = await client.put(
            f"{base_url}/Task/{task_id}",
            json=task,
            headers=headers,
        )
        update_response.raise_for_status()

        updated_task = update_response.json()

        # Record the reconciliation event
        audit_event = record_workflow_event(
            service_request_id=service_request_id,
            task_id=task_id,
            event_type="REFERRAL_APPOINTMENT_SCHEDULED",
            previous_status=previous_status,
            new_status=updated_task.get("status"),
            actor="demo-user",
            reason=(
                f"Existing Appointment {appointment_id} "
                "verified and linked to referral workflow"
            ),
        )

        return {
            "message": "Existing appointment reconciled successfully",
            "service_request_id": service_request_id,
            "appointment_id": appointment_id,
            "task": format_task(updated_task),
            "audit_event": audit_event,
        }

async def complete_referral_consultation(
    service_request_id: str,
    appointment_id: str,
    start: str,
    end: str,
    summary: str,
):
    """Create a completed FHIR Encounter for an existing referral appointment."""

    from datetime import datetime

    # Validate consultation period.
    try:
        start_dt = datetime.fromisoformat(start.replace("Z", "+00:00"))
        end_dt = datetime.fromisoformat(end.replace("Z", "+00:00"))
    except ValueError:
        raise ReferralStateError("Invalid consultation date/time format")

    if start_dt.tzinfo is None or end_dt.tzinfo is None:
        raise ReferralStateError("Consultation times must include a timezone")

    if end_dt <= start_dt:
        raise ReferralStateError("Consultation end must be after its start")

    base_url, headers = get_fhir_config()

    async with httpx.AsyncClient(timeout=30.0) as client:

        # Retrieve and verify the appointment.
        appointment_response = await client.get(
            f"{base_url}/Appointment/{appointment_id}",
            headers=headers,
        )
        appointment_response.raise_for_status()
        appointment = appointment_response.json()

        expected_reference = f"ServiceRequest/{service_request_id}"

        based_on = appointment.get("basedOn", [])
        if not any(
            item.get("reference") == expected_reference
            for item in based_on
        ):
            raise ReferralStateError(
                "Appointment is not linked to this referral"
            )

        if appointment.get("status") != "booked":
            raise ReferralStateError(
                "Only booked appointments can be completed"
            )

        # Identify the patient from the appointment.
        patient_reference = None

        for participant in appointment.get("participant", []):
            reference = participant.get("actor", {}).get("reference", "")
            if reference.startswith("Patient/"):
                patient_reference = reference
                break

        if not patient_reference:
            raise ReferralStateError(
                "No Patient reference found in appointment"
            )

        # Find the accepted referral workflow task.
        tasks = await get_linked_tasks(
            client,
            base_url,
            headers,
            service_request_id,
        )

        accepted_task = next(
            (
                task for task in tasks
                if task.get("status") == "in-progress"
                and task.get("businessStatus", {}).get("text")
                == "Appointment scheduled"
            ),
            None,
        )

        if not accepted_task:
            raise ReferralStateError(
                "No appointment-scheduled workflow task found"
            )

        # Create the completed Encounter.
        encounter = {
            "resourceType": "Encounter",
            "status": "finished",
            "class": {
                "system": "http://terminology.hl7.org/CodeSystem/v3-ActCode",
                "code": "AMB",
                "display": "ambulatory",
            },
            "subject": {
                "reference": patient_reference,
            },
            "appointment": [
                {
                    "reference": f"Appointment/{appointment_id}",
                }
            ],
            "basedOn": [
                {
                    "reference": expected_reference,
                }
            ],
            "period": {
                "start": start_dt.isoformat(),
                "end": end_dt.isoformat(),
            },
            "text": {
                "status": "generated",
                "div": (
                    '<div xmlns="http://www.w3.org/1999/xhtml">'
                    'Consultation completed.</div>'
                ),
            },
        }

        encounter_response = await client.post(
            f"{base_url}/Encounter",
            headers=headers,
            json=encounter,
        )
        encounter_response.raise_for_status()
        created_encounter = encounter_response.json()

        return {
            "message": "Consultation completed successfully",
            "service_request_id": service_request_id,
            "appointment_id": appointment_id,
            "encounter_id": created_encounter.get("id"),
            "encounter_status": created_encounter.get("status"),
            "patient_reference": patient_reference,
            "consultation_summary": summary,
        }

# --------------------------------------------------
# Diagnose Task version-specific retrieval
# --------------------------------------------------

async def get_task_history(task_id: str):
    base_url, headers = get_fhir_config()

    async with httpx.AsyncClient(timeout=30.0) as client:

        # Retrieve Task version 2
        version_response = await client.get(
            f"{base_url}/Task/{task_id}/_history/2",
            headers=headers,
        )

        # Retrieve Task using the search result's full URL
        direct_response = await client.get(
            f"{base_url}/Task/{task_id}",
            headers=headers,
        )

        return {
            "task_id": task_id,
            "version_read": {
                "status_code": version_response.status_code,
                "response": (
                    version_response.text[:1000]
                    if version_response.status_code != 200
                    else version_response.json()
                ),
            },
            "direct_read": {
                "status_code": direct_response.status_code,
                "response": (
                    direct_response.text[:1000]
                    if direct_response.status_code != 200
                    else direct_response.json()
                ),
            },
        }
