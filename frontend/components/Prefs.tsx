"use client";
// App-wide preferences: UI language, large text and Sahayak (voice-first) mode, remembered on the device.
import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import { STRINGS, type Strings, type UiLang } from "@/lib/i18n";
import type { Lang } from "@/lib/types";

interface Prefs {
  lang: UiLang;
  setLang: (l: UiLang) => void;
  large: boolean;
  setLarge: (v: boolean) => void;
  sahayak: boolean;                 // F24 low-literacy, voice-first mode
  answerLang: Lang | "auto";        // the chat's reply language (12 languages); "auto" = the language you type in
  setAnswerLang: (l: Lang | "auto") => void;
  setSahayak: (v: boolean) => void;
  t: Strings;
}

const Ctx = createContext<Prefs | null>(null);

const LARGE_BEFORE = "haqdar.large.beforeSahayak";
/** Every language the chat answers in, in its own script. */
export const ANSWER_LANGS = ["hi", "en", "hinglish", "mr", "bn", "gu", "pa", "or", "ta", "te", "kn", "ml"] as const;
export const ANSWER_LANG_NAMES: Record<string, string> = {
  auto: "Auto", hi: "हिंदी", en: "English", hinglish: "Hinglish", mr: "मराठी", bn: "বাংলা", gu: "ગુજરાતી", pa: "ਪੰਜਾਬੀ",
  or: "ଓଡ଼ିଆ", ta: "தமிழ்", te: "తెలుగు", kn: "ಕನ್ನಡ", ml: "മലയാളം",
};

export function PrefsProvider({ children }: { children: ReactNode }) {
  const [lang, setLang] = useState<UiLang>("hi");
  const [large, setLarge] = useState(false);
  const [sahayak, setSahayakState] = useState(false);
  const [answerLang, setAnswerLangState] = useState<Lang | "auto">("auto");
  const setAnswerLang = (l: Lang | "auto") => {
    setAnswerLangState(l);
    try { localStorage.setItem("haqdar.answerLang", l); } catch { /* blocked */ }
  };
  const setSahayak = (v: boolean) => {
    setSahayakState(v);
    try { localStorage.setItem("haqdar.sahayak", v ? "1" : "0"); } catch { /* blocked */ }
    // Sahayak turns large text on; turning it off puts back what the person had before
    try {
      if (v) { localStorage.setItem(LARGE_BEFORE, large ? "1" : "0"); setLarge(true); }
      else { setLarge(localStorage.getItem(LARGE_BEFORE) === "1"); localStorage.removeItem(LARGE_BEFORE); }
    } catch { if (v) setLarge(true); }
  };

  useEffect(() => {
    const l = localStorage.getItem("haqdar.lang");
    if (l === "en" || l === "hi") setLang(l);
    else if (!navigator.language.startsWith("hi")) setLang("en");
    setLarge(localStorage.getItem("haqdar.large") === "1");
    setSahayakState(localStorage.getItem("haqdar.sahayak") === "1");
    const al = localStorage.getItem("haqdar.answerLang");
    if (al && (al === "auto" || (ANSWER_LANGS as readonly string[]).includes(al))) setAnswerLangState(al as Lang | "auto");
  }, []);

  useEffect(() => {
    localStorage.setItem("haqdar.lang", lang);
    document.documentElement.lang = lang;
  }, [lang]);

  useEffect(() => {
    localStorage.setItem("haqdar.large", large ? "1" : "0");
    document.documentElement.classList.toggle("text-large", large);
  }, [large]);

  return <Ctx.Provider value={{ lang, setLang, large, setLarge, sahayak, setSahayak, answerLang, setAnswerLang, t: STRINGS[lang] as Strings }}>{children}</Ctx.Provider>;
}

export function usePrefs(): Prefs {
  const v = useContext(Ctx);
  if (!v) throw new Error("usePrefs outside PrefsProvider");
  return v;
}
