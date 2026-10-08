"""CLI: point lucid at a directory of contracts and print what it finds.

    python -m lucid.run                      # scans the default target
    python -m lucid.run path/to/contracts    # scans a directory you choose
    python -m lucid.run --context            # Module 2: context + single hunt
    python -m lucid.run --loop               # Module 2: context + 5-round loop
    python -m lucid.run --loop 3             # Module 2: context + N-round loop

With no flags this is still the whole L2 harness, end to end: load the
codebase, run the plain agent, print the findings — unchanged from Module 1.
`--context` and `--loop` opt into Module 2's additions
(`lucid/context.py`'s `build_context`, plus `lucid/agent.py`'s
`find_bugs_with_context` and `find_bugs_loop`): `--context` builds a protocol-
context document then runs one context-aware hunt; `--loop` does the same but
runs the exclusion loop for several rounds (5 by default, or pass a number).
Neither flag adds a judge — Module 2 shipped context and a loop, not a judge,
so nothing here is scored or judged yet; that is still later.
"""

import json
import sys
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv

from . import llm
from .agent import find_bugs, find_bugs_loop, find_bugs_with_context
from .codebase import load_codebase
from .context import build_context
from .judge import judge
from .lenses import find_bugs_lenses
from .report import write_report
from .schema import Finding

# Load KEY=VALUE pairs from a local .env file into the environment, so the
# API key you put in .env (see README setup) is picked up automatically.
load_dotenv()

# Default scan target: the SecondSwap contracts that ship with the course.
# Resolved relative to the repo root so it works from anywhere.
DEFAULT_TARGET = Path(__file__).resolve().parent.parent / "target" / "src"

# Order severities worst-first when we print.
_SEVERITY_RANK = {"critical": 0, "high": 1, "medium": 2, "low": 3}

# Default round count for --loop when no number follows it. Matches the
# 5-round sequences Module 2 measured in lucid/agent.py's find_bugs_loop.
_DEFAULT_LOOP_ROUNDS = 5


def _parse_args(argv: list[str]) -> tuple[Path, bool, int | None]:
    """Parse the CLI's tiny surface: an optional target path, plus Module 2's
    opt-in flags.

    Kept as plain argv scanning rather than argparse — this mirrors the rest
    of the harness's philosophy of a few readable lines over a dependency.

    Returns:
        (target, use_context, loop_rounds). loop_rounds is None unless --loop
        was passed, in which case it is the round count (default
        _DEFAULT_LOOP_ROUNDS). --loop implies context, same as
        find_bugs_loop's own signature requires.
    """
    target = DEFAULT_TARGET
    use_context = False
    loop_rounds: int | None = None

    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg == "--context":
            use_context = True
        elif arg == "--loop":
            loop_rounds = _DEFAULT_LOOP_ROUNDS
            # An optional following integer sets the round count: `--loop 3`.
            if i + 1 < len(argv) and argv[i + 1].isdigit():
                i += 1
                loop_rounds = int(argv[i])
        else:
            target = Path(arg)
        i += 1

    return target, use_context, loop_rounds


def _print_finding(index: int, finding: Finding) -> None:
    """Pretty-print one finding as a readable block."""
    print(f"\n[{index}] {finding.severity.upper()}  —  {finding.title}")
    print(f"    location: {finding.location}")
    print(f"    what:     {finding.description}")
    print(f"    impact:   {finding.impact}")
    if finding.judge_note:
        print(f"    judge:    {finding.judge_note}")
    print("    exploit:")
    for step_no, step in enumerate(finding.exploit_steps, start=1):
        print(f"      {step_no}. {step}")


