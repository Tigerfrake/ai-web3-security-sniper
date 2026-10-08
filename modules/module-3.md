---
title: "Many Lenses, One Judge, One Report: Closing the Coverage Gap in Web3 Security"
description: "Add nine focused lenses to your Module 2 harness, run each one several times in parallel, reconcile the pile with a judge that checks claims against the code, and get a report that shows the real source lines."
slug: "many-lenses-one-judge-one-report"
datePublished: "2026-10-08"
dateModified: "2026-10-08"
author: "Tigerfrake"
---

# Many Lenses, One Judge, One Report

Module 2 gave our agent context and a loop. It got a lot better, but it is still one agent reading everything through one lens.

One agent is unsystematic. It catches whatever grabs its attention, circles back to the same few bugs, and moves on. Run it twice and you get two different lists.

So in this module we stop asking one reader to be good at everything. We split the job into **lenses**, each one hunting a single class of bug, and run them all at once, several times each.

More passes means more findings, and a lot of them are the same bug in different words or plain wrong. So we add a **judge** that merges duplicates, checks every claim against the code, and sets an honest severity. Finally we turn the result into a **report** that shows the actual source lines each finding points at.

```
Module 1   Agent -> Findings
Module 2   Context -> Agent (looped) -> Findings
Module 3   Context -> 9 lenses x N samples (parallel) -> Judge -> Report
```

**What changes in the code:**

- New: `lucid/lenses.py`, `lucid/lens_texts.py`, `lucid/judge.py`, `lucid/snippets.py`, `lucid/report.py`
- Extended: `lucid/llm.py` (async calls), `lucid/schema.py` (two fields on `Finding`), `lucid/codebase.py` (no hard size cap), `lucid/run.py` (new flags, one saved file, the report)
- Untouched: `agent.py` and `context.py` still power `--loop` and the context pass.

**Steps at a glance:**

1. **Step 1** - Make model calls parallel.
2. **Step 2** - Build nine lenses.
3. **Step 3** - Fan them out, several samples each.
4. **Step 4** - Reconcile with a judge.
5. **Step 5** - Show the real code in a report.
6. **Step 6** - Bigger codebases.
7. **Step 7** - What doesn't scale yet.

---

## Step 1 - Make model calls parallel

Nine lenses, each run more than once, would take far too long one after another. `lucid/llm.py` gets an async twin of `complete()` and a helper that runs many calls at once with a cap:

```python
async def gather_limited(coros, limit: int | None = None) -> list:
    sem = asyncio.Semaphore(limit or _MAX_CONCURRENCY)

    async def _run(coro):
        async with sem:
            return await coro

    return await asyncio.gather(*(_run(c) for c in coros), return_exceptions=True)
```

Two details matter:

- **A failure is a result, not a crash.** `return_exceptions=True` hands back the exception in that call's slot, so one truncated reply or one rate-limit error costs you one lens pass, not the whole run.
- **Everything is configurable from `.env`.** `LUCID_MODEL` picks the model, `OPENAI_BASE_URL` points at any OpenAI-compatible gateway, `LUCID_CONCURRENCY` (default 4) caps parallel calls, and the client retries transient errors with backoff.

---

## Step 2 - Build nine lenses

A lens is just a different "what to look for" section dropped into one shared prompt. The shared base is the one from Module 2: same severity ladder, same evidence rules, same JSON output, same protocol context. That keeps findings from different lenses comparable.

Nine lenses, in two groups.

**Lenses adapted from the course's Module 3 specialists.** Their long checklists live in `lens_texts.py`, each with its highest-yield pattern first:

| Lens | Hunts for |
|---|---|
| `lifecycle` | Multi-step entities whose state breaks when one is merged or transferred into another's existing record; exit paths that skip bookkeeping the front door does |
| `access_control` | Wrong or inverted caller checks; the target's own eligibility never checked; restrictions enforced on one path but not every path |
| `math_precision` | Rounding direction, division before multiplication, decimals mismatches, formulas that leave out a term |
| `temporal_staleness` | Values that should be snapshotted at creation but are re-read live; validate-then-act gaps |
| `edge_case_boundary` | Zero values, off-by-one, decimals asymmetry, a rate divided once and stored forever |

**Lenses of our own**, short and generic:

| Lens | Hunts for |
|---|---|
| `accounting` | Balances, shares and counters that stop adding up on some path (cancel, transfer, claim, migrate) |
| `external_calls` | Reentrancy, unchecked returns, fee-on-transfer and rebasing tokens, trust in user-supplied addresses |
| `admin_config` | Setters that break live positions, missing recovery paths, parameters set to zero or invalid values |
| `adversarial` | An attacker with many accounts: self-dealing across roles, dust attacks, bypassing a cap by splitting |

