export interface Patient {
  resourceType: "Patient";
  id: string;
  name?: Array<{
    use?: string;
    given?: string[];
    family?: string;
    text?: string;
  }>;
  gender?: "male" | "female" | "other" | "unknown";
  birthDate?: string;
  [key: string]: unknown;
}

export interface PatientList {
  total: number;
  patients: Patient[];
}

export type AdministrativeGender = "male" | "female" | "other" | "unknown";

export interface PatientWrite {
  given_name: string;
  family_name: string;
  gender: AdministrativeGender;
  birth_date: string;
}

export interface CodeableConcept {
  text?: string;
  coding?: Array<{
    code?: string;
    display?: string;
    system?: string;
  }>;
}

export interface Quantity {
  value?: number;
  unit?: string;
  code?: string;
}

export interface ObservationComponent {
  code?: CodeableConcept;
  valueQuantity?: Quantity;
}

export interface FhirClinicalResource {
  resourceType: string;
  id?: string;
  status?: string;
  code?: CodeableConcept;
  clinicalStatus?: CodeableConcept;
  medicationCodeableConcept?: CodeableConcept;
  medicationReference?: { display?: string };
  dosageInstruction?: Array<{ text?: string }>;
  valueQuantity?: Quantity;
  valueString?: string;
  component?: ObservationComponent[];
  effectiveDateTime?: string;
  issued?: string;
  onsetDateTime?: string;
  recordedDate?: string;
  [key: string]: unknown;
}

export interface ResourceSearchResult<T> {
  total: number;
  resources: T[];
}

export interface PatientMedications {
  MedicationRequest: FhirClinicalResource[];
  MedicationStatement: FhirClinicalResource[];
}

export interface ReferralTask {
  id?: string;
  status?: string;
  business_status?: string | null;
  owner?: string | null;
}

export interface Referral {
  id: string;
  patient_reference: string | null;
  reason: string | null;
  status: string | null;
  priority: string | null;
  authored_on: string | null;
  tasks: ReferralTask[];
}

export interface ReferralList {
  total: number;
  referrals: Referral[];
}

export interface CreatedReferral {
  message: string;
  patient_id: string;
  service_request: { id: string; status: string };
  task: {
    id: string | null;
    status: string;
    business_status: string;
  };
  audit_warning?: string;
}

export interface AuditEvent {
  event_id?: string;
  service_request_id: string;
  task_id?: string | null;
  event_type: string;
  previous_status?: string | null;
  new_status?: string | null;
  actor?: string | null;
  event_timestamp?: string | null;
  reason?: string | null;
}

export interface AuditResponse {
  service_request_id: string;
  total_events: number;
  events: AuditEvent[];
}

export interface ScheduledAppointment {
  id: string | null;
  status: string | null;
  start: string | null;
  end: string | null;
  description: string | null;
  based_on: string;
  patient_reference: string | null;
}

export interface AppointmentResponse {
  message: string;
  service_request_id: string;
  appointment: ScheduledAppointment;
  task: ReferralTask;
  audit_event?: AuditEvent;
}

export interface ReferralAppointmentsResponse {
  service_request_id: string;
  total: number;
  appointments: AppointmentWithEncounter[];
}

export interface AppointmentWithEncounter extends ScheduledAppointment {
  encounter_checked: true;
  encounter_found: boolean;
  encounter_id: string | null;
  encounter_status: string | null;
}

export interface ConsultationResponse {
  message: string;
  service_request_id: string;
  appointment_id: string;
  encounter_id: string | null;
  encounter_status: string | null;
  encounter_found: boolean;
  patient_reference: string;
  consultation_summary: string;
}

export interface AuditFeedItem extends AuditEvent {
  referralLabel: string;
}

export interface SessionAppointment extends ScheduledAppointment {
  service_request_id: string;
  encounter_checked?: boolean;
  encounter_found?: boolean;
  encounter_id?: string | null;
  encounter_status?: string | null;
}

export interface TaskHistoryResult {
  task_id: string;
  version_read: {
    status_code: number;
    response: unknown;
  };
  direct_read: {
    status_code: number;
    response: unknown;
  };
}
