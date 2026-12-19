"use client";
// Scam Shield v2 (F21): paste a forward or upload a screenshot (on tap, read in memory, never stored) ->
// 🟢 Official / 🟡 Similar scheme exists / 🔴 Likely scam, every link checked, red flags, and a "Warn your family"
// card to forward back (text or image). The original message is never put in the share card.
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useEffect, useRef, useState } from "react";
import { usePrefs } from "@/components/Prefs";
import { checkMessage, errorText, USE_MOCK } from "@/lib/api";
import { checkScreenshot } from "@/lib/rights";
import type { CheckResult } from "@/lib/types";

const LEVEL_STYLE = {
  green: "border-emerald-400 bg-emerald-50 text-emerald-950",
  yellow: "border-amber-400 bg-amber-50 text-amber-950",
  red: "border-rose-500 bg-rose-50 text-rose-950",
};
const URL_ICON = { official: "✅", lookalike: "⛔", shortener: "⚠️", risky: "⚠️", unknown: "⚠️" };
const L = {
  en: { shot: "📷 Check a screenshot", shotNote: "The screenshot is read once and not stored.", links: "Links in the message",
        warn: "Warn your family", copy: "Copy message", copied: "Copied ✓", whatsapp: "Share on WhatsApp", image: "🖼 Share as image",
        read: "Text we read from the screenshot" },
  hi: { shot: "📷 स्क्रीनशॉट जाँचें", shotNote: "स्क्रीनशॉट सिर्फ़ एक बार पढ़ा जाता है, रखा नहीं जाता।", links: "संदेश के लिंक",
        warn: "परिवार को सावधान करें", copy: "संदेश कॉपी करें", copied: "कॉपी हो गया ✓", whatsapp: "WhatsApp पर भेजें", image: "🖼 तस्वीर के रूप में भेजें",
        read: "स्क्रीनशॉट से पढ़ा गया टेक्स्ट" },
};

function legacyLevel(r: CheckResult): "green" | "yellow" | "red" {
  if (r.level) return r.level;
  if (r.verdict === "official" && r.red_flags.length === 0) return "green";
  return r.verdict === "not_found" || r.red_flags.length ? "red" : "yellow";
}

/** Draws the share text onto a card image (canvas, in the browser) and shares or downloads it. */
async function shareImage(text: string, level: "green" | "yellow" | "red") {
  const W = 1080, pad = 70, lh = 46;
  const canvas = document.createElement("canvas");
  const ctx = canvas.getContext("2d");
  if (!ctx) return;
  ctx.font = "36px system-ui, sans-serif";
  const lines: string[] = [];
  for (const para of text.split("\n")) {
    let cur = "";
    for (const word of para.split(" ")) {
      const next = cur ? `${cur} ${word}` : word;
      if (ctx.measureText(next).width > W - 2 * pad && cur) { lines.push(cur); cur = word; } else cur = next;
    }
    lines.push(cur);
  }
  canvas.width = W;
  canvas.height = pad * 2 + 40 + lines.length * lh;
  ctx.fillStyle = { green: "#ecfdf5", yellow: "#fffbeb", red: "#fff1f2" }[level];
  ctx.fillRect(0, 0, W, canvas.height);
  ctx.fillStyle = { green: "#059669", yellow: "#d97706", red: "#e11d48" }[level];
  ctx.fillRect(0, 0, W, 24);
  ctx.fillStyle = "#1c1917";
  lines.forEach((ln, i) => {
    ctx.font = i === 0 ? "bold 44px system-ui, sans-serif" : "36px system-ui, sans-serif";
    ctx.fillText(ln, pad, pad + 40 + i * lh);
  });
  const blob: Blob | null = await new Promise((r) => canvas.toBlob(r, "image/png"));
  if (!blob) return;
  const file = new File([blob], "haqdar-scam-check.png", { type: "image/png" });
  if (navigator.canShare?.({ files: [file] })) {
    try { await navigator.share({ files: [file], text: text.split("\n")[0] }); return; } catch { /* cancelled */ }
  }
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url; a.download = file.name; a.click();
  setTimeout(() => URL.revokeObjectURL(url), 10000);
}

export default function CheckPage() {
  return <Suspense><Check /></Suspense>;
}

