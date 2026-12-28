"use client";
// Sahayak mode (F24): low-literacy, voice-first. One question per screen, read aloud automatically; answer with a big
// picture button or by speaking. At the end the top 3 schemes and the first plan step are read out.
import Link from "next/link";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { usePrefs } from "@/components/Prefs";
import { VoiceInput } from "@/components/VoiceInput";
import { eligibility, speak as serverSpeak } from "@/lib/api";
import { inr } from "@/lib/i18n";
import { loadHave, makePlan, planBody, type PlanStep } from "@/lib/journey";
import { extractWithServer, matchAnswer, QUESTIONS } from "@/lib/sahayak";
import { encodeProfile, saveProfile } from "@/lib/share";
import type { EligibilityItem, Profile } from "@/lib/types";

const L = {
  en: { start: "▶ Start", intro: "Hello! I will ask a few simple questions. Tap a picture or speak your answer.", again: "🔊 Hear again",
        back: "← Back", skip: "Skip", notHeard: "Sorry, I didn't catch that. Please tap a picture.", checking: "Finding schemes for you…",
        top: "You may get these:", first: "Your first step:", none: "I couldn't find a sure match yet. A helper at the CSC can check more details.",
        full: "See full list", plan: "My plan", restart: "Start again", per_year: "a year", of: "of" },
  hi: { start: "▶ शुरू करें", intro: "नमस्ते! मैं कुछ आसान सवाल पूछूँगा। तस्वीर दबाइए या बोलकर जवाब दीजिए।", again: "🔊 फिर से सुनें",
        back: "← पीछे", skip: "छोड़ें", notHeard: "माफ़ कीजिए, समझ नहीं आया। कृपया तस्वीर दबाइए।", checking: "आपके लिए योजनाएँ ढूँढ रहे हैं…",
        top: "आपको ये मिल सकती हैं:", first: "आपका पहला कदम:", none: "अभी पक्की योजना नहीं मिली। CSC पर सहायक और जानकारी देखकर मदद कर सकते हैं।",
        full: "पूरी सूची देखें", plan: "मेरा प्लान", restart: "फिर से शुरू करें", per_year: "सालाना", of: "में से" },
};

