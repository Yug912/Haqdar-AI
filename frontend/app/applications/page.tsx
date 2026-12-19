"use client";
// My Applications (F23): every scheme you're applying for, its status, the money received so far and what's still
// on the table. Stored only on this phone; export / import a JSON file to move it.
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { usePrefs } from "@/components/Prefs";
import { formatDate } from "@/components/SchemeCard";
import { inr } from "@/lib/i18n";
import {
  daysSince, eligibleTotal, exportApps, importApps, loadApps, removeApp, STATUSES, upsertApp, type AppStatus, type TrackedApp,
} from "@/lib/tracker";

const L = {
  en: {
    title: "My applications", privacy: "Saved only on this phone. Nothing here is sent to any server.", empty: "Nothing tracked yet. Open a scheme and tap “Track this application”.",
    received: "Money received so far", table: "Still on the table", status: "Status", applied: "Applied on", ref: "Reference no. (stays on this phone)",
    next: "Next action", got: "₹ received", remove: "Remove", export: "⬇ Export file", import: "⬆ Import file", stuck: "Stuck? See RTI / appeal dates",
    decode: "Rejected? Decode the reason", days: "{n} days since you applied", rti: "You can file an RTI now", appeal: "First appeal may be due",
    importErr: "That file couldn't be read.", find: "Find schemes",
    s: { planning: "Planning", applied: "Applied", docs_requested: "Documents asked", approved: "Approved", rejected: "Rejected", money_received: "Money received" },
  },
  hi: {
    title: "मेरे आवेदन", privacy: "सिर्फ़ इसी फ़ोन में सेव। यहाँ से कुछ भी किसी सर्वर पर नहीं जाता।", empty: "अभी कुछ नहीं जोड़ा। कोई योजना खोलें और “इस आवेदन को ट्रैक करें” दबाएँ।",
    received: "अब तक मिला पैसा", table: "अभी भी मिल सकता है", status: "स्थिति", applied: "आवेदन की तारीख़", ref: "संदर्भ संख्या (इसी फ़ोन में रहेगी)",
    next: "अगला काम", got: "₹ मिले", remove: "हटाएँ", export: "⬇ फ़ाइल निकालें", import: "⬆ फ़ाइल डालें", stuck: "अटका है? RTI / अपील की तारीख़ें",
    decode: "अस्वीकृत? कारण समझें", days: "आवेदन को {n} दिन हुए", rti: "अब RTI लगा सकते हैं", appeal: "प्रथम अपील का समय हो सकता है",
    importErr: "यह फ़ाइल पढ़ी नहीं जा सकी।", find: "योजनाएँ ढूँढें",
    s: { planning: "योजना बना रहे", applied: "आवेदन किया", docs_requested: "दस्तावेज़ माँगे", approved: "मंज़ूर", rejected: "अस्वीकृत", money_received: "पैसा मिला" },
  },
};
const COLOR: Record<AppStatus, string> = {
  planning: "bg-stone-100", applied: "bg-sky-100", docs_requested: "bg-amber-100", approved: "bg-emerald-100",
  rejected: "bg-rose-100", money_received: "bg-emerald-200",
};

