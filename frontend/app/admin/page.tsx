"use client";
// Admin review queue: approve / edit / reject hand-drafted or changed criteria. The admin token lives in
// sessionStorage only (gone when the tab closes) and is sent as X-Admin-Token.
import { useEffect, useState } from "react";
import { adminDecide, adminIngest, adminIngestStatus, adminReview, ApiError, errorText, health, searchDebug,
  type ReviewItem, type ReviewQueue, type SearchHit } from "@/lib/api";

const KEY = "haqdar.adminToken";

export default function AdminPage() {
  const [token, setToken] = useState("");
  const [input, setInput] = useState("");
  const [q, setQ] = useState<ReviewQueue | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    try { const tk = sessionStorage.getItem(KEY); if (tk) setToken(tk); } catch { /* blocked */ }
  }, []);

  useEffect(() => { if (token) void load(token); }, [token]);

  async function load(tk: string) {
    setBusy(true);
    setErr(null);
    try {
      setQ(await adminReview(tk));
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) { logout(); setErr("Invalid admin token."); }
      else setErr(errorText(e, "en"));
    } finally {
      setBusy(false);
    }
  }

  function logout() {
    try { sessionStorage.removeItem(KEY); } catch { /* blocked */ }
    setToken("");
    setQ(null);
  }

  if (!token) {
    return (
      <form className="card mx-auto max-w-sm space-y-3" onSubmit={(e) => {
        e.preventDefault();
        try { sessionStorage.setItem(KEY, input); } catch { /* blocked */ }
        setToken(input);
      }}>
        <h1 className="text-xl font-bold">Admin review</h1>
        <input type="password" value={input} onChange={(e) => setInput(e.target.value)} autoComplete="off"
          placeholder="Admin token" className="w-full rounded-xl border border-stone-300 p-2" />
        <p className="text-xs text-stone-500">Kept for this tab only (sessionStorage). Never shared.</p>
        {err && <p className="text-sm text-rose-800">{err}</p>}
        <button className="btn-primary w-full" disabled={!input}>Open queue</button>
      </form>
    );
  }

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-bold">Admin review</h1>
        <div className="flex gap-2">
          <button className="btn-chip" onClick={() => load(token)} disabled={busy}>Refresh</button>
          <button className="btn-chip" onClick={logout}>Log out</button>
        </div>
      </div>
      {err && <p className="card text-rose-800">{err}</p>}
      <Ops token={token} />
      {q && (
        <>
          <p className="text-sm text-stone-600">
            {Object.entries(q.counts).map(([k, v]) => `${k.replace(/_/g, " ")}: ${v}`).join(" · ")}
          </p>
          <Section title="Hand-drafted, not yet verified" items={q.drafts} token={token} onDone={() => load(token)} />
          <Section title="Changed since verification" items={q.changed_since_verification} token={token} onDone={() => load(token)} />
          <section className="space-y-2">
            <h2 className="font-semibold">User feedback ({q.feedback.length} schemes)</h2>
            {q.feedback.map((f) => (
              <div key={f.slug} className="card text-sm">
                <p className="font-medium">{f.slug} · {f.count} report(s) · {Object.entries(f.verdicts).map(([k, v]) => `${k}: ${v}`).join(", ")}</p>
                <ul className="ml-4 list-disc text-stone-600">{f.latest.map((r, i) => <li key={i}>[{r.verdict_shown}] {r.reason}</li>)}</ul>
              </div>
            ))}
          </section>
        </>
      )}
    </div>
  );
}

function Section({ title, items, token, onDone }: { title: string; items: ReviewItem[]; token: string; onDone: () => void }) {
  return (
    <section className="space-y-2">
      <h2 className="font-semibold">{title} ({items.length})</h2>
      {items.map((it) => <Item key={it.slug} it={it} token={token} onDone={onDone} />)}
    </section>
  );
}

