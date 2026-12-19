# Pitch deck: 10 slides

Content for each slide. Each number has a source or a reproducible command; items in ⟨…⟩ still need filling in.

---

## 1. Haqdar AI: *Hakk se, apni yojana*

From "I don't know what I'm owed" to "money received". A free, voice-first assistant that finds the government
schemes a family qualifies for, then plans, documents, tracks and escalates until the money arrives.

## 2. The problem

- **5,204 schemes** are listed on myScheme.gov.in, central plus all 36 states and UTs (myScheme search total,
  28 Nov 2026). Most are written in English, often as PDFs.
- The people they're for are farmers, widows, labourers and first-generation students. They lose out at every
  step: finding the scheme, getting one missing certificate, meeting a 3-week portal window, understanding a
  rejection SMS, or spotting a fake forward.
- ⟨Add one official statistic with its source, e.g. a CAG / ministry figure on unspent scheme funds or
  beneficiary shortfall. Verify it before using it.⟩

## 3. Why existing tools stop at discovery

- Official portals and scheme search answer "which schemes exist?" and "am I eligible?".
- Field-agent models help with documents, but they need a person on the ground.
- What nobody automates: **what to do first, which certificate unlocks the most money, which schemes clash,
  what opens next year, why you were rejected, and how to escalate.** (These are features, not a comparison with
  any named product.)

## 4. The journey

Discover → Plan → Documents → Apply → Track → Escalate. Each step is one screen, works by voice in 12 languages,
and links the official source.

## 5. Five hero features

1. **Haqdar Plan:** a dated, week-by-week to-do list: documents first, then applications by deadline. Comes with
   a PDF, a calendar file and a WhatsApp share.
2. **Document Unlock Map:** "one income certificate away from ₹38,000 a year", with where to get it.
3. **Benefit Stacking Optimizer:** finds schemes that exclude each other and picks the best combination
   (branch-and-bound), quoting the official rule.
4. **Future Forecast:** what opens or closes for each family member over the next 5 years, plus "what if"
   life events.
5. **Fight for the money:** a rejection decoder, an escalation ladder with the RTI application drafted, and
   Scam Shield for forwards, links and screenshots.

## 6. Architecture

- **Rules decide, AI explains:** a deterministic rule engine over structured criteria; the LLM only explains and
  must cite a retrieved official chunk.
- Hybrid retrieval (vector + BM25 + reranker) with cross-lingual rewriting; self-check removes unsupported claims.
- Offline passes: criteria, documents, conflicts, portal windows. A TypeScript port of the rule engine gives
  verdicts offline (100% parity with Python on 7,020 checks).
- Diagram: README → Architecture.

## 7. Evaluation

| | Recall@5 | Faithfulness | Trick questions refused | Eligibility accuracy |
| --- | --- | --- | --- | --- |
| Live (5,266 schemes, 15 Dec 2026) | 85% | 100% | 10/10 | 54% → fixed (98% with drafted rules) |
| Offline regression | 95% | n/a | 10/10 | 98% (60/61) |

The live eligibility bug was a nightly pass overwriting hand-drafted rules; it is fixed in this release. Fill in
the re-run: ⟨live eligibility after `apply-drafts`⟩.

## 8. Privacy

We never store a name, phone number or Aadhaar. Photos are read in memory and never saved. The tracker and plan
stay on the phone. WhatsApp numbers are stored only as a keyed hash. Dashboards show only groups of 10 or more
people.

## 9. Cost

**₹0** on free tiers (Vercel, Supabase, Upstash, Gemini free tier, self-hosted embeddings). At paid Gemini
prices: **$0.43 (≈ ₹36) per 1,000 queries**, measured on the eval run. Eligibility itself is a database query and
costs no LLM call.

## 10. Impact potential and team

- One CSC operator screens a village with Helper mode. The dashboard shows the panchayat ₹ unclaimed per year,
  the top schemes to run camps for, and the documents to arrange.
- Next: API Setu official feed, more states' portal windows, and NGO pilots. ⟨pilot partner, if any⟩
- Team: ⟨names and roles⟩

*Unofficial assistant. Final eligibility is decided by the department. Data: myScheme.gov.in, Govt. of India.*
