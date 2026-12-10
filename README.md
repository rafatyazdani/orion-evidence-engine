# orion-evidence-engine

> The evidence-ingestion front-end to [`maturity-scoring-engine`](https://github.com/rafatyazdani/maturity-scoring-engine). Point it at real artifacts — policies, audit reports, config exports — and it reads them with Claude and produces the scored JSON the scoring engine turns into a weighted maturity report. **No interviews. No manual sliders.**

[![License](https://img.shields.io/badge/License-Apache_2.0-blue.svg)](LICENSE)
[![Python](https://img.shields.io/badge/Python-3.10%2B-blue)](https://python.org)
[![Frameworks](https://img.shields.io/badge/Frameworks-NIST%20CSF%202.0%20%7C%20CIS%20v8%20%7C%20ISO%2027001-green)]()
[![LLM](https://img.shields.io/badge/LLM-Claude%20tool%20use-8A2BE2)]()

---

## Why this exists

[`maturity-scoring-engine`](https://github.com/rafatyazdani/maturity-scoring-engine) scores a security program against NIST CSF 2.0, CIS Controls v8, and ISO/IEC 27001:2022 — but its v1 inputs are entered **by hand** (Streamlit sliders or a hand-authored JSON file). That is the exact weakness every maturity assessment has: the numbers are an assessor's opinion typed into a spreadsheet.

`orion-evidence-engine` closes that gap. It is the **"read your environment instead of asking you to describe it"** step. You hand it the evidence an organization already has; it reads the corpus, scores each framework domain against a calibrated rubric using **Claude tool use** (so the model must return structured numbers, not prose), and writes a JSON file in the precise shape the scoring engine already consumes.

```
   evidence (PDF / JSON / TXT / MD / CSV / LOG)
                  │
                  ▼
   ┌───────────────────────────────┐
   │  orion-evidence-engine        │   ← this repo
   │  ingest → Claude tool-use      │
   │  score per framework domain    │
   └───────────────────────────────┘
                  │  orion_scores.json
                  ▼
   ┌───────────────────────────────┐
   │  maturity-scoring-engine      │   scorer.py --all --json orion_scores.json
   │  weight → gap-analyze → report │
   └───────────────────────────────┘
                  │
                  ▼
        weighted maturity report (Markdown)
```

This is the realization of the v1 → v2 step staked publicly in the scoring engine's README. The two repos are deliberately separate concerns: **Orion ingests and scores; the scoring engine weights, gap-analyzes, and reports.** They are joined by a stable JSON contract, not merged into one tool.

> **Note on scope.** Orion ingests *document and export evidence* via an LLM. A complementary, later-phase ingestion path — pulling live telemetry directly from **AWS Config / Security Hub via `boto3`** — is tracked on the scoring engine's roadmap. Orion is the document-evidence front-end; the `boto3` path is the live-telemetry front-end. Both feed the same scorer.

---

## What it does

- **Ingests** PDFs, JSON, plain text, Markdown, CSV, and logs into a single annotated evidence corpus (`ingest/loader.py`), with context-size guarding and truncation warnings.
- **Scores** each framework domain with Claude **tool use** (`tool_choice={"type": "any"}`) against a strict CMM-aligned rubric (`evaluate/evaluator.py`). The model is forced to return one numeric score (1.0–5.0) per domain plus a one-sentence rationale — it cannot answer in free text.
- **Emits** a JSON file whose structure matches `maturity-scoring-engine/scorer.py` byte-for-byte (`{"scores": {...}}` for NIST/CIS, plus `clause_scores` for ISO).
- **Hands off** with the exact command to run next printed on completion.

The scoring rubric is intentionally conservative: score 1.0 when evidence gives no signal, and only assign ≥4.0 when the evidence clearly shows measurement/KPIs/metrics-driven management — no charitable rounding.

---

## Quick Start

```bash
git clone https://github.com/rafatyazdani/orion-evidence-engine.git
cd orion-evidence-engine

python -m venv venv
venv\Scripts\Activate.ps1          # Windows
# source venv/bin/activate         # Mac/Linux

pip install -r requirements.txt

# Add your Anthropic API key
cp .env.example .env               # then edit .env and set ANTHROPIC_API_KEY
```

Run it against one or more evidence files:

```bash
python main.py \
  --evidence policy.pdf audit_report.json soc2_section4.txt \
  --org "Acme Corp" \
  --assessor "Rafat Yazdani, CISSP" \
  --framework all \
  --output orion_scores.json
```

Then feed the result straight into the scoring engine:

```bash
python ../maturity-scoring-engine/engine/scorer.py \
  --all --json orion_scores.json --output reports/
```

`--framework` accepts `nist_csf`, `cis_v8`, `iso_27001`, or `all` (default). `--model` overrides the Claude model (default: `claude-sonnet-4-6`).

---

## Repository structure

```
orion-evidence-engine/
├── main.py                     # CLI: ingest → evaluate → write scores JSON
├── ingest/
│   └── loader.py               # PDF/JSON/TXT/MD/CSV/LOG → annotated corpus
├── evaluate/
│   └── evaluator.py            # Claude tool-use scoring per framework
├── frameworks/
│   ├── nist_csf.py             # NIST CSF 2.0 functions & sub-domains
│   ├── cis_controls.py         # CIS Controls v8
│   └── iso_27001.py            # ISO/IEC 27001:2022 Annex A + clauses
├── .env.example
├── requirements.txt
└── README.md
```

The framework definitions here are kept schema-compatible with the matching modules in `maturity-scoring-engine` so the emitted JSON drops straight into the scorer.

---

## Output contract

```json
{
  "org": "Acme Corp",
  "assessor": "Rafat Yazdani, CISSP",
  "nist_csf": { "scores": { "GOVERN": { "policy_governance": 2.5, ... }, ... } },
  "cis_v8":   { "scores": { "CIS01": 2.5, "CIS05": 2.0, ... } },
  "iso_27001": {
    "scores": { "A5_org": { ... }, ... },
    "clause_scores": { "C4": 2.0, ... }
  }
}
```

This is exactly the input format documented in the scoring engine's README — Orion just produces it from evidence instead of from a human.

---

## Related artifacts in the portfolio

- **Consumes into:** [`maturity-scoring-engine`](https://github.com/rafatyazdani/maturity-scoring-engine) — weights these scores, runs gap analysis, and renders the board-ready report. Start there to see the downstream output.
- **AI-specific governance** (a parallel track, not enterprise security maturity): [`ai-governance-toolkit`](https://github.com/rafatyazdani/ai-governance-toolkit).
- **The cloud controls** whose evidence Orion often reads: [`cloud-security-governance`](https://github.com/rafatyazdani/cloud-security-governance).
- Maturity scores ultimately calibrate the FAIR inputs in [`cyber-risk-quantification`](https://github.com/rafatyazdani/cyber-risk-quantification) and the production [`CRQ-Dashboard`](https://github.com/rafatyazdani/CRQ-Dashboard).

---

## License

Apache 2.0 — free to use, adapt, and deploy in commercial contexts with attribution.

---

**Built by Rafat Yazdani** — CPA · CISSP · CISA · CCSK · AWS Certified
Security Strategy & Cyber Risk Quantification — Accenture Security

> Methodology backbone: **CRQ-F Framework** (Cyber Risk Quantification — Financial). Phase 1 — Data Calibration (evidence-derived maturity scores feed FAIR input calibration).
> Portfolio overview: [github.com/rafatyazdani](https://github.com/rafatyazdani) — Methodology · Quantification math · Consulting products · Governance & maturity · Operations · Board output.
