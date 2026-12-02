import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import type {
  ReferralAppointmentsResponse,
  SessionAppointment,
} from "../../types/referral";
import { ReferralDetails } from "./ReferralDetails";

const serviceMocks = vi.hoisted(() => ({
  getReferral: vi.fn(),
  getAudit: vi.fn(),
  getTaskHistory: vi.fn(),
  getReferralAppointments: vi.fn(),
  completeConsultation: vi.fn(),
  triage: vi.fn(),
  informationReceived: vi.fn(),
}));

vi.mock("../../services/referralService", () => ({
  referralService: serviceMocks,
}));

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

function renderReferralDetails(sessionAppointments: SessionAppointment[] = []) {
  return render(
    <ReferralDetails
      referralId="referral-1"
      patients={[]}
      sessionAppointments={sessionAppointments}
      onBack={vi.fn()}
      onAppointmentCreated={vi.fn()}
      onConsultationCompleted={vi.fn()}
      onUpdated={vi.fn().mockResolvedValue(undefined)}
    />,
  );
}

function finishedAppointmentResponse(): ReferralAppointmentsResponse {
  return {
    service_request_id: "referral-1",
    total: 1,
    appointments: [
      {
        id: "appointment-1",
        status: "booked",
        start: "2026-12-10T09:00:00Z",
        end: "2026-12-10T09:30:00Z",
        description: "Consultation",
        based_on: "referral-1",
        patient_reference: "Patient/patient-1",
        encounter_checked: true,
        encounter_found: true,
        encounter_id: "encounter-1",
        encounter_status: "finished",
      },
    ],
  };
}

function pendingAppointmentResponse(): ReferralAppointmentsResponse {
  const response = finishedAppointmentResponse();
  return {
    ...response,
    appointments: response.appointments.map((appointment) => ({
      ...appointment,
      encounter_found: false,
      encounter_id: null,
      encounter_status: null,
    })),
  };
}

describe("ReferralDetails Encounter status", () => {
  it("restores finished status on refresh and hides the completion form", async () => {
    serviceMocks.getReferral.mockResolvedValue({
      id: "referral-1",
      patient_reference: "Patient/patient-1",
      reason: "Consultation",
      status: "active",
      priority: null,
      authored_on: null,
      tasks: [],
    });
    serviceMocks.getAudit.mockResolvedValue({ events: [] });
    serviceMocks.getReferralAppointments.mockResolvedValue(
      finishedAppointmentResponse(),
    );

    renderReferralDetails();

    expect(await screen.findByText("Encounter finished")).toBeTruthy();
    expect(
      screen.queryByRole("button", { name: "Complete consultation" }),
    ).toBeNull();

    fireEvent.click(screen.getByRole("button", { name: /Refresh/ }));

    await waitFor(() => {
      expect(serviceMocks.getReferralAppointments).toHaveBeenCalledTimes(2);
      expect(screen.getByText("Encounter finished")).toBeTruthy();
    });
    expect(
      screen.queryByRole("button", { name: "Complete consultation" }),
    ).toBeNull();
  });

  it("does not offer completion when Encounter status retrieval fails", async () => {
    serviceMocks.getReferral.mockResolvedValue({
      id: "referral-1",
      patient_reference: "Patient/patient-1",
      reason: "Consultation",
      status: "active",
      priority: null,
      authored_on: null,
      tasks: [],
    });
    serviceMocks.getAudit.mockResolvedValue({ events: [] });
    serviceMocks.getReferralAppointments.mockRejectedValue(
      new Error("FHIR Encounter search failed"),
    );

    renderReferralDetails([
      {
        id: "appointment-1",
        status: "booked",
        start: "2026-12-10T09:00:00Z",
        end: "2026-12-10T09:30:00Z",
        description: "Consultation",
        based_on: "referral-1",
        patient_reference: "Patient/patient-1",
        service_request_id: "referral-1",
      },
    ]);

    expect(
      await screen.findByText(/Completion is disabled until status can be verified/),
    ).toBeTruthy();
    expect(
      screen.queryByRole("button", { name: "Complete consultation" }),
    ).toBeNull();
  });

  it("updates a retrieved appointment after successful completion", async () => {
    serviceMocks.getReferral.mockResolvedValue({
      id: "referral-1",
      patient_reference: "Patient/patient-1",
      reason: "Consultation",
      status: "active",
      priority: null,
      authored_on: null,
      tasks: [],
    });
    serviceMocks.getAudit.mockResolvedValue({ events: [] });
    serviceMocks.getReferralAppointments.mockResolvedValue(
      pendingAppointmentResponse(),
    );
    serviceMocks.completeConsultation.mockResolvedValue({
      message: "Consultation completed successfully",
      service_request_id: "referral-1",
      appointment_id: "appointment-1",
      encounter_id: "encounter-1",
      encounter_status: "finished",
      encounter_found: true,
      patient_reference: "Patient/patient-1",
      consultation_summary: "Consultation complete",
    });

    renderReferralDetails();

    await screen.findByRole("button", { name: "Complete consultation" });
    fireEvent.change(screen.getByLabelText("Consultation start"), {
      target: { value: "2026-12-10T09:00" },
    });
    fireEvent.change(screen.getByLabelText("Consultation end"), {
      target: { value: "2026-12-10T09:30" },
    });
    fireEvent.change(screen.getByLabelText("Consultation summary"), {
      target: { value: "Consultation complete" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Complete consultation" }));

    expect(await screen.findByText("Encounter finished")).toBeTruthy();
    expect(
      screen.queryByRole("button", { name: "Complete consultation" }),
    ).toBeNull();
  });
});

describe("ReferralDetails workflow actions", () => {
  function loadReferral(businessStatus: string, taskStatus: string) {
    serviceMocks.getReferral.mockResolvedValue({
      id: "referral-1",
      patient_reference: "Patient/patient-1",
      reason: "Consultation",
      status: "active",
      priority: null,
      authored_on: null,
      tasks: [
        {
          id: "task-1",
          status: taskStatus,
          business_status: businessStatus,
          owner: null,
        },
      ],
    });
    serviceMocks.getAudit.mockResolvedValue({ events: [] });
    serviceMocks.getTaskHistory.mockResolvedValue(null);
    serviceMocks.getReferralAppointments.mockResolvedValue({
      service_request_id: "referral-1",
      total: 0,
      appointments: [],
    });
  }

  it("shows triage actions for Information Received", async () => {
    loadReferral("Information received", "in-progress");

    renderReferralDetails();

    expect(await screen.findByRole("button", { name: "Accept referral" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Reject referral" })).toBeTruthy();
    expect(
      screen.getByRole("button", { name: "Request additional information" }),
    ).toBeTruthy();
    expect(
      screen.queryByRole("button", { name: "Record information received" }),
    ).toBeNull();
    expect(
      screen.queryByText("No workflow action is currently available for this Task state."),
    ).toBeNull();
  });

  it("shows the receipt form only for Awaiting information", async () => {
    loadReferral("Awaiting information", "on-hold");

    renderReferralDetails();

    expect(
      await screen.findByRole("button", { name: "Record information received" }),
    ).toBeTruthy();
    expect(screen.getByLabelText("Information received")).toBeTruthy();
    expect(screen.getByLabelText("Reason / context")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Accept referral" })).toBeNull();
    expect(
      screen.queryByRole("button", { name: "Request additional information" }),
    ).toBeNull();
  });
});
