
from pathlib import Path
from datetime import datetime, timezone
from uuid import uuid4
import os
import re

import httpx
from dotenv import load_dotenv


# --------------------------------------------------
# 1. Load FHIR configuration
# --------------------------------------------------

env_path = Path(__file__).resolve().parent / ".env"
load_dotenv(env_path)

FHIR_BASE_URL = os.getenv("FHIR_BASE_URL")
FHIR_TOKEN = os.getenv("FHIR_TOKEN")

if not FHIR_BASE_URL or not FHIR_TOKEN:
    raise SystemExit(
        "FHIR configuration missing. Check backend/.env"
    )


# --------------------------------------------------
# 2. Configuration
# --------------------------------------------------

PATIENT_ID = "2d68ad16-268a-478c-1f84-d0f1976e1a46"

BASE_URL = FHIR_BASE_URL.rstrip("/")

HEADERS = {
    "Authorization": f"Bearer {FHIR_TOKEN}",
    "Accept": "application/fhir+json",
    "Content-Type": "application/fhir+json",
    "Prefer": "return=representation",
}

REFERRAL_IDENTIFIER = str(uuid4())
TASK_IDENTIFIER = str(uuid4())

now = datetime.now(timezone.utc).isoformat()


# --------------------------------------------------
# 3. Helper to extract the created FHIR resource ID
# --------------------------------------------------

def get_created_resource_id(response: httpx.Response):
    # First try the returned FHIR resource representation.
    try:
        resource = response.json()
        resource_id = resource.get("id")

        if resource_id:
            return resource_id

    except ValueError:
        pass

    # Otherwise, extract the ID from the Location header.
    location = response.headers.get("Location", "")

    match = re.search(
        r"/(?:_history/[^/]+)?([^/?]+)(?:/_history/[^/]+)?$",
        location,
    )

    if match:
        return match.group(1)

    return None


# --------------------------------------------------
# 4. Create ServiceRequest
# --------------------------------------------------

service_request = {
    "resourceType": "ServiceRequest",
    "identifier": [
        {
            "system": "https://carebridge.example/identifiers/referral",
            "value": REFERRAL_IDENTIFIER,
        }
    ],
    "status": "active",
    "intent": "order",
    "priority": "routine",
    "code": {
        "text": "Synthetic specialist referral - CareBridge demo"
    },
    "subject": {
        "reference": f"Patient/{PATIENT_ID}"
    },
    "authoredOn": now,
}


# --------------------------------------------------
# 5. Create Task linked to ServiceRequest
# --------------------------------------------------

def build_task(service_request_id: str):
    return {
        "resourceType": "Task",
        "identifier": [
            {
                "system": "https://carebridge.example/identifiers/task",
                "value": TASK_IDENTIFIER,
            }
        ],
        "status": "requested",
        "intent": "order",
        "priority": "routine",
        "code": {
            "text": "Process referral"
        },
        "businessStatus": {
            "text": "Awaiting acknowledgement"
        },
        "focus": {
            "reference": f"ServiceRequest/{service_request_id}"
        },
        "for": {
            "reference": f"Patient/{PATIENT_ID}"
        },
        "authoredOn": now,
    }


# --------------------------------------------------
# 6. Execute the two FHIR create operations
# --------------------------------------------------

def main():
    print("\nCAREBRIDGE - CREATE SYNTHETIC REFERRAL")
    print("=" * 45)

    print("Patient reference:", f"Patient/{PATIENT_ID}")
    print("\nThis operation will create:")
    print("1. One ServiceRequest")
    print("2. One linked Task")

    confirmation = input(
        "\nType CREATE to continue: "
    ).strip()

    if confirmation != "CREATE":
        print("Operation cancelled.")
        return

    with httpx.Client(
        headers=HEADERS,
        timeout=30,
    ) as client:

        # Verify that the Patient reference exists.
        print("\nChecking Patient reference...")

        patient_response = client.get(
            f"{BASE_URL}/Patient/{PATIENT_ID}"
        )
        patient_response.raise_for_status()

        print("Patient reference verified.")

        # Create ServiceRequest.
        print("\nCreating ServiceRequest...")

        sr_response = client.post(
            f"{BASE_URL}/ServiceRequest",
            json=service_request,
        )
        sr_response.raise_for_status()

        service_request_id = get_created_resource_id(
            sr_response
        )

        if not service_request_id:
            print(
                "ServiceRequest was accepted, but its ID "
                "could not be extracted."
            )
            print("HTTP status:", sr_response.status_code)
            print("Location:", sr_response.headers.get("Location"))
            print("Response:", sr_response.text[:1000])
            print(
                "Task was NOT created. Inspect the server "
                "before retrying."
            )
            return

        print("ServiceRequest created successfully.")
        print("ServiceRequest ID:", service_request_id)

        # Create linked Task.
        print("\nCreating linked Task...")

        task = build_task(service_request_id)

        try:
            task_response = client.post(
                f"{BASE_URL}/Task",
                json=task,
            )
            task_response.raise_for_status()

        except httpx.HTTPStatusError as exc:
            print("\nTask creation failed.")
            print("HTTP status:", exc.response.status_code)
            print("Response:", exc.response.text[:2000])
            print(
                "\nThe ServiceRequest already exists. "
                "Do not rerun the entire script blindly."
            )
            return

        task_id = get_created_resource_id(task_response)

        print("Task created successfully.")
        print("Task ID:", task_id or "Created; ID not returned")

        # Final summary.
        print("\n" + "=" * 45)
        print("CAREBRIDGE REFERRAL CREATED")
        print("=" * 45)

        print("Patient:", f"Patient/{PATIENT_ID}")
        print("ServiceRequest:", f"ServiceRequest/{service_request_id}")

        if task_id:
            print("Task:", f"Task/{task_id}")

        print("\nInitial workflow status:")
        print("Referral status: active")
        print("Task status: requested")
        print("Business status: Awaiting acknowledgement")

        print("\nCreation process completed.")


if __name__ == "__main__":
    try:
        main()

    except httpx.HTTPStatusError as exc:
        print("\nFHIR HTTP error:", exc.response.status_code)
        print("Response:", exc.response.text[:2000])

    except httpx.RequestError as exc:
        print("\nFHIR connection error:", str(exc))
