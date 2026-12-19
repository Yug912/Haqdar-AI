"use client";
// "Track this application" (F23): adds the scheme to My Applications on this phone.
import Link from "next/link";
import { useEffect, useState } from "react";
import { usePrefs } from "@/components/Prefs";
import { isTracked, upsertApp } from "@/lib/tracker";

export function TrackButton({ slug, name, amount }: { slug: string; name: string; amount?: number | null }) {
  const { lang } = usePrefs();
  const [tracked, setTracked] = useState(false);
  useEffect(() => setTracked(isTracked(slug)), [slug]);
  if (tracked) {
    return <Link href="/applications" className="btn-secondary">✅ {lang === "hi" ? "मेरे आवेदनों में है" : "In My applications"} →</Link>;
  }
  return (
    <button type="button" className="btn-secondary" onClick={() => { upsertApp({ slug, name, status: "planning", expected: amount ?? null }); setTracked(true); }}>
      📌 {lang === "hi" ? "इस आवेदन को ट्रैक करें" : "Track this application"}
    </button>
  );
}
