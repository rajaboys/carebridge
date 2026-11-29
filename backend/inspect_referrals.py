
from pathlib import Path
import os
import httpx
from dotenv import load_dotenv

env_path = Path(__file__).resolve().parent / ".env"
load_dotenv(env_path)

base_url = os.getenv("FHIR_BASE_URL")
token = os.getenv("FHIR_TOKEN")

if not base_url or not token:
    raise SystemExit("FHIR configuration missing")

headers = {
    "Authorization": f"Bearer {token}",
    "Accept": "application/fhir+json",
}

try:
    response = httpx.get(
        f"{base_url.rstrip('/')}/Patient",
        headers=headers,
        params={"_count": 1},
        timeout=30,
    )

    response.raise_for_status()
    bundle = response.json()

    entries = bundle.get("entry", [])

    if not entries:
        print("No Patient records found.")
        raise SystemExit(0)

    patient = entries[0]["resource"]

    print("\nPatient resource inspection")
    print("FHIR ID:", patient.get("id"))
    print("Resource type:", patient.get("resourceType"))
    print("Gender:", patient.get("gender"))
    print("FHIR reference:", f"Patient/{patient.get('id')}")

    print("\nInspection complete.")

except httpx.HTTPStatusError as exc:
    print("FHIR HTTP error:", exc.response.status_code)
except httpx.RequestError as exc:
    print("Connection error:", str(exc))
