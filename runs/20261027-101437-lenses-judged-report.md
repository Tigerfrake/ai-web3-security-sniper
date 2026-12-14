# Audit report: hook

_2026-10-27 · pipeline `lenses-judged` · model `openai/gpt-5.6-luna`_

> These findings and proofs of concept were written by a model. Nothing in this report has been compiled, run or reviewed by a person. Confirm every finding against the code before relying on it, and run every PoC before trusting it.

**Scope:** `/home/tigefrake/Documents/Web3/Contests/Cantina/v4lend/src/hook`
**Findings:** 21 (14 medium, 7 low)

## Summary

| # | Severity | Title | Location | PoC |
|---|---|---|---|---|
| 1 | medium | [Position migration resets protocol-fee time accounting](#f1) | `RevertHookMigrationActions.sol:_migratePositionState; RevertHookAction` | - |
| 2 | medium | [Nearest-trigger selection wraps negative distance and chooses the wrong side](#f2) | `RevertHookLookupBase.sol:82-87 (_checkTriggerConditions)` | - |
| 3 | medium | [Vault migration overwrites replacement configuration without clearing replacement accounting state](#f3) | `RevertHookMigrationActions.sol:110-138 and 260-347 (migrateVaultPositi` | - |
| 4 | medium | [Failed auto-lend deposits permanently lose the fired-side trigger](#f4) | `RevertHookAutoLendActions.sol:_restoreAutoLendPosition (lines 515-545)` | - |
| 5 | medium | [Remint migration arms automation below the minimum position-value gate](#f5) | `RevertHookActionBase.sol:_copyPositionConfig (lines 134-146), called b` | - |
| 6 | medium | [Failed auto-lend restoration leaves a disabled position's opposite trigger orphaned](#f6) | `RevertHookAutoLendActions.sol:515-545` | - |
| 7 | medium | [Per-collection LP protocol fees can be rounded to zero repeatedly](#f7) | `RevertHookAutoLendActions.sol:239-245 (_accrueProtocolFee)` | - |
| 8 | medium | [Auto-lending gain fees can be bypassed by splitting gains across withdrawals](#f8) | `RevertHookAutoLendActions.sol:469-475 (_processLendingGain)` | - |
| 9 | medium | [Fee-rate changes retroactively reprice live accruals](#f9) | `HookFeeController.sol:setLpFeeBps; HookFeeController.sol:setAutoLendFe` | - |
| 10 | medium | [Removing the auto-lend vault silently consumes live deposit triggers](#f10) | `RevertHookConfig.sol:15-23 and RevertHookExecution.sol:111-127` | - |
| 11 | medium | [Invalid live routes can consume automation triggers and disable actions](#f11) | `HookRouteController.sol:37-49 and RevertHookExecution.sol:129-148` | - |
| 12 | medium | [Changing the protocol recipient redirects already-accrued fees](#f12) | `HookFeeController.sol:setProtocolFeeRecipient; RevertHookAutoLendActio` | - |
| 13 | medium | [Unbounded trigger arrays enable front-run gas griefing and trigger starvation](#f13) | `TickLinkedList.sol:97-100 and TickLinkedList.sol:254-269; RevertHookTr` | - |
| 14 | medium | [First LP-fee collection permanently bypasses the time-weighted protocol fee](#f14) | `RevertHookAutoLendActions.sol:_accrueProtocolFee` | - |
| 15 | low | [Initial fee recipient can be set to PoolManager or PositionManager](#f15) | `HookFeeController.sol:53-62, 181-202 (constructor and _validateProtoco` | - |
| 16 | low | [Fee-on-transfer pool currencies silently underpay hook recipients](#f16) | `RevertHookPositionActions.sol:320-336; RevertHookAutoLendActions.sol:4` | - |
| 17 | low | [Rebasing auction currencies can permanently lock escrowed balances](#f17) | `HookAuctionController._pullExact and _transferOutExact; HookLeaseContr` | - |
| 18 | low | [Rebasing ERC4626 share tokens are treated as unowned sweepable balance](#f18) | `RevertHookActionBase._sweepableBalance (lines 457-462)` | - |
| 19 | low | [AUTO_EXIT does not verify that a vault actually repaid the debt](#f19) | `RevertHookActionBase._repayDebtToVault (lines 546-561); RevertHookPosi` | - |
| 20 | low | [Auction and lease pools accept protocol recipients with no claim path](#f20) | `HookAuctionController.sol:configurePool (lines 417-426); HookLeaseCont` | - |
| 21 | low | [Winner views ignore the live executor denylist](#f21) | `HookAuctionController.sol:622-647; HookLeaseController.sol:782-793` | - |

## Findings

<a id="f1"></a>

### 1. [MEDIUM] Position migration resets protocol-fee time accounting

- **Location:** `RevertHookMigrationActions.sol:_migratePositionState; RevertHookActionBase.sol:_copyPositionConfig`
- **Found by:** accounting#1
- **Judge's note:** 1 pass(es): accounting#1. Condition: A configured position is migrated to a replacement token. Migration copies configuration and pending fees but not the source PositionState timing fields. The replacement therefore retains lastCollect == 0 and its first post-migration collection can charge no time-weighted LP protocol fee while the old active-time state is stranded.

**Description**

Both remint migration paths move configuration, swap protection, and pending protocol fees, but never migrate PositionState.lastCollect, accumulatedActiveTime, or the prior collection checkpoint. The replacement is a fresh token ID whose lastCollect is zero. On the first subsequent liquidity-fee collection, _accrueProtocolFee computes feeTime as zero when lastCollect == 0 and returns no protocol fee, even though the replacement position has been active and the old position had already established fee-accounting state. The old token's active-time state is stranded when _disablePosition is called.

**Impact**

Every migrated position can avoid the time-weighted LP protocol fee on its first post-migration fee collection. An owner can repeatedly remint or auto-range a position and obtain a fee-free collection window, causing permanent protocol-fee under-collection.

**Vulnerable code** (read from your files)

`RevertHookMigrationActions.sol` lines 260-319

```solidity
  260      function _migratePositionState(uint256 oldTokenId, uint256 newTokenId, bool requireOldDrained) internal { //@audit-ok
  261          bool oldDrained = positionManager.getPositionLiquidity(oldTokenId) == 0;
  262          if (requireOldDrained && !oldDrained) {
  263              revert InvalidConfig();
  264          }
  265          // Auto-lend accounting (shares, vault, amount) is keyed by token id and every redemption
  266          // path authorizes through the position's owner. Once the loan has moved, nobody can force
  267          // the old token's exit, so its ERC4626 shares would be stranded in the hook. Refuse the
  268          // remint; the owner runs autoLendForceExit first. Migrating the lending state instead would
  269          // mean redeeming inside the vault's reentrancy-locked transform.
  270          if (_positionStates[oldTokenId].autoLendShares != 0) {
  271              revert SharesOutstanding();
  272          }
  273  
  274          (PoolKey memory oldPoolKey,) = positionManager.getPoolAndPositionInfo(oldTokenId);
  275          (PoolKey memory newPoolKey, PositionInfo newPositionInfo) = positionManager.getPoolAndPositionInfo(newTokenId);
  276          if (address(oldPoolKey.hooks) != address(this)) {
  277              revert Unauthorized();
  278          }
  279  
  280          PositionConfig memory config = _positionConfigs[oldTokenId];
  281          bool replacementStaysHere = address(newPoolKey.hooks) == address(this)
  282              && Currency.unwrap(oldPoolKey.currency0) == Currency.unwrap(newPoolKey.currency0)
  283              && Currency.unwrap(oldPoolKey.currency1) == Currency.unwrap(newPoolKey.currency1);
  284          if (!replacementStaysHere) {
  285              // The loan moved to a pool this hook does not serve (another hook, no hook, or another
  286              // pair), so nothing can follow it. Retire the old token's automation instead of leaving
  287              // trigger nodes that would only fail authorization and burn the per-swap execution
  288              // budget. The carried protocol fee stays on the retired token.
  289              if (!PositionModeFlags.isNone(config.modeFlags)) {
  290                  _removePositionTriggersWithConfig(oldTokenId, oldPoolKey, config);
  291                  _disablePosition(oldTokenId);
  292              }
  293              return;
  294          }
  295  
  296          // Swap protection is set independently of automation and a carried protocol fee is owed
  297          // regardless of it, so both follow the position even when there is no config to migrate.
  298          // Both are per currency pair, so they also carry across pools of the same pair. The fee only
  299          // moves once nothing is left on the old position to collect it from; while liquidity stays
  300          // behind it remains owed there and is taken on that position's next removal.
  301          _swapProtectionConfigs[newTokenId] = _swapProtectionConfigs[oldTokenId];
  302          if (oldDrained) {
  303              _migratePendingProtocolFee(newPoolKey, oldTokenId, newTokenId);
  304          }
  305  
  306          if (PositionModeFlags.isNone(config.modeFlags)) {
  307              return;
  308          }
  309          // Triggers are keyed by pool, so automation only follows a remint inside the same pool.
  310          // A configured position moving to another fee tier must be reconfigured first.
  311          if (PoolId.unwrap(oldPoolKey.toId()) != PoolId.unwrap(newPoolKey.toId())) {
  312              revert InvalidConfig();
  313          }
  314          _validateRangeConfig(newPoolKey.tickSpacing, newPositionInfo.tickLower(), newPositionInfo.tickUpper(), config);
  315  
  316          // Base tick first: the trigger evaluation below reads it for auto-leverage triggers. The
  317          // base is recentred on the current tick, so a correction that was about to fire on the
  318          // old position is not carried over: the replacement waits for a fresh ten-spacing move.
  319          // That is the regular price-path correction model; rejecting off-target migrations would
       ...
```

`RevertHookActionBase.sol` lines 135-147

```solidity
  135      function _copyPositionConfig(uint256 newTokenId, PositionConfig storage oldConfig) internal { //@audit-ok
  136          _positionConfigs[newTokenId] = oldConfig;
  137          if (_positionStates[newTokenId].lastActivated == 0) {
  138              _positionStates[newTokenId].lastActivated = uint32(block.timestamp);
  139          }
  140          (PoolKey memory poolKey,) = positionManager.getPoolAndPositionInfo(newTokenId);
  141          if (PositionModeFlags.hasAutoLeverage(oldConfig.modeFlags)) {
  142              int24 currentTick = _getTickLower(_getCurrentTick(poolKey.toId()), poolKey.tickSpacing);
  143              _positionStates[newTokenId].autoLeverageBaseTick = currentTick;
  144          }
  145          _addPositionTriggers(newTokenId, poolKey);
  146          emit SetPositionConfig(newTokenId, _positionConfigs[newTokenId]);
  147      }
```

**Exploit steps**

1. Configure and activate a position with a mode that permits remint migration, and perform at least one fee collection so the old token's lastCollect is nonzero.
2. Trigger AUTO_RANGE or perform an authorized tagged remint migration, causing _migratePositionState or _migrateRemintedPosition to move the automation to a new token ID.
3. Allow the replacement position to accrue LP fees.
4. Call autoCollect or remove liquidity on the replacement. Its new PositionState.lastCollect is zero, so _accrueProtocolFee charges no LP protocol fee for this collection.
5. Repeat the remint process to obtain another first-collection exemption.

---

<a id="f2"></a>

### 2. [MEDIUM] Nearest-trigger selection wraps negative distance and chooses the wrong side

- **Location:** `RevertHookLookupBase.sol:82-87 (_checkTriggerConditions)`
- **Found by:** accounting#2
- **Judge's note:** 1 pass(es): accounting#2. Condition: Both lower and upper triggers are satisfied during immediate trigger evaluation. The lower distance subtracts the current tick from a lower trigger even though that result is negative, causing uint256 wraparound and usually selecting the upper trigger regardless of proximity. This can dispatch automation in the wrong direction and cause avoidable swaps or position changes.

**Description**

When both lower and upper triggers are satisfied, the lower distance is calculated as `uint256(int256(lowerTrigger) - int256(currentTickLower))`. Because a satisfied lower trigger is less than or equal to the current tick, this value is negative and wraps to a near-maximum uint256 instead of being converted to an absolute distance. The comparison therefore almost always selects the upper trigger, even when the lower trigger is materially closer.

**Impact**

Immediate execution and migration validation can select the wrong trigger direction. Depending on the configured modes, the hook may execute an auto-exit, range change, leverage adjustment, or lending action for the farther side, causing swaps and position changes at the wrong price direction and potentially imposing avoidable trading loss.

**Vulnerable code** (read from your files)

`RevertHookLookupBase.sol` lines 65-97

```solidity
   65      function _checkTriggerConditions( //@audit
   66          uint256 tokenId,
   67          PoolKey memory poolKey,
   68          PositionConfig memory config,
   69          int24 posTickLower,
   70          int24 posTickUpper
   71      ) internal view returns (bool shouldExecute, bool isUpperTrigger, int24 triggeredTick) {
   72          PoolId poolId = poolKey.toId();
   73          int24 currentTickLower = _getTickLower(_getTick(poolId), poolKey.tickSpacing);
   74  
   75          int24[4] memory triggerTicks = _computeTriggerTicksMemory(tokenId, poolKey, config, posTickLower, posTickUpper);
   76          int24 lowerTrigger = _getNearestSatisfiedLowerTrigger(currentTickLower, triggerTicks[0], triggerTicks[1]);
   77          int24 upperTrigger = _getNearestSatisfiedUpperTrigger(currentTickLower, triggerTicks[2], triggerTicks[3]);
   78  
   79          bool lowerSatisfied = lowerTrigger != type(int24).min;
   80          bool upperSatisfied = upperTrigger != type(int24).max;
   81  
   82          if (lowerSatisfied && upperSatisfied) {
   83              // forge-lint: disable-next-line(unsafe-typecast)
   84              uint256 lowerDistance = uint256(int256(lowerTrigger) - int256(currentTickLower));
   85              // forge-lint: disable-next-line(unsafe-typecast)
   86              uint256 upperDistance = uint256(int256(currentTickLower) - int256(upperTrigger));
   87              return lowerDistance <= upperDistance ? (true, false, lowerTrigger) : (true, true, upperTrigger);
   88          }
   89          if (lowerSatisfied) {
   90              return (true, false, lowerTrigger);
   91          }
   92          if (upperSatisfied) {
   93              return (true, true, upperTrigger);
   94          }
   95  
   96          return (false, false, 0);
   97      }
```

**Exploit steps**

1. Configure a position with trigger-based automation whose lower and upper trigger conditions can overlap, such as a lower trigger at tick 100 and an upper trigger at tick -200; the configuration path does not reject overlapping absolute triggers.
2. Place the pool at tick 0 so both `currentTickLower <= lowerTrigger` and `currentTickLower >= upperTrigger` are true.
3. Invoke `setPositionConfig` or otherwise reach immediate trigger evaluation.
4. The lower distance becomes `uint256(-100)`, while the upper distance is 200, so the wrapped lower distance is larger and the code returns the upper trigger instead of the nearer lower trigger.
5. The selected upper-side action is consumed and dispatched, although the lower-side action was the nearer satisfied trigger.

---

<a id="f3"></a>

### 3. [MEDIUM] Vault migration overwrites replacement configuration without clearing replacement accounting state

- **Location:** `RevertHookMigrationActions.sol:110-138 and 260-347 (migrateVaultPosition and _migratePositionState)`
- **Found by:** accounting#2
- **Judge's note:** 1 pass(es): accounting#2. Condition: A vault migration targets a replacement token that already has hook state, triggers, or auto-lend custody. migrateVaultPosition does not require the replacement to be blank, while _migratePositionState overwrites configuration and merges fees without clearing the replacement's PositionState, triggers, auto-lend fields, or custody accounting. The replacement can therefore operate with token-ID state belonging to a prior position.

**Description**

`migrateVaultPosition` verifies ownership and transform-token relationships but does not require the replacement token to be blank. `_migratePositionState` then overwrites `_positionConfigs[newTokenId]`, overwrites swap protection, merges pending protocol fees, and adds new trigger nodes without clearing the replacement's existing `PositionState`, pending triggers, or auto-lend custody state. In particular, `_positionStates[newTokenId].autoLendShares`, `autoLendAmount`, `autoLendVault`, active-time fields, and the corresponding `_custodiedShares` total are retained while the old token's configuration is copied over them.

**Impact**

A migration onto a previously configured or auto-lent replacement produces mismatched token-ID accounting: the replacement can carry lending shares and custody totals belonging to its prior state while operating under the old position's configuration, and old and new trigger registrations can coexist. Subsequent withdrawals, force exits, protocol-fee settlement, or automation can redeem or settle against the wrong state and can leave shares, fee obligations, or trigger registrations stranded.

**Vulnerable code** (read from your files)

`RevertHookMigrationActions.sol` lines 108-140

```solidity
  108      ///      old token in the mint hookData (see afterAddLiquidity); without that opt-in the replacement
  109      ///      starts without automation - see AUDIT-ACCEPTED-NONVAULT-REMINT-AUTOMATION-LOSS in V4Utils.
  110      function migrateVaultPosition(uint256 oldTokenId, uint256 newTokenId) external { //@audit-ok
  111          if (address(this) == _selfAddress) {
  112              revert Unauthorized();
  113          }
  114          // The vault forwards borrower-chosen calldata to any allowlisted transformer, this hook
  115          // included, so `oldTokenId` must be the token the running transform started with: the
  116          // vault records it when the transform begins and the remint moves transformedTokenId to
  117          // the replacement. Otherwise a borrower could name any other position they own and have
  118          // its automation, swap protection and carried fee rewritten onto the transformed one.
  119          IVault vault = IVault(msg.sender);
  120          if (
  121              !_vaults[msg.sender] || oldTokenId == newTokenId || vault.transformedTokenId() != newTokenId
  122                  || vault.transformOriginTokenId() != oldTokenId
  123          ) {
  124              revert Unauthorized();
  125          }
  126          IERC721 nft = IERC721(address(positionManager));
  127          if (nft.ownerOf(oldTokenId) != msg.sender || nft.ownerOf(newTokenId) != msg.sender) {
  128              revert Unauthorized();
  129          }
  130          // The vault forwards borrower-chosen calldata to any allowlisted transformer, so nothing
  131          // above ties `oldTokenId` to the transform in progress. A remint keeps the vault-side loan
  132          // owner: the old token's owner record is the account that now owns the replacement. A
  133          // different owner means a borrower is pointing at someone else's position (M-02). The old
  134          // token may keep liquidity (partial range changes leave some behind).
  135          if (vault.ownerOf(oldTokenId) != vault.ownerOf(newTokenId)) {
  136              revert Unauthorized();
  137          }
  138          _migratePositionState(oldTokenId, newTokenId, false);
  139      }
  140
```

`RevertHookMigrationActions.sol` lines 258-317

```solidity
  258      ///      replacement above the value minimum. `requireOldDrained` makes a live old position a
  259      ///      refusal instead of a partial migration.
  260      function _migratePositionState(uint256 oldTokenId, uint256 newTokenId, bool requireOldDrained) internal { //@audit-ok
  261          bool oldDrained = positionManager.getPositionLiquidity(oldTokenId) == 0;
  262          if (requireOldDrained && !oldDrained) {
  263              revert InvalidConfig();
  264          }
  265          // Auto-lend accounting (shares, vault, amount) is keyed by token id and every redemption
  266          // path authorizes through the position's owner. Once the loan has moved, nobody can force
  267          // the old token's exit, so its ERC4626 shares would be stranded in the hook. Refuse the
  268          // remint; the owner runs autoLendForceExit first. Migrating the lending state instead would
  269          // mean redeeming inside the vault's reentrancy-locked transform.
  270          if (_positionStates[oldTokenId].autoLendShares != 0) {
  271              revert SharesOutstanding();
  272          }
  273  
  274          (PoolKey memory oldPoolKey,) = positionManager.getPoolAndPositionInfo(oldTokenId);
  275          (PoolKey memory newPoolKey, PositionInfo newPositionInfo) = positionManager.getPoolAndPositionInfo(newTokenId);
  276          if (address(oldPoolKey.hooks) != address(this)) {
  277              revert Unauthorized();
  278          }
  279  
  280          PositionConfig memory config = _positionConfigs[oldTokenId];
  281          bool replacementStaysHere = address(newPoolKey.hooks) == address(this)
  282              && Currency.unwrap(oldPoolKey.currency0) == Currency.unwrap(newPoolKey.currency0)
  283              && Currency.unwrap(oldPoolKey.currency1) == Currency.unwrap(newPoolKey.currency1);
  284          if (!replacementStaysHere) {
  285              // The loan moved to a pool this hook does not serve (another hook, no hook, or another
  286              // pair), so nothing can follow it. Retire the old token's automation instead of leaving
  287              // trigger nodes that would only fail authorization and burn the per-swap execution
  288              // budget. The carried protocol fee stays on the retired token.
  289              if (!PositionModeFlags.isNone(config.modeFlags)) {
  290                  _removePositionTriggersWithConfig(oldTokenId, oldPoolKey, config);
  291                  _disablePosition(oldTokenId);
  292              }
  293              return;
  294          }
  295  
  296          // Swap protection is set independently of automation and a carried protocol fee is owed
  297          // regardless of it, so both follow the position even when there is no config to migrate.
  298          // Both are per currency pair, so they also carry across pools of the same pair. The fee only
  299          // moves once nothing is left on the old position to collect it from; while liquidity stays
  300          // behind it remains owed there and is taken on that position's next removal.
  301          _swapProtectionConfigs[newTokenId] = _swapProtectionConfigs[oldTokenId];
  302          if (oldDrained) {
  303              _migratePendingProtocolFee(newPoolKey, oldTokenId, newTokenId);
  304          }
  305  
  306          if (PositionModeFlags.isNone(config.modeFlags)) {
  307              return;
  308          }
  309          // Triggers are keyed by pool, so automation only follows a remint inside the same pool.
  310          // A configured position moving to another fee tier must be reconfigured first.
  311          if (PoolId.unwrap(oldPoolKey.toId()) != PoolId.unwrap(newPoolKey.toId())) {
  312              revert InvalidConfig();
  313          }
  314          _validateRangeConfig(newPoolKey.tickSpacing, newPositionInfo.tickLower(), newPositionInfo.tickUpper(), config);
  315  
  316          // Base tick first: the trigger evaluation below reads it for auto-leverage triggers. The
  317          // base is recentred on the current tick, so a correction that was about to fire on the
       ...
```

**Exploit steps**

1. Have a registered vault hold two position NFTs with the same vault-side owner, with the prospective replacement NFT already carrying automation state or auto-lend shares.
2. Start a vault transform for the old token that results in the existing NFT being supplied as `newTokenId`, and call `migrateVaultPosition(oldTokenId, newTokenId)` during the transform.
3. The migration checks only that both NFTs are held by the vault and that the transform IDs and vault-side owners match; it does not reject the nonblank replacement.
4. `_migratePositionState` copies the old configuration to the replacement, adds the old pending protocol fees, and adds the old triggers, but leaves the replacement's prior `PositionState`, custody shares, and prior trigger nodes in storage.
5. Trigger a later auto-lend withdrawal, force exit, protocol-fee settlement, or automation walk on the replacement; the operation uses the mixed old/new accounting state and can settle or redeem value under an unrelated configuration.

---

<a id="f4"></a>

### 4. [MEDIUM] Failed auto-lend deposits permanently lose the fired-side trigger

- **Location:** `RevertHookAutoLendActions.sol:_restoreAutoLendPosition (lines 515-545)`
- **Found by:** lifecycle#1
- **Judge's note:** 1 pass(es): lifecycle#1. Condition: An auto-lend deposit reverts or returns zero shares after its trigger has been popped. Restoration removes the already-popped fired-side node but does not re-add it, leaving the position without that side's deposit trigger. Future crossings on the failed side therefore no longer invoke auto-lend.

**Description**

The swap-time trigger node is popped before autoLendDeposit executes. When the ERC4626 deposit reverts or returns zero shares, _restoreAutoLendPosition successfully restores liquidity but calls _removeAutoLendDepositTrigger(tokenId, poolKey, positionInfo, isUpperTrigger) and never re-adds the position's deposit triggers. The trigger on the fired side has already been popped, so this removal is a no-op; the opposite-side trigger remains, but the fired-side trigger is permanently absent while the position remains activated and configured for AUTO_LEND.

**Impact**

After one failed or zero-share lending deposit, the position no longer responds to future out-of-range crossings on the failed side. Its liquidity can remain outside the range indefinitely instead of being deposited into the lending vault, causing loss of expected lending yield and breaking the AUTO_LEND lifecycle.

**Vulnerable code** (read from your files)

`RevertHookAutoLendActions.sol` lines 513-547

```solidity
  513      }
  514  
  515      function _restoreAutoLendPosition( //@audit-ok
  516          uint256 tokenId,
  517          PoolKey memory poolKey,
  518          PositionInfo positionInfo,
  519          Currency currency0,
  520          Currency currency1,
  521          uint256 amount0,
  522          uint256 amount1,
  523          address owner,
  524          bool isUpperTrigger
  525      ) internal {
  526          // never fund the restore beyond what the action may spend (custodied shares are reserved)
  527          uint256 available0 = _sweepableBalance(currency0);
  528          uint256 available1 = _sweepableBalance(currency1);
  529          if (amount0 > available0) amount0 = available0;
  530          if (amount1 > available1) amount1 = available1;
  531          _approveToken(currency0, amount0);
  532          _approveToken(currency1, amount1);
  533          (
  534              uint256 restored0,
  535              uint256 restored1
  536              // forge-lint: disable-next-line(unsafe-typecast)
  537          ) = _increaseLiquidity(tokenId, poolKey, positionInfo, uint128(amount0), uint128(amount1));
  538          _sendLeftoverTokens(tokenId, currency0, currency1, owner);
  539  
  540          if (restored0 == 0 && restored1 == 0) {
  541              _disablePosition(tokenId);
  542          } else {
  543              _removeAutoLendDepositTrigger(tokenId, poolKey, positionInfo, isUpperTrigger);
  544          }
  545      }
  546  
  547      function _removeAutoLendDepositTrigger( //@audit-ok
```

**Exploit steps**

1. Configure a position with AUTO_LEND and valid lending vaults, leaving the position activated with both deposit-side triggers registered.
2. Move the pool price across one deposit trigger so the trigger node is popped and autoLendDeposit is dispatched.
3. Cause the configured ERC4626 vault's deposit call to revert or return zero shares, for example through a temporary vault failure or a zero-share rounding condition.
4. Allow the restoration path to restore the position's liquidity successfully.
5. Observe that the fired-side trigger was not reinserted; later crossings of that side no longer invoke autoLendDeposit.

---

<a id="f5"></a>

### 5. [MEDIUM] Remint migration arms automation below the minimum position-value gate

- **Location:** `RevertHookActionBase.sol:_copyPositionConfig (lines 134-146), called by RevertHookAutoLendActions._processLendWithdraw (lines 436-450)`
- **Found by:** lifecycle#1
- **Judge's note:** 1 pass(es): lifecycle#1. Condition: An auto-lend withdrawal remints or restores a position whose value is below the configured minimum. The auto-lend withdrawal paths call _copyPositionConfig or _addPositionTriggers without applying the minimum-value gate used by normal configuration and migration. Below-minimum positions can consequently remain activated and repeatedly exposed to permissionless automation.

**Description**

_copyPositionConfig copies the old configuration, sets lastActivated, and unconditionally calls _addPositionTriggers without checking _minPositionValueNative. The normal configuration path and the vault migration path enforce the minimum-value gate, but the auto-lend withdrawal remint path calls _migrateRemintedPosition, which uses _copyPositionConfig and bypasses that validation.

**Impact**

If an auto-lend vault suffers a loss and withdrawal/reentry produces a replacement position that has nonzero liquidity but value below the configured minimum, the replacement is nevertheless activated and trigger-armed. This violates the position lifecycle invariant and can leave dust positions exposed to repeated permissionless automation attempts and trigger processing until the owner manually disables them.

**Vulnerable code** (read from your files)

`RevertHookActionBase.sol` lines 132-148

```solidity
  132      // ==================== Position Config Helpers ====================
  133  
  134      /// @notice Copies configuration from one position to a new position
  135      function _copyPositionConfig(uint256 newTokenId, PositionConfig storage oldConfig) internal { //@audit-ok
  136          _positionConfigs[newTokenId] = oldConfig;
  137          if (_positionStates[newTokenId].lastActivated == 0) {
  138              _positionStates[newTokenId].lastActivated = uint32(block.timestamp);
  139          }
  140          (PoolKey memory poolKey,) = positionManager.getPoolAndPositionInfo(newTokenId);
  141          if (PositionModeFlags.hasAutoLeverage(oldConfig.modeFlags)) {
  142              int24 currentTick = _getTickLower(_getCurrentTick(poolKey.toId()), poolKey.tickSpacing);
  143              _positionStates[newTokenId].autoLeverageBaseTick = currentTick;
  144          }
  145          _addPositionTriggers(newTokenId, poolKey);
  146          emit SetPositionConfig(newTokenId, _positionConfigs[newTokenId]);
  147      }
  148
```

`RevertHookActionBase.sol` lines 434-452

```solidity
  434      function _decreaseLiquidityPartial(PoolKey memory poolKey, uint256 tokenId, uint128 liquidityToRemove) //@audit-ok
  435          internal
  436          returns (Currency currency0, Currency currency1, uint256 amount0, uint256 amount1)
  437      {
  438          currency0 = poolKey.currency0;
  439          currency1 = poolKey.currency1;
  440  
  441          bytes memory actions = abi.encodePacked(uint8(Actions.DECREASE_LIQUIDITY), uint8(Actions.TAKE_PAIR));
  442          if (_modifyLiquiditiesWithPair(
  443                  actions, abi.encode(tokenId, liquidityToRemove, 0, 0, bytes("")), currency0, currency1, 0
  444              )) {
  445              amount0 = _sweepableBalance(currency0);
  446              amount1 = _sweepableBalance(currency1);
  447          }
  448      }
  449  
  450      // ==================== Token Transfer Helpers ====================
  451  
  452      /// @notice Balance of `currency` the running action may treat as its own
```

**Exploit steps**

1. Configure a position above the minimum value with AUTO_LEND and let it deposit one side into the configured ERC4626 vault.
2. Cause the lending vault's share price to fall so redemption returns a small but nonzero amount that can still mint liquidity below _minPositionValueNative.
3. Trigger autoLendWithdraw.
4. Observe that _processLendWithdraw mints a replacement and calls _migrateRemintedPosition.
5. Observe that _copyPositionConfig installs the old nonempty configuration and triggers without checking the replacement's value, leaving the below-minimum position activated.

---

<a id="f6"></a>

### 6. [MEDIUM] Failed auto-lend restoration leaves a disabled position's opposite trigger orphaned

- **Location:** `RevertHookAutoLendActions.sol:515-545`
- **Found by:** lifecycle#2
- **Judge's note:** 1 pass(es): lifecycle#2. Condition: Auto-lend restoration restores no liquidity and disables the position. _disablePosition clears configuration but does not remove the opposite-side deposit trigger left in the linked list. The disabled node is later dispatched as MODE_NONE, consuming part of the per-swap execution budget and enabling trigger-based gas griefing.

**Description**

When auto-lend deposit restoration fails, `_restoreAutoLendPosition` calls `_disablePosition(tokenId)` but does not remove the position's remaining deposit trigger. The trigger that fired was already popped by `_afterSwap`, while the opposite-side trigger remains in the linked list. `_disablePosition` only clears the configuration and deactivates the position; it does not remove trigger nodes. Consequently, a disabled position remains reachable from a trigger list and is later dispatched with `MODE_NONE`.

**Impact**

Dead trigger nodes consume the bounded `_MAX_EXECUTIONS_PER_SWAP` execution budget. An attacker can accumulate many such disabled positions, causing subsequent swaps to spend their automation budget processing no-op entries and delaying legitimate position automation. Reconfiguring the position before the orphaned node is crossed does not clean the stale node because `_setPositionConfig` removes triggers using the already-cleared `MODE_NONE` configuration.

**Vulnerable code** (read from your files)

`RevertHookAutoLendActions.sol` lines 513-547

```solidity
  513      }
  514  
  515      function _restoreAutoLendPosition( //@audit-ok
  516          uint256 tokenId,
  517          PoolKey memory poolKey,
  518          PositionInfo positionInfo,
  519          Currency currency0,
  520          Currency currency1,
  521          uint256 amount0,
  522          uint256 amount1,
  523          address owner,
  524          bool isUpperTrigger
  525      ) internal {
  526          // never fund the restore beyond what the action may spend (custodied shares are reserved)
  527          uint256 available0 = _sweepableBalance(currency0);
  528          uint256 available1 = _sweepableBalance(currency1);
  529          if (amount0 > available0) amount0 = available0;
  530          if (amount1 > available1) amount1 = available1;
  531          _approveToken(currency0, amount0);
  532          _approveToken(currency1, amount1);
  533          (
  534              uint256 restored0,
  535              uint256 restored1
  536              // forge-lint: disable-next-line(unsafe-typecast)
  537          ) = _increaseLiquidity(tokenId, poolKey, positionInfo, uint128(amount0), uint128(amount1));
  538          _sendLeftoverTokens(tokenId, currency0, currency1, owner);
  539  
  540          if (restored0 == 0 && restored1 == 0) {
  541              _disablePosition(tokenId);
  542          } else {
  543              _removeAutoLendDepositTrigger(tokenId, poolKey, positionInfo, isUpperTrigger);
  544          }
  545      }
  546  
  547      function _removeAutoLendDepositTrigger( //@audit-ok
```

**Exploit steps**

1. Configure an AUTO_LEND vault and configure a position with AUTO_LEND so both deposit-side triggers are registered.
2. Move the pool price across one deposit trigger so the hook pops that trigger and calls `autoLendDeposit`.
3. Make the lending deposit fail and make `_increaseLiquidity` unable to restore the original liquidity, causing `_restoreAutoLendPosition` to reach its `restored0 == 0 && restored1 == 0` branch.
4. `_restoreAutoLendPosition` calls `_disablePosition`, but the opposite deposit trigger remains registered in `_lowerTriggerAfterSwap` or `_upperTriggerAfterSwap`.
5. Repeat this with multiple positions, then submit swaps that cross the stale trigger buckets; each stale position is popped and dispatched while its configuration is `MODE_NONE`, consuming one execution slot and delaying valid automation actions.

---

<a id="f7"></a>

### 7. [MEDIUM] Per-collection LP protocol fees can be rounded to zero repeatedly

- **Location:** `RevertHookAutoLendActions.sol:239-245 (_accrueProtocolFee)`
- **Found by:** math_precision#2
- **Judge's note:** 1 pass(es): math_precision#2. Condition: A position repeatedly collects small LP-fee amounts whose individually rounded protocol fee is zero. _accrueProtocolFee floors each collection independently and stores no fractional remainder. Publicly callable auto-collects can therefore systematically underpay the protocol relative to the aggregate fee due.

**Description**

The time-weighted LP protocol fee is calculated with integer division independently for every liquidity operation: `fee0 = fees0 * accumulatedActiveTime * lpFeeBps / denominator` and likewise for currency1. Fractional fee remainders are discarded and are not carried into a later collection. Because `takeProtocolFees` runs on every fee-only collection and `autoCollect` is publicly callable, a position can collect many small fee slices for which the individually rounded protocol fee is zero, even though the aggregate collected fees should incur a material protocol fee.

**Impact**

The protocol recipient can be systematically underpaid. For example, with a 1% protocol fee and an active position collecting 99 raw token units per operation, every operation charges zero protocol fee; after 100 such collections, 9,900 units have been collected while the protocol should have received approximately 99 units.

**Vulnerable code** (read from your files)

`RevertHookAutoLendActions.sol` lines 212-247

```solidity
  212      function _accrueProtocolFee(uint256 tokenId, BalanceDelta feeDelta) internal returns (uint256 fee0, uint256 fee1) { //@audit-ok
  213          PositionState storage state = _positionStates[tokenId];
  214          uint32 accumulatedActiveTime = state.accumulatedActiveTime;
  215          uint32 lastActivated = state.lastActivated;
  216          uint32 currentTime = uint32(block.timestamp);
  217          if (lastActivated > 0) {
  218              accumulatedActiveTime += currentTime - lastActivated;
  219              state.lastActivated = currentTime;
  220          }
  221  
  222          uint32 lastCollect = state.lastCollect;
  223          uint32 feeTime = lastCollect == 0 ? 0 : currentTime - lastCollect;
  224          state.lastCollect = currentTime;
  225          state.accumulatedActiveTime = 0;
  226  
  227          if (feeTime == 0 || accumulatedActiveTime == 0) {
  228              return (0, 0);
  229          }
  230          if (accumulatedActiveTime > feeTime) {
  231              accumulatedActiveTime = feeTime;
  232          }
  233  
  234          uint16 lpFeeBps = hookFeeController.lpFeeBps();
  235          if (lpFeeBps == 0) {
  236              return (0, 0);
  237          }
  238  
  239          // Accrued LP fees are never negative; guard anyway so a hostile delta cannot underflow.
  240          uint256 fees0 = feeDelta.amount0() > 0 ? uint256(int256(feeDelta.amount0())) : 0;
  241          uint256 fees1 = feeDelta.amount1() > 0 ? uint256(int256(feeDelta.amount1())) : 0;
  242          // uint128 * uint32 * uint16 cannot overflow uint256.
  243          uint256 denominator = 10000 * uint256(feeTime);
  244          fee0 = fees0 * accumulatedActiveTime * lpFeeBps / denominator;
  245          fee1 = fees1 * accumulatedActiveTime * lpFeeBps / denominator;
  246      }
  247
```

**Exploit steps**

1. Configure a position with an active collection mode and ensure the configured LP protocol fee is nonzero, such as 100 bps.
2. Allow the position to accrue a small fee amount below the fee denominator threshold, such as 99 raw units for a 1% fee.
3. Call the public `autoCollect` path to collect that slice, causing `_accrueProtocolFee` to round the protocol fee down to zero.
4. Repeat the accrual and collection cycle many times, or have a keeper invoke `autoCollect` after each small fee accrual.
5. Observe that `protocolFeesAccrued` remains zero while the aggregate collected LP fees would produce a material protocol fee.

---

<a id="f8"></a>

### 8. [MEDIUM] Auto-lending gain fees can be bypassed by splitting gains across withdrawals

- **Location:** `RevertHookAutoLendActions.sol:469-475 (_processLendingGain)`
- **Found by:** math_precision#2
- **Judge's note:** 1 pass(es): math_precision#2. Condition: An auto-lend position realizes gains through multiple withdrawals and redeposits, with each gain below the fee-rounding threshold. _processLendingGain independently floors the fee for every withdrawal and carries no fractional remainder. Splitting yield across cycles can therefore avoid the intended aggregate auto-lend protocol fee.

**Description**

The protocol fee on an ERC4626 lending gain is independently floored on every withdrawal: `protocolFee = gain * hookFeeController.autoLendFeeBps() / 10000`. No fractional fee remainder is stored. The withdrawal path resets the position's recorded `autoLendAmount` and can re-enter the position into the lending vault, so gains can be realized in multiple withdrawal/redeposit cycles. Each gain below the fee-denominator threshold pays zero even though the aggregate gain should be charged.

**Impact**

A position owner can retain the protocol's intended share of lending yield by realizing many small gains. With a 1% fee, 100 cycles each realizing 99 raw units produce 9,900 aggregate gain but zero protocol fee instead of approximately 99 units.

**Vulnerable code** (read from your files)

`RevertHookAutoLendActions.sol` lines 464-477

```solidity
  464      function _processLendingGain(uint256 redeemedAmount, uint256 originalAmount) //@audit-ok
  465          internal
  466          view
  467          returns (uint256 netRedeemedAmount, uint256 protocolFee)
  468      {
  469          netRedeemedAmount = redeemedAmount;
  470          uint256 gain = redeemedAmount > originalAmount ? redeemedAmount - originalAmount : 0;
  471          if (gain > 0) {
  472              protocolFee = gain * hookFeeController.autoLendFeeBps() / 10000;
  473              if (protocolFee > 0) {
  474                  netRedeemedAmount -= protocolFee;
  475              }
  476          }
  477      }
```

**Exploit steps**

1. Configure an auto-lend position with a nonzero `autoLendFeeBps`, such as 100 bps, and a lending vault whose share price can increase over time.
2. Allow the lending position to accrue a small gain below the fee rounding threshold, such as 99 raw units for a 1% fee.
3. Cause the position's withdrawal trigger to fire while the position is in range, invoking `autoLendWithdraw` and `_processLendingGain`.
4. Let the withdrawn funds be re-entered into a new lending position, which resets `autoLendAmount` to the post-withdrawal amount.
5. Repeat the yield accrual and withdrawal/redeposit cycle many times; each individual gain rounds its protocol fee to zero while the aggregate gain is materially larger.

---

<a id="f9"></a>

### 9. [MEDIUM] Fee-rate changes retroactively reprice live accruals

- **Location:** `HookFeeController.sol:setLpFeeBps; HookFeeController.sol:setAutoLendFeeBps; RevertHookAutoLendActions.sol:_accrueProtocolFee; RevertHookAutoLendActions.sol:_processLendingGain`
- **Found by:** admin_config#1, admin_config#2
- **Judge's note:** 2 pass(es): admin_config#1, admin_config#2. Condition: Governance changes LP or auto-lend fee rates while live positions have uncollected accruals or unrealized gains. Both setters mutate global rates without checkpointing positions, and settlement applies the current rate to the entire historical interval or redemption gain. Pre-change LP fees and lending gains can therefore be repriced upward or downward by a later trusted-admin update.

**Description**

Changing lpFeeBps does not checkpoint active positions. When a position later collects, _accrueProtocolFee applies the newly configured rate to the entire feeDelta accumulated since lastCollect, including fees earned before the setter call. Likewise, _processLendingGain applies the current autoLendFeeBps to the entire redemption gain, without recording the fee rate at deposit or during the accrual period.

**Impact**

Governance can set lpFeeBps to zero immediately before a live position collects and permanently eliminate protocol fees on the prior accrual period, or raise it and overcharge users for historical fees. The same issue lets a live auto-lend position's pre-change yield be charged at a post-change auto-lend fee rate.

**Vulnerable code** (read from your files)

`HookFeeController.sol` lines 111-116

```solidity
  111      function setLpFeeBps(uint16 newLpFeeBps) external { //@audit-ok
  112          _checkOwner();
  113          _validateGainFeeBps(newLpFeeBps);
  114          _lpFeeBps = newLpFeeBps;
  115          emit SetLpFeeBps(newLpFeeBps);
  116      }
```

`HookFeeController.sol` lines 118-123

```solidity
  118      function setAutoLendFeeBps(uint16 newAutoLendFeeBps) external { //@audit-ok
  119          _checkOwner();
  120          _validateGainFeeBps(newAutoLendFeeBps);
  121          _autoLendFeeBps = newAutoLendFeeBps;
  122          emit SetAutoLendFeeBps(newAutoLendFeeBps);
  123      }
```

`RevertHookAutoLendActions.sol` lines 212-246

```solidity
  212      function _accrueProtocolFee(uint256 tokenId, BalanceDelta feeDelta) internal returns (uint256 fee0, uint256 fee1) { //@audit-ok
  213          PositionState storage state = _positionStates[tokenId];
  214          uint32 accumulatedActiveTime = state.accumulatedActiveTime;
  215          uint32 lastActivated = state.lastActivated;
  216          uint32 currentTime = uint32(block.timestamp);
  217          if (lastActivated > 0) {
  218              accumulatedActiveTime += currentTime - lastActivated;
  219              state.lastActivated = currentTime;
  220          }
  221  
  222          uint32 lastCollect = state.lastCollect;
  223          uint32 feeTime = lastCollect == 0 ? 0 : currentTime - lastCollect;
  224          state.lastCollect = currentTime;
  225          state.accumulatedActiveTime = 0;
  226  
  227          if (feeTime == 0 || accumulatedActiveTime == 0) {
  228              return (0, 0);
  229          }
  230          if (accumulatedActiveTime > feeTime) {
  231              accumulatedActiveTime = feeTime;
  232          }
  233  
  234          uint16 lpFeeBps = hookFeeController.lpFeeBps();
  235          if (lpFeeBps == 0) {
  236              return (0, 0);
  237          }
  238  
  239          // Accrued LP fees are never negative; guard anyway so a hostile delta cannot underflow.
  240          uint256 fees0 = feeDelta.amount0() > 0 ? uint256(int256(feeDelta.amount0())) : 0;
  241          uint256 fees1 = feeDelta.amount1() > 0 ? uint256(int256(feeDelta.amount1())) : 0;
  242          // uint128 * uint32 * uint16 cannot overflow uint256.
  243          uint256 denominator = 10000 * uint256(feeTime);
  244          fee0 = fees0 * accumulatedActiveTime * lpFeeBps / denominator;
  245          fee1 = fees1 * accumulatedActiveTime * lpFeeBps / denominator;
  246      }
```

`RevertHookAutoLendActions.sol` lines 464-477

```solidity
  464      function _processLendingGain(uint256 redeemedAmount, uint256 originalAmount) //@audit-ok
  465          internal
  466          view
  467          returns (uint256 netRedeemedAmount, uint256 protocolFee)
  468      {
  469          netRedeemedAmount = redeemedAmount;
  470          uint256 gain = redeemedAmount > originalAmount ? redeemedAmount - originalAmount : 0;
  471          if (gain > 0) {
  472              protocolFee = gain * hookFeeController.autoLendFeeBps() / 10000;
  473              if (protocolFee > 0) {
  474                  netRedeemedAmount -= protocolFee;
  475              }
  476          }
  477      }
```

**Exploit steps**

1. Activate a position and let it accrue LP fees while lpFeeBps is set to a nonzero value.
2. Before the position performs its next fee-collecting liquidity operation, call setLpFeeBps with zero or another different rate.
3. Trigger the collection. _accrueProtocolFee reads the new rate and applies it to all fees in feeDelta since lastCollect, including fees earned before the change.
4. Alternatively, deposit into auto-lend, allow the vault share value to increase, change autoLendFeeBps, and then call autoLendForceExit or trigger autoLendWithdraw; the new rate is applied to the full historical gain.

---

<a id="f10"></a>

### 10. [MEDIUM] Removing the auto-lend vault silently consumes live deposit triggers

- **Location:** `RevertHookConfig.sol:15-23 and RevertHookExecution.sol:111-127`
- **Found by:** admin_config#1
- **Judge's note:** 1 pass(es): admin_config#1. Condition: The owner removes or clears the global auto-lend vault while AUTO_LEND positions remain live. The fired trigger is popped before autoLendDeposit discovers that the vault is missing, and the failure branch does not re-arm it. Restoring the vault later does not restore the consumed trigger, permanently disabling automation on that side.

**Description**

setAutoLendVault permits an owner to clear a vault by setting it to address(0), but does not update or disable existing AUTO_LEND position configurations. When an AUTO_LEND trigger fires, _afterSwap pops the trigger before dispatch. _handleAutoLend then calls autoLendDeposit; if the global vault mapping is empty, autoLendDeposit only emits failure events and returns. There is no trigger requeue or rearming path in this failure branch.

**Impact**

Changing or removing the global vault while positions are live permanently removes the fired AUTO_LEND deposit trigger. The position remains configured but will no longer automatically lend when it leaves range; restoring the vault mapping alone does not restore the consumed trigger. Users must manually reconfigure the position.

**Vulnerable code** (read from your files)

`RevertHookConfig.sol` lines 13-25

```solidity
   13  /// @notice Hook configuration setters and validation helpers
   14  abstract contract RevertHookConfig is RevertHookImmediate {
   15      function setAutoLendVault(address token, IERC4626 vault) external payable onlyOwner { //@audit-ok
   16          if (address(vault) != address(0)) {
   17              address expectedAsset = token == address(0) ? address(weth) : token;
   18              if (vault.asset() != expectedAsset) {
   19                  revert InvalidConfig();
   20              }
   21          }
   22          _autoLendVaults[token] = vault;
   23          emit SetAutoLendVault(token, vault);
   24      }
   25
```

`RevertHookExecution.sol` lines 109-129

```solidity
  109      }
  110  
  111      function _handleAutoLend(PoolKey memory poolKey, uint256 tokenId, bool isUpperTrigger) internal { //@audit-ok
  112          // Skip a position whose NFT no longer exists (e.g. burned while lent). ownerOf would revert
  113          // and, called from _afterSwap outside any try/catch, would roll back the swap and re-arm the
  114          // dead node, permanently bricking the pool (H-2). The node has already been popped here.
  115          (address owner, bool exists) = _tryGetOwner(tokenId, false);
  116          if (!exists || _vaults[owner]) {
  117              return;
  118          }
  119  
  120          uint256 shares = _positionStates[tokenId].autoLendShares;
  121          bytes memory data = shares > 0
  122              ? abi.encodeCall(autoLendActions.autoLendWithdraw, (poolKey, tokenId, shares))
  123              : abi.encodeCall(autoLendActions.autoLendDeposit, (poolKey, tokenId, isUpperTrigger));
  124          if (!_tryDelegatecall(address(autoLendActions), data)) {
  125              _emitActionFailed(tokenId, Mode.AUTO_LEND);
  126          }
  127      }
  128  
  129      function _handleAutoRange(PoolKey memory poolKey, uint256 tokenId) internal { //@audit-ok
```

**Exploit steps**

1. Configure an AUTO_LEND position while a valid vault V1 is registered for the relevant token.
2. Ensure the position is armed and has a future deposit trigger.
3. Call setAutoLendVault(token, address(0)), or replace the mapping with a configuration that is unavailable to the existing position.
4. Move the pool price across the position's deposit trigger.
5. The callback pops the trigger, autoLendDeposit finds no vault and returns, and no code re-inserts the trigger; the automation is thereafter inactive until manual reconfiguration.

---

<a id="f11"></a>

### 11. [MEDIUM] Invalid live routes can consume automation triggers and disable actions

- **Location:** `HookRouteController.sol:37-49 and RevertHookExecution.sol:129-148`
- **Found by:** admin_config#1
- **Judge's note:** 1 pass(es): admin_config#1. Condition: The owner changes a live route to an uninitialized or otherwise unusable pool. setRoute does not verify route usability, while trigger handlers consume triggers before delegated execution. A bad route can therefore make automation fail and permanently consume the fired trigger until the user manually reconfigures the position.

**Description**

setRoute validates only token inequality, fee bounds, and tick-spacing bounds. It does not verify that the resulting PoolKey is initialized or usable. A live position's action resolves to the newly configured route, and an uninitialized route causes _validateSwapPoolPrice to revert because getSlot0 returns a zero price. Trigger handlers remove or pop their triggers before dispatch and do not reinsert them when the delegated action fails.

**Impact**

A route update to an uninitialized or otherwise unusable pool causes AUTO_RANGE, AUTO_EXIT, or related trigger actions to fail. Because the trigger was consumed before the failure, the position can lose its automation permanently, even after governance later fixes the route, until the owner manually reconfigures it.

**Vulnerable code** (read from your files)

`HookRouteController.sol` lines 35-51

```solidity
   35      }
   36  
   37      function setRoute(address tokenIn, address tokenOut, uint24 fee, int24 tickSpacing, IHooks hooks) external { //@audit-ok
   38          _checkOwner();
   39          // the PoolManager's own initialize bounds, checked here so a typo fails at configuration
   40          // time rather than as an un-initialized pool on the first routed swap
   41          if (
   42              tokenIn == tokenOut || tickSpacing <= 0 || tickSpacing > TickMath.MAX_TICK_SPACING
   43                  || fee > LPFeeLibrary.MAX_LP_FEE
   44          ) {
   45              revert InvalidConfig();
   46          }
   47  
   48          _routes[tokenIn][tokenOut] = Route({fee: fee, tickSpacing: tickSpacing, hooks: hooks, hasRoute: true});
   49          emit SetRoute(tokenIn, tokenOut, fee, tickSpacing, hooks);
   50      }
   51
```

`RevertHookExecution.sol` lines 127-150

```solidity
  127      }
  128  
  129      function _handleAutoRange(PoolKey memory poolKey, uint256 tokenId) internal { //@audit-ok
  130          // Skip a position whose NFT no longer exists so a dead trigger cannot revert the swap (H-2);
  131          // the fired node was already popped, so it will not be revisited.
  132          (address owner, bool exists) = _tryGetOwner(tokenId, false);
  133          if (!exists) {
  134              return;
  135          }
  136          // @custom:accepted-risk AUDIT-ACCEPTED-HOOK-TRIGGER-CONSUME
  137          // Triggers are consumed before action execution. Failed actions emit recovery
  138          // events rather than automatically re-arming the fired trigger.
  139          _removePositionTriggersWithConfig(tokenId, poolKey, _positionConfigs[tokenId]);
  140  
  141          if (!_executePositionAction(
  142                  owner,
  143                  tokenId,
  144                  abi.encodeCall(this.autoRange, (poolKey, tokenId)),
  145                  abi.encodeCall(positionActions.autoRange, (poolKey, tokenId))
  146              )) {
  147              _emitActionFailed(tokenId, Mode.AUTO_RANGE);
  148          }
  149      }
  150
```

**Exploit steps**

1. Create a live position with an armed AUTO_RANGE or AUTO_EXIT trigger.
2. Call setRoute for the position's token direction using valid fee and tick-spacing values for a pool that has not been initialized.
3. Move the source pool across the position's trigger.
4. The trigger is popped or removed, the route action reaches _validateSwapPoolPrice and reverts on the zero slot-0 price, and the failure is caught by the dispatcher.
5. Observe that the trigger is not requeued; subsequent swaps no longer execute that automation trigger.

---

<a id="f12"></a>

### 12. [MEDIUM] Changing the protocol recipient redirects already-accrued fees

- **Location:** `HookFeeController.sol:setProtocolFeeRecipient; RevertHookAutoLendActions.sol:takeProtocolFees; RevertHookAutoLendActions.sol:_sendLendingProtocolFee; RevertHookSwapActions.sol:_settleSwapDeltas`
- **Found by:** admin_config#2
- **Judge's note:** 1 pass(es): admin_config#2. Condition: The protocol fee recipient is changed while pending LP fees, lending gains, or other unsettled fees exist. Fee settlement reads only the current global recipient, with no recipient snapshot for accrued value. Changing the recipient can therefore redirect historical pending fees from the former recipient to the new one.

**Description**

The recipient is stored only as one global mutable address. No recipient is associated with an LP fee accrual or an auto-lend position. takeProtocolFees, _sendLendingProtocolFee, and _settleSwapDeltas read the current protocolFeeRecipient at settlement time, so fees that were earned or generated under the previous recipient are sent to the newly configured recipient.

**Impact**

A recipient change while positions have uncollected LP fees or unrealized auto-lend gains reallocates historical protocol revenue to the new address. The old recipient cannot claim those fees, while the new recipient receives value generated before it was configured.

**Vulnerable code** (read from your files)

`HookFeeController.sol` lines 104-109

```solidity
  104      function setProtocolFeeRecipient(address newProtocolFeeRecipient) external { //@audit-ok
  105          _checkOwner();
  106          _validateProtocolFeeRecipient(newProtocolFeeRecipient);
  107          _protocolFeeRecipient = newProtocolFeeRecipient;
  108          emit SetProtocolFeeRecipient(newProtocolFeeRecipient);
  109      }
```

`RevertHookAutoLendActions.sol` lines 157-209

```solidity
  157      function takeProtocolFees( //@audit-ok
  158          uint256 tokenId,
  159          PoolKey calldata key,
  160          int256 liquidityDelta,
  161          BalanceDelta delta,
  162          BalanceDelta feeDelta
  163      ) external returns (BalanceDelta newFeeDelta) {
  164          if (address(this) == _selfAddress) {
  165              revert Unauthorized();
  166          }
  167  
  168          (uint256 fee0, uint256 fee1) = _accrueProtocolFee(tokenId, feeDelta);
  169  
  170          PendingProtocolFee storage pending = _pendingProtocolFees[tokenId];
  171          uint256 pending0 = pending.amount0;
  172          uint256 pending1 = pending.amount1;
  173          uint256 owed0 = fee0 + pending0;
  174          uint256 owed1 = fee1 + pending1;
  175          if (owed0 == 0 && owed1 == 0) {
  176              return BalanceDeltaLibrary.ZERO_DELTA;
  177          }
  178  
  179          (uint256 cap0, uint256 cap1) = _protocolFeeCaps(liquidityDelta, delta, feeDelta, owed0, owed1);
  180          uint256 take0 = owed0 > cap0 ? cap0 : owed0;
  181          uint256 take1 = owed1 > cap1 ? cap1 : owed1;
  182          uint256 newPending0 = owed0 - take0;
  183          uint256 newPending1 = owed1 - take1;
  184  
  185          // Never release fees or principal in exchange for an unsecured receivable. Callers can
  186          // prepend INCREASE_LIQUIDITY(0) with adequate max inputs to settle all fees atomically.
  187          if (newPending0 != 0 || newPending1 != 0) revert ProtocolFeesUnsettled();
  188  
  189          if (newPending0 != pending0 || newPending1 != pending1) {
  190              pending.amount0 = SafeCast.toUint128(newPending0);
  191              pending.amount1 = SafeCast.toUint128(newPending1);
  192              emit ProtocolFeeDeferred(tokenId, key.currency0, key.currency1, newPending0, newPending1);
  193          }
  194  
  195          if (take0 == 0 && take1 == 0) {
  196              return BalanceDeltaLibrary.ZERO_DELTA;
  197          }
  198  
  199          address feeRecipient = hookFeeController.protocolFeeRecipient();
  200          if (take0 > 0) {
  201              poolManager.take(key.currency0, feeRecipient, take0);
  202          }
  203          if (take1 > 0) {
  204              poolManager.take(key.currency1, feeRecipient, take1);
  205          }
  206          emit SendProtocolFee(tokenId, key.currency0, key.currency1, take0, take1, feeRecipient);
  207  
  208          newFeeDelta = toBalanceDelta(SafeCast.toInt128(int256(take0)), SafeCast.toInt128(int256(take1)));
  209      }
```

`RevertHookAutoLendActions.sol` lines 479-499

```solidity
  479      function _sendLendingProtocolFee( //@audit-ok
  480          uint256 tokenId,
  481          PoolKey memory poolKey,
  482          Currency lendCurrency,
  483          uint256 protocolFee
  484      ) internal {
  485          if (protocolFee == 0) return;
  486  
  487          address protocolFeeRecipient = hookFeeController.protocolFeeRecipient();
  488          lendCurrency.transfer(protocolFeeRecipient, protocolFee);
  489  
  490          bool isToken0 = poolKey.currency0 == lendCurrency;
  491          emit SendProtocolFee(
  492              tokenId,
  493              poolKey.currency0,
  494              poolKey.currency1,
  495              isToken0 ? protocolFee : 0,
  496              isToken0 ? 0 : protocolFee,
  497              protocolFeeRecipient
  498          );
  499      }
```

`RevertHookSwapActions.sol` lines 206-257

```solidity
  206      function _settleSwapDeltas(PoolKey memory poolKey, BalanceDelta delta, uint256 tokenId, Mode mode) //@audit-ok
  207          internal
  208          returns (BalanceDelta adjustedDelta)
  209      {
  210          int128 delta0 = delta.amount0();
  211          int128 delta1 = delta.amount1();
  212          uint16 feeBps = hookFeeController.swapFeeBps(poolKey.toId(), uint8(mode));
  213          address protocolFeeRecipient = hookFeeController.protocolFeeRecipient();
  214  
  215          uint256 protocolFee0;
  216          uint256 protocolFee1;
  217  
  218          if (delta0 < 0) {
  219              _settleCurrencyDelta(poolKey.currency0, delta0);
  220          } else if (delta0 > 0) {
  221              uint256 amount0 = uint256(int256(delta0));
  222              protocolFee0 = amount0 * feeBps / 10000;
  223              uint256 netAmount0 = amount0 - protocolFee0;
  224              if (netAmount0 > 0) {
  225                  poolManager.take(poolKey.currency0, address(this), netAmount0);
  226              }
  227              if (protocolFee0 > 0) {
  228                  poolManager.take(poolKey.currency0, protocolFeeRecipient, protocolFee0);
  229                  // forge-lint: disable-next-line(unsafe-typecast)
  230                  delta0 = int128(int256(netAmount0));
  231              }
  232          }
  233  
  234          if (delta1 < 0) {
  235              _settleCurrencyDelta(poolKey.currency1, delta1);
  236          } else if (delta1 > 0) {
  237              uint256 amount1 = uint256(int256(delta1));
  238              protocolFee1 = amount1 * feeBps / 10000;
  239              uint256 netAmount1 = amount1 - protocolFee1;
  240              if (netAmount1 > 0) {
  241                  poolManager.take(poolKey.currency1, address(this), netAmount1);
  242              }
  243              if (protocolFee1 > 0) {
  244                  poolManager.take(poolKey.currency1, protocolFeeRecipient, protocolFee1);
  245                  // forge-lint: disable-next-line(unsafe-typecast)
  246                  delta1 = int128(int256(netAmount1));
  247              }
  248          }
  249  
  250          if (protocolFee0 > 0 || protocolFee1 > 0) {
  251              emit SendProtocolFee(
  252                  tokenId, poolKey.currency0, poolKey.currency1, protocolFee0, protocolFee1, protocolFeeRecipient
  253              );
  254          }
  255  
  256          adjustedDelta = toBalanceDelta(delta0, delta1);
  257      }
```

**Exploit steps**

1. Configure protocolFeeRecipient as account A and activate a position.
2. Allow the position to accrue LP fees without collecting them, or allow an auto-lend position to accrue an unrealized gain.
3. Call setProtocolFeeRecipient with account B before the collection or redemption.
4. Collect the LP fees or redeem the auto-lend shares; the fee settlement reads account B and pays B for the entire historical amount.

---

<a id="f13"></a>

### 13. [MEDIUM] Unbounded trigger arrays enable front-run gas griefing and trigger starvation

- **Location:** `TickLinkedList.sol:97-100 and TickLinkedList.sol:254-269; RevertHookTriggers.sol:363-374; RevertHookCallbacks.sol:125-163`
- **Found by:** adversarial#2
- **Judge's note:** 1 pass(es): adversarial#2. Condition: An attacker can create many positions sharing the victim's trigger tick. Per-tick token arrays are unbounded and insertion/removal scans them linearly, while afterSwap processes at most 32 entries per swap. Sufficient registrations can cause configuration gas griefing and materially delay legitimate automation.

**Description**

Trigger registrations at the same tick are stored in an unbounded tokenId array. Every insertion linearly scans the entire active array in _addToTickMapping, and removals likewise linearly scan it in _removeFromTickMapping. There is no per-tick or per-pool registration limit. In addition, afterSwap processes at most _MAX_EXECUTIONS_PER_SWAP (32) token IDs, so all registrations at a fired tick are processed in insertion order across multiple swaps.

**Impact**

An attacker can front-run a user's position configuration by creating many positions with an identical aligned trigger tick, causing the victim's setPositionConfig or trigger update to require an O(N) storage scan and eventually exceed the block gas limit. If the victim's trigger is appended after the attacker's entries, the attacker can also delay the victim's automation for roughly N/32 subsequent swaps while the attacker-controlled entries consume the per-swap execution budget. This can deny or materially delay auto-exit, auto-range, auto-lend, or auto-leverage actions for positions sharing the saturated tick.

**Vulnerable code** (read from your files)

`lib/TickLinkedList.sol` lines 95-102

```solidity
   95       * @return bool True if success, false if tick already exists.
   96       */
   97      function insert(List storage self, int24 _tick, uint256 _tokenId) internal returns (bool) { //@audit-ok
   98          bool added = _addToTickMapping(self.tokenIds[_tick], self.tokenIdStart[_tick], _tokenId);
   99          if (!added) {
  100              return false;
  101          }
  102
```

`lib/TickLinkedList.sol` lines 252-271

```solidity
  252      /// @param tokenId The tokenId to add
  253      /// @return bool True if tokenId was added, false if it was already present
  254      function _addToTickMapping(uint256[] storage tickPositions, uint256 startIndex, uint256 tokenId) //@audit-ok
  255          internal
  256          returns (bool)
  257      {
  258          uint256 length = tickPositions.length;
  259          for (uint256 i = startIndex; i < length;) {
  260              if (tickPositions[i] == tokenId) {
  261                  return false; // Already present
  262              }
  263              unchecked {
  264                  ++i;
  265              }
  266          }
  267          // Add to array
  268          tickPositions.push(tokenId);
  269          return true;
  270      }
  271
```

`RevertHookTriggers.sol` lines 361-376

```solidity
  361  
  362      /// @notice Inserts precomputed trigger ticks into the linked lists
  363      function _insertTriggerTicks(PoolId poolId, uint256 tokenId, int24[4] memory ticks) internal { //@audit-ok
  364          TickLinkedList.List storage lowerList = _lowerTriggerAfterSwap[poolId];
  365          TickLinkedList.List storage upperList = _upperTriggerAfterSwap[poolId];
  366  
  367          if (!upperList.increasing) {
  368              upperList.increasing = true;
  369          }
  370  
  371          if (ticks[0] != type(int24).min) lowerList.insert(ticks[0], tokenId);
  372          if (ticks[1] != type(int24).min) lowerList.insert(ticks[1], tokenId);
  373          if (ticks[2] != type(int24).max) upperList.insert(ticks[2], tokenId);
  374          if (ticks[3] != type(int24).max) upperList.insert(ticks[3], tokenId);
  375      }
  376
```

`RevertHookCallbacks.sol` lines 123-165

```solidity
  123              return (this.afterSwap.selector, 0);
  124          }
  125          uint256 executedActions;
  126          while (executedActions < _MAX_EXECUTIONS_PER_SWAP) {
  127              liveTick = _getTickLower(_getTick(poolId), key.tickSpacing);
  128              if (cursor == liveTick && oppositeCursor == liveTick) {
  129                  break;
  130              }
  131  
  132              // The lower endpoint resumes upper triggers; the higher endpoint resumes lower
  133              // triggers. Drain the current direction first, then any pending return walk.
  134              // An action can rearm between these endpoints before the old walk has caught up.
  135              if (
  136                  cursor == liveTick || (cursor < liveTick && oppositeCursor < cursor)
  137                      || (cursor > liveTick && oppositeCursor > cursor)
  138              ) {
  139                  (cursor, oppositeCursor) = (oppositeCursor, cursor);
  140              }
  141              bool increasing = cursor < liveTick;
  142              int24 tickEnd = liveTick;
  143              // Both bounds apply even when a pending return walk starts beyond the live bucket.
  144              // Keep the oracle window fixed across the action's own swaps and direction changes.
  145              if (_outsideOracleWindow(poolId, lowerOracleBound, upperOracleBound)) {
  146                  break;
  147              }
  148  
  149              TickLinkedList.List storage list =
  150                  increasing ? _upperTriggerAfterSwap[poolId] : _lowerTriggerAfterSwap[poolId];
  151  
  152              (bool exists, int24 tick) = list.searchFirstAfter(cursor);
  153              if (!exists || (increasing ? tick > tickEnd : tick < tickEnd)) {
  154                  cursor = tickEnd;
  155                  if (increasing ? oppositeCursor < tickEnd : oppositeCursor > tickEnd) {
  156                      oppositeCursor = tickEnd;
  157                  }
  158                  continue;
  159              }
  160  
  161              (uint256[] memory tokenIdsAtTick, bool tickDrained) =
  162                  list.popTokenIds(tick, _MAX_EXECUTIONS_PER_SWAP - executedActions);
  163  
  164              uint256 length = tokenIdsAtTick.length;
  165              int24 previousLiveTick = liveTick;
```

**Exploit steps**

1. Choose a configured pool and an aligned future lower or upper trigger tick that is not currently satisfied.
2. Mint many positions across many accounts in that pool, keep each position above the minimum automation value, and configure each with a trigger at the same tick. Each configuration appends a token ID to the same TickLinkedList tokenIds array.
3. Continue until the active array is large enough that the linear _addToTickMapping scan approaches or exceeds the transaction block gas limit.
4. Front-run a victim's setPositionConfig transaction that uses the saturated tick; the trigger insertion or update scans the attacker's entire array and reverts out of gas.
5. Alternatively, configure the victim successfully after the attacker entries, then move the pool across the tick. afterSwap pops only 32 entries per swap, so the attacker entries are dispatched first and the victim's trigger is postponed until enough later swaps process the queue.

---

<a id="f14"></a>

### 14. [MEDIUM] First LP-fee collection permanently bypasses the time-weighted protocol fee

- **Location:** `RevertHookAutoLendActions.sol:_accrueProtocolFee`
- **Found by:** edge_case_boundary#2
- **Judge's note:** 1 pass(es): edge_case_boundary#2. Condition: A position performs its first LP-fee collection after activation. _accrueProtocolFee records and clears active-time state before calculating feeTime, and lastCollect is never initialized on activation. With lastCollect == 0, the first collection returns zero protocol fee and discards the initial active-time accounting.

**Description**

The function sets `state.lastCollect = currentTime` and clears `state.accumulatedActiveTime` before checking whether `lastCollect` is zero. When the first collection occurs, `feeTime` is calculated as zero (`lastCollect == 0 ? 0 : currentTime - lastCollect`), so the function returns `(0, 0)` and permanently discards the active time accumulated since activation. No code path initializes `lastCollect` when a position is activated, so every position's first fee collection skips the configured `lpFeeBps` charge.

**Impact**

The protocol loses its configured share of all LP fees collected by a position during its entire initial active period. The position owner receives or compounds the fees without the intended protocol fee, and the discarded active-time accounting cannot be recovered by later collections.

**Vulnerable code** (read from your files)

`RevertHookAutoLendActions.sol` lines 212-246

```solidity
  212      function _accrueProtocolFee(uint256 tokenId, BalanceDelta feeDelta) internal returns (uint256 fee0, uint256 fee1) { //@audit-ok
  213          PositionState storage state = _positionStates[tokenId];
  214          uint32 accumulatedActiveTime = state.accumulatedActiveTime;
  215          uint32 lastActivated = state.lastActivated;
  216          uint32 currentTime = uint32(block.timestamp);
  217          if (lastActivated > 0) {
  218              accumulatedActiveTime += currentTime - lastActivated;
  219              state.lastActivated = currentTime;
  220          }
  221  
  222          uint32 lastCollect = state.lastCollect;
  223          uint32 feeTime = lastCollect == 0 ? 0 : currentTime - lastCollect;
  224          state.lastCollect = currentTime;
  225          state.accumulatedActiveTime = 0;
  226  
  227          if (feeTime == 0 || accumulatedActiveTime == 0) {
  228              return (0, 0);
  229          }
  230          if (accumulatedActiveTime > feeTime) {
  231              accumulatedActiveTime = feeTime;
  232          }
  233  
  234          uint16 lpFeeBps = hookFeeController.lpFeeBps();
  235          if (lpFeeBps == 0) {
  236              return (0, 0);
  237          }
  238  
  239          // Accrued LP fees are never negative; guard anyway so a hostile delta cannot underflow.
  240          uint256 fees0 = feeDelta.amount0() > 0 ? uint256(int256(feeDelta.amount0())) : 0;
  241          uint256 fees1 = feeDelta.amount1() > 0 ? uint256(int256(feeDelta.amount1())) : 0;
  242          // uint128 * uint32 * uint16 cannot overflow uint256.
  243          uint256 denominator = 10000 * uint256(feeTime);
  244          fee0 = fees0 * accumulatedActiveTime * lpFeeBps / denominator;
  245          fee1 = fees1 * accumulatedActiveTime * lpFeeBps / denominator;
  246      }
```

**Exploit steps**

1. Configure a position with a nonzero automation mode and a nonzero `HookFeeController.lpFeeBps` so `_activatePosition` sets `lastActivated` while `lastCollect` remains zero.
2. Leave the position active while it accrues positive LP fees, without performing any prior fee collection.
3. Call the permissionless `autoCollect` path, or otherwise perform the position's first liquidity operation that invokes `_takeProtocolFees` with a positive `feeDelta`.
4. `_accrueProtocolFee` computes `feeTime = 0` because `lastCollect == 0`, resets `accumulatedActiveTime`, and returns zero protocol fees.
5. Collect or compound the positive LP fees; the protocol receives no fee for the entire period before this first collection, and subsequent collections cannot recover it.

---

<a id="f15"></a>

### 15. [LOW] Initial fee recipient can be set to PoolManager or PositionManager

- **Location:** `HookFeeController.sol:53-62, 181-202 (constructor and _validateProtocolFeeRecipient)`
- **Found by:** access_control#1, admin_config#1, admin_config#2, edge_case_boundary#1
- **Judge's note:** 4 pass(es): access_control#1, admin_config#1, admin_config#2, edge_case_boundary#1. Condition: Deployment initializes the fee controller with the future PoolManager or PositionManager address before the hook has runtime code. The constructor's tolerant getter calls return address(0) for an undeployed hook, so it can accept a system contract that the post-deployment setter would reject. PoolManager-directed fees are lost and PositionManager-directed fees can be permissionlessly swept; this requires a trusted deployment misconfiguration.

**Description**

The constructor validates the PoolManager and PositionManager addresses only by calling getters on the hook. When the controller is deployed before the hook, as explicitly contemplated by the code, the hook has no code and _hookAddressGetter returns address(0), so the constructor accepts a protocolFeeRecipient equal to the real PoolManager or PositionManager. Later setProtocolFeeRecipient rejects these addresses, but the invalid constructor value is never corrected automatically.

**Impact**

Swap and auto-lend protocol fees sent to the PositionManager can be taken by an arbitrary caller through its permissionless SWEEP action. Fees sent to the PoolManager are self-transfers and are destroyed. This violates the invariant that the protocol recipient cannot be either system contract and can permanently lose protocol revenue.

**Vulnerable code** (read from your files)

`HookFeeController.sol` lines 51-64

```solidity
   51      mapping(PoolId swapPoolId => mapping(uint8 mode => PoolOverride poolOverride)) internal _poolOverrides;
   52  
   53      constructor(address hook_, address protocolFeeRecipient_, uint16 lpFeeBps_, uint16 autoLendFeeBps_) //@audit-ok
   54          HookOwnedControllerBase(hook_)
   55      {
   56          _validateGainFeeBps(lpFeeBps_);
   57          _validateGainFeeBps(autoLendFeeBps_);
   58          _validateProtocolFeeRecipient(protocolFeeRecipient_);
   59          _protocolFeeRecipient = protocolFeeRecipient_;
   60          _lpFeeBps = lpFeeBps_;
   61          _autoLendFeeBps = autoLendFeeBps_;
   62      }
   63  
   64      /// @notice Mirrors the hook's time-weighted collection charge without advancing its checkpoints.
```

`HookFeeController.sol` lines 179-204

```solidity
  179      ///      rejections are guaranteed only on setProtocolFeeRecipient, and only for the getters the
  180      ///      hook actually exposes.
  181      function _validateProtocolFeeRecipient(address newProtocolFeeRecipient) internal view { //@audit-ok
  182          if (
  183              newProtocolFeeRecipient == address(0) || newProtocolFeeRecipient == hook
  184                  || newProtocolFeeRecipient == address(this)
  185                  || newProtocolFeeRecipient == _hookAddressGetter(IHookSystemContractGetters.poolManager.selector)
  186                  || newProtocolFeeRecipient == _hookAddressGetter(IHookSystemContractGetters.positionManager.selector)
  187          ) {
  188              revert InvalidConfig();
  189          }
  190      }
  191  
  192      /// @dev Tolerant read of an address-returning, argument-less getter on the hook: address(0)
  193      ///      when the hook has no code, lacks the getter or returns anything else (a recipient of
  194      ///      address(0) is rejected before these comparisons, so 0 can never match).
  195      function _hookAddressGetter(bytes4 selector) internal view returns (address) { //@audit-ok
  196          (bool ok, bytes memory ret) = hook.staticcall(abi.encodeWithSelector(selector));
  197          if (!ok || ret.length != 32) {
  198              return address(0);
  199          }
  200          uint256 word = abi.decode(ret, (uint256));
  201          return word <= type(uint160).max ? address(uint160(word)) : address(0);
  202      }
  203  
  204      function _isSupportedSwapMode(uint8 mode) internal pure returns (bool) { //@audit-ok
```

**Exploit steps**

1. Deploy HookFeeController before RevertHook and pass the PositionManager address, or PoolManager address, as protocolFeeRecipient.
2. Deploy the hook at the expected address; the controller's initial invalid recipient remains stored because there is no post-deployment revalidation.
3. Trigger an automated swap or auto-lend withdrawal that generates a protocol fee.
4. For a PositionManager recipient, call the PositionManager's permissionless SWEEP action and take the fee balance; for a PoolManager recipient, the fee is sent to the manager itself and destroyed.

---

<a id="f16"></a>

### 16. [LOW] Fee-on-transfer pool currencies silently underpay hook recipients

- **Location:** `RevertHookPositionActions.sol:320-336; RevertHookAutoLendActions.sol:479-498; RevertHookActionBase.sol:465-473; RevertHookSwapActions.sol:218-244`
- **Found by:** external_calls#1
- **Judge's note:** 1 pass(es): external_calls#1. Condition: A fee-on-transfer token is used as a pool currency. Several hook payout paths transfer gross amounts and emit gross accounting without checking the recipient's received amount, so transfer taxes silently reduce rewards or protocol receipts. The issue depends on exotic token behavior rather than an ordinary ERC20 flow.

**Description**

The hook uses Currency.transfer or PoolManager.take for rewards, leftovers, lending fees, and swap protocol fees, but does not verify the recipient's actual balance increase or otherwise account for transfer taxes. A fee-on-transfer token can return success while debiting the hook or PoolManager by the gross amount and crediting the recipient with less. For example, _payCollectRewards deducts reward0/reward1 from the amounts returned to the position owner even when the caller receives less than that reward, and _sendLendingProtocolFee emits the gross protocol fee despite the recipient receiving only the post-tax amount.

**Impact**

The fixed 1% auto-collect reward and direct-send protocol fees are not actually delivered in the recorded amounts. Transfer taxes are silently paid from collected fees, position leftovers, or protocol fee flows, and events/accounting overstate what recipients received. A token issuer can capture the difference whenever a fee-on-transfer currency is used as a pool currency.

**Vulnerable code** (read from your files)

`RevertHookPositionActions.sol` lines 318-338

```solidity
  318      // ==================== Internal Helpers ====================
  319  
  320      /// @notice Pays collect rewards to the caller
  321      function _payCollectRewards( //@audit-ok
  322          uint256 tokenId,
  323          Currency currency0,
  324          Currency currency1,
  325          uint256 amount0,
  326          uint256 amount1,
  327          address recipient
  328      ) internal returns (uint256, uint256) {
  329          uint256 reward0 = amount0 * _AUTO_COLLECT_REWARD_BPS / 10000;
  330          uint256 reward1 = amount1 * _AUTO_COLLECT_REWARD_BPS / 10000;
  331  
  332          if (reward0 > 0) currency0.transfer(recipient, reward0);
  333          if (reward1 > 0) currency1.transfer(recipient, reward1);
  334  
  335          emit SendRewards(tokenId, currency0, currency1, reward0, reward1, recipient);
  336          return (amount0 - reward0, amount1 - reward1);
  337      }
  338  }
```

`RevertHookAutoLendActions.sol` lines 477-500

```solidity
  477      }
  478  
  479      function _sendLendingProtocolFee( //@audit-ok
  480          uint256 tokenId,
  481          PoolKey memory poolKey,
  482          Currency lendCurrency,
  483          uint256 protocolFee
  484      ) internal {
  485          if (protocolFee == 0) return;
  486  
  487          address protocolFeeRecipient = hookFeeController.protocolFeeRecipient();
  488          lendCurrency.transfer(protocolFeeRecipient, protocolFee);
  489  
  490          bool isToken0 = poolKey.currency0 == lendCurrency;
  491          emit SendProtocolFee(
  492              tokenId,
  493              poolKey.currency0,
  494              poolKey.currency1,
  495              isToken0 ? protocolFee : 0,
  496              isToken0 ? 0 : protocolFee,
  497              protocolFeeRecipient
  498          );
  499      }
  500
```

`RevertHookActionBase.sol` lines 463-475

```solidity
  463      }
  464  
  465      /// @notice Sends leftover tokens to the recipient
  466      /// @dev Intentionally sweeps the entire remaining balance for each pool token. The hook's
  467      ///      accounting model assumes successful executions leave no residual balances behind.
  468      function _sendLeftoverTokens(uint256 tokenId, Currency currency0, Currency currency1, address recipient) internal { //@audit-ok
  469          uint256 amount0 = _sweepableBalance(currency0);
  470          uint256 amount1 = _sweepableBalance(currency1);
  471          if (amount0 > 0) currency0.transfer(recipient, amount0);
  472          if (amount1 > 0) currency1.transfer(recipient, amount1);
  473          emit SendLeftoverTokens(tokenId, currency0, currency1, amount0, amount1, recipient);
  474      }
  475
```

`RevertHookSwapActions.sol` lines 216-246

```solidity
  216          uint256 protocolFee1;
  217  
  218          if (delta0 < 0) {
  219              _settleCurrencyDelta(poolKey.currency0, delta0);
  220          } else if (delta0 > 0) {
  221              uint256 amount0 = uint256(int256(delta0));
  222              protocolFee0 = amount0 * feeBps / 10000;
  223              uint256 netAmount0 = amount0 - protocolFee0;
  224              if (netAmount0 > 0) {
  225                  poolManager.take(poolKey.currency0, address(this), netAmount0);
  226              }
  227              if (protocolFee0 > 0) {
  228                  poolManager.take(poolKey.currency0, protocolFeeRecipient, protocolFee0);
  229                  // forge-lint: disable-next-line(unsafe-typecast)
  230                  delta0 = int128(int256(netAmount0));
  231              }
  232          }
  233  
  234          if (delta1 < 0) {
  235              _settleCurrencyDelta(poolKey.currency1, delta1);
  236          } else if (delta1 > 0) {
  237              uint256 amount1 = uint256(int256(delta1));
  238              protocolFee1 = amount1 * feeBps / 10000;
  239              uint256 netAmount1 = amount1 - protocolFee1;
  240              if (netAmount1 > 0) {
  241                  poolManager.take(poolKey.currency1, address(this), netAmount1);
  242              }
  243              if (protocolFee1 > 0) {
  244                  poolManager.take(poolKey.currency1, protocolFeeRecipient, protocolFee1);
  245                  // forge-lint: disable-next-line(unsafe-typecast)
  246                  delta1 = int128(int256(netAmount1));
```

**Exploit steps**

1. Deploy or use an ERC20 pool currency whose transfer function returns true but debits the sender by amount plus a transfer tax while crediting the recipient with only amount.
2. Use that token in a pool and configure a position for AUTO_COLLECT, then allow the position to accrue fees.
3. Call autoCollect as a permissionless keeper. _payCollectRewards calls currency.transfer(keeper, reward), but the keeper receives reward minus the token tax while the hook's accounting subtracts the full reward.
4. Alternatively, use the token as an auto-lend or hook-managed swap currency. The protocol-fee transfer succeeds from the hook/PoolManager's perspective, but the configured protocol recipient receives less than the gross fee recorded and emitted.

---

<a id="f17"></a>

### 17. [LOW] Rebasing auction currencies can permanently lock escrowed balances

- **Location:** `HookAuctionController._pullExact and _transferOutExact; HookLeaseController._pullExact and _transferOutExact`
- **Found by:** external_calls#2
- **Judge's note:** 1 pass(es): external_calls#2. Condition: An auction or lease currency is rebasing and decreases between escrow accounting and a claim. Escrow obligations remain nominal while exact-transfer checks use the rebased balance, so claims can revert until the balance recovers and positive or negative rebases can break conservation. This requires an exotic rebasing currency.

**Description**

The controllers record deposits, refunds, protocol fees, and lease balances in nominal token units, while the exact-transfer checks only compare balances immediately before and after each operation. They do not account for rebases occurring between deposit/accrual and claim. A negative rebase can reduce the controller balance below the recorded obligation, causing every later transfer of the recorded amount to revert due to the balance-decrease or insufficient-balance check. The affected mapping is only cleared before the transfer and the revert restores it, so the balance remains permanently unclaimable until the token rebases upward again.

**Impact**

Users can permanently lose access to outbid refunds, lease refunds, and protocol fees, and pending obligations can make the controller insolvent after a negative rebase. Positive rebases also create unaccounted surplus that can be consumed by later obligations, breaking escrow conservation.

**Vulnerable code** (read from your files)

_No snippet could be resolved from the location `HookAuctionController._pullExact and _transferOutExact; HookLeaseController._pullExact and _transferOutExact`._

**Exploit steps**

1. Configure a pool with an ERC20 whose balances can rebase downward; the configuration checks only that the token is an ERC20 pool currency and does not reject rebasing behavior.
2. Place an auction bid, or start a lease, so the controller records a refund/deposit obligation in nominal token units.
3. Trigger a negative rebase that reduces the controller's token balance below the recorded obligation.
4. Call claimRefund, claimProtocolFees, or exitLease/evictLease as appropriate.
5. The transfer of the recorded nominal amount reverts because the controller cannot debit that amount exactly; the recorded obligation remains locked.

---

<a id="f18"></a>

### 18. [LOW] Rebasing ERC4626 share tokens are treated as unowned sweepable balance

- **Location:** `RevertHookActionBase._sweepableBalance (lines 457-462)`
- **Found by:** external_calls#2
- **Judge's note:** 1 pass(es): external_calls#2. Condition: An ERC4626 share token used in the pool can rebase independently of the nominal custody counter. _sweepableBalance subtracts nominally recorded custody from the raw share balance, treating upward rebasing surplus as spendable and making downward-rebased custody potentially unredeemable. The impact depends on exotic rebasing share-token behavior.

**Description**

_sweepableBalance subtracts the nominal `_custodiedShares[shareToken]` counter from the hook's current token balance. The counter is incremented using the shares returned by autoLendDeposit and is not adjusted for rebases or other balance changes in the share token. If an ERC4626 share token rebases upward, the hook's raw balance becomes larger than the nominal custody counter and the surplus is treated as available action balance. Any later action that calls _sendLeftoverTokens, _increaseLiquidity, or another whole-balance helper can transfer that surplus to the unrelated position owner. If the share token rebases downward, the function returns zero even while custody is recorded, preventing withdrawals or leaving shares stranded.

**Impact**

A rebasing ERC4626 share token can cause lending gains belonging to one auto-lend position to be paid to another position or its permissionless action caller. A downward rebase can also permanently block redemption paths because the hook attempts to redeem more shares than it actually holds.

**Vulnerable code** (read from your files)

_No snippet could be resolved from the location `RevertHookActionBase._sweepableBalance (lines 457-462)`._

**Exploit steps**

1. Configure an auto-lend vault whose ERC4626 share token is also a token that can change balances independently of transfers, and configure a pool containing that share token.
2. Have position A deposit assets into the vault; the hook records the returned shares in `_custodiedShares`.
3. Trigger an upward rebase of the share token, increasing the hook's raw share-token balance without increasing `_custodiedShares`.
4. Create or use position B in the same pool and trigger an action such as auto-exit, auto-range, or auto-collect that calls _sendLeftoverTokens.
5. The action computes the rebase surplus as `balanceOfSelf() - _custodiedShares` and transfers it to B's beneficiary, diverting value belonging to position A.

---

<a id="f19"></a>

### 19. [LOW] AUTO_EXIT does not verify that a vault actually repaid the debt

- **Location:** `RevertHookActionBase._repayDebtToVault (lines 546-561); RevertHookPositionActions._autoExitWithDebtRepayment (lines 128-147)`
- **Found by:** external_calls#2
- **Judge's note:** 1 pass(es): external_calls#2. Condition: The lend asset is fee-on-transfer and the vault's repay implementation does not account for the reduced received amount. _repayDebtToVault assumes the requested amount was repaid and AUTO_EXIT does not verify the resulting debt before sending remaining collateral proceeds. Under the stated fee-on-transfer vault condition, collateral can be released while debt remains outstanding; the condition is an exotic token/integration precondition.

**Description**

_repayDebtToVault treats the requested `repaidAmount` as if it were repaid after calling `vault.repay`, but it does not check the vault's post-repayment debt or verify the vault received the requested amount. In _autoExitWithDebtRepayment, the result is never checked at all: after removing liquidity and calling _repayDebtToVault, the function can swap leftovers, call _finishAutoExit, disable the position, and distribute the remaining proceeds. A fee-on-transfer lend asset can debit the hook for the requested amount while the vault receives less, leaving debt outstanding after the collateral has been removed and sent to the beneficiary.

**Impact**

A debt-bearing position can be exited while its vault debt remains partially unpaid, transferring collateral proceeds to the beneficiary and leaving the vault/lenders undercollateralized. The configured-vault validation accepts fee-on-transfer pool assets because it checks only address compatibility.

**Vulnerable code** (read from your files)

_No snippet could be resolved from the location `RevertHookActionBase._repayDebtToVault (lines 546-561); RevertHookPositionActions._autoExitWithDebtRepayment (lines 128-147)`._

**Exploit steps**

1. Use a registered vault whose asset is a fee-on-transfer ERC20 that is also one of the position's pool currencies, and whose repay path credits the amount actually received.
2. Open a debt-bearing position and configure AUTO_EXIT.
3. Allow the position to reach its exit trigger, or otherwise invoke the authorized auto-exit path.
4. The hook removes all liquidity, approves the current debt amount, and calls vault.repay.
5. The token's transfer fee causes the vault to receive less than the approved/requested debt amount.
6. Because _autoExitWithDebtRepayment does not read loanInfo after repayment, it proceeds to finish the exit, disable automation, and send the remaining proceeds to the beneficiary while the vault still has outstanding debt.

---

<a id="f20"></a>

### 20. [LOW] Auction and lease pools accept protocol recipients with no claim path

- **Location:** `HookAuctionController.sol:configurePool (lines 417-426); HookLeaseController.sol:configurePool (lines 527-537)`
- **Found by:** admin_config#2
- **Judge's note:** 1 pass(es): admin_config#2. Condition: A trusted owner configures an auction or lease pool with a contract recipient that cannot call claimProtocolFees. Protocol fees are credited under the exact recipient address, but claims require msg.sender to equal that address and there is no rescue or delegation path. Such fees become inaccessible after this trusted configuration mistake.

**Description**

Both pool configuration functions reject zero, the hook, the controller, and the PoolManager, but do not require protocolFeeRecipient to be an externally callable account or reject other protocol contracts. Protocol fees are credited to protocolFeesAccrued[currency][protocolFeeRecipient], and claimProtocolFees can only be called by that exact recipient. A contract such as HookRouteController has no function that invokes claimProtocolFees on behalf of itself.

**Impact**

If governance configures a non-claimable contract as recipient, every subsequently accrued auction or rent protocol fee is permanently locked. Reconfiguring the pool does not migrate the old protocolFeesAccrued entry, and there is no rescue function for it.

**Vulnerable code** (read from your files)

`HookAuctionController.sol` lines 399-457

```solidity
  399      function configurePool(PoolKey calldata key, PoolAuctionConfig memory config) external { //@audit-ok
  400          _checkOwner();
  401  
  402          PoolId poolId = key.toId();
  403          if (address(key.hooks) != hook || key.fee != LPFeeLibrary.DYNAMIC_FEE_FLAG) {
  404              revert InvalidConfig();
  405          }
  406          (uint160 sqrtPriceX96,,,) = StateLibrary.getSlot0(poolManager, poolId);
  407          if (sqrtPriceX96 == 0) {
  408              revert InvalidConfig();
  409          }
  410          if (
  411              config.auctionCurrency.isAddressZero()
  412                  || (!(config.auctionCurrency == key.currency0) && !(config.auctionCurrency == key.currency1))
  413          ) {
  414              revert InvalidConfig();
  415          }
  416          if (
  417              config.normalLpFee > LPFeeLibrary.MAX_LP_FEE || config.feeDiscountPpm > PPM
  418                  || config.protocolFeeBps > MAX_PROTOCOL_FEE_BPS || config.protocolFeeRecipient == address(0)
  419                  // fees credit protocolFeesAccrued[currency][recipient] and are pulled by the recipient
  420                  // via claimProtocolFees; the controller can never call that as itself, so crediting
  421                  // its own address would strand every protocol fee of the pool. The same holds for
  422                  // the other immutables of this system, hook and PoolManager; any other recipient is
  423                  // the owner's responsibility (a contract must be able to call claimProtocolFees)
  424                  || config.protocolFeeRecipient == address(this) || config.protocolFeeRecipient == hook
  425                  || config.protocolFeeRecipient == address(poolManager)
  426          ) {
  427              revert InvalidConfig();
  428          }
  429          if (
  430              config.epochLengthSeconds < MIN_EPOCH_SECONDS || config.epochLengthSeconds > MAX_EPOCH_SECONDS
  431                  || config.minDripSeconds == 0 || config.minDripSeconds > config.epochLengthSeconds
  432                  || config.minBidBumpPpm == 0 || config.minBidBumpPpm > PPM || config.openingBidReserve == 0
  433          ) {
  434              // a zero reserve or zero bump would let a 1-wei bid win, so both have a positive floor
  435              // (uint96 type-bounds the reserve far below MAX_BID_AMOUNT, so it is always meetable)
  436              revert InvalidConfig();
  437          }
  438          if (config.epochStartTime == 0) {
  439              config.epochStartTime = uint64(block.timestamp);
  440          }
  441          if (config.epochStartTime < block.timestamp) {
  442              revert InvalidConfig();
  443          }
  444  
  445          PoolAuctionState storage state = _poolStates[poolId];
  446          if (state.active.bid != 0 || state.next.bid != 0 || state.pendingDonation != 0) {
  447              revert PoolStateNotClean();
  448          }
  449          delete _poolStates[poolId];
  450  
  451          _poolConfigs[poolId] = config;
  452  
  453          // mirror the baseline fee into the pool's stored dynamic fee so all non-winner swaps use it
  454          IRevertHookDynamicFee(hook).updateDynamicLPFee(key, config.normalLpFee);
  455  
  456          emit PoolAuctionConfigured(poolId, config);
  457      }
```

`HookLeaseController.sol` lines 510-569

```solidity
  510      function configurePool(PoolKey calldata key, PoolLeaseConfig memory config) external { //@audit-ok
  511          _checkOwner();
  512  
  513          PoolId poolId = key.toId();
  514          if (address(key.hooks) != hook || key.fee != LPFeeLibrary.DYNAMIC_FEE_FLAG) {
  515              revert InvalidConfig();
  516          }
  517          (uint160 sqrtPriceX96,,,) = StateLibrary.getSlot0(poolManager, poolId);
  518          if (sqrtPriceX96 == 0) {
  519              revert InvalidConfig();
  520          }
  521          if (
  522              config.auctionCurrency.isAddressZero()
  523                  || (!(config.auctionCurrency == key.currency0) && !(config.auctionCurrency == key.currency1))
  524          ) {
  525              revert InvalidConfig();
  526          }
  527          if (
  528              config.normalLpFee > LPFeeLibrary.MAX_LP_FEE || config.feeDiscountPpm > PPM
  529                  || config.protocolFeeBps > MAX_PROTOCOL_FEE_BPS || config.protocolFeeRecipient == address(0)
  530                  // fees credit protocolFeesAccrued[currency][recipient] and are pulled by the recipient
  531                  // via claimProtocolFees; the controller can never call that as itself, so crediting
  532                  // its own address would strand every protocol fee of the pool. The same holds for
  533                  // the other immutables of this system, hook and PoolManager; any other recipient is
  534                  // the owner's responsibility (a contract must be able to call claimProtocolFees)
  535                  || config.protocolFeeRecipient == address(this) || config.protocolFeeRecipient == hook
  536                  || config.protocolFeeRecipient == address(poolManager)
  537          ) {
  538              revert InvalidConfig();
  539          }
  540          if (
  541              config.minDripSeconds == 0 || config.dripHorizonSeconds < config.minDripSeconds
  542                  || config.dripHorizonSeconds > MAX_DRIP_HORIZON_SECONDS || config.minBuyoutBumpPpm == 0
  543                  || config.minBuyoutBumpPpm > PPM || config.minRentDepositSeconds == 0
  544                  || config.minRentDepositSeconds > MAX_PREPAID_RUNWAY_SECONDS || config.taxRatePerSecondX64 == 0
  545          ) {
  546              revert InvalidConfig();
  547          }
  548          // The mandatory rent deposit must be escrowable at EVERY installable price (rps is
  549          // monotonic in price, so checking the cap covers all): otherwise an incumbent could
  550          // raise their price to one whose buyout deposit exceeds MAX_ESCROW_AMOUNT, making the
  551          // slot un-buyoutable. Economically this bounds the mandatory prepay to at most ~100%
  552          // of the self-assessed price - any config demanding more is nonsensical anyway.
  553          if (
  554              FullMath.mulDivRoundingUp(MAX_ESCROW_AMOUNT, config.taxRatePerSecondX64, Q64) * config.minRentDepositSeconds
  555                  > MAX_ESCROW_AMOUNT
  556          ) {
  557              revert InvalidConfig();
  558          }
  559          if (config.startTime == 0) {
  560              config.startTime = uint64(block.timestamp);
  561          }
  562          if (config.startTime < block.timestamp) {
  563              revert InvalidConfig();
  564          }
  565  
  566          PoolLeaseState storage state = _poolStates[poolId];
  567          if (state.lessee != address(0) || state.pendingDonation != 0) {
  568              revert PoolStateNotClean();
  569          }
       ...
```

**Exploit steps**

1. Deploy or identify a contract such as HookRouteController, which has no function capable of calling claimProtocolFees on itself.
2. Configure an auction or lease pool with that contract as protocolFeeRecipient; the validation accepts it.
3. Generate protocol fees by materializing an auction bid or accruing lease rent.
4. The controller credits protocolFeesAccrued[currency][routeController]. An externally owned account cannot claim it because msg.sender is different, and the route controller has no call path to invoke claimProtocolFees.
5. Reconfigure or wind down the pool if desired; the old mapping entry remains stranded permanently.

---

<a id="f21"></a>

### 21. [LOW] Winner views ignore the live executor denylist

- **Location:** `HookAuctionController.sol:622-647; HookLeaseController.sol:782-793`
- **Found by:** temporal_staleness#1
- **Judge's note:** 1 pass(es): temporal_staleness#1. Condition: An executor is placed on the live denylist while consumers rely on getActiveWinner or getActiveLessee. The views continue returning the discounted fee without checking executorDenied, although beforeSwap withholds it. This creates stale off-chain and integrator-facing information but does not directly transfer funds.

**Description**

Both rollover-aware winner views return the configured discounted fee without checking executorDenied. getActiveWinner returns the active bidder, executor, bid, and discounted fee whenever auction.bid != 0, while getActiveLessee returns the lessee and discounted fee whenever the lease is solvent. However, beforeSwap re-reads executorDenied and withholds the fee override from a denied executor. The views therefore claim that a denied executor receives the discount even though the execution path has already revoked it.

**Impact**

Integrators, keepers, and users relying on these views can route swaps through an executor believing the discounted fee is active, while the hook charges the normal LP fee. Monitoring and accounting systems can also incorrectly report the active winner/lessee and expected fee after governance denial.

**Vulnerable code** (read from your files)

`HookAuctionController.sol` lines 620-649

```solidity
  620      ///         NOW, matching what beforeSwap would apply after its sync. Use this (not the raw
  621      ///         getEpochAuction) to identify the current winner across untouched epoch boundaries.
  622      function getActiveWinner(PoolId poolId) //@audit-ok
  623          external
  624          view
  625          returns (address bidder, address executor, uint256 bid, uint24 lpFee)
  626      {
  627          PoolAuctionConfig storage config = _poolConfigs[poolId];
  628          if (!_isRunning(config)) {
  629              return (address(0), address(0), 0, 0);
  630          }
  631          PoolAuctionState storage state = _poolStates[poolId];
  632          EpochAuction storage auction = state.active;
  633          if (_rolloverPending(config, state)) {
  634              if (_currentEpoch(config) == state.activeEpoch + 1) {
  635                  // a single-epoch advance promotes the queued bid to active
  636                  auction = state.next;
  637              } else {
  638                  // multi-epoch skip: the queued bid's epoch already ended (it is consumed to the
  639                  // LPs' pending bucket at the next sync), nobody is the winner now
  640                  return (address(0), address(0), 0, 0);
  641              }
  642          }
  643          if (auction.bid == 0) {
  644              return (address(0), address(0), 0, 0);
  645          }
  646          return (auction.bidder, auction.executor, auction.bid, _winnerLpFee(config));
  647      }
  648  
  649      /// @notice Returns the raw stored auction slot of the currently active or the next epoch.
```

`HookLeaseController.sol` lines 780-795

```solidity
  780      /// @notice The lessee whose executor receives the fee discount RIGHT NOW (rent-solvency
  781      ///         aware), matching what beforeSwap applies.
  782      function getActiveLessee(PoolId poolId) //@audit-ok
  783          external
  784          view
  785          returns (address lessee, address executor, uint256 price, uint24 lpFee)
  786      {
  787          PoolLeaseConfig storage config = _poolConfigs[poolId];
  788          PoolLeaseState storage state = _poolStates[poolId];
  789          if (!_isRunning(config) || state.executor == address(0) || block.timestamp >= state.paidThrough) {
  790              return (address(0), address(0), 0, 0);
  791          }
  792          return (state.lessee, state.executor, state.price, _discountedLpFee(config));
  793      }
  794  
  795      /// @notice Minimum accepted buyout price for a pool's active lease.
```

**Exploit steps**

1. Configure a pool and install an admitted executor as the auction winner or active lease executor.
2. Have the hook owner call setExecutorDenied(executor, true).
3. Call getActiveWinner for the auction pool or getActiveLessee for the lease pool; the view still returns the executor and discounted lpFee.
4. Submit a swap through that executor based on the returned view.
5. beforeSwap checks executorDenied and returns no fee override, so the swap pays the normal pool fee despite the view reporting the discount.

---
