// Sahayak mode (F24): one question per screen, spoken aloud, answered by a big picture button or by voice.
// Voice answers are matched on the phone first (keywords / numbers in Hindi, Hinglish, English); if that fails the
// transcript goes to the existing /voice endpoint, whose profile extractor fills the field.
import { API_URL, USE_MOCK } from "./api";
import { STATES } from "./states";
import type { Profile } from "./types";

export interface Option { icon: string; en: string; hi: string; value: Partial<Profile> | null; words: string[] }
export interface Question {
  field: keyof Profile | "age_bucket";
  en: string;
  hi: string;
  options: Option[];
  when?: (p: Profile) => boolean;
  number?: boolean;        // voice may answer with a number (age, income)
  states?: boolean;        // voice may name any state
}

const DONT_KNOW: Option = { icon: "🤷", en: "Don't know", hi: "पता नहीं", value: null, words: ["pata nahi", "पता नहीं", "don't know", "nahi pata", "नहीं पता"] };

export const QUESTIONS: Question[] = [
  { field: "state", en: "Which state do you live in?", hi: "आप किस राज्य में रहते हैं?", states: true, options: [
    { icon: "🕌", en: "Uttar Pradesh", hi: "उत्तर प्रदेश", value: { state: "Uttar Pradesh" }, words: ["uttar pradesh", "उत्तर प्रदेश", "यूपी", "up"] },
    { icon: "🌾", en: "Bihar", hi: "बिहार", value: { state: "Bihar" }, words: ["bihar", "बिहार"] },
    { icon: "🏜", en: "Rajasthan", hi: "राजस्थान", value: { state: "Rajasthan" }, words: ["rajasthan", "राजस्थान"] },
    { icon: "🐅", en: "Madhya Pradesh", hi: "मध्य प्रदेश", value: { state: "Madhya Pradesh" }, words: ["madhya pradesh", "मध्य प्रदेश", "एमपी"] },
    { icon: "🌊", en: "Maharashtra", hi: "महाराष्ट्र", value: { state: "Maharashtra" }, words: ["maharashtra", "महाराष्ट्र"] },
    { icon: "🐟", en: "West Bengal", hi: "पश्चिम बंगाल", value: { state: "West Bengal" }, words: ["bengal", "बंगाल"] },
    { icon: "🛕", en: "Tamil Nadu", hi: "तमिलनाडु", value: { state: "Tamil Nadu" }, words: ["tamil", "तमिल"] },
    { icon: "🏙", en: "Delhi", hi: "दिल्ली", value: { state: "Delhi" }, words: ["delhi", "dilli", "दिल्ली"] },
  ] },
  { field: "gender", en: "Are you a woman or a man?", hi: "आप महिला हैं या पुरुष?", options: [
    { icon: "👩", en: "Woman", hi: "महिला", value: { gender: "female" }, words: ["mahila", "महिला", "woman", "female", "aurat", "औरत", "stri", "स्त्री", "ladki", "लड़की"] },
    { icon: "👨", en: "Man", hi: "पुरुष", value: { gender: "male" }, words: ["purush", "पुरुष", "man", "male", "aadmi", "आदमी", "ladka", "लड़का"] },
  ] },
  { field: "age_bucket", en: "How old are you?", hi: "आपकी उम्र कितनी है?", number: true, options: [
    { icon: "🧒", en: "Under 18", hi: "18 से कम", value: { age: 15 }, words: [] },
    { icon: "🧑", en: "18 to 39", hi: "18 से 39", value: { age: 30 }, words: [] },
    { icon: "🧔", en: "40 to 59", hi: "40 से 59", value: { age: 50 }, words: [] },
    { icon: "🧓", en: "60 or more", hi: "60 या ज़्यादा", value: { age: 65 }, words: ["buzurg", "बुज़ुर्ग", "बुजुर्ग"] },
  ] },
  { field: "occupation", en: "What work do you do?", hi: "आप क्या काम करते हैं?", options: [
    { icon: "👨‍🌾", en: "Farming", hi: "खेती", value: { occupation: "farmer" }, words: ["kheti", "खेती", "kisan", "किसान", "farmer", "farming"] },
    { icon: "🧱", en: "Daily wage labour", hi: "मज़दूरी", value: { occupation: "labourer" }, words: ["mazdoor", "majdoor", "मज़दूर", "मजदूर", "मज़दूरी", "मजदूरी", "labour", "labourer"] },
    { icon: "🏗", en: "Construction work", hi: "निर्माण मज़दूर", value: { occupation: "construction_worker" }, words: ["construction", "राज मिस्त्री", "mistri", "निर्माण"] },
    { icon: "🛒", en: "Street vendor", hi: "रेहड़ी / ठेला", value: { occupation: "street_vendor" }, words: ["thela", "ठेला", "rehdi", "रेहड़ी", "vendor", "फेरी"] },
    { icon: "🧵", en: "Craft / weaving", hi: "हस्तशिल्प / बुनाई", value: { occupation: "artisan" }, words: ["karigar", "कारीगर", "bunkar", "बुनकर", "artisan", "weaver"] },
    { icon: "🎓", en: "Student", hi: "पढ़ाई", value: { occupation: "student" }, words: ["student", "padhai", "पढ़ाई", "छात्र", "chhatra", "school", "college"] },
    { icon: "🏠", en: "No work right now", hi: "अभी काम नहीं", value: { occupation: "unemployed" }, words: ["berozgar", "बेरोज़गार", "बेरोजगार", "unemployed", "ghar", "घर", "kaam nahi"] },
    { icon: "💼", en: "Job with salary", hi: "नौकरी", value: { occupation: "salaried" }, words: ["naukri", "नौकरी", "job", "salary"] },
  ] },
  { field: "marital_status", en: "Are you married?", hi: "क्या आप शादीशुदा हैं?", when: (p) => (p.age ?? 30) >= 18, options: [
    { icon: "💍", en: "Married", hi: "शादीशुदा", value: { marital_status: "married" }, words: ["shadi", "शादी", "शादीशुदा", "married", "vivahit", "विवाहित", "haan", "हाँ"] },
    { icon: "🕊", en: "Widow / widower", hi: "विधवा / विधुर", value: { marital_status: "widowed" }, words: ["vidhwa", "विधवा", "widow", "pati nahi", "पति नहीं", "विधुर"] },
    { icon: "🙋", en: "Not married", hi: "शादी नहीं हुई", value: { marital_status: "never_married" }, words: ["unmarried", "kunwara", "कुंवारा", "अविवाहित", "shadi nahi", "शादी नहीं"] },
    { icon: "↔️", en: "Separated / divorced", hi: "अलग / तलाक", value: { marital_status: "separated" }, words: ["talak", "तलाक", "alag", "अलग", "divorce", "separated"] },
  ] },
  { field: "bpl", en: "Do you have a BPL or Antyodaya ration card?", hi: "क्या आपके पास बीपीएल या अंत्योदय राशन कार्ड है?", options: [
    { icon: "✅", en: "Yes", hi: "हाँ", value: { bpl: true }, words: ["haan", "ha", "हाँ", "हां", "yes", "ji", "जी", "hai", "है"] },
    { icon: "❌", en: "No", hi: "नहीं", value: { bpl: false }, words: ["nahi", "nahin", "नहीं", "no", "na", "ना"] },
    DONT_KNOW,
  ] },
  { field: "social_category", en: "Which category are you?", hi: "आप किस वर्ग से हैं?", options: [
    { icon: "🔵", en: "SC", hi: "अनुसूचित जाति (SC)", value: { social_category: "SC" }, words: ["sc", "एससी", "अनुसूचित जाति", "dalit"] },
    { icon: "🟢", en: "ST", hi: "अनुसूचित जनजाति (ST)", value: { social_category: "ST" }, words: ["st", "एसटी", "जनजाति", "adivasi", "आदिवासी"] },
    { icon: "🟠", en: "OBC", hi: "पिछड़ा वर्ग (OBC)", value: { social_category: "OBC" }, words: ["obc", "ओबीसी", "पिछड़ा", "pichhda"] },
    { icon: "⚪", en: "General", hi: "सामान्य", value: { social_category: "General" }, words: ["general", "सामान्य", "samanya"] },
    DONT_KNOW,
  ] },
  { field: "disability", en: "Does anyone have a disability? (you)", hi: "क्या आप दिव्यांग हैं?", options: [
    { icon: "♿", en: "Yes", hi: "हाँ", value: { disability: true }, words: ["haan", "ha", "हाँ", "हां", "yes", "divyang", "दिव्यांग"] },
    { icon: "🚶", en: "No", hi: "नहीं", value: { disability: false }, words: ["nahi", "nahin", "नहीं", "no", "na"] },
  ] },
  { field: "annual_income", en: "How much does your family earn in a year?", hi: "आपके परिवार की सालाना कमाई कितनी है?", number: true, options: [
    { icon: "🪙", en: "Under ₹1 lakh", hi: "₹1 लाख से कम", value: { annual_income: 60000 }, words: [] },
    { icon: "💵", en: "₹1 to 2.5 lakh", hi: "₹1 से 2.5 लाख", value: { annual_income: 180000 }, words: [] },
    { icon: "💰", en: "₹2.5 to 8 lakh", hi: "₹2.5 से 8 लाख", value: { annual_income: 500000 }, words: [] },
    { icon: "🏦", en: "More than ₹8 lakh", hi: "₹8 लाख से ज़्यादा", value: { annual_income: 1000000 }, words: [] },
    DONT_KNOW,
  ] },
];

