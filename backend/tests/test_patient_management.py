import asyncio
import unittest
from unittest.mock import AsyncMock, patch

import httpx

from app import main
from app.routers import patients
from app.services import fhir_service


class FakeFhirResponse:
    def __init__(self, resource):
        self.resource = resource

    def raise_for_status(self):
        return None

    def json(self):
        return self.resource


class FakeFhirClient:
    def __init__(self, patient):
        self.patient = patient
        self.created_resource = None
        self.updated_resource = None

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_args):
        return None

    async def get(self, *_args, **_kwargs):
        return FakeFhirResponse(self.patient)

    async def post(self, *_args, json=None, **_kwargs):
        self.created_resource = json
        created = {**json, "id": "created-id"}
        return FakeFhirResponse(created)

    async def put(self, *_args, json=None, **_kwargs):
        self.updated_resource = json
        return FakeFhirResponse(json)


class PatientRouteTests(unittest.IsolatedAsyncioTestCase):
    async def request(self, method, path, payload=None):
        transport = httpx.ASGITransport(app=main.app)
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://test",
        ) as client:
            return await client.request(method, path, json=payload)

    async def test_patient_search_and_create_routes(self):
        original_get_patients = patients.get_patients
        original_create_patient = patients.create_patient
        get_patients_mock = AsyncMock(return_value={
            "total": 1,
            "entry": [{"resource": {"resourceType": "Patient", "id": "p1"}}],
        })
        create_patient_mock = AsyncMock(return_value={
            "resourceType": "Patient",
            "id": "p2",
        })
        patients.get_patients = get_patients_mock
        patients.create_patient = create_patient_mock
        try:
            listed = await self.request("GET", "/api/patients?name=Alex")
            created = await self.request(
                "POST",
                "/api/patients",
                {
                    "given_name": "Alex",
                    "family_name": "Sample",
                    "gender": "unknown",
                    "birth_date": "2000-01-02",
                },
            )
        finally:
            patients.get_patients = original_get_patients
            patients.create_patient = original_create_patient

        self.assertEqual(listed.status_code, 200)
        self.assertEqual(listed.json()["patients"][0]["id"], "p1")
        self.assertEqual(get_patients_mock.await_args.kwargs["name"], "Alex")
        self.assertEqual(created.status_code, 201)
        self.assertEqual(created.json()["id"], "p2")
        self.assertEqual(
            create_patient_mock.await_args.kwargs["birth_date"],
            "2000-01-02",
        )

    async def test_create_rejects_future_birth_date_and_invalid_gender(self):
        future = await self.request(
            "POST",
            "/api/patients",
            {
                "given_name": "Alex",
                "family_name": "Sample",
                "gender": "other",
                "birth_date": "2999-01-01",
            },
        )
        invalid_gender = await self.request(
            "POST",
            "/api/patients",
            {
                "given_name": "Alex",
                "family_name": "Sample",
                "gender": "not-a-fhir-gender",
                "birth_date": "2000-01-01",
            },
        )
        self.assertEqual(future.status_code, 422)
        self.assertEqual(invalid_gender.status_code, 422)

    async def test_update_route_and_clinical_sections(self):
        original_update_patient = patients.update_patient
        original_get_patient_vitals = patients.get_patient_vitals
        original_get_patient_conditions = patients.get_patient_conditions
        original_get_patient_medications = patients.get_patient_medications
        update_patient_mock = AsyncMock(return_value={
            "resourceType": "Patient",
            "id": "p1",
            "gender": "female",
        })
        patients.update_patient = update_patient_mock
        patients.get_patient_vitals = AsyncMock(return_value={"total": 0, "resources": []})
        patients.get_patient_conditions = AsyncMock(return_value={"total": 0, "resources": []})
        patients.get_patient_medications = AsyncMock(return_value={
            "MedicationRequest": [],
            "MedicationStatement": [],
        })
        try:
            updated = await self.request(
                "PUT",
                "/api/patients/p1",
                {
                    "given_name": "Alex",
                    "family_name": "Sample",
                    "gender": "female",
                    "birth_date": "2000-01-02",
                },
            )
            vitals = await self.request("GET", "/api/patients/p1/vitals")
            conditions = await self.request("GET", "/api/patients/p1/conditions")
            medications = await self.request("GET", "/api/patients/p1/medications")
        finally:
            patients.update_patient = original_update_patient
            patients.get_patient_vitals = original_get_patient_vitals
            patients.get_patient_conditions = original_get_patient_conditions
            patients.get_patient_medications = original_get_patient_medications

        self.assertEqual(updated.status_code, 200)
        self.assertEqual(update_patient_mock.await_args.kwargs["patient_id"], "p1")
        self.assertEqual(vitals.json()["total"], 0)
        self.assertEqual(conditions.json()["resources"], [])
        self.assertEqual(medications.json()["MedicationRequest"], [])


class PatientFhirServiceTests(unittest.TestCase):
    def test_create_builds_a_fhir_r4_patient(self):
        client = FakeFhirClient({})
        with patch.object(fhir_service, "get_fhir_config", return_value=("https://fhir.example", {})):
            with patch.object(fhir_service.httpx, "AsyncClient", return_value=client):
                result = asyncio.run(
                    fhir_service.create_patient(
                        "Alex",
                        "Sample",
                        "unknown",
                        "2000-01-02",
                    )
                )

        self.assertEqual(result["resourceType"], "Patient")
        self.assertEqual(client.created_resource["gender"], "unknown")
        self.assertEqual(client.created_resource["birthDate"], "2000-01-02")
        self.assertEqual(client.created_resource["name"][0]["given"], ["Alex"])

    def test_update_preserves_unedited_patient_fields(self):
        existing = {
            "resourceType": "Patient",
            "id": "p1",
            "meta": {"versionId": "4"},
            "telecom": [{"system": "phone", "value": "preserved"}],
            "name": [
                {"use": "official", "prefix": ["Dr."], "given": ["Old"], "family": "Name"},
                {"use": "nickname", "given": ["Al"]},
            ],
        }
        client = FakeFhirClient(existing)
        with patch.object(fhir_service, "get_fhir_config", return_value=("https://fhir.example", {})):
            with patch.object(fhir_service.httpx, "AsyncClient", return_value=client):
                asyncio.run(
                    fhir_service.update_patient(
                        "p1",
                        "Alex",
                        "Sample",
                        "female",
                        "2000-01-02",
                    )
                )

        updated = client.updated_resource
        self.assertEqual(updated["meta"], existing["meta"])
        self.assertEqual(updated["telecom"], existing["telecom"])
        self.assertEqual(updated["name"][0]["prefix"], ["Dr."])
        self.assertEqual(updated["name"][0]["given"], ["Alex"])
        self.assertEqual(updated["name"][1], existing["name"][1])
        self.assertEqual(updated["gender"], "female")


if __name__ == "__main__":
    unittest.main()
