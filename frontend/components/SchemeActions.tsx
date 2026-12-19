"use client";
// Scheme-page actions for endpoints that already exist: calendar reminder (.ics), nearest office, document photo check.
import { useRef, useState } from "react";
import { checkDocument, errorText, offices as fetchOffices, reminderUrl, USE_MOCK, type DocCheckResult, type Office } from "@/lib/api";
import { STATES } from "@/lib/states";
import { usePrefs } from "./Prefs";

const L = {
  en: {
    addCal: "Add deadline to calendar", calHelp: "A reminder 3 days before the last date.",
    office: "Nearest office", findNear: "Use my location", orPick: "Or choose your district",
    state: "State", district: "District", find: "Find offices", noOffices: "Office list not available for this district yet.",
    locDenied: "Location not available. Choose your state and district instead.", km: "km",
    types: { tehsil_office: "Tehsil / taluka office (certificates)", block_office: "Block office (applications)", csc: "Common Service Centre" } as Record<string, string>,
    checkDoc: "Check my document", checking: "Checking…", notStored: "Your photo is not stored. It is read once and deleted.",
    looksOk: "Looks fine", problems: "Problems found", pick: "Take or choose a photo",
    issued: "Issued", expires: "Expires",
  },
  hi: {
    addCal: "आख़िरी तारीख़ कैलेंडर में जोड़ें", calHelp: "आख़िरी तारीख़ से 3 दिन पहले याद दिलाएगा।",
    office: "नज़दीकी कार्यालय", findNear: "मेरी लोकेशन इस्तेमाल करें", orPick: "या अपना ज़िला चुनें",
    state: "राज्य", district: "ज़िला", find: "कार्यालय खोजें", noOffices: "इस ज़िले की कार्यालय सूची अभी उपलब्ध नहीं है।",
    locDenied: "लोकेशन नहीं मिली। राज्य और ज़िला चुनें।", km: "कि.मी.",
    types: { tehsil_office: "तहसील कार्यालय (प्रमाणपत्र)", block_office: "ब्लॉक कार्यालय (आवेदन)", csc: "जन सेवा केंद्र (CSC)" } as Record<string, string>,
    checkDoc: "मेरा दस्तावेज़ जाँचें", checking: "जाँच रहे हैं…", notStored: "आपकी फ़ोटो सेव नहीं होती। एक बार पढ़कर हटा दी जाती है।",
    looksOk: "ठीक लग रहा है", problems: "दिक़्क़तें मिलीं", pick: "फ़ोटो लें या चुनें",
    issued: "जारी", expires: "समाप्ति",
  },
};

export function CalendarButton({ slug, deadline, closed }: { slug: string; deadline?: string | null; closed?: boolean | null }) {
  const { lang } = usePrefs();
  const l = L[lang];
  if (!deadline || closed || USE_MOCK) return null;
  return (
    <a href={reminderUrl(slug, lang)} className="btn-secondary" download>
      📅 {l.addCal}
      <span className="sr-only">. {l.calHelp}</span>
    </a>
  );
}

