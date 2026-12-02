import asyncio
import json
import unittest
from unittest.mock import patch

import httpx

from app.services import fhir_service


class FakeFhirResponse:
    def __init__(self, resource=None, status_code=200):
        self.resource = resource
        self.status_code = status_code
        self.content = (
            json.dumps(resource).encode()
            if resource is not None
            else b""
        )

    def raise_for_status(self):
        if self.status_code >= 400:
            request = httpx.Request("GET", "https://fhir.example")
            response = httpx.Response(self.status_code, request=request)
            raise httpx.HTTPStatusError(
                "FHIR request failed",
                request=request,
                response=response,
            )

    def json(self):
        if self.resource is None:
            raise ValueError("No response body")
        return self.resource


class FakeFhirClient:
    def __init__(self, get_responses, post_response=None):
        self.get_responses = list(get_responses)
        self.post_response = post_response
        self.get_calls = []
        self.post_calls = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_):
        return None

    async def get(self, url, **kwargs):
        self.get_calls.append((url, kwargs))
        response = self.get_responses.pop(0)
        if isinstance(response, Exception):
            raise response
        response.url = httpx.Request(
            "GET",
            url,
            params=kwargs.get("params"),
        ).url
        return response

    async def post(self, url, **kwargs):
        self.post_calls.append((url, kwargs))
        return self.post_response


def appointment_resource(
    patient_reference="Patient/patient-1",
    status="booked",
    appointment_id="appointment-1",
):
    return {
        "resourceType": "Appointment",
        "id": appointment_id,
        "status": status,
        "basedOn": [{"reference": "ServiceRequest/referral-1"}],
        "participant": [
            {"actor": {"reference": patient_reference}}
        ],
    }


def encounter_resource(
    encounter_id="encounter-1",
    appointment_reference="Appointment/appointment-1",
    service_request_reference="ServiceRequest/referral-1",
    patient_reference="Patient/patient-1",
    status="finished",
):
    return {
        "resourceType": "Encounter",
        "id": encounter_id,
        "status": status,
        "appointment": [{"reference": appointment_reference}],
        "basedOn": [{"reference": service_request_reference}],
        "subject": {"reference": patient_reference},
    }


def bundle(*resources, links=None):
    result = {
        "resourceType": "Bundle",
        "entry": [{"resource": resource} for resource in resources],
    }
    if links is not None:
        result["link"] = links
    return result


