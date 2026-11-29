interface StatusBadgeProps {
  value?: string | null;
}

export function StatusBadge({ value }: StatusBadgeProps) {
  const label = value?.replace(/[-_]/g, " ") || "Unavailable";
  const tone = value
    ? /reject|cancel|error/i.test(value)
      ? "danger"
      : /await|hold|requested/i.test(value)
        ? "warning"
        : /finish|complete|accept|book|active|progress/i.test(value)
          ? "success"
          : "neutral"
    : "muted";

  return <span className={`status-badge status-${tone}`}>{label}</span>;
}