function Item({ it, token, onDone }: { it: ReviewItem; token: string; onDone: () => void }) {
  const [text, setText] = useState(JSON.stringify(it.criteria, null, 2));
  const [msg, setMsg] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  let parsed: Record<string, unknown> | null = null;
  let parseErr: string | null = null;
  try { parsed = JSON.parse(text); } catch (e) { parseErr = (e as Error).message; }

  async function act(action: "approve" | "edit" | "reject") {
    if (action === "reject" && !confirm(`Reject drafted criteria for ${it.slug}? They go back to myScheme's tags only.`)) return;
    setBusy(true);
    setMsg(null);
    try {
      await adminDecide(token, it.slug, action, action === "edit" ? parsed ?? undefined : undefined);
      setMsg(`${action} ✓`);
      onDone();
    } catch (e) {
      setMsg(errorText(e, "en"));
    } finally {
      setBusy(false);
    }
  }

  return (
    <details className="card text-sm">
      <summary className="cursor-pointer">
        <b>{it.name}</b> <span className="text-stone-500">({it.slug} · {it.state} · {it.verification} · {it.extracted_by}{it.feedback ? ` · ⚑ ${it.feedback}` : ""})</span>
      </summary>
      {it.source_url && <a href={it.source_url} target="_blank" rel="noopener noreferrer" className="text-emerald-800 underline">Official page ↗</a>}
      <textarea value={text} onChange={(e) => setText(e.target.value)} rows={12} spellCheck={false}
        className="mt-2 w-full rounded-xl border border-stone-300 p-2 font-mono text-xs" />
      {parseErr && <p className="text-xs text-rose-800">JSON error: {parseErr}</p>}
      <div className="mt-2 flex flex-wrap gap-2">
        <button className="btn-primary" disabled={busy} onClick={() => act("approve")}>Approve</button>
        <button className="btn-secondary" disabled={busy || !parsed} onClick={() => act("edit")}>Save edit (verified)</button>
        <button className="btn-secondary text-rose-800" disabled={busy} onClick={() => act("reject")}>Reject</button>
      </div>
      {msg && <p className="mt-1">{msg}</p>}
    </details>
  );
}

/** Health, ingest trigger + last run, and a retrieval debugger (POST /search) for the people running the service. */
function Ops({ token }: { token: string }) {
  const [h, setH] = useState<string>("…");
  const [ingest, setIngest] = useState<string>("");
  const [slugs, setSlugs] = useState("");
  const [query, setQuery] = useState("");
  const [mode, setMode] = useState<"vector" | "hybrid" | "rerank">("rerank");
  const [hits, setHits] = useState<SearchHit[] | null>(null);
  const [msg, setMsg] = useState<string | null>(null);

  useEffect(() => {
    health().then((r) => setH(`${r.status} · v${r.version} · db ${r.db ? "ok" : "down"} · ${r.store} · llm ${r.llm}`))
      .catch((e) => setH(errorText(e, "en")));
    adminIngestStatus(token).then((r) => setIngest(JSON.stringify(r, null, 2))).catch(() => undefined);
  }, [token]);

  async function trigger(source: "hf" | "scraper") {
    setMsg(null);
    try {
      const list = slugs.split(/[\s,]+/).filter(Boolean);
      await adminIngest(token, { source, slugs: list.length ? list : undefined });
      setMsg(`ingest (${source}) accepted`);
      setIngest(JSON.stringify(await adminIngestStatus(token), null, 2));
    } catch (e) { setMsg(errorText(e, "en")); }
  }

  return (
    <details className="card text-sm">
      <summary className="cursor-pointer font-semibold">Ops: health, ingest, search debug</summary>
      <p className="mt-2"><b>Health:</b> {h}</p>
      <div className="mt-3 space-y-2">
        <p className="font-medium">Ingest</p>
        <input value={slugs} onChange={(e) => setSlugs(e.target.value)} placeholder="slugs (optional, comma separated)"
          className="w-full rounded-xl border border-stone-300 p-2" />
        <div className="flex gap-2">
          <button className="btn-chip" onClick={() => trigger("scraper")}>Re-crawl (scraper)</button>
          <button className="btn-chip" onClick={() => trigger("hf")}>Load HF dump</button>
        </div>
        {msg && <p>{msg}</p>}
        {ingest && <pre className="max-h-40 overflow-auto rounded-lg bg-stone-50 p-2 text-xs">{ingest}</pre>}
      </div>
      <form className="mt-3 space-y-2" onSubmit={async (e) => {
        e.preventDefault();
        try { setHits((await searchDebug(query, mode)).hits); } catch (err) { setMsg(errorText(err, "en")); }
      }}>
        <p className="font-medium">Search debug</p>
        <div className="flex gap-2">
          <input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="query" className="flex-1 rounded-xl border border-stone-300 p-2" />
          <select value={mode} onChange={(e) => setMode(e.target.value as typeof mode)} className="rounded-xl border border-stone-300 p-2">
            <option value="vector">vector</option><option value="hybrid">hybrid</option><option value="rerank">rerank</option>
          </select>
          <button className="btn-chip" disabled={!query}>Go</button>
        </div>
        {hits && <ol className="ml-5 list-decimal space-y-1">{hits.map((x, i) => (
          <li key={i}><b>{x.name}</b> <span className="text-stone-500">({x.slug} · {x.section} · {x.score.toFixed(3)})</span>
            <p className="text-xs text-stone-600">{x.text.slice(0, 200)}</p></li>))}</ol>}
      </form>
    </details>
  );
}