Every lens prompt also carries a **coverage** instruction: walk every state-changing function and do not stop after the first one or two issues. Without it the model happily reports two bugs from a contract that has five.

> **One rule if you write your own lenses:** describe the *type* of bug, not the bugs in your benchmark. A lens written with the answers in mind scores well on that benchmark and transfers badly to the next codebase. The course's published recall comes from lens prompts tuned on one public contest; treat the patterns as real, and the score as non-transferable.

The `access_control` lens also carries one deliberate exclusion: do not report "unprotected initializer takeover" unless the codebase actually puts the contract behind a proxy. Models reach for that finding whenever they see `Initializable`, proxy or not.

---

## Step 3 - Fan them out, several samples each

`find_bugs_lenses` runs every lens `LUCID_SAMPLES` times (default 2) in one batch:

```python
jobs = [(n, k) for n in names for k in range(1, samples + 1)]
results = await llm.gather_limited(
    [_run_lens(n, LENSES[n], codebase, context, tag(n, k)) for n, k in jobs]
)
```

Each finding is tagged with the pass that produced it (`accounting#2`, `lifecycle#1`), so later you can see how many independent passes agreed on a bug.

**Why sample at all?** Because the model is sampled, two runs of the same lens find different bugs. We measured it on SecondSwap by reading each run against the answer key by hand (no scorer, one run each, so treat these as direction, not measurement):

| Setup | Raw findings | Kept | Known bugs matched (hand-read) |
|---|:---:|:---:|:---:|
| 7 lenses, 1 sample, judged | 29 | 15 | about 5 exact, 2 partial |
| 7 lenses, 2 samples, judged | about 58 | 24 | about 8 exact, 3 partial |

The earlier run with the same pipeline had found bugs this one missed, and vice versa. Variance between runs is the main problem in this module, and more samples is the first answer to it, not the last.

**Call count for a full run:** 1 context call + 9 lenses x samples + 1 judge call. With the defaults that is 20.

---

## Step 4 - Reconcile with a judge

The judge gets every raw finding and the codebase itself, and answers in one JSON object of clusters:

```json
{
  "clusters": [
    {
      "members": [1, 5, 9],
      "best": 5,
      "verdict": "keep | reject",
      "severity": "high | medium | low",
      "condition": "precondition, or empty string",
      "reason": "one or two sentences"
    }
  ]
}
```

It does three things:

1. **Cluster duplicates.** Two findings are duplicates if the same fix (the same lines of code) would address both, even if the impact or exploit story differs. Different flaws that need different fixes stay separate, even in the same function. The judge picks the best write-up from each cluster.
2. **Verify against the code.** It reads the cited location and rejects a cluster only when the code contradicts the claim, not merely because the bug needs a narrow condition.
3. **Set an honest severity.** High means an unprivileged attacker or ordinary user flow causes loss, theft or permanent locking with no unusual precondition. Medium needs a narrower but realistic condition, or breaks the protocol without direct theft. Low means a trusted role must make a mistake, or the bug depends on something outside the protocol's control (an uninitialised proxy, an exotic token). A cluster that mixes effects is rated by the most severe effect that is reachable without a trusted-role mistake.

Three safety nets keep the judge from losing work:

- **A rejected finding is saved, with the reason.** Nothing is deleted, so a wrong rejection is recoverable.
- **A finding the judge forgets to mention is kept** and marked "not judged".
- **If the judge call fails or returns garbage, every finding comes back unjudged.**

**One file per run.** The judged file holds `findings`, `rejected` and `raw_findings` (everything the lenses reported, before judging). While the judge runs, the raw lens output is kept as a checkpoint so a crash cannot lose a paid run; it is deleted once the final file is written.

That design pays off immediately: `python -m lucid.judge runs/<file>.json` re-judges a saved run from its `raw_findings` for the price of one call, so you can tune the rubric without paying for the lenses again.

> **The judge reads code; it cannot run it.** A claim that hinges on compiler or EVM behaviour can look perfectly plausible and still be wrong. Verification by execution is a different step, and one we chose not to automate.

---

## Step 5 - Show the real code in a report

A finding that says "see lines 922-924" is only useful if you can see lines 922-924. `lucid/snippets.py` turns a finding's `location` into the actual lines from your files:

- It understands line ranges (`922-924`), single lines (`L212`), function names (the whole body, found by matching braces), and several files in one location.
- Leading folders the model added beyond what exists are dropped one at a time, so `src/vault/V4Vault.sol` still finds `vault/V4Vault.sol`.
- The snippet comes from your files, **not from the model**. If the model cited the wrong lines, you see what is really there, and the mistake is visible instead of hidden.

