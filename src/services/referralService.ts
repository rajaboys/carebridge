import { request } from "./api";
import type {
  AppointmentResponse,
  AuditResponse,
  ConsultationResponse,
  CreatedReferral,
  FhirClinicalResource,
  Patient,
  PatientList,
  PatientMedications,
  PatientWrite,
  Referral,
  ReferralAppointmentsResponse,
  ReferralList,
  ResourceSearchResult,
  TaskHistoryResult,
} from "../types/referral";

const json = (body: unknown): RequestInit => ({
  method: "POST",
  body: JSON.stringify(body),
});

export const referralService = {
  getPatients: () => request<PatientList>("/api/patients"),
  searchPatients: (name: string) =>
    request<PatientList>(`/api/patients${name ? `?name=${encodeURIComponent(name)}` : ""}`),
  getPatient: (id: string) =>
    request<Patient>(`/api/patients/${encodeURIComponent(id)}`),
  createPatient: (patient: PatientWrite) =>
    request<Patient>("/api/patients", {
      method: "POST",
      body: JSON.stringify(patient),
    }),
  updatePatient: (id: string, patient: PatientWrite) =>
    request<Patient>(`/api/patients/${encodeURIComponent(id)}`, {
      method: "PUT",
      body: JSON.stringify(patient),
    }),
  getPatientVitals: (id: string) =>
    request<ResourceSearchResult<FhirClinicalResource>>(
      `/api/patients/${encodeURIComponent(id)}/vitals`,
    ),
  getPatientConditions: (id: string) =>
    request<ResourceSearchResult<FhirClinicalResource>>(
      `/api/patients/${encodeURIComponent(id)}/conditions`,
    ),
  getPatientMedications: (id: string) =>
    request<PatientMedications>(
      `/api/patients/${encodeURIComponent(id)}/medications`,
    ),
  getReferrals: () => request<ReferralList>("/api/referrals"),
  getReferral: (id: string) =>
    request<Referral>(`/api/referrals/${encodeURIComponent(id)}`),
  createReferral: (patientId: string, reason: string) =>
    request<CreatedReferral>(
      "/api/referrals",
      json({ patient_id: patientId, reason }),
    ),
  acknowledge: (id: string) =>
    request<unknown>(
      `/api/referrals/${encodeURIComponent(id)}/acknowledge`,
      json({}),
    ),
  triage: (id: string, decision: "accepted" | "rejected" | "more_information", reason: string) =>
    request<unknown>(
      `/api/referrals/${encodeURIComponent(id)}/triage`,
      json({ decision, reason }),
    ),
  informationReceived: (id: string, informationSummary: string, reason: string) =>
    request<unknown>(
      `/api/referrals/${encodeURIComponent(id)}/information-received`,
      json({ information_summary: informationSummary, reason }),
    ),
  scheduleAppointment: (
    id: string,
    start: string,
    end: string,
    description: string,
  ) =>
    request<AppointmentResponse>(
      `/api/referrals/${encodeURIComponent(id)}/appointments`,
      json({ start, end, description }),
    ),
  getReferralAppointments: (id: string) =>
    request<ReferralAppointmentsResponse>(
      `/api/referrals/${encodeURIComponent(id)}/appointments`,
    ),
  completeConsultation: (
    id: string,
    appointmentId: string,
    start: string,
    end: string,
    summary: string,
  ) =>
    request<ConsultationResponse>(
      `/api/referrals/${encodeURIComponent(id)}/appointments/${encodeURIComponent(appointmentId)}/complete`,
      json({ start, end, summary }),
    ),
  getTaskHistory: (taskId: string) =>
    request<TaskHistoryResult>(
      `/api/referrals/tasks/${encodeURIComponent(taskId)}/history`,
    ),
  getAudit: (id: string) =>
    request<AuditResponse>(
      `/api/audit/referrals/${encodeURIComponent(id)}`,
    ),
};