const HI_NUM: Record<string, number> = {
  ek: 1, do: 2, teen: 3, char: 4, paanch: 5, das: 10, bees: 20, tees: 30, chalis: 40, pachas: 50, pachaas: 50,
  saath: 60, sattar: 70, assi: 80, nabbe: 90, "एक": 1, "दो": 2, "तीन": 3, "चार": 4, "पांच": 5, "पाँच": 5, "दस": 10,
  "बीस": 20, "तीस": 30, "चालीस": 40, "पचास": 50, "साठ": 60, "सत्तर": 70, "अस्सी": 80, "नब्बे": 90,
};

/** "45", "pachas", "2 lakh", "डेढ़ लाख" -> a number (₹ for income), or null. */
export function parseNumber(text: string, field: string): number | null {
  const low = text.toLowerCase().replace(/,/g, "");
  let n: number | null = null;
  const d = low.match(/(\d+(?:\.\d+)?)/);
  if (d) n = Number(d[1]);
  else if (/डेढ़|dedh/.test(low)) n = 1.5;
  else if (/ढाई|dhai/.test(low)) n = 2.5;
  else for (const [w, v] of Object.entries(HI_NUM)) if (new RegExp(`(^|\\s)${w}(\\s|$)`).test(low)) { n = v; break; }
  if (n == null) return null;
  if (field === "annual_income") {
    if (/lakh|lac|लाख/.test(low)) n *= 100000;
    else if (/hazaar|hazar|thousand|हज़ार|हजार/.test(low)) n *= 1000;
    if (/mahin|month|महीने|mahina/.test(low)) n *= 12;
  }
  return n;
}

