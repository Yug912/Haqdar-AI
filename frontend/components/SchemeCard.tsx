"use client";
import Link from "next/link";
import type { Citation, SchemeCard as Card, Verdict, Verification } from "@/lib/types";
import { FIELD_LABELS } from "@/lib/i18n";
import { Amount, WhyResult } from "./Decide";
import { usePrefs } from "./Prefs";

const VERDICT_STYLE: Record<Verdict, string> = {
  eligible: "bg-emerald-100 text-emerald-900 border-emerald-300",
  maybe: "bg-amber-100 text-amber-900 border-amber-300",
  no: "bg-stone-100 text-stone-600 border-stone-300",
};
const VERDICT_ICON: Record<Verdict, string> = { eligible: "✓", maybe: "?", no: "✕" };

export function formatDate(iso: string | null | undefined, lang: string): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "—";
  return d.toLocaleDateString(lang === "hi" ? "hi-IN" : "en-IN", { day: "numeric", month: "short", year: "numeric" });
}

export function VerificationBadge({ value }: { value: Verification | null | undefined }) {
  const { t } = usePrefs();
  if (!value) return null;
  const style = value === "verified" ? "bg-emerald-50 text-emerald-800 border-emerald-200"
    : value === "stale" ? "bg-rose-50 text-rose-800 border-rose-200" : "bg-sky-50 text-sky-800 border-sky-200";
  const label = value === "verified" ? t.verified : value === "stale" ? t.stale : t.auto;
  const help = value === "verified" ? t.verifiedHelp : value === "stale" ? t.staleHelp : t.autoHelp;
  return (
    <span title={help} className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-xs font-medium ${style}`}>
      {value === "verified" ? "✔" : value === "stale" ? "⟳" : "◎"} {label}
    </span>
  );
}

export function SchemeCard({ card, profile }: { card: Card; profile?: import("@/lib/types").Profile }) {
  const { lang, t } = usePrefs();
  const name = lang === "hi" && card.name_hi ? card.name_hi : card.name;
  const verdict = card.verdict;
  return (
    <article className="card space-y-3">
      <div className="flex flex-col items-start gap-2">
        <h3 className="text-lg font-semibold leading-snug">{name}</h3>
        {verdict && (
          <span className={`rounded-full border px-2.5 py-1 text-sm font-semibold ${VERDICT_STYLE[verdict]}`}>
            {VERDICT_ICON[verdict]} {t[verdict]}
          </span>
        )}
      </div>

      {card.closes_on && (
        <p className={`text-sm font-medium ${card.closed ? "text-rose-800" : "text-amber-800"}`}>
          {card.closed ? t.closedOn : t.closesOn}: {formatDate(card.closes_on, lang)}
        </p>
      )}
      {card.benefit_amount ? <p><Amount yearly={card.benefit_amount} monthly={card.benefit_monthly} /></p> : null}
      {card.benefits && <p className="text-stone-700">{card.benefits}</p>}
      {card.apply_mode && card.apply_mode.length > 0 && (
        <p className="text-xs text-stone-500">
          {card.apply_mode.some((m) => m.startsWith("Online")) ? t.onlineApply : ""}
          {card.apply_mode.some((m) => m.startsWith("Online")) && card.apply_mode.includes("Offline") ? " · " : ""}
          {card.apply_mode.includes("Offline") ? t.offlineApply : ""}
        </p>
      )}

      {card.reasons.length > 0 && (
        <p className="text-sm text-stone-600"><span className="font-medium">{t.whyMatch}:</span> {card.reasons.join(" · ")}</p>
      )}
      {card.missing.length > 0 && (
        <p className="text-sm text-amber-800">
          <span className="font-medium">{t.missingInfo}:</span>{" "}
          {card.missing.map((m) => FIELD_LABELS[m]?.[lang] ?? m).join(", ")}
        </p>
      )}
      {card.also_check && card.also_check.length > 0 && (
        <p className="text-sm text-stone-600"><span className="font-medium">{t.alsoCheck}:</span> {card.also_check.join("; ")}</p>
      )}

      {profile && <WhyResult slug={card.slug} checks={card.checks} profile={profile} />}

      {card.documents_required.length > 0 && (
        <div>
          <p className="text-sm font-medium">{t.documents}</p>
          <ul className="mt-1 flex flex-wrap gap-1.5">
            {card.documents_required.slice(0, 6).map((d) => (
              <li key={d} className="rounded-lg bg-stone-100 px-2 py-1 text-sm">{d}</li>
            ))}
          </ul>
        </div>
      )}

      <div className="flex flex-wrap items-center gap-2 border-t border-stone-100 pt-3 text-sm">
        <VerificationBadge value={card.verification} />
        <span className="text-stone-500">{t.lastChecked}: {formatDate(card.last_checked, lang)}</span>
      </div>
      <div className="flex flex-wrap gap-2">
        {card.source_url && (
          <a href={card.source_url} target="_blank" rel="noopener noreferrer" className="btn-primary flex-1 py-2.5">
            {t.officialLink} ↗
          </a>
        )}
        <Link href={`/scheme/${encodeURIComponent(card.slug)}`} className="btn-secondary flex-1 py-2.5">
          {t.checklist}
        </Link>
      </div>
    </article>
  );
}

/** Inline pieces: [n] citation links and **bold**; stray markdown asterisks are dropped. */
function inline(text: string, byN: Map<number, Citation>, key: string) {
  return text.split(/(\[\d+\]|\*\*[^*]+\*\*)/g).map((p, i) => {
    const m = p.match(/^\[(\d+)\]$/);
    if (m) {
      const c = byN.get(Number(m[1]));
      return c?.source_url ? (
        <a key={`${key}-${i}`} href={c.source_url} target="_blank" rel="noopener noreferrer" className="cite"
           title={`${c.name} — ${c.section.replace(/_/g, " ")}`}>{m[1]}</a>
      ) : <span key={`${key}-${i}`} className="cite">{m[1]}</span>;
    }
    const b = p.match(/^\*\*([^*]+)\*\*$/);
    if (b) return <strong key={`${key}-${i}`}>{b[1]}</strong>;
    return <span key={`${key}-${i}`}>{p.replace(/\*+/g, "")}</span>;
  });
}

/** Answer text: "* item" / "- item" / "1. item" lines become a list, [n] markers link to the cited official page. */
export function AnswerText({ text, citations }: { text: string; citations: Citation[] }) {
  const byN = new Map(citations.map((c) => [c.n, c]));
  // the model sometimes runs bullets together on one line ("... [1]. * Next point")
  const lines = text.replace(/\s+\*\s+(?=\S)/g, "\n* ").split(/\n+/).map((l) => l.trim()).filter(Boolean);
  const blocks: { list: boolean; items: string[] }[] = [];
  for (const l of lines) {
    const item = l.match(/^(?:[*•-]|\d+[.)])\s+(.*)$/);
    const last = blocks[blocks.length - 1];
    if (item) { if (last?.list) last.items.push(item[1]); else blocks.push({ list: true, items: [item[1]] }); }
    else blocks.push({ list: false, items: [l] });
  }
  return (
    <div className="space-y-2 leading-relaxed">
      {blocks.map((b, i) => b.list ? (
        <ul key={i} className="list-disc space-y-1 pl-5">
          {b.items.map((it, j) => <li key={j}>{inline(it, byN, `${i}-${j}`)}</li>)}
        </ul>
      ) : <p key={i}>{inline(b.items[0], byN, String(i))}</p>)}
    </div>
  );
}

export function Sources({ citations }: { citations: Citation[] }) {
  const { lang, t } = usePrefs();
  if (!citations.length) return null;
  return (
    <details className="mt-2 text-sm">
      <summary className="cursor-pointer text-stone-600">{t.sources} ({citations.length})</summary>
      <ol className="mt-2 space-y-2">
        {citations.map((c) => (
          <li key={c.n} className="rounded-lg bg-stone-50 p-2">
            <span className="cite mr-1">{c.n}</span>
            {c.source_url ? (
              <a href={c.source_url} target="_blank" rel="noopener noreferrer" className="font-medium text-emerald-800 underline">
                {c.name}
              </a>
            ) : <span className="font-medium">{c.name}</span>}
            <span className="text-stone-500"> · {c.section.replace(/_/g, " ")} · {t.lastChecked} {formatDate(c.last_checked, lang)}</span>
            <span className="ml-2"><VerificationBadge value={c.verification} /></span>
          </li>
        ))}
      </ol>
    </details>
  );
}
