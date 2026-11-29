import { useCallback, useEffect, useState, type FormEvent } from "react";
import { referralService } from "../../services/referralService";
import type {
  AdministrativeGender,
  FhirClinicalResource,
  Patient,
  PatientMedications,
  PatientWrite,
  ResourceSearchResult,
} from "../../types/referral";
import { StatusBadge } from "../common/StatusBadge";
import { capitalize } from "./PatientPage";
import {
  conceptText,
  formatDate,
  observationCodes,
  observationDate,
  patientName,
  quantityText,
  resourceName,
  todayDateInputValue,
} from "./patientUtils";

interface PatientDetailsPageProps {
  patientId: string;
  onBack: () => void;
  onUpdated: () => void;
}

const genders: AdministrativeGender[] = ["male", "female", "other", "unknown"];

export function PatientDetailsPage({ patientId, onBack, onUpdated }: PatientDetailsPageProps) {
  const [patient, setPatient] = useState<Patient | null>(null);
  const [vitals, setVitals] = useState<ResourceSearchResult<FhirClinicalResource> | null>(null);
  const [conditions, setConditions] = useState<ResourceSearchResult<FhirClinicalResource> | null>(null);
  const [medications, setMedications] = useState<PatientMedications | null>(null);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [loading, setLoading] = useState(true);
  const [editing, setEditing] = useState(false);
  const [notice, setNotice] = useState("");

  const load = useCallback(async () => {
    setLoading(true);
    setErrors({});
    const results = await Promise.allSettled([
      referralService.getPatient(patientId),
      referralService.getPatientVitals(patientId),
      referralService.getPatientConditions(patientId),
      referralService.getPatientMedications(patientId),
    ]);

    if (results[0].status === "fulfilled") setPatient(results[0].value);
    else setErrors((current) => ({ ...current, patient: failureMessage(results[0]) }));
    if (results[1].status === "fulfilled") setVitals(results[1].value);
    else setErrors((current) => ({ ...current, vitals: failureMessage(results[1]) }));
    if (results[2].status === "fulfilled") setConditions(results[2].value);
    else setErrors((current) => ({ ...current, conditions: failureMessage(results[2]) }));
    if (results[3].status === "fulfilled") setMedications(results[3].value);
    else setErrors((current) => ({ ...current, medications: failureMessage(results[3]) }));
    setLoading(false);
  }, [patientId]);

  useEffect(() => {
    setPatient(null);
    setVitals(null);
    setConditions(null);
    setMedications(null);
    void load();
  }, [load]);

  if (loading && !patient) {
    return <><PatientHeader patientId={patientId} onBack={onBack} /><div className="panel state-box"><span className="loading-spinner" /> Loading patient record…</div></>;
  }
  if (!patient) {
    return (
      <>
        <PatientHeader patientId={patientId} onBack={onBack} />
        <div className="panel patient-error" role="alert"><strong>Patient record could not be loaded</strong><span>{errors.patient ?? "The FHIR server did not return this Patient resource."}</span><button className="button button-secondary" onClick={() => void load()}>Retry</button></div>
      </>
    );
  }

  return (
    <>
      <div className="page-heading patient-detail-heading">
        <div><button className="back-link" onClick={onBack}>← Back to patients</button><p className="eyebrow">PATIENT RECORD</p><h1>{patientName(patient)}</h1><p className="page-subtitle">Patient/{patient.id}</p></div>
        <div className="patient-detail-actions"><button className="button button-secondary" onClick={() => { setEditing((value) => !value); setNotice(""); }}>{editing ? "Cancel edit" : "Edit patient"}</button><button className="button button-secondary" onClick={() => void load()} disabled={loading}>↻ Refresh</button></div>
      </div>
      {notice && <div className="success-message page-notice" role="status">{notice}</div>}
      {editing ? <PatientEditForm patient={patient} onCancel={() => setEditing(false)} onSaved={async () => {
        setEditing(false);
        setNotice("Patient updated successfully.");
        await load();
        onUpdated();
      }} /> : (
        <section className="panel patient-summary">
          <div className="panel-heading"><div><h2>Patient information</h2><p>Demographics from the current FHIR Patient resource</p></div></div>
          <dl className="detail-fields patient-summary-fields">
            <div><dt>Patient name</dt><dd>{patientName(patient)}</dd></div>
            <div><dt>Gender</dt><dd>{patient.gender ? capitalize(patient.gender) : "Not recorded"}</dd></div>
            <div><dt>Date of birth</dt><dd>{formatDate(patient.birthDate)}</dd></div>
            <div><dt>FHIR resource ID</dt><dd className="monospace">{patient.id}</dd></div>
          </dl>
        </section>
      )}
      <section className="panel clinical-panel">
        <div className="panel-heading"><div><h2>Vital signs</h2><p>FHIR Observation resources categorized as vital-signs</p></div><span className="count-pill">{vitals?.total ?? 0} observations</span></div>
        {errors.vitals ? <Unavailable message={errors.vitals} /> : vitals ? <VitalsGrid observations={vitals.resources} /> : <div className="state-box"><span className="loading-spinner" /> Loading observations…</div>}
      </section>
      <section className="panel clinical-panel">
        <div className="panel-heading"><div><h2>Active conditions &amp; diagnoses</h2><p>FHIR Condition resources with active clinical status</p></div><span className="count-pill">{conditions?.total ?? 0} conditions</span></div>
        {errors.conditions ? <Unavailable message={errors.conditions} /> : conditions ? <ConditionList conditions={conditions.resources} /> : <div className="state-box"><span className="loading-spinner" /> Loading conditions…</div>}
      </section>
      <section className="panel clinical-panel">
        <div className="panel-heading"><div><h2>Active medications</h2><p>Active FHIR MedicationRequest and MedicationStatement resources</p></div><span className="count-pill">{(medications?.MedicationRequest.length ?? 0) + (medications?.MedicationStatement.length ?? 0)} medications</span></div>
        {errors.medications ? <Unavailable message={errors.medications} /> : medications ? <MedicationList medications={medications} /> : <div className="state-box"><span className="loading-spinner" /> Loading medications…</div>}
      </section>
    </>
  );
}

