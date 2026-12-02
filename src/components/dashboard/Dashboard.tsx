import type { Patient, Referral } from "../../types/referral";
import { StatusBadge } from "../common/StatusBadge";
import { patientName } from "../patients/patientUtils";

interface DashboardProps {
  referrals: Referral[];
  patients: Patient[];
  loading: boolean;
  onOpenReferrals: () => void;
  onSelectReferral: (id: string) => void;
}

const taskStatus = (referral: Referral) => referral.tasks[0]?.business_status ?? null;

function metricValue(referrals: Referral[], matcher: (status: string | null) => boolean) {
  return referrals.filter((referral) => matcher(taskStatus(referral))).length;
}

export function Dashboard({
  referrals,
  patients,
  loading,
  onOpenReferrals,
  onSelectReferral,
}: DashboardProps) {
  const metrics = [
    { label: "Total referrals", value: loading ? "—" : referrals.length, note: "In the connected FHIR service", tone: "blue", icon: "↗" },
    { label: "Awaiting acknowledgement", value: loading ? "—" : metricValue(referrals, (status) => status === "Awaiting acknowledgement"), note: "Requiring receiving team action", tone: "amber", icon: "◷" },
    { label: "Awaiting triage", value: loading ? "—" : metricValue(referrals, (status) => status === "Acknowledged"), note: "Acknowledged, not yet triaged", tone: "violet", icon: "⌕" },
    { label: "Awaiting information", value: loading ? "—" : metricValue(referrals, (status) => status === "Awaiting information"), note: "More information requested", tone: "rose", icon: "!" },
    { label: "Appointments scheduled", value: loading ? "—" : metricValue(referrals, (status) => status === "Appointment scheduled"), note: "Based on linked Task status", tone: "green", icon: "▦" },
    { label: "Consultations completed", value: "Unavailable", note: "No consultation listing API is available", tone: "slate", icon: "✓" },
  ];

  const recent = [...referrals]
    .sort((a, b) => (b.authored_on ?? "").localeCompare(a.authored_on ?? ""))
    .slice(0, 5);
  const patientsByReference = new Map(
    patients.map((patient) => [`Patient/${patient.id}`, patient]),
  );

  return (
    <>
      <div className="page-heading">
        <div>
          <p className="eyebrow">PROVIDER WORKSPACE</p>
          <h1>Referral overview</h1>
          <p className="page-subtitle">A real-time view of referrals moving through your care network.</p>
        </div>
        <button className="button button-primary" onClick={onOpenReferrals}>
          <span aria-hidden="true">＋</span> Manage referrals
        </button>
      </div>

      <section className="metric-grid" aria-label="Referral metrics">
        {metrics.map((metric) => (
          <article className="metric-card" key={metric.label}>
            <div className="metric-card-top">
              <span>{metric.label}</span>
              <span className={`metric-icon tone-${metric.tone}`} aria-hidden="true">{metric.icon}</span>
            </div>
            <strong className={`metric-value ${metric.value === "Unavailable" ? "metric-unavailable" : ""}`}>{metric.value}</strong>
            <p>{metric.note}</p>
          </article>
        ))}
      </section>

      <section className="panel recent-panel">
        <div className="panel-heading">
          <div>
            <h2>Recent referrals</h2>
            <p>Latest referrals returned by the connected service</p>
          </div>
          <button className="button button-quiet" onClick={onOpenReferrals}>View all <span aria-hidden="true">→</span></button>
        </div>
        {loading ? (
          <div className="state-box">Loading referral data…</div>
        ) : recent.length === 0 ? (
          <div className="state-box empty-state">
            <span className="empty-icon" aria-hidden="true">⇄</span>
            <strong>No referrals to display</strong>
            <span>When referrals are available from the API, they will appear here.</span>
          </div>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr><th>Patient</th><th>Referral reason</th><th>Created</th><th>Workflow status</th><th /></tr>
              </thead>
              <tbody>
                {recent.map((referral) => (
                  <tr key={referral.id}>
                    <td className="reference-cell">
                      {renderPatient(referral, patientsByReference)}
                    </td>
                    <td className="reason-cell">{referral.reason || "Not provided"}</td>
                    <td>{formatDate(referral.authored_on)}</td>
                    <td><StatusBadge value={taskStatus(referral)} /></td>
                    <td><button className="text-button" onClick={() => onSelectReferral(referral.id)}>Open <span aria-hidden="true">→</span></button></td>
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
      {hasName && patient && (
        <small className="id-subtext">Patient/{patient.id}</small>
      )}
    </>
  );
}

export function formatDate(value: string | null | undefined) {
  if (!value) return "Unavailable";
  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? value
    : date.toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" });
}
