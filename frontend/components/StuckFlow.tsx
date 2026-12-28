"use client";
// "Application stuck?" (F20): applied date -> escalation ladder with the date each step opens -> RTI application
// (copy text in English or Hindi, PDF in English). Name, address and application number stay [brackets].
import { useEffect, useState } from "react";
import { usePrefs } from "@/components/Prefs";
import { formatDate } from "@/components/SchemeCard";
import { errorText } from "@/lib/api";
import { escalation, rtiLetter, rtiPdf, type Ladder, type RtiLetter } from "@/lib/rights";

const L = {
  en: {
    applied: "When did you apply?", rtiFiled: "Filed your RTI already? On which date? (appeals count from it)", show: "Show my options", now: "Available now", from: "From", day: "Day {n} after applying",
    rti: "Write my RTI application", letterLang: "Letter language", copy: "Copy text", copied: "Copied ✓", pdf: "📄 Download PDF (English)",
    fill: "Fill in the [brackets] yourself on paper: we never ask for or store your name, address or application number.",
    complaint: "Write a complaint", online: "File online (central departments)", law: "Legal", suggested: "Suggested",
    verify: "Fee amount to be confirmed on the official page before you pay.", source: "Source",
  },
  hi: {
    applied: "आपने आवेदन कब किया था?", rtiFiled: "RTI दाख़िल कर दी है? किस तारीख़ को? (अपील उसी से गिनी जाती है)", show: "मेरे विकल्प दिखाएँ", now: "अभी उपलब्ध", from: "से", day: "आवेदन के {n} दिन बाद",
    rti: "मेरा RTI आवेदन लिखें", letterLang: "पत्र की भाषा", copy: "टेक्स्ट कॉपी करें", copied: "कॉपी हो गया ✓", pdf: "📄 PDF डाउनलोड करें (अंग्रेज़ी)",
    fill: "[ब्रैकेट] वाली जगहें काग़ज़ पर ख़ुद भरें: हम आपका नाम, पता या आवेदन संख्या न माँगते हैं, न रखते हैं।",
    complaint: "शिकायत लिखें", online: "ऑनलाइन लगाएँ (केंद्रीय विभाग)", law: "कानूनी", suggested: "सुझाव",
    verify: "शुल्क देने से पहले आधिकारिक पेज पर राशि पक्की करें।", source: "स्रोत",
  },
};

