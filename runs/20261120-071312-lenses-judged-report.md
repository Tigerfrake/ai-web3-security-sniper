# Audit report: arcadia-finance__arcadia-alm

_2026-11-20 · pipeline `lenses-judged` · model `openai/gpt-5.6-luna`_

> These findings and proofs of concept were written by a model. Nothing in this report has been compiled, run or reviewed by a person. Confirm every finding against the code before relying on it, and run every PoC before trusting it.

**Scope:** `/home/tigefrake/Documents/Web3/Contests/Sherlock/Arcadia/arcadia-finance__arcadia-alm/src`
**Findings:** 20 (9 medium, 11 low)

## Summary

| # | Severity | Title | Location | PoC |
|---|---|---|---|---|
| 1 | medium | [Factory validates oracle capacity instead of initialized observation cardinality](#f1) | `factory/ALMFactory.sol:186-190, createCore` | - |
| 2 | medium | [Reward accumulator permanently discards per-checkpoint fractional rewards](#f2) | `core/libraries/state/RewardsLib.sol:296-311 and 228-243` | - |
| 3 | medium | [Protocol swap-fee changes are applied retroactively to staked-position fees](#f3) | `core/ALMAdminExtension.sol:setProtocolFees; core/libraries/state/Range` | - |
| 4 | medium | [Unbounded synchronous entry and exit functions are sandwichable](#f4) | `vaults/ALMVaultSync.sol:88-109, 140-161, 268-295, 307-335` | - |
| 5 | medium | [Settled asynchronous deposits bypass the per-user share cap](#f5) | `core/libraries/state/QueueLib.sol:46-78; core/ALMKeeperExtension.sol:7` | - |
| 6 | medium | [Penalty configuration changes are ignored while windowEnd is zero](#f6) | `core/libraries/state/RangesLib.sol:301-304 and core/libraries/state/Re` | - |
| 7 | medium | [Asynchronous requests can be settled with zero output](#f7) | `core/ALMKeeperExtension.sol:766-779 and core/ALMKeeperExtension.sol:73` | - |
| 8 | medium | [One-raw-unit forced swap creates a minimum-output wall for small deposits](#f8) | `vaults/ALMVaultSync.sol:219-230` | - |
| 9 | medium | [Approved keepers can submit empty plans to lock out other keepers](#f9) | `core/ALMKeeperExtension.sol:72-146, execute` | - |
| 10 | low | [Core can be registered before the shared synchronous extension is deployed](#f10) | `factory/abstracts/base/BaseFactory.sol:50-54, 280-309` | - |
| 11 | low | [Fee-on-transfer async deposits are rejected after funds are transferred](#f11) | `vaults/ALMVaultAsync.sol:95-99; core/ALMCore.sol:373-383` | - |
| 12 | low | [Nominal token transfers overcredit the core for fee-on-transfer pool tokens](#f12) | `core/ALMAdminExtension.sol:404-410 and core/ALMCore.sol:167-175` | - |
| 13 | low | [Protocol fee transfers make the pool-token ledger insolvent for fee-on-transfer tokens](#f13) | `core/libraries/state/PoolTokensLib.sol:79-91` | - |
| 14 | low | [Fee-on-transfer or rebasing reward tokens corrupt reward balance accounting](#f14) | `core/libraries/state/RewardsLib.sol:124-129 and 324-340` | - |
| 15 | low | [Negative rebases make pool-token reserves permanently stale](#f15) | `core/libraries/state/PoolTokensLib.sol:106-119 and 148-155` | - |
| 16 | low | [An unbounded TWAP window can disable all price-dependent operations](#f16) | `core/ALMAdminExtension.sol:setDeviation (204-220); shared/libraries/ve` | - |
| 17 | low | [The minimum plan interval has no upper bound and can freeze keeper processing](#f17) | `core/ALMAdminExtension.sol:setPlanLimits (160-174); core/ALMKeeperExte` | - |
| 18 | low | [Fee recipient can be changed to an asynchronous vault, permanently stranding protocol fees](#f18) | `core/ALMAdminExtension.sol:setProtocolFees; factory/ALMFactory.sol:cre` | - |
| 19 | low | [Post-seed cap setters accept zero and can disable all normal minting](#f19) | `core/ALMAdminExtension.sol:setPerUserCap, _setPerUserCap, setTotalCap,` | - |
| 20 | low | [Deviation configuration accepts zero bands and can make live vaults and keeper plans unquotable](#f20) | `core/ALMAdminExtension.sol:setDeviation; core/libraries/state/ConfigLi` | - |

## Findings

<a id="f1"></a>

### 1. [MEDIUM] Factory validates oracle capacity instead of initialized observation cardinality

- **Location:** `factory/ALMFactory.sol:186-190, createCore`
- **Found by:** lifecycle#1, edge_case_boundary#2
- **Judge's note:** 2 pass(es): lifecycle#1, edge_case_boundary#2. Condition: The pool has observationCardinalityNext >= 300 but its initialized observationCardinality is below 300. createCore validates the target cardinality returned in slot0 rather than the initialized cardinality. A core can therefore be created before its oracle has enough history, causing TWAP-dependent lifecycle operations to revert until observations accumulate.

**Description**

createCore reads both observationCardinality and observationCardinalityNext from slot0 but validates observationCardinalityNext. A pool can therefore pass creation with observationCardinalityNext >= 300 while its currently initialized observationCardinality is still below the required minimum.

**Impact**

The factory can register and deploy a core for a pool whose TWAP oracle cannot yet provide the configured observation window. Subsequent seed-adjacent quoting, synchronous accounting, and keeper deviation checks can revert or remain unusable until enough observations are accumulated, despite the factory's stated minimum-cardinality guarantee.

**Vulnerable code** (read from your files)

`factory/ALMFactory.sol` lines 177-205

```solidity
  177      function createCore(address pool, address feeRecipient, Deployment[] calldata deployments) external onlySteward { //@audit-ok
  178          // Checks.
  179          if (getCore[pool] != address(0) || pending[pool].feeRecipient != address(0)) {
  180              revert CoreExists();
  181          }
  182          if (feeRecipient == address(0) || feeRecipient == computeAddress(pool, CONTRACT_CORE)) {
  183              revert InvalidRecipient();
  184          }
  185  
  186          // Cache the number of observations the pool's oracle is set to hold.
  187          (,,,, uint16 observationCardinalityNext,) = IMetadexCLPool(pool).slot0();
  188  
  189          // Checks.
  190          if (observationCardinalityNext < MIN_OBSERVATION_CARDINALITY) revert ObservationCardinalityTooLow();
  191  
  192          // Cache the gauge.
  193          address gauge = IMetadexCLPool(pool).gauge();
  194  
  195          // Checks.
  196          if (IFactoryRegistry(FACTORY_REGISTRY).gaugeToTarget(gauge) != pool) revert GaugeNotValid();
  197          if (IMetadexCLGauge(gauge).voter() != LEAF_VOTER) revert VoterMismatch();
  198          if (IMetadexCLGauge(gauge).gaugeFactory() != GAUGE_FACTORY) revert GaugeFactoryMismatch();
  199  
  200          // Update State.
  201          pending[pool] = PendingCreation({ feeRecipient: feeRecipient, contractsDeployed: 0 });
  202  
  203          // Deploy the contracts named in the deployments.
  204          _create(pool, deployments);
  205      }
```

**Exploit steps**

1. Use a valid pool whose slot0 reports observationCardinality below 300 but observationCardinalityNext equal to or above 300.
2. Call createCore for the pool; the check at line 190 passes because it uses observationCardinalityNext.
3. Deploy, configure, and seed the core with a nonzero TWAP window.
4. Call a path that invokes MetadexOracle.consult, such as a synchronous quote, accounting view, mint, or keeper execute.
5. The oracle attempts to use a historical observation that is not initialized, causing the operation to revert or preventing the core from operating until the pool accumulates the missing observations.

---

<a id="f2"></a>

### 2. [MEDIUM] Reward accumulator permanently discards per-checkpoint fractional rewards

- **Location:** `core/libraries/state/RewardsLib.sol:296-311 and 228-243`
- **Found by:** math_precision#1, math_precision#2
- **Judge's note:** 2 pass(es): math_precision#1, math_precision#2. Condition: Reward credits or account accruals are repeatedly smaller than the relevant 1e18-per-share precision threshold. getRewardPerShare advances highWater by the full unrounded total even when the accumulator receives a rounded-down increment, and account paid markers are likewise advanced after flooring. The resulting reward-token remainder remains held but is no longer claimable.

**Description**

checkpointing computes the reward-per-share increment as `credit.fullMulDiv(1e18, supply)`, rounding down, but then advances `highWater` to the full unrounded `total` at line 302. Any remainder below one share unit is therefore treated as already distributed even though it was never added to `rewardPerShare`. Account accrual at lines 228-243 also rounds down and advances each account's paid marker, permanently discarding its fractional remainder. The discarded reward remains in the core's token balance but is no longer represented by any holder or protocol claim.

**Impact**

Holder and protocol reward balances are understated and reward tokens can become permanently unclaimable. With a large share supply, repeated small emissions/checkpoints can lose nearly the entire reward amount from each checkpoint; repeated transfers or claims can also accumulate account-level rounding losses.

**Vulnerable code** (read from your files)

`core/libraries/state/RewardsLib.sol` lines 226-245

```solidity
  226          if (accumulator == rewardPerSharePaid) return;
  227  
  228          // Calculate the reward the balance earned since the account's last credit.
  229          uint256 amountReward;
  230          // Unchecked: rewardPerShare can underflow, what matters is the delta in rewardPerShare between two interactions.
  231          unchecked {
  232              amountReward = shares.fullMulDiv(accumulator - rewardPerSharePaid, 1e18);
  233          }
  234  
  235          // Update State.
  236          if (isCore) {
  237              rewards.protocolFees += SafeCastLib.toUint128(amountReward);
  238              rewards.protocolRewardPerSharePaid = accumulator;
  239          } else {
  240              RewardAccount storage rewardAccount = rewards.rewardAccounts[account];
  241              rewardAccount.rewardOwed += SafeCastLib.toUint128(amountReward);
  242              rewardAccount.rewardPerSharePaid = accumulator;
  243          }
  244      }
  245
```

`core/libraries/state/RewardsLib.sol` lines 294-313

```solidity
  294          }
  295  
  296          // If the lifetime reward exceeds the high water, add the excess to the credit.
  297          if (total > highWater) {
  298              // Unchecked: the check above bounds the subtraction, and the sum of two reward token amounts cannot overflow.
  299              unchecked {
  300                  credit += total - highWater;
  301              }
  302              highWater = total;
  303          }
  304  
  305          // Spread the credit over the aLP supply as reward per share.
  306          rewardPerShare = state.rewards.rewardPerShare;
  307          if (credit > 0 && supply > 0) {
  308              // Unchecked: rewardPerShare can overflow, what matters is the delta in rewardPerShare between two interactions.
  309              unchecked {
  310                  rewardPerShare = rewardPerShare + SafeCastLib.toUint128(credit.fullMulDiv(1e18, supply));
  311              }
  312          }
  313      }
```

**Exploit steps**

1. Seed a core with a sufficiently large share supply, for example greater than `1e18` share units.
2. Allow the gauge to accrue a small reward amount such that `credit * 1e18 / totalSupply()` rounds to zero, or accrue a larger amount with a nonzero fractional remainder.
3. Have any holder checkpoint the core by transferring shares, claiming emissions, or otherwise invoking a share-accounting interaction.
4. Observe that `rewards.highWater` advances to the full lifetime reward while `rewards.rewardPerShare` does not increase (or increases only by the floored amount).
5. Repeat the accrual and checkpoint process over many intervals; the reward tokens remain in the core balance but cannot be attributed or claimed because future checkpoints compare against the already-advanced `highWater`.

---

<a id="f3"></a>

### 3. [MEDIUM] Protocol swap-fee changes are applied retroactively to staked-position fees

- **Location:** `core/ALMAdminExtension.sol:setProtocolFees; core/libraries/state/RangesLib.sol:326-362; core/libraries/state/PoolTokensLib.sol:42-60`
- **Found by:** admin_config#1, admin_config#2
- **Judge's note:** 2 pass(es): admin_config#1, admin_config#2. Condition: Swap fees accrue only on staked positions before governance changes protocolSwapFeeBps. setProtocolFees collects only unstaked-position fees before changing the rate, while later staked-fee collection applies the new rate. Fees earned before the change can therefore be retroactively over- or under-charged.

**Description**

setProtocolFees attempts to account for fees at the old rate by calling state.collectFees, but RangesLib.collectFees only collects fees from unstaked positions. Fees accrued by staked positions remain uncollected. When those positions are later unstaked or removed, decreaseStakedLiquidityAndCollect returns their accumulated fees and creditCollected applies the then-current protocolSwapFeeBps, so a fee-rate change retroactively charges the new rate on fees earned before the change.

**Impact**

If the protocol swap fee is increased, users lose the difference on all fees accrued by staked liquidity before the change. If it is decreased, the protocol loses fees that should have been charged under the previous configuration.

**Vulnerable code** (read from your files)

`core/ALMAdminExtension.sol` lines 229-257

```solidity
  229      function setProtocolFees(uint16 newProtocolEmissionFeeBps, uint16 newProtocolSwapFeeBps, address newFeeRecipient) //@audit-ok
  230          external
  231          nonReentrant
  232          onlyFactory
  233      {
  234          // Checks.
  235          if (newProtocolEmissionFeeBps > ConfigLib.MAX_FEE_BPS || newProtocolSwapFeeBps > ConfigLib.MAX_FEE_BPS) {
  236              revert InvalidFee();
  237          }
  238          if (newFeeRecipient == address(0) || newFeeRecipient == address(this)) revert InvalidRecipient();
  239  
  240          // Collect the swap fees at the old fees.
  241          State storage state = _state();
  242          CoreImmutables memory immutables = CalldataLogic.decodeCoreImmutables();
  243          (TokenDelta fees,,) = state.collectFees(POSITION_MANAGER, PoolLogic.sqrtPriceX96(immutables.pool));
  244          state.creditCollected(TokenDelta.wrap(0), fees);
  245  
  246          // Claim all emissions at the old fees, reverting when a penalty window hides some.
  247          if (state.claimGaugeEmissions(immutables.gauge, GAUGE_FACTORY)) revert RewardsPending();
  248          state.checkpoint(totalSupply(), REWARD_TOKEN, immutables.gauge, GAUGE_FACTORY, LEAF_VOTER);
  249  
  250          // Update State.
  251          Config storage config = state.config;
  252          config.protocolEmissionFeeBps = newProtocolEmissionFeeBps;
  253          config.protocolSwapFeeBps = newProtocolSwapFeeBps;
  254          config.feeRecipient = newFeeRecipient;
  255  
  256          emit ProtocolFeesSet(newProtocolEmissionFeeBps, newProtocolSwapFeeBps, newFeeRecipient);
  257      }
```

`core/libraries/state/RangesLib.sol` lines 324-364

```solidity
  324       * @return amount1 The token1 principal of every range.
  325       */
  326      function collectFees(State storage state, address positionManager, uint160 sqrtPriceX96) //@audit-ok
  327          internal
  328          returns (TokenDelta fees, uint256 amount0, uint256 amount1)
  329      {
  330          Range[] storage ranges = state.ranges;
  331          uint256 length = ranges.length;
  332          IMetadexCLPositionManager.CollectParams memory params;
  333          for (uint256 i; i < length; ++i) {
  334              // If the range has no liquidity, skip it.
  335              Range storage range = unsafeAccess(ranges, i);
  336              uint128 unstakedLiquidity =
  337                  IMetadexCLPositionManager(positionManager).positions(range.unstakedTokenId).liquidity;
  338              uint128 liquidity;
  339              // Unchecked: both sides are positions on the range's ticks, within the pool's max liquidity per tick.
  340              unchecked {
  341                  liquidity = unstakedLiquidity + range.stakedLiquidity;
  342              }
  343              if (liquidity == 0) continue;
  344  
  345              // Calculate the range's principal (both sides, at the given price) and add it to the totals.
  346              {
  347                  (uint256 rangeAmount0, uint256 rangeAmount1) =
  348                      CLMath.getPrincipalAmounts(sqrtPriceX96, range.tickLower, range.tickUpper, liquidity);
  349                  // Unchecked: each range's amounts are below 2^224 and there are at most MAX_RANGE_CAP ranges.
  350                  unchecked {
  351                      amount0 += rangeAmount0;
  352                      amount1 += rangeAmount1;
  353                  }
  354              }
  355  
  356              // If the unstaked side has no liquidity, skip its fee collection.
  357              if (unstakedLiquidity == 0) continue;
  358  
  359              // Collect the fees of the unstaked side.
  360              params.tokenId = range.unstakedTokenId;
  361              fees = fees.add(PositionManagerLogic.collect(positionManager, params));
  362          }
  363      }
  364
```

`core/libraries/state/PoolTokensLib.sol` lines 40-62

```solidity
   40       * @return delta The token amounts credited to the buffer.
   41       */
   42      function creditCollected(State storage state, TokenDelta principal, TokenDelta fees) //@audit-ok
   43          internal
   44          returns (TokenDelta delta)
   45      {
   46          // From collected fees, subtract share for the protocol.
   47          uint256 bps = state.config.protocolSwapFeeBps;
   48          (uint256 fees0, uint256 fees1) = TokenDeltaLib.toAmounts(fees);
   49          (uint256 protocolFee0, uint256 protocolFee1) =
   50              (fees0.fullMulDiv(bps, ConfigLib.BPS_DENOMINATOR), fees1.fullMulDiv(bps, ConfigLib.BPS_DENOMINATOR));
   51  
   52          // Calculate the buffer delta (principal plus net collected fees).
   53          // Unchecked: the protocol fee is at most half of the collected fees.
   54          unchecked {
   55              delta = principal.add(TokenDeltaLib.fromAmounts(fees0 - protocolFee0, fees1 - protocolFee1));
   56          }
   57  
   58          // Update State.
   59          state.poolTokens.protocolFees.applyDelta(TokenDeltaLib.fromAmounts(protocolFee0, protocolFee1));
   60          state.poolTokens.buffer.applyDelta(delta);
   61  
   62          // forge-lint: disable-next-line(reentrancy-events)
```

**Exploit steps**

1. Seed a core and execute a keeper plan that opens and stakes a range.
2. Allow the staked position to accrue pool fees while its fees remain uncollected.
3. Have the admin call setProtocolFees to change protocolSwapFeeBps; the setter only collects unstaked-position fees.
4. Later execute a burn, unstake, or partial decrease that collects the staked position's accrued fees.
5. Observe that creditCollected calculates the protocol share using the new protocolSwapFeeBps for the entire collected amount, including fees accrued before the configuration change.

---

<a id="f4"></a>

### 4. [MEDIUM] Unbounded synchronous entry and exit functions are sandwichable

- **Location:** `vaults/ALMVaultSync.sol:88-109, 140-161, 268-295, 307-335`
- **Found by:** adversarial#1
- **Judge's note:** 1 pass(es): adversarial#1. Condition: A user chooses an unbounded synchronous entry or exit overload and a profitable same-block price sandwich is possible. The default deposit, mint, redeem, and withdraw overloads omit caller slippage limits; their bounded flag only constrains movement relative to the in-transaction snapshot. An attacker can move and reverse the pool price around the victim transaction, leaving the victim with worse execution.

**Description**

The default synchronous deposit, mint, redeem, and withdraw entry points execute against the pool's current price without caller-supplied slippage protection. `deposit(uint256,address)` calls `_deposit(..., true)` and never checks a minimum share amount; `mint(uint256,address)` calls `_mint(..., true)` and never checks a maximum asset amount; `redeem(uint256,address,address)` calls `_burnAndSwap(..., true)` and never checks a minimum asset amount; and `withdraw(uint256,address,address)` calls `_withdraw(..., true)` and never checks a maximum share amount. The bounded flag only limits the swap relative to the price observed inside the victim transaction, so it does not protect against a prior same-block price movement. The protected overloads exist, but callers using the standard overloads have no protection.

**Impact**

An attacker can sandwich a victim's unbounded transaction by moving the pool price before it executes and reversing the move afterward. The victim can receive fewer aLP shares for a deposit, pay more assets for a mint, receive fewer assets for a redeem, or burn more shares for a withdrawal, with the difference accruing to the attacker through the pool trade.

**Vulnerable code** (read from your files)

`vaults/ALMVaultSync.sol` lines 86-111

```solidity
   86       * @dev Keeps the swap within the core's max swap cost.
   87       */
   88      function deposit(uint256 assets, address receiver) external nonReentrant whenNotPaused returns (uint256 shares) { //@audit-ok
   89          shares = _deposit(assets, receiver, true);
   90      }
   91  
   92      /**
   93       * @notice Deposits assets and mints shares.
   94       * @param assets The asset amount paid.
   95       * @param receiver The account the shares are minted to.
   96       * @param minShares The least aLP the caller accepts.
   97       * @return shares The aLP shares minted.
   98       */
   99      function deposit(uint256 assets, address receiver, uint256 minShares)
  100          external
  101          nonReentrant
  102          whenNotPaused
  103          returns (uint256 shares)
  104      { //@audit-ok
  105          shares = _deposit(assets, receiver, false);
  106  
  107          // Checks.
  108          if (shares < minShares) revert InsufficientOutput();
  109      }
  110  
  111      /**
```

`vaults/ALMVaultSync.sol` lines 138-163

```solidity
  138       * @dev Keeps the swap within the core's max swap cost.
  139       */
  140      function mint(uint256 shares, address receiver) external nonReentrant whenNotPaused returns (uint256 assets) { //@audit-ok
  141          assets = _mint(shares, receiver, true);
  142      }
  143  
  144      /**
  145       * @notice Mints shares for assets.
  146       * @param shares The aLP shares minted.
  147       * @param receiver The account the shares are minted to.
  148       * @param maxAssets The most the caller pays.
  149       * @return assets The asset amount paid.
  150       */
  151      function mint(uint256 shares, address receiver, uint256 maxAssets)
  152          external
  153          nonReentrant
  154          whenNotPaused
  155          returns (uint256 assets)
  156      { //@audit-ok
  157          assets = _mint(shares, receiver, false);
  158  
  159          // Checks.
  160          if (assets > maxAssets) revert ExcessiveInput();
  161      }
  162  
  163      /**
```

`vaults/ALMVaultSync.sol` lines 266-297

```solidity
  266       * @dev Keeps the sale within the core's max swap cost.
  267       */
  268      function redeem(uint256 shares, address receiver, address owner)
  269          external
  270          nonReentrant
  271          whenNotPaused
  272          returns (uint256 assets)
  273      { //@audit-ok
  274          assets = _burnAndSwap(shares, receiver, owner, true);
  275      }
  276  
  277      /**
  278       * @notice Redeems shares for assets.
  279       * @param shares The aLP shares burned.
  280       * @param receiver The account the assets go to.
  281       * @param owner The account the shares are burned from.
  282       * @param minAssets The least the caller accepts.
  283       * @return assets The asset amount paid out.
  284       */
  285      function redeem(uint256 shares, address receiver, address owner, uint256 minAssets)
  286          external
  287          nonReentrant
  288          whenNotPaused
  289          returns (uint256 assets)
  290      { //@audit-ok
  291          assets = _burnAndSwap(shares, receiver, owner, false);
  292  
  293          // Checks.
  294          if (assets < minAssets) revert InsufficientOutput();
  295      }
  296  
  297      /**
```

`vaults/ALMVaultSync.sol` lines 305-337

```solidity
  305       * @dev Keeps the sale within the core's max swap cost.
  306       */
  307      function withdraw(uint256 assets, address receiver, address owner)
  308          external
  309          nonReentrant
  310          whenNotPaused
  311          returns (uint256 shares)
  312      { //@audit-ok
  313          shares = _withdraw(assets, receiver, owner, true);
  314      }
  315  
  316      /**
  317       * @notice Withdraws assets for shares.
  318       * @param assets The asset amount asked for.
  319       * @param receiver The account the assets go to.
  320       * @param owner The account the shares are burned from.
  321       * @param maxShares The most aLP the caller burns.
  322       * @return shares The aLP shares burned.
  323       * @dev Deviates from ERC-4626: sells all the other pool token the burn releases and pays at least assets.
  324       */
  325      function withdraw(uint256 assets, address receiver, address owner, uint256 maxShares)
  326          external
  327          nonReentrant
  328          whenNotPaused
  329          returns (uint256 shares)
  330      { //@audit-ok
  331          shares = _withdraw(assets, receiver, owner, false);
  332  
  333          // Checks.
  334          if (shares > maxShares) revert ExcessiveInput();
  335      }
  336  
  337      /**
```

**Exploit steps**

1. Identify a pending victim transaction using one of the unbounded overloads, such as `deposit(assets, receiver)` or `redeem(shares, receiver, owner)`.
2. Front-run it with a sufficiently funded pool swap that moves the pool price in the direction that worsens the victim's conversion while remaining inside the configured TWAP and max-swap-cost checks.
3. Allow the victim transaction to execute. Its snapshot and swap are calculated from the manipulated price, and the function performs no user minimum-output or maximum-input check.
4. Back-run with the opposite pool swap to restore the price and realize the sandwich profit.
5. Repeat for the corresponding unbounded mint or withdraw overload, using the opposite price direction.

---

<a id="f5"></a>

### 5. [MEDIUM] Settled asynchronous deposits bypass the per-user share cap

- **Location:** `core/libraries/state/QueueLib.sol:46-78; core/ALMKeeperExtension.sol:766-775; core/ALMCore.sol:475-488`
- **Found by:** temporal_staleness#1, temporal_staleness#2, edge_case_boundary#2
- **Judge's note:** 3 pass(es): temporal_staleness#1, temporal_staleness#2, edge_case_boundary#2. Condition: A pending deposit's actual settlement share output exceeds its request-time pendingShares reservation because the core value or exchange rate changes before settlement. The request-time reservation is included in the cap check, but _settleDeposits validates only totalCap and claim-to-controller skips the per-user check. A later settlement can therefore credit a controller with more shares than perUserCap.

**Description**

A deposit request reserves per-user capacity using a `pendingShares` estimate calculated at request time in `QueueLib.requestDeposit`. When the request is later settled, `_settleDeposits` checks only the total cap before minting the actual settlement shares into core escrow; it never revalidates the controller's per-user cap. During `claimDepositRequest`, the claimable shares are credited and `_transferFromEscrow` explicitly skips the cap check when `receiver == controller`. Therefore, a later price or exchange-rate change can make the actual shares materially exceed the stale request-time reservation without any subsequent cap validation.

**Impact**

A controller can receive more aLP than `perUserCap`, defeating the protocol's per-account exposure limit and allowing concentration beyond governance risk controls. The excess can be created by ordinary market movement between request and settlement, or by timing settlement after a favorable price change.

**Vulnerable code** (read from your files)

`core/libraries/state/QueueLib.sol` lines 44-80

```solidity
   44       * @param sqrtPriceX96 The pool's spot price.
   45       */
   46      function requestDeposit( //@audit-ok
   47          State storage state,
   48          Queue storage deposits,
   49          address controller,
   50          bool isToken0,
   51          uint256 assets,
   52          uint160 sqrtPriceX96
   53      ) internal {
   54          // Calculate the pending shares of the requested assets.
   55          uint256 pendingShares = state.share.getPendingShares(isToken0, assets, sqrtPriceX96);
   56  
   57          // Credit the controller's settled deposit, if any, to its claimable pile.
   58          creditDeposit(state, deposits, controller);
   59  
   60          // Cache the pending epoch.
   61          {
   62              uint32 pendingEpoch = deposits.pendingEpoch;
   63  
   64              // Add the request to the controller's record in the pending epoch.
   65              record(
   66                  deposits.records[controller],
   67                  deposits.epochs[pendingEpoch],
   68                  pendingEpoch,
   69                  controller,
   70                  assets,
   71                  pendingShares
   72              );
   73          }
   74  
   75          // Update State.
   76          ShareAccount storage shareAccount = state.share.shareAccounts[controller];
   77          shareAccount.pendingShares += SafeCastLib.toUint128(pendingShares);
   78          state.poolTokens.escrowed.applyDelta(TokenDeltaLib.single(isToken0, assets.toInt128()));
   79      }
   80
```

`core/ALMKeeperExtension.sol` lines 764-777

```solidity
  764       * @param shares The aLP the epoch is minted.
  765       */
  766      function _settleDeposits(State storage state, address vault, uint256 assets, uint256 shares) internal { //@audit-ok
  767          // If the plan cleared no deposit of the vault, return.
  768          if (assets == 0) return;
  769  
  770          // Check that the minted shares stay within the total cap.
  771          state.checkTotalCap(totalSupply() + shares);
  772  
  773          // Mint the shares to the core's escrow.
  774          _mint(address(this), shares);
  775  
  776          // Settle the cleared epoch at the minted shares.
  777          Queue storage deposits = state.vaultQueues[vault].deposits;
```

`core/ALMCore.sol` lines 473-490

```solidity
  473       * @return shares The aLP shares transferred.
  474       */
  475      function claimDepositRequest(address controller, uint256 assets, uint256 maxShares, address receiver) //@audit-ok
  476          external
  477          nonReentrant
  478          returns (uint256 shares)
  479      {
  480          // Checks.
  481          _requireAsyncVault(msg.sender);
  482  
  483          // Remove the claimed shares from the controller's claimable shares.
  484          State storage state = _state();
  485          shares = state.claimDeposit(state.vaultQueues[msg.sender].deposits, controller, assets, maxShares);
  486  
  487          // Transfer the shares from escrow to the receiver.
  488          _transferFromEscrow(state, controller, receiver, shares);
  489      }
  490
```

**Exploit steps**

1. Ensure the core is seeded and configured with a finite `perUserCap` and submit an asynchronous deposit for a controller while the request-time `pendingShares` estimate is below that cap.
2. Allow the pool price or the core's last exchange rate to move so that the shares calculated for the deposit's settlement are greater than the original `pendingShares` reservation and exceed the controller's remaining cap.
3. Have a keeper clear and settle the deposit epoch. `_settleDeposits` checks only `totalSupply() + shares` against `totalCap` and mints the actual settlement shares into core escrow.
4. Call the async vault's `deposit` function for the controller and use the controller itself as the receiver. The claimable shares are transferred from escrow, but `_transferFromEscrow` skips `checkPerUserCap` when receiver equals controller.
5. The controller's aLP balance plus any claimable or pending exposure is now above `perUserCap`.

---

<a id="f6"></a>

### 6. [MEDIUM] Penalty configuration changes are ignored while windowEnd is zero

- **Location:** `core/libraries/state/RangesLib.sol:301-304 and core/libraries/state/RewardsLib.sol:271-294`
- **Found by:** temporal_staleness#1, temporal_staleness#2
- **Judge's note:** 2 pass(es): temporal_staleness#1, temporal_staleness#2. Condition: The external gauge penalty configuration changes from inactive to active while an already-staked range has windowEnd cached as zero. stake leaves windowEnd zero when no penalty was active, and getRewardPerShare skips hidden-emission recomputation whenever that cache is zero. After a later gauge configuration change, gross emissions can be credited even though the gauge still withholds them during the newly active penalty window.

**Description**

RangesLib.stake leaves state.config.windowEnd at zero whenever the effective penalty configuration at stake time has penaltyRate == 0 or minStakeBlocks == 0. RewardsLib.getRewardPerShare only calls EmissionsLogic.getHiddenEmissions, which reads the live penalty configuration and detects hidden emissions, when the cached windowEnd is nonzero. If the gauge factory later changes the effective penalty configuration to introduce a penalty window for an already-staked range, the stale zero windowEnd causes the hidden-emission calculation to be skipped entirely.

**Impact**

During the newly introduced penalty window, gross gauge emissions can be credited to holders even though claimGaugeEmissions skips the range and the emissions are not transferable. Once the window ends, the gauge pays only the post-penalty amount, while the reward-per-share accumulator may already have been raised using the pre-penalty gross amount. The difference can remain as unpayable reward debt, and getRewardOwed also reports an amount based on the stale accounting.

**Vulnerable code** (read from your files)

`core/libraries/state/RangesLib.sol` lines 299-306

```solidity
  299          range.stakedBlock = SafeCastLib.toUint48(blockNumber);
  300  
  301          // If the gauge penalises an early unstake, extend the window end to this stake's window.
  302          if (config.penaltyRate == 0 || config.minStakeBlocks == 0) return;
  303          uint256 windowEnd = blockNumber + config.minStakeBlocks;
  304          if (windowEnd > state.config.windowEnd) state.config.windowEnd = uint48(windowEnd);
  305      }
  306
```

`core/libraries/state/RewardsLib.sol` lines 269-296

```solidity
  269          address leafVoter
  270      ) internal view returns (uint128 rewardPerShare, uint256 highWater, uint256 preCredited, uint48 windowEnd) {
  271          // Cache the high water, the pre-credit and the window end.
  272          (highWater, preCredited, windowEnd) =
  273          (state.rewards.highWater, state.rewards.preCredited, state.config.windowEnd);
  274  
  275          // If a window may be open, fold a drop in the hidden emissions or pre-credit a rise.
  276          uint256 credit;
  277          if (windowEnd != 0) {
  278              uint256 hidden;
  279              (hidden, windowEnd) = EmissionsLogic.getHiddenEmissions(state, gauge, gaugeFactory, leafVoter);
  280  
  281              // Calculate the hidden emissions net of the protocol share.
  282              // Unchecked: the protocol fee is at most half of the hidden emissions.
  283              unchecked {
  284                  hidden -= hidden.fullMulDiv(state.config.protocolEmissionFeeBps, ConfigLib.BPS_DENOMINATOR);
  285              }
  286  
  287              // If the hidden emissions dropped, fold the drop into the high water, else pre-credit the rise.
  288              // Unchecked: the high water and the pre-credit are uint128 values.
  289              unchecked {
  290                  if (hidden < preCredited) highWater += preCredited - hidden;
  291                  else credit = hidden - preCredited;
  292              }
  293              preCredited = hidden;
  294          }
  295  
  296          // If the lifetime reward exceeds the high water, add the excess to the credit.
```

**Exploit steps**

1. Stake a range while the gauge factory's effectivePenaltyConfig reports penaltyRate == 0 or minStakeBlocks == 0; RangesLib.stake leaves state.config.windowEnd equal to zero.
2. Change the gauge factory's effectivePenaltyConfig for that gauge to a positive penaltyRate and a sufficiently large minStakeBlocks so the existing range is now inside a penalty window.
3. While the range is inside that window, call claimEmissions, transfer shares, or otherwise trigger a reward checkpoint.
4. claimGaugeEmissions skips the range because the live penalty window is open, but RewardsLib.getRewardPerShare sees windowEnd == 0 and does not call getHiddenEmissions, so the gross earned amount is credited as ordinary reward-per-share.
5. After the penalty window closes, claim the emissions. The gauge transfers only the non-penalized amount, while the accumulator has already credited the larger gross amount, leaving the penalty difference as unpaid reward debt.

---

<a id="f7"></a>

### 7. [MEDIUM] Asynchronous requests can be settled with zero output

- **Location:** `core/ALMKeeperExtension.sol:766-779 and core/ALMKeeperExtension.sol:735-752`
- **Found by:** edge_case_boundary#1, edge_case_boundary#2
- **Judge's note:** 2 pass(es): edge_case_boundary#1, edge_case_boundary#2. Condition: Rounding makes a nonzero asynchronous deposit or redeem settle to zero output. Settlement does not reject zero shares or zero assets for nonzero inputs, so deposits can be absorbed while minting no shares and redeems can burn escrowed shares while paying no assets. The token0 conversion case in finding 27 is a concrete instance of the same zero-output settlement flaw.

**Description**

Settlement floors the output of nonzero asynchronous requests without enforcing a minimum. Deposit settlement computes `shares0`/`shares1` with `depositValue.fullMulDiv(supplyBefore, valueUp)`, which can return zero for a nonzero deposited amount, then `_settleDeposits` still settles the epoch and mints zero shares. Redeem settlement similarly computes `assets0`/`assets1` with `redeemShares.fullMulDiv(value, supplyBefore)`, can produce zero for nonzero shares, and `_settleRedeems` burns the escrowed shares and settles the epoch with zero assets. The asynchronous request paths only reject an input of zero in `QueueLib.record`; they do not reject a request whose rounded settlement output is zero.

**Impact**

A user can permanently lose a nonzero deposit asset or aLP shares when the request is cleared and settled: the deposit is moved into the core but the user receives zero shares, or the redeeming shares are burned while the user receives zero assets. This is especially reachable for small raw-unit amounts, large vault values, or assets with differing decimals.

**Vulnerable code** (read from your files)

`core/ALMKeeperExtension.sol` lines 764-781

```solidity
  764       * @param shares The aLP the epoch is minted.
  765       */
  766      function _settleDeposits(State storage state, address vault, uint256 assets, uint256 shares) internal { //@audit-ok
  767          // If the plan cleared no deposit of the vault, return.
  768          if (assets == 0) return;
  769  
  770          // Check that the minted shares stay within the total cap.
  771          state.checkTotalCap(totalSupply() + shares);
  772  
  773          // Mint the shares to the core's escrow.
  774          _mint(address(this), shares);
  775  
  776          // Settle the cleared epoch at the minted shares.
  777          Queue storage deposits = state.vaultQueues[vault].deposits;
  778          uint32 lastClearedEpoch = deposits.lastClearedEpoch;
  779          QueueLib.settleEpoch(deposits.epochs[lastClearedEpoch], shares);
  780  
  781          emit DepositEpochSettled(vault, lastClearedEpoch, assets, shares);
```

`core/ALMKeeperExtension.sol` lines 733-754

```solidity
  733       * @param shares The aLP the epoch redeems.
  734       */
  735      function _settleRedeems( //@audit-ok
  736          State storage state,
  737          PlanCache memory cache,
  738          address vault,
  739          bool isToken0,
  740          uint256 assets,
  741          uint256 shares
  742      ) internal {
  743          // If the plan cleared no redeem of the vault, return.
  744          if (shares == 0) return;
  745  
  746          // Burn the shares from the core's escrow.
  747          _burn(address(this), shares);
  748  
  749          // Update State.
  750          Queue storage redeems = state.vaultQueues[vault].redeems;
  751          TokenDelta delta = state.settleRedeems(redeems, isToken0, assets);
  752  
  753          // Update Plan Cache.
  754          cache.applyBufferDelta(delta);
```

**Exploit steps**

1. Seed and configure a core with nonzero supply and value.
2. Submit a nonzero asynchronous deposit whose valued amount satisfies `depositValue * supplyBefore < valueUp` (for example, a one-raw-unit deposit in a sufficiently large vault).
3. Have an approved keeper clear and settle that deposit epoch.
4. Observe that `_settleDeposits` mints zero shares while accepting the nonzero deposited asset; claiming the request returns zero shares.
5. Alternatively, submit a nonzero asynchronous redeem whose valued payout satisfies `redeemShares * value < supplyBefore`.
6. Have a keeper clear and settle the redeem epoch; `_settleRedeems` burns the escrowed shares and records zero assets, so the claim returns zero.

---

<a id="f8"></a>

### 8. [MEDIUM] One-raw-unit forced swap creates a minimum-output wall for small deposits

- **Location:** `vaults/ALMVaultSync.sol:219-230`
- **Found by:** edge_case_boundary#1
- **Judge's note:** 1 pass(es): edge_case_boundary#1. Condition: The optimizer returns amountSwapOut == 0 while the computed price limit differs from the snapshot price. _swapAndMint nevertheless executes an exact-output swap for one raw unit, while the actual output is not reflected in the amountSwapOut constraint. Small deposits can therefore revert or leave an uncredited residual token in the vault.

**Description**

`_swapAndMint` executes an exact-output swap for `max(amountSwapOut, 1)` whenever the optimizer returns a nonzero price movement. When the optimizer's integer math reports `amountSwapOut == 0` but `sqrtPriceLimitX96 != snapshot.sqrtPriceX96`, the vault nevertheless buys one raw unit of the other pool token. The actual output is not added to the `amountSwapOut` parameter passed to the core mint, so the core either rejects the mint because its required output exceeds the quoted zero, or the one raw unit remains as an uncredited residual in the vault. This makes the smallest expressible step depend on the output token's raw-unit precision rather than on the economic size of the deposit.

**Impact**

Legitimate small deposits can revert even though the corresponding economic swap is below one raw unit of the other token. If the mint succeeds with zero required output, the depositor pays for a forced one-unit swap whose output is not credited to the mint and can later be swept to protocol fees, causing value leakage.

**Vulnerable code** (read from your files)

`vaults/ALMVaultSync.sol` lines 217-232

```solidity
  217                      : uint160(FixedPointMathLib.min(sqrtPriceLimitX96, snapshot.getSwapCostLimit(false)));
  218              }
  219              uint256 amountOut;
  220              // Unchecked: amountSwapOut is a non-negative int256 value.
  221              unchecked {
  222                  // The pool rejects a zero output, so a swap that only moves the price to its limit asks for one wei.
  223                  (amountSwapIn, amountOut) = _swap(
  224                      ASSET_IS_TOKEN0,
  225                      -SafeCastLib.toInt256(FixedPointMathLib.max(amountSwapOut, 1)),
  226                      sqrtPriceLimitX96,
  227                      address(this)
  228                  );
  229              }
  230              if (amountOut < amountSwapOut) revert InsufficientOutput();
  231          }
  232
```

**Exploit steps**

1. Use a pool/core state where a small deposit causes `DepositOptimizationMath.computeSwap` to return a changed sqrt price but an integer-rounded `amountSwapOut` of zero; this is reachable when the required output is below one raw unit of the output token.
2. Call the synchronous vault deposit path with that small nonzero deposit.
3. `_swapAndMint` forces an exact-output swap of one raw output unit at line 225 instead of performing no swap.
4. If the core mint needs any nonzero amount of that output token, the `amountMintOut > amountSwapOut` check at line 242 reverts the deposit; otherwise the forced output remains in the vault because only the optimizer's zero `amountSwapOut` is accounted for.
5. Anyone can later call `sweep`, transferring the residual to the core where it is recognized as protocol fees.

---

<a id="f9"></a>

### 9. [MEDIUM] Approved keepers can submit empty plans to lock out other keepers

- **Location:** `core/ALMKeeperExtension.sol:72-146, execute`
- **Found by:** edge_case_boundary#2
- **Judge's note:** 1 pass(es): edge_case_boundary#2. Condition: A malicious approved keeper can submit empty plans while minPlanInterval is positive. execute accepts zero commands but still updates lastPlanAt and completes the plan checks. Repeated empty executions can delay other keepers' real plans, blocking asynchronous settlement and keeper maintenance until the keeper is removed.

**Description**

execute only checks that commands.length equals inputs.length and never requires a nonzero command count. An empty plan still passes price and interval checks, updates lastPlanAt, performs the plan-start accounting, and completes the shortfall and solvency checks.

**Impact**

Any approved keeper can repeatedly submit empty plans and reset lastPlanAt, preventing every other keeper from executing a real plan for minPlanInterval at a time. This can delay asynchronous request settlement and all keeper-driven range and swap maintenance until the keeper is removed.

**Vulnerable code** (read from your files)

`core/ALMKeeperExtension.sol` lines 70-129

```solidity
   70       * @param trustedSqrtPriceX96 The sqrt price the plan was computed against.
   71       */
   72      function execute(bytes calldata commands, bytes[] calldata inputs, uint160 trustedSqrtPriceX96) //@audit-ok
   73          external
   74          nonReentrant
   75          onlyDelegated
   76      {
   77          // Checks.
   78          if (!IALMFactory(FACTORY).isKeeper(address(this), msg.sender)) revert OnlyKeeper();
   79          if (trustedSqrtPriceX96 == 0) revert InvalidPrice();
   80          if (commands.length != inputs.length) revert LengthMismatch();
   81          State storage state = _state();
   82          // Unchecked: both terms are uint32 values.
   83          unchecked {
   84              if (block.timestamp < uint256(state.config.lastPlanAt) + state.config.minPlanInterval) {
   85                  revert PlanTooSoon();
   86              }
   87          }
   88          if (state.config.paused) {
   89              for (uint256 i; i < commands.length; ++i) {
   90                  if (CommandLogic.pausable(uint8(commands[i]))) revert Paused();
   91              }
   92          }
   93  
   94          // Cache the core immutables.
   95          CoreImmutables memory immutables = CalldataLogic.decodeCoreImmutables();
   96  
   97          PlanCache memory cache;
   98          {
   99              // Check that the trusted price is within the deviation from the pool price.
  100              uint160 spotSqrtPriceX96 = state.config.checkTrustedDeviation(immutables.pool, trustedSqrtPriceX96);
  101  
  102              // Update State.
  103              state.config.lastPlanAt = SafeCastLib.toUint32(block.timestamp);
  104  
  105              // Collect the fees and calculate the principal of all ranges.
  106              (TokenDelta fees, uint256 amount0, uint256 amount1) =
  107                  state.collectFees(POSITION_MANAGER, trustedSqrtPriceX96);
  108  
  109              // Update State.
  110              state.creditCollected(TokenDelta.wrap(0), fees);
  111  
  112              // Cache the plan.
  113              cache = PlanCacheLib.start(
  114                  state, immutables, trustedSqrtPriceX96, spotSqrtPriceX96, totalSupply(), amount0, amount1
  115              );
  116          }
  117  
  118          // Reset the emissions checkpoint flag.
  119          _checkpointed().set(false);
  120  
  121          // Run every command of the plan, the clear and cancel steps first.
  122          uint8 previous;
  123          for (uint256 i; i < commands.length; ++i) {
  124              uint8 command = uint8(commands[i]);
  125              if (command <= CommandLogic.CANCEL_REQUESTS && previous > CommandLogic.CANCEL_REQUESTS) {
  126                  revert InvalidOrder();
  127              }
  128              _dispatch(state, cache, command, inputs[i]);
  129              previous = command;
       ...
```

**Exploit steps**

1. Ensure a core is initialized, has a nonzero minPlanInterval, and the attacker is approved as a keeper.
2. Call ALMCore.execute with commands = bytes(0), inputs = an empty bytes[] array, and a trustedSqrtPriceX96 within the configured deviation bands.
3. The call succeeds because an empty command list is accepted, and state.config.lastPlanAt is set to the current timestamp.
4. Have another keeper submit a real plan before minPlanInterval elapses; it reverts with PlanTooSoon.
5. Repeat the empty execution at each interval to continue denying real keeper plans.

---

<a id="f10"></a>

### 10. [LOW] Core can be registered before the shared synchronous extension is deployed

- **Location:** `factory/abstracts/base/BaseFactory.sol:50-54, 280-309`
- **Found by:** lifecycle#1
- **Judge's note:** 1 pass(es): lifecycle#1. Condition: The steward deploys a core before the shared synchronous extension has code at its CREATE2 address. CORE_DEPENDENCIES excludes CONTRACT_SYNC_EXTENSION, and neither the core nor synchronous vault constructor verifies that extension. Forwarded synchronous view calls then return empty data from a no-code address and generally fail ABI decoding; this requires a trusted deployment omission.

**Description**

CORE_DEPENDENCIES contains only the four vault contracts, while CONTRACT_SYNC_EXTENSION is excluded. _deploy therefore permits CONTRACT_CORE once the four vault bits are set. ALMCore's constructor checks only KEEPER_EXTENSION and ADMIN_EXTENSION code, and ALMVaultSync only stores the computed SYNC_EXTENSION address without checking that code exists.

**Impact**

A core and its synchronous vaults can be registered with SYNC_EXTENSION pointing to an undeployed address. Every synchronous vault function forwarded through _forward—previewDeposit, previewMint, previewRedeem, maxDeposit, maxMint, maxRedeem, maxWithdraw, totalAssets, convertToShares, and convertToAssets—returns empty data from a successful staticcall to an address with no code, causing ABI callers to revert. The core can remain operationally unusable through its standard synchronous lifecycle until governance performs a later extension deployment.

**Vulnerable code** (read from your files)

`factory/abstracts/base/BaseFactory.sol` lines 48-56

```solidity
   48      uint8 internal constant ASYNC_VAULT_CONTRACTS =
   49          (uint8(1) << CONTRACT_ASYNC_VAULT0) | (uint8(1) << CONTRACT_ASYNC_VAULT1);
   50      // Every contract of a pool but its core.
   51      uint8 internal constant CORE_DEPENDENCIES = SYNC_VAULT_CONTRACTS | ASYNC_VAULT_CONTRACTS;
   52      // The extensions, created once for every pool.
   53      uint8 internal constant EXTENSION_CONTRACTS = (uint8(1) << CONTRACT_SYNC_EXTENSION)
   54          | (uint8(1) << CONTRACT_KEEPER_EXTENSION) | (uint8(1) << CONTRACT_ADMIN_EXTENSION);
   55  
   56      /* //////////////////////////////////////////////////////////////
```

`factory/abstracts/base/BaseFactory.sol` lines 278-311

```solidity
  278              if (keccak256(creationCode) != codeHash) revert CodeMismatch();
  279  
  280              // Deploy each contract of the deployment from the creation code.
  281              for (uint8 contract_; contract_ <= CONTRACT_CORE; ++contract_) {
  282                  // If the deployment does not name the contract, skip it.
  283                  if (contracts & (1 << contract_) == 0) continue;
  284  
  285                  // Checks.
  286                  if (contractsDeployed & (1 << contract_) != 0) revert ContractExists();
  287                  if (contract_ == CONTRACT_CORE && contractsDeployed != CORE_DEPENDENCIES) revert ContractsMissing();
  288  
  289                  // Mark the contract as under creation.
  290                  deployingContract = contract_;
  291  
  292                  // Deploy the contract at its CREATE2 address.
  293                  address deployed = Create2.deploy(0, _salt(pool, contract_), creationCode);
  294  
  295                  // Mark the contract as deployed.
  296                  contractsDeployed |= uint8(1 << contract_);
  297  
  298                  // If the contract is the core, set the core to its address.
  299                  if (contract_ == CONTRACT_CORE) core = deployed;
  300              }
  301          }
  302  
  303          // Clear the pool and the contract under creation.
  304          deployingPool = address(0);
  305          deployingContract = 0;
  306  
  307          // Update State.
  308          if (core == address(0)) pending[pool].contractsDeployed = contractsDeployed;
  309          else delete pending[pool];
  310      }
  311
```

**Exploit steps**

1. Do not deploy the shared CONTRACT_SYNC_EXTENSION through createExtensions.
2. Deploy the keeper extension and admin extension, then deploy all four vaults for a pool.
3. Call createCore/resumeCore with a deployment containing CONTRACT_CORE; _deploy accepts it because contractsDeployed equals CORE_DEPENDENCIES and ALMCore only requires the keeper and admin extensions.
4. The factory registers the core and its vaults, whose SYNC_EXTENSION immutable points to the deterministic but nonexistent sync-extension address.
5. Call a synchronous vault view such as previewDeposit or maxDeposit; ALMVaultSync._forward performs a staticcall to the nonexistent extension, receives empty returndata, and the external ABI call fails.

---

<a id="f11"></a>

### 11. [LOW] Fee-on-transfer async deposits are rejected after funds are transferred

- **Location:** `vaults/ALMVaultAsync.sol:95-99; core/ALMCore.sol:373-383`
- **Found by:** external_calls#1
- **Judge's note:** 1 pass(es): external_calls#1. Condition: A configured pool token charges transfer fees or otherwise transfers less than the requested amount. Async deposits record the nominal amount and then check solvency against the actual balance, so a taxed transfer reverts. The transaction rolls back the transfer, making this a recoverable denial of service dependent on exotic token behavior.

**Description**

The async vault transfers the requested nominal amount directly to the core and then records the same nominal amount. The core credits `assets` to `poolTokens.escrowed` and immediately calls `checkSolvency`, which compares the nominal reserve against the actual token balance. A fee-on-transfer token causes the core to receive less than `assets`, so the solvency check reverts.

**Impact**

Asynchronous deposits for a configured fee-on-transfer pool token cannot be submitted. The transfer is rolled back with the transaction, so this is a recoverable denial of service rather than a stuck-funds issue.

**Vulnerable code** (read from your files)

`vaults/ALMVaultAsync.sol` lines 93-101

```solidity
   93          _requireOperatorOrSelf(owner);
   94  
   95          // Pull the payment from the owner into the core.
   96          ASSET.safeTransferFrom(owner, address(ALM_CORE), assets);
   97  
   98          // Core records the payment as a pending deposit of the controller.
   99          ALM_CORE.recordDepositRequest(controller, assets);
  100  
  101          emit DepositRequest(controller, owner, 0, msg.sender, assets);
```

`core/ALMCore.sol` lines 371-385

```solidity
  371          (, bool isToken0) = _requireAsyncVault(msg.sender);
  372  
  373          // Update State, the vault transferred the escrowed assets in before this call.
  374          State storage state = _state();
  375          state.requestDeposit(
  376              state.vaultQueues[msg.sender].deposits, controller, isToken0, assets, PoolLogic.sqrtPriceX96(POOL)
  377          );
  378  
  379          // Check that the controller's aLP, claimable and pending shares stay within the per user cap.
  380          state.checkPerUserCap(controller, balanceOf(controller));
  381  
  382          // Check that the balances cover the escrowed assets.
  383          state.checkSolvency(TOKEN0, TOKEN1);
  384      }
  385
```

**Exploit steps**

1. Configure a pool whose token0 or token1 deducts a transfer fee.
2. Call the corresponding async vault's `requestDeposit` with a nonzero `assets` amount.
3. The vault transfers `assets` to the core, but the core receives less than `assets`.
4. The core records the nominal amount and `checkSolvency` compares it with the lower actual balance.
5. The call reverts at `ALMCore.recordDepositRequest`, making deposits for that asset unusable.

---

<a id="f12"></a>

### 12. [LOW] Nominal token transfers overcredit the core for fee-on-transfer pool tokens

- **Location:** `core/ALMAdminExtension.sol:404-410 and core/ALMCore.sol:167-175`
- **Found by:** external_calls#1, external_calls#2
- **Judge's note:** 2 pass(es): external_calls#1, external_calls#2. Condition: A configured pool token is fee-on-transfer or otherwise reports success while delivering less than the nominal amount. Seed and synchronous mint paths credit nominal inbound amounts without measuring the core's balance delta, allowing the ledger and share mint to exceed actual assets and potentially dilute existing holders. The same assumption appears in the bundled synchronous/async payment paths, although async requests can instead revert at solvency checking.

**Description**

The seed and mint paths credit the requested transfer amounts to the buffer immediately after calling safeTransferFrom, without measuring the core's actual balance delta. SafeTransferLib only verifies that the token call succeeds; it does not verify that the requested amount was received. A fee-on-transfer or otherwise non-standard token can therefore cause poolTokens.buffer to be larger than the core's real balance. The same nominal accounting is used for asynchronous deposits at ALMCore.sol:373-383 and synchronous vault payments at ALMVaultSync.sol:207-250.

**Impact**

The core can mint shares against assets it did not receive, diluting existing holders. With a token that charges a transfer fee on transfers into the core but not on transfers out, an attacker can pay less than the nominal amount, receive shares calculated from the nominal amount, and burn those shares to withdraw value from existing holders. Even when no immediate extraction is possible, the ledger overstates reserves and can permanently make later burns, settlements, or solvency checks fail.

**Vulnerable code** (read from your files)

`core/ALMAdminExtension.sol` lines 402-412

```solidity
  402          uint256 value = amount1 + CLMath.convert(sqrtPriceX96, true, amount0, false);
  403  
  404          // Pull the seed from the factory.
  405          immutables.token0.safeTransferFrom(msg.sender, address(this), amount0);
  406          immutables.token1.safeTransferFrom(msg.sender, address(this), amount1);
  407  
  408          // Update State.
  409          state.poolTokens.buffer.applyDelta(TokenDeltaLib.fromAmounts(amount0, amount1));
  410  
  411          // Set the exchange rate requests are estimated at.
  412          state.share.setLastExchangeRate(sqrtPriceX96, shares, value);
```

`core/ALMCore.sol` lines 165-177

```solidity
  165                  state.ranges.getMintAmounts(positionLiquidity, sqrtPriceX96, shares, supplyBefore);
  166  
  167              // Pull the payment.
  168              {
  169                  uint256 pulled = amount0 + amount0Desired;
  170                  if (pulled > 0) TOKEN0.safeTransferFrom(msg.sender, address(this), pulled);
  171                  pulled = amount1 + amount1Desired;
  172                  if (pulled > 0) TOKEN1.safeTransferFrom(msg.sender, address(this), pulled);
  173              }
  174              state.poolTokens.buffer.applyDelta(TokenDeltaLib.fromAmounts(amount0, amount1));
  175  
  176              // Mint liquidity pro rata.
  177              (uint256 used0, uint256 used1) =
```

**Exploit steps**

1. Use or deploy a pool whose token0 is a fee-on-transfer ERC20 that returns success but delivers only 90% of transfers into the core.
2. Seed the core or otherwise ensure it has existing token0/token1 reserves and outstanding aLP shares.
3. Approve the core or synchronous vault to spend token0 and call ALMCore.mint with a nominal payment containing token0.
4. The core's safeTransferFrom succeeds, but receives only 90% of the token0 amount; ALMCore.mint nevertheless applies the full requested amount to poolTokens.buffer and mints shares as if the full amount arrived.
5. Burn the newly minted shares through ALMCore.burn or a synchronous vault. The attacker receives a proportional share of the actual reserves, including value contributed by previous holders, despite having contributed only the post-fee amount.

---

<a id="f13"></a>

### 13. [LOW] Protocol fee transfers make the pool-token ledger insolvent for fee-on-transfer tokens

- **Location:** `core/libraries/state/PoolTokensLib.sol:79-91`
- **Found by:** external_calls#1
- **Judge's note:** 1 pass(es): external_calls#1. Condition: A pool token charges a transfer fee when protocol fees are paid. payProtocolFees removes only the nominal amount from the protocol-fee ledger while the core loses the nominal amount plus the transfer fee. The shortfall is taken from user-backed reserves and can later cause solvency failures; this requires exotic token behavior.

**Description**

`payProtocolFees` zeros the protocol-fee ledger by the nominal `amount0` and `amount1` before calling `safeTransfer`. If either token charges a transfer fee, the core's actual balance decreases by more than the amount removed from the ledger. The difference is silently taken from the remaining user-owned buffer and is not represented in state.

**Impact**

Protocol fee payments leak user-owned pool tokens and leave the core undercollateralized. Later keeper plans and async deposits that call `checkSolvency` can revert, denying users further operations.

**Vulnerable code** (read from your files)

`core/libraries/state/PoolTokensLib.sol` lines 77-93

```solidity
   77       * @return amount1 The token1 paid.
   78       */
   79      function payProtocolFees(TokenAmounts storage fees, address token0, address token1, address recipient) //@audit-ok
   80          internal
   81          returns (uint256 amount0, uint256 amount1)
   82      {
   83          // Cache the protocol fees.
   84          (amount0, amount1) = (fees.amount0, fees.amount1);
   85  
   86          // Update State.
   87          (fees.amount0, fees.amount1) = (0, 0);
   88  
   89          // Transfer the protocol fees in pool tokens to the fee recipient.
   90          if (amount0 > 0) token0.safeTransfer(recipient, amount0);
   91          if (amount1 > 0) token1.safeTransfer(recipient, amount1);
   92      }
   93
```

**Exploit steps**

1. Configure a pool token with a transfer fee and accrue protocol fees in that token.
2. Call `ALMCore.payProtocolFees`, which delegates to the admin extension and invokes `PoolTokensLib.payProtocolFees`.
3. The protocol-fee ledger is set to zero for the nominal amount.
4. The token burns or diverts an additional fee from the core during `safeTransfer`.
5. A subsequent keeper execution reaches `checkSolvency` and reverts because the actual balance is below the remaining tracked reserves.

---

<a id="f14"></a>

### 14. [LOW] Fee-on-transfer or rebasing reward tokens corrupt reward balance accounting

- **Location:** `core/libraries/state/RewardsLib.sol:124-129 and 324-340`
- **Found by:** external_calls#1, external_calls#2
- **Judge's note:** 2 pass(es): external_calls#1, external_calls#2. Condition: The reward token is fee-on-transfer or undergoes a negative rebase after reward accounting has been recorded. RewardsLib.pay decreases lastRewardBalance by the nominal transfer while the actual balance may fall further, and getRewardTotals performs checked subtraction against that stale value. Subsequent checkpoints and share operations can underflow and revert, subject to nonstandard reward-token behavior.

**Description**

`RewardsLib.pay` decreases `rewards.lastRewardBalance` by the nominal amount passed to `safeTransfer`, without measuring the actual reward-token balance delta. For a fee-on-transfer token, the core loses more than the nominal amount while `lastRewardBalance` decreases by only the nominal amount. On the next `getRewardTotals`, `received` is computed from the actual balance and then subtracts the overstated `lastRewardBalance`, which can underflow at line 339. Negative rebases have the same effect.

**Impact**

After a taxed transfer or negative rebase, reward checkpoints, share transfers, claims, and protocol-fee payments can permanently revert due to arithmetic underflow. Reward recipients can also receive less than the amount removed from accounting.

**Vulnerable code** (read from your files)

`core/libraries/state/RewardsLib.sol` lines 122-131

```solidity
  122       * @param amountReward The amount transferred.
  123       */
  124      function pay(Rewards storage rewards, address rewardToken, address to, uint256 amountReward) internal { //@audit-ok
  125          // Update State.
  126          rewards.lastRewardBalance -= uint128(amountReward);
  127  
  128          // Transfer the reward token to the account paid.
  129          rewardToken.safeTransfer(to, amountReward);
  130      }
  131
```

`core/libraries/state/RewardsLib.sol` lines 322-342

```solidity
  322       * @return total The lifetime reward, net of the protocol share.
  323       */
  324      function getRewardTotals(State storage state, address rewardToken, address gauge) //@audit-ok
  325          internal
  326          view
  327          returns (uint256 received, uint256 protocolFee, uint256 total)
  328      {
  329          // Calculate the reward token received since the last checkpoint, less the pool token reserve when it is one.
  330          Rewards storage rewards = state.rewards;
  331          received = rewardToken.balanceOf(address(this));
  332          {
  333              uint256 rewardPoolToken = state.config.rewardPoolToken;
  334              if (rewardPoolToken != 0) {
  335                  (uint256 reserve0, uint256 reserve1) = state.poolTokens.getReserves();
  336                  received -= rewardPoolToken == 1 ? reserve0 : reserve1;
  337              }
  338          }
  339          received -= rewards.lastRewardBalance;
  340  
  341          // Calculate the protocol share of the received reward token.
  342          uint256 bps = state.config.protocolEmissionFeeBps;
```

**Exploit steps**

1. Configure a reward token that charges a transfer fee or can reduce balances through rebasing.
2. Accrue rewards and call `claimEmissions` or `payProtocolFees` for a nonzero amount.
3. The reward token removes more than the nominal amount from the core, while `lastRewardBalance` is reduced only by the nominal amount.
4. Call any later operation that checkpoints rewards, such as a share transfer or another reward claim.
5. `getRewardTotals` subtracts the stale `lastRewardBalance` from the lower actual balance and reverts, disabling reward-related interactions.

---

<a id="f15"></a>

### 15. [LOW] Negative rebases make pool-token reserves permanently stale

- **Location:** `core/libraries/state/PoolTokensLib.sol:106-119 and 148-155`
- **Found by:** external_calls#1
- **Judge's note:** 1 pass(es): external_calls#1. Condition: A pool token undergoes a negative rebase or other unsolicited balance decrease. Pool-token reserves remain nominal, so skim can underflow and checkSolvency rejects the reduced balance. This can block keeper and asynchronous operations, but depends on rebasing or otherwise externally altered token balances.

**Description**

Pool-token reserves are stored as fixed nominal amounts and are not reconciled after a token balance decreases externally. `skim` performs `token.balanceOf(address(this)) - reserve` without guarding against a lower balance, and `checkSolvency` rejects any actual balance below the nominal reserve.

**Impact**

A negative rebase of either pool token causes `skim` to revert and causes keeper execution or async request paths that invoke `checkSolvency` to revert. The ledger no longer represents recoverable assets, and withdrawals can become unavailable when nominal payout amounts exceed the rebased balance.

**Vulnerable code** (read from your files)

`core/libraries/state/PoolTokensLib.sol` lines 104-121

```solidity
  104       * @return amount1 The token1 skimmed.
  105       */
  106      function skim(State storage state, address token0, address token1) //@audit-ok
  107          internal
  108          returns (uint256 amount0, uint256 amount1)
  109      {
  110          // Calculate the untracked tokens (balances above the reserves), except the reward token.
  111          PoolTokens storage poolTokens = state.poolTokens;
  112          (uint256 reserve0, uint256 reserve1) = getReserves(poolTokens);
  113          uint256 rewardPoolToken = state.config.rewardPoolToken;
  114          if (rewardPoolToken != 1) amount0 = token0.balanceOf(address(this)) - reserve0;
  115          if (rewardPoolToken != 2) amount1 = token1.balanceOf(address(this)) - reserve1;
  116  
  117          // Update State.
  118          poolTokens.protocolFees.applyDelta(TokenDeltaLib.fromAmounts(amount0, amount1));
  119      }
  120  
  121      /* //////////////////////////////////////////////////////////////
```

`core/libraries/state/PoolTokensLib.sol` lines 146-156

```solidity
  146       * @param token1 The token1 of the pool.
  147       */
  148      function checkSolvency(State storage state, address token0, address token1) internal view { //@audit-ok
  149          (uint256 reserve0, uint256 reserve1) = getReserves(state.poolTokens);
  150          uint256 rewardPoolToken = state.config.rewardPoolToken;
  151          if (rewardPoolToken == 1) reserve0 += state.rewards.lastRewardBalance;
  152          else if (rewardPoolToken == 2) reserve1 += state.rewards.lastRewardBalance;
  153          if (token0.balanceOf(address(this)) < reserve0) revert AccountingMismatch();
  154          if (token1.balanceOf(address(this)) < reserve1) revert AccountingMismatch();
  155      }
  156  }
```

**Exploit steps**

1. Configure a pool containing a rebasing token and allow the token to perform a negative rebase while the core has tracked reserves.
2. Call `ALMCore.skim`; `balanceOf(core) - reserve` underflows when the rebased balance is lower.
3. Attempt a keeper plan or an async deposit that reaches `state.checkSolvency`.
4. The solvency check observes the lower rebased balance and reverts, preventing normal maintenance and request processing.

---

<a id="f16"></a>

### 16. [LOW] An unbounded TWAP window can disable all price-dependent operations

- **Location:** `core/ALMAdminExtension.sol:setDeviation (204-220); shared/libraries/vendored/MetadexOracle.sol:22-35`
- **Found by:** admin_config#1
- **Judge's note:** 1 pass(es): admin_config#1. Condition: A trusted administrator sets twapWindow longer than the pool's available observation history. setDeviation checks only that the window is nonzero, while oracle consumers call observe for that unvalidated window. A too-long window makes synchronous quoting and keeper deviation checks revert until configuration is repaired.

**Description**

setDeviation validates only that newTwapWindow is nonzero. It does not check that the pool has observations covering the requested window. ConfigLib.checkTwapDeviation and checkTrustedDeviation then call MetadexOracle.consult(pool, config.twapWindow), which requests an observation potentially older than the pool's oldest stored observation and reverts. The same unvalidated window is used by the synchronous vault quote path.

**Impact**

An admin setting a TWAP window longer than the pool's observation history makes synchronous deposits, mints, redemptions, withdrawals, max/preview paths, and keeper plan execution revert. Asynchronous deposits cannot be settled while keeper execution is unavailable. The protocol remains operational only after governance restores a valid window.

**Vulnerable code** (read from your files)

`core/ALMAdminExtension.sol` lines 202-222

```solidity
  202       * @param newMaxTwapFromTrusted The 1e18-scaled ratio band of the TWAP sqrt price around a plan's price.
  203       */
  204      function setDeviation( //@audit-ok
  205          uint32 newTwapWindow,
  206          uint256 newMaxSpotFromTwap,
  207          uint256 newMaxSpotFromTrusted,
  208          uint256 newMaxTwapFromTrusted
  209      ) external onlyFactory {
  210          // Checks.
  211          if (newTwapWindow == 0) revert InvalidTwapWindow();
  212  
  213          // Update State.
  214          Config storage config = _state().config;
  215          config.twapWindow = newTwapWindow;
  216          config.maxSpotFromTwap = SafeCastLib.toUint64(newMaxSpotFromTwap);
  217          config.maxSpotFromTrusted = SafeCastLib.toUint64(newMaxSpotFromTrusted);
  218          config.maxTwapFromTrusted = SafeCastLib.toUint64(newMaxTwapFromTrusted);
  219  
  220          emit DeviationSet(newTwapWindow, newMaxSpotFromTwap, newMaxSpotFromTrusted, newMaxTwapFromTrusted);
  221      }
  222
```

`shared/libraries/vendored/MetadexOracle.sol` lines 20-37

```solidity
   20       * @dev Vendored from OracleLibrary.consult, without the harmonic mean liquidity.
   21       */
   22      function consult(address pool, uint32 secondsAgo) internal view returns (int24 arithmeticMeanTick) { //@audit-ok
   23          uint32[] memory secondsAgos = new uint32[](2);
   24          secondsAgos[0] = secondsAgo;
   25  
   26          int56[] memory tickCumulatives = IMetadexCLPool(pool).observe(secondsAgos);
   27          // Unchecked: vendored, unchecked under solc 0.7.6.
   28          unchecked {
   29              int56 tickCumulativesDelta = tickCumulatives[1] - tickCumulatives[0];
   30  
   31              arithmeticMeanTick = int24(tickCumulativesDelta / int56(uint56(secondsAgo)));
   32              // Always round to negative infinity.
   33              if (tickCumulativesDelta < 0 && (tickCumulativesDelta % int56(uint56(secondsAgo)) != 0)) {
   34                  arithmeticMeanTick--;
   35              }
   36          }
   37      }
```

**Exploit steps**

1. Choose a live pool whose oldest available oracle observation is newer than the requested window.
2. Call ALMFactory.setDeviation(core, type(uint32).max, ...) or otherwise set newTwapWindow beyond the pool's available observation history.
3. Call a synchronous vault deposit or mint, or submit any keeper plan.
4. The core reaches MetadexOracle.consult(pool, config.twapWindow), and the pool's observe call reverts because the requested historical observation is unavailable.
5. All affected entry points remain unusable until the admin sets a valid TWAP window.

---

<a id="f17"></a>

### 17. [LOW] The minimum plan interval has no upper bound and can freeze keeper processing

- **Location:** `core/ALMAdminExtension.sol:setPlanLimits (160-174); core/ALMKeeperExtension.sol:execute (72-87)`
- **Found by:** admin_config#1
- **Judge's note:** 1 pass(es): admin_config#1. Condition: A trusted administrator sets minPlanInterval near type(uint32).max. execute enforces the configured interval without an upper bound, so a maximum value can prevent keeper plans for roughly 136 years. This is a trusted configuration mistake rather than an attacker-controlled path.

**Description**

setPlanLimits accepts any uint32 newMinPlanInterval without a practical upper bound. execute rejects every plan while block.timestamp is less than lastPlanAt plus this value. A value of type(uint32).max therefore creates an approximately 136-year delay after the last successful plan.

**Impact**

Keeper rebalancing, request settlement, swaps, staking, and other plan operations are blocked for decades. Asynchronous requests cannot be processed by any alternative path; pending requests may only be cancelled while they remain pending. Recovery requires another governance transaction to replace the interval.

**Vulnerable code** (read from your files)

`core/ALMAdminExtension.sol` lines 158-176

```solidity
  158       * @dev At the real price a plan may lose about maxShortfallBps plus twice maxSpotFromTrusted.
  159       */
  160      function setPlanLimits(uint16 newMaxShortfallBps, uint16 newMaxSwapCostBps, uint32 newMinPlanInterval) //@audit-ok
  161          external
  162          onlyFactory
  163      {
  164          // Checks.
  165          if (newMaxShortfallBps > ConfigLib.BPS_DENOMINATOR) revert InvalidMaxShortfall();
  166          if (newMaxSwapCostBps > ConfigLib.BPS_DENOMINATOR) revert InvalidMaxSwapCost();
  167  
  168          // Update State.
  169          Config storage config = _state().config;
  170          config.maxShortfallBps = newMaxShortfallBps;
  171          config.maxSwapCostBps = newMaxSwapCostBps;
  172          config.minPlanInterval = newMinPlanInterval;
  173  
  174          emit PlanLimitsSet(newMaxShortfallBps, newMaxSwapCostBps, newMinPlanInterval);
  175      }
  176
```

`core/ALMKeeperExtension.sol` lines 70-129

```solidity
   70       * @param trustedSqrtPriceX96 The sqrt price the plan was computed against.
   71       */
   72      function execute(bytes calldata commands, bytes[] calldata inputs, uint160 trustedSqrtPriceX96) //@audit-ok
   73          external
   74          nonReentrant
   75          onlyDelegated
   76      {
   77          // Checks.
   78          if (!IALMFactory(FACTORY).isKeeper(address(this), msg.sender)) revert OnlyKeeper();
   79          if (trustedSqrtPriceX96 == 0) revert InvalidPrice();
   80          if (commands.length != inputs.length) revert LengthMismatch();
   81          State storage state = _state();
   82          // Unchecked: both terms are uint32 values.
   83          unchecked {
   84              if (block.timestamp < uint256(state.config.lastPlanAt) + state.config.minPlanInterval) {
   85                  revert PlanTooSoon();
   86              }
   87          }
   88          if (state.config.paused) {
   89              for (uint256 i; i < commands.length; ++i) {
   90                  if (CommandLogic.pausable(uint8(commands[i]))) revert Paused();
   91              }
   92          }
   93  
   94          // Cache the core immutables.
   95          CoreImmutables memory immutables = CalldataLogic.decodeCoreImmutables();
   96  
   97          PlanCache memory cache;
   98          {
   99              // Check that the trusted price is within the deviation from the pool price.
  100              uint160 spotSqrtPriceX96 = state.config.checkTrustedDeviation(immutables.pool, trustedSqrtPriceX96);
  101  
  102              // Update State.
  103              state.config.lastPlanAt = SafeCastLib.toUint32(block.timestamp);
  104  
  105              // Collect the fees and calculate the principal of all ranges.
  106              (TokenDelta fees, uint256 amount0, uint256 amount1) =
  107                  state.collectFees(POSITION_MANAGER, trustedSqrtPriceX96);
  108  
  109              // Update State.
  110              state.creditCollected(TokenDelta.wrap(0), fees);
  111  
  112              // Cache the plan.
  113              cache = PlanCacheLib.start(
  114                  state, immutables, trustedSqrtPriceX96, spotSqrtPriceX96, totalSupply(), amount0, amount1
  115              );
  116          }
  117  
  118          // Reset the emissions checkpoint flag.
  119          _checkpointed().set(false);
  120  
  121          // Run every command of the plan, the clear and cancel steps first.
  122          uint8 previous;
  123          for (uint256 i; i < commands.length; ++i) {
  124              uint8 command = uint8(commands[i]);
  125              if (command <= CommandLogic.CANCEL_REQUESTS && previous > CommandLogic.CANCEL_REQUESTS) {
  126                  revert InvalidOrder();
  127              }
  128              _dispatch(state, cache, command, inputs[i]);
  129              previous = command;
       ...
```

**Exploit steps**

1. Execute any valid keeper plan so that state.config.lastPlanAt is set to the current timestamp.
2. Call ALMFactory.setPlanLimits(core, currentShortfall, currentSwapCost, type(uint32).max).
3. Submit another keeper plan immediately or at any time before lastPlanAt plus the configured interval.
4. ALMKeeperExtension.execute reverts with PlanTooSoon.
5. All subsequent keeper plans remain blocked until the interval expires or the admin changes the configuration.

---

<a id="f18"></a>

### 18. [LOW] Fee recipient can be changed to an asynchronous vault, permanently stranding protocol fees

- **Location:** `core/ALMAdminExtension.sol:setProtocolFees; factory/ALMFactory.sol:createCore; core/libraries/state/PoolTokensLib.sol:79-91`
- **Found by:** admin_config#2
- **Judge's note:** 1 pass(es): admin_config#2. Condition: A trusted administrator configures an asynchronous vault or another non-recoverable contract as feeRecipient. The recipient validation excludes only zero and the core, while ALMVaultAsync has no rescue or fee-withdrawal path. Pool-token or reward fees sent there can consequently be permanently stranded.

**Description**

The only fee-recipient validation is that the address is nonzero and is not the core. This permits a core's asyncVault0 or asyncVault1, or any other contract without a recovery function, to be configured as the recipient. payProtocolFees then transfers pool-token and reward-token fees directly to that address. ALMVaultAsync has no sweep, rescue, or arbitrary-token withdrawal path, and its normal methods only transfer assets from the core to users.

**Impact**

Protocol fees sent to an asynchronous vault remain permanently locked there. Changing the recipient later does not recover fees already transferred.

**Vulnerable code** (read from your files)

`core/ALMAdminExtension.sol` lines 229-257

```solidity
  229      function setProtocolFees(uint16 newProtocolEmissionFeeBps, uint16 newProtocolSwapFeeBps, address newFeeRecipient) //@audit-ok
  230          external
  231          nonReentrant
  232          onlyFactory
  233      {
  234          // Checks.
  235          if (newProtocolEmissionFeeBps > ConfigLib.MAX_FEE_BPS || newProtocolSwapFeeBps > ConfigLib.MAX_FEE_BPS) {
  236              revert InvalidFee();
  237          }
  238          if (newFeeRecipient == address(0) || newFeeRecipient == address(this)) revert InvalidRecipient();
  239  
  240          // Collect the swap fees at the old fees.
  241          State storage state = _state();
  242          CoreImmutables memory immutables = CalldataLogic.decodeCoreImmutables();
  243          (TokenDelta fees,,) = state.collectFees(POSITION_MANAGER, PoolLogic.sqrtPriceX96(immutables.pool));
  244          state.creditCollected(TokenDelta.wrap(0), fees);
  245  
  246          // Claim all emissions at the old fees, reverting when a penalty window hides some.
  247          if (state.claimGaugeEmissions(immutables.gauge, GAUGE_FACTORY)) revert RewardsPending();
  248          state.checkpoint(totalSupply(), REWARD_TOKEN, immutables.gauge, GAUGE_FACTORY, LEAF_VOTER);
  249  
  250          // Update State.
  251          Config storage config = state.config;
  252          config.protocolEmissionFeeBps = newProtocolEmissionFeeBps;
  253          config.protocolSwapFeeBps = newProtocolSwapFeeBps;
  254          config.feeRecipient = newFeeRecipient;
  255  
  256          emit ProtocolFeesSet(newProtocolEmissionFeeBps, newProtocolSwapFeeBps, newFeeRecipient);
  257      }
```

`factory/ALMFactory.sol` lines 177-205

```solidity
  177      function createCore(address pool, address feeRecipient, Deployment[] calldata deployments) external onlySteward { //@audit-ok
  178          // Checks.
  179          if (getCore[pool] != address(0) || pending[pool].feeRecipient != address(0)) {
  180              revert CoreExists();
  181          }
  182          if (feeRecipient == address(0) || feeRecipient == computeAddress(pool, CONTRACT_CORE)) {
  183              revert InvalidRecipient();
  184          }
  185  
  186          // Cache the number of observations the pool's oracle is set to hold.
  187          (,,,, uint16 observationCardinalityNext,) = IMetadexCLPool(pool).slot0();
  188  
  189          // Checks.
  190          if (observationCardinalityNext < MIN_OBSERVATION_CARDINALITY) revert ObservationCardinalityTooLow();
  191  
  192          // Cache the gauge.
  193          address gauge = IMetadexCLPool(pool).gauge();
  194  
  195          // Checks.
  196          if (IFactoryRegistry(FACTORY_REGISTRY).gaugeToTarget(gauge) != pool) revert GaugeNotValid();
  197          if (IMetadexCLGauge(gauge).voter() != LEAF_VOTER) revert VoterMismatch();
  198          if (IMetadexCLGauge(gauge).gaugeFactory() != GAUGE_FACTORY) revert GaugeFactoryMismatch();
  199  
  200          // Update State.
  201          pending[pool] = PendingCreation({ feeRecipient: feeRecipient, contractsDeployed: 0 });
  202  
  203          // Deploy the contracts named in the deployments.
  204          _create(pool, deployments);
  205      }
```

`core/libraries/state/PoolTokensLib.sol` lines 77-93

```solidity
   77       * @return amount1 The token1 paid.
   78       */
   79      function payProtocolFees(TokenAmounts storage fees, address token0, address token1, address recipient) //@audit-ok
   80          internal
   81          returns (uint256 amount0, uint256 amount1)
   82      {
   83          // Cache the protocol fees.
   84          (amount0, amount1) = (fees.amount0, fees.amount1);
   85  
   86          // Update State.
   87          (fees.amount0, fees.amount1) = (0, 0);
   88  
   89          // Transfer the protocol fees in pool tokens to the fee recipient.
   90          if (amount0 > 0) token0.safeTransfer(recipient, amount0);
   91          if (amount1 > 0) token1.safeTransfer(recipient, amount1);
   92      }
   93
```

**Exploit steps**

1. Create a core with an asynchronous vault address as feeRecipient, or have the admin call setProtocolFees with asyncVault0 or asyncVault1 as newFeeRecipient.
2. Accrue protocol pool-token fees or reward-token fees in the core.
3. Call payProtocolFees through the core.
4. The fee tokens are transferred to the asynchronous vault.
5. Attempt to recover the tokens: the asynchronous vault exposes no sweep or rescue path, so the transferred fees remain stranded even if governance later changes feeRecipient.

---

<a id="f19"></a>

### 19. [LOW] Post-seed cap setters accept zero and can disable all normal minting

- **Location:** `core/ALMAdminExtension.sol:setPerUserCap, _setPerUserCap, setTotalCap, _setTotalCap`
- **Found by:** admin_config#2
- **Judge's note:** 1 pass(es): admin_config#2. Condition: A trusted administrator sets totalCap or perUserCap to zero after initialization. Post-seed setters accept zero, and minting or deposit settlement continues to enforce the resulting cap. This can disable normal minting and asynchronous deposit settlement, but requires privileged misconfiguration.

**Description**

After a core is seeded, setPerUserCap and setTotalCap accept zero without checking that the core is initialized, that the cap is nonzero, or that totalCap remains at least the existing supply. ALMCore.mint always checks both caps, and ALMCoreViewLogic.maxMint returns zero when there is no remaining cap. A zero totalCap makes every subsequent mint fail because supplyBefore + shares is greater than zero; a zero perUserCap makes minting fail for every non-exempt receiver.

**Impact**

A privileged configuration mistake can disable all synchronous minting and normal deposits. A zero total cap also prevents asynchronous deposit epochs from settling because _settleDeposits checks the total cap before minting escrowed shares.

**Vulnerable code** (read from your files)

`core/ALMAdminExtension.sol` lines 77-80

```solidity
   77      function setPerUserCap(uint256 newPerUserCap) external onlyFactory { //@audit-ok
   78          // Update State.
   79          _setPerUserCap(_state().config, newPerUserCap);
   80      }
```

`core/ALMAdminExtension.sol` lines 100-105

```solidity
  100      function _setPerUserCap(Config storage config, uint256 newPerUserCap) internal { //@audit-ok
  101          // Update State.
  102          config.perUserCap = SafeCastLib.toUint128(newPerUserCap);
  103  
  104          emit PerUserCapSet(newPerUserCap);
  105      }
```

`core/ALMAdminExtension.sol` lines 123-126

```solidity
  123      function setTotalCap(uint256 newTotalCap) external onlyFactory { //@audit-ok
  124          // Update State.
  125          _setTotalCap(_state().config, newTotalCap);
  126      }
```

`core/ALMAdminExtension.sol` lines 146-151

```solidity
  146      function _setTotalCap(Config storage config, uint256 newTotalCap) internal { //@audit-ok
  147          // Update State.
  148          config.totalCap = SafeCastLib.toUint128(newTotalCap);
  149  
  150          emit TotalCapSet(newTotalCap);
  151      }
```

**Exploit steps**

1. Seed a core so totalSupply is nonzero.
2. Have the admin call setTotalCap(core, 0), or call setPerUserCap(core, 0).
3. A non-exempt user attempts a synchronous deposit or direct ALMCore.mint.
4. The mint reverts at checkTotalCap or checkPerUserCap, and maxMint/maxDeposit report zero.
5. If asynchronous deposits are pending, a keeper's settlement also reverts at _settleDeposits until governance restores a valid cap.

---

<a id="f20"></a>

### 20. [LOW] Deviation configuration accepts zero bands and can make live vaults and keeper plans unquotable

- **Location:** `core/ALMAdminExtension.sol:setDeviation; core/libraries/state/ConfigLib.sol:59-85; periphery/core/ALMCoreViewLogic.sol:744-760`
- **Found by:** admin_config#2
- **Judge's note:** 1 pass(es): admin_config#2. Condition: A trusted administrator sets one or more deviation bands to zero. Zero bands require exact equality between spot, TWAP, and/or trusted prices, so ordinary price movement makes vault quoting and keeper plans fail. The denial of service requires an administrator to select the invalid configuration.

**Description**

setDeviation validates only that newTwapWindow is nonzero. It accepts zero for maxSpotFromTwap, maxSpotFromTrusted, and maxTwapFromTrusted. With a zero maxSpotFromTwap band, quotable requires the pool spot price to equal the TWAP exactly. With zero trusted bands, execute requires both spot and TWAP to equal the keeper's trusted price exactly. Any ordinary price movement makes these conditions false.

**Impact**

Synchronous deposits, mints, redemptions, and withdrawals that rely on quotable revert or become unavailable. Keeper executions, including asynchronous request settlement and range maintenance, can also be rejected, causing a recoverable protocol-wide operational denial of service.

**Vulnerable code** (read from your files)

`core/ALMAdminExtension.sol` lines 204-221

```solidity
  204      function setDeviation( //@audit-ok
  205          uint32 newTwapWindow,
  206          uint256 newMaxSpotFromTwap,
  207          uint256 newMaxSpotFromTrusted,
  208          uint256 newMaxTwapFromTrusted
  209      ) external onlyFactory {
  210          // Checks.
  211          if (newTwapWindow == 0) revert InvalidTwapWindow();
  212  
  213          // Update State.
  214          Config storage config = _state().config;
  215          config.twapWindow = newTwapWindow;
  216          config.maxSpotFromTwap = SafeCastLib.toUint64(newMaxSpotFromTwap);
  217          config.maxSpotFromTrusted = SafeCastLib.toUint64(newMaxSpotFromTrusted);
  218          config.maxTwapFromTrusted = SafeCastLib.toUint64(newMaxTwapFromTrusted);
  219  
  220          emit DeviationSet(newTwapWindow, newMaxSpotFromTwap, newMaxSpotFromTrusted, newMaxTwapFromTrusted);
  221      }
```

`core/libraries/state/ConfigLib.sol` lines 57-87

```solidity
   57       * @param sqrtPriceX96 The pool's spot price.
   58       */
   59      function checkTwapDeviation(Config storage config, address pool, uint160 sqrtPriceX96) internal view { //@audit-ok
   60          (uint256 sqrtPriceLowerX96, uint256 sqrtPriceUpperX96) = CLMath.getBand(
   61              TickMath.getSqrtPriceAtTick(MetadexOracle.consult(pool, config.twapWindow)), config.maxSpotFromTwap
   62          );
   63          if (sqrtPriceX96 < sqrtPriceLowerX96 || sqrtPriceX96 > sqrtPriceUpperX96) revert PriceDeviation();
   64      }
   65  
   66      /**
   67       * @notice Reverts when the spot or the TWAP price sits outside its band around a price the caller supplies.
   68       * @param config The governance parameters.
   69       * @param pool The Metadex CL pool.
   70       * @param trustedSqrtPriceX96 The sqrt price the caller's plan was computed against.
   71       * @return spotSqrtPriceX96 The pool's spot price.
   72       */
   73      function checkTrustedDeviation(Config storage config, address pool, uint160 trustedSqrtPriceX96) //@audit-ok
   74          internal
   75          view
   76          returns (uint160 spotSqrtPriceX96)
   77      {
   78          (uint256 sqrtPriceLowerX96, uint256 sqrtPriceUpperX96) =
   79              CLMath.getBand(trustedSqrtPriceX96, config.maxSpotFromTrusted);
   80          spotSqrtPriceX96 = PoolLogic.sqrtPriceX96(pool);
   81          if (spotSqrtPriceX96 < sqrtPriceLowerX96 || spotSqrtPriceX96 > sqrtPriceUpperX96) revert PriceDeviation();
   82  
   83          (sqrtPriceLowerX96, sqrtPriceUpperX96) = CLMath.getBand(trustedSqrtPriceX96, config.maxTwapFromTrusted);
   84          uint256 twapSqrtPriceX96 = TickMath.getSqrtPriceAtTick(MetadexOracle.consult(pool, config.twapWindow));
   85          if (twapSqrtPriceX96 < sqrtPriceLowerX96 || twapSqrtPriceX96 > sqrtPriceUpperX96) revert PriceDeviation();
   86      }
   87  }
```

`core/libraries/logic/ALMCoreViewLogic.sol` lines 742-762

```solidity
  742       * @return sqrtPriceLimitX96 The band's limit in the direction a buy of the non-asset moves the price.
  743       */
  744      function quotable(IALMCore core, address pool, bool assetIsToken0, bool paused)
  745          internal
  746          view
  747          returns (bool isQuotable, uint160 sqrtPriceX96, uint256 sqrtPriceLimitX96)
  748      { //@audit-ok
  749          if (paused || isLocked(core) || core.totalSupply() == 0) {
  750              return (false, 0, 0);
  751          }
  752  
  753          uint256 word = uint256(core.extsload(memberSlot(PAUSE_AND_FEES_OFFSET)));
  754          uint160 twapSqrtPriceX96 =
  755              TickMath.getSqrtPriceAtTick(MetadexOracle.consult(pool, uint32(word >> TWAP_WINDOW_SHIFT)));
  756          sqrtPriceX96 = PoolLogic.sqrtPriceX96(pool);
  757          (uint256 sqrtPriceLowerX96, uint256 sqrtPriceUpperX96) =
  758              CLMath.getBand(twapSqrtPriceX96, uint64(word >> MAX_SPOT_FROM_TWAP_SHIFT));
  759          isQuotable = sqrtPriceX96 >= sqrtPriceLowerX96 && sqrtPriceX96 <= sqrtPriceUpperX96;
  760          sqrtPriceLimitX96 = assetIsToken0 ? sqrtPriceLowerX96 : sqrtPriceUpperX96;
  761      }
  762
```

**Exploit steps**

1. Seed a core and allow the pool spot price to differ from its TWAP by at least one tick.
2. Have the admin call setDeviation(core, existingWindow, 0, 0, 0).
3. Call a synchronous vault deposit, mint, redeem, or withdraw; the vault's quotable check sees the spot outside the zero-width spot/TWAP band and reverts.
4. Submit a keeper plan with the current spot as trustedSqrtPriceX96; checkTrustedDeviation compares the TWAP against the zero-width trusted band and reverts unless the prices happen to be identical.
5. Asynchronous requests and range changes cannot be settled or processed by keeper plans until governance restores nonzero deviation bands.

---