class EncounterRetrievalTests(unittest.TestCase):
    def retrieve_appointments(self, client, headers=None):
        with patch.object(
            fhir_service,
            "get_fhir_config",
            return_value=("https://fhir.example", headers or {}),
        ):
            with patch.object(
                fhir_service.httpx,
                "AsyncClient",
                return_value=client,
            ):
                return asyncio.run(
                    fhir_service.get_referral_appointments("referral-1")
                )

    def appointments_for(self, *encounters):
        client = FakeFhirClient(
            [
                FakeFhirResponse(bundle(appointment_resource())),
                FakeFhirResponse(bundle(*encounters)),
            ]
        )
        result = self.retrieve_appointments(client)
        return result, client

    def test_no_matching_encounter_is_reported_as_uncompleted(self):
        result, client = self.appointments_for()

        self.assertEqual(len(client.get_calls), 2)
        self.assertEqual(
            client.get_calls[1][1]["params"]["appointment"],
            "Appointment/appointment-1",
        )
        self.assertEqual(result["appointments"][0]["encounter_checked"], True)
        self.assertEqual(result["appointments"][0]["encounter_found"], False)
        self.assertIsNone(result["appointments"][0]["encounter_id"])
        self.assertIsNone(result["appointments"][0]["encounter_status"])

    def test_valid_encounter_is_returned_with_appointment(self):
        result, _ = self.appointments_for(encounter_resource())

        self.assertEqual(result["appointments"][0]["encounter_found"], True)
        self.assertEqual(result["appointments"][0]["encounter_id"], "encounter-1")
        self.assertEqual(result["appointments"][0]["encounter_status"], "finished")

    def test_absolute_patient_references_are_matched(self):
        client = FakeFhirClient(
            [
                FakeFhirResponse(bundle(
                    appointment_resource(
                        "https://fhir.example/Patient/patient-1"
                    )
                )),
                FakeFhirResponse(bundle(encounter_resource(
                    patient_reference="https://fhir.example/Patient/patient-1"
                ))),
            ]
        )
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

        self.assertTrue(result["appointments"][0]["encounter_found"])

    def test_encounter_with_wrong_service_request_is_not_associated(self):
        result, _ = self.appointments_for(
            encounter_resource(service_request_reference="ServiceRequest/other")
        )

        self.assertFalse(result["appointments"][0]["encounter_found"])

    def test_encounter_with_wrong_patient_is_not_associated(self):
        result, _ = self.appointments_for(
            encounter_resource(patient_reference="Patient/other")
        )

        self.assertFalse(result["appointments"][0]["encounter_found"])

    def test_multiple_valid_encounters_are_reported_as_ambiguous(self):
        with self.assertRaisesRegex(
            fhir_service.ReferralStateError,
            "Multiple valid Encounters",
        ):
            self.appointments_for(
                encounter_resource("encounter-1"),
                encounter_resource("encounter-2"),
            )

    def test_encounter_search_errors_propagate(self):
        client = FakeFhirClient(
            [
                FakeFhirResponse(bundle(appointment_resource())),
                httpx.RequestError("FHIR unavailable"),
            ]
        )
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
                with self.assertRaises(httpx.RequestError):
                    asyncio.run(
                        fhir_service.get_referral_appointments("referral-1")
                    )

    def test_appointment_search_follows_next_page_with_auth_headers(self):
        headers = {"Authorization": "Bearer test-token"}
        client = FakeFhirClient(
            [
                FakeFhirResponse(bundle(
                    links=[{
                        "relation": "next",
                        "url": (
                            "Appointment?based-on=ServiceRequest%2Freferral-1"
                            "&_count=100&page=2"
                        ),
                    }]
                )),
                FakeFhirResponse(bundle(appointment_resource())),
                FakeFhirResponse(bundle()),
            ]
        )

        result = self.retrieve_appointments(client, headers=headers)

        self.assertEqual(len(result["appointments"]), 1)
        self.assertIn("page=2", str(client.get_calls[1][0]))
        self.assertIn("based-on=", str(client.get_calls[1][0]))
        self.assertIn("_count=100", str(client.get_calls[1][0]))
        self.assertIsNone(client.get_calls[1][1]["params"])
        self.assertEqual(client.get_calls[0][1]["headers"], headers)
        self.assertEqual(client.get_calls[1][1]["headers"], headers)
        self.assertEqual(
            client.get_calls[0][1]["params"]["based-on"],
            "ServiceRequest/referral-1",
        )

    def test_appointment_search_deduplicates_overlapping_pages(self):
        appointment_one = appointment_resource()
        appointment_two = appointment_resource(
            appointment_id="appointment-2"
        )
        client = FakeFhirClient(
            [
                FakeFhirResponse(bundle(
                    appointment_one,
                    links=[{
                        "relation": "next",
                        "url": (
                            "Appointment?based-on=ServiceRequest%2Freferral-1"
                            "&_count=100&page=2"
                        ),
                    }],
                )),
                FakeFhirResponse(bundle(appointment_one, appointment_two)),
                FakeFhirResponse(bundle()),
                FakeFhirResponse(bundle()),
            ]
        )

        result = self.retrieve_appointments(client)

        self.assertEqual(
            [appointment["id"] for appointment in result["appointments"]],
            ["appointment-1", "appointment-2"],
        )
        self.assertEqual(result["total"], 2)

    def test_appointments_without_ids_fail_without_being_deduplicated(self):
        appointment_without_id = appointment_resource()
        del appointment_without_id["id"]
        client = FakeFhirClient(
            [
                FakeFhirResponse(bundle(
                    appointment_without_id,
                    dict(appointment_without_id),
                )),
            ]
        )

        with self.assertRaisesRegex(RuntimeError, "lacks an ID"):
            self.retrieve_appointments(client)

        self.assertEqual(len(client.get_calls), 1)

    def test_encounter_search_follows_next_page(self):
        client = FakeFhirClient(
            [
                FakeFhirResponse(bundle(appointment_resource())),
                FakeFhirResponse(bundle(links=[{
                    "relation": "next",
                    "url": (
                        "Encounter?appointment=Appointment%2Fappointment-1"
                        "&_count=100&page=2"
                    ),
                }])),
                FakeFhirResponse(bundle(encounter_resource())),
            ]
        )

        result = self.retrieve_appointments(client)

        self.assertTrue(result["appointments"][0]["encounter_found"])
        self.assertIn("page=2", str(client.get_calls[2][0]))
        self.assertIsNone(client.get_calls[2][1]["params"])

    def test_multiple_encounters_across_pages_are_ambiguous(self):
        client = FakeFhirClient(
            [
                FakeFhirResponse(bundle(appointment_resource())),
                FakeFhirResponse(bundle(
                    encounter_resource("encounter-1"),
                    links=[{
                        "relation": "next",
                        "url": (
                            "https://fhir.example/Encounter"
                            "?appointment=Appointment%2Fappointment-1"
                            "&_count=100&page=2"
                        ),
                    }],
                )),
                FakeFhirResponse(bundle(encounter_resource("encounter-2"))),
            ]
        )

        with self.assertRaisesRegex(
            fhir_service.ReferralStateError,
            "Multiple valid Encounters",
        ):
            self.retrieve_appointments(client)

        self.assertEqual(len(client.get_calls), 3)

    def test_later_page_failure_does_not_return_partial_appointments(self):
        client = FakeFhirClient(
            [
                FakeFhirResponse(bundle(appointment_resource())),
                FakeFhirResponse(bundle(links=[{
                    "relation": "next",
                    "url": (
                        "Encounter?appointment=Appointment%2Fappointment-1"
                        "&_count=100&page=2"
                    ),
                }])),
                httpx.RequestError("FHIR unavailable on later page"),
            ]
        )

        with self.assertRaises(httpx.RequestError):
            self.retrieve_appointments(client)

    def test_repeated_next_link_stops_pagination_loop(self):
        client = FakeFhirClient(
            [
                FakeFhirResponse(bundle(appointment_resource())),
                FakeFhirResponse(bundle(links=[{
                    "relation": "next",
                    "url": "Encounter?page=2",
                }])),
                FakeFhirResponse(bundle(links=[{
                    "relation": "next",
                    "url": "Encounter?page=2",
                }])),
            ]
        )

        with self.assertRaisesRegex(RuntimeError, "pagination loop"):
            self.retrieve_appointments(client)

        self.assertEqual(len(client.get_calls), 3)


