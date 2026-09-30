"""Module 3: the judge - merge duplicates, verify claims, calibrate severity.

The lenses over-produce on purpose: the same bug shows up from several angles,
admin-only foot-guns get marked "high", and a few claims don't survive contact
with the code. One judge pass reads every finding next to the source and:

  1. clusters findings that share a root cause and keeps the best write-up,
  2. rejects claims the code contradicts,
  3. sets an honest severity with a fixed rubric.

Nothing is silently lost: rejected findings are saved (with the reason), and a
finding the judge forgets to mention is kept, unjudged.

    python -m lucid.judge runs/<file>.json [path/to/contracts]

writes runs/<file>-judged.json. Iterate on the prompt below as much as you like
- re-judging a saved run costs one call, not a whole new audit.
"""

import json
import sys
from pathlib import Path

from . import llm
from .codebase import load_codebase
from .schema import Finding

_SEVERITY_RANK = {"critical": 0, "high": 1, "medium": 2, "low": 3}

JUDGE_SYSTEM_PROMPT = """\
You are the senior judge of a smart-contract audit. Several independent \
reviewers each produced findings from a different angle. Many findings are \
duplicates, some are overstated, and a few are wrong. Your job is to cluster \
duplicates, verify claims against the code, and set an honest severity. \
You output ONLY a single JSON object."""

JUDGE_USER_PROMPT_TEMPLATE = """\
Below are {n} findings from independent reviewers, then the codebase.

# Step 1 - cluster duplicates
Two findings are duplicates if the same fix (the same lines of code) would \
address both, even if they describe different impacts or exploit stories, or \
one is broader than the other. Different flaws that need different fixes are \
NOT duplicates, even inside the same function. If a finding bundles several \
flaws and other findings each report one of them, put ALL of them in ONE \
cluster (a finding can only be in one cluster) and name every flaw in \
`reason`. Prefer fewer, larger clusters over near-duplicates: before you \
answer, compare the titles of your clusters and merge any two that describe \
the same bug. For each cluster pick `best`: the member with the most \
accurate, complete, verifiable write-up (right location, right mechanism, \
concrete exploit).

# Step 2 - verify
Check the best member's claim against the actual code (use the cited lines and \
the `// FILE:` markers). Reject a cluster when the code contradicts the claim, \
the exploit path is not reachable, or nothing a user or attacker can do leads \
to the stated impact. Do NOT reject merely because a bug needs a narrow \
condition. How many reviewers reported the same root cause is a signal, not \
proof - verify anyway.

# Step 3 - severity (honest, not generous)
- high: an unprivileged attacker or an ordinary user flow causes loss, theft \
or permanent locking of funds, with no unusual precondition.
- medium: the same kind of impact but needing a narrower, still realistic \
condition; or a protocol-breaking denial of service or accounting error \
without direct theft; or a trusted-admin action that unfairly harms users.
- low: needs a trusted role to misconfigure something with no attacker path \
(zero address, bad value); or depends on a precondition outside the \
protocol's control (proxy left uninitialised, exotic token behaviour, an \
unusual deployment mistake); or is cosmetic (events, naming).
Downgrade to match these definitions; never rate above what the evidence \
supports. When a precondition applies, state it in `condition`.
If a cluster combines effects of different severity, rate it by the most \
severe effect that is reachable WITHOUT a trusted-role mistake or an exotic \
precondition, and mention the weaker effects in `reason`. A flaw that \
triggers with ordinary parameters is not low just because a more extreme \
input also breaks it.

Think it through internally; do NOT include the reasoning in your output.

# Output format
Return ONLY this JSON object:
{{
  "clusters": [
    {{
      "members": [1, 5, 9],
      "best": 5,
      "verdict": "keep | reject",
      "severity": "high | medium | low",
      "condition": "precondition, or empty string",
      "reason": "one or two sentences"
    }}
  ]
}}
Every finding number from 1 to {n} must appear in exactly one cluster.

# Findings
{findings}

# Codebase
{codebase}
"""


def _render(findings: list[Finding]) -> str:
    blocks = []
    for i, f in enumerate(findings, start=1):
        blocks.append(
            f"[{i}] lens={f.lens or '?'}  severity={f.severity}\n"
            f"    title: {f.title}\n"
            f"    location: {f.location}\n"
            f"    description: {f.description[:900]}\n"
            f"    impact: {f.impact[:400]}"
        )
    return "\n\n".join(blocks)


