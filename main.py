#!/usr/bin/env python3
"""
orion-evidence-engine
---------------------
Ingests evidence artifacts (PDFs, text, JSON) and uses Claude to evaluate
them against NIST CSF 2.0, CIS Controls v8, and/or ISO/IEC 27001:2022,
producing a scored JSON file ready for maturity-scoring-engine/scorer.py.

Usage:
    python main.py --evidence policy.pdf audit_report.json notes.txt \\
                   --org "Acme Corp" \\
                   --assessor "Rafat Yazdani, CISSP" \\
                   --framework all \\
                   --output scores.json

    python main.py --evidence security_review.pdf \\
                   --org "Acme Corp" \\
                   --framework iso_27001 \\
                   --output iso_scores.json
"""

import argparse
import json
import os
import sys

import anthropic
from dotenv import load_dotenv

from evaluate.evaluator import evaluate_cis_v8, evaluate_iso_27001, evaluate_nist_csf
from ingest.loader import load_evidence

load_dotenv()

_DEFAULT_MODEL = "claude-sonnet-4-6"

_EVALUATORS = {
    "nist_csf":  evaluate_nist_csf,
    "cis_v8":    evaluate_cis_v8,
    "iso_27001": evaluate_iso_27001,
}


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Evaluate evidence artifacts against security frameworks using Claude."
    )
    parser.add_argument(
        "--evidence",
        nargs="+",
        required=True,
        metavar="FILE",
        help="One or more evidence files (PDF, TXT, JSON, MD, CSV, LOG).",
    )
    parser.add_argument(
        "--org",
        default="",
        help="Organization name (written into the output JSON).",
    )
    parser.add_argument(
        "--assessor",
        default="",
        help="Assessor name (written into the output JSON).",
    )
    parser.add_argument(
        "--framework",
        choices=[*_EVALUATORS.keys(), "all"],
        default="all",
        help="Framework(s) to evaluate. Default: all.",
    )
    parser.add_argument(
        "--output",
        metavar="FILE",
        default="orion_scores.json",
        help="Output JSON file path. Default: orion_scores.json.",
    )
    parser.add_argument(
        "--model",
        default=_DEFAULT_MODEL,
        help=f"Claude model ID. Default: {_DEFAULT_MODEL}.",
    )
    args = parser.parse_args()

    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        print("Error: ANTHROPIC_API_KEY environment variable is not set.", file=sys.stderr)
        print("Copy .env.example to .env and add your key, or export it directly.", file=sys.stderr)
        sys.exit(1)

    client = anthropic.Anthropic(api_key=api_key)

    print(f"[orion] Loading {len(args.evidence)} evidence file(s)...")
    evidence = load_evidence(args.evidence)
    print(f"[orion] Evidence corpus: {len(evidence):,} chars")

    frameworks_to_run = list(_EVALUATORS.keys()) if args.framework == "all" else [args.framework]

    output: dict = {
        "org": args.org or "Unknown Organization",
        "assessor": args.assessor or "Unknown Assessor",
    }

    for fw in frameworks_to_run:
        print(f"\n[orion] Evaluating {fw}...")
        output[fw] = _EVALUATORS[fw](client, evidence, args.model)
        print(f"[orion] {fw} done.")

    with open(args.output, "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2)

    print(f"\n[orion] Scores written to {args.output}")
    print(f"[orion] Run scorer.py with: python scorer.py --all --json {args.output}")


if __name__ == "__main__":
    main()
