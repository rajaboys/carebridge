import asyncio
import unittest
from unittest.mock import AsyncMock, patch

import httpx

from app import main
from app.routers import referrals
from app.services import fhir_service


class FakeFhirResponse:
    def __init__(self, resource):
        self.resource = resource

    def raise_for_status(self):
        return None

    def json(self):
        return self.resource


class FakeFhirClient:
    def __init__(self, resource):
        self.resource = resource
        self.get_calls = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_):
        return None

    async def get(self, url, **kwargs):
        self.get_calls.append((url, kwargs))
        response = FakeFhirResponse(self.resource)
        response.url = httpx.Request(
            "GET",
            url,
            params=kwargs.get("params"),
        ).url
        return response


class ReferralAppointmentServiceTests(unittest.TestCase):
    def test_searches_and_returns_only_appointments_based_on_referral(self):
        bundle = {
            "resourceType": "Bundle",
            "entry": [
                {
                    "resource": {
                        "resourceType": "Appointment",
                        "id": "appointment-1",
                        "status": "booked",
                        "start": "2026-12-10T09:00:00Z",
                        "end": "2026-12-10T09:30:00Z",
                        "description": "Cardiology consultation",
                        "basedOn": [
                            {"reference": "ServiceRequest/referral-1"}
                        ],
                        "participant": [
                            {
                                "actor": {
                                    "reference": "Patient/patient-1"
                                }
                            }
                        ],
                    }
                },
                {
                    "resource": {
                        "resourceType": "Appointment",
                        "id": "appointment-2",
                        "basedOn": [
                            {"reference": "ServiceRequest/another-referral"}
                        ],
                    }
                },
                {
                    "resource": {
                        "resourceType": "Patient",
                        "id": "patient-1",
                    }
                },
            ],
        }
        client = FakeFhirClient(bundle)

        with patch.object(
            fhir_service,
            "get_fhir_config",
            return_value=("https://fhir.example", {}),
        ):
            with patch.object(
                fhir_service.httpx,
                "AsyncClient",
                return_value=client,
            ):
                result = asyncio.run(
                    fhir_service.get_referral_appointments("referral-1")
                )

        self.assertEqual(len(client.get_calls), 2)
        url, request = client.get_calls[0]
        self.assertEqual(url, "https://fhir.example/Appointment")
        self.assertEqual(
            request["params"]["based-on"],
            "ServiceRequest/referral-1",
        )
        encounter_url, encounter_request = client.get_calls[1]
        self.assertEqual(encounter_url, "https://fhir.example/Encounter")
        self.assertEqual(
            encounter_request["params"]["appointment"],
            "Appointment/appointment-1",
        )
        self.assertEqual(result["total"], 1)
        self.assertEqual(
            result["appointments"],
            [
                {
                    "id": "appointment-1",
                    "status": "booked",
                    "start": "2026-12-10T09:00:00Z",
                    "end": "2026-12-10T09:30:00Z",
                    "description": "Cardiology consultation",
                    "based_on": "referral-1",
                    "patient_reference": "Patient/patient-1",
                    "encounter_checked": True,
                    "encounter_found": False,
                    "encounter_id": None,
                    "encounter_status": None,
                }
            ],
        )

    def test_returns_empty_list_when_fhir_search_has_no_matches(self):
        client = FakeFhirClient({"resourceType": "Bundle", "entry": []})

        with patch.object(
            fhir_service,
            "get_fhir_config",
            return_value=("https://fhir.example", {}),
        ):
            with patch.object(
                fhir_service.httpx,
                "AsyncClient",
                return_value=client,
            ):
                result = asyncio.run(
                    fhir_service.get_referral_appointments("referral-1")
                )

        self.assertEqual(result["total"], 0)
        self.assertEqual(result["appointments"], [])


class ReferralAppointmentRouteTests(unittest.IsolatedAsyncioTestCase):
    async def request(self, path):
        transport = httpx.ASGITransport(app=main.app)
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://test",
        ) as client:
            return await client.get(path)

    async def test_get_route_returns_linked_appointments(self):
        expected = {
            "service_request_id": "referral-1",
            "total": 0,
            "appointments": [],
        }
        with patch.object(
            referrals,
            "get_referral_appointments",
            new=AsyncMock(return_value=expected),
        ) as get_appointments:
            response = await self.request(
                "/api/referrals/referral-1/appointments"
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), expected)
        get_appointments.assert_awaited_once_with("referral-1")

    async def test_get_route_reports_fhir_request_failures(self):
        with patch.object(
            referrals,
            "get_referral_appointments",
            new=AsyncMock(side_effect=httpx.RequestError("connection failed")),
        ):
            response = await self.request(
                "/api/referrals/referral-1/appointments"
            )

        self.assertEqual(response.status_code, 502)
        self.assertIn("Unable to retrieve appointments", response.json()["detail"])


if __name__ == "__main__":
    unittest.main()
