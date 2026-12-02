import asyncio
import copy
import unittest
from contextlib import contextmanager
from unittest.mock import patch

from fastapi import HTTPException

from app.services import fhir_service
from app.routers import referrals as referrals_router


class FakeFhirResponse:
    def __init__(self, resource):
        self.resource = resource

    def raise_for_status(self):
        return None

    def json(self):
        return copy.deepcopy(self.resource)


class FakeFhirClient:
    def __init__(self, task):
        self.task = copy.deepcopy(task)
        self.get_calls = []
        self.put_calls = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_):
        return None

    async def get(self, url, **kwargs):
        self.get_calls.append((url, kwargs))
        if url.endswith("/ServiceRequest/referral-1"):
            return FakeFhirResponse({
                "resourceType": "ServiceRequest",
                "id": "referral-1",
                "status": "active",
            })
        if url.endswith("/Task"):
            return FakeFhirResponse({
                "resourceType": "Bundle",
                "entry": [{"resource": self.task}],
            })
        raise AssertionError(f"Unexpected FHIR GET: {url}")

    async def put(self, url, **kwargs):
        self.put_calls.append((url, kwargs))
        self.task = copy.deepcopy(kwargs["json"])
        return FakeFhirResponse(self.task)


class FailingUpdateFhirClient(FakeFhirClient):
    async def put(self, url, **kwargs):
        self.put_calls.append((url, kwargs))
        raise RuntimeError("FHIR Task update failed")


def task_resource(status, business_status):
    return {
        "resourceType": "Task",
        "id": "task-1",
        "status": status,
        "businessStatus": {"text": business_status},
        "focus": {"reference": "ServiceRequest/referral-1"},
    }


@contextmanager
def mocked_fhir(client):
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
            with patch.object(
                fhir_service,
                "record_workflow_event",
                return_value={"event_id": "event-1"},
            ) as record_event:
                yield record_event


