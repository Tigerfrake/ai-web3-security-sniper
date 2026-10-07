"""Turn a run's findings into a readable markdown report.

For each finding the report shows the model's write-up, the REAL source lines it
points at (pulled from your files, not quoted by the model - see snippets.py),
the exploit steps, and, when poc.py has drafted one, a Foundry proof of concept
with exactly where to paste it and how to run it.

    python -m lucid.report runs/<file>.json [path/to/contracts]

rebuilds the report from a saved run without calling the model.
"""

import json
import re
import sys
from datetime import datetime
from pathlib import Path

from .schema import Finding
from .snippets import extract_snippets

_SEVERITY_RANK = {"critical": 0, "high": 1, "medium": 2, "low": 3}


def _fence(code: str, lang: str = "") -> str:
    """A fenced code block whose fence is longer than any backtick run inside."""
    longest = max((len(m) for m in re.findall(r"`+", code)), default=0)
    fence = "`" * max(3, longest + 1)
    return f"{fence}{lang}\n{code.rstrip()}\n{fence}"


def _cell(text: str) -> str:
    return " ".join(str(text).split()).replace("|", "\\|")


def _poc_label(f: Finding) -> str:
    if f.poc is None:
        return "-"
    if f.poc.placement == "none":
        return "none"
    kind = "existing file" if f.poc.placement == "existing_file" else "new file"
    return f"draft ({kind})"


def _poc_section(f: Finding) -> list[str]:
    poc = f.poc
    if poc is None:
        return []
    out = ["#### Proof of concept (draft: not compiled or run)", ""]
    if poc.placement == "none":
        out += [poc.instructions or "No test could be drafted for this finding.", ""]
        out += [f"> Warning: {w}" for w in poc.warnings] + ([""] if poc.warnings else [])
        return out

    if poc.placement == "existing_file":
        action = f"Add to the existing file `{poc.path}`" + (f", inside contract `{poc.contract}`" if poc.contract else "")
    else:
        action = f"Create a new file `{poc.path}`"
    out += [f"- **Where it goes:** {action}"]
    if poc.instructions:
        out += [f"- **Details:** {poc.instructions}"]
    if poc.run_command:
        out += [f"- **Run it:** `{poc.run_command}`"]
    out += [f"- **Chance it compiles as written:** {poc.confidence}", ""]
    if poc.assumptions:
        out += ["**Assumptions the model made:**", ""] + [f"- {a}" for a in poc.assumptions] + [""]
    out += [f"> Warning: {w}" for w in poc.warnings] + ([""] if poc.warnings else [])
    if poc.imports:
        out += ["**Imports to add (if missing):**", "", _fence("\n".join(poc.imports), "solidity"), ""]
    label = "Test code" if poc.placement == "new_file" else "Test function(s) to paste"
    out += [f"**{label}:**", "", _fence(poc.code, "solidity"), ""]
    return out


def _finding_section(i: int, f: Finding, target: Path) -> list[str]:
    out = [f'<a id="f{i}"></a>', "", f"### {i}. [{f.severity.upper()}] {f.title}", ""]
    out += [f"- **Location:** `{f.location}`"]
    if f.lens:
        out += [f"- **Found by:** {f.lens}"]
    if f.judge_note:
        out += [f"- **Judge's note:** {f.judge_note}"]
    out += ["", "**Description**", "", f.description, "", "**Impact**", "", f.impact, ""]

    snippets = extract_snippets(f.location, target)
    out += ["**Vulnerable code** (read from your files)", ""]
    if snippets:
        for s in snippets:
            out += [f"`{s.path}` lines {s.start}-{s.end}", "", _fence(s.code, "solidity"), ""]
    else:
        out += [f"_No snippet could be resolved from the location `{f.location}`._", ""]

    if f.exploit_steps:
        out += ["**Exploit steps**", ""] + [f"{n}. {s}" for n, s in enumerate(f.exploit_steps, 1)] + [""]
    out += _poc_section(f)
    out += ["---", ""]
    return out


def build_report(
    findings: list[Finding],
    rejected: list[dict],
    target: Path,
    mode: str = "",
    model: str = "",
) -> str:
    target = Path(target)
    findings = sorted(findings, key=lambda f: _SEVERITY_RANK.get(f.severity, 99))
    counts = {s: sum(1 for f in findings if f.severity == s) for s in _SEVERITY_RANK}
    summary = ", ".join(f"{n} {s}" for s, n in counts.items() if n) or "no findings"

    meta = [datetime.now().strftime("%Y-%m-%d")]
    if mode:
        meta.append(f"pipeline `{mode}`")
    if model:
        meta.append(f"model `{model}`")
    # Pointing lucid at ".../project/src" should title the report "project", not "src".
    name = target.resolve().parent.name if target.name.lower() in {"src", "contracts"} else target.name
    out = [f"# Audit report: {name}", "", "_" + " · ".join(meta) + "_", ""]
    out += [
        "> These findings and proofs of concept were written by a model. Nothing in "
        "this report has been compiled, run or reviewed by a person. Confirm every "
        "finding against the code before relying on it, and run every PoC before "
        "trusting it.",
        "",
        f"**Scope:** `{target}`",
        f"**Findings:** {len(findings)} ({summary})",
        "",
        "## Summary",
        "",
        "| # | Severity | Title | Location | PoC |",
        "|---|---|---|---|---|",
    ]
    for i, f in enumerate(findings, 1):
        out.append(
            f"| {i} | {f.severity} | [{_cell(f.title)}](#f{i}) | `{_cell(f.location)[:70]}` | {_poc_label(f)} |"
        )
    out += ["", "## Findings", ""]
    for i, f in enumerate(findings, 1):
        out += _finding_section(i, f, target)

    if rejected:
        out += ["## Rejected by the judge", "", "Kept for the record: check these if you disagree.", ""]
        for r in rejected:
            fd = r.get("finding", {})
            out.append(f"- **{fd.get('title', '?')}** (`{fd.get('location', '?')}`): {r.get('reason', '')}")
        out.append("")
    return "\n".join(out)


def write_report(
    findings: list[Finding],
    rejected: list[dict] | None,
    target,
    run_path,
    mode: str = "",
    model: str = "",
) -> Path:
    """Write the report next to the run file: <run>-report.md"""
    run_path = Path(run_path)
    out = run_path.with_name(run_path.stem + "-report.md")
    out.write_text(build_report(findings, rejected or [], Path(target), mode, model), encoding="utf-8")
    return out


def main() -> None:
    if len(sys.argv) < 2:
        print("usage: python -m lucid.report runs/<file>.json [path/to/contracts]")
        return
    path = Path(sys.argv[1])
    data = json.loads(path.read_text(encoding="utf-8"))
    findings = [Finding(**f) for f in data["findings"]]
    target = sys.argv[2] if len(sys.argv) > 2 else data["_meta"]["target"]
    out = write_report(
        findings, data.get("rejected"), target, path, data["_meta"].get("mode", ""), data["_meta"].get("model", "")
    )
    print(f"Report: {out}")


if __name__ == "__main__":
    main()