def _save_run(
    findings: list[Finding],
    target: Path,
    codebase: str,
    mode: str,
    rejected: list[dict] | None = None,
    raw_findings: list[Finding] | None = None,
) -> Path:
    """Write this run to runs/<timestamp>-<mode>.json, same shape as target/runs/*.json.

    Saved even when there are zero findings, so a bad run is on record too.
    If the judge rejected anything, those go in a "rejected" list (with reasons)
    so a wrong rejection is never a lost bug.
    """
    runs_dir = Path(__file__).resolve().parent.parent / "runs"
    runs_dir.mkdir(exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    path = runs_dir / f"{stamp}-{mode}.json"
    payload = {
        "_meta": {
            "target": str(target),
            "codebase_chars": len(codebase),
            "mode": mode,
            "model": llm.MODEL,
        },
        "findings": [f.model_dump() for f in findings],
    }

    if rejected is not None:
        payload["rejected"] = rejected
    if raw_findings is not None:
        # Everything the lenses reported, before judging - so this one file is
        # enough to re-judge later (python -m lucid.judge <this file>).
        payload["raw_findings"] = [f.model_dump() for f in raw_findings]
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return path


def main() -> None:
    argv = sys.argv[1:]
    use_lenses = "--lenses" in argv
    use_judge = "--no-judge" not in argv  # --lenses judges by default
    # _parse_args would read these flags as a path, so strip them first.
    argv = [a for a in argv if a not in ("--lenses", "--no-judge")]
    target, use_context, loop_rounds = _parse_args(argv)

    print(f"Loading codebase from: {target}")
    codebase = load_codebase(str(target))

    rejected: list[dict] | None = None
    raw_findings: list[Finding] | None = None
    raw_saved: Path | None = None

    if use_lenses:
        mode = "lenses"
        print(f"Loaded {len(codebase):,} chars.")
        print("Building protocol context (Module 2's build_context)...\n")
        context = build_context(codebase)
        print("Running lenses in parallel...\n")
        findings = find_bugs_lenses(codebase, context)

        # Checkpoint the raw lens output first, so a crash during judging can't
        # lose a paid run. It is deleted once the final file (which embeds the
        # same raw findings) is written, leaving a single file.
        raw_saved = _save_run(findings, target, codebase, "lenses")
        print(f"Checkpoint saved (removed after judging): {raw_saved}\n")

        if use_judge and findings:
            print(f"Judging {len(findings)} finding(s)...\n")
            raw_findings = list(findings)
            findings, rejected = judge(findings, codebase)
            mode = "lenses-judged"
            print(f"Judge kept {len(findings)}, rejected {len(rejected)}.\n")
    elif loop_rounds is not None:
        mode = f"loop{loop_rounds}"
        print(f"Loaded {len(codebase):,} chars.")
        print("Building protocol context (Module 2's build_context)...\n")
        context = build_context(codebase)
        print(f"Running find_bugs_loop for {loop_rounds} round(s)...\n")
        findings = find_bugs_loop(codebase, context, rounds=loop_rounds)
    elif use_context:
        mode = "context"
        print(f"Loaded {len(codebase):,} chars.")
        print("Building protocol context (Module 2's build_context)...\n")
        context = build_context(codebase)
        print("Asking the context-aware agent...\n")
        findings = find_bugs_with_context(codebase, context)
    else:
        mode = "plain"
        print(f"Loaded {len(codebase):,} chars. Asking the agent...\n")
        findings = find_bugs(codebase)

    # Sort worst-first so the scariest thing is at the top.
    findings.sort(key=lambda f: _SEVERITY_RANK.get(f.severity, 99))

    if mode == "lenses":
        saved = raw_saved  # judge was skipped: the checkpoint is the result
    else:
        saved = _save_run(findings, target, codebase, mode, rejected, raw_findings)
        if raw_saved is not None:
            raw_saved.unlink(missing_ok=True)  # the final file supersedes it
    print(f"Saved run to: {saved}\n")
    if findings:
        report = write_report(findings, rejected, target, saved, mode, llm.MODEL)
        print(f"Report written to: {report}\n")

    if not findings:
        print("No findings returned.")
        return

    print(f"=== {len(findings)} finding(s) ===")
    for i, finding in enumerate(findings, start=1):
        _print_finding(i, finding)

    if rejected:
        print("\n--- rejected by the judge (also saved in the run file) ---")
        for r in rejected:
            print(f"  - {r['finding']['title']}\n      {r['reason']}")


if __name__ == "__main__":
    main()
