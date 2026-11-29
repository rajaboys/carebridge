import type { FhirClinicalResource, Patient } from "../../types/referral";

export function patientName(patient: Patient) {
  const name = patient.name?.find((item) => item.use === "official") ?? patient.name?.[0];
  if (name?.text) return name.text;
  const parts = [...(name?.given ?? []), name?.family].filter(Boolean);
  return parts.join(" ") || "Name not recorded";
}

export function conceptText(value: unknown) {
  if (!value || typeof value !== "object") return "";
  const concept = value as { text?: unknown; coding?: Array<{ display?: unknown }> };
  if (typeof concept.text === "string" && concept.text) return concept.text;
  return concept.coding?.find((coding) => typeof coding.display === "string")?.display as string | undefined ?? "";
}

export function observationCodes(observation: FhirClinicalResource) {
  const code = observation.code;
  const observationCodes = code?.coding?.map((coding) => coding.code).filter(Boolean) ?? [];
  const componentCodes = (observation.component ?? []).flatMap((component) =>
    component.code?.coding?.map((coding) => coding.code).filter(Boolean) ?? [],
  );
  return [...observationCodes, ...componentCodes];
}

export function quantityText(quantity: { value?: number; unit?: string } | undefined) {
  if (quantity?.value === undefined) return "";
  return `${quantity.value}${quantity.unit ? ` ${quantity.unit}` : ""}`;
}

export function observationDate(observation: FhirClinicalResource) {
  return observation.effectiveDateTime ?? observation.issued ?? "";
}

export function resourceName(resource: FhirClinicalResource) {
  const medication = resource.medicationCodeableConcept;
  const code = resource.code;
  const reference = resource.medicationReference?.display;
  return reference || conceptText(medication) || conceptText(code) || "";
}

export function formatDate(value: string | undefined) {
  if (!value) return "Not recorded";
  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? value
    : date.toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" });
}

export function todayDateInputValue() {
  const today = new Date();
  const month = String(today.getMonth() + 1).padStart(2, "0");
  const day = String(today.getDate()).padStart(2, "0");
  return `${today.getFullYear()}-${month}-${day}`;
}
