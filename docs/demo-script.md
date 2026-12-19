# Demo script: 2 minutes, one family

**Persona:** Sunita, 42, widow, farm labourer in Uttar Pradesh, BPL card, two daughters (14 and 9). A fictional
persona from [frontend/data/demo_personas.json](../frontend/data/demo_personas.json). Every screen below uses the
live API.

**Before you start:** open the live app on a phone-sized window with the language set to Hindi. Clear site data
once so no old story is active. Keep a second tab open on `/check`. Read [What can go wrong](#what-can-go-wrong)
first.

| Time | Beat | Do this | Say this |
| --- | --- | --- | --- |
| 0:00 | Hook | Landing page: live counters, journey strip | "5,000+ government schemes, and the people they're for still miss out. Most tools stop at 'you are eligible'. Haqdar is built for what comes after." |
| 0:10 | Voice question (F28) | Tap the big mic and read Sunita's line: *"मैं उत्तर प्रदेश की 42 साल की विधवा हूँ, खेत में मज़दूरी करती हूँ, बीपीएल कार्ड है, दो बेटियाँ हैं। मुझे कौन सी योजनाएँ मिल सकती हैं?"* | "She speaks Hindi. Rules decide eligibility; the AI only explains, and every claim links the official page." |
| 0:25 | Result | Under "Try a story", tap **Sunita** (the story bar appears). Point at the ₹/year banner and one card's reasons | "Each verdict gives its reason: income within the limit, BPL household, widow." |
| 0:35 | Clash (F17) | Scroll to the **⚠ You can't take both** panel | "Two pensions can't be combined. Haqdar picks the better one and quotes the official rule that says so." |
| 0:45 | Document unlock (F16) | Tap the **📄 Documents** tab. Aadhaar, ration card and passbook are already ticked | "One income certificate unlocks N more schemes, worth ₹X a year. It also tells her where to get it: the tehsil or e-District portal." |
| 0:55 | Plan (F15) | Story bar → **Plan** | "This is a dated to-do list, not a list of schemes. Week 1: get the certificate. Week 2: apply before the deadline. One tap gives her the PDF, all deadlines in her calendar, and a WhatsApp share with no personal data." Tap **🔊 Read my plan aloud** for 2 seconds. |
| 1:10 | Future (F18) | Story bar → **Future** | "Her 9-year-old turns 10 next year, and a girl-child scheme closes for her then, so she should apply now. At 60, Sunita qualifies for the old-age pension." |
| 1:25 | Scam check (F21) | Story bar → **Scam check** (the forward is pre-filled) → **Check** | "A fake 'widow pension' forward: a look-alike gov.in link, a ₹99 fee and an OTP request. 🔴 Likely scam. 'Warn your family' turns it into a message she can forward back." |
| 1:40 | Rejection + RTI (F19, F20) | Story bar → **Rejected?** (the SMS is pre-filled) → **Explain the reason** → **File an RTI** | "The SMS says her income certificate wasn't accepted. Haqdar explains why and how to fix it. If nobody replies, it drafts an RTI application under Section 6(1), addressed to the department, with her name left blank for her to fill in." |
| 1:55 | Close | Back to the landing page | "From 'I don't know what I'm owed' to 'money received'. Free, voice-first, private: we never store her name, phone or Aadhaar." |

## What can go wrong

- **Cold start.** Free tiers sleep. Hit `/health` and load Sunita's result once, about 2 minutes before you go on.
- **No clash panel.** The clash panel only appears when the live data has a conflict for this profile. That
  depends on `python -m ingest.conflicts` having run. Otherwise, say the line over the **Ravi** story (two
  scholarships) or skip the beat.
- **Voice is slow.** Typing the same sentence into the chat box works just as well.
- **Network dies.** Open Sunita's result once before the demo. With no network, the result page shows
  "📴 Offline result", which you can turn into a talking point (F25).