export function StuckFlow({ slug }: { slug: string }) {
  const { lang } = usePrefs();
  const l = lang === "hi" ? L.hi : L.en;
  const today = new Date().toISOString().slice(0, 10);
  const appliedKey = `haqdar.applied.${slug}`;          // this phone only (same key as My Applications)
  const [applied, setApplied] = useState("");
  const rtiKey = `haqdar.rti.${slug}`;
  const [rtiFiled, setRtiFiled] = useState("");
  const [ladder, setLadder] = useState<Ladder | null>(null);
  const [letter, setLetter] = useState<RtiLetter | null>(null);
  const [letterLang, setLetterLang] = useState<"en" | "hi">(lang === "hi" ? "hi" : "en");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    try { setApplied(localStorage.getItem(appliedKey) || ""); setRtiFiled(localStorage.getItem(rtiKey) || ""); } catch { /* blocked */ }
  }, [appliedKey, rtiKey]);

  async function show() {
    setBusy(true); setErr(null);
    try {
      if (applied) localStorage.setItem(appliedKey, applied);
      if (rtiFiled) localStorage.setItem(rtiKey, rtiFiled); else localStorage.removeItem(rtiKey);
      setLadder(await escalation(slug, applied || null, lang, rtiFiled || null));
    } catch (e) { setErr(errorText(e, lang)); } finally { setBusy(false); }
  }

  async function writeRti(lg: "en" | "hi" = letterLang) {
    setBusy(true); setErr(null);
    try { setLetter(await rtiLetter(slug, applied || null, lg)); } catch (e) { setErr(errorText(e, lang)); } finally { setBusy(false); }
  }

  async function copy() {
    if (!letter) return;
    try { await navigator.clipboard.writeText(letter.letter); setCopied(true); setTimeout(() => setCopied(false), 2000); } catch { /* blocked */ }
  }

  return (
    <div className="space-y-3">
      <label className="block text-sm font-medium">
        {l.applied}
        <input type="date" max={today} value={applied} onChange={(e) => setApplied(e.target.value)}
          className="mt-1 block w-full rounded-xl border border-stone-300 p-2" />
      </label>
      <label className="block text-sm font-medium">
        {l.rtiFiled}
        <input type="date" max={today} min={applied || undefined} value={rtiFiled} onChange={(e) => setRtiFiled(e.target.value)}
          className="mt-1 block w-full rounded-xl border border-stone-300 p-2" />
      </label>
      <button type="button" className="btn-primary w-full" disabled={busy} onClick={show}>{l.show}</button>
      {err && <p className="text-sm text-rose-800">{err}</p>}

      {ladder && (
        <ol className="relative ml-3 space-y-3 border-l-2 border-emerald-200 pl-5">
          {ladder.steps.map((st) => {
            const current = ladder.current_step === st.id;
            return (
              <li key={st.id} className={`rounded-xl border p-3 ${current ? "border-emerald-500 bg-emerald-50" : st.status === "later" ? "border-stone-200 opacity-80" : "border-stone-200"}`}>
                <span className={`absolute -left-[9px] mt-1 h-4 w-4 rounded-full ${st.status === "now" ? "bg-emerald-600" : "bg-stone-300"}`} aria-hidden />
                <p className="font-semibold">{st.title}</p>
                <p className="text-xs text-stone-600">
                  {st.status === "now" ? `✅ ${l.now}` : st.available_from ? `${l.from} ${formatDate(st.available_from, lang)}`
                    : st.when_text ?? l.day.replace("{n}", String(st.day))}
                  {" · "}<span title={st.basis_note}>{st.basis === "law" ? `⚖ ${l.law}` : l.suggested}</span>
                </p>
                <p className="mt-1 text-sm text-stone-700">{st.detail}</p>
                <div className="mt-2 flex flex-wrap gap-2">
                  {st.action === "grievance" && st.id === "follow_up" && (
                    <a className="btn-chip" href={`/grievance?slug=${encodeURIComponent(slug)}`}>✍ {l.complaint}</a>
                  )}
                  {st.id === "cpgrams" && <a className="btn-chip" href={ladder.cpgrams_url} target="_blank" rel="noopener noreferrer">CPGRAMS ↗</a>}
                  {st.action === "rti" && <button type="button" className="btn-chip" onClick={() => writeRti()}>📝 {l.rti}</button>}
                  {st.source_url && st.basis === "law" && <a className="btn-chip" href={st.source_url} target="_blank" rel="noopener noreferrer">{l.source} ↗</a>}
                </div>
              </li>
            );
          })}
        </ol>
      )}

      {!ladder && <button type="button" className="btn-secondary w-full" disabled={busy} onClick={() => writeRti()}>📝 {l.rti}</button>}

      {letter && (
        <section id="rti-letter" className="space-y-2 rounded-xl border border-stone-300 bg-white p-3">
          <div className="flex items-center gap-2 text-sm">
            <span>{l.letterLang}:</span>
            {(["en", "hi"] as const).map((lg) => (
              <button key={lg} type="button" className={`btn-chip ${letterLang === lg ? "bg-emerald-100" : ""}`}
                onClick={() => { setLetterLang(lg); writeRti(lg); }}>{lg === "en" ? "English" : "हिन्दी"}</button>
            ))}
          </div>
          <p className="text-xs text-amber-800">{l.fill}</p>
          <textarea readOnly value={letter.letter} rows={16} className="w-full rounded-lg border border-stone-200 p-2 font-mono text-xs" />
          <p className="text-sm text-stone-700">{letter.fee.text}</p>
          {letter.fee.verify && <p className="text-xs text-stone-500">{l.verify}</p>}
          <div className="flex flex-wrap gap-2">
            <button type="button" className="btn-secondary" onClick={copy}>{copied ? l.copied : l.copy}</button>
            <button type="button" className="btn-secondary" onClick={() => rtiPdf(slug, applied || null).catch((e) => setErr(errorText(e, lang)))}>{l.pdf}</button>
            {letter.fee.central && <a className="btn-secondary" href="https://rtionline.gov.in/" target="_blank" rel="noopener noreferrer">{l.online} ↗</a>}
          </div>
          <p className="text-xs text-stone-500">
            {l.source}: <a className="underline" href={letter.act_source_url} target="_blank" rel="noopener noreferrer">RTI Act, 2005</a>
            {letter.fee.sources.map((u) => <span key={u}> · <a className="underline" href={u} target="_blank" rel="noopener noreferrer">{new URL(u).hostname}</a></span>)}
          </p>
        </section>
      )}
    </div>
  );
}
