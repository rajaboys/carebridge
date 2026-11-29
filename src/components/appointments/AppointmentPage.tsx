import type { SessionAppointment } from "../../types/referral";
import { StatusBadge } from "../common/StatusBadge";
import { formatDate } from "../dashboard/Dashboard";

interface AppointmentPageProps {
  appointments: SessionAppointment[];
  onManageReferral: (id: string) => void;
}

export function AppointmentPage({ appointments, onManageReferral }: AppointmentPageProps) {
  return (
    <>
      <div className="page-heading">
        <div><p className="eyebrow">CARE COORDINATION</p><h1>Appointments</h1><p className="page-subtitle">Review appointments created from accepted referrals.</p></div>
      </div>
      <div className="notice-banner"><span aria-hidden="true">i</span><p>The backend currently provides appointment scheduling and consultation completion, but no appointment-list endpoint. This view includes appointments returned during this browser session only.</p></div>
      <section className="panel">
        <div className="panel-heading"><div><h2>Appointments this session</h2><p>Appointment status and scheduled date/time from the API response</p></div><span className="count-pill">{appointments.length}</span></div>
        {appointments.length === 0 ? (
          <div className="state-box empty-state"><span className="empty-icon" aria-hidden="true">▦</span><strong>No appointments created in this session</strong><span>Open an accepted referral to schedule an appointment. Existing appointments cannot be retrieved by the available API.</span></div>
        ) : (
          <div className="table-wrap"><table>
            <thead><tr><th>Appointment</th><th>Patient reference</th><th>Date and time</th><th>Status</th><th>Encounter</th><th /></tr></thead>
            <tbody>{appointments.map((appointment, index) => (
              <tr key={appointment.id ?? `${appointment.service_request_id}-${index}`}>
                <td><strong>{appointment.description || "Referral appointment"}</strong><small className="id-subtext">{appointment.id ? `Appointment/${appointment.id}` : "ID unavailable"}</small></td>
                <td className="reference-cell">{appointment.patient_reference || "Unavailable"}</td>
                <td>{formatDateTime(appointment.start)}<small className="id-subtext">Ends {formatDateTime(appointment.end)}</small></td>
                <td><StatusBadge value={appointment.status} /></td>
                <td>{appointment.encounter_status ? <StatusBadge value={`Encounter ${appointment.encounter_status}`} /> : <span className="muted-copy">Not completed</span>}</td>
                <td><button className="text-button" onClick={() => onManageReferral(appointment.service_request_id)}>Open referral →</button></td>
              </tr>
            ))}</tbody>
          </table></div>
        )}
      </section>
    </>
  );
}

function formatDateTime(value: string | null) {
  if (!value) return "Unavailable";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : `${formatDate(value)} · ${date.toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" })}`;
}
