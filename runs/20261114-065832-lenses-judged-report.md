# Audit report: arcadia-finance__arcadia-alm

_2026-11-14 · pipeline `lenses-judged` · model `openai/gpt-5.6-luna`_

> These findings and proofs of concept were written by a model. Nothing in this report has been compiled, run or reviewed by a person. Confirm every finding against the code before relying on it, and run every PoC before trusting it.

**Scope:** `/home/tigefrake/Documents/Web3/Contests/Sherlock/Arcadia/arcadia-finance__arcadia-alm/src`
**Findings:** 20 (9 medium, 11 low)

## Summary

| # | Severity | Title | Location | PoC |
|---|---|---|---|---|
| 1 | medium | [Async deposit cap accounting can be bypassed after a favorable price move](#f1) | `core/ALMCore.sol:368-383 (recordDepositRequest); core/libraries/state/` | - |
| 2 | medium | [Asynchronous settlements permanently accept requests that round to zero output](#f2) | `core/types/PlanCache.sol:323-325 and core/ALMKeeperExtension.sol:746-7` | - |
| 3 | medium | [Reward accounting permanently discards sub-share emissions](#f3) | `core/libraries/state/RewardsLib.sol:287-310 and core/abstracts/mixins/` | - |
| 4 | medium | [Bounded synchronous redemptions use the base pool fee instead of the effective vault swap fee](#f4) | `vaults/ALMVaultSync.sol:385-393; vaults/types/Snapshot.sol:56-66 and 9` | - |
| 5 | medium | [Sequential upward rounding overstates asynchronous token0 deposit shares](#f5) | `core/libraries/state/ShareLib.sol:109-121` | - |
| 6 | medium | [Protocol fee changes are applied retroactively to fees accrued by staked positions](#f6) | `core/ALMAdminExtension.sol:240-254 (setProtocolFees); core/libraries/s` | - |
| 7 | medium | [Anyone can permanently occupy the mint cap with shares sent to the core](#f7) | `core/ALMCore.sol:137-149` | - |
| 8 | medium | [Approved keepers can monopolize execution with empty plans](#f8) | `core/ALMKeeperExtension.sol:72-146` | - |
| 9 | medium | [Nominal payout accounting does not protect users from transfer-taxed pool and reward tokens](#f9) | `core/ALMCore.sol:265-266, core/ALMCore.sol:507-512, core/libraries/sta` | - |
| 10 | low | [Fee-on-transfer pool tokens are credited at nominal amounts](#f10) | `core/ALMCore.sol:167-190; core/ALMAdminExtension.sol:404-412` | - |
| 11 | low | [Downward rebases can permanently block accounting checkpoints and solvency-gated operations](#f11) | `core/libraries/state/RewardsLib.sol:324-340 and core/libraries/state/P` | - |
| 12 | low | [Total-cap setter accepts zero or a value below live supply and blocks all new deposits](#f12) | `core/ALMAdminExtension.sol:123-150; core/ALMCore.sol:145-149; core/ALM` | - |
| 13 | low | [Per-user cap can be set to zero and disables ordinary share issuance and transfers](#f13) | `core/ALMAdminExtension.sol:77-104; core/libraries/state/ShareLib.sol:4` | - |
| 14 | low | [setDeviation accepts zero bands and out-of-history TWAP windows that can disable live operations](#f14) | `core/ALMAdminExtension.sol:204-220; core/libraries/state/ConfigLib.sol` | - |
| 15 | low | [Plan limits can be configured so swaps or all keeper plans are unavailable](#f15) | `core/ALMAdminExtension.sol:160-174; core/ALMKeeperExtension.sol:590-60` | - |
| 16 | low | [Protocol fee recipient can be set to an async vault, permanently locking fees](#f16) | `factory/ALMFactory.sol:177-184; core/ALMAdminExtension.sol:229-256, 26` | - |
| 17 | low | [Penalty-window reward accounting is skipped when cached windowEnd is zero](#f17) | `core/libraries/state/RewardsLib.sol:275-294` | - |
| 18 | low | [Low raw prices create a minimum-price wall for token1-side synchronous mints](#f18) | `vaults/libraries/math/MintOptimizationMath.sol:181-185 and shared/libr` | - |
| 19 | low | [Async deposit records cannot represent the configured uint128 share-cap range](#f19) | `core/libraries/state/QueueLib.sol:408-424` | - |
| 20 | low | [Keeper plans permanently fail once block timestamps exceed uint32](#f20) | `core/ALMKeeperExtension.sol:102-104` | - |

## Findings

<a id="f1"></a>

### 1. [MEDIUM] Async deposit cap accounting can be bypassed after a favorable price move

- **Location:** `core/ALMCore.sol:368-383 (recordDepositRequest); core/libraries/state/ShareLib.sol:99-121 (getPendingShares); core/ALMKeeperExtension.sol:766-781 (_settleDeposits); core/libraries/state/QueueLib.sol:295-310 and core/ALMCore.sol:475-530 (deposit claim path)`
- **Found by:** accounting#1, accounting#2, temporal_staleness#1
- **Judge's note:** 3 pass(es): accounting#1, accounting#2, temporal_staleness#1. Condition: A non-exempt controller's settlement-time share output exceeds its request-time reservation. Async deposits enforce the per-user cap only against request-time pendingShares. Settlement replaces that reservation with actual claimable shares without rechecking the cap, and claims to the controller bypass the receiver cap check.

**Description**

At request time, recordDepositRequest reserves per-user capacity using an estimated pendingShares amount from ShareLib.getPendingShares(), based on the current spot price and the last stored exchange rate. Settlement later calculates the actual shares from the keeper plan's live trusted-price valuation, which can be higher after the market moves. No per-user-cap check is performed when the epoch is settled or when pendingShares is replaced by the actual claimable shares. During claimDeposit, creditDeposit subtracts the old estimated pendingShares and adds the actual shares, while _transferFromEscrow deliberately skips checkPerUserCap when receiver == controller; the internal _transfer also bypasses ALMCore's external transfer cap check.

**Impact**

A controller can deposit an amount that fits below perUserCap according to the stale request-time estimate, then receive more actual aLP than the cap after a favorable price move. This breaks the invariant that wallet balance plus pending and claimable shares cannot exceed perUserCap, allowing the configured anti-concentration limit to be bypassed.

**Vulnerable code** (read from your files)

`core/ALMCore.sol` lines 366-385

```solidity
  366       * @dev The total cap is checked when the keeper settles the deposit epoch.
  367       */
  368      function recordDepositRequest(address controller, uint256 assets) external nonReentrant { //@audit-ok
  369          // Checks.
  370          if (controller == address(this)) revert InvalidController();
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

`core/libraries/state/ShareLib.sol` lines 97-123

```solidity
   97       * @return shares The aLP shares.
   98       */
   99      function getPendingShares(Share storage share, bool isToken0, uint256 assets, uint160 sqrtPriceX96)
  100          internal
  101          view
  102          returns (uint256 shares)
  103      {
  104          // Checks.
  105          ExchangeRate storage lastExchangeRate = share.lastExchangeRate;
  106          uint160 lastSqrtPriceX96 = lastExchangeRate.sqrtPriceX96;
  107          if (lastSqrtPriceX96 == 0) revert LastExchangeRateNotSet();
  108  
  109          // Calculate the value of the assets (the larger of the values at the current and the last price).
  110          uint256 value;
  111          if (isToken0) {
  112              uint256 upperSqrtPriceX96 = FixedPointMathLib.max(sqrtPriceX96, lastSqrtPriceX96);
  113              value = assets.fullMulDivUp(upperSqrtPriceX96, 1 << 96).fullMulDivUp(upperSqrtPriceX96, 1 << 96);
  114          } else {
  115              value = sqrtPriceX96 >= lastSqrtPriceX96
  116                  ? assets
  117                  : assets.fullMulDivUp(lastSqrtPriceX96, sqrtPriceX96).fullMulDivUp(lastSqrtPriceX96, sqrtPriceX96);
  118          }
  119  
  120          // Calculate the pending shares (at the last exchange rate).
  121          shares = value.fullMulDivUp(lastExchangeRate.supplyPerValueX128, 1 << 128);
  122      }
  123  }
```

`core/ALMKeeperExtension.sol` lines 764-783

```solidity
  764       * @param shares The aLP the epoch is minted.
  765       */
  766      function _settleDeposits(State storage state, address vault, uint256 assets, uint256 shares) internal {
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
  782      }
  783
```

`core/libraries/state/QueueLib.sol` lines 293-312

```solidity
  293       * @param controller The account the record is held for.
  294       */
  295      function creditDeposit(State storage state, Queue storage deposits, address controller) internal { //@audit-ok
  296          // Checks.
  297          Record storage record_ = deposits.records[controller];
  298          if (!isSettled(record_.epoch, deposits.pendingEpoch, record_.amountIn)) return;
  299  
  300          // Move the settled record into the controller's claimable pile, releasing its pending shares.
  301          (uint256 shares, uint256 pendingShares) =
  302              creditSettled(record_, deposits.epochs[record_.epoch], deposits.claimable[controller]);
  303  
  304          // Update State.
  305          ShareAccount storage shareAccount = state.share.shareAccounts[controller];
  306          // Unchecked: the pending shares cover the record's, the claimable shares are held in escrow.
  307          unchecked {
  308              shareAccount.pendingShares -= uint128(pendingShares);
  309              shareAccount.claimableShares += uint128(shares);
  310          }
  311      }
  312
```

`core/ALMCore.sol` lines 473-532

```solidity
  473       * @return shares The aLP shares transferred.
  474       */
  475      function claimDepositRequest(address controller, uint256 assets, uint256 maxShares, address receiver)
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
  491      /**
  492       * @notice Pays out part of a filled redeem's claim from escrow.
  493       * @param controller The account the request is held for.
  494       * @param shares The settled aLP shares claimed.
  495       * @param maxAssets The most assets transferred.
  496       * @param receiver The account the assets go to.
  497       * @return assets The asset amount transferred.
  498       */
  499      function claimRedeemRequest(address controller, uint256 shares, uint256 maxAssets, address receiver)
  500          external
  501          nonReentrant
  502          returns (uint256 assets)
  503      {
  504          // Checks.
  505          (address asset, bool isToken0) = _requireAsyncVault(msg.sender);
  506  
  507          // Update State.
  508          State storage state = _state();
  509          assets = state.claimRedeem(state.vaultQueues[msg.sender].redeems, controller, isToken0, shares, maxAssets);
  510  
  511          // Transfer the assets from escrow to the receiver.
  512          asset.safeTransfer(receiver, assets);
  513      }
  514  
  515      /**
  516       * @notice Transfers shares from escrow to a receiver.
  517       * @param state The core state.
  518       * @param controller The account the request is held for.
  519       * @param receiver The account the shares go to.
  520       * @param shares The aLP shares transferred.
  521       */
  522      function _transferFromEscrow(State storage state, address controller, address receiver, uint256 shares) internal {
  523          // Check that the receiver's aLP, claimable and pending shares stay within the per user cap.
  524          // Unchecked: the balance and the shares are within the uint128 total cap.
  525          unchecked {
  526              if (receiver != controller) state.checkPerUserCap(receiver, balanceOf(receiver) + shares);
  527          }
  528  
  529          // Transfer the shares from escrow to the receiver.
  530          _transfer(address(this), receiver, shares);
  531      }
  532
```

**Exploit steps**

1. Use a core whose holdings are primarily token1 and whose stored last exchange rate is based on price P0; choose a token0 async vault and a controller with no existing shares.
2. Submit a token0 deposit whose request-time getPendingShares estimate is just below the controller's remaining per-user cap. recordDepositRequest accepts it and records that estimate as pendingShares.
3. Before a keeper settles the pending epoch, cause the pool price to rise from P0 to P1. The deposited token0 is then worth more in token1, while the token1-heavy existing core value changes little.
4. Have an approved keeper clear and settle the deposit epoch. _settleDeposits mints the actual shares using the higher live valuation and does not revalidate the controller's per-user cap.
5. Call the async vault's deposit claim for the controller itself. creditDeposit replaces the estimated pending shares with the larger actual claimable amount, and _transferFromEscrow skips the cap check because receiver == controller.
6. The controller ends with a share balance exceeding perUserCap.

---

<a id="f2"></a>

### 2. [MEDIUM] Asynchronous settlements permanently accept requests that round to zero output

- **Location:** `core/types/PlanCache.sol:323-325 and core/ALMKeeperExtension.sol:746-779`
- **Found by:** lifecycle#1, edge_case_boundary#1
- **Judge's note:** 2 pass(es): lifecycle#1, edge_case_boundary#1. Condition: A positive async request rounds to zero output under the settlement valuation. Settlement accepts deposits with zero minted shares and burns redeems with zero assets because only the input side is checked for zero. The request is then consumed and the user cannot recover the deposited assets or burned shares.

**Description**

Settlement uses floor division for both asynchronous deposit shares and redeem assets: `shares0/1 = depositAssets.fullMulDiv(supplyBefore, valueUp)` and `assets0/1 = redeemShares.fullMulDiv(value, supplyBefore)`. There is no check that a positive request receives a nonzero output. The keeper then settles the epoch, moves deposit assets from escrow into the buffer or burns redeem shares, even when the calculated output is zero.

**Impact**

A positive asynchronous deposit can be irreversibly accepted while minting zero aLP, and a positive asynchronous redeem can burn shares while paying zero assets. Once the epoch is cleared and settled, the request can no longer be cancelled and the user cannot recover the input.

**Vulnerable code** (read from your files)

`core/types/PlanCache.sol` lines 321-327

```solidity
  321          if (cache.supplyBefore == 0) revert ZeroSupply();
  322  
  323          // Calculate the redeem values.
  324          assets0 = cache.redeemShares0.fullMulDiv(value, cache.supplyBefore);
  325          assets1 = cache.redeemShares1.fullMulDiv(value, cache.supplyBefore);
  326  
  327          // Calculate the levies of the flows that needed the swap, in the swap's direction.
```

`core/ALMKeeperExtension.sol` lines 744-781

```solidity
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
  755  
  756          emit RedeemEpochSettled(vault, redeems.lastClearedEpoch, assets, shares);
  757      }
  758  
  759      /**
  760       * @notice Settles a vault's cleared deposit epoch, minting its aLP into escrow.
  761       * @param state The core state.
  762       * @param vault The vault.
  763       * @param assets The asset amount the epoch deposits.
  764       * @param shares The aLP the epoch is minted.
  765       */
  766      function _settleDeposits(State storage state, address vault, uint256 assets, uint256 shares) internal {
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

**Exploit steps**

1. Seed or configure a core so that the existing value is greater than the aLP supply in the settlement units, for example `valueUp > supplyBefore`.
2. Submit a positive asynchronous deposit of one raw asset unit. The keeper clears it and includes a `SETTLE_REQUESTS` command; `depositAssets.fullMulDiv(supplyBefore, valueUp)` evaluates to zero.
3. The settlement moves the deposited asset into the core buffer and records an epoch output of zero shares. Claiming the settled deposit returns zero aLP and cancellation is no longer allowed.
4. Alternatively, submit a positive asynchronous redeem whose value is less than one raw unit of the vault asset. Settlement burns the escrowed shares and `redeemShares.fullMulDiv(value, supplyBefore)` evaluates to zero, leaving the user with no claimable assets.

---

<a id="f3"></a>

### 3. [MEDIUM] Reward accounting permanently discards sub-share emissions

- **Location:** `core/libraries/state/RewardsLib.sol:287-310 and core/abstracts/mixins/RewardCheckpoint.sol:36-41`
- **Found by:** math_precision#1, math_precision#2
- **Judge's note:** 2 pass(es): math_precision#1, math_precision#2. Condition: A checkpoint's reward increment, or a holder's accrued amount, rounds below one reward unit. The global highWater and per-holder paid accumulator advance even when fixed-point division rounds the distributable amount to zero. Transfers, including zero-amount transfers, invoke checkpoints, allowing repeated truncation and permanent loss of emissions.

**Description**

RewardsLib.getRewardPerShare advances highWater to the full lifetime reward at lines 297-303, but only increases rewardPerShare by credit * 1e18 / supply at lines 305-310. If that division rounds to zero, the entire credit is nevertheless incorporated into highWater and can never be distributed later. The same issue occurs per holder in accrueBalanceReward: rewardPerSharePaid is advanced even when shares * (accumulator - paid) / 1e18 rounds to zero. Since every aLP transfer invokes _checkpoint and accrues balances before the transfer, a caller can repeatedly checkpoint small emissions and permanently discard them.

**Impact**

Reward tokens received by the core or earned from the gauge become permanently unclaimable. With a large share supply or small holder balances, repeated checkpoints can discard all emissions below the relevant division threshold, causing material loss to aLP holders and/or the protocol.

**Vulnerable code** (read from your files)

`core/libraries/state/RewardsLib.sol` lines 285-312

```solidity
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
```

`core/abstracts/mixins/RewardCheckpoint.sol` lines 34-43

```solidity
   34       * @inheritdoc ERC20
   35       */
   36      function _beforeTokenTransfer(address from, address to, uint256) internal override { //@audit-ok
   37          _checkpoint();
   38  
   39          State storage state = _state();
   40          if (from != address(0)) state.accrueBalanceReward(from, balanceOf(from));
   41          if (to != address(0)) state.accrueBalanceReward(to, balanceOf(to));
   42      }
   43  }
```

**Exploit steps**

1. Hold aLP while the core has a large total supply, or arrange for a holder with a small aLP balance to receive emissions.
2. Allow a small amount of reward emission to accrue, such that credit * 1e18 < totalSupply, or such that the holder's balance * rewardPerShareDelta < 1e18.
3. Trigger a checkpoint through an aLP transfer, including repeated transfers between controlled accounts or other operations invoking RewardCheckpoint._beforeTokenTransfer.
4. Observe that rewardPerShare remains unchanged while highWater is advanced to total, or that the holder's rewardPerSharePaid is advanced while rewardOwed remains unchanged.
5. Repeat the process for subsequent emissions; each sub-threshold remainder is discarded and cannot be recovered by a later claim.

---

<a id="f4"></a>

### 4. [MEDIUM] Bounded synchronous redemptions use the base pool fee instead of the effective vault swap fee

- **Location:** `vaults/ALMVaultSync.sol:385-393; vaults/types/Snapshot.sol:56-66 and 92-114`
- **Found by:** math_precision#1
- **Judge's note:** 1 pass(es): math_precision#1. Condition: The effective beforeSwapFee for the synchronous vault differs from the pool's base fee(). Snapshot quoting uses the caller-specific effective fee, while bounded burns derive their price limit from fee(). A higher effective fee therefore permits an exit to exceed maxSwapCostBps without a post-swap cost check.

**Description**

Synchronous snapshots quote swaps using the caller-specific `beforeSwapFee` returned at `SnapshotLib.getSnapshot` line 65, but `_burnAndSwap` computes the bounded exit price limit using `IMetadexCLPool(POOL).fee()` at line 387. When the pool applies a dynamic or vault-specific fee where `beforeSwapFee` is greater than `fee()`, the calculated limit is too permissive. `_burnAndSwap` has no post-swap max-cost check; it only checks that the pool consumed the released input. Thus the effective swap can lose more than `maxSwapCostBps` while still succeeding.

**Impact**

A bounded exit can execute at a price and effective fee outside the configured maximum swap-cost loss. Redeemers can receive less than the protected amount, and the core's value is transferred to the pool/liquidity providers beyond the intended bound. If the fee relationship is reversed, valid exits can instead be unnecessarily reverted.

**Vulnerable code** (read from your files)

`vaults/ALMVaultSync.sol` lines 383-395

```solidity
  383          uint256 amountSwapOut;
  384          if (amountBurnIn > 0) {
  385              uint160 sqrtPriceLimitX96 = bounded
  386                  ? SnapshotLib.getSwapCostLimit(
  387                      sqrtPriceX96, IMetadexCLPool(POOL).fee(), ALM_CORE.getMaxSwapCostBps(), !ASSET_IS_TOKEN0
  388                  )
  389                  : PoolLogic.sqrtPriceLimit(!ASSET_IS_TOKEN0);
  390              uint256 amountSwapIn;
  391              (amountSwapIn, amountSwapOut) =
  392                  _swap(!ASSET_IS_TOKEN0, SafeCastLib.toInt256(amountBurnIn), sqrtPriceLimitX96, receiver);
  393              if (amountSwapIn < amountBurnIn) revert InsufficientOutput();
  394          }
  395          assets = amountBurnOut + amountSwapOut;
```

`vaults/types/Snapshot.sol` lines 54-68

```solidity
   54       * @return snapshot The core's snapshot.
   55       */
   56      function getSnapshot(IALMCore core, address pool, address vault) internal view returns (Snapshot memory snapshot) { //@audit-ok
   57          uint128[] memory positionLiquidity;
   58          (snapshot.fees0, snapshot.fees1, positionLiquidity) = core.getUnstakedPositions();
   59          (snapshot.buffer0, snapshot.buffer1) = core.getBuffer();
   60          snapshot.ranges = decodePricedRanges(core.readRangeWords(), positionLiquidity);
   61          snapshot.supply = core.totalSupply();
   62          (snapshot.sqrtPriceX96, snapshot.tick,,,,) = IMetadexCLPool(pool).slot0();
   63          IMetadexCLPool.SwapParams memory swapParams;
   64          swapParams.caller = vault;
   65          snapshot.fee = IMetadexCLPool(pool).beforeSwapFee(swapParams);
   66          snapshot.core = core;
   67      }
   68
```

`vaults/types/Snapshot.sol` lines 90-116

```solidity
   90       * @dev A swap from P0 to P1 loses at most 1 − (1 − fee) * P1 / P0: half the cost beyond the fee in square root price.
   91       */
   92      function getSwapCostLimit(Snapshot memory snapshot, bool zeroForOne) internal view returns (uint160) {
   93          return getSwapCostLimit(snapshot.sqrtPriceX96, snapshot.fee, snapshot.core.getMaxSwapCostBps(), zeroForOne);
   94      }
   95  
   96      /**
   97       * @notice The price at which a swap from a price reaches a max swap cost.
   98       * @param sqrtPriceX96 The square root of the price (token1/token0) the swap starts from, with 96 binary precision.
   99       * @param fee The pool's swap fee, in 1e-6.
  100       * @param maxSwapCostBps The max swap cost, in bps.
  101       * @param zeroForOne True when token0 is swapped for token1.
  102       * @return The square root of the price, with 96 binary precision.
  103       */
  104      function getSwapCostLimit(uint256 sqrtPriceX96, uint256 fee, uint256 maxSwapCostBps, bool zeroForOne)
  105          internal
  106          pure
  107          returns (uint160)
  108      {
  109          // Unchecked: the max swap cost is a uint16 at every caller.
  110          unchecked {
  111              (uint256 sqrtPriceLowerX96, uint256 sqrtPriceUpperX96) =
  112                  CLMath.getBand(sqrtPriceX96, (maxSwapCostBps * 100).zeroFloorSub(fee) * 5e11);
  113              return uint160(zeroForOne ? sqrtPriceLowerX96 : sqrtPriceUpperX96);
  114          }
  115      }
  116
```

**Exploit steps**

1. Use a pool configuration where `beforeSwapFee` for the synchronous vault is higher than the value returned by `fee()`.
2. Obtain aLP shares and call the bounded `ALMVaultSync.redeem` or `withdraw` path.
3. The vault computes `sqrtPriceLimitX96` with `SnapshotLib.getSwapCostLimit(..., IMetadexCLPool(POOL).fee(), ...)`, omitting the higher effective fee.
4. The pool executes the exact-input sale using the higher `beforeSwapFee`, moving farther in economic terms than the configured max-cost bound permits.
5. The transaction succeeds because `_burnAndSwap` only checks `amountSwapIn >= amountBurnIn`, with no check against the effective fee or realized swap cost.

---

<a id="f5"></a>

### 5. [MEDIUM] Sequential upward rounding overstates asynchronous token0 deposit shares

- **Location:** `core/libraries/state/ShareLib.sol:109-121`
- **Found by:** math_precision#2
- **Judge's note:** 1 pass(es): math_precision#2. Condition: Token0 deposits use a non-integral price and the account is near the per-user or representation cap. getPendingShares rounds up after each of two sequential price multiplications, which can materially exceed the single rounded-up exact value. This over-reserves pending shares and can reject otherwise valid deposits or hit the record representation limit.

**Description**

For token0 deposits, getPendingShares computes the value as assets.fullMulDivUp(upperSqrtPriceX96, 1 << 96).fullMulDivUp(upperSqrtPriceX96, 1 << 96). This rounds up after the first multiplication/division and then multiplies the rounded intermediate again. The intended value is ceil(assets * upperSqrtPriceX96^2 / 2^192); the implemented value can exceed that ceiling by approximately the price ratio because the first intermediate rounding error is multiplied by the ratio in the second operation. For example, with a normalized sqrt-price ratio of 1.1 and one token0 asset, the exact value rounds up to 2, while the implementation computes ceil(ceil(1.1) * 1.1) = 3.

**Impact**

Pending share reservations can be materially inflated at non-integral prices. Because pendingShares count toward the per-user cap, valid asynchronous deposits can revert even though the actual settled share amount would fit under the cap. At sufficiently high prices, small deposits can also hit the uint128 pending-share cast and make the asynchronous deposit path unavailable.

**Vulnerable code** (read from your files)

`core/libraries/state/ShareLib.sol` lines 107-123

```solidity
  107          if (lastSqrtPriceX96 == 0) revert LastExchangeRateNotSet();
  108  
  109          // Calculate the value of the assets (the larger of the values at the current and the last price).
  110          uint256 value;
  111          if (isToken0) {
  112              uint256 upperSqrtPriceX96 = FixedPointMathLib.max(sqrtPriceX96, lastSqrtPriceX96);
  113              value = assets.fullMulDivUp(upperSqrtPriceX96, 1 << 96).fullMulDivUp(upperSqrtPriceX96, 1 << 96);
  114          } else {
  115              value = sqrtPriceX96 >= lastSqrtPriceX96
  116                  ? assets
  117                  : assets.fullMulDivUp(lastSqrtPriceX96, sqrtPriceX96).fullMulDivUp(lastSqrtPriceX96, sqrtPriceX96);
  118          }
  119  
  120          // Calculate the pending shares (at the last exchange rate).
  121          shares = value.fullMulDivUp(lastExchangeRate.supplyPerValueX128, 1 << 128);
  122      }
  123  }
```

**Exploit steps**

1. Create or configure a core whose lastExchangeRate has approximately one share per unit of value and set a finite per-user cap close to the user's actual share entitlement.
2. Move the pool to a price where the token0 sqrt-price ratio relative to the last exchange-rate price is non-integral and greater than one; a ratio near 1.1 is sufficient.
3. Submit a token0 asynchronous deposit of one asset unit.
4. The implementation rounds the first conversion from 1.1 to 2 and the second conversion from 2.2 to 3, reserving three pending shares instead of the two-share ceiling of the correctly calculated value.
5. If the user's cap has room for two but not three shares, recordDepositRequest reverts through checkPerUserCap, blocking the otherwise valid deposit. With a sufficiently large ratio and amount, the same overstatement can cause the uint128 pending-share conversion to revert.

---

<a id="f6"></a>

### 6. [MEDIUM] Protocol fee changes are applied retroactively to fees accrued by staked positions

- **Location:** `core/ALMAdminExtension.sol:240-254 (setProtocolFees); core/libraries/state/RangesLib.sol:326-362 (collectFees); core/ALMCore.sol:302-335 (_burn)`
- **Found by:** admin_config#1, temporal_staleness#1
- **Judge's note:** 2 pass(es): admin_config#1, temporal_staleness#1. Condition: Protocol swap fees change while staked-position fees remain uncollected. setProtocolFees collects only unstaked positions before changing the fee. Fees retained in staked NFTs are later split by the current protocolSwapFeeBps, applying the new rate retroactively to fees earned before the change.

**Description**

setProtocolFees attempts to crystallize fees under the old protocolSwapFeeBps by calling state.collectFees(), but RangesLib.collectFees only collects fees from unstaked positions and explicitly skips fee collection when unstakedLiquidity == 0. Fees accrued by staked sides therefore remain inside the position and are later processed by ALMCore._burn using the then-current state.config.protocolSwapFeeBps. The code silently assumes all fees affected by the configuration change were collected, although staked-position fees were not.

**Impact**

Fees accrued before a protocol fee change are split using the new fee rate when the staked position is later decreased or burned. Increasing the fee retroactively transfers additional value from existing LP holders to the protocol; decreasing it causes protocol fee leakage. Either outcome violates the intended fee snapshot at the time of fee accrual/configuration change.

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

`core/ALMCore.sol` lines 279-338

```solidity
  279      function _burn(uint256 shares, address owner_, address caller) internal returns (uint256 amount0, uint256 amount1) {
  280          // Checks.
  281          State storage state = _state();
  282          _spendAllowanceUnlessOperator(state, owner_, caller, shares);
  283  
  284          // Cache supply.
  285          uint256 supplyBefore = totalSupply();
  286          if (supplyBefore == 0) revert NotInitialized();
  287  
  288          // Update State.
  289          _burn(owner_, shares);
  290  
  291          // Burn liquidity pro rata.
  292          TokenDelta fees;
  293          {
  294              TokenDelta principal;
  295              (principal, fees) = state.removeLiquidity(POSITION_MANAGER, GAUGE, GAUGE_FACTORY, shares, supplyBefore);
  296  
  297              // Receiver receives full amount of burned principal.
  298              (amount0, amount1) = TokenDeltaLib.toAmounts(principal);
  299          }
  300  
  301          {
  302              // From collected fees, subtract share for the protocol.
  303              TokenDelta protocolFee;
  304              uint256 netFees0;
  305              uint256 netFees1;
  306              {
  307                  (uint256 fees0, uint256 fees1) = TokenDeltaLib.toAmounts(fees);
  308                  uint256 bps = state.config.protocolSwapFeeBps;
  309                  uint256 protocolFee0 = fees0.fullMulDiv(bps, ConfigLib.BPS_DENOMINATOR);
  310                  uint256 protocolFee1 = fees1.fullMulDiv(bps, ConfigLib.BPS_DENOMINATOR);
  311                  protocolFee = TokenDeltaLib.fromAmounts(protocolFee0, protocolFee1);
  312  
  313                  // Calculate net collected fees.
  314                  // Unchecked: the protocol fee is at most half of the collected fees.
  315                  unchecked {
  316                      (netFees0, netFees1) = (fees0 - protocolFee0, fees1 - protocolFee1);
  317                  }
  318  
  319                  if ((fees0 | fees1) != 0) emit FeesCollected(fees0, fees1);
  320              }
  321  
  322              // Receiver receives its share of the buffer.
  323              uint256 fromBuffer0;
  324              uint256 fromBuffer1;
  325              // Unchecked: the buffer and the net fees are below 2^128.
  326              unchecked {
  327                  fromBuffer0 = (state.poolTokens.buffer.amount0 + netFees0).fullMulDiv(shares, supplyBefore);
  328                  fromBuffer1 = (state.poolTokens.buffer.amount1 + netFees1).fullMulDiv(shares, supplyBefore);
  329                  amount0 += fromBuffer0;
  330                  amount1 += fromBuffer1;
  331              }
  332  
  333              // Update State.
  334              state.poolTokens.protocolFees.applyDelta(protocolFee);
  335              state.poolTokens.buffer
  336                  .applyDelta(
  337                      TokenDeltaLib.fromAmounts(netFees0, netFees1)
  338                          .add(TokenDeltaLib.fromAmounts(fromBuffer0, fromBuffer1).neg())
       ...
```

**Exploit steps**

1. Seed a core and have a keeper create and fully stake a range, leaving no unstaked liquidity for that range.
2. Allow swaps to accrue fees to the staked position while protocolSwapFeeBps is set to the old value.
3. Have the authorized admin call setProtocolFees with a different protocolSwapFeeBps. The collectFees call does not collect the staked position's fees because unstakedLiquidity is zero.
4. Later burn shares or execute a keeper decrease/unstake that collects the previously accrued staked-position fees.
5. Observe that ALMCore._burn calculates protocolFee0 and protocolFee1 using the new protocolSwapFeeBps, despite the fees having accrued before the change.

---

<a id="f7"></a>

### 7. [MEDIUM] Anyone can permanently occupy the mint cap with shares sent to the core

- **Location:** `core/ALMCore.sol:137-149`
- **Found by:** adversarial#1
- **Judge's note:** 1 pass(es): adversarial#1. Condition: An attacker funds a mint whose receiver is the core and sufficient total-cap capacity remains. ALMCore.mint permits receiver == address(this), and the core is exempt from the per-user cap. Shares minted to the core cannot be redeemed and permanently consume total-cap capacity, enabling a self-funded supply-cap griefing attack.

**Description**

ALMCore.mint() accepts any nonzero receiver and checks the per-user cap with state.checkPerUserCap(receiver, balanceOf(receiver) + shares). ShareLib.isCapExempt() explicitly exempts address(this), so minting directly to the core bypasses the per-user cap. There is no check preventing receiver == address(this). The core-held shares are not associated with any asynchronous claimable balance and cannot be redeemed by the attacker, but they remain included in totalSupply forever. This also contradicts ALMCoreViewLogic.maxMint(), which explicitly returns zero when receiver == address(core), indicating that direct core mints are not intended.

**Impact**

An attacker willing to provide the required pool-token payment can mint the remaining total-cap shares to the core itself. The core's balance then permanently occupies that supply capacity, causing synchronous mints and asynchronous deposit settlements to revert once the cap is reached. Existing holders can only partially restore capacity by burning their own shares; the attacker's core-held shares remain locked and cannot be burned through the public user or vault paths.

**Vulnerable code** (read from your files)

`core/ALMCore.sol` lines 135-151

```solidity
  135       * @dev Needs no maximums: spot must sit in the TWAP band and the caller's allowance caps the pull.
  136       */
  137      function mint(uint256 shares, address receiver) external nonReentrant returns (uint256 amount0, uint256 amount1) {
  138          // Checks.
  139          State storage state = _state();
  140          if (receiver == address(0)) revert InvalidRecipient();
  141          if (shares == 0) revert ZeroShares();
  142          if (state.config.paused) revert Paused();
  143          uint256 supplyBefore = totalSupply();
  144          if (supplyBefore == 0) revert NotInitialized();
  145          state.checkTotalCap(supplyBefore + shares);
  146          // Unchecked: the receiver's balance is at most the supply.
  147          unchecked {
  148              state.checkPerUserCap(receiver, balanceOf(receiver) + shares);
  149          }
  150          uint160 sqrtPriceX96;
  151          uint128[] memory positionLiquidity;
```

**Exploit steps**

1. Wait until the core has been seeded and its total cap is configured.
2. Read totalSupply() and calculate a share amount that brings supply close to Config.totalCap.
3. Approve TOKEN0 and TOKEN1 to the core and call ALMCore.mint(shares, address(core)) directly.
4. The mint succeeds because receiver is nonzero, totalSupply remains within totalCap, and ShareLib.checkPerUserCap() skips address(core) as exempt.
5. Repeat with the remaining capacity, or mint the entire remaining amount in one transaction.
6. Further synchronous mints return zero capacity or revert, and keeper settlement of deposits reverts at ALMKeeperExtension._settleDeposits() when its total-cap check sees no remaining room.

---

<a id="f8"></a>

### 8. [MEDIUM] Approved keepers can monopolize execution with empty plans

- **Location:** `core/ALMKeeperExtension.sol:72-146`
- **Found by:** adversarial#2
- **Judge's note:** 1 pass(es): adversarial#2. Condition: An approved keeper is malicious or compromised and can repeatedly submit empty plans. execute accepts empty commands, nevertheless updates lastPlanAt and the exchange-rate reference. A keeper can repeatedly reset the plan interval and delay other keepers' settlement and maintenance plans.

**Description**

execute() does not require commands.length to be nonzero. An approved keeper can submit an empty plan with matching empty inputs. The function still passes all checks, updates config.lastPlanAt at line 103, collects fees, and writes a new Share.lastExchangeRate at line 146, even though no liquidity, swap, or request-settlement command was executed.

**Impact**

A malicious approved keeper can front-run legitimate keeper plans and reset lastPlanAt every minPlanInterval, causing all other keepers to revert with PlanTooSoon and delaying asynchronous settlements and liquidity management indefinitely until governance removes the keeper. The same empty-plan path also lets the keeper repeatedly rewrite the asynchronous deposit pricing reference to any trusted price within the configured deviation bands, potentially inflating pending-share reservations and causing otherwise valid deposits to hit the per-user cap.

**Vulnerable code** (read from your files)

`core/ALMKeeperExtension.sol` lines 70-129

```solidity
   70       * @param trustedSqrtPriceX96 The sqrt price the plan was computed against.
   71       */
   72      function execute(bytes calldata commands, bytes[] calldata inputs, uint160 trustedSqrtPriceX96)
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

1. Obtain keeper approval for an attacker-controlled address through ALMFactory.addKeeper().
2. Choose a trustedSqrtPriceX96 that satisfies the core's current spot and TWAP deviation checks.
3. Call ALMCore.execute() with commands = bytes("") and inputs = new bytes[](0).
4. The delegated execute() accepts the empty plan, updates config.lastPlanAt, and stores a new last exchange rate despite performing no operational command.
5. Repeat the call once minPlanInterval has elapsed, or front-run every legitimate keeper plan with the empty call.
6. Observe that legitimate keeper executions revert with PlanTooSoon, leaving request settlement and rebalancing unavailable until the attacker keeper is removed.

---

<a id="f9"></a>

### 9. [MEDIUM] Nominal payout accounting does not protect users from transfer-taxed pool and reward tokens

- **Location:** `core/ALMCore.sol:265-266, core/ALMCore.sol:507-512, core/libraries/state/RewardsLib.sol:124-129`
- **Found by:** external_calls#2
- **Judge's note:** Not judged (missing from judge output).

**Description**

Burns and asynchronous redeem claims calculate and consume nominal amounts, then transfer those amounts with `safeTransfer`. For example, `QueueLib.claimRedeem` decreases escrow by the nominal payout at QueueLib.sol:391-393 before ALMCore transfers the same nominal amount at ALMCore.sol:511-512. `_payBurn` likewise reports the nominal amount at ALMCore.sol:265-268. Reward claims reduce `lastRewardBalance` by the nominal amount and then transfer it at RewardsLib.sol:126-129. No balance-delta or recipient-amount check exists.

**Impact**

A fee-on-transfer pool token causes a burn or asynchronous redeem claimant to receive less than the amount returned and consumed from their claim, with the shortfall transferred to the token's fee recipient or burned. A fee-on-transfer reward token similarly causes the user's reward balance to be reduced by the full nominal reward while the user receives less. The protocol's payout and escrow invariants therefore do not hold for accepted token addresses.

**Vulnerable code** (read from your files)

`core/ALMCore.sol` lines 263-268

```solidity
  263          uint256 amount1
  264      ) internal {
  265          TOKEN0.safeTransfer(to0, amount0);
  266          TOKEN1.safeTransfer(to1, amount1);
  267  
  268          emit Burn(msg.sender, receiver, owner_, shares, amount0, amount1);
```

`core/ALMCore.sol` lines 505-514

```solidity
  505          (address asset, bool isToken0) = _requireAsyncVault(msg.sender);
  506  
  507          // Update State.
  508          State storage state = _state();
  509          assets = state.claimRedeem(state.vaultQueues[msg.sender].redeems, controller, isToken0, shares, maxAssets);
  510  
  511          // Transfer the assets from escrow to the receiver.
  512          asset.safeTransfer(receiver, assets);
  513      }
  514
```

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

**Exploit steps**

1. Configure a core with a deflationary pool token as the directly paid asset, or configure a deflationary reward token and accrue a user reward.
2. For the pool-token case, call `ALMCore.burn` or claim a settled asynchronous redeem through `ALMVaultAsync`; for the reward case, call `ALMCore.claimEmissions` for an account with owed rewards.
3. The core decreases its internal buffer or escrow, or decreases the reward account and `lastRewardBalance`, by the nominal amount.
4. The token transfer applies its fee, so the receiver obtains less than the amount consumed from accounting. The difference is not restored to the claimant or the corresponding ledger.

---

<a id="f10"></a>

### 10. [LOW] Fee-on-transfer pool tokens are credited at nominal amounts

- **Location:** `core/ALMCore.sol:167-190; core/ALMAdminExtension.sol:404-412`
- **Found by:** external_calls#1, external_calls#2
- **Judge's note:** 2 pass(es): external_calls#1, external_calls#2. Condition: A pool token charges transfer fees or otherwise delivers less than the nominal transfer amount. Inbound transfers are credited using requested amounts rather than balance deltas, including synchronous minting and seeding. The ledger can therefore exceed actual token balances and cause insolvency or later operations to revert.

**Description**

The core transfers the requested token amounts with safeTransferFrom but never measures the balance increase. ALMCore.mint then credits amount0 and amount1 to poolTokens.buffer and mints shares as if the full amounts were received. The same nominal-credit assumption is made by seed, while asynchronous deposits record the requested assets after the vault has already transferred them.

**Impact**

With a fee-on-transfer pool token, the core receives less than the amount recorded in its buffer. The aLP supply is therefore undercollateralized and later solvency checks can permanently revert keeper plans, while users can receive less than their tracked entitlement. A fee-on-transfer token during seeding can also leave the core insolvent from initialization.

**Vulnerable code** (read from your files)

`core/ALMCore.sol` lines 165-192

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
  178                  TokenDeltaLib.toAmounts(state.addLiquidity(POSITION_MANAGER, mintAmounts).neg());
  179  
  180              // Refund unused token0, the position manager is expected to use amount1Desired in full.
  181              // Unchecked: the refund is below amount0Desired, and the amounts and the used amounts are below 2^127.
  182              unchecked {
  183                  if (amount0Desired > used0) TOKEN0.safeTransfer(msg.sender, amount0Desired - used0);
  184                  amount0 += used0;
  185                  amount1 += used1;
  186              }
  187          }
  188  
  189          // Update State.
  190          _mint(receiver, shares);
  191  
  192          emit Mint(msg.sender, receiver, shares, amount0, amount1);
```

`core/ALMAdminExtension.sol` lines 402-414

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
  413  
  414          // Mint DEAD_SHARES to address(1).
```

**Exploit steps**

1. Use or register a pool whose token0 or token1 deducts a transfer fee while still returning success from transferFrom.
2. After initialization, approve the core and call ALMCore.mint for a positive share amount.
3. The core receives less than the requested payment, but ALMCore.mint applies the full requested amount to poolTokens.buffer and mints the full share amount.
4. Call a keeper plan, or otherwise reach State.checkSolvency; the tracked reserve is larger than the actual token balance and the operation reverts with AccountingMismatch.
5. Alternatively, seed with a fee-on-transfer token: seed records the nominal amount at ALMAdminExtension.sol:409 even though the core receives less.

---

<a id="f11"></a>

### 11. [LOW] Downward rebases can permanently block accounting checkpoints and solvency-gated operations

- **Location:** `core/libraries/state/RewardsLib.sol:324-340 and core/libraries/state/PoolTokensLib.sol:148-155`
- **Found by:** external_calls#1, external_calls#2
- **Judge's note:** 2 pass(es): external_calls#1, external_calls#2. Condition: A pool token or reward token undergoes a downward rebase or other unsolicited balance decrease. Downward rebases of pool tokens make tracked reserves exceed live balances and fail solvency or payout operations; downward rebases of the reward token make checked subtraction below lastRewardBalance revert. Finding 13 combines both distinct reserve-solvency and reward-checkpoint failures.

**Description**

The protocol treats stored reserve and reward balances as fixed quantities even when the underlying token balance can rebase. `PoolTokensLib.checkSolvency` rejects whenever the rebased balance is below tracked reserves. Independently, `RewardsLib.getRewardTotals` subtracts `state.rewards.lastRewardBalance` and, when applicable, pool-token reserves from the live balance without guarding against a lower balance. This subtraction is checked arithmetic and reverts on a downward rebase.

**Impact**

A downward rebase of a pool token makes keeper plans and asynchronous deposits fail their solvency checks, potentially preventing request settlement. A downward rebase of the reward token below `lastRewardBalance` causes every reward checkpoint, and therefore aLP transfers, mints, burns, and reward claims, to revert until the balance is restored. User funds and share operations can consequently be locked by an external token rebase.

**Vulnerable code** (read from your files)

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

1. Use a rebasing token as a pool token or as the configured reward token, and create tracked reserves or accrue a nonzero `lastRewardBalance`.
2. Trigger a negative rebase that reduces the core's live token balance below its tracked reserve or measured reward balance.
3. For a pool-token rebase, submit an asynchronous deposit or have a keeper execute a plan; `checkSolvency` at PoolTokensLib.sol:153-154 reverts.
4. For a reward-token rebase, call any aLP transfer or other operation that invokes `_checkpoint`; `RewardsLib.getRewardTotals` underflows while subtracting the stale balance at line 339 and reverts.

---

<a id="f12"></a>

### 12. [LOW] Total-cap setter accepts zero or a value below live supply and blocks all new deposits

- **Location:** `core/ALMAdminExtension.sol:123-150; core/ALMCore.sol:145-149; core/ALMKeeperExtension.sol:770-774`
- **Found by:** admin_config#1
- **Judge's note:** 1 pass(es): admin_config#1. Condition: A trusted administrator sets totalCap to zero or below the current supply. The setter does not preserve the live supply invariant, so synchronous mints and async deposit settlements can be blocked until governance raises the cap again.

**Description**

setTotalCap and lowerTotalCap write the new cap without requiring it to be nonzero or at least the current totalSupply. ALMCore.mint rejects any mint for which supplyBefore + shares exceeds the cap, and keeper settlement of every nonzero asynchronous deposit performs the same check before minting escrowed shares.

**Impact**

An admin can set totalCap to zero or below the current supply, making synchronous deposits and mints revert and preventing keepers from settling asynchronous deposits. Deposits may continue to be accepted into the pending queue, but they cannot be converted into shares until governance raises the cap again, creating a recoverable denial of service for entry and queued settlement.

**Vulnerable code** (read from your files)

`core/ALMAdminExtension.sol` lines 121-152

```solidity
  121       * @param newTotalCap The new total cap.
  122       */
  123      function setTotalCap(uint256 newTotalCap) external onlyFactory { //@audit-ok
  124          // Update State.
  125          _setTotalCap(_state().config, newTotalCap);
  126      }
  127  
  128      /**
  129       * @notice Lowers the maximum aLP supply.
  130       * @param newTotalCap The new total cap.
  131       */
  132      function lowerTotalCap(uint256 newTotalCap) external onlyFactory { //@audit-ok
  133          // Checks.
  134          Config storage config = _state().config;
  135          if (newTotalCap >= config.totalCap) revert TotalCapNotLowered();
  136  
  137          // Update State.
  138          _setTotalCap(config, newTotalCap);
  139      }
  140  
  141      /**
  142       * @notice Writes the maximum aLP supply.
  143       * @param config The governance parameters.
  144       * @param newTotalCap The new total cap.
  145       */
  146      function _setTotalCap(Config storage config, uint256 newTotalCap) internal { //@audit-ok
  147          // Update State.
  148          config.totalCap = SafeCastLib.toUint128(newTotalCap);
  149  
  150          emit TotalCapSet(newTotalCap);
  151      }
  152
```

`core/ALMCore.sol` lines 143-151

```solidity
  143          uint256 supplyBefore = totalSupply();
  144          if (supplyBefore == 0) revert NotInitialized();
  145          state.checkTotalCap(supplyBefore + shares);
  146          // Unchecked: the receiver's balance is at most the supply.
  147          unchecked {
  148              state.checkPerUserCap(receiver, balanceOf(receiver) + shares);
  149          }
  150          uint160 sqrtPriceX96;
  151          uint128[] memory positionLiquidity;
```

`core/ALMKeeperExtension.sol` lines 768-776

```solidity
  768          if (assets == 0) return;
  769  
  770          // Check that the minted shares stay within the total cap.
  771          state.checkTotalCap(totalSupply() + shares);
  772  
  773          // Mint the shares to the core's escrow.
  774          _mint(address(this), shares);
  775  
  776          // Settle the cleared epoch at the minted shares.
```

**Exploit steps**

1. Seed the core and let it reach a nonzero totalSupply.
2. Create a pending asynchronous deposit, or prepare a normal synchronous deposit.
3. Have the admin call setTotalCap(core, 0), or lowerTotalCap(core, valueLessThanCurrentSupply).
4. Call the synchronous vault deposit or mint; ALMCore.mint reverts at checkTotalCap.
5. Have a keeper clear and attempt to settle an asynchronous deposit; ALMKeeperExtension._settleDeposits reverts at checkTotalCap(totalSupply() + shares).
6. The affected requests remain pending until governance restores a sufficient cap, while pending users can only cancel rather than settle.

---

<a id="f13"></a>

### 13. [LOW] Per-user cap can be set to zero and disables ordinary share issuance and transfers

- **Location:** `core/ALMAdminExtension.sol:77-104; core/libraries/state/ShareLib.sol:47-59; core/ALMCore.sol:145-149 and 99-112`
- **Found by:** admin_config#1
- **Judge's note:** 1 pass(es): admin_config#1. Condition: A trusted administrator sets perUserCap to zero or otherwise below users' intended balances. A zero cap blocks ordinary non-exempt share issuance and transfers while leaving only exempt accounts and exit paths usable.

**Description**

setPerUserCap writes any uint256 value, including zero, with no live-state or nonzero validation. ShareLib.checkPerUserCap is enforced on minting and on transfers to non-exempt recipients, and asynchronous deposit requests also invoke the check after recording the request.

**Impact**

Setting perUserCap to zero prevents every non-exempt account from receiving newly minted shares or transferred shares. New asynchronous deposits revert, and existing users cannot transfer shares to a recipient with a positive resulting balance. Only exempt accounts and exit paths remain usable until governance restores the cap.

**Vulnerable code** (read from your files)

`core/ALMAdminExtension.sol` lines 75-106

```solidity
   75       * @param newPerUserCap The new per user cap.
   76       */
   77      function setPerUserCap(uint256 newPerUserCap) external onlyFactory { //@audit-ok
   78          // Update State.
   79          _setPerUserCap(_state().config, newPerUserCap);
   80      }
   81  
   82      /**
   83       * @notice Lowers the most aLP any one account may hold, counting its requests.
   84       * @param newPerUserCap The new per user cap.
   85       */
   86      function lowerPerUserCap(uint256 newPerUserCap) external onlyFactory { //@audit-ok
   87          // Checks.
   88          Config storage config = _state().config;
   89          if (newPerUserCap >= config.perUserCap) revert PerUserCapNotLowered();
   90  
   91          // Update State.
   92          _setPerUserCap(config, newPerUserCap);
   93      }
   94  
   95      /**
   96       * @notice Writes the most aLP any one account may hold.
   97       * @param config The governance parameters.
   98       * @param newPerUserCap The new per user cap.
   99       */
  100      function _setPerUserCap(Config storage config, uint256 newPerUserCap) internal { //@audit-ok
  101          // Update State.
  102          config.perUserCap = SafeCastLib.toUint128(newPerUserCap);
  103  
  104          emit PerUserCapSet(newPerUserCap);
  105      }
  106
```

`core/libraries/state/ShareLib.sol` lines 45-61

```solidity
   45       * @param shares The account's aLP balance.
   46       */
   47      function checkPerUserCap(State storage state, address account, uint256 shares) internal view { //@audit-ok
   48          // If the account is the core or exempt, skip the per user cap.
   49          if (isCapExempt(state, account)) return;
   50  
   51          // Checks.
   52          ShareAccount storage shareAccount = state.share.shareAccounts[account];
   53          // Unchecked: every term is within the uint128 total cap.
   54          unchecked {
   55              if (shares + shareAccount.claimableShares + shareAccount.pendingShares > state.config.perUserCap) {
   56                  revert PerUserCapExceeded();
   57              }
   58          }
   59      }
   60  
   61      /**
```

`core/ALMCore.sol` lines 97-114

```solidity
   97       * @inheritdoc ERC20
   98       */
   99      function transfer(address to, uint256 amount) public override returns (bool success) { //@audit-ok
  100          if (to == address(0)) revert InvalidRecipient();
  101          success = super.transfer(to, amount);
  102          if (to != msg.sender) _state().checkPerUserCap(to, balanceOf(to));
  103      }
  104  
  105      /**
  106       * @inheritdoc ERC20
  107       */
  108      function transferFrom(address from, address to, uint256 amount) public override returns (bool success) { //@audit-ok
  109          if (to == address(0)) revert InvalidRecipient();
  110          success = super.transferFrom(from, to, amount);
  111          if (to != from) _state().checkPerUserCap(to, balanceOf(to));
  112      }
  113  
  114      /* //////////////////////////////////////////////////////////////
```

`core/ALMCore.sol` lines 143-151

```solidity
  143          uint256 supplyBefore = totalSupply();
  144          if (supplyBefore == 0) revert NotInitialized();
  145          state.checkTotalCap(supplyBefore + shares);
  146          // Unchecked: the receiver's balance is at most the supply.
  147          unchecked {
  148              state.checkPerUserCap(receiver, balanceOf(receiver) + shares);
  149          }
  150          uint160 sqrtPriceX96;
  151          uint128[] memory positionLiquidity;
```

**Exploit steps**

1. Seed the core and ensure at least one non-exempt user holds aLP.
2. Have the admin call setPerUserCap(core, 0).
3. Attempt a synchronous mint to any non-exempt receiver; ALMCore.mint calls checkPerUserCap and reverts.
4. Attempt to transfer any positive amount to a non-exempt recipient; ALMCore.transfer or transferFrom reverts after the transfer logic reaches checkPerUserCap.
5. Attempt an asynchronous deposit for a nonzero amount; recordDepositRequest reaches checkPerUserCap and the whole transaction reverts.

---

<a id="f14"></a>

### 14. [LOW] setDeviation accepts zero bands and out-of-history TWAP windows that can disable live operations

- **Location:** `core/ALMAdminExtension.sol:204-220; core/libraries/state/ConfigLib.sol:59-85; core/libraries/logic/ALMCoreViewLogic.sol:744-760; core/ALMCore.sol:150-154; core/ALMKeeperExtension.sol:99-101`
- **Found by:** admin_config#1, admin_config#2
- **Judge's note:** 2 pass(es): admin_config#1, admin_config#2. Condition: A trusted administrator configures zero deviation bands or a TWAP window outside the pool's observation history. The setter validates only that the TWAP window is nonzero. Exact-price bands or an unavailable historical observation can make minting, vault quoting, keeper execution, and async settlement revert.

**Description**

`setDeviation()` validates only that `newTwapWindow` is nonzero. The three deviation bands may be set to zero, and the TWAP window is not checked against the pool's available observation history. With zero bands, `CLMath.getBand()` produces an exact-price interval. If the spot price differs from the TWAP, `quotable()` becomes false, synchronous vault entries and exits are blocked, and `ALMCore.mint()` reverts with `PriceDeviation`. Setting both trusted bands to zero also makes keeper execution impossible unless spot, TWAP, and the supplied trusted price are exactly equal. Separately, setting a nonzero window older than the pool's oldest observation causes `MetadexOracle.consult()`/`pool.observe()` to revert, which propagates through sync accounting, mint checks, keeper plans, and queue settlement.

**Impact**

A reachable admin configuration can deny synchronous deposits, mints, redemptions, withdrawals, keeper rebalancing, and asynchronous settlement for a live core. Pending requests may remain unsettled until governance restores a usable configuration.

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
  748      {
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

`core/ALMCore.sol` lines 148-156

```solidity
  148              state.checkPerUserCap(receiver, balanceOf(receiver) + shares);
  149          }
  150          uint160 sqrtPriceX96;
  151          uint128[] memory positionLiquidity;
  152          {
  153              sqrtPriceX96 = PoolLogic.sqrtPriceX96(POOL);
  154              state.config.checkTwapDeviation(POOL, sqrtPriceX96);
  155  
  156              // Price the shares.
```

`core/ALMKeeperExtension.sol` lines 97-103

```solidity
   97          PlanCache memory cache;
   98          {
   99              // Check that the trusted price is within the deviation from the pool price.
  100              uint160 spotSqrtPriceX96 = state.config.checkTrustedDeviation(immutables.pool, trustedSqrtPriceX96);
  101  
  102              // Update State.
  103              state.config.lastPlanAt = SafeCastLib.toUint32(block.timestamp);
```

**Exploit steps**

1. On a live core whose spot price differs from its TWAP, the factory admin calls `setDeviation(core, nonzeroWindow, 0, 0, 0)`.
2. A user calls a synchronous vault's `maxDeposit`, `maxRedeem`, `deposit`, or `redeem`; the quotability check or core TWAP check rejects the operation because the exact zero-width band does not contain both prices.
3. A keeper attempts `ALMCore.execute()`; `checkTrustedDeviation()` requires the spot and TWAP to equal the trusted price when the trusted bands are zero, so the plan reverts.
4. Alternatively, the admin sets `newTwapWindow` to a duration older than the pool's oldest observation. Subsequent calls to `MetadexOracle.consult()` revert, disabling the same operational paths.

---

<a id="f15"></a>

### 15. [LOW] Plan limits can be configured so swaps or all keeper plans are unavailable

- **Location:** `core/ALMAdminExtension.sol:160-174; core/ALMKeeperExtension.sol:590-600; vaults/types/Snapshot.sol:104-114; vaults/ALMVaultSync.sol:382-394`
- **Found by:** admin_config#1, admin_config#2
- **Judge's note:** 2 pass(es): admin_config#1, admin_config#2. Condition: A trusted administrator sets maxSwapCostBps to zero or configures an effectively prohibitive minPlanInterval. The plan-limit setter permits configurations that make nontrivial swaps fail or prevent subsequent keeper plans for an effectively permanent period, including async settlement and maintenance.

**Description**

`setPlanLimits()` permits `maxSwapCostBps == 0`, `maxShortfallBps == 0`, and an arbitrary `minPlanInterval` up to `uint32.max`. With `maxSwapCostBps == 0`, keeper swaps must return at least the spot-price value of their input, which is impossible for any positive-fee pool because the output is reduced by the pool fee. Synchronous bounded swaps also receive an exact spot-price limit when the configured swap-cost band is zero, so operations that need to swap the opposite pool token revert. If `minPlanInterval` is set to `type(uint32).max` after a recent plan, every subsequent keeper execution reverts with `PlanTooSoon` for roughly 136 years.

**Impact**

A live core can lose its ability to execute required rebalancing swaps and single-asset vault exits, or can have all keeper plans—including asynchronous request settlement and position maintenance—denied for an effectively permanent period. This strands pending request liquidity until governance restores the limits.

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

`core/ALMKeeperExtension.sol` lines 588-602

```solidity
  588          if (balanceOut < minAmountOut) revert InsufficientOutput();
  589  
  590          // Check that the swap stays within the max swap cost.
  591          // Unchecked: maxSwapCostBps is at most BPS_DENOMINATOR.
  592          unchecked {
  593              if (
  594                  balanceOut
  595                      < CLMath.convert(cache.spotSqrtPriceX96, zeroForOne, amountIn.zeroFloorSub(balanceIn), false)
  596                          .fullMulDivUp(
  597                              ConfigLib.BPS_DENOMINATOR - state.config.maxSwapCostBps, ConfigLib.BPS_DENOMINATOR
  598                          )
  599              ) revert MaxSwapCostExceeded();
  600          }
  601  
  602          // Calculate the buffer delta of the swap.
```

`vaults/types/Snapshot.sol` lines 102-116

```solidity
  102       * @return The square root of the price, with 96 binary precision.
  103       */
  104      function getSwapCostLimit(uint256 sqrtPriceX96, uint256 fee, uint256 maxSwapCostBps, bool zeroForOne)
  105          internal
  106          pure
  107          returns (uint160)
  108      {
  109          // Unchecked: the max swap cost is a uint16 at every caller.
  110          unchecked {
  111              (uint256 sqrtPriceLowerX96, uint256 sqrtPriceUpperX96) =
  112                  CLMath.getBand(sqrtPriceX96, (maxSwapCostBps * 100).zeroFloorSub(fee) * 5e11);
  113              return uint160(zeroForOne ? sqrtPriceLowerX96 : sqrtPriceUpperX96);
  114          }
  115      }
  116
```

`vaults/ALMVaultSync.sol` lines 380-396

```solidity
  380          }
  381  
  382          // If the burn released the other pool token, sell all of it for the asset to the receiver.
  383          uint256 amountSwapOut;
  384          if (amountBurnIn > 0) {
  385              uint160 sqrtPriceLimitX96 = bounded
  386                  ? SnapshotLib.getSwapCostLimit(
  387                      sqrtPriceX96, IMetadexCLPool(POOL).fee(), ALM_CORE.getMaxSwapCostBps(), !ASSET_IS_TOKEN0
  388                  )
  389                  : PoolLogic.sqrtPriceLimit(!ASSET_IS_TOKEN0);
  390              uint256 amountSwapIn;
  391              (amountSwapIn, amountSwapOut) =
  392                  _swap(!ASSET_IS_TOKEN0, SafeCastLib.toInt256(amountBurnIn), sqrtPriceLimitX96, receiver);
  393              if (amountSwapIn < amountBurnIn) revert InsufficientOutput();
  394          }
  395          assets = amountBurnOut + amountSwapOut;
  396
```

**Exploit steps**

1. The factory admin calls `setPlanLimits(core, existingShortfall, 0, existingInterval)` on a core whose pool charges a nonzero swap fee.
2. A keeper submits a plan containing `SWAP_VIA_POOL` or `SWAP_VIA_ROUTER`; `_applySwap()` compares the output with the full spot-price value and reverts with `MaxSwapCostExceeded`.
3. A user attempts a synchronous deposit, mint, redemption, or withdrawal that requires swapping one pool token into the other; the zero-cost swap limit prevents the swap and the vault operation reverts.
4. Alternatively, after a successful plan, the admin calls `setPlanLimits(core, existingShortfall, existingSwapCost, type(uint32).max)`.
5. The next keeper calls `execute()` and fails the `lastPlanAt + minPlanInterval` check, preventing all keeper plans and asynchronous settlement until the interval expires or governance changes the setting.

---

<a id="f16"></a>

### 16. [LOW] Protocol fee recipient can be set to an async vault, permanently locking fees

- **Location:** `factory/ALMFactory.sol:177-184; core/ALMAdminExtension.sol:229-256, 265-289; vaults/ALMVaultAsync.sol:23-404`
- **Found by:** admin_config#2
- **Judge's note:** 1 pass(es): admin_config#2. Condition: A trusted administrator configures an asynchronous vault as feeRecipient. payProtocolFees sends pool and reward tokens directly to the configured recipient, while ALMVaultAsync exposes no recovery or sweep function, permanently stranding those fees.

**Description**

Both core creation and later fee-recipient updates only reject the zero address and the core itself. They do not reject the core's asynchronous vaults or other protocol contracts without token-recovery functionality. `payProtocolFees()` transfers pool-token and reward-token protocol fees directly to `state.config.feeRecipient`. `ALMVaultAsync` has no sweep or rescue function, unlike `ALMVaultSync.sweep()`, so tokens transferred to an async vault cannot be recovered or claimed from that vault.

**Impact**

If governance configures an async vault as the fee recipient, all subsequently paid protocol fees sent there are permanently stranded. This can affect both pool tokens and the reward token when the reward token is one of the pool tokens or is otherwise paid by `payProtocolFees()`.

**Vulnerable code** (read from your files)

`factory/ALMFactory.sol` lines 175-186

```solidity
  175       * @param deployments The creation code of each kind, with the contracts it deploys.
  176       */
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
```

`core/ALMAdminExtension.sol` lines 227-258

```solidity
  227       * @param newFeeRecipient The recipient of the protocol fees.
  228       */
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
  258
```

`core/ALMAdminExtension.sol` lines 263-291

```solidity
  263       * @return amountReward The reward token paid.
  264       */
  265      function payProtocolFees() //@audit-ok
  266          external
  267          nonReentrant
  268          onlyDelegated
  269          returns (uint256 amount0, uint256 amount1, uint256 amountReward)
  270      {
  271          // Cache the fee recipient and the core immutables.
  272          State storage state = _state();
  273          address recipient = state.config.feeRecipient;
  274          CoreImmutables memory immutables = CalldataLogic.decodeCoreImmutables();
  275  
  276          // Transfer the protocol fees in pool tokens to the fee recipient.
  277          (amount0, amount1) =
  278              state.poolTokens.protocolFees.payProtocolFees(immutables.token0, immutables.token1, recipient);
  279  
  280          // Transfer the protocol fees in reward token to the fee recipient.
  281          amountReward = state.payProtocolFees(
  282              totalSupply(),
  283              REWARD_TOKEN,
  284              immutables.gauge,
  285              GAUGE_FACTORY,
  286              LEAF_VOTER,
  287              recipient,
  288              balanceOf(address(this))
  289          );
  290  
  291          emit ProtocolFeesPaid(amount0, amount1, amountReward);
```

`vaults/ALMVaultAsync.sol` lines 21-80

```solidity
   21   */
   22  // forge-lint: disable-next-item(arbitrary-send-erc20, reentrancy-events, unused-return)
   23  contract ALMVaultAsync is BaseVault, BaseVaultAccounting, ERC7540Deposit, ERC7540Redeem {
   24      using ALMCoreViewLogic for IALMCore;
   25      using SafeTransferLib for address;
   26  
   27      /* //////////////////////////////////////////////////////////////
   28                                 PARAMETERS
   29      ////////////////////////////////////////////////////////////// */
   30  
   31      /**
   32       * @inheritdoc BaseVaultAccounting
   33       */
   34      function _core() internal view override returns (IALMCore core) {
   35          core = ALM_CORE;
   36      }
   37  
   38      /**
   39       * @inheritdoc BaseVaultAccounting
   40       */
   41      function _pool() internal view override returns (address pool) {
   42          pool = POOL;
   43      }
   44  
   45      /**
   46       * @inheritdoc BaseVaultAccounting
   47       */
   48      function _vault() internal view override returns (address vault) {
   49          vault = address(this);
   50      }
   51  
   52      /**
   53       * @inheritdoc BaseVaultAccounting
   54       */
   55      function _assetIsToken0() internal view override returns (bool assetIsToken0) {
   56          assetIsToken0 = ASSET_IS_TOKEN0;
   57      }
   58  
   59      /* //////////////////////////////////////////////////////////////
   60                                   EVENTS
   61      ////////////////////////////////////////////////////////////// */
   62  
   63      event DepositRequestCanceled(
   64          address indexed controller, uint256 indexed requestId, address receiver, uint256 assets
   65      );
   66      event RedeemRequestCanceled(
   67          address indexed controller, uint256 indexed requestId, address receiver, uint256 shares
   68      );
   69  
   70      /* //////////////////////////////////////////////////////////////
   71                                   ERRORS
   72      ////////////////////////////////////////////////////////////// */
   73  
   74      error InsufficientClaimable();
   75  
   76      /* //////////////////////////////////////////////////////////////
   77                                  REQUESTS
   78      ////////////////////////////////////////////////////////////// */
   79  
   80      /**
       ...
```

**Exploit steps**

1. Determine the deterministic address of `ASYNC_VAULT0` or `ASYNC_VAULT1` for a live core.
2. The factory admin calls `ALMFactory.setProtocolFees(core, emissionFee, swapFee, asyncVaultAddress)`, or the steward creates a core with that address as `feeRecipient`; both paths pass the existing recipient checks.
3. Accrue protocol fees through pool-fee collection, gauge emissions, or existing fee ledgers.
4. Any caller invokes `ALMCore.payProtocolFees()`.
5. The core transfers the protocol fee balances to the async vault address, where no function exists to transfer those unsolicited balances out.

---

<a id="f17"></a>

### 17. [LOW] Penalty-window reward accounting is skipped when cached windowEnd is zero

- **Location:** `core/libraries/state/RewardsLib.sol:275-294`
- **Found by:** temporal_staleness#2, edge_case_boundary#2
- **Judge's note:** 2 pass(es): temporal_staleness#2, edge_case_boundary#2. Condition: A penalty window becomes active while cached windowEnd is zero, including the uint48 truncation edge case. RewardsLib skips hidden-emission calculation whenever cached windowEnd is zero, even when live penalty configuration and stakedBlock indicate an open window. The same sentinel failure occurs when a computed window end truncates to zero.

**Description**

RewardsLib.getRewardPerShare() only calls EmissionsLogic.getHiddenEmissions() when state.config.windowEnd != 0. However, windowEnd is merely a cached value populated when a range is staked or during a prior checkpoint. If the cached value is zero and the gauge factory later changes its effective penalty configuration to enable a penalty window for an already-staked range, the function does not inspect the current penalty configuration or stakedBlock and treats the range's hidden emissions as immediately distributable. The live penalty configuration is read elsewhere by EmissionsLogic.getHiddenEmissions() and RangesLib.claimableTokenIds(), demonstrating that the configuration can change independently of the cached windowEnd.

**Impact**

Emissions accrued during the newly enabled penalty window are credited to aLP holders before the window expires. A holder can crystallize those rewards through a transfer and later claim them, bypassing the intended penalty-window withholding and causing incorrect reward allocation.

**Vulnerable code** (read from your files)

`core/libraries/state/RewardsLib.sol` lines 273-296

```solidity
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

1. Stake a range while the gauge factory's effective penaltyRate is zero (or minStakeBlocks is zero), and cause a reward checkpoint after any prior window has ended so state.config.windowEnd becomes zero.
2. Have the gauge factory governance update the gauge's effective penalty configuration to a nonzero penaltyRate and minStakeBlocks while the existing range's stakedBlock is still inside the newly configured window.
3. Before the new window expires, transfer aLP shares or perform another state-changing share interaction. RewardCheckpoint invokes RewardsLib.checkpoint(), whose getRewardPerShare() skips getHiddenEmissions() because the cached windowEnd is zero.
4. The checkpoint credits the holder's share of the range's emissions as ordinary rewards even though EmissionsLogic.isPenaltyWindowOpen() would return true under the current gauge configuration.
5. After the penalty window expires and the gauge emissions become claimable, claim the previously crystallized rewards.

---

<a id="f18"></a>

### 18. [LOW] Low raw prices create a minimum-price wall for token1-side synchronous mints

- **Location:** `vaults/libraries/math/MintOptimizationMath.sol:181-185 and shared/libraries/math/CLMath.sol:160-175`
- **Found by:** edge_case_boundary#1
- **Judge's note:** 1 pass(es): edge_case_boundary#1. Condition: The pool reaches a valid but extremely low raw-unit price where floor(sqrtPriceX96² / 2^96) is zero. Token1-side mint optimization returns zero or underlying liquidity math reverts at this precision boundary despite the pool price remaining within TickMath's valid range.

**Description**

For a token1 vault mint (`zeroForOne == false`), `MintOptimizationMath.maxMint` computes `priceX96 = floor(sqrtPriceX96^2 / 2^96)` and returns zero whenever `priceX96 == 0`. At the same low-price boundary, `CLMath.getAmount0ForLiquidityRoundingUp` reverts when `floor(sqrtPriceAX96 * sqrtPriceBX96 / 2^96) == 0`. These checks impose a raw-unit price floor even though the pool's sqrt price remains within the valid TickMath range.

**Impact**

At valid but sufficiently low pool prices, the token1 vault reports that no shares can be minted and synchronous mint/deposit calculations can revert for ranges whose token0 amount is required. This can deny otherwise valid entry into the core until the pool price moves away from the boundary; the wall is caused by integer precision rather than a configured risk limit.

**Vulnerable code** (read from your files)

`vaults/libraries/math/MintOptimizationMath.sol` lines 179-187

```solidity
  179          uint256 rounding = snapshot.getRounding(snapshot.sqrtPriceX96, !zeroForOne) + steps;
  180  
  181          // Token0's amounts divide by J ≥ J0 = ⌊s0² / 2^96⌋, so each is at most 1 / J0 above its exact value.
  182          if (!zeroForOne) {
  183              uint256 priceX96 = uint256(snapshot.sqrtPriceX96).fullMulDivN(snapshot.sqrtPriceX96, 96);
  184              // J0 = 0 leaves the rounding of token0 unbounded.
  185              if (priceX96 == 0) return 0;
  186              // Ĉ = C + 2 * A + ⌈A / J0⌉, with A = ⌈C_spot / J0⌉.
  187              uint256 roundingSpot = amountMintOutSpot.divUp(priceX96);
```

`shared/libraries/math/CLMath.sol` lines 158-177

```solidity
  158       * @return amount0 The token0 amount.
  159       */
  160      function getAmount0ForLiquidityRoundingUp(uint160 sqrtPriceAX96, uint160 sqrtPriceBX96, uint128 liquidity)
  161          internal
  162          pure
  163          returns (uint256 amount0)
  164      {
  165          // Calculate the product of the bounds, J = floor(a * b / 2^96), the position manager's own divisor.
  166          uint256 intermediate = uint256(sqrtPriceAX96).fullMulDivN(sqrtPriceBX96, 96);
  167  
  168          // Checks.
  169          if (intermediate == 0) revert NoLiquidityForToken0();
  170  
  171          // Calculate the token0 for the liquidity between the bounds, rounded up.
  172          // Unchecked: the bounds are ordered at every caller.
  173          unchecked {
  174              amount0 = uint256(liquidity).fullMulDivUp(sqrtPriceBX96 - sqrtPriceAX96, intermediate);
  175          }
  176      }
  177
```

**Exploit steps**

1. Use a valid pool whose spot and TWAP sqrt prices are below `2^48`, so `floor(sqrtPriceX96^2 / 2^96) == 0`, while remaining within the pool's valid TickMath range and the core's deviation bands.
2. Ensure the core has a range at or above the current price, so a mint requires a positive token0 amount and `getAmount0ForLiquidityRoundingUp` is reached.
3. Call the token1 synchronous vault's `maxMint`; `MintOptimizationMath.maxMint` returns zero because `priceX96 == 0`.
4. Attempt a synchronous mint or preview for a positive share amount. The mint amount calculation reaches `CLMath.getAmount0ForLiquidityRoundingUp`, observes `intermediate == 0`, and reverts with `NoLiquidityForToken0`.

---

<a id="f19"></a>

### 19. [LOW] Async deposit records cannot represent the configured uint128 share-cap range

- **Location:** `core/libraries/state/QueueLib.sol:408-424`
- **Found by:** edge_case_boundary#2
- **Judge's note:** 1 pass(es): edge_case_boundary#2. Condition: A controller's accumulated pending share reservation exceeds uint96 while remaining within the configured uint128 caps. Queue records cast pendingShares to uint96 without validating this limit when caps or exchange rates are configured, causing otherwise cap-valid async deposits to revert.

**Description**

The protocol allows totalCap, perUserCap, and pending share amounts to use uint128-sized values, but each controller record stores pendingShares as uint96. QueueLib.record unconditionally executes SafeCastLib.toUint96(record_.pendingShares + pendingShares). A valid configuration and deposit can therefore exceed the record's uint96 representation even though it remains within the configured uint128 caps.

**Impact**

Asynchronous deposits revert for affected controllers, preventing users from entering the asynchronous vault and potentially blocking deposits for the core if its exchange rate makes ordinary deposits reserve more than 2^96 shares. The failure is not validated when caps or exchange rates are configured.

**Vulnerable code** (read from your files)

`core/libraries/state/QueueLib.sol` lines 406-426

```solidity
  406       * @param pendingShares The pending aLP of a deposit, zero for a redeem.
  407       */
  408      function record( //@audit-ok
  409          Record storage record_,
  410          Epoch storage epoch,
  411          uint32 pendingEpoch,
  412          address controller,
  413          uint256 amountIn,
  414          uint256 pendingShares
  415      ) internal {
  416          // Checks.
  417          if (controller == address(0)) revert ZeroAddress();
  418          if (amountIn == 0) revert ZeroAmount();
  419  
  420          // Update State.
  421          record_.epoch = pendingEpoch;
  422          record_.amountIn = SafeCastLib.toUint128(record_.amountIn + amountIn);
  423          record_.pendingShares = SafeCastLib.toUint96(record_.pendingShares + pendingShares);
  424          epoch.amountIn = SafeCastLib.toUint128(epoch.amountIn + amountIn);
  425      }
  426
```

**Exploit steps**

1. Configure totalCap and perUserCap above type(uint96).max, which is permitted by ALMAdminExtension._setTotalCap and _setPerUserCap because they only cast to uint128.
2. Seed the core with a supply above type(uint96).max and a sufficiently small token value so that ShareLib.getPendingShares for a nonzero deposit is greater than type(uint96).max.
3. Call ALMVaultAsync.requestDeposit with a nonzero asset amount.
4. The vault transfers the assets to the core, but ALMCore.recordDepositRequest reverts at QueueLib.record's SafeCastLib.toUint96 conversion, so the asynchronous deposit path is unusable for that valid configuration.

---

<a id="f20"></a>

### 20. [LOW] Keeper plans permanently fail once block timestamps exceed uint32

- **Location:** `core/ALMKeeperExtension.sol:102-104`
- **Found by:** edge_case_boundary#2
- **Judge's note:** 1 pass(es): edge_case_boundary#2. Condition: Block timestamps reach or exceed 2^32 seconds. Every keeper execution casts block.timestamp to uint32, so all plans revert after the cast boundary and keeper maintenance and async settlement stop functioning.

**Description**

Every keeper execution stores block.timestamp in Config.lastPlanAt using SafeCastLib.toUint32(block.timestamp). The cast succeeds through timestamp 2^32-1 but reverts at timestamp 2^32 and thereafter. No alternative timestamp representation or recovery path exists.

**Impact**

All keeper plans permanently revert after the uint32 timestamp boundary. Liquidity rebalancing, swaps, asynchronous queue clearing, and settlement stop functioning, leaving future requests pending and preventing normal core maintenance.

**Vulnerable code** (read from your files)

`core/ALMKeeperExtension.sol` lines 100-106

```solidity
  100              uint160 spotSqrtPriceX96 = state.config.checkTrustedDeviation(immutables.pool, trustedSqrtPriceX96);
  101  
  102              // Update State.
  103              state.config.lastPlanAt = SafeCastLib.toUint32(block.timestamp);
  104  
  105              // Collect the fees and calculate the principal of all ranges.
  106              (TokenDelta fees, uint256 amount0, uint256 amount1) =
```

**Exploit steps**

1. Advance the chain timestamp to 2^32 seconds since the Unix epoch or later.
2. Have an otherwise authorized keeper call ALMCore.execute with any valid plan and trusted price.
3. Execution reaches ALMKeeperExtension.execute and reverts at SafeCastLib.toUint32(block.timestamp).
4. Repeat with any plan; every execution continues to revert, so asynchronous requests cannot be cleared or settled and liquidity-management plans cannot run.

---