class ConsultationCompletionTests(unittest.TestCase):
    def run_completion(self, client):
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
                return asyncio.run(
                    fhir_service.complete_referral_consultation(
                        service_request_id="referral-1",
                        appointment_id="appointment-1",
                        start="2026-12-10T09:00:00+00:00",
                        end="2026-12-10T09:30:00+00:00",
                        summary="Consultation complete",
                    )
                )

    def test_existing_encounter_is_reused_without_post(self):
        existing = encounter_resource()
        client = FakeFhirClient(
            [
                FakeFhirResponse(appointment_resource()),
                FakeFhirResponse(bundle(existing)),
            ]
        )

        result = self.run_completion(client)

        self.assertEqual(result["encounter_id"], "encounter-1")
        self.assertEqual(result["encounter_status"], "finished")
        self.assertEqual(client.post_calls, [])

    def test_existing_encounter_is_reused_for_fulfilled_appointment(self):
        client = FakeFhirClient(
            [
                FakeFhirResponse(
                    appointment_resource(status="fulfilled")
                ),
                FakeFhirResponse(bundle(encounter_resource())),
            ]
        )

        result = self.run_completion(client)

        self.assertEqual(result["encounter_id"], "encounter-1")
        self.assertEqual(result["encounter_status"], "finished")
        self.assertEqual(client.post_calls, [])

    def test_fulfilled_appointment_without_encounter_is_rejected(self):
        client = FakeFhirClient(
            [
                FakeFhirResponse(
                    appointment_resource(status="fulfilled")
                ),
                FakeFhirResponse(bundle()),
            ]
        )

        with self.assertRaisesRegex(
            fhir_service.ReferralStateError,
            "Only booked appointments",
        ):
            self.run_completion(client)

        self.assertEqual(len(client.get_calls), 2)
        self.assertEqual(client.post_calls, [])

    def test_mismatched_appointment_identity_is_rejected(self):
        client = FakeFhirClient(
            [
                FakeFhirResponse(
                    appointment_resource(appointment_id="other")
                ),
            ]
        )

        with self.assertRaisesRegex(
            fhir_service.ReferralStateError,
            "not the requested Appointment",
        ):
            self.run_completion(client)

        self.assertEqual(len(client.get_calls), 1)
        self.assertEqual(client.post_calls, [])

    def test_conditional_create_uses_appointment_search_header(self):
        created = encounter_resource()
        client = FakeFhirClient(
            [
                FakeFhirResponse(appointment_resource()),
                FakeFhirResponse(bundle()),
                FakeFhirResponse(bundle({
                    "resourceType": "Task",
                    "id": "task-1",
                    "status": "in-progress",
                    "businessStatus": {"text": "Appointment scheduled"},
                })),
            ],
            post_response=FakeFhirResponse(created, status_code=201),
        )

        result = self.run_completion(client)

        self.assertEqual(len(client.post_calls), 1)
        _, request = client.post_calls[0]
        self.assertEqual(
            request["headers"]["If-None-Exist"],
            "appointment=Appointment/appointment-1",
        )
        self.assertEqual(result["encounter_id"], "encounter-1")

    def test_conditional_create_reuses_concurrent_result(self):
        concurrent = encounter_resource()
        client = FakeFhirClient(
            [
                FakeFhirResponse(appointment_resource()),
                FakeFhirResponse(bundle()),
                FakeFhirResponse(bundle({
                    "resourceType": "Task",
                    "id": "task-1",
                    "status": "in-progress",
                    "businessStatus": {"text": "Appointment scheduled"},
                })),
            ],
            post_response=FakeFhirResponse(concurrent, status_code=200),
        )

        result = self.run_completion(client)

        self.assertEqual(result["encounter_id"], "encounter-1")
        self.assertEqual(result["message"], "Consultation Encounter already exists")
        self.assertEqual(len(client.post_calls), 1)

    def test_conditional_create_without_body_resolves_concurrent_result(self):
        concurrent = encounter_resource()
        client = FakeFhirClient(
            [
                FakeFhirResponse(appointment_resource()),
                FakeFhirResponse(bundle()),
                FakeFhirResponse(bundle({
                    "resourceType": "Task",
                    "id": "task-1",
                    "status": "in-progress",
                    "businessStatus": {"text": "Appointment scheduled"},
                })),
                FakeFhirResponse(bundle(concurrent)),
            ],
            post_response=FakeFhirResponse(status_code=200),
        )

        result = self.run_completion(client)

        self.assertEqual(result["encounter_id"], "encounter-1")
        self.assertEqual(result["message"], "Consultation Encounter already exists")
        self.assertEqual(len(client.post_calls), 1)

    def test_mismatched_conditional_create_response_is_rejected(self):
        client = FakeFhirClient(
            [
                FakeFhirResponse(appointment_resource()),
                FakeFhirResponse(bundle()),
                FakeFhirResponse(bundle({
                    "resourceType": "Task",
                    "id": "task-1",
                    "status": "in-progress",
                    "businessStatus": {"text": "Appointment scheduled"},
                })),
            ],
            post_response=FakeFhirResponse(
                encounter_resource(
                    service_request_reference="ServiceRequest/other"
                ),
                status_code=201,
            ),
        )

        with self.assertRaisesRegex(
            fhir_service.ReferralStateError,
            "mismatched references",
        ):
            self.run_completion(client)

    def test_failed_encounter_lookup_does_not_post(self):
        client = FakeFhirClient(
            [
                FakeFhirResponse(appointment_resource()),
                httpx.RequestError("FHIR unavailable"),
            ]
        )

        with self.assertRaises(httpx.RequestError):
            self.run_completion(client)

        self.assertEqual(client.post_calls, [])

    def test_later_encounter_page_failure_does_not_post(self):
        client = FakeFhirClient(
            [
                FakeFhirResponse(appointment_resource()),
                FakeFhirResponse(bundle(links=[{
                    "relation": "next",
                    "url": (
                        "Encounter?appointment=Appointment%2Fappointment-1"
                        "&_count=100&page=2"
                    ),
                }])),
                httpx.RequestError("FHIR unavailable on later page"),
            ]
        )

        with self.assertRaises(httpx.RequestError):
            self.run_completion(client)

        self.assertEqual(len(client.get_calls), 3)
        self.assertEqual(client.post_calls, [])


if __name__ == "__main__":
    unittest.main()
