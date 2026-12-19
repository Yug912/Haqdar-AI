"use client";
// Helper mode for CSC / NGO workers: paste a CSV of beneficiaries -> one printable block per person.
import { useState } from "react";
import { MemberResultCard } from "@/components/MemberResultCard";
import { usePrefs } from "@/components/Prefs";
import { batchEligibility, batchPdfUrl, errorText, saveBatch, type BatchTotals } from "@/lib/api";
import { inr } from "@/lib/i18n";
import { parseCsv } from "@/lib/csv";
import type { Lang, MemberResult } from "@/lib/types";

const SAMPLE = `ref,group,state,age,gender,occupation,annual_income,bpl,social_category,marital_status,residence
1,Ward 3,Bihar,62,female,,60000,yes,SC,widowed,rural
2,Ward 3,Bihar,45,male,farmer,90000,yes,OBC,married,rural
3,Ward 5,Bihar,19,female,student,90000,yes,OBC,never_married,rural`;

const SL = {
  en: { save: "Save batch", label: "Batch name (e.g. Camp 14 Dec, no personal names)", saved: "Saved for 30 days",
        pdf: "Download PDF", total: "Total", group: "Group", people: "People", withElig: "With a scheme", money: "₹/year",
        dashboard: "Village dashboard", groupHelp: "Optional columns: group = village, ward or SHG (totals per group); applied = schemes already applied for; documents = documents the person has (separate with ;)." },
  hi: { save: "बैच सेव करें", label: "बैच का नाम (जैसे कैंप 14 दिसंबर, किसी का नाम नहीं)", saved: "30 दिन के लिए सेव",
        pdf: "PDF डाउनलोड करें", total: "कुल", group: "समूह", people: "लोग", withElig: "जिन्हें योजना मिली", money: "₹/साल",
        dashboard: "गाँव डैशबोर्ड", groupHelp: "वैकल्पिक कॉलम: group = गाँव, वार्ड या SHG (हर समूह का योग); applied = जिन योजनाओं में आवेदन हो चुका; documents = व्यक्ति के पास मौजूद दस्तावेज़ (; से अलग करें)।" },
};


export default function HelperPage() {
  const { lang, t } = usePrefs();
  const [csv, setCsv] = useState(SAMPLE);
  const [res, setRes] = useState<MemberResult[] | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(false);
  const [label, setLabel] = useState("");
  const [saved, setSaved] = useState<{ id: string; totals: BatchTotals } | null>(null);
  const [saveErr, setSaveErr] = useState<string | null>(null);
  const sl = SL[lang];

  async function save() {
    const rows = parseCsv(csv).map(({ ref, group, applied, documents, ...profile }) => ({ ref, group, profile, applied, documents }));
    if (!rows.length) return;
    setBusy(true);
    setSaveErr(null);
    try {
      const out = await saveBatch(rows, label, lang as Lang);
      setSaved(out);
      try {
        const ids = JSON.parse(localStorage.getItem("haqdar.batches") || "[]") as string[];
        localStorage.setItem("haqdar.batches", JSON.stringify([out.id, ...ids.filter((x) => x !== out.id)].slice(0, 50)));
      } catch { /* storage blocked */ }
    } catch (e) {
      setSaveErr(errorText(e, lang));
    } finally {
      setBusy(false);
    }
  }

  async function run() {
    const profiles = parseCsv(csv).map(({ group: _g, applied: _a, documents: _d, ...p }) => p);
    if (!profiles.length) return;
    setBusy(true);
    setError(false);
    try {
      setRes(await batchEligibility(profiles, lang as Lang));
    } catch {
      setError(true);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-4">
      <h1 className="no-print text-2xl font-bold">{t.helperTitle}</h1>
      <p className="no-print text-sm text-stone-600">{t.helperHelp}</p>
      <p className="no-print text-xs text-stone-500">{sl.groupHelp}</p>
      <textarea value={csv} onChange={(e) => setCsv(e.target.value)} rows={8} spellCheck={false}
        className="no-print w-full rounded-xl border border-stone-300 p-3 font-mono text-xs" />
      <div className="no-print flex gap-2">
        <button type="button" className="btn-primary flex-1" disabled={busy} onClick={run}>
          {busy ? t.thinking : t.helperRun}
        </button>
        {res && <button type="button" className="btn-secondary" onClick={() => window.print()}>{t.print}</button>}
      </div>
      <div className="no-print card space-y-2">
        <input value={label} onChange={(e) => setLabel(e.target.value)} maxLength={100} placeholder={sl.label}
          className="w-full rounded-xl border border-stone-300 p-2 text-sm" />
        <div className="flex flex-wrap gap-2">
          <button type="button" className="btn-secondary flex-1" disabled={busy} onClick={save}>💾 {sl.save}</button>
          <a href="/helper/dashboard" className="btn-secondary">📊 {sl.dashboard}</a>
        </div>
        {saveErr && <p className="text-sm text-rose-800">{saveErr}</p>}
        {saved && (
          <div className="space-y-2 text-sm">
            <p className="text-emerald-800">✓ {sl.saved} · <a className="underline" href={batchPdfUrl(saved.id)} target="_blank" rel="noopener noreferrer">📄 {sl.pdf}</a></p>
            <table className="w-full text-left">
              <thead><tr className="text-xs text-stone-500"><th>{sl.group}</th><th>{sl.people}</th><th>{sl.withElig}</th><th>{sl.money}</th></tr></thead>
              <tbody>
                {Object.entries(saved.totals.by_group).map(([g, v]) => (
                  <tr key={g} className="border-t border-stone-100"><td>{g}</td><td>{v.beneficiaries}</td><td>{v.with_eligible}</td><td>{inr(v.eligible_total, lang)}</td></tr>
                ))}
                <tr className="border-t border-stone-300 font-semibold"><td>{sl.total}</td><td>{saved.totals.beneficiaries}</td>
                  <td>{saved.totals.with_eligible}</td><td>{inr(saved.totals.eligible_total, lang)}</td></tr>
              </tbody>
            </table>
          </div>
        )}
      </div>
      {error && <p className="card text-rose-800">{t.errNetwork}</p>}
      {res?.map((m, i) => <MemberResultCard key={i} m={m} title={`${t.person} ${m.ref ?? i + 1}`} />)}
    </div>
  );
}
