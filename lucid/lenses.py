"""Module 3: specialist lenses, run in parallel.

The loop in agent.py reads the code through ONE lens, again and again. Here each
lens is a separate call with a different job, so a blind spot in one lens is
covered by another. All lenses see the same codebase and the same protocol
context; only the focus differs. Lenses are generic on purpose - they describe
ways bugs happen, not any one protocol - so they work on a codebase you have
never seen.

Overlap between lenses is expected: the same bug can be found from two angles.
Merging duplicates is the judge's job (next step), not this file's.
"""

import asyncio
import os

from pydantic import ValidationError

from . import llm
from .agent import SYSTEM_PROMPT
from .lens_texts import (
    ARITHMETIC,
    COVERAGE,
    EDGE_CASE,
    STATE_LIFECYCLE,
    TEMPORAL_STALENESS,
    TRUST_BOUNDARY,
)
from .schema import Finding

# How many times each lens is run. The model is sampled (temperature > 0), so
# two runs of the same lens find different bugs; running a lens several times
# and merging the results recovers bugs a single pass happens to miss. Costs
# scale linearly: 7 lenses x 2 samples = 14 lens calls. Override with
# LUCID_SAMPLES in .env (or for one run: LUCID_SAMPLES=1 python -m lucid.run ...).
_DEFAULT_SAMPLES = int(os.environ.get("LUCID_SAMPLES", "2"))

# name -> what this lens hunts for. Edit these freely: they are just prompts.
LENSES: dict[str, str] = {
    "accounting": (
        "Accounting and invariants. Track every balance, share, allocation and "
        "counter: where it goes up, where it goes down, and whether EVERY path "
        "(cancel, transfer, partial fill, claim, migrate, liquidate) keeps the "
        "totals conserved. Look for double counting, missed decrements, state "
        "that is copied or 'inherited' between users, listings or positions, "
        "and totals that can exceed what the contract actually holds."
    ),
    "lifecycle": (
        "Lifecycle and state transitions. For each entity (position, listing, "
        "vesting, order, loan, ...) walk create -> modify -> transfer -> settle "
        "-> cancel/close. Look for actions allowed in a state where they should "
        "not be, stale or leftover state after a transition, results that "
        "depend on the ORDER in which users act, and actions that can be done "
        "twice or can never complete."
    ),
    "access_control": (
        "Access control, initialization and trust. For every state-changing "
        "function ask: who can call it, and should they? Look for missing or "
        "wrong modifiers, unprotected or re-callable initializers, privileged "
        "roles that can steal or lock user funds, authorization keyed on the "
        "wrong thing (a token address instead of a caller, an address a user "
        "can supply), and cross-contract trust that any caller can satisfy."
    ),
    "math_precision": (
        "Math, rounding and precision. Check every division, multiplication, "
        "percentage, fee and time/step calculation: division before "
        "multiplication, rounding that favours the wrong party, zero "
        "denominators, values that round to zero, underflowing subtraction, "
        "off-by-one on boundaries, decimals mismatches between tokens, and "
        "calculations where a cap or bound can be exceeded."
    ),
    "external_calls": (
        "External calls and token assumptions. Reentrancy and callbacks, "
        "unchecked return values, fee-on-transfer, rebasing or non-standard "
        "ERC20 behaviour (including tokens that return nothing), approvals, "
        "assumptions about decimals or supply, oracle and price reads, and any "
        "place the contract trusts the result of a call to an address a user "
        "can influence."
    ),
    "admin_config": (
        "Configuration and admin mutability. Read every setter and admin "
        "function: can changing a parameter while positions or listings are "
        "live break them (stale fees or limits, orphaned state after an address "
        "change, values applied retroactively)? Is there a missing removal or "
        "recovery path that strands funds? Can critical parameters be set to "
        "zero or invalid values that cause a denial of service?"
    ),
    "adversarial": (
        "Adversarial and economic behaviour. Think like an attacker or griefer "
        "with unlimited funds and many accounts: self-dealing across roles "
        "(buyer and seller, lender and borrower), front-running a parameter "
        "change, dust or many-small-items attacks that make loops, claims or "
        "transfers revert, and ways to bypass a limit or cap by splitting or "
        "re-routing the same action."
    ),
}

# Richer texts (adapted from the course's Module 3 specialists) replace three of
# the short lens descriptions above and add two new lenses. See lens_texts.py.
LENSES.update(
    {
        "lifecycle": STATE_LIFECYCLE,
        "access_control": TRUST_BOUNDARY,
        "math_precision": ARITHMETIC,
        "temporal_staleness": TEMPORAL_STALENESS,
        "edge_case_boundary": EDGE_CASE,
    }
)