const HI_STATES: Record<string, string> = {
  "आंध्र": "Andhra Pradesh", "असम": "Assam", "बिहार": "Bihar", "छत्तीसगढ़": "Chhattisgarh", "गोवा": "Goa", "गुजरात": "Gujarat",
  "हरियाणा": "Haryana", "हिमाचल": "Himachal Pradesh", "झारखंड": "Jharkhand", "कर्नाटक": "Karnataka", "केरल": "Kerala",
  "मध्य प्रदेश": "Madhya Pradesh", "महाराष्ट्र": "Maharashtra", "ओडिशा": "Odisha", "उड़ीसा": "Odisha", "पंजाब": "Punjab",
  "राजस्थान": "Rajasthan", "तमिल": "Tamil Nadu", "तेलंगाना": "Telangana", "उत्तर प्रदेश": "Uttar Pradesh", "यूपी": "Uttar Pradesh",
  "उत्तराखंड": "Uttarakhand", "बंगाल": "West Bengal", "दिल्ली": "Delhi", "कश्मीर": "Jammu And Kashmir", "त्रिपुरा": "Tripura",
};

/** Match a voice answer on the phone. Returns the profile patch, or undefined when nothing matched. */
export function matchAnswer(q: Question, transcript: string): Partial<Profile> | null | undefined {
  const low = ` ${transcript.toLowerCase().replace(/[.,!?।]/g, " ")} `;
  if (q.number) {
    const n = parseNumber(transcript, q.field === "age_bucket" ? "age" : String(q.field));
    if (n != null) return q.field === "age_bucket" ? { age: Math.round(n) } : { [q.field]: Math.round(n) } as Partial<Profile>;
  }
  if (q.states) {
    for (const s of STATES) if (low.includes(s.toLowerCase())) return { state: s };
    for (const [w, s] of Object.entries(HI_STATES)) if (low.includes(w)) return { state: s };
  }
  // longest keyword first, so "shadi nahi" beats "shadi" and "pata nahi" beats "nahi"
  const all = q.options.flatMap((o) => o.words.map((w) => ({ w, o }))).sort((a, b) => b.w.length - a.w.length);
  for (const { w, o } of all) {
    const re = /^[a-z ]+$/.test(w) ? new RegExp(`[^a-z]${w}[^a-z]`) : null;
    if (re ? re.test(low) : low.includes(w)) return o.value;
  }
  return undefined;
}

/** Fallback: the server's profile extractor (via /voice with a typed transcript). */
export async function extractWithServer(transcript: string, field: string, lang: string): Promise<Partial<Profile> | undefined> {
  if (USE_MOCK || !API_URL) return undefined;
  const form = new FormData();
  form.append("audio", new Blob([], { type: "audio/webm" }), "empty.webm");
  form.append("transcript", transcript);
  form.append("lang", lang);
  try {
    const res = await fetch(`${API_URL}/voice`, { method: "POST", body: form });
    if (!res.ok) return undefined;
    const p = ((await res.json()).profile || {}) as Profile;
    const key = (field === "age_bucket" ? "age" : field) as keyof Profile;
    return p[key] !== undefined ? ({ [key]: p[key] } as Partial<Profile>) : undefined;
  } catch {
    return undefined;
  }
}
