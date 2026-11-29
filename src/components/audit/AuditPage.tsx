import { useEffect, useState } from "react";
import { referralService } from "../../services/referralService";
import type { AuditEvent, Referral } from "../../types/referral";
import { formatDate } from "../dashboard/Dashboard";

interface AuditPageProps {
  referrals: Referral[];
  onSelectReferral: (id: string) => void;
}

interface TimelineItem extends AuditEvent {
  referralReason: string;
}

export function AuditPage({ referrals, onSelectReferral }: AuditPageProps) {
  const [events, setEvents] = useState<TimelineItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    async function load() {
      setLoading(true);
      setError("");
      const results = await Promise.allSettled(referrals.map(async (referral) => {
        const response = await referralService.getAudit(referral.id);
        return response.events.map((event) => ({ ...event, referralReason: referral.reason || "Referral" }));
      }));
      if (!active) return;
      const successful = results.flatMap((result) => result.status === "fulfilled" ? result.value : []);
      const failures = results.filter((result) => result.status === "rejected").length;
      setEvents(successful.sort((a, b) => (b.event_timestamp ?? "").localeCompare(a.event_timestamp ?? "")));
      if (failures) setError(`Audit history could not be loaded for ${failures} referral${failures === 1 ? "" : "s"}.`);
      setLoading(false);
    }
    void load();
    return () => { active = false; };
  }, [referrals]);

  return (
    <>
      <div className="page-heading"><div><p className="eyebrow">WORKFLOW TRACEABILITY</p><h1>Audit timeline</h1><p className="page-subtitle">A chronological view of workflow changes recorded by CareBridge.</p></div></div>
      {error && <div className="notice-banner notice-warning" role="status"><span aria-hidden="true">!</span><p>{error}</p></div>}
      <section className="panel timeline-panel">
        <div className="panel-heading"><div><h2>Referral workflow events</h2><p>Actor, status transition, timestamp and recorded reason</p></div><span className="count-pill">{events.length} events</span></div>
        {loading ? <div className="state-box">Loading audit history…</div> : events.length === 0 ? (
          <div className="state-box empty-state"><span className="empty-icon" aria-hidden="true">◷</span><strong>No audit events available</strong><span>Events will appear here when the audit API returns them for a referral.</span></div>
        ) : (
          <ol className="timeline global-timeline">
            {events.map((event, index) => (
              <li key={event.event_id ?? `${event.service_request_id}-${event.event_type}-${index}`}>
                <span className="timeline-dot" />
                <div className="timeline-content">
                  <div className="timeline-title"><strong>{formatEvent(event.event_type)}</strong><time>{formatDateTime(event.event_timestamp)}</time></div>
                  <button className="audit-referral-link" onClick={() => onSelectReferral(event.service_request_id)}>{event.referralReason} · Patient referral <span className="monospace">{event.service_request_id}</span></button>
                  <div className="timeline-meta"><span>{event.previous_status || "—"} <span aria-hidden="true">→</span> {event.new_status || "—"}</span><span>Actor: {event.actor || "Unavailable"}</span></div>
                  {event.reason && <p>{event.reason}</p>}
                </div>
              </li>
            ))}
          </ol>
        )}
      </section>
    </>
  );
}

function formatDateTime(value: string | null | undefined) {
  if (!value) return "Unavailable";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : `${formatDate(value)} · ${date.toLocaleTimeString()}`;
}

function formatEvent(value: string) {
  return value.toLowerCase().replace(/_/g, " ").replace(/\b\w/g, (letter) => letter.toUpperCase());
}
