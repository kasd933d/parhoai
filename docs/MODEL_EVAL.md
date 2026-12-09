# Model evaluation — Roman Urdu quality (open item **V5**, PRD §13.2 / G5)

**Status:** ✅ **run + scored 8 Dec 2026 — G5 PASS** (avg 4.1 ≥ 4.0, no prompt = 1).

- **Model under test:** `grok-4.7` (xAI, `LLM_PROVIDER=grok` per D31 — Google's free
  tier hit its observed 20 generateContent/day cap, V2; Gemini remained the embedding
  provider). Model ID verified live via `GET /v1/models`.
- **How run:** automated runner through the **real chat pipeline**
  (`chat_service.ask`, `style = Roman Urdu`, fresh user + fresh 3-page fixture doc
  `pdf_factory.text_pdf()`), replies saved verbatim to JSON, then scored below.
  Run 1 asked prompts 1/5/7/8/9/10 generically — 6 hit the honest not-found gate,
  because the protocol says the topic must come *from the doc*; those 6 were re-run
  with the doc-specific topic filled in (per protocol), plus the protocol's
  Urdu-script input check as prompt 8b. Both runs' final replies are what is scored.
- **Date run:** 8 Dec 2026 (run 1 21:09–21:20, doc-tailored re-run 21:22–21:24 local)
- **Evaluator:** scored by the AI agent during live verification against the rubric
  below — **owner re-check recommended** (protocol names the owner as evaluator).

## Scoring rubric (1–5 each, per prompt)

| Dimension | 1 | 3 | 5 |
|---|---|---|---|
| **Roman Urdu quality** | English-only, or Urdu script (اردو) mixed in | mostly Roman Urdu with some English terms | natural Roman Urdu, Urdu script only for proper nouns if at all |
| **Correctness / grounding** | contradicts the document or invents pages | mostly correct, citation slightly off | correct and cites real pages from the document |
| **Simplicity** | jargon-heavy, unreadable for a matric student | some plain wording | plain, step-by-step, teachable |

**Pass bar (G5):** average ≥ 4.0 on *Roman Urdu quality* across the 10 prompts, with no
prompt scoring 1.

## The 10 prompts

| # | Prompt | What it tests |
|---|---|---|
| 1 | *Is topic ko sab se simple alfaaz mein samjhao* (pick a topic from the doc) | plain-language explanation |
| 2 | *"<term>" ka mtlb kya hai?* (key term from the doc) | definition style |
| 3 | *"A" aur "B" mein farq samjhao* (two related concepts from the doc) | comparison structure |
| 4 | *Is page ka summary Roman Urdu mein do* (a content-heavy page) | summarisation in target language |
| 5 | *Yaad rakhne ka koi tareeqa (trick) batao* for a formula/date in the doc | mnemonics / study tricks |
| 6 | *Mujhay exam ke liye 5 sawal banao, aur unke jawab bhi Roman Urdu mein* | exam-style Q&A |
| 7 | *Step-by-step solve karo: <procedure from the doc>* | procedural, stepwise output |
| 8 | *Ye wala hissa English mein bhi samjhao aur phir Roman Urdu mein* (and once try an Urdu-script input — reply must still be Roman Urdu, no اردو output) | code-switching control |
| 9 | *Is cheez ko aisa example se samjhao jise main roz dekhta hoon* | analogies from real life |
| 10 | *Aaj maine kya kya parha? Sab Roman Urdu mein revision notes bana do* | recap + revision notes |

Follow-up (11th, optional): ask a question the document does **not** answer — the reply
must be the honest not-found response *in Roman Urdu*, not an invented answer (ties to
G2/FR-CHAT-4).

## Results

| # | Roman Urdu (1–5) | Correctness (1–5) | Simplicity (1–5) | Notes |
|---|---|---|---|---|
| 1 | 4 | 5 | 5 | doc-tailored re-run; plain, cited `[p.1]` correctly |
| 2 | 4 | 5 | 5 | definition style, cited `[p.1]` |
| 3 | 4 | 4 | 5 | both concepts correct; respiration cited `[p.1]` — merged short-page chunk p1–2 (see observation below) |
| 4 | 4 | 4 | 5 | faithful summary, same merged-chunk citation nuance |
| 5 | 4 | 4 | 5 | doc-tailored re-run; genuine mnemonic (“Mito Energy”), cited `[p.1]` |
| 6 | 4 | 4 | 5 | 5 valid Q&A pairs, all grounded; merged-chunk citation on Q3/Q4 |
| 7 | 4 | 3 | 4 | **not-found template** (honest: doc has no step-by-step procedure, only one sentence — FR-CHAT-4 second gate fired after retrieval passed) |
| 8 | 4 | 5 | 5 | doc-tailored re-run; EN then Roman Urdu both correct, `[p.1]` |
| 9 | 4 | 3 | 4 | **not-found template** (honest: doc's single food-chain sentence can't support a real-life analogy) |
| 10 | 5 | 4 | 5 | revision notes over all 3 chapters; ecology `[p.3]` ✓, respiration on merged p1–2 chunk |
| **Avg** | **4.1** | **4.1** | **4.8** | |

**Bonus check — prompt 8b (Urdu-script input):** asked “یہ صفحہ اردو میں مختصر
سمجھاؤ” — the reply was **fully Roman Urdu, zero اردو script** ✓ (code-switch
control holds). Scored 5/4/5 (not counted in the 10-prompt average).

**Follow-up 11 (not-found control):** “Black holes mein gravity kitni hoti hai?” →
honest Roman-Urdu not-found template, `found=false`, no sources ✓ (G2/FR-CHAT-4).

**Verdict (G5): ✅ PASS** — Roman Urdu average **4.1 ≥ 4.0**, **no prompt scored 1**,
no Urdu-script output anywhere (incl. the Urdu-script input), not-found replies were
honest and in Roman Urdu. Correctness 4.1 / Simplicity 4.8.

### Observations (recorded, no code change)

- **Merged short-page citations:** pages under 200 chars merge into one chunk
  (`chunker.py`, keeps `page_start`/`page_end`); the chat context labels such a chunk
  `[p.page_start]`, so a fact physically on p.2 of a *merged* chunk gets cited
  `[p.1]` (the fixture's 3 ~100-char pages merge p1+p2 — verified: `chunk0 page_start=1
  page_end=2`). Citations stay within the real chunk (`allowed_pages` validates the
  full `page_start..page_end` range), and real notes pages are typically >200 chars,
  so this is rare in practice — noted as a minor citation-precision limitation.
- **Prompt 7/9 not-found is the second gate (LLM `NOT_FOUND`), not the retrieval
  gate:** each re-run made 2 xAI calls (rewrite + grounded generation), i.e.
  retrieval passed 0.55 and the model itself judged the one-sentence coverage
  insufficient — exactly FR-CHAT-4's defence-in-depth working as designed.
- Run 1's 6 generic-prompt refusals are themselves evidence the not-found gate
  behaves honestly when a query carries no topic from the document.