export function NearestOffice({ defaultState }: { defaultState?: string | null }) {
  const { lang } = usePrefs();
  const l = L[lang];
  const [rows, setRows] = useState<Office[] | null>(null);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const [state, setState] = useState(defaultState && defaultState !== "ALL" ? defaultState : "");
  const [district, setDistrict] = useState("");
  const [showPick, setShowPick] = useState(false);

  async function run(q: Parameters<typeof fetchOffices>[0]) {
    setBusy(true);
    setMsg(null);
    try {
      setRows(await fetchOffices({ ...q, limit: 5 }));
    } catch (e) {
      setRows(null);
      setMsg(errorText(e, lang));
    } finally {
      setBusy(false);
    }
  }

  function locate() {
    if (!("geolocation" in navigator)) { setShowPick(true); setMsg(l.locDenied); return; }
    setBusy(true);
    navigator.geolocation.getCurrentPosition(
      (pos) => run({ lat: +pos.coords.latitude.toFixed(3), lng: +pos.coords.longitude.toFixed(3) }),
      () => { setBusy(false); setShowPick(true); setMsg(l.locDenied); },
      { timeout: 10000, maximumAge: 600000 },
    );
  }

  return (
    <details className="card">
      <summary className="cursor-pointer font-semibold">🏢 {l.office}</summary>
      <div className="mt-3 space-y-3 text-sm">
        <button type="button" className="btn-secondary w-full" onClick={locate} disabled={busy}>📍 {l.findNear}</button>
        <button type="button" className="text-emerald-800 underline" onClick={() => setShowPick(!showPick)}>{l.orPick}</button>
        {showPick && (
          <form className="flex flex-col gap-2" onSubmit={(e) => { e.preventDefault(); if (state && district) run({ state, district }); }}>
            <select value={state} onChange={(e) => setState(e.target.value)} className="rounded-xl border border-stone-300 p-2" aria-label={l.state}>
              <option value="">{l.state}</option>
              {STATES.map((s) => <option key={s} value={s}>{s}</option>)}
            </select>
            <input value={district} onChange={(e) => setDistrict(e.target.value)} placeholder={l.district}
              className="rounded-xl border border-stone-300 p-2" aria-label={l.district} />
            <button type="submit" className="btn-primary" disabled={busy || !state || !district}>{l.find}</button>
          </form>
        )}
        {msg && <p className="text-amber-800">{msg}</p>}
        {rows && rows.length === 0 && <p className="text-stone-600">{l.noOffices}</p>}
        {rows && rows.length > 0 && (
          <ul className="space-y-2">
            {rows.map((o, i) => (
              <li key={i} className="rounded-xl border border-stone-200 p-3">
                <p className="font-medium">{o.name}</p>
                <p className="text-xs text-stone-500">{l.types[o.type] ?? o.type}{o.district ? ` · ${o.district}` : ""}
                  {o.distance_km != null ? ` · ${o.distance_km.toFixed(1)} ${l.km}` : ""}</p>
                {o.address && <p className="text-stone-600">{o.address}</p>}
                {o.lat != null && o.lng != null && (
                  <a className="text-emerald-800 underline" target="_blank" rel="noopener noreferrer"
                    href={`https://www.openstreetmap.org/?mlat=${o.lat}&mlon=${o.lng}#map=15/${o.lat}/${o.lng}`}>Map ↗</a>
                )}
              </li>
            ))}
          </ul>
        )}
        <p className="text-xs text-stone-400">Source: Local Government Directory (LGD), data.gov.in</p>
      </div>
    </details>
  );
}

/** One tap per document: photo -> POST /documents/check (only when the user taps). */
export function DocCheck({ slug, doc }: { slug: string; doc: string }) {
  const { lang } = usePrefs();
  const l = L[lang];
  const input = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState(false);
  const [res, setRes] = useState<DocCheckResult | null>(null);
  const [err, setErr] = useState<string | null>(null);

  async function onFile(f: File | undefined) {
    if (!f) return;
    setBusy(true);
    setErr(null);
    setRes(null);
    try {
      setRes(await checkDocument(slug, doc, f, lang));
    } catch (e) {
      setErr(errorText(e, lang));
    } finally {
      setBusy(false);
      if (input.current) input.current.value = "";
    }
  }

  return (
    <div className="mt-1 pl-9 text-sm">
      <input ref={input} type="file" accept="image/jpeg,image/png,application/pdf" capture="environment" className="hidden"
        onChange={(e) => onFile(e.target.files?.[0])} aria-label={`${l.pick}: ${doc}`} />
      <button type="button" className="text-emerald-800 underline" disabled={busy} onClick={() => input.current?.click()}>
        {busy ? l.checking : `📷 ${l.checkDoc}`}
      </button>
      {(res || err) && (
        <div className={`mt-2 rounded-xl border p-3 ${res?.ok ? "border-emerald-300 bg-emerald-50" : "border-amber-300 bg-amber-50"}`} role="status">
          {err && <p className="text-amber-900">{err}</p>}
          {res && (
            <>
              <p className="font-medium">{res.ok ? `✓ ${l.looksOk}` : `⚠ ${l.problems}`} · {res.doc_type}</p>
              {(res.issue_date || res.expiry_date) && (
                <p className="text-xs text-stone-600">
                  {res.issue_date ? `${l.issued}: ${res.issue_date}` : ""}{res.issue_date && res.expiry_date ? " · " : ""}
                  {res.expiry_date ? `${l.expires}: ${res.expiry_date}` : ""}
                </p>
              )}
              {res.problems.length > 0 && <ul className="ml-4 list-disc">{res.problems.map((p) => <li key={p.code}>{p.message}</li>)}</ul>}
              {res.advice && <p className="mt-1">{res.advice}</p>}
            </>
          )}
          <p className="mt-1 text-xs text-stone-500">🔒 {l.notStored}</p>
        </div>
      )}
    </div>
  );
}
