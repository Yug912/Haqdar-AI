// API + types for everything after "you are eligible": documents unlock map, stacking, plan, forecast (F15-F18).
import { ApiError, API_URL } from "./api";
import type { Lang, Profile } from "./types";

export async function post<T>(path: string, body: unknown): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  } catch {
    throw new ApiError(0, "network");
  }
  if (!res.ok) {
    let detail = res.statusText;
    try { detail = (await res.json()).detail ?? detail; } catch { /* not JSON */ }
    throw new ApiError(res.status, String(detail));
  }
  return res.json() as Promise<T>;
}

/** POST that returns a file (PDF / .ics): downloads it in the browser. */
export async function downloadPost(path: string, body: unknown, filename: string): Promise<void> {
  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  } catch {
    throw new ApiError(0, "network");
  }
  if (!res.ok) {
    let detail = res.statusText;
    try { detail = (await res.json()).detail ?? detail; } catch { /* not JSON */ }
    throw new ApiError(res.status, String(detail));
  }
  const url = URL.createObjectURL(await res.blob());
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 10000);
}

const apiLang = (l: Lang | string) => (l === "hi" ? "hi" : "en");

// ------------------------------------------------------------------ documents the person has (on this phone only)
const HAVE_KEY = "haqdar.haveDocs";
export function loadHave(): string[] {
  try { return JSON.parse(localStorage.getItem(HAVE_KEY) || "[]"); } catch { return []; }
}
/** Fired on this page whenever the saved documents list changes, so every panel showing it stays in step. */
export const HAVE_EVENT = "haqdar:have-docs";
export function saveHave(ids: string[]): void {
  try { localStorage.setItem(HAVE_KEY, JSON.stringify(ids)); } catch { /* storage blocked */ }
  try { window.dispatchEvent(new Event(HAVE_EVENT)); } catch { /* no window (server render) */ }
}

export interface DocType { id: string; label: string; label_en: string; label_hi: string }
export async function documentTypes(lang: Lang): Promise<DocType[]> {
  const res = await fetch(`${API_URL}/documents/types?lang=${apiLang(lang)}`).catch(() => null);
  if (!res || !res.ok) throw new ApiError(res?.status ?? 0, "documents");
  return (await res.json()).documents;
}

export interface SchemeBrief { slug: string; name: string; verdict: "eligible" | "maybe"; value: number;
  stated_amount?: number | null; benefit_amount?: number | null; source_url?: string | null; closes_on?: string | null }
export interface UnlockRow { doc_id: string; label: string; schemes_unlocked: number; rupees_unlocked: number; completes: number;
  schemes: (SchemeBrief & { also_needs: string[] })[];
  where_to_get: { office: string; text: string; source_url: string; source_name: string } | null; typical_days: number | null }
export interface UnlockResult { missing: UnlockRow[]; ready_now: SchemeBrief[]; have: string[];
  summary: { schemes: number; ready: number; documents_missing: number; rupees_waiting: number } }

export function documentsUnlock(profile: Profile, have: string[], lang: Lang): Promise<UnlockResult> {
  return post("/documents/unlock", { profile, have_documents: have, lang: apiLang(lang) });
}

export interface Conflict { keep: string; keep_name: string; drop: string; drop_name: string; keep_value: number;
  drop_value: number; gain: number; evidence: string; evidence_from?: string; evidence_from_name?: string; message: string }
export interface StackResult { best_set: string[]; total: number; dropped: string[]; conflicts: Conflict[]; method: string }

export function stacking(profile: Profile, lang: Lang): Promise<StackResult> {
  return post("/stacking", { profile, lang: apiLang(lang) });
}

export interface PlanStep { id: string; kind: "get_document" | "apply"; title: string; why: string; week: number;
  where: { mode: "online" | "office"; text: string; office_type?: string; portal?: string;
    office?: { name: string; type: string; address?: string | null; district?: string | null } | null };
  carry: string[]; deadline: string | null; source_url: string; slug?: string; doc_id?: string; needs: string[];
  rupees: number; notes?: string[]; verdict?: string }
export interface Plan { start: string; weeks: { week: number; starts: string; ends: string; steps: PlanStep[] }[];
  steps: PlanStep[]; summary: { total_per_year: number; steps: number; documents: number; applications: number;
    office_visits: number; weeks: number }; conflicts: Conflict[]; skipped: { slug: string; name: string; reason: string }[]; note: string }

export interface PlanBody { profile: Profile; have_documents: string[]; lang: string; district?: string }
export function planBody(profile: Profile, have: string[], lang: Lang, district?: string): PlanBody {
  return { profile, have_documents: have, lang: apiLang(lang), district: district || undefined };
}
export function makePlan(body: PlanBody): Promise<Plan> {
  return post("/plan", body);
}

export interface ForecastChange { who: string; change: "opens" | "closes"; in_years: number; year: number; at_age: number;
  slug: string; name: string; verdict: string; value: number; reason: string; source_url?: string | null }
export interface EventDiff { event: string; opens: ForecastChange[]; closes: ForecastChange[];
  for_child: { gender: string | null; age: number; opens: ForecastChange[] }[]; changed: boolean }
export interface Forecast { years: number; from: string; changes: ForecastChange[];
  timeline: { year: number; changes: ForecastChange[] }[]; event: EventDiff | null; note: string }
export interface Member { label?: string; age?: number; gender?: "male" | "female" }

export function forecast(profile: Profile, members: Member[], years: number, event: string | null, lang: Lang): Promise<Forecast> {
  return post("/forecast", { profile, members, years, event: event || undefined, lang: apiLang(lang) });
}
