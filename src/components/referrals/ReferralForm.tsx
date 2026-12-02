import { useState, type FormEvent } from "react";
import type { Patient } from "../../types/referral";
import { referralService } from "../../services/referralService";
import { patientName } from "../patients/patientUtils";

interface ReferralFormProps {
  patients: Patient[];
  onCreated: () => Promise<void>;
  onCancel: () => void;
}

export function ReferralForm({ patients, onCreated, onCancel }: ReferralFormProps) {
  const [patientId, setPatientId] = useState("");
  const [reason, setReason] = useState("");
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    setSaving(true);
    try {
      await referralService.createReferral(patientId, reason.trim());
      await onCreated();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not create referral.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <form className="form-card" onSubmit={submit}>
      <div className="form-card-heading">
        <div><h2>Create a referral</h2><p>Choose a patient from the connected patient directory.</p></div>
        <button type="button" className="icon-button" onClick={onCancel} aria-label="Close referral form">×</button>
      </div>
      <label className="field">
        <span>Patient <b aria-hidden="true">*</b></span>
        <select required value={patientId} onChange={(event) => setPatientId(event.target.value)}>
          <option value="">Select a patient reference</option>
          {patients.map((patient) => {
            const name = patientName(patient);
            return (
              <option key={patient.id} value={patient.id}>
                {name === "Name not recorded" ? `Patient/${patient.id}` : name}
              </option>
            );
          })}
        </select>
        {patients.length === 0 && <small>No patients were returned by the patient API.</small>}
      </label>
      <label className="field">
        <span>Referral reason <b aria-hidden="true">*</b></span>
        <textarea required minLength={3} maxLength={500} rows={3} value={reason} onChange={(event) => setReason(event.target.value)} placeholder="Enter the reason for referral" />
        <small>3–500 characters</small>
      </label>
      {error && <div className="inline-error" role="alert">{error}</div>}
      <div className="form-actions">
        <button className="button button-secondary" type="button" onClick={onCancel}>Cancel</button>
        <button className="button button-primary" type="submit" disabled={saving || patients.length === 0}>
          {saving ? "Submitting…" : "Submit referral"}
        </button>
      </div>
    </form>
  );
}
