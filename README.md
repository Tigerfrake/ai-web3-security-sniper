# AI for Web3 Security: Zero to Hero

A hands-on course that takes you from *"how do I start with AI in web3 security?"*
to building, measuring, and improving your own AI bug-hunting harness around a
frontier model.

You don't get a finished tool. You become someone who builds and improves these
systems — and who keeps going long after the last module.

## The arc

Same target codebase (SecondSwap) scanned across all four modules. The detection
curve climbs from *a few* bugs to *most*.

- **Module 1 — your first harness.** One reasoning agent → structured findings.
  Honest baseline on the target: catches a few.
- **Module 2 — context + loop** _(coming next)_. A protocol-context pass plus
  an exclusion loop that tells each round what earlier rounds already found.
  No judge — precision was already near 100% without one, so the judge moved
  to Module 3.
- **Module 3 — an orchestrated harness.** Specialist lenses, fan-out, synthesis.
  Catches most.
- **Module 4 — a measured harness + the launchpad.** Recall against ground truth,
  honestly, plus the self-improvement loop handed over as a transferable method.

## The tool you build: `lucid`

One Python package that grows a module at a time. Built on the raw model API —
for pedagogy (learn the primitives), determinism (code doesn't improvise), and
ownership (you own the wrapper).

### What the harness can do now

| Stage | Code | What it does |
|---|---|---|
| Single pass | `agent.find_bugs` | One model call: codebase in, structured findings out. |
| Context | `context.build_context` | A separate pass that writes down what each contract is supposed to guarantee. |
| Loop | `agent.find_bugs_loop` | Context-aware hunting, repeated; each round is told what earlier rounds found. |
| Lenses | `lenses.find_bugs_lenses` | Seven specialist lenses (accounting, lifecycle, access control, math/precision, external calls, admin/config, adversarial), each run several times (`LUCID_SAMPLES`, default 2) **in parallel** over the same code and context. Because the model is sampled, repeated passes find different bugs; the union recovers what a single pass misses. Each finding is tagged with the lens pass that found it (e.g. `accounting#2`). |
| Judge | `judge.judge` | One pass that merges duplicate findings, checks claims against the code, and sets severity with a fixed rubric. Rejected findings are saved with a reason, never silently dropped. |

## Layout

- `lucid/` — the harness you build, module by module.
  - `run.py` — the CLI.
  - `agent.py` — the hunting prompts and the single-pass / loop hunters.
  - `context.py` — the protocol-context pass.
  - `lenses.py` — the parallel specialist lenses (edit the `LENSES` dict to change them).
  - `judge.py` — the dedupe / verify / severity pass (edit the rubric in the prompt to change it).
  - `llm.py` — the model wrapper: sync `complete`, async `acomplete`, and `gather_limited` for parallel calls.
  - `codebase.py`, `schema.py`, `check.py` — the loader, the `Finding` model, and the setup smoke test.
- `runs/` — every run is saved here as JSON (created on first run).
- `target/` — the SecondSwap contracts under test (constant across modules).
- `modules/` — the per-module build guides.

## Setup

```bash
python3 -m venv .venv          # some systems alias this as `python`
source .venv/bin/activate      # macOS / Linux
# .venv\Scripts\activate       # Windows (PowerShell or cmd)
pip install -r requirements.txt
cp .env.example .env           # then paste your API key (the gateway URL is pre-filled)
```

Get an API key from [Requesty](https://requesty.ai) (the OpenAI-compatible
gateway the base URL is pre-filled for) and paste it into `OPENAI_API_KEY`.

Examples use Python and an OpenAI-compatible model. By default `lucid/llm.py`
uses `openai/gpt-5.6-luna` (a real, public model, routed through Requesty —
it's what produced this course's baseline runs). Leave it as-is, or swap in
whatever's sharpest when you read this; either way, nothing needs replacing
before it runs. To use plain OpenAI instead, delete the `OPENAI_BASE_URL` line
and set a real OpenAI model id (e.g. `LUCID_MODEL=gpt-4o`). Swap the model, keep
the method. Run `python -m lucid.check` to confirm your key, base URL, and
model all resolve.

### Environment variables (`.env`)

| Variable | Required | Default | Purpose |
|---|---|---|---|
| `OPENAI_API_KEY` | yes | — | Your API key. |
| `OPENAI_BASE_URL` | no | plain OpenAI | Any OpenAI-compatible gateway (Requesty, OpenRouter, ...). Delete the line to use api.openai.com. |
| `LUCID_MODEL` | no | `openai/gpt-5.6-luna` | Model id to call. |
| `LUCID_CONCURRENCY` | no | `4` | How many model calls may run in parallel (used by the lenses). Lower it if your provider rate-limits you. |
| `LUCID_MAX_CHARS` | no | `0` (no limit) | Refuse codebases larger than this many characters. Off by default; lucid prints a warning above 300,000 characters instead, and the model API rejects prompts that exceed its context window. |
| `LUCID_SAMPLES` | no | `2` | How many times each lens is run. Cost scales linearly (7 lenses x samples). Set to `1` for a cheap single pass; raise it for more coverage. For one run only: `LUCID_SAMPLES=1 python -m lucid.run --lenses`. |

`.env` is git-ignored. Never commit it, and never share a zip or folder that
contains it — it holds your key.

## Run it

Run these from the repo root, so `lucid` resolves as a package. Every command
that scans code makes **real, paid API calls**.

| Command | What it does | Model calls |
|---|---|---|
| `python -m lucid.check` | Smoke test: key, base URL, and model all resolve. | 1 (tiny) |
| `python -m lucid.run` | Single pass over the default target (bundled SecondSwap). | 1 |
| `python -m lucid.run --context` | Build the protocol context, then one context-aware hunt. | 2 |
| `python -m lucid.run --loop` | Context + 5-round exclusion loop. `--loop 3` sets the round count. | 1 + rounds |
| `python -m lucid.run --lenses` | **Full pipeline:** context, then 7 lenses x `LUCID_SAMPLES` passes in parallel, then the judge. Saves one judged file. | 2 + 7 x samples (16 by default) |
| `python -m lucid.run --lenses --no-judge` | Lenses only: raw, un-merged output. | 1 + 7 x samples (15 by default) |
| `python -m lucid.judge runs/<file>.json` | Re-judge a saved lens run (raw or already judged) without paying for the lenses again. | 1 |

Add a directory to scan your own contracts instead of the bundled target,
e.g. `python -m lucid.run path/to/contracts --lenses`. For `lucid.judge`, pass
the directory as an optional second argument if the path stored in the run file
no longer exists.

`--lenses` and `--loop` are separate modes: if you pass both, `--lenses` wins and
the loop does not run.

## Output

Each run is saved to `runs/<timestamp>-<mode>.json` in the same shape as the
files in `target/runs/`:

```json
{ "_meta": { "target": "...", "mode": "lenses-judged", "model": "..." },
  "findings": [ { "title": "...", "severity": "...", "location": "...",
                  "description": "...", "impact": "...", "exploit_steps": ["..."],
                  "lens": "accounting, lifecycle", "judge_note": "..." } ],
  "rejected": [ { "finding": { }, "members": [3, 7], "reason": "..." } ],
  "raw_findings": [ { } ] }
```

| Mode in the filename | Produced by |
|---|---|
| `plain`, `context`, `loopN` | The single-pass, context, and loop commands. |
| `lenses` | Raw, un-merged lens findings. This is the final file only with `--no-judge`; in a normal `--lenses` run it exists briefly as a checkpoint (so a crash mid-judge can't lose a paid run) and is deleted once the judged file is written. |
| `lenses-judged` | The final, judged result, in one file. `lens` lists every lens that reported the bug; `judge_note` records the verdict, any precondition, and the reason. `rejected` holds what the judge threw out, with reasons. `raw_findings` keeps everything the lenses reported before judging, so this file alone is enough to re-judge. |

The judge sees only one call's worth of context, so treat a rejection as a
suggestion: skim the `rejected` list before trusting it.

## Tuning

- **Lenses:** edit the `LENSES` dict in `lucid/lenses.py`. Each lens is just a
  short prompt, so adding, removing, or sharpening one is a one-line change.
- **Judge rubric:** edit the "Step 3 - severity" section of the prompt in
  `lucid/judge.py`. Re-run `python -m lucid.judge runs/<file>.json` to see the
  effect on a saved run for the price of one call (re-judging a judged file
  writes `...-rejudged.json` and always starts from its `raw_findings`).
- **Parallelism:** raise or lower `LUCID_CONCURRENCY` in `.env`.
- **Coverage vs. cost:** `LUCID_SAMPLES` trades money for recall. Single runs vary a lot in which bugs they find, so judge a change to the pipeline over several runs, not one.