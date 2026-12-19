"use client";
// Unclaimed Benefits Dashboard (F26): saved helper batches -> per village / SHG group: people screened, eligible but not
// applied, ₹/year unclaimed, top schemes and documents to arrange. Groups under 10 people are never shown.
import Link from "next/link";
import { useEffect, useState } from "react";
import { usePrefs } from "@/components/Prefs";
import { errorText } from "@/lib/api";
import { inr } from "@/lib/i18n";
import { downloadPost, post } from "@/lib/journey";

interface Cell {
  group: string; people: number; with_eligible: number; eligible_not_applied: number; unclaimed_per_year: number;
  top_schemes: { slug: string; name: string; people: number }[];
  top_missing_documents: { doc_id: string; label: string; people: number }[]; documents_known_for: number;
}
interface Dash { k: number; groups: Cell[]; overall: Cell | null; suppressed: { groups: number; people: number }; batches: number; labels: string[]; note: string }

const L = {
  en: { title: "Unclaimed benefits dashboard", none: "No saved batches on this device yet. Save a batch in Helper mode first.", back: "← Helper mode",
        screened: "People screened", notApplied: "Eligible, not applied", unclaimed: "Unclaimed per year", perGroup: "Unclaimed ₹/year by group",
        schemes: "Top schemes not applied for", docs: "Documents to arrange", people: "people", pdf: "📄 Village report (PDF)",
        hidden: "{p} people in {g} small group(s) are hidden (fewer than {k} people).", docsNote: "Document needs are counted for {n} of {t} people (the rest had no documents column).",
        privacy: "Only groups of {k}+ people are shown. No names or individual rows." },
  hi: { title: "न मिले लाभ का डैशबोर्ड", none: "इस डिवाइस पर अभी कोई सेव बैच नहीं। पहले सहायक मोड में बैच सेव करें।", back: "← सहायक मोड",
        screened: "जाँचे गए लोग", notApplied: "पात्र, पर आवेदन नहीं", unclaimed: "सालाना न मिली राशि", perGroup: "समूह के हिसाब से सालाना न मिली राशि",
        schemes: "जिन योजनाओं में आवेदन बाकी है", docs: "बनवाने वाले दस्तावेज़", people: "लोग", pdf: "📄 गाँव रिपोर्ट (PDF)",
        hidden: "{g} छोटे समूहों के {p} लोग नहीं दिखाए गए ({k} से कम लोग)।", docsNote: "दस्तावेज़ की ज़रूरत {t} में से {n} लोगों के लिए गिनी गई (बाकी में documents कॉलम नहीं था)।",
        privacy: "सिर्फ़ {k}+ लोगों वाले समूह दिखते हैं। कोई नाम या व्यक्तिगत पंक्ति नहीं।" },
};

/** Single-series horizontal bars: one hue, value printed beside each bar (so colour is never the only cue). */
function Bars({ rows, fmt }: { rows: { label: string; value: number }[]; fmt: (n: number) => string }) {
  const max = Math.max(1, ...rows.map((r) => r.value));
  return (
    <ul className="space-y-2">
      {rows.map((r) => (
        <li key={r.label} title={`${r.label}: ${fmt(r.value)}`} className="text-sm">
          <div className="flex justify-between gap-2"><span className="truncate text-stone-800">{r.label}</span><span className="shrink-0 font-medium tabular-nums text-stone-900">{fmt(r.value)}</span></div>
          <div className="mt-1 h-2.5 w-full rounded-r bg-stone-100">
            <div className="h-2.5 rounded-r bg-emerald-600" style={{ width: `${Math.max(1, (100 * r.value) / max)}%` }} />
          </div>
        </li>
      ))}
    </ul>
  );
}

export default function DashboardPage() {
  const { lang } = usePrefs();
  const l = lang === "hi" ? L.hi : L.en;
  const [ids, setIds] = useState<string[] | null>(null);
  const [d, setD] = useState<Dash | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const apiLang = lang === "hi" ? "hi" : "en";
  const sub = (s: string, v: Record<string, string | number>) => s.replace(/\{(\w)\}/g, (_, k) => String(v[k] ?? ""));

  useEffect(() => { try { setIds(JSON.parse(localStorage.getItem("haqdar.batches") || "[]")); } catch { setIds([]); } }, []);
  useEffect(() => {
    if (!ids?.length) return;
    post<Dash>("/batches/dashboard", { ids, lang: apiLang }).then(setD).catch((e) => setErr(errorText(e, lang)));
  }, [ids, apiLang, lang]);

  return (
    <div className="space-y-4">
      <Link href="/helper" className="text-sm text-emerald-800 underline">{l.back}</Link>
      <h1 className="text-2xl font-bold">{l.title}</h1>
      {ids && ids.length === 0 && <p className="card">{l.none}</p>}
      {err && <p className="card text-rose-800">{err}</p>}
      {d && (
        <>
          <p className="text-xs text-stone-500">🔒 {sub(l.privacy, { k: d.k })}</p>
          {d.overall && (
            <div className="grid grid-cols-3 gap-2 text-center">
              <div className="card"><p className="text-xs text-stone-600">{l.screened}</p><p className="text-xl font-bold">{d.overall.people}</p></div>
              <div className="card"><p className="text-xs text-stone-600">{l.notApplied}</p><p className="text-xl font-bold">{d.overall.eligible_not_applied}</p></div>
              <div className="card"><p className="text-xs text-stone-600">{l.unclaimed}</p><p className="text-xl font-bold text-emerald-800">{inr(d.overall.unclaimed_per_year, lang)}</p></div>
            </div>
          )}
          {d.groups.length > 0 && (
            <section className="card space-y-3">
              <h2 className="font-semibold">{l.perGroup}</h2>
              <Bars rows={d.groups.map((g) => ({ label: g.group, value: g.unclaimed_per_year }))} fmt={(n) => inr(n, lang)} />
            </section>
          )}
          {d.groups.map((g) => (
            <section key={g.group} className="card space-y-3">
              <h2 className="text-lg font-semibold">{g.group}</h2>
              <p className="text-sm text-stone-600">{g.people} {l.people} · {l.notApplied}: {g.eligible_not_applied} · {l.unclaimed}: {inr(g.unclaimed_per_year, lang)}</p>
              {g.top_schemes.length > 0 && (<div><h3 className="mb-1 text-sm font-medium">{l.schemes}</h3>
                <Bars rows={g.top_schemes.map((s) => ({ label: s.name, value: s.people }))} fmt={(n) => `${n} ${l.people}`} /></div>)}
              {g.top_missing_documents.length > 0 && (<div><h3 className="mb-1 text-sm font-medium">{l.docs}</h3>
                <Bars rows={g.top_missing_documents.map((m) => ({ label: m.label, value: m.people }))} fmt={(n) => `${n} ${l.people}`} /></div>)}
              {g.documents_known_for < g.people && <p className="text-xs text-stone-500">{sub(l.docsNote, { n: g.documents_known_for, t: g.people })}</p>}
            </section>
          ))}
          {d.suppressed.people > 0 && <p className="text-sm text-stone-600">{sub(l.hidden, { p: d.suppressed.people, g: d.suppressed.groups, k: d.k })}</p>}
          {d.groups.length > 0 && (
            <button type="button" className="btn-primary w-full" onClick={() => downloadPost("/batches/dashboard/pdf", { ids, lang: "en" }, "haqdar-village-report.pdf").catch((e) => setErr(errorText(e, lang)))}>{l.pdf}</button>
          )}
        </>
      )}
    </div>
  );
}
