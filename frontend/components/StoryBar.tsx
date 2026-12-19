"use client";
// Demo story progress (F27): "Sunita's story: 2/6 Plan → next: Future" on every page while a story is active.
import Link from "next/link";
import { usePathname, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { usePrefs } from "@/components/Prefs";
import { activeStory, endStory, type Persona, STEPS, stepHref, stepIndex } from "@/lib/story";

function Bar() {
  const { lang } = usePrefs();
  const path = usePathname();
  const search = useSearchParams();
  const [p, setP] = useState<Persona | undefined>();
  useEffect(() => setP(activeStory()), [path]);
  if (!p) return null;
  const i = stepIndex(path, search);
  const hi = lang === "hi";
  const next = i + 1 < STEPS.length ? i + 1 : -1;
  return (
    <div className="no-print flex flex-wrap items-center gap-2 border-b border-emerald-200 bg-emerald-50 px-4 py-2 text-sm">
      <span className="font-semibold text-emerald-900">{p.emoji} {hi ? `${p.name} की कहानी` : `${p.name}'s story`}</span>
      <ol className="flex flex-wrap gap-1">
        {STEPS.map((s, j) => (
          <li key={s.key}>
            <Link href={stepHref(p, j)} className={`rounded-full px-2 py-0.5 text-xs ${j === i ? "bg-emerald-700 text-white" : "bg-white text-emerald-900"}`}>
              {j + 1}. {hi ? s.hi : s.en}
            </Link>
          </li>
        ))}
      </ol>
      {next >= 0 && i >= 0 && <Link href={stepHref(p, next)} className="ml-auto font-medium text-emerald-800 underline">{hi ? "आगे" : "Next"} →</Link>}
      <button type="button" className="text-xs text-stone-500 underline" onClick={() => { endStory(); setP(undefined); }}>{hi ? "बंद करें" : "End"}</button>
    </div>
  );
}

export function StoryBar() {
  return <Suspense><Bar /></Suspense>;
}
