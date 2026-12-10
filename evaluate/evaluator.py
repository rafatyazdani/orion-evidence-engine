"""
Evaluator — sends evidence to Claude and collects structured maturity scores
for each framework domain using tool use.

Each public function returns a dict that directly matches the structure
expected by maturity-scoring-engine/scorer.py for that framework.
"""

import anthropic

from frameworks import cis_controls, iso_27001, nist_csf

_SYSTEM = """\
You are an expert cybersecurity maturity assessor with deep knowledge of NIST CSF 2.0,
CIS Controls v8, and ISO/IEC 27001:2022.

Your job is to analyze evidence artifacts submitted by an organization and assign
a maturity score (1.0–5.0) to each specified security domain or control.

Maturity scale (CMM-aligned):
  1.0–1.9  Initial      — ad-hoc, undocumented, reactive; no formal process
  2.0–2.9  Developing   — some documentation, inconsistently applied
  3.0–3.9  Defined      — documented, standardized processes deployed org-wide
  4.0–4.9  Managed      — measured, monitored with KPIs; metrics-driven management
  5.0      Optimizing   — continuously improving, automated, predictive capabilities

Scoring rules:
- Base your score solely on what the evidence demonstrates — do not infer capability
  from the absence of negative findings.
- Score 1.0 when the evidence provides no signal for a domain.
- Only assign ≥4.0 when the evidence clearly shows measurement, KPIs, or metrics-driven
  management; do not round up charitably.
- Use one decimal place of precision (e.g. 2.5, 3.0, 3.5).
- Always call the provided tool to submit your scores — do not output plain text.
"""


def _build_tool(name: str, description: str, score_keys: list[str], labels: dict[str, str]) -> dict:
    """Return a tool definition whose input schema contains one numeric score per key."""
    score_props = {
        key: {
            "type": "number",
            "description": f"{labels[key]} — score 1.0–5.0",
        }
        for key in score_keys
    }
    rationale_props = {key: {"type": "string"} for key in score_keys}

    return {
        "name": name,
        "description": description,
        "input_schema": {
            "type": "object",
            "properties": {
                **score_props,
                "rationale": {
                    "type": "object",
                    "description": "One-sentence justification for each score.",
                    "properties": rationale_props,
                },
            },
            "required": score_keys,
        },
    }


def _call(client: anthropic.Anthropic, model: str, user_msg: str, tool: dict) -> dict:
    """Call Claude with tool_choice=any and return the tool_use input dict."""
    response = client.messages.create(
        model=model,
        max_tokens=2048,
        system=_SYSTEM,
        tools=[tool],
        tool_choice={"type": "any"},
        messages=[{"role": "user", "content": user_msg}],
    )
    for block in response.content:
        if block.type == "tool_use":
            return block.input
    raise RuntimeError(
        f"Claude returned no tool_use block. Stop reason: {response.stop_reason}. "
        f"Content: {response.content}"
    )


def _domain_prompt(evidence: str, framework_name: str, domain_label: str,
                   domain_description: str, subdomains: dict) -> str:
    sd_lines = "\n".join(
        f"  - {key}: {sd['label']}" for key, sd in subdomains.items()
    )
    return (
        f"Evidence corpus:\n\n{evidence}\n\n"
        f"---\n"
        f"Framework: {framework_name}\n"
        f"Domain: {domain_label}\n"
        f"Domain description: {domain_description}\n\n"
        f"Score each of the following sub-domains based on the evidence above:\n"
        f"{sd_lines}\n\n"
        f"If the evidence does not address a sub-domain, score it 1.0."
    )


# ── NIST CSF 2.0 ─────────────────────────────────────────────────────────────

def evaluate_nist_csf(client: anthropic.Anthropic, evidence: str, model: str) -> dict:
    """Returns {\"scores\": {\"GOVERN\": {...}, ...}} matching scorer.py input."""
    scores = {}

    for fn_key, fn_def in nist_csf.FUNCTIONS.items():
        subdomains = fn_def["subdomains"]
        sd_keys = list(subdomains.keys())
        sd_labels = {k: v["label"] for k, v in subdomains.items()}

        tool = _build_tool(
            name="submit_scores",
            description=f"Submit maturity scores for NIST CSF {fn_def['label']} function",
            score_keys=sd_keys,
            labels=sd_labels,
        )
        user_msg = _domain_prompt(
            evidence=evidence,
            framework_name=nist_csf.FRAMEWORK_NAME,
            domain_label=fn_def["label"],
            domain_description=fn_def["description"],
            subdomains=subdomains,
        )

        print(f"  [nist_csf] Scoring {fn_key} ({fn_def['label']})...")
        result = _call(client, model, user_msg, tool)
        scores[fn_key] = {k: float(result[k]) for k in sd_keys}

    return {"scores": scores}


