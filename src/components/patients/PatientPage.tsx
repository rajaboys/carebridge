import { useEffect, useRef, useState, type FormEvent } from "react";
import { referralService } from "../../services/referralService";
import type { AdministrativeGender, Patient, PatientWrite } from "../../types/referral";
import { StatusBadge } from "../common/StatusBadge";
import { formatDate, patientName, todayDateInputValue } from "./patientUtils";

interface PatientPageProps {
  onSelectPatient: (patientId: string) => void;
}

const genders: AdministrativeGender[] = ["male", "female", "other", "unknown"];

export function PatientPage({ onSelectPatient }: PatientPageProps) {
  const [patients, setPatients] = useState<Patient[]>([]);
  const [search, setSearch] = useState("");
  const [reloadKey, setReloadKey] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [showForm, setShowForm] = useState(false);
  const [notice, setNotice] = useState("");
  const requestSequence = useRef(0);

  useEffect(() => {
    const sequence = ++requestSequence.current;
    const timer = window.setTimeout(() => {
      setLoading(true);
      setError("");
      referralService.searchPatients(search.trim())
        .then((response) => {
          if (requestSequence.current === sequence) setPatients(response.patients);
        })
        .catch((cause: unknown) => {
          if (requestSequence.current === sequence) {
            setError(cause instanceof Error ? cause.message : "Unable to load patients.");
          }
        })
        .finally(() => {
          if (requestSequence.current === sequence) setLoading(false);
        });
    }, search.trim() ? 250 : 0);
    return () => {
      window.clearTimeout(timer);
      if (requestSequence.current === sequence) requestSequence.current += 1;
    };
  }, [search, reloadKey]);

  async function created() {
    setShowForm(false);
    setSearch("");
    setNotice("Patient created successfully.");
    setReloadKey((key) => key + 1);
  }

  return (
    <>
      <div className="page-heading">
        <div><p className="eyebrow">CARE DIRECTORY</p><h1>Patients</h1><p className="page-subtitle">Find and manage patient records from the connected FHIR server.</p></div>
        <button className="button button-primary" onClick={() => { setShowForm((value) => !value); setNotice(""); }}>＋ Create patient</button>
      </div>
      {notice && <div className="success-message page-notice" role="status">{notice}</div>}
      {showForm && <PatientForm onCancel={() => setShowForm(false)} onCreated={created} />}
      <section className="panel">
        <div className="list-toolbar">
          <div className="search-field">
            <span aria-hidden="true">⌕</span>
            <input aria-label="Search patients by name" type="search" placeholder="Search patients by name" value={search} onChange={(event) => setSearch(event.target.value)} />
          </div>
          <span className="result-count">{loading ? "Searching…" : `${patients.length} ${patients.length === 1 ? "patient" : "patients"}`}</span>
        </div>
        {error ? (
          <div className="state-box patient-error" role="alert">
            <strong>Patients could not be loaded</strong>
            <span>{error}</span>
            <button className="button button-secondary" onClick={() => setReloadKey((key) => key + 1)}>Retry</button>
          </div>
        ) : loading ? (
          <div className="state-box" role="status"><span className="loading-spinner" /> Loading patients…</div>
        ) : patients.length === 0 ? (
          <div className="state-box empty-state">
            <span className="empty-icon" aria-hidden="true">♙</span>
            <strong>{search.trim() ? "No patients match your search" : "No patients available"}</strong>
            <span>{search.trim() ? "Try a different name." : "Create a patient record to begin."}</span>
          </div>
        ) : (
          <div className="table-wrap">
            <table className="patient-table">
              <thead><tr><th>Patient name</th><th>Gender</th><th>Date of birth</th><th>Record</th></tr></thead>
              <tbody>
                {patients.map((patient) => (
                  <tr key={patient.id} className="patient-row">
                    <td><button className="patient-name-link" onClick={() => onSelectPatient(patient.id)}>{patientName(patient)}</button><small className="id-subtext">Patient/{patient.id}</small></td>
                    <td>{patient.gender ? <StatusBadge value={patient.gender} /> : "Not recorded"}</td>
                    <td>{formatDate(patient.birthDate)}</td>
                    <td><button className="text-button" onClick={() => onSelectPatient(patient.id)}>View details →</button></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </>
  );
}

function PatientForm({ onCreated, onCancel }: { onCreated: () => Promise<void>; onCancel: () => void }) {
  const [givenName, setGivenName] = useState("");
  const [familyName, setFamilyName] = useState("");
  const [gender, setGender] = useState<AdministrativeGender | "">("");
  const [birthDate, setBirthDate] = useState("");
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
      await referralService.createPatient(payload);
      await onCreated();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Unable to create the patient.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <form className="form-card patient-form" onSubmit={(event) => void submit(event)}>
      <div className="form-card-heading"><div><h2>Create patient</h2><p>A FHIR R4 Patient resource will be created on the connected server.</p></div><button type="button" className="icon-button" aria-label="Close create patient form" onClick={onCancel}>×</button></div>
      <div className="patient-form-grid">
        <label className="field"><span>Given name <b aria-hidden="true">*</b></span><input required maxLength={100} value={givenName} onChange={(event) => setGivenName(event.target.value)} autoComplete="given-name" /></label>
        <label className="field"><span>Family name <b aria-hidden="true">*</b></span><input required maxLength={100} value={familyName} onChange={(event) => setFamilyName(event.target.value)} autoComplete="family-name" /></label>
        <label className="field"><span>Gender <b aria-hidden="true">*</b></span><select required value={gender} onChange={(event) => setGender(event.target.value as AdministrativeGender | "")}><option value="">Select gender</option>{genders.map((value) => <option value={value} key={value}>{capitalize(value)}</option>)}</select></label>
        <label className="field"><span>Date of birth <b aria-hidden="true">*</b></span><input required type="date" max={today} value={birthDate} onChange={(event) => setBirthDate(event.target.value)} autoComplete="bday" /></label>
      </div>
      {error && <div className="inline-error" role="alert">{error}</div>}
      <div className="form-actions"><button type="button" className="button button-secondary" onClick={onCancel}>Cancel</button><button type="submit" className="button button-primary" disabled={saving}>{saving ? "Creating…" : "Create patient"}</button></div>
    </form>
  );
}

export function capitalize(value: string) {
  return value.charAt(0).toUpperCase() + value.slice(1);
}
