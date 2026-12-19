"use client";
// Rejection Decoder (F19): paste the SMS / portal status, or photograph the letter (on tap, read in memory, never
// stored) -> the reason in plain words, how to fix it, whether re-applying is allowed, complaint + RTI buttons.
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useEffect, useRef, useState } from "react";
import { usePrefs } from "@/components/Prefs";
import { StuckFlow } from "@/components/StuckFlow";
import { errorText, USE_MOCK } from "@/lib/api";
import { decodeRejection, decodeRejectionPhoto, type Decoded } from "@/lib/rights";
import { encodeProfile, loadProfile } from "@/lib/share";

const L = {
  en: {
    title: "Why was my application rejected?", help: "Paste the SMS or the status shown on the portal, or take a photo of the rejection letter.",
    placeholder: "e.g. Application rejected - Reason: 04 Income cert invalid", decode: "Explain the reason", photo: "📷 Photo of the letter",
    photoNote: "The photo is read once and not stored.", reason: "What it means", fix: "How to fix it", docs: "Documents to get",
    reapply: "Can I apply again?", complaint: "✍ Write a complaint", rti: "📝 File an RTI", plan: "Make my plan", official: "Official page",
    matched: "Matched words", code: "Portal reason code", byLlm: "Read by AI (no standard reason matched): double-check with the office.",
    rtiTitle: "Ask for the reason officially (RTI)", noSlug: "Tip: open this from the scheme's page to get a letter addressed to the right department.",
  },
  hi: {
    title: "मेरा आवेदन क्यों अस्वीकार हुआ?", help: "SMS या पोर्टल पर दिखी स्थिति यहाँ चिपकाएँ, या अस्वीकृति पत्र की फ़ोटो लें।",
    placeholder: "जैसे: आवेदन निरस्त - कारण: आय प्रमाण पत्र मान्य नहीं", decode: "कारण समझाएँ", photo: "📷 पत्र की फ़ोटो",
    photoNote: "फ़ोटो सिर्फ़ एक बार पढ़ी जाती है, रखी नहीं जाती।", reason: "इसका मतलब", fix: "कैसे ठीक करें", docs: "ये दस्तावेज़ बनवाएँ",
    reapply: "क्या दोबारा आवेदन कर सकते हैं?", complaint: "✍ शिकायत लिखें", rti: "📝 RTI लगाएँ", plan: "मेरा प्लान बनाएँ", official: "आधिकारिक पेज",
    matched: "मिले शब्द", code: "पोर्टल का कारण कोड", byLlm: "AI ने पढ़ा (कोई मानक कारण नहीं मिला): दफ़्तर से पक्का करें।",
    rtiTitle: "कारण आधिकारिक तौर पर माँगें (RTI)", noSlug: "सुझाव: योजना के पेज से यहाँ आएँ ताकि पत्र सही विभाग के नाम बने।",
  },
};

function Rejected() {
  const { lang } = usePrefs();
  const l = lang === "hi" ? L.hi : L.en;
  const search = useSearchParams();
  const slug = search.get("slug");
  const [text, setText] = useState(search.get("text")?.slice(0, 2000) ?? "");
  const [res, setRes] = useState<Decoded | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const fileRef = useRef<HTMLInputElement>(null);
  const [planHref, setPlanHref] = useState("/");
  useEffect(() => { const p = loadProfile(); if (p && Object.keys(p).length) setPlanHref(`/plan?p=${encodeProfile(p)}`); }, []);

  async function run(file?: File) {
    if (busy || (!file && text.trim().length < 3)) return;
    setBusy(true); setErr(null);
    try {
      setRes(file ? await decodeRejectionPhoto(file, text, slug, lang) : await decodeRejection(text, slug, lang));
    } catch (e) { setErr(errorText(e, lang)); } finally {
      setBusy(false);
      if (fileRef.current) fileRef.current.value = "";
    }
  }

  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-bold">{l.title}</h1>
      <p className="text-stone-600">{l.help}</p>
      <textarea value={text} onChange={(e) => setText(e.target.value)} rows={4} maxLength={2000} placeholder={l.placeholder}
        className="w-full rounded-xl border border-stone-300 p-3" />
      <div className="flex flex-col gap-2 sm:flex-row">
        <button type="button" className="btn-primary flex-1 py-3" disabled={busy || text.trim().length < 3} onClick={() => run()}>{busy ? "…" : l.decode}</button>
        {!USE_MOCK && (
          <label className="btn-secondary flex-1 cursor-pointer py-3 text-center">
            {l.photo}
            <input ref={fileRef} type="file" accept="image/jpeg,image/png,application/pdf" capture="environment" className="hidden"
              onChange={(e) => { const f = e.target.files?.[0]; if (f) run(f); }} />
          </label>
        )}
      </div>
      {!USE_MOCK && <p className="text-xs text-stone-500">{l.photoNote}</p>}
      {err && <p className="card text-rose-800">{err}</p>}

      {res && (
        <section className="card space-y-3 border border-amber-300 bg-amber-50">
          <div>
            <h2 className="font-semibold">{l.reason}</h2>
            <p className="text-stone-800">{res.reason}</p>
            <p className="mt-1 text-xs text-stone-500">
              {res.matched && <>{l.matched}: “{res.matched}”</>}
              {res.portal_code && <> · {l.code}: {res.portal_code}</>}
            </p>
            {res.by === "llm" && <p className="text-xs text-amber-800">{l.byLlm}</p>}
          </div>
          <div>
            <h2 className="font-semibold">{l.fix}</h2>
            <ol className="ml-5 list-decimal space-y-1 text-sm">{res.fix_steps.map((s) => <li key={s}>{s}</li>)}</ol>
          </div>
          {res.documents.length > 0 && (
            <div>
              <h2 className="font-semibold">{l.docs}</h2>
              <ul className="mt-1 flex flex-wrap gap-2">{res.documents.map((d) => <li key={d.doc_id} className="btn-chip">📄 {d.label}</li>)}</ul>
            </div>
          )}
          <div>
            <h2 className="font-semibold">{l.reapply}</h2>
            <p className="text-sm">{res.can_reapply === true ? "✅ " : res.can_reapply === false ? "⛔ " : "ℹ️ "}{res.reapply_note}</p>
          </div>
          <div className="flex flex-wrap gap-2">
            {slug && <Link className="btn-secondary" href={`/grievance?slug=${encodeURIComponent(slug)}`}>{l.complaint}</Link>}
            <a className="btn-secondary" href="#rti">{l.rti}</a>
            <Link className="btn-secondary" href={planHref}>{l.plan}</Link>
            {res.source_url && <a className="btn-secondary" href={res.source_url} target="_blank" rel="noopener noreferrer">{l.official} ↗</a>}
          </div>
        </section>
      )}

      <section id="rti" className="card space-y-2">
        <h2 className="font-semibold">{l.rtiTitle}</h2>
        {slug && !USE_MOCK ? <StuckFlow slug={slug} /> : <p className="text-sm text-stone-600">{l.noSlug}</p>}
      </section>
    </div>
  );
}

export default function RejectedPage() {
  return <Suspense><Rejected /></Suspense>;
}
