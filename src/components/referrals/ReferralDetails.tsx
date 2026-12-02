import { useEffect, useState, type FormEvent } from "react";
import { referralService } from "../../services/referralService";
import type {
  AuditEvent,
  Patient,
  Referral,
  SessionAppointment,
  TaskHistoryResult,
} from "../../types/referral";
import { StatusBadge } from "../common/StatusBadge";
import { formatDate } from "../dashboard/Dashboard";
import { patientName } from "../patients/patientUtils";

interface ReferralDetailsProps {
  referralId: string;
  patients: Patient[];
  sessionAppointments: SessionAppointment[];
  onBack: () => void;
  onAppointmentCreated: (appointment: SessionAppointment) => void;
  onConsultationCompleted: (
    appointmentId: string,
    encounterId: string | null,
    status: string | null,
  ) => void;
  onUpdated: () => Promise<void>;
}

export function ReferralDetails({
  referralId,
  patients,
  sessionAppointments,
  onBack,
  onAppointmentCreated,
  onConsultationCompleted,
  onUpdated,
}: ReferralDetailsProps) {
  const [referral, setReferral] = useState<Referral | null>(null);
  const [events, setEvents] = useState<AuditEvent[]>([]);
  const [history, setHistory] = useState<TaskHistoryResult | null>(null);
  const [linkedAppointments, setLinkedAppointments] = useState<SessionAppointment[]>([]);
  const [appointmentError, setAppointmentError] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [feedback, setFeedback] = useState("");
  const [actionError, setActionError] = useState("");
  const [triageReason, setTriageReason] = useState("");
  const [informationSummary, setInformationSummary] = useState("");
  const [informationReason, setInformationReason] = useState("");
  const [appointmentStart, setAppointmentStart] = useState("");
  const [appointmentEnd, setAppointmentEnd] = useState("");
  const [appointmentDescription, setAppointmentDescription] = useState("");
  const [consultationStart, setConsultationStart] = useState("");
  const [consultationEnd, setConsultationEnd] = useState("");
  const [consultationSummary, setConsultationSummary] = useState("");

  async function load() {
    setLoading(true);
    setError("");
    try {
      const detail = await referralService.getReferral(referralId);
      setReferral(detail);
      const results = await Promise.allSettled([
        referralService.getAudit(referralId),
        detail.tasks[0]?.id
          ? referralService.getTaskHistory(detail.tasks[0].id)
          : Promise.resolve(null),
        referralService.getReferralAppointments(referralId),
      ]);
      if (results[0].status === "fulfilled") setEvents(results[0].value.events);
      else setActionError(`Audit history unavailable: ${results[0].reason instanceof Error ? results[0].reason.message : "API request failed"}`);
      if (results[1].status === "fulfilled") {
        setHistory(results[1].value);
      } else {
        const historyError = results[1].reason instanceof Error
          ? results[1].reason.message
          : "API request failed";
        setActionError((current) => `${current ? `${current} ` : ""}Task history unavailable: ${historyError}`);
      }
      if (results[2].status === "fulfilled") {
        setLinkedAppointments(results[2].value.appointments.map((appointment) => ({
          ...appointment,
          service_request_id: referralId,
        })));
        setAppointmentError("");
      } else {
        setAppointmentError(
          results[2].reason instanceof Error
            ? results[2].reason.message
            : "API request failed",
        );
      }
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Unable to load referral details.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    setReferral(null);
    setEvents([]);
    setHistory(null);
    setLinkedAppointments([]);
    setAppointmentError("");
    setActionError("");
    void load();
  }, [referralId]);

  const task = referral?.tasks[0];
  const workflow = task?.business_status ?? "";
  const normalizedWorkflow = workflow.toLowerCase();
  const triageReady = [
    "acknowledged",
    "information received",
  ].includes(normalizedWorkflow);
  const appointments = mergeReferralAppointments(
    linkedAppointments,
    sessionAppointments,
    referralId,
  );
  const patient = patients.find(
    (item) => referral?.patient_reference === `Patient/${item.id}`,
  );
  const resolvedPatientName = patient ? patientName(patient) : "";
  const hasPatientName = Boolean(
    resolvedPatientName && resolvedPatientName !== "Name not recorded",
  );

  async function perform(action: () => Promise<unknown>, success: string) {
    setBusy(true);
    setActionError("");
    setFeedback("");
    try {
      await action();
      setFeedback(success);
      await load();
      await onUpdated();
    } catch (cause) {
      setActionError(cause instanceof Error ? cause.message : "The requested action failed.");
    } finally {
      setBusy(false);
    }
  }

  async function submitTriage(decision: "accepted" | "rejected" | "more_information") {
    if (triageReason.trim().length < 3) {
      setActionError("Enter a reason of at least 3 characters before triage.");
      return;
    }
    await perform(
      () => referralService.triage(referralId, decision, triageReason.trim()),
      decision === "more_information" ? "Additional information requested." : `Referral ${decision}.`,
    );
    setTriageReason("");
  }

  async function schedule(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const start = toIso(appointmentStart);
    const end = toIso(appointmentEnd);
    if (!start || !end || new Date(end) <= new Date(start)) {
      setActionError("Enter a valid appointment end time after its start time.");
      return;
    }
    setBusy(true);
    setActionError("");
    try {
      const response = await referralService.scheduleAppointment(
        referralId,
        start,
        end,
        appointmentDescription.trim(),
      );
      const sessionAppointment: SessionAppointment = {
        ...response.appointment,
        service_request_id: referralId,
      };
      onAppointmentCreated(sessionAppointment);
      setFeedback("Appointment scheduled successfully.");
      setAppointmentDescription("");
      await load();
      await onUpdated();
    } catch (cause) {
      setActionError(cause instanceof Error ? cause.message : "Unable to schedule the appointment.");
    } finally {
      setBusy(false);
    }
  }

  async function complete(event: FormEvent<HTMLFormElement>, appointment: SessionAppointment) {
    event.preventDefault();
    const start = toIso(consultationStart);
    const end = toIso(consultationEnd);
    if (!appointment.id || !start || !end || new Date(end) <= new Date(start)) {
      setActionError("Enter a valid consultation period and confirm the appointment ID is available.");
      return;
    }
    setBusy(true);
    setActionError("");
    try {
      const response = await referralService.completeConsultation(
        referralId,
        appointment.id,
        start,
        end,
        consultationSummary.trim(),
      );
      setLinkedAppointments((current) => {
        const completedAppointment = {
          ...appointment,
          encounter_checked: true,
          encounter_found: true,
          encounter_id: response.encounter_id,
          encounter_status: response.encounter_status,
        };
        const exists = current.some((item) => item.id === appointment.id);
        return exists
          ? current.map((item) => item.id === appointment.id
            ? completedAppointment
            : item)
          : [completedAppointment, ...current];
      });
      onConsultationCompleted(
        appointment.id,
        response.encounter_id,
        response.encounter_status,
      );
      setFeedback(`Consultation recorded. Encounter status: ${response.encounter_status ?? "Unavailable"}.`);
      setConsultationSummary("");
    } catch (cause) {
      setActionError(cause instanceof Error ? cause.message : "Unable to complete consultation.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <div className="page-heading detail-heading">
        <div>
          <button className="back-link" onClick={onBack}>← Back to referrals</button>
          <p className="eyebrow">REFERRAL WORKFLOW</p>
          <h1>Referral details</h1>
          <p className="page-subtitle">ServiceRequest <span className="monospace">{referralId}</span></p>
        </div>
        <button className="button button-secondary" onClick={() => void load()} disabled={loading}>↻ Refresh</button>
      </div>

      {loading && !referral ? <div className="panel state-box">Loading referral details…</div> : error ? <div className="inline-error page-error" role="alert">{error}</div> : referral ? (
        <>
          <section className="detail-grid">
            <article className="panel detail-summary">
              <div className="panel-heading"><div><h2>Referral summary</h2><p>Current clinical and operational state</p></div></div>
              <dl className="detail-fields">
                <div>
                  <dt>Patient</dt>
                  <dd>
                    {hasPatientName ? resolvedPatientName : referral.patient_reference ?? "Unavailable"}
                    {hasPatientName && patient && (
                      <small className="id-subtext">Patient/{patient.id}</small>
                    )}
                  </dd>
                </div>
                <div><dt>Referral reason</dt><dd>{referral.reason || "Not provided"}</dd></div>
                <div><dt>Created</dt><dd>{formatDate(referral.authored_on)}</dd></div>
                <div><dt>ServiceRequest status</dt><dd><StatusBadge value={referral.status} /></dd></div>
                <div><dt>Operational workflow</dt><dd><StatusBadge value={task?.business_status} /></dd></div>
                <div><dt>Linked Task</dt><dd className="monospace">{task?.id ?? "Unavailable"}</dd></div>
                <div><dt>Task status</dt><dd><StatusBadge value={task?.status} /></dd></div>
              </dl>
            </article>
            <article className="panel action-panel">
              <div className="panel-heading"><div><h2>Workflow actions</h2><p>Actions available for the current Task state</p></div></div>
              {workflow === "Awaiting acknowledgement" && <button className="button button-primary full-button" disabled={busy} onClick={() => void perform(() => referralService.acknowledge(referralId), "Referral acknowledged.")}>Acknowledge referral</button>}
              {triageReady && (
                <div className="action-form">
                  <label className="field"><span>Triage reason</span><textarea rows={2} minLength={3} maxLength={500} value={triageReason} onChange={(event) => setTriageReason(event.target.value)} placeholder="Document the triage decision" /></label>
                  <button className="button button-primary full-button" disabled={busy} onClick={() => void submitTriage("accepted")}>Accept referral</button>
                  <button className="button button-danger-quiet full-button" disabled={busy} onClick={() => void submitTriage("rejected")}>Reject referral</button>
                  <button className="button button-secondary full-button" disabled={busy} onClick={() => void submitTriage("more_information")}>Request additional information</button>
                </div>
              )}
              {workflow === "Awaiting information" && (
                <form className="action-form" onSubmit={(event) => {
                  event.preventDefault();
                  if (informationSummary.trim().length < 3 || informationReason.trim().length < 3) {
                    setActionError("Both information summary and reason must be at least 3 characters.");
                    return;
                  }
                  void perform(() => referralService.informationReceived(referralId, informationSummary.trim(), informationReason.trim()), "Additional information recorded.");
                  setInformationSummary("");
                  setInformationReason("");
                }}>
                  <label className="field"><span>Information received</span><textarea required minLength={3} maxLength={1000} rows={2} value={informationSummary} onChange={(event) => setInformationSummary(event.target.value)} /></label>
                  <label className="field"><span>Reason / context</span><textarea required minLength={3} maxLength={500} rows={2} value={informationReason} onChange={(event) => setInformationReason(event.target.value)} /></label>
                  <button className="button button-primary full-button" disabled={busy}>Record information received</button>
                </form>
              )}
              {workflow === "Accepted" && (
                <form className="action-form" onSubmit={schedule}>
                  <p className="form-hint">Schedule an appointment for this accepted referral.</p>
                  <label className="field"><span>Appointment start</span><input required type="datetime-local" value={appointmentStart} onChange={(event) => setAppointmentStart(event.target.value)} /></label>
                  <label className="field"><span>Appointment end</span><input required type="datetime-local" value={appointmentEnd} onChange={(event) => setAppointmentEnd(event.target.value)} /></label>
                  <label className="field"><span>Description</span><input required minLength={3} maxLength={500} value={appointmentDescription} onChange={(event) => setAppointmentDescription(event.target.value)} /></label>
                  <button className="button button-primary full-button" disabled={busy}>{busy ? "Scheduling…" : "Schedule appointment"}</button>
                </form>
              )}
              {!triageReady
                && !["Awaiting acknowledgement", "Awaiting information", "Accepted"].includes(workflow) && (
                <p className="muted-copy">No workflow action is currently available for this Task state.</p>
              )}
              {feedback && <div className="success-message" role="status">{feedback}</div>}
              {actionError && <div className="inline-error" role="alert">{actionError}</div>}
            </article>
          </section>

          <section className="panel appointment-detail-panel">
            <div className="panel-heading"><div><h2>Linked appointments</h2><p>Appointments linked to this referral in FHIR</p></div></div>
            {appointmentError && (
              <div className="inline-error" role="alert">
                Appointment and consultation status could not be loaded: {appointmentError}
                {" "}Completion is disabled until status can be verified.
              </div>
            )}
            {appointments.length === 0 ? (
              <div className="empty-inline">
                {appointmentError
                  ? "Linked appointments and consultation status are unavailable."
                  : "No appointments are linked to this referral."}
              </div>
            ) : appointments.map((appointment) => {
              const hasEncounter = Boolean(
                appointment.encounter_found
                || appointment.encounter_id
                || appointment.encounter_status,
              );
              return (
                <div className="appointment-card" key={appointment.id ?? `${appointment.start}-${appointment.end}`}>
                  <div className="appointment-icon" aria-hidden="true">▦</div>
                  <div className="appointment-main"><strong>{appointment.description || "Referral appointment"}</strong><span>{formatDateTime(appointment.start)} – {formatDateTime(appointment.end)}</span><small className="monospace">Appointment/{appointment.id ?? "Unavailable"}</small>{appointment.patient_reference && <small className="monospace">{appointment.patient_reference}</small>}</div>
                  <StatusBadge value={
                    !appointment.encounter_checked
                      ? "Consultation status unavailable"
                      : hasEncounter
                        ? `Encounter ${appointment.encounter_status ?? "status unavailable"}`
                        : appointment.status
                  } />
                  {!appointment.encounter_checked && (
                    <p className="inline-error" role="alert">
                      Consultation status could not be verified. Completion is unavailable.
                    </p>
                  )}
                  {!loading && !appointmentError && appointment.encounter_checked
                    && !hasEncounter && appointment.id && (
                      <form className="completion-form" onSubmit={(event) => void complete(event, appointment)}>
                        <label className="field"><span>Consultation start</span><input required type="datetime-local" value={consultationStart || toLocalInput(appointment.start)} onChange={(event) => setConsultationStart(event.target.value)} /></label>
                        <label className="field"><span>Consultation end</span><input required type="datetime-local" value={consultationEnd || toLocalInput(appointment.end)} onChange={(event) => setConsultationEnd(event.target.value)} /></label>
                        <label className="field"><span>Consultation summary</span><textarea required minLength={3} maxLength={1000} rows={2} value={consultationSummary} onChange={(event) => setConsultationSummary(event.target.value)} /></label>
                        <button className="button button-primary" disabled={busy}>{busy ? "Saving…" : "Complete consultation"}</button>
                      </form>
                    )}
                </div>
              );
            })}
          </section>

          <AuditSection events={events} />
          <TaskHistorySection history={history} />
        </>
      ) : null}
    </>
  );
}

function mergeReferralAppointments(
  loadedAppointments: SessionAppointment[],
  sessionAppointments: SessionAppointment[],
  referralId: string,
) {
  const appointments = new Map<string, SessionAppointment>();
  const keyOf = (appointment: SessionAppointment) => appointment.id
    ?? `${appointment.start ?? ""}|${appointment.end ?? ""}|${appointment.description ?? ""}`;

  for (const appointment of loadedAppointments) {
    if (appointment.service_request_id === referralId) {
      appointments.set(keyOf(appointment), appointment);
    }
  }

  for (const appointment of sessionAppointments) {
    if (appointment.service_request_id !== referralId) continue;

    const key = keyOf(appointment);
    const loadedAppointment = appointments.get(key);
    appointments.set(
      key,
      loadedAppointment
        ? {
          ...loadedAppointment,
          ...appointment,
          encounter_checked: loadedAppointment.encounter_checked,
        }
        : { ...appointment, encounter_checked: false },
    );
  }

  return [...appointments.values()];
}

function AuditSection({ events }: { events: AuditEvent[] }) {
  return (
    <section className="panel timeline-panel">
      <div className="panel-heading"><div><h2>Workflow history &amp; audit events</h2><p>Recorded operational changes from the audit API</p></div><span className="count-pill">{events.length} events</span></div>
      {events.length === 0 ? <div className="empty-inline">No audit events were returned for this referral.</div> : (
        <ol className="timeline">
          {events.map((event) => (
            <li key={event.event_id ?? `${event.event_type}-${event.event_timestamp}`}>
              <span className="timeline-dot" />
              <div className="timeline-content">
                <div className="timeline-title"><strong>{formatEvent(event.event_type)}</strong><time>{formatDateTime(event.event_timestamp)}</time></div>
                <div className="timeline-meta"><span>{event.previous_status || "—"} <span aria-hidden="true">→</span> {event.new_status || "—"}</span><span>Actor: {event.actor || "Unavailable"}</span></div>
                {event.reason && <p>{event.reason}</p>}
              </div>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}

function TaskHistorySection({ history }: { history: TaskHistoryResult | null }) {
  if (!history) return null;
  return (
    <section className="panel task-history-panel">
      <div className="panel-heading"><div><h2>Linked Task history</h2><p>Availability returned by the Task history endpoint</p></div></div>
      <div className="history-checks">
        <HistoryCheck label="Task version read" result={history.version_read} />
        <HistoryCheck label="Current Task read" result={history.direct_read} />
      </div>
    </section>
  );
}

function HistoryCheck({ label, result }: { label: string; result: TaskHistoryResult["version_read"] }) {
  const value = typeof result.response === "object" && result.response !== null
    ? result.response as Record<string, unknown>
    : null;
  const businessStatus = value?.businessStatus;
  const businessText = typeof businessStatus === "object" && businessStatus !== null && "text" in businessStatus
    ? String((businessStatus as { text: unknown }).text)
    : null;
  return (
    <div className="history-check">
      <div><strong>{label}</strong><span>HTTP {result.status_code}</span></div>
      {value && <small>{[value.resourceType, value.status, businessText].filter(Boolean).join(" · ")}</small>}
      {!value && <small>Task resource details unavailable from this response.</small>}
    </div>
  );
}

function toIso(value: string) {
  if (!value) return "";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "" : date.toISOString();
}

function toLocalInput(value: string | null) {
  if (!value) return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "";
  const offset = date.getTimezoneOffset() * 60000;
  return new Date(date.getTime() - offset).toISOString().slice(0, 16);
}

function formatDateTime(value: string | null | undefined) {
  if (!value) return "Unavailable";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString();
}

function formatEvent(value: string) {
  return value.toLowerCase().replace(/_/g, " ").replace(/\b\w/g, (letter) => letter.toUpperCase());
}