function PatientHeader({ patientId, onBack }: { patientId: string; onBack: () => void }) {
  return <div className="page-heading"><div><button className="back-link" onClick={onBack}>← Back to patients</button><p className="eyebrow">PATIENT RECORD</p><h1>Patient details</h1><p className="page-subtitle">Patient/{patientId}</p></div></div>;
}

function PatientEditForm({ patient, onCancel, onSaved }: { patient: Patient; onCancel: () => void; onSaved: () => Promise<void> }) {
  const currentName = patient.name?.find((item) => item.use === "official") ?? patient.name?.[0];
  const [givenName, setGivenName] = useState(currentName?.given?.join(" ") ?? "");
  const [familyName, setFamilyName] = useState(currentName?.family ?? "");
  const [gender, setGender] = useState<AdministrativeGender | "">(patient.gender ?? "");
  const [birthDate, setBirthDate] = useState(patient.birthDate ?? "");
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);
  const today = todayDateInputValue();

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    if (!givenName.trim() || !familyName.trim() || !gender || !birthDate) {
      setError("Complete all required patient fields.");
      return;
    }
    if (birthDate > today) {
      setError("Date of birth cannot be in the future.");
      return;
    }
    setSaving(true);
    try {
      const payload: PatientWrite = {
        given_name: givenName.trim(),
        family_name: familyName.trim(),
        gender,
        birth_date: birthDate,
      };
      await referralService.updatePatient(patient.id, payload);
      await onSaved();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Unable to update the patient.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <form className="form-card patient-form" onSubmit={(event) => void submit(event)}>
      <div className="form-card-heading"><div><h2>Edit patient</h2><p>The API retrieves the latest FHIR Patient before updating demographic fields.</p></div></div>
      <div className="patient-form-grid">
        <label className="field"><span>Given name <b aria-hidden="true">*</b></span><input required maxLength={100} value={givenName} onChange={(event) => setGivenName(event.target.value)} autoComplete="given-name" /></label>
        <label className="field"><span>Family name <b aria-hidden="true">*</b></span><input required maxLength={100} value={familyName} onChange={(event) => setFamilyName(event.target.value)} autoComplete="family-name" /></label>
        <label className="field"><span>Gender <b aria-hidden="true">*</b></span><select required value={gender} onChange={(event) => setGender(event.target.value as AdministrativeGender | "")}><option value="">Select gender</option>{genders.map((value) => <option value={value} key={value}>{capitalize(value)}</option>)}</select></label>
        <label className="field"><span>Date of birth <b aria-hidden="true">*</b></span><input required type="date" max={today} value={birthDate} onChange={(event) => setBirthDate(event.target.value)} autoComplete="bday" /></label>
      </div>
      {error && <div className="inline-error" role="alert">{error}</div>}
      <div className="form-actions"><button type="button" className="button button-secondary" onClick={onCancel}>Cancel</button><button type="submit" className="button button-primary" disabled={saving}>{saving ? "Saving…" : "Save changes"}</button></div>
    </form>
  );
}

