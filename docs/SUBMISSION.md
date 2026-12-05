# Hackathon submission text blocks (PRD §21)

> **[VERIFY]** The official rules, deadline, judging criteria and required submission
> fields of "Build Your First AI App 2026" (Yasir Insights) are still unconfirmed
> (open item **V1**). When the owner copies the official requirements into
> [`VERIFICATION_LOG.md`](VERIFICATION_LOG.md), reconcile this file against them —
> nothing below is assumed to be an official rule.

All text blocks below are ready to paste. Items marked ⏳ need the owner or a
deployed instance.

---

## Project title

**ParhoAI — Your Personal AI Study Assistant**

## Short description (≤ 280 chars)

> ParhoAI turns your PDFs into an AI tutor: page-cited answers, summaries, quizzes and
> Roman Urdu explanations — grounded in your own notes.

(≈ 140 chars)

## Problem statement (§2 condensed to 3 sentences)

> Students cannot efficiently understand, revise and self-test on their own study
> documents: exam material is too long to digest, and there is no quick way to practise
> exactly what the teacher assigned. Existing AI chatbots make this worse — they
> hallucinate, cannot be verified against the student's actual syllabus, and answer only
> in English, which is hard to follow for students who think in Urdu. ParhoAI fixes this
> by grounding every answer in the student's own uploaded PDF, citing the exact page it
> came from, and explaining in Roman Urdu or simple English on request.

## Solution (§3 + feature list)

> **Vision: "Upload your notes. Understand them. Test yourself. Pass."**
>
> ParhoAI behaves like a patient personal teacher who has read your notes. Upload a PDF
> and it becomes: a **grounded chat tutor** whose every factual answer cites the exact
> page (and honestly says "not in this document" when the answer is absent), a
> **summariser** (structured notes, simple-language mode, revision notes), a **quiz
> generator** (up to 30 MCQs with difficulty levels, scoring and explanations), and a
> **study mode** (topic-by-topic mastery tracking that tells you what to revise next) —
> with **Roman Urdu / simple English** explanations throughout, a dashboard of weak
> topics, and per-account data isolation.

## AI implementation explanation

One page lives in the README — **"How the AI works"** (RAG pipeline diagram, chunking,
embeddings, prompts, hallucination controls, provider abstraction, failure handling).
Summary for the form:

> RAG over the user's own PDF: pypdf extraction → page-aware ~1,000-char chunks (never
> spanning pages, so citations are exact) → Gemini embeddings (768-dim) → cosine top-5
> retrieval with a similarity gate that refuses to call the LLM at all when the document
> doesn't contain the answer → grounded prompt with untrusted-context rules and
> `[p.N]` citation markers, validated against retrieved pages before display. Provider
> abstraction (Gemini ↔ Groq ↔ local) via protocols; retries, 30 s timeouts and per-user
> rate limits on every AI call; model IDs and keys live only in environment config.

## Working application (public URL)

⏳ Pending deploy (Streamlit Community Cloud) — needs the owner's hosting account.
Local run instructions are in the README. Backup plan for judging: demo video + local
run instructions (PRD §21 checklist).

## GitHub source

⏳ Pending: repo needs a remote (`git remote add` + push). History is clean and
milestone-layered (11 commits on `main`).

## Demo video (≈ 2:30)

⏳ Owner records after the live-AI pass. Script (PRD §21):

| Time | Beat |
|---|---|
| 0:00 | problem (15 s) |
| 0:15 | upload PDF and indexing (20 s) |
| 0:35 | ask question, show page citation + snippet (25 s) |
| 1:00 | ask something not in the document, show honest refusal (15 s) |
| 1:15 | Roman Urdu explanation (20 s) |
| 1:35 | summary + revision notes (15 s) |
| 1:50 | quiz + score + explanation (25 s) |
| 2:15 | study mode progress + tech/AI recap + GitHub link (15 s) |

Judging-friendly framing: lead with grounded answers + page citations + Roman Urdu;
show real failure handling; keep claims modest and verifiable.

## Screenshots

⏳ [`docs/screenshots/`](screenshots/) — required set and naming documented in that
folder; captures pending the live-UI pass.

## Personal contribution statement

⏳ **Owner writes this in their own words** (PRD §21): what you designed, decided,
tested, and learned. Also goes in the README section "Personal contribution".

## AI-assisted development disclosure

> This project was built with AI assistance: **Claude** drafted the PRD from the
> owner's idea, and **OpenCode** (AI coding agent) implemented the code, tests, CI and
> documentation milestone-by-milestone against that PRD — running the test suite, linter
> and dependency audit on every milestone and fixing failures before proceeding. The
> owner reviewed the plan, chose the architecture decisions in
> [`DECISIONS.md`](DECISIONS.md), and tested the app in the browser.
>
> ⏳ *Owner: add how you personally reviewed, tested and modified the code — required
> by PRD §21 before submission. Mirrored in the README.*

## Licence

⏳ **V12** — MIT proposed, owner decides.

## Open items before submitting

- [ ] V1: official rules/fields copied into `VERIFICATION_LOG.md`, this file reconciled
- [ ] Public URL tested from a different network/account
- [ ] Live-AI pass (`GOOGLE_API_KEY`) → V5, V10, live §18.5 rows
- [ ] Screenshots + demo video recorded
- [ ] Personal contribution + owner-review text written
- [ ] Repository pushed to GitHub; licence chosen (V12)
