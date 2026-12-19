"use client";
// Web-push alerts for new schemes and deadlines: shown only when GET /alerts/config says push is on.
// Subscribe -> POST /alerts/subscribe (eligibility fields only); the returned id stays on this phone for unsubscribe.
import { useEffect, useState } from "react";
import { alertsConfig, alertsSubscribe, alertsUnsubscribe, errorText } from "@/lib/api";
import type { Profile } from "@/lib/types";
import { usePrefs } from "./Prefs";

const KEY = "haqdar.alertId";
const L = {
  en: { offer: "🔔 Notify me about new schemes and deadlines", on: "🔔 Alerts are on for this phone", off: "Turn off",
        help: "At most one message a day. Only your eligibility details are saved, never your name or number.",
        blocked: "Notifications are blocked in your browser settings." },
  hi: { offer: "🔔 नई योजनाओं और आख़िरी तारीख़ों की सूचना दें", on: "🔔 इस फ़ोन पर सूचनाएँ चालू हैं", off: "बंद करें",
        help: "दिन में ज़्यादा से ज़्यादा एक संदेश। सिर्फ़ पात्रता की जानकारी सेव होती है, नाम या नंबर कभी नहीं।",
        blocked: "ब्राउज़र सेटिंग में सूचनाएँ बंद हैं।" },
};

function keyBytes(base64: string): Uint8Array<ArrayBuffer> {
  const pad = "=".repeat((4 - (base64.length % 4)) % 4);
  const raw = atob((base64 + pad).replace(/-/g, "+").replace(/_/g, "/"));
  const out = new Uint8Array(new ArrayBuffer(raw.length));
  for (let i = 0; i < raw.length; i++) out[i] = raw.charCodeAt(i);
  return out;
}

export function AlertsOptIn({ profile }: { profile: Profile }) {
  const { lang } = usePrefs();
  const l = L[lang];
  const [vapid, setVapid] = useState<string | null>(null);
  const [id, setId] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    try { setId(localStorage.getItem(KEY)); } catch { /* storage blocked */ }
    if (!("serviceWorker" in navigator) || !("PushManager" in window)) return;
    alertsConfig().then((c) => { if (c.push && c.vapid_public_key) setVapid(c.vapid_public_key); }).catch(() => undefined);
  }, []);

  async function on() {
    if (!vapid) return;
    setBusy(true);
    setErr(null);
    try {
      if ((await Notification.requestPermission()) !== "granted") { setErr(l.blocked); return; }
      const reg = (await navigator.serviceWorker.getRegistration()) ?? (await navigator.serviceWorker.register("/sw.js"));
      await navigator.serviceWorker.ready;
      const sub = (await reg.pushManager.getSubscription())
        ?? (await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: keyBytes(vapid) }));
      const res = await alertsSubscribe(sub.toJSON(), profile, lang);
      localStorage.setItem(KEY, res.id);
      setId(res.id);
    } catch (e) {
      setErr(errorText(e, lang));
    } finally {
      setBusy(false);
    }
  }

  async function off() {
    if (!id) return;
    setBusy(true);
    try {
      await alertsUnsubscribe(id);
      const reg = await navigator.serviceWorker.getRegistration();
      await (await reg?.pushManager.getSubscription())?.unsubscribe();
      localStorage.removeItem(KEY);
      setId(null);
    } catch (e) {
      setErr(errorText(e, lang));
    } finally {
      setBusy(false);
    }
  }

  if (!vapid && !id) return null;
  return (
    <div className="card space-y-2 text-sm">
      {id ? (
        <div className="flex flex-wrap items-center gap-2">
          <span className="font-medium text-emerald-800">{l.on}</span>
          <button type="button" className="btn-chip" disabled={busy} onClick={off}>{l.off}</button>
        </div>
      ) : (
        <button type="button" className="btn-secondary w-full" disabled={busy} onClick={on}>{l.offer}</button>
      )}
      <p className="text-xs text-stone-500">{l.help}</p>
      {err && <p className="text-rose-800">{err}</p>}
    </div>
  );
}