export default function SahayakPage() {
  const { lang, large, setLarge, sahayak } = usePrefs();
  const l = lang === "hi" ? L.hi : L.en;
  const [started, setStarted] = useState(false);
  const [i, setI] = useState(0);
  const [profile, setProfile] = useState<Profile>({});
  const [msg, setMsg] = useState<string | null>(null);
  const [top, setTop] = useState<EligibilityItem[] | null>(null);
  const [first, setFirst] = useState<PlanStep | null>(null);
  const [busy, setBusy] = useState(false);
  const audio = useRef<HTMLAudioElement | null>(null);

  const visible = useMemo(() => QUESTIONS.filter((q) => !q.when || q.when(profile)), [profile]);
  const q = visible[i];

  const say = useCallback(async (text: string) => {
    audio.current?.pause();
    if ("speechSynthesis" in window) window.speechSynthesis.cancel();
    const url = await serverSpeak(text, lang === "hi" ? "hi" : "en");
    if (url) {
      audio.current = new Audio(url);
      try { await audio.current.play(); return; } catch { /* autoplay blocked: fall through */ }
    }
    if ("speechSynthesis" in window) {
      const u = new SpeechSynthesisUtterance(text);
      u.lang = lang === "hi" ? "hi-IN" : "en-IN";
      u.rate = 0.9;
      window.speechSynthesis.speak(u);
    }
  }, [lang]);

  // big text while on this page; leaving it restores the person's own setting (unless Sahayak mode is on)
  const largeBefore = useRef(large);
  useEffect(() => {
    largeBefore.current = large;
    setLarge(true);
    return () => { if (!sahayakRef.current) setLarge(largeBefore.current); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  const sahayakRef = useRef(sahayak);
  sahayakRef.current = sahayak;
  useEffect(() => { if (started && q && !top) say(lang === "hi" ? q.hi : q.en); }, [started, i, q, top, lang, say]);

  async function finish(p: Profile) {
    setBusy(true);
    saveProfile(p);
    try {
      const res = await eligibility(p, lang);
      const seen = new Set<string>();
      const best = res.schemes.filter((s) => s.verdict === "eligible" && !seen.has(s.name.toLowerCase()) && seen.add(s.name.toLowerCase()))
        .sort((a, b) => (b.benefit_amount || 0) - (a.benefit_amount || 0)).slice(0, 3);
      setTop(best);
      let step: PlanStep | null = null;
      try { step = (await makePlan(planBody(p, loadHave(), lang))).steps[0] ?? null; } catch { /* plan needs the API */ }
      setFirst(step);
      const names = best.map((s) => s.name + (s.benefit_amount ? `, ${inr(s.benefit_amount, lang)} ${l.per_year}` : "")).join(". ");
      say(best.length ? `${l.top} ${names}. ${step ? `${l.first} ${step.title}.` : ""}` : l.none);
    } catch {
      setTop([]);
      say(l.none);
    } finally {
      setBusy(false);
    }
  }

  function answer(patch: Partial<Profile> | null) {
    setMsg(null);
    const next = { ...profile, ...(patch || {}) };
    setProfile(next);
    const nextVisible = QUESTIONS.filter((x) => !x.when || x.when(next));
    const pos = nextVisible.findIndex((x) => x.field === q.field);
    if (pos + 1 >= nextVisible.length) finish(next);
    else setI(pos + 1);
  }

  async function heard(text: string) {
    if (!q || !text.trim()) return;
    let patch = matchAnswer(q, text);
    if (patch === undefined) patch = await extractWithServer(text, String(q.field), lang === "hi" ? "hi" : "en");
    if (patch === undefined) { setMsg(l.notHeard); say(l.notHeard); return; }
    answer(patch);
  }

  function restart() { setProfile({}); setI(0); setTop(null); setFirst(null); setMsg(null); }

  if (!started) {
    return (
      <div className="flex flex-col items-center gap-6 py-10 text-center">
        <p className="text-6xl" aria-hidden>🙋</p>
        <p className="text-xl">{l.intro}</p>
        <button type="button" className="btn-primary px-10 py-5 text-2xl" onClick={() => { setStarted(true); say(l.intro); }}>{l.start}</button>
      </div>
    );
  }

  if (top) {
    const p = encodeProfile(profile);
    return (
      <div className="space-y-4">
        <h1 className="text-2xl font-bold">{top.length ? l.top : l.none}</h1>
        {top.map((s) => (
          <Link key={s.slug} href={`/scheme/${encodeURIComponent(s.slug)}`} className="card block text-xl font-semibold">
            ✅ {s.name}{s.benefit_amount ? <span className="block text-base font-normal text-emerald-800">{inr(s.benefit_amount, lang)} {l.per_year}</span> : null}
          </Link>
        ))}
        {first && <div className="card border-emerald-400 bg-emerald-50 text-lg"><p className="font-semibold">{l.first}</p><p>{first.title}</p></div>}
        <div className="grid grid-cols-1 gap-3">
          <button type="button" className="btn-secondary py-4 text-xl" onClick={() => finish(profile)} disabled={busy}>{l.again}</button>
          <Link href={`/plan?p=${p}`} className="btn-primary py-4 text-center text-xl">📋 {l.plan}</Link>
          <Link href={`/result?p=${p}&l=${lang === "hi" ? "hi" : "en"}`} className="btn-secondary py-4 text-center text-xl">{l.full}</Link>
          <button type="button" className="btn-chip" onClick={restart}>{l.restart}</button>
        </div>
      </div>
    );
  }

  if (busy || !q) return <p className="animate-pulse py-10 text-center text-xl">{l.checking}</p>;

  return (
    <div className="space-y-5">
      <p className="text-sm text-stone-500">{i + 1} {l.of} {visible.length}</p>
      <h1 className="text-3xl font-bold leading-snug">{lang === "hi" ? q.hi : q.en}</h1>
      <div className="flex items-center gap-3">
        <button type="button" className="btn-secondary py-3 text-lg" onClick={() => say(lang === "hi" ? q.hi : q.en)}>{l.again}</button>
        <VoiceInput onTranscript={heard} />
      </div>
      {msg && <p className="card border-amber-300 bg-amber-50 text-lg">{msg}</p>}
      <div className="grid grid-cols-2 gap-3">
        {q.options.map((o) => (
          <button key={o.en} type="button" onClick={() => answer(o.value)}
            className="flex min-h-32 flex-col items-center justify-center gap-2 rounded-2xl border-2 border-stone-200 bg-white p-3 text-lg font-semibold shadow-sm active:scale-95 hover:border-emerald-500">
            <span className="text-5xl" aria-hidden>{o.icon}</span>
            <span>{lang === "hi" ? o.hi : o.en}</span>
          </button>
        ))}
      </div>
      <div className="flex justify-between">
        <button type="button" className="btn-chip" disabled={i === 0} onClick={() => setI(Math.max(0, i - 1))}>{l.back}</button>
        <button type="button" className="btn-chip" onClick={() => answer(null)}>{l.skip}</button>
      </div>
    </div>
  );
}
