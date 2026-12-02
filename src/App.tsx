import { useCallback, useEffect, useState } from "react";
import { AppShell, type AppView } from "./components/layout/AppShell";
import { Dashboard } from "./components/dashboard/Dashboard";
import { ReferralList } from "./components/referrals/ReferralList";
import { ReferralDetails } from "./components/referrals/ReferralDetails";
import { AppointmentPage } from "./components/appointments/AppointmentPage";
import { AuditPage } from "./components/audit/AuditPage";
import { PatientPage } from "./components/patients/PatientPage";
import { PatientDetailsPage } from "./components/patients/PatientDetailsPage";
import { referralService } from "./services/referralService";
import type { Patient, Referral, SessionAppointment } from "./types/referral";

type Screen = AppView | "referral-detail" | "patient-detail";

export default function App() {
  const [screen, setScreen] = useState<Screen>("overview");
  const [returnScreen, setReturnScreen] = useState<AppView>("referrals");
  const [selectedReferralId, setSelectedReferralId] = useState("");
  const [selectedPatientId, setSelectedPatientId] = useState("");
  const [patients, setPatients] = useState<Patient[]>([]);
  const [referrals, setReferrals] = useState<Referral[]>([]);
  const [appointments, setAppointments] = useState<SessionAppointment[]>([]);
  const [loading, setLoading] = useState(true);
  const [apiError, setApiError] = useState("");

  const refreshData = useCallback(async () => {
    const results = await Promise.allSettled([
      referralService.getPatients(),
      referralService.getReferrals(),
    ]);
    const errors: string[] = [];
    if (results[0].status === "fulfilled") setPatients(results[0].value.patients);
    else errors.push(`Patients: ${messageOf(results[0].reason)}`);
    if (results[1].status === "fulfilled") setReferrals(results[1].value.referrals);
    else errors.push(`Referrals: ${messageOf(results[1].reason)}`);
    setApiError(errors.join(" · "));
    setLoading(false);
  }, []);

  useEffect(() => {
    void refreshData();
  }, [refreshData]);

  function openReferral(id: string, from: AppView) {
    setSelectedReferralId(id);
    setReturnScreen(from);
    setScreen("referral-detail");
  }

  function openPatient(id: string) {
    setSelectedPatientId(id);
    setScreen("patient-detail");
  }

  function addAppointment(appointment: SessionAppointment) {
    setAppointments((current) => [
      appointment,
      ...current.filter((item) => item.id !== appointment.id),
    ]);
  }

  function markConsultation(
    appointmentId: string,
    encounterId: string | null,
    encounterStatus: string | null,
  ) {
    setAppointments((current) => current.map((item) =>
      item.id === appointmentId
        ? {
          ...item,
          encounter_checked: true,
          encounter_found: true,
          encounter_id: encounterId,
          encounter_status: encounterStatus,
        }
        : item,
    ));
  }

  const activeView: AppView = screen === "referral-detail" ? returnScreen : screen === "patient-detail" ? "patients" : screen;
  return (
    <AppShell activeView={activeView} onNavigate={setScreen}>
      {apiError && (
        <div className="api-alert" role="alert">
          <span className="alert-icon" aria-hidden="true">!</span>
          <div><strong>Some live data could not be loaded</strong><span>{apiError}</span></div>
          <button className="alert-retry" onClick={() => { setLoading(true); void refreshData(); }}>Retry</button>
        </div>
      )}
      {screen === "overview" && (
        <Dashboard
          referrals={referrals}
          patients={patients}
          loading={loading}
          onOpenReferrals={() => setScreen("referrals")}
          onSelectReferral={(id) => openReferral(id, "overview")}
        />
      )}
      {screen === "referrals" && (
        <ReferralList
          referrals={referrals}
          patients={patients}
          loading={loading}
          onRefresh={refreshData}
          onSelect={(id) => openReferral(id, "referrals")}
        />
      )}
      {screen === "patients" && <PatientPage onSelectPatient={openPatient} />}
      {screen === "patient-detail" && selectedPatientId && (
        <PatientDetailsPage
          key={selectedPatientId}
          patientId={selectedPatientId}
          onBack={() => setScreen("patients")}
          onUpdated={() => { void refreshData(); }}
        />
      )}
      {screen === "appointments" && (
        <AppointmentPage
          appointments={appointments}
          onManageReferral={(id) => openReferral(id, "appointments")}
        />
      )}
      {screen === "audit" && (
        <AuditPage referrals={referrals} onSelectReferral={(id) => openReferral(id, "audit")} />
      )}
      {screen === "referral-detail" && selectedReferralId && (
        <ReferralDetails
          key={selectedReferralId}
          referralId={selectedReferralId}
          patients={patients}
          sessionAppointments={appointments}
          onBack={() => setScreen(returnScreen)}
          onAppointmentCreated={addAppointment}
          onConsultationCompleted={markConsultation}
          onUpdated={refreshData}
        />
      )}
    </AppShell>
  );
}

function messageOf(error: unknown) {
  return error instanceof Error ? error.message : "API request failed";
}
