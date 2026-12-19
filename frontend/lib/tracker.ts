// My Applications (F23): a private tracker that lives only in this browser (localStorage). Export / import as a JSON
// file to move phones. The reference number never leaves the device. Shares "haqdar.applied.<slug>" with the
// escalation ladder (F20) so the RTI / appeal dates follow the applied date.
export type AppStatus = "planning" | "applied" | "docs_requested" | "approved" | "rejected" | "money_received";
export const STATUSES: AppStatus[] = ["planning", "applied", "docs_requested", "approved", "rejected", "money_received"];

export interface TrackedApp {
  slug: string;
  name: string;
  status: AppStatus;
  applied_on?: string;          // YYYY-MM-DD
  ref?: string;                 // stays on this phone
  next_action?: string;
  expected?: number | null;     // ₹/year from the scheme, if known
  received?: number;            // ₹ received so far (typed by the person)
  updated: string;
}

const KEY = "haqdar.apps";
const TOTAL_KEY = "haqdar.eligibleTotal";

export function loadApps(): TrackedApp[] {
  try { return JSON.parse(localStorage.getItem(KEY) || "[]"); } catch { return []; }
}

export function saveApps(apps: TrackedApp[]): void {
  try {
    localStorage.setItem(KEY, JSON.stringify(apps));
    for (const a of apps) {
      if (a.applied_on) localStorage.setItem(`haqdar.applied.${a.slug}`, a.applied_on);
    }
  } catch { /* storage blocked */ }
}

export function upsertApp(app: Omit<TrackedApp, "updated"> & { updated?: string }): TrackedApp[] {
  const apps = loadApps();
  const row = { ...app, updated: new Date().toISOString() } as TrackedApp;
  const i = apps.findIndex((a) => a.slug === app.slug);
  if (i >= 0) apps[i] = { ...apps[i], ...row };
  else apps.unshift(row);
  saveApps(apps);
  return apps;
}

export function removeApp(slug: string): TrackedApp[] {
  const apps = loadApps().filter((a) => a.slug !== slug);
  saveApps(apps);
  return apps;
}

export function isTracked(slug: string): boolean {
  return loadApps().some((a) => a.slug === slug);
}

/** The result page remembers the latest "you may be eligible for ₹X" total (this phone only). */
export function rememberEligibleTotal(total: number): void {
  try { localStorage.setItem(TOTAL_KEY, String(Math.max(0, Math.round(total)))); } catch { /* blocked */ }
}
export function eligibleTotal(): number {
  try { return Number(localStorage.getItem(TOTAL_KEY) || 0); } catch { return 0; }
}

export function exportApps(): string {
  return JSON.stringify({ kind: "haqdar-applications", version: 1, exported: new Date().toISOString(), apps: loadApps() }, null, 1);
}

export function importApps(text: string): TrackedApp[] {
  const data = JSON.parse(text);
  const rows: unknown[] = Array.isArray(data) ? data : data?.apps;
  if (!Array.isArray(rows)) throw new Error("not a Haqdar applications file");
  const clean = rows.filter((r): r is TrackedApp => !!r && typeof (r as TrackedApp).slug === "string" && typeof (r as TrackedApp).name === "string")
    .map((r) => ({ ...r, status: STATUSES.includes(r.status) ? r.status : "planning" } as TrackedApp));
  const byslug = new Map(loadApps().map((a) => [a.slug, a]));
  for (const r of clean) byslug.set(r.slug, { ...byslug.get(r.slug), ...r });
  const out = [...byslug.values()];
  saveApps(out);
  return out;
}

/** Days since applying: the escalation ladder opens RTI at 60 and the first appeal at 90 (data/rti_rules.json). */
export function daysSince(iso?: string): number | null {
  if (!iso) return null;
  const d = new Date(`${iso}T00:00:00`);
  return Math.floor((Date.now() - d.getTime()) / 86400000);
}
