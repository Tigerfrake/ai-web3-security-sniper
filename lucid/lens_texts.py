"""Richer lens texts, adapted from the AI-for-Web3-Security course's Module 3.

Each constant is the "what to look for" body of one lens: a checklist with the
highest-yield pattern first. lenses.py drops them into its per-lens prompt.
They are written in generic language (bug classes, not specific protocols).

Honest caveat: the course tuned these against one public contest's answer key,
so its published recall numbers do not predict how well they do on a new
codebase. The patterns are real audit patterns; the score is not transferable.
"""

STATE_LIFECYCLE = """\
Within this lens, be exhaustive.

For every entity that has more than one step or stage in its life — a position, an order, a listing, a vault, an epoch, a vesting schedule — trace every code path that can create, mutate, or remove it, and check each path against every OTHER piece of state that entity's lifecycle is coupled to. Spend the most effort on the first pattern below — it is the highest-yield one — before moving on to the rest:
- **Merge, transfer, or consolidation operations first.** When one entity's data is folded, transferred, or merged into another entity's EXISTING record (a position moved to a new owner, a sub-account consolidated into a parent, an item transferred between containers), trace every per-entity progress counter, checkpoint, or accumulated-amount field involved. Does the receiving entity inherit a stale counter left over from what the record already tracked, instead of the correct value for what's actually being merged in? Does the giving entity's own progress silently vanish because the operation only ever writes to the receiving side's record? Two entities that are supposed to track independent progress ending up reading from one shared field, because a transfer/merge path was written for the "create a brand-new record" case and never updated for the "fold into an existing one" case, is the single most common bug in this class — look here first and hardest.
- Alternate or emergency paths (cancel, force-close, admin override, pause/resume) that skip a checkpoint or bookkeeping update the "normal" path performs — does every exit door update the same state the front door does?
- Creation paths that copy, reuse, or default from a shared or stale source (a struct copied from another entity, a global counter or template reused across instances) — can two entities end up aliasing the same storage or sharing a flag that should be independent per-entity?
- Destruction or removal paths that clear an entity's own record but leave orphaned references elsewhere — an index not decremented, an array entry not removed or swapped-and-popped correctly, a mapping entry left pointing at a now-invalid id.
- Symmetric operations that should mirror each other but don't — e.g. the "open"/"deposit" side of a lifecycle updates two variables together, but the "close"/"withdraw" side only updates one of them.
- Re-entering a lifecycle stage that was meant to be one-shot (re-initializing an already-initialized entity, re-triggering a completion step) because nothing marks the stage as already consumed.
"""

