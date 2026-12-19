"use client";
// Landing (F28): one-line hero with live counters from /coverage, a big mic, "Try a story" personas (F27), the
// journey from eligible to money received, and an honest "what Haqdar adds" section (features, not products).
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { usePrefs } from "@/components/Prefs";
import { VoiceInput } from "@/components/VoiceInput";
import { coverage } from "@/lib/api";
import { PERSONAS, startStory } from "@/lib/story";

const LANGUAGES = 12;   // Hindi, Hinglish, English + 9 Indian languages (README)

const L = {
  en: {
    hero: "Find the government money your family is owed, and actually get it.", schemes: "schemes", states: "states & UTs", langs: "languages",
    mic: "Tap and speak", micHelp: "Say your state, age, work and family income.", story: "Try a story", storyHelp: "See the whole journey with a sample family (no real people).",
    journey: "From eligible to money received", why: "Unlike a scheme search, Haqdar also…",
    steps: [["🔎", "Discover", "Rules decide what you qualify for, with the official reason", "/"], ["📋", "Plan", "A dated, week-by-week to-do list", "/plan"],
            ["📄", "Documents", "Which certificate unlocks the most money", "/result"], ["📝", "Apply", "Official links, office near you, deadlines in your calendar", "/browse"],
            ["📌", "Track", "My applications, on your phone only", "/applications"], ["⚖️", "Escalate", "Rejection decoder, complaint, RTI and appeals", "/rejected"]],
    adds: ["makes a dated action plan instead of a list", "shows which one certificate unlocks the most schemes",
           "warns when two schemes clash and picks the better combination", "forecasts what opens up in the next five years",
           "explains rejections and drafts the RTI application", "checks WhatsApp forwards and links for scams",
           "works by voice, in 12 languages, and offline for verdicts"],
  },
  hi: {
    hero: "आपके परिवार का सरकारी हक़ ढूँढिए, और उसे सच में पाइए।", schemes: "योजनाएँ", states: "राज्य व केंद्रशासित प्रदेश", langs: "भाषाएँ",
    mic: "दबाइए और बोलिए", micHelp: "अपना राज्य, उम्र, काम और परिवार की आय बताइए।", story: "एक कहानी देखें", storyHelp: "एक नमूना परिवार के साथ पूरा सफ़र देखें (असली लोग नहीं)।",
    journey: "पात्र होने से पैसा मिलने तक", why: "योजना खोजने के अलावा, हक़दार…",
    steps: [["🔎", "खोजें", "नियम तय करते हैं कि आप किसके पात्र हैं, आधिकारिक कारण के साथ", "/"], ["📋", "प्लान", "तारीख़ों के साथ हफ़्ते-दर-हफ़्ते काम", "/plan"],
            ["📄", "दस्तावेज़", "कौन सा प्रमाण पत्र सबसे ज़्यादा पैसा दिलाएगा", "/result"], ["📝", "आवेदन", "आधिकारिक लिंक, नज़दीकी दफ़्तर, कैलेंडर में तारीख़", "/browse"],
            ["📌", "ट्रैक", "मेरे आवेदन, सिर्फ़ आपके फ़ोन में", "/applications"], ["⚖️", "आगे बढ़ाएँ", "अस्वीकृति का कारण, शिकायत, RTI और अपील", "/rejected"]],
    adds: ["सूची नहीं, तारीख़ों वाला काम का प्लान बनाता है", "बताता है कि कौन सा एक प्रमाण पत्र सबसे ज़्यादा योजनाएँ खोलेगा",
           "दो योजनाएँ टकराएँ तो बताता है और बेहतर जोड़ी चुनता है", "अगले पाँच साल में क्या खुलेगा, पहले से बताता है",
           "अस्वीकृति का कारण समझाता है और RTI आवेदन लिखता है", "WhatsApp फ़ॉरवर्ड और लिंक की धोखाधड़ी जाँचता है",
           "बोलकर, 12 भाषाओं में, और नतीजे बिना इंटरनेट के भी"],
  },
};

export function Landing({ onAsk }: { onAsk: (text: string) => void }) {
  const { lang } = usePrefs();
  const l = lang === "hi" ? L.hi : L.en;
  const router = useRouter();
  const [counts, setCounts] = useState<{ schemes: number; states: number } | null>(null);
  useEffect(() => {
    coverage().then((c) => setCounts({ schemes: c.total.schemes, states: c.states_covered })).catch(() => setCounts(null));
  }, []);

  return (
    <div className="space-y-6">
      <section className="space-y-4 text-center">
        <h1 className="text-2xl font-extrabold leading-tight text-stone-900 sm:text-3xl">{l.hero}</h1>
        {counts && (
          <div className="grid grid-cols-3 gap-2">
            {[[counts.schemes.toLocaleString("en-IN"), l.schemes], [String(counts.states), l.states], [String(LANGUAGES), l.langs]].map(([n, label]) => (
              <div key={label} className="rounded-xl bg-emerald-50 p-2"><p className="text-xl font-bold text-emerald-800">{n}</p><p className="text-xs text-stone-600">{label}</p></div>
            ))}
          </div>
        )}
        <div className="flex flex-col items-center gap-1">
          <div className="scale-150 py-3"><VoiceInput onTranscript={(t) => t.trim() && onAsk(t)} /></div>
          <p className="font-medium">{l.mic}</p>
          <p className="text-xs text-stone-500">{l.micHelp}</p>
        </div>
      </section>

      <section className="space-y-2">
        <h2 className="font-semibold">▶ {l.story}</h2>
        <p className="text-xs text-stone-500">{l.storyHelp}</p>
        <div className="-mx-4 flex snap-x gap-2 overflow-x-auto px-4 pb-1">
          {PERSONAS.map((p) => (
            <button key={p.id} type="button" onClick={() => router.push(startStory(p))}
              className="w-44 shrink-0 snap-start rounded-2xl border border-stone-200 bg-white p-3 text-left shadow-sm hover:border-emerald-500">
              <span className="text-3xl" aria-hidden>{p.emoji}</span>
              <p className="font-semibold">{p.name}, {p.age_label}</p>
              <p className="line-clamp-3 text-xs text-stone-600">{lang === "hi" ? p.hi : p.en}</p>
            </button>
          ))}
        </div>
      </section>

      <section className="space-y-2">
        <h2 className="font-semibold">{l.journey}</h2>
        <ol className="grid grid-cols-2 gap-2 sm:grid-cols-3">
          {l.steps.map(([icon, title, desc, href], i) => (
            <li key={title}>
              <Link href={href} className="block h-full rounded-xl border border-stone-200 bg-white p-3 hover:border-emerald-500">
                <p className="text-sm font-semibold"><span aria-hidden>{icon}</span> {i + 1}. {title}</p>
                <p className="text-xs text-stone-600">{desc}</p>
              </Link>
            </li>
          ))}
        </ol>
      </section>

      <section className="card space-y-2">
        <h2 className="font-semibold">{l.why}</h2>
        <ul className="ml-5 list-disc space-y-1 text-sm text-stone-700">{l.adds.map((a) => <li key={a}>{a}</li>)}</ul>
        <Link href="/impact" className="text-sm text-emerald-800 underline">{lang === "hi" ? "हम कैसे तय करते हैं और कितने सही हैं →" : "How we decide, and how accurate we are →"}</Link>
      </section>
    </div>
  );
}
