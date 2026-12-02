import { useMemo, useState } from "react";
import type { Patient, Referral } from "../../types/referral";
import { formatDate } from "../dashboard/Dashboard";
import { StatusBadge } from "../common/StatusBadge";
import { ReferralForm } from "./ReferralForm";
import { patientName } from "../patients/patientUtils";

interface ReferralListProps {
  referrals: Referral[];
  patients: Patient[];
  loading: boolean;
  onRefresh: () => Promise<void>;
  onSelect: (id: string) => void;
}

export function ReferralList({ referrals, patients, loading, onRefresh, onSelect }: ReferralListProps) {
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("all");
  const [showForm, setShowForm] = useState(false);
  const statuses = Array.from(new Set(referrals.map((item) => item.tasks[0]?.business_status).filter((value): value is string => Boolean(value))));
  const patientsByReference = useMemo(
    () => new Map(patients.map((patient) => [`Patient/${patient.id}`, patient])),
    [patients],
  );
  const filtered = useMemo(() => referrals.filter((referral) => {
    const patient = patientsByReference.get(referral.patient_reference ?? "");
    const name = patient ? patientName(patient) : "";
    const searchText = `${name} ${referral.patient_reference ?? ""} ${referral.reason ?? ""} ${referral.id}`.toLowerCase();
    const status = referral.tasks[0]?.business_status ?? "";
    return searchText.includes(search.toLowerCase()) && (statusFilter === "all" || status === statusFilter);
  }), [referrals, patientsByReference, search, statusFilter]);

  async function created() {
    setShowForm(false);
    await onRefresh();
  }

  return (
    <>
      <div className="page-heading">
        <div><p className="eyebrow">CARE COORDINATION</p><h1>Referrals</h1><p className="page-subtitle">Track each referral from acknowledgement through consultation.</p></div>
        <button className="button button-primary" onClick={() => setShowForm((value) => !value)}>＋ New referral</button>
      </div>
      {showForm && <ReferralForm patients={patients} onCreated={created} onCancel={() => setShowForm(false)} />}
      <section className="panel">
        <div className="list-toolbar">
          <div className="search-field">
            <span aria-hidden="true">⌕</span>
            <input aria-label="Search referrals" type="search" placeholder="Search patient, reference, reason or ID" value={search} onChange={(event) => setSearch(event.target.value)} />
          </div>
          <label className="filter-field">
            <span className="sr-only">Filter by operational status</span>
            <select value={statusFilter} onChange={(event) => setStatusFilter(event.target.value)}>
              <option value="all">All workflow statuses</option>
              {statuses.map((status) => <option value={status} key={status}>{status}</option>)}
            </select>
          </label>
          <span className="result-count">{filtered.length} {filtered.length === 1 ? "referral" : "referrals"}</span>
        </div>
        {loading ? <div className="state-box">Loading referrals…</div> : filtered.length === 0 ? (
          <div className="state-box empty-state"><span className="empty-icon" aria-hidden="true">⌕</span><strong>{referrals.length ? "No matching referrals" : "No referrals available"}</strong><span>{referrals.length ? "Try changing the search or status filter." : "Referral records will appear here when returned by the API."}</span></div>
        ) : (
          <div className="table-wrap">
            <table>
              <thead><tr><th>Patient</th><th>Referral reason</th><th>Created</th><th>Clinical status</th><th>Operational workflow</th><th>Actions</th></tr></thead>
              <tbody>
                {filtered.map((referral) => (
                  <tr key={referral.id}>
                    <td className="reference-cell">
                      {renderPatient(referral, patientsByReference)}
                    </td>
                    <td className="reason-cell">{referral.reason || "Not provided"}</td>
                    <td>{formatDate(referral.authored_on)}</td>
                    <td><StatusBadge value={referral.status} /></td>
                    <td><StatusBadge value={referral.tasks[0]?.business_status} /></td>
                    <td><button className="text-button" onClick={() => onSelect(referral.id)}>Manage <span aria-hidden="true">→</span></button></td>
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

function renderPatient(referral: Referral, patientsByReference: Map<string, Patient>) {
  const patient = patientsByReference.get(referral.patient_reference ?? "");
  const name = patient ? patientName(patient) : "";
  const hasName = Boolean(name && name !== "Name not recorded");

  return (
    <>
      {hasName ? name : referral.patient_reference ?? "Unavailable"}
      <small className="id-subtext">
        {hasName && patient ? `Patient/${patient.id}` : referral.id}
      </small>
    </>
  );
}