# ── CIS Controls v8 ──────────────────────────────────────────────────────────

def evaluate_cis_v8(client: anthropic.Anthropic, evidence: str, model: str) -> dict:
    """Returns {\"scores\": {\"CIS01\": float, ...}} matching scorer.py input."""
    ctrl_keys = list(cis_controls.CONTROLS.keys())
    ctrl_labels = {k: v["label"] for k, v in cis_controls.CONTROLS.items()}

    tool = _build_tool(
        name="submit_scores",
        description="Submit maturity scores for all 18 CIS Controls v8",
        score_keys=ctrl_keys,
        labels=ctrl_labels,
    )

    sd_lines = "\n".join(
        f"  - {k}: {cis_controls.CONTROLS[k]['label']} (IG{cis_controls.CONTROLS[k]['ig']})"
        for k in ctrl_keys
    )
    user_msg = (
        f"Evidence corpus:\n\n{evidence}\n\n"
        f"---\n"
        f"Framework: {cis_controls.FRAMEWORK_NAME}\n\n"
        f"Score each of the 18 CIS Controls based on the evidence above:\n"
        f"{sd_lines}\n\n"
        f"If the evidence provides no signal for a control, score it 1.0."
    )

    print("  [cis_v8] Scoring all 18 controls...")
    result = _call(client, model, user_msg, tool)
    return {"scores": {k: float(result[k]) for k in ctrl_keys}}


# ── ISO/IEC 27001:2022 ────────────────────────────────────────────────────────

def evaluate_iso_27001(client: anthropic.Anthropic, evidence: str, model: str) -> dict:
    """
    Returns {\"scores\": {\"A5_org\": {...}, ...}, \"clause_scores\": {\"C4\": float, ...}}
    matching scorer.py input.
    """
    annex_scores: dict = {}

    # Annex A — one call per control theme
    for theme_key, theme_def in iso_27001.ANNEX_A.items():
        subdomains = theme_def["subdomains"]
        sd_keys = list(subdomains.keys())
        sd_labels = {k: v["label"] for k, v in subdomains.items()}

        tool = _build_tool(
            name="submit_scores",
            description=f"Submit maturity scores for ISO 27001 {theme_def['label']}",
            score_keys=sd_keys,
            labels=sd_labels,
        )
        user_msg = _domain_prompt(
            evidence=evidence,
            framework_name=iso_27001.FRAMEWORK_NAME,
            domain_label=theme_def["label"],
            domain_description=theme_def["description"],
            subdomains=subdomains,
        )

        print(f"  [iso_27001] Scoring {theme_key} ({theme_def['label']})...")
        result = _call(client, model, user_msg, tool)
        annex_scores[theme_key] = {k: float(result[k]) for k in sd_keys}

    # Clauses 4–10 — single call
    clause_keys = list(iso_27001.CLAUSES.keys())
    clause_labels = {k: v["label"] for k, v in iso_27001.CLAUSES.items()}

    clause_tool = _build_tool(
        name="submit_scores",
        description="Submit maturity scores for ISO 27001 management system clauses 4–10",
        score_keys=clause_keys,
        labels=clause_labels,
    )
    clause_lines = "\n".join(
        f"  - {k}: {iso_27001.CLAUSES[k]['label']}" for k in clause_keys
    )
    clause_msg = (
        f"Evidence corpus:\n\n{evidence}\n\n"
        f"---\n"
        f"Framework: {iso_27001.FRAMEWORK_NAME}\n"
        f"Section: Management System Clauses 4–10\n\n"
        f"Score each clause based on how well the evidence demonstrates conformance:\n"
        f"{clause_lines}\n\n"
        f"If the evidence provides no signal for a clause, score it 1.0."
    )

    print("  [iso_27001] Scoring management system clauses 4–10...")
    clause_result = _call(client, model, clause_msg, clause_tool)

    return {
        "scores": annex_scores,
        "clause_scores": {k: float(clause_result[k]) for k in clause_keys},
    }
