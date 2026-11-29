import type { ReactNode } from "react";

export type AppView = "overview" | "referrals" | "patients" | "appointments" | "audit";

interface AppShellProps {
  activeView: AppView;
  onNavigate: (view: AppView) => void;
  children: ReactNode;
}

const navigation: Array<{ id: AppView; label: string; icon: string }> = [
  { id: "overview", label: "Overview", icon: "◫" },
  { id: "patients", label: "Patients", icon: "♙" },
  { id: "referrals", label: "Referrals", icon: "⇄" },
  { id: "appointments", label: "Appointments", icon: "▦" },
  { id: "audit", label: "Audit timeline", icon: "◷" },
];

export function AppShell({ activeView, onNavigate, children }: AppShellProps) {
  return (
    <div className="app-shell">
      <aside className="sidebar">
        <a
          className="brand"
          href="#overview"
          onClick={(event) => {
            event.preventDefault();
            onNavigate("overview");
          }}
        >
          <span className="brand-mark" aria-hidden="true">C</span>
          <span className="brand-copy">
            <strong>CareBridge</strong>
            <small>Referral Intelligence<br />&amp; Coordination</small>
          </span>
        </a>
        <div className="nav-caption">WORKSPACE</div>
        <nav aria-label="Main navigation">
          {navigation.map((item) => (
            <button
              className={`nav-item ${activeView === item.id ? "active" : ""}`}
              key={item.id}
              onClick={() => onNavigate(item.id)}
              aria-current={activeView === item.id ? "page" : undefined}
            >
              <span className="nav-icon" aria-hidden="true">{item.icon}</span>
              {item.label}
            </button>
          ))}
        </nav>
        <div className="sidebar-bottom">
          <span className="connection-dot" />
          <span>Connected to CareBridge API</span>
        </div>
      </aside>
      <div className="workspace">
        <header className="topbar">
          <div className="breadcrumb">Care coordination <span>/</span> <b>{activeView === "overview" ? "Overview" : navigation.find((item) => item.id === activeView)?.label}</b></div>
          <div className="topbar-right">
            <span className="environment-tag">PROVIDER WORKSPACE</span>
            <span className="avatar" aria-label="Provider workspace">P</span>
          </div>
        </header>
        <main className="page-content">{children}</main>
      </div>
    </div>
  );
}