export default function ApplicationsPage() {
  const { lang } = usePrefs();
  const l = lang === "hi" ? L.hi : L.en;
  const [apps, setApps] = useState<TrackedApp[]>([]);
  const [total, setTotal] = useState(0);
  const [err, setErr] = useState<string | null>(null);
  const fileRef = useRef<HTMLInputElement>(null);

  useEffect(() => { setApps(loadApps()); setTotal(eligibleTotal()); }, []);

  const received = apps.reduce((s, a) => s + (Number(a.received) || 0), 0);
  const counted = apps.filter((a) => ["approved", "money_received"].includes(a.status)).reduce((s, a) => s + (a.expected || 0), 0);
  const onTable = Math.max(0, total - counted);

  function patch(a: TrackedApp, p: Partial<TrackedApp>) { setApps(upsertApp({ ...a, ...p })); }

  function download() {
    const url = URL.createObjectURL(new Blob([exportApps()], { type: "application/json" }));
    const el = document.createElement("a");
    el.href = url; el.download = "haqdar-applications.json"; el.click();
    setTimeout(() => URL.revokeObjectURL(url), 5000);
  }

  async function upload(f: File) {
    setErr(null);
    try { setApps(importApps(await f.text())); } catch { setErr(l.importErr); }
    if (fileRef.current) fileRef.current.value = "";
  }

  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-bold">{l.title}</h1>
      <p className="text-sm text-stone-600">🔒 {l.privacy}</p>
      <div className="grid grid-cols-2 gap-2">
        <div className="card text-center"><p className="text-xs text-stone-600">{l.received}</p><p className="text-2xl font-bold text-emerald-800">{inr(received, lang)}</p></div>
        <div className="card text-center"><p className="text-xs text-stone-600">{l.table}</p><p className="text-2xl font-bold text-amber-700">{total ? inr(onTable, lang) : "—"}</p></div>
      </div>
      {apps.length === 0 && <p className="card">{l.empty} <Link href="/" className="underline">{l.find}</Link></p>}
      <ul className="space-y-3">
        {apps.map((a) => {
          const days = daysSince(a.applied_on);
          const stuck = a.status === "applied" || a.status === "docs_requested";
          return (
            <li key={a.slug} className="card space-y-2">
              <div className="flex items-start justify-between gap-2">
                <Link href={`/scheme/${encodeURIComponent(a.slug)}`} className="font-semibold underline">{a.name}</Link>
                <span className={`shrink-0 rounded-full px-2 py-0.5 text-xs ${COLOR[a.status]}`}>{l.s[a.status]}</span>
              </div>
              <div className="flex flex-wrap gap-1">
                {STATUSES.map((s) => (
                  <button key={s} type="button" onClick={() => patch(a, { status: s, applied_on: s === "applied" && !a.applied_on ? new Date().toISOString().slice(0, 10) : a.applied_on })}
                    className={`btn-chip text-xs ${a.status === s ? "ring-2 ring-emerald-600" : ""}`}>{l.s[s]}</button>
                ))}
              </div>
              <div className="grid grid-cols-1 gap-2 text-sm sm:grid-cols-2">
                <label>{l.applied}<input type="date" value={a.applied_on || ""} max={new Date().toISOString().slice(0, 10)}
                  onChange={(e) => patch(a, { applied_on: e.target.value })} className="mt-1 block w-full rounded-lg border border-stone-300 p-1.5" /></label>
                <label>{l.ref}<input value={a.ref || ""} maxLength={60} onChange={(e) => patch(a, { ref: e.target.value })}
                  className="mt-1 block w-full rounded-lg border border-stone-300 p-1.5" autoComplete="off" /></label>
                <label>{l.next}<input value={a.next_action || ""} maxLength={120} onChange={(e) => patch(a, { next_action: e.target.value })}
                  className="mt-1 block w-full rounded-lg border border-stone-300 p-1.5" /></label>
                <label>{l.got}<input type="number" min={0} value={a.received ?? ""} onChange={(e) => patch(a, { received: Number(e.target.value) || 0 })}
                  className="mt-1 block w-full rounded-lg border border-stone-300 p-1.5" /></label>
              </div>
              {days != null && stuck && (
                <p className="text-xs text-stone-600">
                  {l.days.replace("{n}", String(days))}{a.applied_on ? ` (${formatDate(a.applied_on, lang)})` : ""}
                  {days >= 90 ? ` · ⚖ ${l.appeal}` : days >= 60 ? ` · 📝 ${l.rti}` : ""}
                </p>
              )}
              <div className="flex flex-wrap gap-2 text-sm">
                {stuck && <Link className="btn-chip" href={`/scheme/${encodeURIComponent(a.slug)}#stuck`}>⏳ {l.stuck}</Link>}
                {a.status === "rejected" && <Link className="btn-chip" href={`/rejected?slug=${encodeURIComponent(a.slug)}`}>🔍 {l.decode}</Link>}
                <button type="button" className="btn-chip text-rose-800" onClick={() => setApps(removeApp(a.slug))}>{l.remove}</button>
              </div>
            </li>
          );
        })}
      </ul>
      <div className="flex flex-wrap gap-2">
        <button type="button" className="btn-secondary" onClick={download} disabled={!apps.length}>{l.export}</button>
        <label className="btn-secondary cursor-pointer">{l.import}
          <input ref={fileRef} type="file" accept="application/json,.json" className="hidden" onChange={(e) => { const f = e.target.files?.[0]; if (f) upload(f); }} />
        </label>
      </div>
      {err && <p className="text-sm text-rose-800">{err}</p>}
    </div>
  );
}