class ReferralWorkflowTests(unittest.TestCase):
    def test_acknowledgement_endpoint_records_one_event_after_task_update(self):
        client = FakeFhirClient(task_resource("requested", "Awaiting acknowledgement"))

        with mocked_fhir(client) as record_event:
            with patch.object(
                referrals_router,
                "record_workflow_event",
                record_event,
            ):
                result = asyncio.run(
                    referrals_router.acknowledge_referral_endpoint(
                        "referral-1"
                    )
                )

        self.assertEqual(len(client.put_calls), 1)
        record_event.assert_called_once_with(
            service_request_id="referral-1",
            task_id="task-1",
            event_type="REFERRAL_ACKNOWLEDGED",
            previous_status="requested",
            new_status="in-progress",
            actor="demo-user",
            reason="Receiving department acknowledged referral",
        )
        self.assertEqual(
            result["message"],
            "Referral acknowledged successfully",
        )
        self.assertEqual(result["audit_event"]["event_id"], "event-1")

    def test_failed_acknowledgement_does_not_record_an_audit_event(self):
        client = FailingUpdateFhirClient(
            task_resource("requested", "Awaiting acknowledgement")
        )

        with mocked_fhir(client) as record_event:
            with patch.object(
                referrals_router,
                "record_workflow_event",
                record_event,
            ):
                with self.assertRaises(HTTPException) as raised:
                    asyncio.run(
                        referrals_router.acknowledge_referral_endpoint(
                            "referral-1"
                        )
                    )

        self.assertEqual(raised.exception.status_code, 502)
        self.assertEqual(len(client.put_calls), 1)
        record_event.assert_not_called()

    def test_information_received_task_supports_each_triage_decision(self):
        expected = {
            "accepted": ("in-progress", "Accepted"),
            "rejected": ("rejected", "Rejected"),
            "more_information": ("on-hold", "Awaiting information"),
        }

        for business_status in (
            "Information Received",
            "Information received",
        ):
            for decision, expected_state in expected.items():
                with self.subTest(
                    business_status=business_status,
                    decision=decision,
                ):
                    client = FakeFhirClient(
                        task_resource("in-progress", business_status)
                    )
                    with mocked_fhir(client) as record_event:
                        result = asyncio.run(
                            fhir_service.triage_referral(
                                "referral-1",
                                decision,
                                "Clinical review",
                            )
                        )

                    self.assertEqual(
                        (
                            result["task"]["status"],
                            result["task"]["business_status"],
                        ),
                        expected_state,
                    )
                    self.assertEqual(len(client.put_calls), 1)
                    self.assertEqual(
                        client.put_calls[0][0],
                        "https://fhir.example/Task/task-1",
                    )
                    self.assertEqual(record_event.call_count, 1)
                    self.assertEqual(
                        record_event.call_args.kwargs["event_type"],
                        f"REFERRAL_TRIAGED_{decision.upper()}",
                    )

    def test_acknowledged_task_keeps_existing_triage_behavior(self):
        client = FakeFhirClient(task_resource("in-progress", "Acknowledged"))

        with mocked_fhir(client) as record_event:
            result = asyncio.run(
                fhir_service.triage_referral(
                    "referral-1",
                    "accepted",
                    "Clinical review",
                )
            )

        self.assertEqual(result["task"]["business_status"], "Accepted")
        self.assertEqual(len(client.put_calls), 1)
        self.assertEqual(record_event.call_count, 1)
        self.assertEqual(
            record_event.call_args.kwargs["event_type"],
            "REFERRAL_TRIAGED_ACCEPTED",
        )

    def test_information_received_records_task_transition_once(self):
        client = FakeFhirClient(task_resource("on-hold", "Awaiting information"))

        with mocked_fhir(client) as record_event:
            result = asyncio.run(
                fhir_service.record_information_received(
                    "referral-1",
                    "Updated clinical details",
                    "Requester provided the requested details",
                )
            )

        self.assertEqual(result["task"]["status"], "in-progress")
        self.assertEqual(result["task"]["business_status"], "Information received")
        self.assertEqual(len(client.put_calls), 1)
        self.assertEqual(client.put_calls[0][0], "https://fhir.example/Task/task-1")
        self.assertEqual(record_event.call_count, 1)
        self.assertEqual(
            record_event.call_args.kwargs["event_type"],
            "REFERRAL_INFORMATION_RECEIVED",
        )
        self.assertEqual(record_event.call_args.kwargs["previous_status"], "on-hold")
        self.assertEqual(record_event.call_args.kwargs["new_status"], "in-progress")

    def test_information_request_and_response_cycle_can_repeat(self):
        client = FakeFhirClient(
            task_resource("in-progress", "Information Received")
        )

        with mocked_fhir(client) as record_event:
            for _ in range(2):
                asyncio.run(
                    fhir_service.triage_referral(
                        "referral-1",
                        "more_information",
                        "More details required",
                    )
                )
                self.assertEqual(client.task["status"], "on-hold")
                self.assertEqual(
                    client.task["businessStatus"]["text"],
                    "Awaiting information",
                )

                asyncio.run(
                    fhir_service.record_information_received(
                        "referral-1",
                        "Additional details supplied",
                        "Requester responded",
                    )
                )
                self.assertEqual(client.task["status"], "in-progress")
                self.assertEqual(
                    client.task["businessStatus"]["text"],
                    "Information received",
                )

        self.assertEqual(len(client.put_calls), 4)
        self.assertEqual(record_event.call_count, 4)
        self.assertEqual(
            [
                call.kwargs["event_type"]
                for call in record_event.call_args_list
            ],
            [
                "REFERRAL_TRIAGED_MORE_INFORMATION",
                "REFERRAL_INFORMATION_RECEIVED",
                "REFERRAL_TRIAGED_MORE_INFORMATION",
                "REFERRAL_INFORMATION_RECEIVED",
            ],
        )
        self.assertTrue(
            all(
                url.endswith("/Task/task-1")
                for url, _ in client.put_calls
            )
        )


if __name__ == "__main__":
    unittest.main()