const vitalMetrics = [
  { label: "Blood pressure", code: "85354-9", kind: "pressure" },
  { label: "Heart rate", code: "8867-4" },
  { label: "Temperature", code: "8310-5" },
  { label: "Respiratory rate", code: "9279-1" },
  { label: "Oxygen saturation", code: "59408-5" },
  { label: "Height", code: "8302-2" },
  { label: "Weight", code: "29463-7" },
  { label: "BMI", code: "39156-5" },
];

function VitalsGrid({ observations }: { observations: FhirClinicalResource[] }) {
  if (!observations.length) return <div className="empty-inline">No vital-sign observations were returned for this patient.</div>;
  return (
    <div className="vitals-grid">
      {vitalMetrics.map((metric) => {
        const observation = latestObservation(observations, metric.code);
        const value = metric.kind === "pressure"
          ? bloodPressureValue(observations)
          : quantityText(observation?.valueQuantity) || observation?.valueString || "";
        return (
          <article className="vital-card" key={metric.code}>
            <span>{metric.label}</span>
            <strong>{value || "Not recorded"}</strong>
            <small>{observation ? `Recorded ${formatDate(observationDate(observation))}` : "No matching observation"}</small>
          </article>
        );
      })}
    </div>
  );
}

function latestObservation(observations: FhirClinicalResource[], code: string) {
  return observations
    .filter((observation) => observationCodes(observation).includes(code))
    .sort((a, b) => observationDate(b).localeCompare(observationDate(a)))[0];
}

function bloodPressureValue(observations: FhirClinicalResource[]) {
  const observation = latestObservation(observations, "85354-9")
    ?? observations.find((item) => {
      const codes = observationCodes(item);
      return codes.includes("8480-6") || codes.includes("8462-4");
    });
  if (!observation) return "";
  const components = observation.component ?? [];
  const systolic = components.find((item) => item.code?.coding?.some((coding) => coding.code === "8480-6"));
  const diastolic = components.find((item) => item.code?.coding?.some((coding) => coding.code === "8462-4"));
  const systolicText = quantityText(systolic?.valueQuantity);
  const diastolicText = quantityText(diastolic?.valueQuantity);
  if (systolicText && diastolicText) {
    const unit = systolic?.valueQuantity?.unit ?? "";
    return `${systolic?.valueQuantity?.value}/${diastolic?.valueQuantity?.value}${unit ? ` ${unit}` : ""}`;
  }
  return quantityText(observation.valueQuantity) || observation.valueString || "";
}

function ConditionList({ conditions }: { conditions: FhirClinicalResource[] }) {
  if (!conditions.length) return <div className="empty-inline">No active Condition resources were returned for this patient.</div>;
  return (
    <div className="clinical-list">
      {conditions.map((condition, index) => (
        <article className="clinical-list-item" key={condition.id ?? `condition-${index}`}>
          <span className="clinical-leading-icon" aria-hidden="true">＋</span>
          <div><strong>{conceptText(condition.code) || "Condition name unavailable"}</strong><small>{condition.onsetDateTime ? `Onset ${formatDate(condition.onsetDateTime)}` : condition.recordedDate ? `Recorded ${formatDate(condition.recordedDate)}` : "Onset date not recorded"}</small></div>
          <StatusBadge value={conceptText(condition.clinicalStatus) || condition.status || "active"} />
        </article>
      ))}
    </div>
  );
}

function MedicationList({ medications }: { medications: PatientMedications }) {
  const items = [
    ...medications.MedicationRequest.map((resource) => ({ resource, type: "Medication request" })),
    ...medications.MedicationStatement.map((resource) => ({ resource, type: "Medication statement" })),
  ];
  if (!items.length) return <div className="empty-inline">No active MedicationRequest or MedicationStatement resources were returned for this patient.</div>;
  return (
    <div className="clinical-list">
      {items.map(({ resource, type }, index) => (
        <article className="clinical-list-item" key={`${resource.resourceType}-${resource.id ?? index}`}>
          <span className="clinical-leading-icon medication-icon" aria-hidden="true">＋</span>
          <div><strong>{resourceName(resource) || "Medication name unavailable"}</strong><small>{type}{resource.dosageInstruction?.[0]?.text ? ` · ${resource.dosageInstruction[0].text}` : ""}</small></div>
          <StatusBadge value={resource.status ?? "active"} />
        </article>
      ))}
    </div>
  );
}

function Unavailable({ message }: { message: string }) {
  return <div className="unavailable-state" role="status"><strong>Section unavailable</strong><span>{message}</span></div>;
}

function messageOf(error: unknown) {
  return error instanceof Error ? error.message : "The API request failed.";
}

function failureMessage<T>(result: PromiseSettledResult<T>) {
  return result.status === "rejected" ? messageOf(result.reason) : "";
}
