# Model evaluation — Roman Urdu quality (open item **V5**, PRD §13.2 / G5)

**Status:** ⏳ pending `GOOGLE_API_KEY` — protocol and prompts below are ready; scores
are filled in after the live run. **Nothing in this file is a claimed result.**

- **Model under test:** `gemini-3.6-flash` (from `LLM_MODEL` in `.env`, verified V3)
- **How to run:** open the app, Chat page, ask each prompt against a ready document with
  `style = Roman Urdu` (or use the "explain" button), then score each response.
- **Date run:** ⏳
- **Evaluator:** owner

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
| 1 | ⏳ | ⏳ | ⏳ | |
| 2 | ⏳ | ⏳ | ⏳ | |
| 3 | ⏳ | ⏳ | ⏳ | |
| 4 | ⏳ | ⏳ | ⏳ | |
| 5 | ⏳ | ⏳ | ⏳ | |
| 6 | ⏳ | ⏳ | ⏳ | |
| 7 | ⏳ | ⏳ | ⏳ | |
| 8 | ⏳ | ⏳ | ⏳ | |
| 9 | ⏳ | ⏳ | ⏳ | |
| 10 | ⏳ | ⏳ | ⏳ | |
| **Avg** | ⏳ | ⏳ | ⏳ | |

**Verdict (G5):** ⏳ — fill in after the run; record any prompt where Urdu script
appeared or the answer left the document.
