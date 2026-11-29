
from pathlib import Path
import os

import httpx
from dotenv import load_dotenv


# --------------------------------------------------
# 1. Load FHIR configuration
# --------------------------------------------------

env_path = Path(__file__).resolve().parent / ".env"
load_dotenv(dotenv_path=env_path)

FHIR_BASE_URL = os.getenv("FHIR_BASE_URL")
FHIR_TOKEN = os.getenv("FHIR_TOKEN")


if not FHIR_BASE_URL or not FHIR_TOKEN:
    print("ERROR: FHIR configuration is missing.")
    raise SystemExit(1)


# --------------------------------------------------
# 2. Connect to Medblocks FHIR server
# --------------------------------------------------

headers = {
    "Authorization": f"Bearer {FHIR_TOKEN}",
    "Accept": "application/fhir+json",
}

print("\nConnecting to Medblocks FHIR server...")


try:
    response = httpx.get(
        f"{FHIR_BASE_URL.rstrip('/')}/metadata",
        headers=headers,
        timeout=30.0,
    )

    response.raise_for_status()
    metadata = response.json()

    print("\nConnection successful!")

    # --------------------------------------------------
    # 3. Display server information
    # --------------------------------------------------

    print("\nFHIR Version:", metadata.get("fhirVersion", "Unknown"))

    software = metadata.get("software", {})

    print("Server Software:", software.get("name", "Unknown"))
    print("Software Version:", software.get("version", "Unknown"))

    # --------------------------------------------------
    # 4. Identify referral-related FHIR resources
    # --------------------------------------------------

    target_resources = [
        "Patient",
        "ServiceRequest",
        "Task",
        "Appointment",
        "Encounter",
        "Communication",
        "DiagnosticReport",
    ]

    found_resources = set()

    print("\n========================================")
    print("FHIR REFERRAL RESOURCE OPERATIONS")
    print("========================================")

    for rest in metadata.get("rest", []):

        for resource in rest.get("resource", []):

            resource_type = resource.get("type")

            if resource_type not in target_resources:
                continue

            found_resources.add(resource_type)

            # Supported resource-level interactions
            interactions = [
                item.get("code")
                for item in resource.get("interaction", [])
            ]

            # Supported search parameters
            search_params = [
                item.get("name")
                for item in resource.get("searchParam", [])
            ]

            print(f"\nResource: {resource_type}")

            print(
                "Supported interactions:",
                interactions if interactions else "Not advertised"
            )

            print(
                "Search parameters:",
                search_params if search_params else "Not advertised"
            )

    # --------------------------------------------------
    # 5. Display resource availability
    # --------------------------------------------------

    print("\n========================================")
    print("REFERRAL RESOURCE AVAILABILITY")
    print("========================================")

    for resource_type in target_resources:

        if resource_type in found_resources:
            print(f"{resource_type}: Available")
        else:
            print(f"{resource_type}: Not advertised")

    # --------------------------------------------------
    # 6. Display system-level interactions
    # --------------------------------------------------

    print("\n========================================")
    print("SYSTEM-LEVEL INTERACTIONS")
    print("========================================")

    for rest in metadata.get("rest", []):

        for interaction in rest.get("interaction", []):

            print("-", interaction.get("code"))

    print("\nFHIR metadata inspection completed.")

except httpx.HTTPStatusError as exc:

    print("\nFHIR HTTP Error:", exc.response.status_code)
    print("Response:", exc.response.text[:500])

except httpx.RequestError as exc:

    print("\nFHIR connection error:", str(exc))

except Exception as exc:

    print("\nUnexpected error:", str(exc))