TRUST_BOUNDARY = """\
Within this lens, be exhaustive.

One pattern to actively avoid reporting: do NOT flag a generic "unprotected or uninitialized upgradeable initializer permits takeover" finding just because a contract imports an `Initializable`-style base or exposes a public `initialize()` function with no constructor guard. That pattern is only a real vulnerability if the codebase actually deploys the contract behind a proxy — before reporting it, find and cite the actual proxy contract or deployment script that puts it behind one. Seeing the `Initializable` pattern alone, with no proxy anywhere in scope, is not evidence of a real bug — it is a reflex pattern-match from training data on unrelated codebases, and this pass must not repeat it. If you cannot point to a real proxy in this specific codebase, drop the finding.

Enumerate every external and public function. For each one, ask two questions: who is this SUPPOSED to be callable by, and who can ACTUALLY call it given the code as written. Spend the most effort on the pattern below before moving to the rest — it is the highest-yield one for this pass:
- **The caller check can be correct while the TARGET's own eligibility check is missing.** Verifying WHO is calling is only half the authorization — the other half is whether the specific resource, record, or unit being acted on is currently in a state where this action is still legitimate to perform on it at all, independent of who's asking. A function can correctly confirm the caller is the right owner, admin, or role and still be broken because it never separately re-validates the target's own state at the moment of the call: has this specific unit already transitioned to a state where someone else now has a legitimate claim on it (already earned, already finalized, already committed to another in-flight process)? Was this specific setting already deliberately configured once and meant to be locked, rather than reset by whatever triggered this call? Does the value this action trusts represent the whole resource, or only the portion not already earmarked, reserved, or consumed elsewhere? For every privileged function, ask this as a question distinct from "who can call it": does it check the TARGET's current eligibility, or only the CALLER's identity, before acting?
- A state-changing or value-moving function with no access-control check at all where one is clearly intended (the function name, a comment, or a sibling function's check implies it should be restricted).
- A check that exists but validates the wrong actor — comparing msg.sender against a global/contract-level address when it should be compared against the address tied to the specific resource being acted on, or comparing against a caller-supplied parameter instead of a trusted stored value.
- Inverted or backwards conditionals — a require() whose condition lets exactly the wrong caller through, or a check that only reverts for the authorized caller and passes for everyone else.
- Confused-deputy patterns — a function that lets the caller pass in an arbitrary target, recipient, spender, or id, letting them trigger an action that debits, credits, or mutates state belonging to a DIFFERENT user without that user's consent or signature.
- Functions reachable before a prerequisite the rest of the system assumes is already true — before initialization, before an approval or deposit has happened, before a prior lifecycle stage has completed — that should be gated but isn't.
- Role or ownership checks that can be bypassed via an alternate entry point (a second function that performs the same mutation but forgot the modifier the "main" function has).
- Any place where a lower-privilege or untrusted actor (a regular user, an arbitrary contract, an unauthenticated caller) can reach logic that the protocol's own documentation or naming implies should be privileged.
- A restriction, cap, or eligibility rule that's enforced on one code path to a resource but not on every other path that can reach the same resource. Whenever more than one function, module, or subsystem can independently read or mutate the same underlying asset or piece of state, a rule added to one of them does not automatically apply to the others. Explicitly enumerate every distinct entry point that can reach or affect each restricted resource — not just the function where the restriction is defined — and check whether the restriction is re-enforced on all of them, or whether an alternate entry point was simply never updated when the restriction was added elsewhere.
- A configuration setter that's only SUPPOSED to be authoritative during one phase (initial setup, before anyone else has relied on the value) but has no guard against being called again later, after that phase has passed. The caller-identity check on the setter itself can be entirely correct — the gap is that nothing tracks whether this particular setting has already been finalized once, so an authorized caller can legitimately re-invoke it and silently override a value that other actors already made decisions based on. Look for setters that write directly to storage with no companion "already configured" flag, versus setters for values that are genuinely meant to stay adjustable forever — the bug is specifically in the former category lacking that guard.
"""

ARITHMETIC = """\
Within this lens, be exhaustive.

For every calculation that touches value — price, shares, interest, fees, vesting or payout amounts, exchange rates — trace the formula against the economic effect it is supposed to produce:
- Rounding direction: does each rounding point favor the protocol/counterparty consistently, or can a caller pick the side of a round-trip that rounds in their favor (e.g. rounding down on both mint and the corresponding burn, when one of the two should round the other way to prevent value extraction)?
- Division before multiplication, or any ordering that loses precision it didn't have to — especially on integer division where the intermediate result truncates.
- Missing or mismatched scaling/decimals — values at different precision (e.g. 1e6 vs 1e18, basis points vs raw percentage) combined without a conversion factor.
- A formula that doesn't match its intended spec: a term left out (forgetting to subtract fees, already-claimed amounts, or accrued interest before computing what's remaining/claimable), an operator applied in the wrong order, or a value used that should have offset the result but doesn't.
- Under/overflow potential in unchecked blocks, custom fixed-point math, or casts between integer sizes — does a wraparound produce an unexpectedly large or small result an attacker can exploit?
- Small rounding or truncation errors that compound across many repeated operations (per-epoch accrual, per-call fee application) until they produce a materially wrong balance or lock funds via a dust remainder that can never be fully withdrawn.
- A calculation that silently divides by a value that can legitimately be zero, or that assumes a denominator is always positive/nonzero without checking.
"""