function Check() {
  const { lang, t } = usePrefs();
  const prefill = useSearchParams().get("text");
  const l = lang === "hi" ? L.hi : L.en;
  const [text, setText] = useState("");
  const [res, setRes] = useState<CheckResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);
  const apiLang = lang === "hi" ? "hi" : "en";
  useEffect(() => { if (prefill) setText(prefill.slice(0, 4000)); }, [prefill]);

  async function run(file?: File) {
    if (busy || (!file && text.trim().length < 3)) return;
    setBusy(true); setError(null);
    try {
      setRes(file ? await checkScreenshot(file, text, apiLang) : await checkMessage(text, apiLang));
    } catch (e) { setError(errorText(e, lang)); } finally {
      setBusy(false);
      if (fileRef.current) fileRef.current.value = "";
    }
  }

  const level = res ? legacyLevel(res) : "yellow";
  const label = res && (res.label ?? (res.verdict === "official" ? t.verdictOfficial : res.verdict === "similar" ? t.verdictSimilar : t.verdictNotFound));
  const icon = res?.icon ?? { green: "🟢", yellow: "🟡", red: "🔴" }[level];
  const flags = res ? (res.flags?.map((f) => f.message) ?? res.red_flags) : [];
  const share = res?.share_text;

  async function copy() {
    if (!share) return;
    try { await navigator.clipboard.writeText(share); setCopied(true); setTimeout(() => setCopied(false), 2000); } catch { /* blocked */ }
  }

  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-bold">{t.checkTitle}</h1>
      <p className="text-stone-600">{t.checkHelp}</p>
      <textarea value={text} onChange={(e) => setText(e.target.value)} rows={5} maxLength={4000}
        placeholder={t.checkPlaceholder} className="w-full rounded-xl border border-stone-300 p-3" />
      <div className="flex flex-col gap-2 sm:flex-row">
        <button type="button" onClick={() => run()} disabled={busy || text.trim().length < 3} className="btn-primary flex-1 py-3">
          {busy ? t.thinking : t.checkButton}
        </button>
        {!USE_MOCK && (
          <label className="btn-secondary flex-1 cursor-pointer py-3 text-center">
            {l.shot}
            <input ref={fileRef} type="file" accept="image/jpeg,image/png" className="hidden"
              onChange={(e) => { const f = e.target.files?.[0]; if (f) run(f); }} />
          </label>
        )}
      </div>
      {!USE_MOCK && <p className="text-xs text-stone-500">{l.shotNote}</p>}
      {error && <p className="card text-rose-800">{error}</p>}

      {res && (
        <section className={`card space-y-3 border-2 ${LEVEL_STYLE[level]}`} aria-live="polite">
          <p className="text-2xl font-extrabold">{icon} {label}</p>
          <p>{res.advice}</p>
          {flags.length > 0 && (
            <div>
              <p className="font-medium">{t.redFlags}:</p>
              <ul className="ml-5 list-disc text-sm">{flags.map((f) => <li key={f}>{f}</li>)}</ul>
            </div>
          )}
          {res.urls && res.urls.length > 0 && (
            <div>
              <p className="font-medium">{l.links}:</p>
              <ul className="space-y-1 text-sm">
                {res.urls.map((u) => <li key={u.host}>{URL_ICON[u.kind]} {u.message}</li>)}
              </ul>
            </div>
          )}
          {res.matches.length > 0 && (
            <div>
              <p className="font-medium">{t.closest}:</p>
              <ul className="mt-1 space-y-1 text-sm">
                {res.matches.map((m) => (
                  <li key={m.slug}>
                    <Link href={`/scheme/${encodeURIComponent(m.slug)}`} className="font-medium underline">{m.name}</Link>
                    {m.state && m.state !== "ALL" ? ` · ${m.state}` : ""}
                    {m.source_url && <> · <a href={m.source_url} target="_blank" rel="noopener noreferrer" className="underline">{t.officialLink} ↗</a></>}
                  </li>
                ))}
              </ul>
            </div>
          )}
          {res.read_text && (
            <details className="text-xs text-stone-600"><summary>{l.read}</summary><p className="mt-1 whitespace-pre-wrap">{res.read_text}</p></details>
          )}
        </section>
      )}

      {share && level !== "green" && (
        <section className="card space-y-2 border border-stone-300">
          <h2 className="font-semibold">📢 {l.warn}</h2>
          <pre className="whitespace-pre-wrap rounded-lg bg-stone-50 p-3 text-sm">{share}</pre>
          <div className="flex flex-wrap gap-2">
            <a className="btn-primary" href={`https://wa.me/?text=${encodeURIComponent(share)}`} target="_blank" rel="noopener noreferrer">{l.whatsapp}</a>
            <button type="button" className="btn-secondary" onClick={() => shareImage(share, level)}>{l.image}</button>
            <button type="button" className="btn-secondary" onClick={copy}>{copied ? l.copied : l.copy}</button>
          </div>
        </section>
      )}
    </div>
  );
}