LENS_USER_PROMPT_TEMPLATE = """\
Audit the following codebase through ONE specific lens and report the \
vulnerabilities you find.

# Your lens: {lens_name}
{focus}

Go deep on this lens: walk every contract and function it applies to. If you \
notice a real, evidence-backed bug outside this lens, report it too - but \
spend your effort on your lens.

# Protocol context
Another pass already read this codebase and built the context below - what \
each contract is supposed to guarantee, who the trusted actors are, and what \
invariants must hold.

{context}

# What counts as a real bug (prioritise by impact, highest first)
- CRITICAL: direct theft, loss, or permanent locking of user or protocol funds; \
minting or draining value; bypassing core access control on money-moving paths.
- HIGH: fund loss that needs a specific (but reachable) condition; breaking a \
core accounting invariant; a griefing attack that denies others their funds.
- MEDIUM: value leakage or mis-accounting under narrower conditions; incorrect \
math that harms a party; recoverable denial of service.

Ignore style, gas, pure best-practice nits, and Low-severity edge cases - stay \
at Medium and above. Within that floor, surface every issue you can back with \
the evidence discipline below, including narrow-condition cases. Deciding what \
is worth acting on is a downstream step, not this one.

Think step by step BEFORE you answer. Do this reasoning internally. Do NOT \
include it in your output.

# Evidence discipline (required for every finding)
- location: the file and line (e.g. "Vault.sol:212") or the exact function - \
precise enough that a reader lands on it immediately. Use the `// FILE:` \
markers to get the file right.
- description: name the specific flawed logic. Quote or paraphrase the \
offending line(s) so it is verifiable, not vague.
- impact: state concretely what an attacker gains or what breaks.
- exploit_steps: an ordered list of concrete actions that trigger the bug.
If you cannot fill all of these honestly, drop the finding.

# Output format
Return ONLY this JSON object, nothing else:
{{
  "findings": [
    {{
      "title": "short specific name",
      "severity": "critical | high | medium",
      "location": "file:line or function",
      "description": "the flawed logic, verifiable",
      "impact": "what an attacker gains / what breaks",
      "exploit_steps": ["step 1", "step 2", "..."]
    }}
  ]
}}
If you find nothing you can back with evidence, return {{"findings": []}}.

# Codebase
{codebase}
"""

# Add the coverage instruction to every lens prompt, just before the evidence rules.
LENS_USER_PROMPT_TEMPLATE = LENS_USER_PROMPT_TEMPLATE.replace(
    "# Evidence discipline (required for every finding)",
    COVERAGE + "\n\n# Evidence discipline (required for every finding)",
    1,
)


async def _run_lens(
    name: str, focus: str, codebase: str, context: str, tag: str
) -> list[Finding]:
    """One lens pass = one model call. Raises on API/parse failure (caught by the caller).

    `tag` is the label stored on each finding: the lens name, plus "#<sample>"
    when a lens is run more than once.
    """
    prompt = LENS_USER_PROMPT_TEMPLATE.format(
        lens_name=name, focus=focus, context=context, codebase=codebase
    )
    raw = await llm.acomplete(SYSTEM_PROMPT, prompt, json_mode=True)
    data = llm.extract_json(raw)

    findings: list[Finding] = []
    for item in data.get("findings", []) if isinstance(data, dict) else []:
        try:
            finding = Finding(**item)
        except (ValidationError, TypeError) as err:
            print(f"[lens {tag}: skipped a malformed finding] {err}")
            continue
        finding.lens = tag  # remember which lens pass found it
        findings.append(finding)
    return findings


async def _find_bugs_lenses(
    codebase: str, context: str, names: list[str], samples: int
) -> list[Finding]:
    jobs = [(n, k) for n in names for k in range(1, samples + 1)]

    def tag(n: str, k: int) -> str:
        return n if samples == 1 else f"{n}#{k}"

    results = await llm.gather_limited(
        [_run_lens(n, LENSES[n], codebase, context, tag(n, k)) for n, k in jobs]
    )
    all_findings: list[Finding] = []
    for (n, k), result in zip(jobs, results):
        if isinstance(result, Exception):
            print(f"[lens {tag(n, k)} failed, skipping it: {result}]")
            continue
        print(f"[lens {tag(n, k)}: {len(result)} finding(s)]")
        all_findings.extend(result)
    return all_findings


def find_bugs_lenses(
    codebase: str,
    context: str,
    lenses: list[str] | None = None,
    samples: int | None = None,
) -> list[Finding]:
    """Run every lens (several times each) in parallel; return all findings, tagged.

    Args:
        codebase: the concatenated .sol source (see codebase.load_codebase).
        context:  the output of context.build_context(codebase).
        lenses:   names from LENSES to run; default is all of them.
        samples:  passes per lens; default is LUCID_SAMPLES (2).

    A pass that fails (API error, truncated reply, unparseable JSON) is
    reported and skipped - it never throws away the other passes' findings.
    """
    names = list(lenses or LENSES)
    unknown = [n for n in names if n not in LENSES]
    if unknown:
        raise ValueError(f"Unknown lens(es): {unknown}. Available: {list(LENSES)}")
    n_samples = samples or _DEFAULT_SAMPLES
    if n_samples < 1:
        raise ValueError("samples must be at least 1")
    return asyncio.run(_find_bugs_lenses(codebase, context, names, n_samples))