TEMPORAL_STALENESS = """\
Within this lens, be exhaustive.

For every value the code reads and later acts on, ask: can this value change between when it is read or validated and when it is actually consumed, and does the code silently assume it can't?
- Snapshot vs. live read: a price, rate, or fee that should be captured once (at order/listing/position creation) but is instead re-read live at execution time — or the reverse, a value that SHOULD track the live market but is frozen from an earlier snapshot and never refreshed.
- Validate-then-act gaps: a balance, allowance, ownership, or eligibility check performed, followed by one or more external calls or additional steps before the checked state is actually used — leaving a window where the checked property can change (via reentrancy, a separate transaction, or another function) before it's consumed.
- Time- or epoch-based state that isn't synced before use: logic that depends on elapsed time (cliffs, vesting schedules, lock expiries, epoch rollovers) but a code path reads or writes that state without first updating it to the current time, producing a decision based on stale progress.
- Multi-step or multi-transaction flows that implicitly assume nothing else in the system changes between the user's first and second call, with no re-validation or expiry check at the second step.
- A value cached in local memory/storage at the top of a function that could be invalidated by a call made partway through the same function, but is used again afterward as if still valid.
- Order-of-operations bugs where an action is permitted based on a condition that the action ITSELF then invalidates, but nothing re-checks it (e.g. a condition checked before a state-mutating step that changes the very thing just checked).
- A global or protocol-level configuration value (a fee, rate, penalty, or any other adjustable parameter) that an individual record — an order, a position, an agreement, a commitment made by a specific party at a specific time — is supposed to lock in at the moment that record is created. When the global value changes later, does the existing record keep using the value that was in effect when IT was created (a real snapshot, usually a value copied into the record's own storage), or does it silently re-read whatever the global value happens to be at the moment it's next touched? A party with no say in the later change bearing a cost that shifted after they already committed is the signature of this bug — trace every such value back to its actual read site at the moment it's used, not to where it's declared or documented as being set.
"""

EDGE_CASE = """\
Within this lens, be exhaustive.

For every numeric input, array/collection, and time or size parameter, mentally test the degenerate and boundary values — zero, one, the maximum representable value, an empty collection, and the exact edge of any valid range — and check whether the code treats them the same as the "normal" middle-of-the-range case. Spend the most effort on the first pattern below before moving to the rest — it is the highest-yield one for this pass:
- **An exchange rate, price, or ratio between two different assets/units where the smallest expressible step is set by whichever SIDE has FEWER decimals**, not by the side that needs fine-grained precision. Find every "must be >= 1" or "must be nonzero" check on an integer rate/price and ask: 1 raw unit of which asset does that floor actually correspond to in real terms? If the counted side has few decimals (say, 6 or fewer), that floor of "1" can already represent a real-world value far too coarse to price a legitimately low-value counterpart asset — the low-decimal side becomes an accidental minimum-price wall that silently blocks or badly mis-prices anything cheaper than it, even though nothing about the rate calculation looks wrong for mid-range values.
- Zero-value inputs: a zero amount, zero address, zero duration, or zero-length array that the code doesn't explicitly reject — does it silently succeed, produce a free mint or no-op transfer, or divide by zero?
- Off-by-one conditions: `<` vs `<=`, `>` vs `>=` at a range boundary — an exact expiry timestamp, an exact cap, an exact whitelist/allowlist count — treated inconsistently between the check and the actual limit being enforced.
- Unbounded growth: a loop or computation over an array, mapping-derived list, or set that grows over time with no cap — does its gas cost or behavior break, revert, or become exploitable once the collection is large enough (denial of service, or a different code path taken once a length threshold is crossed)?
- A rate, share, or per-unit constant derived ONCE by dividing one caller- or config-supplied quantity by another (a total split across a count, an amount split across a duration or repetition parameter) and then stored and reused for that entity's entire remaining lifetime. Don't just check the formula in isolation - check what happens when the DIVISOR is set close to, or larger than, the DIVIDEND: integer division floors the stored constant to zero (silently zeroing or freezing every future payout derived from it, not just the current call) or to a value so small the entity's outcome is gutted. Because the constant is computed once and persisted, this is a permanent, one-shot failure baked in at creation time - not a per-call rounding error that stays small - so trace every value that is divided once and stored, not just values that are divided repeatedly.
- First-of-its-kind or last-of-its-kind cases: the very first deposit into an empty pool/vault, the very last withdrawal that drains it to exactly zero, the first or last element of an array being handled by different logic than the general case (initialization defaults, a loop's boundary index).
- Maximum-value inputs: a caller-supplied amount, duration, or count at or near the type's maximum — does arithmetic on it overflow, wrap, or get silently truncated by a downcast?
"""

# Added to every lens prompt: pushes the model to walk every function instead of
# stopping after the first couple of issues.
COVERAGE = """\
# Coverage
Do not stop after the first one or two issues you notice. Walk every contract and every state-changing function in the codebase — deposits, withdrawals, transfers, admin actions, and any view function that gates a money-moving path — and check each one against the guarantees above before you finalize your answer. A contract with five real bugs should produce five findings, not whichever one caught your attention first. This does not relax the evidence bar above: report every real bug you can back with evidence, and only those.
"""