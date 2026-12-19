// One-click demo stories (F27): a persona fills the profile, then walks result -> plan -> future -> documents ->
// scam check -> rejection decoder, using the real API when it's configured.
import data from "@/data/demo_personas.json";
import { encodeProfile, saveProfile } from "./share";
import type { Profile } from "./types";

export interface Persona {
  id: string; emoji: string; name: string; age_label: string; en: string; hi: string; question_hi: string;
  profile: Profile; members: { label: string; age: number; gender: "male" | "female" }[]; have_documents: string[];
  rejection: string; scam: string; event?: string;
}
export const PERSONAS = data.personas as Persona[];
const KEY = "haqdar.story";

export function persona(id: string | null | undefined): Persona | undefined {
  return PERSONAS.find((p) => p.id === id);
}

export function startStory(p: Persona): string {
  try {
    localStorage.setItem(KEY, p.id);
    localStorage.setItem("haqdar.haveDocs", JSON.stringify(p.have_documents));
    localStorage.setItem("haqdar.future.members", JSON.stringify(p.members));
  } catch { /* storage blocked */ }
  saveProfile(p.profile);
  return stepHref(p, 0);
}

export function activeStory(): Persona | undefined {
  try { return persona(localStorage.getItem(KEY)); } catch { return undefined; }
}
export function endStory(): void {
  try { localStorage.removeItem(KEY); } catch { /* blocked */ }
}

export const STEPS = [
  { key: "result", en: "Schemes", hi: "योजनाएँ" },
  { key: "plan", en: "Plan", hi: "प्लान" },
  { key: "future", en: "Future", hi: "आगे" },
  { key: "documents", en: "Documents", hi: "दस्तावेज़" },
  { key: "check", en: "Scam check", hi: "धोखा जाँच" },
  { key: "rejected", en: "Rejected?", hi: "अस्वीकृत?" },
] as const;

export function stepHref(p: Persona, i: number): string {
  const q = encodeProfile(p.profile);
  switch (STEPS[i]?.key) {
    case "result": return `/result?p=${q}`;
    case "plan": return `/plan?p=${q}`;
    case "future": return `/future?p=${q}${p.event ? `&event=${p.event}` : ""}`;
    case "documents": return `/result?p=${q}&tab=documents`;
    case "check": return `/check?text=${encodeURIComponent(p.scam)}`;
    case "rejected": return `/rejected?text=${encodeURIComponent(p.rejection)}`;
    default: return "/";
  }
}

export function stepIndex(pathname: string, search: URLSearchParams): number {
  if (pathname.startsWith("/result")) return search.get("tab") === "documents" ? 3 : 0;
  if (pathname.startsWith("/plan")) return 1;
  if (pathname.startsWith("/future")) return 2;
  if (pathname.startsWith("/check")) return 4;
  if (pathname.startsWith("/rejected")) return 5;
  return -1;
}