`lucid/report.py` assembles a markdown report: a summary table, then for each finding the description, impact, **vulnerable code** (read from your files, with line numbers), the exploit steps, the judge's note, and at the end the judge's rejected list.

It is wired into every run, and you can rebuild it from a saved run without any model call:

```bash
python -m lucid.report runs/<file>.json
```

This earned its place the first time we used it on a real target. The snippet for one High finding, a borrower self-liquidating through a second account, contained a comment in the code tagged `@custom:accepted-risk` saying the behaviour is intentional. The model had flagged a documented, accepted design choice. You only see that when the code is next to the claim.

---

## Step 6 - Bigger codebases

Module 1 refused any codebase over a fixed size. That is gone: lucid never refuses a codebase itself now. Above 300,000 characters it prints a warning; if you want a hard stop, set `LUCID_MAX_CHARS` in `.env`.

The real limits are still there. Every call sends the whole codebase, so cost scales with size times the number of calls, the API rejects prompts larger than the model's context window, and attention is spread thin long before that. We saw it on a real target of about 900,000 characters:

- The run took about 12 minutes.
- It produced 37 raw findings from 14 passes, about 2.6 per pass, versus about 4 per pass on a codebase ten times smaller.
- Findings skewed toward the cheap ones (setters and trusted-role mistakes), a sign the model was skimming.

Point lucid at one subsystem at a time for now, and see Step 7.

---

## Step 7 - What doesn't scale yet

- **No self-excluding rounds.** The course's Module 3 loops each lane, telling round two what round one found. We sample independently instead, which parallelises well but keeps re-finding the same top bugs. Adding exclusion rounds per lens is the next change.
- **The judge is one call.** Fine for dozens of findings, unreliable for hundreds. Batch it.
- **Whole-codebase prompts.** Every pass reads everything. A per-contract split with a compact protocol map would be both cheaper on large repos and deeper per contract.
- **No measurement.** The scorer from earlier modules is not wired in. Without a repeatable score, a change that adds two bugs looks the same as a lucky run. Judge any change over several runs, not one.
- **Accepted risks and known patterns.** Findings that in-code comments mark as accepted still reach the report. The judge should learn to downgrade them.
- **No proof-of-concept step.** We tried drafting PoC tests and dropped it: a draft nobody runs proves nothing, and writing them by hand is better.

---

## What you built

Two modules ago we had one agent reading code cold. Now nine lenses hunt in parallel, several times each, a judge reconciles the pile against the code, and a report shows the real source behind every claim.

The honest summary of where it stands: on the benchmark it finds a bit under half of the known bugs on a good run and about a fifth on a bad one, it is cleanest when the codebase fits comfortably in one prompt, and it is better at routine bug classes than at anything that needs executing code.

### Commands

| Command | What it does |
|---|---|
| `python -m lucid.run --lenses` | Context, then 9 lenses x samples in parallel, then the judge, then the report |
| `python -m lucid.run --lenses --no-judge` | Lenses only: raw, un-merged output |
| `python -m lucid.run <path> --lenses` | Scan your own contracts instead of the bundled target |
| `python -m lucid.judge runs/<file>.json` | Re-judge a saved run without re-running the lenses |
| `python -m lucid.report runs/<file>.json` | Rebuild the report from a saved run (no model calls) |
| `LUCID_SAMPLES=1 python -m lucid.run --lenses` | One pass per lens, for a cheaper run |

### Settings (`.env`)

| Variable | Default | Purpose |
|---|---|---|
| `OPENAI_API_KEY` | none | Your API key (required) |
| `OPENAI_BASE_URL` | plain OpenAI | Any OpenAI-compatible gateway |
| `LUCID_MODEL` | `openai/gpt-5.6-luna` | Model id to call |
| `LUCID_CONCURRENCY` | `4` | Parallel model calls |
| `LUCID_SAMPLES` | `2` | Passes per lens |
| `LUCID_MAX_CHARS` | `0` (no limit) | Optional hard cap on codebase size |

---

## Reference

- [`lucid/lenses.py`](lucid/lenses.py) - the lens registry, the shared prompt, and the parallel fan-out.
- [`lucid/lens_texts.py`](lucid/lens_texts.py) - the five long lens checklists, adapted from the course's Module 3 specialists.
- [`lucid/judge.py`](lucid/judge.py) - clustering, verification and severity; also the re-judge command.
- [`lucid/snippets.py`](lucid/snippets.py) - turns a finding's location into real source lines.
- [`lucid/report.py`](lucid/report.py) - builds the markdown report.
- [`lucid/llm.py`](lucid/llm.py) - the sync and async model calls, and `gather_limited`.

Five of the lens texts and the coverage instruction are adapted from Module 3 of the AI for Web3 Security course (`lucid/specialists.py`).