def judge(findings: list[Finding], codebase: str) -> tuple[list[Finding], list[dict]]:
    """Return (kept, rejected). Never raises on a bad judge reply.

    If the judge call fails or returns garbage, every finding is returned
    unjudged rather than losing the run.
    """
    if not findings:
        return [], []

    prompt = JUDGE_USER_PROMPT_TEMPLATE.format(
        n=len(findings), findings=_render(findings), codebase=codebase
    )
    try:
        raw = llm.complete(JUDGE_SYSTEM_PROMPT, prompt, json_mode=True)
        clusters = llm.extract_json(raw)["clusters"]
        if not isinstance(clusters, list):
            raise ValueError("'clusters' is not a list")
    except Exception as err:  # noqa: BLE001 - keep the findings, report why
        print(f"[judge failed, returning findings unjudged: {err}]")
        return list(findings), []

    kept: list[Finding] = []
    rejected: list[dict] = []
    seen: set[int] = set()

    for c in clusters:
        try:
            members = []
            for m in c["members"]:
                m = int(m)
                if 1 <= m <= len(findings) and m not in seen:
                    members.append(m)
            if not members:
                continue
            seen.update(members)

            best_i = int(c.get("best", members[0]))
            if best_i not in members:
                best_i = members[0]
            best = findings[best_i - 1]

            lenses = list(dict.fromkeys(  # unique, in order
                findings[m - 1].lens for m in members if findings[m - 1].lens
            ))
            reason = str(c.get("reason", "")).strip()
            condition = str(c.get("condition") or "").strip()

            if str(c.get("verdict", "keep")).lower() == "reject":
                rejected.append(
                    {
                        "finding": best.model_dump(),
                        "members": members,
                        "reason": reason,
                    }
                )
                continue

            severity = str(c.get("severity", best.severity)).lower()
            if severity not in _SEVERITY_RANK:
                severity = best.severity
            note = f"{len(lenses) or 1} pass(es): {', '.join(lenses) or '?'}."
            if condition:
                note += f" Condition: {condition.rstrip('.')}."
            if reason:
                note += f" {reason}"
            kept.append(
                best.model_copy(
                    update={
                        "severity": severity,
                        "lens": ", ".join(lenses) or best.lens,
                        "judge_note": note,
                    }
                )
            )
        except (KeyError, TypeError, ValueError) as err:
            print(f"[judge: skipped a malformed cluster: {err}]")

    # Safety net: a finding the judge never mentioned is kept, not dropped.
    for i, f in enumerate(findings, start=1):
        if i not in seen:
            kept.append(
                f.model_copy(update={"judge_note": "Not judged (missing from judge output)."})
            )

    kept.sort(key=lambda f: _SEVERITY_RANK.get(f.severity, 99))
    return kept, rejected


def main() -> None:
    if len(sys.argv) < 2:
        print("usage: python -m lucid.judge runs/<file>.json [path/to/contracts]")
        return

    path = Path(sys.argv[1])
    data = json.loads(path.read_text(encoding="utf-8"))
    # A judged file keeps the pre-judge lens output in "raw_findings"; judging
    # again always starts from that, never from already-merged findings.
    findings = [Finding(**f) for f in (data.get("raw_findings") or data["findings"])]
    target = sys.argv[2] if len(sys.argv) > 2 else data["_meta"]["target"]

    print(f"Loading codebase from: {target}")
    codebase = load_codebase(target)
    print(f"Judging {len(findings)} finding(s)...\n")
    kept, rejected = judge(findings, codebase)

    # Judging a raw run -> <name>-judged.json; re-judging a judged run -> <name>-rejudged.json
    suffix = "-rejudged" if path.stem.endswith("-judged") else "-judged"
    out = path.with_name(path.stem + suffix + ".json")
    meta = dict(data["_meta"])
    base_mode = meta.get("mode", "").replace("-judged", "").replace("+judge", "")
    meta["mode"] = f"{base_mode}-judged"
    meta["input_findings"] = len(findings)
    out.write_text(
        json.dumps(
            {
                "_meta": meta,
                "findings": [f.model_dump() for f in kept],
                "rejected": rejected,
                "raw_findings": [f.model_dump() for f in findings],
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    print(f"=== {len(kept)} kept, {len(rejected)} rejected (from {len(findings)}) ===\n")
    for i, f in enumerate(kept, start=1):
        print(f"[{i}] {f.severity.upper():<6} {f.title}")
        print(f"       {f.location}")
        print(f"       {f.judge_note}")
    if rejected:
        print("\n--- rejected ---")
        for r in rejected:
            print(f"  - {r['finding']['title']}\n      {r['reason']}")
    print(f"\nSaved to: {out}")


if __name__ == "__main__":
    main()