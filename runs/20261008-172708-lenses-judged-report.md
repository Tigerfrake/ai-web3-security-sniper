# Audit report: v4lend

_2026-10-08 · pipeline `lenses-judged` · model `openai/gpt-5.6-luna`_

> These findings and proofs of concept were written by a model. Nothing in this report has been compiled, run or reviewed by a person. Confirm every finding against the code before relying on it, and run every PoC before trusting it.

**Scope:** `/home/tigefrake/Documents/Web3/Contests/Cantina/v4lend/src`
**Findings:** 33 (1 high, 17 medium, 15 low)

## Summary

| # | Severity | Title | Location | PoC |
|---|---|---|---|---|
| 1 | high | [Permissionless PoolManager unlock can force immediate automation without a satisfied trigger](#f1) | `hook/RevertHookExecution.sol:216-241; hook/RevertHookImmediate.sol:117` | - |
| 2 | medium | [Standalone AutoExit cannot repay WETH debt from native-ETH pool proceeds](#f2) | `automators/AutoExit.sol:175-189` | - |
| 3 | medium | [Remint migration loses active-time and fee-collection checkpoints](#f3) | `hook/RevertHookMigrationActions.sol:_migratePositionState; hook/Revert` | - |
| 4 | medium | [Direct flash-callback invocation bypasses the flash-loan and borrower checks](#f4) | `vault/liquidation/FlashloanLiquidator.sol:96-149` | - |
| 5 | medium | [Repayment rounds debt shares down while charging the full asset amount](#f5) | `vault/V4Vault.sol:1254-1260` | - |
| 6 | medium | [Chainlink normalization divides away precision before decimal scaling](#f6) | `oracle/V4Oracle.sol:773-780` | - |
| 7 | medium | [Percentage fees are rounded down independently on every collection](#f7) | `hook/RevertHookAutoLendActions.sol:463-475; hook/HookFeeController.sol` | - |
| 8 | medium | [First LP-fee collection permanently skips the time-weighted protocol fee](#f8) | `hook/RevertHookAutoLendActions.sol:211-245; hook/HookFeeController.sol` | - |
| 9 | medium | [Per-second interest-rate truncation can make borrowing and lending interest permanently zero](#f9) | `vault/InterestRateModel.sol:56-84` | - |
| 10 | medium | [Liquidity planner divides fixed-point price factors before multiplying by liquidity](#f10) | `shared/math/LiquidityCalculator.sol:1000-1015 and 1075-1099` | - |
| 11 | medium | [Hook fee policy changes retroactively reprice already-accrued yield](#f11) | `hook/HookFeeController.sol:setLpFeeBps, setAutoLendFeeBps, quoteProtoc` | - |
| 12 | medium | [Interest-rate changes are applied retroactively to all unaccrued debt and lender balances](#f12) | `vault/InterestRateModel.sol:setValues and vault/V4Vault.sol:_calculate` | - |
| 13 | medium | [Admin executor denial revokes paid auction or lease rights without compensation](#f13) | `hook/HookAuctionController.sol:setExecutorDenied() and HookLeaseContro` | - |
| 14 | medium | [Collateral-factor reductions apply retroactively and can force-liquidate existing loans](#f14) | `vault/V4Vault.sol:setTokenConfig and _checkLoanIsHealthy` | - |
| 15 | medium | [Borrowers can self-liquidate through an intermediary and capture the liquidation subsidy](#f15) | `vault/V4Vault.sol:917-924 and vault/V4Vault.sol:1445-1490` | - |
| 16 | medium | [Removing one partially popped trigger deletes other positions' triggers](#f16) | `hook/lib/TickLinkedList.sol:278-293` | - |
| 17 | medium | [Trigger linked lists have unbounded gas growth](#f17) | `hook/lib/TickLinkedList.sol:38-65, 97-149, 254-297; hook/RevertHookTri` | - |
| 18 | medium | [AutoRange mints using a stale pool price after its rebalance swap](#f18) | `automators/AutoRange.sol:_executeRangeChange and _mintNewPosition` | - |
| 19 | low | [Vault assumes fee-on-transfer assets transfer the requested amount](#f19) | `vault/V4Vault.sol:1166-1203, 1247-1289, 908-968` | - |
| 20 | low | [Vault has no protection against rebasing lending assets](#f20) | `vault/V4Vault.sol:1319-1328, 400-430, 1213-1244` | - |
| 21 | low | [Hook auto-lend custody accounting is incompatible with rebasing ERC4626 share tokens](#f21) | `hook/RevertHookActionBase.sol:452-462 and hook/RevertHookAutoLendActio` | - |
| 22 | low | [Fee-on-transfer collateral can overcredit LiquidationEscrow and consume other beneficiaries' funds](#f22) | `vault/V4Vault.sol:1389-1398` | - |
| 23 | low | [Oracle zero tolerances can freeze valuation, repayment, and liquidation](#f23) | `oracle/V4Oracle.sol:setMaxPoolPriceDifference() and setTokenConfig()` | - |
| 24 | low | [Removing a live hook fee quoter bricks valuation of all positions using that hook](#f24) | `oracle/V4Oracle.sol:setHookFeeQuoter and _feeObligation` | - |
| 25 | low | [Removing a hook from the vault allowlist can orphan its automation during remint](#f25) | `vault/V4Vault.sol:setHookAllowList and _migrateHookState` | - |
| 26 | low | [Fee recipients can be configured to contracts with no recovery path](#f26) | `hook/HookFeeController.sol:setProtocolFeeRecipient(), HookAuctionContr` | - |
| 27 | low | [Vault registries are append-only and accept arbitrary non-vault addresses](#f27) | `hook/RevertHookBase.sol:setVault() and vault/transformers/Transformer.` | - |
| 28 | low | [An unbounded recovery period can disable borrowing for years](#f28) | `oracle/V4Oracle.sol:setRecoveryPeriod` | - |
| 29 | low | [Liquidation eligibility and collateral sizing use different oracle snapshots](#f29) | `vault/V4Vault.sol:liquidate and _sendPositionValue` | - |
| 30 | low | [Q96 price conversion floors valid extreme ratios to zero](#f30) | `oracle/V4Oracle.sol:_getReferenceTokenPriceX96/getPoolSqrtPriceX96 at ` | - |
| 31 | low | [Interest-rate parameters can be permanently floored to zero](#f31) | `vault/InterestRateModel.sol:setValues at lines 97-115` | - |
| 32 | low | [Auto-lend exact trigger boundaries are treated inconsistently](#f32) | `automators/AutoLend.sol:_validateDepositTrigger at lines 471-480 and _` | - |
| 33 | low | [Oracle accepts the invalid MAX_SQRT_PRICE sentinel](#f33) | `oracle/V4Oracle.sol:363-379` | - |

## Findings

<a id="f1"></a>

### 1. [HIGH] Permissionless PoolManager unlock can force immediate automation without a satisfied trigger

- **Location:** `hook/RevertHookExecution.sol:216-241; hook/RevertHookImmediate.sol:117-142`
- **Found by:** access_control#2
- **Judge's note:** 1 pass(es): access_control#2. Condition: Another user's position has an active immediate or trigger-based automation configuration. PoolManager.unlock is permissionless while the callback authenticates only PoolManager. An attacker can provide arbitrary token, direction, and tick data, consume no valid trigger, and dispatch range, lend, leverage, or exit actions for another position.

**Description**

RevertHook.unlockCallback authenticates only that msg.sender is the PoolManager. Because PoolManager.unlock is permissionless, this does not prove that the hook itself initiated the unlock or identify the original caller. An attacker can supply IMMEDIATE_ACTION data containing any tokenId, trigger direction, and tick. _executeImmediateActionUnlocked consumes the supplied trigger using list.remove() without checking that the supplied tick exists, equals a currently satisfied trigger, or matches the live pool tick, then dispatches the action. AUTO_RANGE and AUTO_LEND are dispatched without any additional eligibility check; AUTO_EXIT only checks that the attacker-supplied tick equals the configured exit tick, not that the live tick has reached it. The downstream sidecars explicitly treat PoolManager as authorized in RevertHookActionBase._requireAuthorization, so the forged PoolManager context passes authorization.

**Impact**

Any attacker can prematurely execute configured range changes, auto-lend actions, or exits for another user's position. In particular, an auto-exit configured to swap on the trigger can be forced at an arbitrary price, causing an unauthorized conversion and potentially material user loss; a range change can also consume the configured automation and remint the position before its intended trigger.

**Vulnerable code** (read from your files)

`hook/RevertHookExecution.sol` lines 214-243

```solidity
  214      }
  215  
  216      function unlockCallback(bytes calldata data) external returns (bytes memory) {
  217          if (msg.sender != address(poolManager)) {
  218              revert Unauthorized();
  219          }
  220  
  221          uint256 rawAction;
  222          assembly ("memory-safe") {
  223              rawAction := calldataload(data.offset)
  224          }
  225  
  226          if (rawAction > uint8(UnlockAction.IMMEDIATE_AUTO_LEVERAGE)) {
  227              revert InvalidConfig();
  228          }
  229  
  230          if (rawAction == uint8(UnlockAction.AUTO_COLLECT)) {
  231              (, uint256 tokenId, address caller) = abi.decode(data, (UnlockAction, uint256, address));
  232              _executeAutoCollect(tokenId, caller);
  233          } else if (rawAction == uint8(UnlockAction.IMMEDIATE_AUTO_LEVERAGE)) {
  234              (, uint256 tokenId, bool isUpperTrigger) = abi.decode(data, (UnlockAction, uint256, bool));
  235              _executeImmediateAutoLeverageUnlocked(tokenId, isUpperTrigger);
  236          } else {
  237              (, uint256 tokenId, bool isUpperTrigger, int24 tick) =
  238                  abi.decode(data, (UnlockAction, uint256, bool, int24));
  239              _executeImmediateActionUnlocked(tokenId, isUpperTrigger, tick);
  240          }
  241          return bytes("");
  242      }
  243
```

`hook/RevertHookImmediate.sol` lines 115-144

```solidity
  115      }
  116  
  117      function _executeImmediateActionUnlocked(uint256 tokenId, bool isUpperTrigger, int24 tick) internal {
  118          (PoolKey memory poolKey,) = positionManager.getPoolAndPositionInfo(tokenId);
  119          PositionConfig storage config = _positionConfigs[tokenId];
  120          PoolId poolId = poolKey.toId();
  121          _consumeImmediateTrigger(tokenId, poolId, isUpperTrigger, tick);
  122          _dispatchAutomationAction(
  123              poolKey,
  124              tokenId,
  125              config.modeFlags,
  126              isUpperTrigger,
  127              tick,
  128              config.autoExitIsRelative,
  129              config.autoExitTickLower,
  130              config.autoExitTickUpper
  131          );
  132      }
  133  
  134      function _executeImmediateAutoLeverageUnlocked(uint256 tokenId, bool isUpperTrigger) internal {
  135          (PoolKey memory poolKey,) = positionManager.getPoolAndPositionInfo(tokenId);
  136          _handleAutoLeverage(poolKey, tokenId, isUpperTrigger);
  137      }
  138  
  139      function _consumeImmediateTrigger(uint256 tokenId, PoolId poolId, bool isUpperTrigger, int24 tick) internal {
  140          TickLinkedList.List storage list = isUpperTrigger ? _upperTriggerAfterSwap[poolId] : _lowerTriggerAfterSwap[poolId];
  141          list.remove(tick, tokenId);
  142      }
  143  
  144      /// @dev Whether a vault-owned AUTO_LEVERAGE position is off its target ratio at configuration
```

**Exploit steps**

1. A victim configures a position in RevertHook with AUTO_RANGE, AUTO_LEND, or AUTO_EXIT enabled and leaves the corresponding automation active.
2. The attacker calls the Uniswap V4 PoolManager.unlock() directly with data encoded as (UnlockAction.IMMEDIATE_ACTION, victimTokenId, direction, arbitraryTick). For AUTO_RANGE or AUTO_LEND, no valid trigger tick is required. For AUTO_EXIT, use the configured exit tick as arbitraryTick even though the pool's live tick has not reached it.
3. The PoolManager calls RevertHook.unlockCallback(), which accepts the call solely because msg.sender is the PoolManager.
4. RevertHook calls _executeImmediateActionUnlocked(), ignores the return value of _consumeImmediateTrigger(), and dispatches the configured action.
5. The action sidecar observes msg.sender == poolManager and passes _requireAuthorization(), then removes liquidity, swaps, lends, or remints the victim's position according to the stored configuration.

---

<a id="f2"></a>

### 2. [MEDIUM] Standalone AutoExit cannot repay WETH debt from native-ETH pool proceeds

- **Location:** `automators/AutoExit.sol:175-189`
- **Found by:** accounting#1, adversarial#1
- **Judge's note:** 2 pass(es): accounting#1, adversarial#1. Condition: A vault lending WETH is used with a native-ETH pool and the position has debt. Standalone AutoExit compares the vault asset directly with the pool currencies and does not apply the native ETH/WETH alias. Such exits revert with InvalidConfig instead of repaying debt and exiting.

**Description**

For vault-owned exits, `state.lendToken` is set directly to `Currency.wrap(vault.asset())`. The code only accepts the lend token when it exactly equals `token0` or `token1`. It does not apply the native-ETH/WETH alias used elsewhere in the system, so a vault lending WETH against a pool whose currency0 is native ETH is treated as an incompatible asset and the exit is skipped whenever debt is outstanding.

**Impact**

A valid debt-bearing native-ETH position backed by a WETH vault cannot be automatically exited through standalone `AutoExit`. At the configured trigger, the operator transaction reverts with `InvalidConfig`, leaving the position and debt in place and defeating the configured stop-loss or limit-order automation until the owner manually intervenes.

**Vulnerable code** (read from your files)

`automators/AutoExit.sol` lines 173-191

```solidity
  173          state.amount1 = _netBalanceAfterReserved(token1, state.protocolFee1);
  174  
  175          // Resolve owner; for vault positions, settle the debt before the exit swap
  176          if (isVaultCall) {
  177              IVault vault = IVault(msg.sender);
  178              state.owner = vault.ownerOf(params.tokenId);
  179              state.lendToken = Currency.wrap(vault.asset());
  180  
  181              // The vault asset must be one of the pool tokens only when there is debt to repay: a
  182              // zero-debt loan in any accepted collateral pair exits with its tokens sent to the owner.
  183              if (!(state.lendToken == token0) && !(state.lendToken == token1)) {
  184                  (uint256 debt,,,,) = vault.loanInfo(params.tokenId);
  185                  if (debt > 0) {
  186                      revert InvalidConfig();
  187                  }
  188              } else {
  189                  _settleVaultDebt(params, config, vault, token0, token1, state);
  190              }
  191          } else {
```

**Exploit steps**

1. Configure a V4 vault whose ERC20 asset is WETH.
2. Deposit a native-ETH/token1 Uniswap V4 position into that vault and borrow against it.
3. Configure the position in standalone `AutoExit` with an active trigger and obtain the required vault transformation approval.
4. Move the pool to the configured exit tick and call `executeWithVault`.
5. At lines 177-184, `state.lendToken` is WETH while the pool currency is native ETH, so neither equality check passes.
6. Because the loan has debt, `AutoExit` reverts with `InvalidConfig` before debt repayment or proceeds distribution, and repeated operator attempts continue to fail.

---

<a id="f3"></a>

### 3. [MEDIUM] Remint migration loses active-time and fee-collection checkpoints

- **Location:** `hook/RevertHookMigrationActions.sol:_migratePositionState; hook/RevertHookActionBase.sol:_copyPositionConfig`
- **Found by:** lifecycle#1, lifecycle#2
- **Judge's note:** 2 pass(es): lifecycle#1, lifecycle#2. Condition: A position with active-time or fee-collection history is reminted. Remint migration copies configuration, swap protection, and pending fees but not lastCollect, accumulatedActiveTime, or the active checkpoint. The replacement therefore starts a fresh accounting interval and can also retain stale target checkpoints.

**Description**

Both remint paths migrate configuration, swap protection, and pending protocol fees, but never migrate the source PositionState fields `lastCollect`, `accumulatedActiveTime`, or `lastActivated`. The old position is deactivated, while the replacement is activated with a fresh state. Consequently, HookFeeController.quoteProtocolFees() sees `lastCollect == 0` and/or no accumulated active time on the replacement and does not charge the time-weighted protocol fee for the first collection interval after the remint. The direct tagged-mint path also only checks that the replacement has zero liquidity, zero config, and zero swap protection; it does not verify that the replacement PositionState is unused, so an existing zero-liquidity NFT can contribute stale checkpoints to the migrated lifecycle.

**Impact**

Protocol fee revenue from the old position's active lifecycle is silently lost after a vault remint, auto-range remint, or tagged direct remint. If an existing empty NFT is used as the target, stale checkpoint data can instead cause fees to be calculated using activity from an unrelated prior lifecycle.

**Vulnerable code** (read from your files)

`hook/RevertHookMigrationActions.sol` lines 260-319

```solidity
  260      function _migratePositionState(uint256 oldTokenId, uint256 newTokenId, bool requireOldDrained) internal {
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

`hook/RevertHookActionBase.sol` lines 135-147

```solidity
  135      function _copyPositionConfig(uint256 newTokenId, PositionConfig storage oldConfig) internal {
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

1. Configure hook automation on a position and allow it to remain active until `lastCollect` and active-time accounting are nonzero; perform at least one fee collection so `PositionState.lastCollect` is set.
2. Use an authorized vault transform, AutoRange remint, or tagged V4Utils/automator remint to replace the old NFT with a new NFT in the same hook and currency pair.
3. During migration, observe that `_migratePositionState` or `_copyPositionConfig` copies configuration but does not copy `lastCollect`, `accumulatedActiveTime`, or `lastActivated`.
4. Accrue fees on the replacement and perform its first collection. HookFeeController.quoteProtocolFees() reads the replacement's zero `lastCollect`/fresh active checkpoint and charges no time-weighted fee for the preceding lifecycle interval.

---

<a id="f4"></a>

### 4. [MEDIUM] Direct flash-callback invocation bypasses the flash-loan and borrower checks

- **Location:** `vault/liquidation/FlashloanLiquidator.sol:96-149`
- **Found by:** access_control#2, external_calls#2, edge_case_boundary#2
- **Judge's note:** 3 pass(es): access_control#2, external_calls#2, edge_case_boundary#2. Condition: The helper is called directly or through an unrelated flash pool, with either a zero-cost eligible liquidation or balances available to the helper. uniswapV3FlashCallback does not verify the flash-loan pool, an active liquidation, or callback provenance. Caller-controlled data can therefore invoke vault liquidation through the helper, bypass the helper's borrower check, and sweep helper balances or liquidation proceeds.

**Description**

uniswapV3FlashCallback accepts any caller and never verifies that msg.sender is the configured flashLoanPool or that a flash loan was initiated by liquidate(). The callback decodes caller-supplied data and directly invokes vault.liquidate(), using this helper as both the liquidator and collateral recipient. In the zero-cost liquidation branch, V4Vault permits liquidation without receiving any asset because liquidatorCost can be zero when fullValue <= debt * MAX_LIQUIDATION_PENALTY. The callback then forwards all received collateral to data.liquidator. This bypasses FlashloanLiquidator.liquidate()'s borrower check and the requirement that the liquidation be funded by a flash loan.

**Impact**

A loan owner can directly invoke the callback for an eligible zero-cost liquidation, have the vault erase the debt while paying the collateral to the helper, and receive the collateral through data.liquidator. This lets a borrower shed debt while retaining liquidation collateral and causes the protocol reserves or lenders to absorb the loss. Any caller can also perform such liquidations without supplying the intended flash-loan transaction.

**Vulnerable code** (read from your files)

`vault/liquidation/FlashloanLiquidator.sol` lines 94-151

```solidity
   94      }
   95  
   96      function uniswapV3FlashCallback(uint256 fee0, uint256 fee1, bytes calldata callbackData) external override {
   97          // @custom:accepted-risk AUDIT-ACCEPTED-FLASH-CALLBACK-ORIGIN
   98          // The helper is designed to be stateless and not retain funds, so callback
   99          // origin is intentionally not checked. Stray balances are accepted as recoverable
  100          // by whoever successfully completes a callback.
  101  
  102          FlashCallbackData memory data = abi.decode(callbackData, (FlashCallbackData));
  103  
  104          // liquidate the loan
  105          SafeERC20.forceApprove(IERC20(Currency.unwrap(data.asset)), address(data.vault), data.liquidationCost);
  106          data.vault
  107              .liquidate(
  108                  IVault.LiquidateParams(
  109                      data.tokenId,
  110                      data.swap0.amountIn,
  111                      data.swap1.amountIn,
  112                      address(this),
  113                      data.deadline,
  114                      data.decreaseLiquidityHookData
  115                  )
  116              );
  117          SafeERC20.forceApprove(IERC20(Currency.unwrap(data.asset)), address(data.vault), 0);
  118  
  119          // do swaps
  120          _routerSwap(data.swap0);
  121          _routerSwap(data.swap1);
  122  
  123          // transfer lent amount + fee (only one token can have fee) - back to pool
  124          data.asset.transfer(msg.sender, data.liquidationCost + (fee0 + fee1));
  125  
  126          uint256 balance;
  127  
  128          // return all leftover tokens to liquidator
  129          if (!(data.swap0.tokenIn == data.asset)) {
  130              balance = data.swap0.tokenIn.balanceOf(address(this));
  131              if (balance > 0) {
  132                  data.swap0.tokenIn.transfer(data.liquidator, balance);
  133              }
  134          }
  135          if (!(data.swap1.tokenIn == data.asset)) {
  136              balance = data.swap1.tokenIn.balanceOf(address(this));
  137              if (balance > 0) {
  138                  data.swap1.tokenIn.transfer(data.liquidator, balance);
  139              }
  140          }
  141          {
  142              balance = data.asset.balanceOf(address(this));
  143              if (balance < data.minReward) {
  144                  revert NotEnoughReward();
  145              }
  146              if (balance > 0) {
  147                  data.asset.transfer(data.liquidator, balance);
  148              }
  149          }
  150      }
  151  }
```

**Exploit steps**

1. Obtain or create a vault loan whose position is unhealthy, has positive liquidationValue, and has fullValue <= debt * MAX_LIQUIDATION_PENALTY_X32 / Q32, causing V4Vault to calculate liquidatorCost == 0.
2. Call FlashloanLiquidator.uniswapV3FlashCallback(0, 0, encodedData) directly, without calling liquidate() or receiving a callback from a Uniswap V3 pool.
3. Encode the target vault and tokenId, set liquidationCost to zero, set swap0.amountIn and swap1.amountIn to zero, and set liquidator to the caller.
4. The helper calls vault.liquidate() with itself as msg.sender and recipient; the vault's borrower checks do not identify the actual borrower because the caller is the helper contract.
5. The vault transfers the liquidation collateral to the helper, which forwards the token balances to data.liquidator.

---

<a id="f5"></a>

### 5. [MEDIUM] Repayment rounds debt shares down while charging the full asset amount

- **Location:** `vault/V4Vault.sol:1254-1260`
- **Found by:** math_precision#1
- **Judge's note:** 1 pass(es): math_precision#1. Condition: The asset-to-share conversion for an asset-denominated repayment is not exact. _repay floors the burned debt shares while retaining the full requested asset amount. Borrowers can repeatedly overpay by the conversion remainder without receiving additional debt reduction.

**Description**

When repaying by asset amount, `_repay` computes `shares = _convertToShares(amount, newDebtExchangeRateX96, Math.Rounding.Floor)` but leaves `assets = amount`. The vault therefore transfers the full requested amount from the borrower while burning debt shares worth strictly less than that amount whenever the conversion is not exact. The excess is retained by the vault without reducing debt, contrary to the expected asset/share conversion for repayment.

**Impact**

Borrowers and transformer-driven debt repayments overpay by the conversion remainder on every non-exact repayment. Repeated partial repayments can accumulate material losses for borrowers and inflate vault assets relative to outstanding debt.

**Vulnerable code** (read from your files)

`vault/V4Vault.sol` lines 1252-1262

```solidity
 1252          uint256 currentShares = loan.debtShares;
 1253  
 1254          if (isShare) {
 1255              shares = amount;
 1256              assets = _convertToAssets(amount, newDebtExchangeRateX96, Math.Rounding.Ceil);
 1257          } else {
 1258              assets = amount;
 1259              shares = _convertToShares(amount, newDebtExchangeRateX96, Math.Rounding.Floor);
 1260          }
 1261  
 1262          if (shares == 0) {
```

**Exploit steps**

1. Allow the vault's debt exchange rate to increase above Q96 through interest accrual.
2. Borrower calls `repay(tokenId, amount, false)` with an amount that is not exactly representable as debt shares at the current exchange rate and is less than the outstanding debt.
3. The vault transfers the full `amount` from the borrower but burns only `floor(amount * Q96 / debtExchangeRate)` shares.
4. Repeat the repayment in multiple chunks to accumulate the conversion remainders retained by the vault.

---

<a id="f6"></a>

### 6. [MEDIUM] Chainlink normalization divides away precision before decimal scaling

- **Location:** `oracle/V4Oracle.sol:773-780`
- **Found by:** math_precision#1, edge_case_boundary#2
- **Judge's note:** 2 pass(es): math_precision#1, edge_case_boundary#2. Condition: The token/reference decimal relationship and price are such that the intermediate normalized ratio loses significant precision. Chainlink normalization divides after an intermediate floor rather than retaining the decimal scale in the denominator. Valid low-value high-decimal assets can normalize to zero or be materially understated, causing valuation failures or incorrect collateral values.

**Description**

For tokens with more decimals than the reference token, `_normalizeChainlinkPrice` computes `FullMath.mulDiv(chainlinkPriceX96, Q96, chainlinkReferencePriceX96)` and only afterwards divides by `10 ** (feedConfig.tokenDecimals - referenceTokenDecimals)`. The mathematically correct operation is to include the decimal scale in the denominator before the division. The intermediate division floors away up to one full Q96 unit before the decimal scaling. For sufficiently small raw-unit prices, the returned price becomes zero even though the true normalized price is nonzero; near the threshold, the price can be materially understated.

**Impact**

Oracle reads can revert later due to division by a zero quote price, blocking valuation, borrowing, withdrawals, and liquidation. When the affected token is used as the quote asset and the rounded-down price remains nonzero, collateral values denominated in that token are overstated, potentially allowing excess borrowing and bad debt.

**Vulnerable code** (read from your files)

`oracle/V4Oracle.sol` lines 771-782

```solidity
  771                  chainlinkReferencePriceX96
  772              );
  773          } else if (referenceTokenDecimals < feedConfig.tokenDecimals) {
  774              // 512-bit product: a valid in-domain ratio (a 6-decimal reference against an 18-decimal token
  775              // at a raw price of 2^64 has a feed price of ~2^200 in Q96) overflowed the checked
  776              // `chainlinkPriceX96 * Q96` although the quotient fits (V4LE-135). Dividing by the reference
  777              // price first and by the decimal scale second yields the same floor as one division.
  778              priceX96 = FullMath.mulDiv(chainlinkPriceX96, Q96, chainlinkReferencePriceX96)
  779                  / (10 ** (feedConfig.tokenDecimals - referenceTokenDecimals));
  780          } else {
  781              priceX96 = FullMath.mulDiv(chainlinkPriceX96, Q96, chainlinkReferencePriceX96);
  782          }
```

**Exploit steps**

1. Configure a token with more decimals than the reference token, such as an 18-decimal token against a 6-decimal reference token.
2. Use a valid Chainlink price ratio small enough that the unscaled Q96 ratio is close to or below the decimal scaling factor; for a 12-decimal difference, a dollar price ratio around 1e-17 or lower is sufficient to produce a zero or heavily truncated normalized price.
3. Call `getPoolSqrtPriceX96` or `getValue` for a pool containing the token.
4. Observe that the normalized price is zero or materially below the correct `chainlinkPriceX96 * Q96 / (chainlinkReferencePriceX96 * scale)` result, causing oracle denial of service or inflated quote-token collateral values.

---

<a id="f7"></a>

### 7. [MEDIUM] Percentage fees are rounded down independently on every collection

- **Location:** `hook/RevertHookAutoLendActions.sol:463-475; hook/HookFeeController.sol:76-80; hook/RevertHookAutoLendActions.sol:239-245; hook/RevertHookSwapActions.sol:218-246`
- **Found by:** math_precision#1
- **Judge's note:** 1 pass(es): math_precision#1. Condition: Users or keepers split collections or swaps into sufficiently small repeated operations. Fee computations floor each operation independently and carry no fractional remainder. Repeated small collections or swaps can therefore avoid fees that would be charged on the aggregate amount.

**Description**

Fee calculations use integer floor division for each individual operation and carry no fractional remainder. Examples include `gain * autoLendFeeBps() / 10000`, `grossFees * active * _lpFeeBps / (10000 * elapsed)`, and `amount * feeBps / 10000`. A caller can split value across enough collections or small swaps so that every individual fee rounds to zero, while the fee calculated on the same aggregate amount in one operation would be nonzero.

**Impact**

The protocol can lose a material portion of hook LP-fee, auto-lend-yield, and hook swap-fee revenue through repeated small operations. The loss compounds for low-decimal assets and positions that collect fees frequently.

**Vulnerable code** (read from your files)

`hook/RevertHookAutoLendActions.sol` lines 461-477

```solidity
  461      }
  462  
  463      /// @notice Processes gain from lending (takes protocol fee on gain)
  464      function _processLendingGain(uint256 redeemedAmount, uint256 originalAmount)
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

`hook/HookFeeController.sol` lines 74-82

```solidity
   74          owed0 = pending0;
   75          owed1 = pending1;
   76          if (elapsed != 0 && active != 0) {
   77              uint256 denominator = 10000 * uint256(elapsed);
   78              owed0 += uint256(grossFees0) * active * _lpFeeBps / denominator;
   79              owed1 += uint256(grossFees1) * active * _lpFeeBps / denominator;
   80          }
   81      }
   82
```

`hook/RevertHookAutoLendActions.sol` lines 237-247

```solidity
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

`hook/RevertHookSwapActions.sol` lines 216-248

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
  247              }
  248          }
```

**Exploit steps**

1. Configure a nonzero hook LP fee, for example 100 basis points, and activate a position.
2. Accrue small LP-fee amounts, such as 99 raw units per interval.
3. Before the fee balance accumulates to the next fee unit, repeatedly collect the fees through fee-only liquidity operations.
4. Each collection calculates `99 * 100 / 10000 == 0`, so no protocol fee is charged.
5. Compare this with allowing 9,900 raw units to accrue and collecting once, which would charge 99 raw units; repeat the split collection pattern to avoid the fee across many intervals.

---

<a id="f8"></a>

### 8. [MEDIUM] First LP-fee collection permanently skips the time-weighted protocol fee

- **Location:** `hook/RevertHookAutoLendActions.sol:211-245; hook/HookFeeController.sol:64-80`
- **Found by:** math_precision#2
- **Judge's note:** 1 pass(es): math_precision#2. Condition: The first fee collection occurs after the position has accrued active time. When lastCollect is zero, _accrueProtocolFee sets feeTime to zero, resets the checkpoints, and returns no fee. The entire initial active interval is consequently exempt from the configured LP protocol fee.

**Description**

The first fee collection after activation sets `lastCollect` to the current timestamp but calculates no fee because `feeTime` is forced to zero when `lastCollect == 0`. In `_accrueProtocolFee`, lines 222-228 set `feeTime = 0` for the first collection and immediately return `(0, 0)`. The fee controller's view quote has the same condition at lines 71 and 76-80. Consequently, all LP fees collected during the position's initial active interval are exempt from the configured `lpFeeBps` charge.

**Impact**

A position owner can collect all fees accrued between activation and the first collection without paying the hook's configured protocol fee. This can be a substantial one-time protocol-revenue loss, especially when positions remain active for a long period before their first collection.

**Vulnerable code** (read from your files)

`hook/RevertHookAutoLendActions.sol` lines 209-247

```solidity
  209      }
  210  
  211      /// @dev Consumes the position's active-time accounting and returns this period's protocol fee.
  212      function _accrueProtocolFee(uint256 tokenId, BalanceDelta feeDelta) internal returns (uint256 fee0, uint256 fee1) {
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

`hook/HookFeeController.sol` lines 62-82

```solidity
   62      }
   63  
   64      /// @notice Mirrors the hook's time-weighted collection charge without advancing its checkpoints.
   65      function quoteProtocolFees(uint256 tokenId, uint128 grossFees0, uint128 grossFees1)
   66          external view returns (uint256 owed0, uint256 owed1)
   67      {
   68          (uint32 lastCollect,uint32 active,uint32 lastActivated,,,,,) = IHookFeeState(hook).positionStates(tokenId);
   69          uint32 now32 = uint32(block.timestamp);
   70          if (lastActivated != 0) active += now32 - lastActivated;
   71          uint32 elapsed = lastCollect == 0 ? 0 : now32 - lastCollect;
   72          if (active > elapsed) active = elapsed;
   73          (uint128 pending0,uint128 pending1) = IHookFeeState(hook).pendingProtocolFees(tokenId);
   74          owed0 = pending0;
   75          owed1 = pending1;
   76          if (elapsed != 0 && active != 0) {
   77              uint256 denominator = 10000 * uint256(elapsed);
   78              owed0 += uint256(grossFees0) * active * _lpFeeBps / denominator;
   79              owed1 += uint256(grossFees1) * active * _lpFeeBps / denominator;
   80          }
   81      }
   82
```

**Exploit steps**

1. Configure and activate a position with a nonzero hook `lpFeeBps`.
2. Leave the position active while it accrues LP fees; `positionStates[tokenId].lastCollect` remains zero.
3. Trigger the first fee collection or liquidity operation that invokes `takeProtocolFees` with a positive `feeDelta`.
4. Observe that `feeTime == 0`, `_accrueProtocolFee` returns zero, and no protocol fee is taken from the accrued fees.
5. Subsequent collections are charged normally only after `lastCollect` has been initialized.

---

<a id="f9"></a>

### 9. [MEDIUM] Per-second interest-rate truncation can make borrowing and lending interest permanently zero

- **Location:** `vault/InterestRateModel.sol:56-84`
- **Found by:** math_precision#2
- **Judge's note:** 1 pass(es): math_precision#2. Condition: Utilization and configured slope rates are low enough for the per-second fixed-point multiplication to floor to zero. The model stores per-second rates using integer division and then independently floors utilization times the slope. A nonzero annual multiplier can therefore produce a zero per-second borrow and supply rate for low-utilization vaults.

**Description**

Annual rate parameters are truncated to per-second Q64 rates in `setValues` using integer division (`baseRatePerYearX64 / YEAR_SECS`, `multiplierPerYearX64 / YEAR_SECS`, and `jumpMultiplierPerYearX64 / YEAR_SECS`). The utilization slope is then multiplied by this already-truncated per-second rate and divided by Q64 again at lines 77-81. At sufficiently low utilization, `utilizationRateX64 * multiplierPerSecondX64 / Q64` floors to zero. `V4Vault` applies the returned per-second rate directly over elapsed time, so a zero result is not recovered by later accrual and the intended annual interest is permanently lost.

**Impact**

A low-utilization vault can charge zero borrow interest and distribute zero supply interest despite a nonzero configured annual multiplier. Borrowers receive an interest-free period while lenders permanently lose the corresponding interest; the loss can be material when the vault has very large cash relative to debt.

**Vulnerable code** (read from your files)

`vault/InterestRateModel.sol` lines 54-86

```solidity
   54      /// @param debt Current debt
   55      /// @return Utilization rate between 0 and Q64
   56      function getUtilizationRateX64(uint256 cash, uint256 debt) public pure returns (uint256) {
   57          if (debt == 0) {
   58              return 0;
   59          }
   60          return debt * Q64 / (cash + debt);
   61      }
   62  
   63      /// @notice Returns interest rates X64 given cash and debt
   64      /// @param cash Current available cash
   65      /// @param debt Current debt
   66      /// @return borrowRateX64 borrow rate multiplied by Q64
   67      /// @return supplyRateX64 supply rate multiplied by Q64
   68      function getRatesPerSecondX64(uint256 cash, uint256 debt)
   69          public
   70          view
   71          override
   72          returns (uint256 borrowRateX64, uint256 supplyRateX64)
   73      {
   74          uint256 utilizationRateX64 = getUtilizationRateX64(cash, debt);
   75  
   76          if (utilizationRateX64 <= kinkX64) {
   77              borrowRateX64 = (utilizationRateX64 * multiplierPerSecondX64 / Q64) + baseRatePerSecondX64;
   78          } else {
   79              uint256 normalRateX64 = (uint256(kinkX64) * multiplierPerSecondX64 / Q64) + baseRatePerSecondX64;
   80              uint256 excessUtilX64 = utilizationRateX64 - kinkX64;
   81              borrowRateX64 = (excessUtilX64 * jumpMultiplierPerSecondX64 / Q64) + normalRateX64;
   82          }
   83  
   84          supplyRateX64 = utilizationRateX64 * borrowRateX64 / Q64;
   85      }
   86
```

**Exploit steps**

1. Configure the model with a zero base rate, a nonzero annual multiplier such as `Q64` (100%), and a kink above the observed utilization.
2. Fund the vault with cash `C` and create debt `D` such that `D / (C + D) < 1 / YEAR_SECS`; these values are representable with ordinary uint256 balances and configured vault limits.
3. Call `getRatesPerSecondX64(C, D)` and observe that `utilizationRateX64 * multiplierPerSecondX64 / Q64` rounds to zero, producing a zero borrow rate and zero supply rate.
4. Leave the debt outstanding for a year and trigger vault interest accrual; `_calculateGlobalInterest` multiplies the zero returned rate by elapsed time, so neither exchange rate increases.
5. Repay or withdraw after the accrual period; the borrower paid no intended slope interest and lenders received none.

---

<a id="f10"></a>

### 10. [MEDIUM] Liquidity planner divides fixed-point price factors before multiplying by liquidity

- **Location:** `shared/math/LiquidityCalculator.sol:1000-1015 and 1075-1099`
- **Found by:** math_precision#2
- **Judge's note:** 1 pass(es): math_precision#2. Condition: The analytic planner operates on narrow ranges or large liquidity values where the fixed-point truncation is amplified. The quadratic liquidity solvers divide a fixed-point price factor before multiplying by liquidity. The lost fractional precision can materially mis-size balancing swaps and leave automation with an incorrect token ratio.

**Description**

The quadratic liquidity-balancing solvers truncate a Q96 price factor before applying liquidity. In the token0-to-token1 solver, `(MAX_FEE_PIPS * state.sqrtLower) / FEE_DIFF` is evaluated before `FullMath.mulDiv(liquidity, ..., Q96)` at line 1005. The token1-to-token0 solver performs the same ordering with `(MAX_FEE_PIPS * sqrtPrice) / FEE_DIFF` at line 1076. The mathematically correct operation must retain the fractional fixed-point factor until after multiplication by liquidity. The intermediate floor loses up to one sqrt-price unit, which is then amplified by `liquidity / Q96`; narrow ranges and large liquidity can turn that into a material token amount.

**Impact**

Hook-managed auto-range, auto-collect, and auto-leverage operations can execute a materially mis-sized balancing swap. The resulting position is minted with an incorrect token ratio, causing unnecessary swap fees, reduced liquidity, or residual imbalance. RevertHook same-pool actions do not impose an independent output floor that would recover this planner error.

**Vulnerable code** (read from your files)

`shared/math/LiquidityCalculator.sol` lines 998-1017

```solidity
  998              }
  999              {
 1000                  // Calculate coefficient 'c'
 1001                  uint256 cBase = FullMath.mulDiv(liquidity, sqrtPrice, FixedPoint96.Q96);
 1002                  assembly ("memory-safe") {
 1003                      cBase := add(mload(add(state, 0x80)), cBase)
 1004                  }
 1005                  c = cBase - FullMath.mulDiv(liquidity, (MAX_FEE_PIPS * state.sqrtLower) / FEE_DIFF, FixedPoint96.Q96);
 1006                  // NOTE (M-5): 'c' is intentionally not guarded with `c > amount1Target`. Unlike the 'a'
 1007                  // guard above - whose invariant (sqrtUpper > (1-f)*sqrtPrice) always holds for a valid
 1008                  // in-range state and so only catches corruption - `c > amount1Target` does NOT always hold:
 1009                  // when sqrtPrice is within the fee band of sqrtLower, c is legitimately a small value below
 1010                  // amount1Target. Guarding it reverts valid tight-range swaps (breaks
 1011                  // test_LiquidityCalculator_NarrowRange). On the rare extreme where the subtraction wraps, the
 1012                  // result degrades to the clamped boundary price (a minimal/no-op swap), and downstream
 1013                  // amountOutMin / oracle slippage checks bound any mispricing - so a hard revert is worse.
 1014                  b -= cBase.mulDiv(FixedPoint96.Q96, sqrtUpper);
 1015              }
 1016              // Multiply a and c by 2 for quadratic formula
 1017              assembly {
```

`shared/math/LiquidityCalculator.sol` lines 1073-1101

```solidity
 1073              }
 1074              {
 1075                  // Calculate coefficient 'c'
 1076                  uint256 cBase = FullMath.mulDiv(liquidity, (MAX_FEE_PIPS * sqrtPrice) / FEE_DIFF, FixedPoint96.Q96);
 1077                  uint256 amount1Target;
 1078                  assembly ("memory-safe") {
 1079                      amount1Target := mload(add(state, 0x80))
 1080                      cBase := add(amount1Target, cBase)
 1081                  }
 1082                  c = cBase - FullMath.mulDiv(liquidity, state.sqrtLower, FixedPoint96.Q96);
 1083                  // c < amount1Target means sqrtPrice < (1 - f) * sqrtLower: not an in-range state,
 1084                  // the solver's premise is broken
 1085                  assembly ("memory-safe") {
 1086                      if lt(c, amount1Target) {
 1087                          mstore(0, 0x20236808) // Math_Overflow error selector
 1088                          revert(0x1c, 0x04)
 1089                      }
 1090                  }
 1091                  // c == amount1Target is the exact lower bound of a zero-fee pool (external audit
 1092                  // V4LE-85), a valid state the old strict guard rejected. With token1 to place the
 1093                  // quadratic finds the interior root; with none the root is p == sqrtPrice, i.e. no
 1094                  // swap - return it directly rather than rely on the rounding of the general path.
 1095                  if (c == 0) {
 1096                      return uint160(sqrtPrice);
 1097                  }
 1098                  b -= cBase.mulDiv(FixedPoint96.Q96, sqrtUpper);
 1099              }
 1100              // Multiply a and c by 2 for quadratic formula
 1101              assembly {
```

**Exploit steps**

1. Create a V4 pool with a nonzero fee and an in-range, narrow-tick-spacing position with sufficiently large liquidity.
2. Choose balances that select either the token1-to-token0 or token0-to-token1 quadratic branch and use a fee for which `MAX_FEE_PIPS * sqrtLower` or `MAX_FEE_PIPS * sqrtPrice` is not divisible by `FEE_DIFF`.
3. Invoke a RevertHook action that calls `calculateSamePool`, such as auto-range or auto-collect compounding.
4. The solver floors the fixed-point factor before multiplying by liquidity, producing a root based on a lower-precision coefficient.
5. The action executes the returned swap amount; compare it with a full-precision calculation and observe the resulting excess swap or residual imbalance, with the user bearing the additional swap cost or reduced liquidity.

---

<a id="f11"></a>

### 11. [MEDIUM] Hook fee policy changes retroactively reprice already-accrued yield

- **Location:** `hook/HookFeeController.sol:setLpFeeBps, setAutoLendFeeBps, quoteProtocolFees; hook/RevertHookAutoLendActions.sol:_processLendingGain`
- **Found by:** admin_config#1, admin_config#2, temporal_staleness#2
- **Judge's note:** 3 pass(es): admin_config#1, admin_config#2, temporal_staleness#2. Condition: Governance changes LP or auto-lend fee rates while positions have uncheckpointed accrual. The hook applies the current fee rate to the entire uncollected LP-fee or lending-yield interval rather than the rate in effect when it accrued. A change can therefore retroactively overcharge users or under-collect protocol fees.

**Description**

quoteProtocolFees computes the time-weighted LP fee using the current _lpFeeBps for all gross fees collected since lastCollect, and _processLendingGain computes the yield fee using the current autoLendFeeBps for the entire recorded lending gain. Neither setter settles or checkpoints existing positions before changing the rate.

**Impact**

A fee increase can confiscate a larger share of LP fees or ERC4626 yield that accrued before the change; a fee decrease causes protocol under-collection. Live positions do not retain the fee terms that applied when their yield was generated.

**Vulnerable code** (read from your files)

`hook/HookFeeController.sol` lines 65-81

```solidity
   65      function quoteProtocolFees(uint256 tokenId, uint128 grossFees0, uint128 grossFees1)
   66          external view returns (uint256 owed0, uint256 owed1)
   67      {
   68          (uint32 lastCollect,uint32 active,uint32 lastActivated,,,,,) = IHookFeeState(hook).positionStates(tokenId);
   69          uint32 now32 = uint32(block.timestamp);
   70          if (lastActivated != 0) active += now32 - lastActivated;
   71          uint32 elapsed = lastCollect == 0 ? 0 : now32 - lastCollect;
   72          if (active > elapsed) active = elapsed;
   73          (uint128 pending0,uint128 pending1) = IHookFeeState(hook).pendingProtocolFees(tokenId);
   74          owed0 = pending0;
   75          owed1 = pending1;
   76          if (elapsed != 0 && active != 0) {
   77              uint256 denominator = 10000 * uint256(elapsed);
   78              owed0 += uint256(grossFees0) * active * _lpFeeBps / denominator;
   79              owed1 += uint256(grossFees1) * active * _lpFeeBps / denominator;
   80          }
   81      }
```

`hook/HookFeeController.sol` lines 111-116

```solidity
  111      function setLpFeeBps(uint16 newLpFeeBps) external {
  112          _checkOwner();
  113          _validateGainFeeBps(newLpFeeBps);
  114          _lpFeeBps = newLpFeeBps;
  115          emit SetLpFeeBps(newLpFeeBps);
  116      }
```

`hook/HookFeeController.sol` lines 118-123

```solidity
  118      function setAutoLendFeeBps(uint16 newAutoLendFeeBps) external {
  119          _checkOwner();
  120          _validateGainFeeBps(newAutoLendFeeBps);
  121          _autoLendFeeBps = newAutoLendFeeBps;
  122          emit SetAutoLendFeeBps(newAutoLendFeeBps);
  123      }
```

`hook/RevertHookAutoLendActions.sol` lines 464-477

```solidity
  464      function _processLendingGain(uint256 redeemedAmount, uint256 originalAmount)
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

1. Configure an active hook position and perform an initial collection so lastCollect is populated.
2. Allow additional LP fees to accrue, or deposit funds into a hook auto-lend vault and allow yield to accrue.
3. Before collection or redemption, call setLpFeeBps or setAutoLendFeeBps with a materially different rate.
4. Collect the LP fees or redeem the auto-lend shares.
5. Observe that the new rate is applied to the whole uncollected interval or the whole recorded lending gain, including value generated before the setter call.

---

<a id="f12"></a>

### 12. [MEDIUM] Interest-rate changes are applied retroactively to all unaccrued debt and lender balances

- **Location:** `vault/InterestRateModel.sol:setValues and vault/V4Vault.sol:_calculateGlobalInterest`
- **Found by:** admin_config#1, admin_config#2, temporal_staleness#1, temporal_staleness#2
- **Judge's note:** 4 pass(es): admin_config#1, admin_config#2, temporal_staleness#1, temporal_staleness#2. Condition: Governance changes the shared interest model before connected vaults accrue their outstanding intervals. V4Vault later applies the newly configured model to all time since lastExchangeRateUpdate. Rate changes are consequently retroactive across every connected vault and can overcharge borrowers or underpay lenders.

**Description**

V4Vault applies the currently configured interest-rate model to the entire interval since lastExchangeRateUpdate. InterestRateModel.setValues can change the model without first forcing every vault to accrue at the old rates. Consequently, the next vault interaction calculates interest for the elapsed period using the new base rate, multipliers, kink, and jump rate, even though those parameters were not in effect during that period. The code comment in InterestRateModel explicitly acknowledges that changing values applies retroactively, but the contract does not enforce an accrual-before-update sequence.

**Impact**

A governance rate change can overcharge borrowers and over-credit lenders for time before the change, or undercharge borrowers and under-credit lenders after a rate reduction. The accounting result depends on which party interacts after the configuration change rather than on the rate actually applicable during each elapsed interval.

**Vulnerable code** (read from your files)

`vault/InterestRateModel.sol` lines 97-116

```solidity
   97      function setValues(
   98          uint256 baseRatePerYearX64,
   99          uint256 multiplierPerYearX64,
  100          uint256 jumpMultiplierPerYearX64,
  101          uint256 _kinkX64
  102      ) public onlyOwner {
  103          if (
  104              baseRatePerYearX64 > MAX_BASE_RATE_X64 || multiplierPerYearX64 > MAX_MULTIPLIER_X64
  105                  || jumpMultiplierPerYearX64 > MAX_MULTIPLIER_X64
  106          ) {
  107              revert InvalidConfig();
  108          }
  109  
  110          baseRatePerSecondX64 = SafeCast.toUint64(baseRatePerYearX64 / YEAR_SECS);
  111          multiplierPerSecondX64 = SafeCast.toUint64(multiplierPerYearX64 / YEAR_SECS);
  112          jumpMultiplierPerSecondX64 = SafeCast.toUint64(jumpMultiplierPerYearX64 / YEAR_SECS);
  113          kinkX64 = SafeCast.toUint64(_kinkX64);
  114  
  115          emit SetValues(baseRatePerYearX64, multiplierPerYearX64, jumpMultiplierPerYearX64, _kinkX64);
  116      }
```

`vault/V4Vault.sol` lines 1552-1576

```solidity
 1552      function _calculateGlobalInterest()
 1553          internal
 1554          view
 1555          returns (uint256 newDebtExchangeRateX96, uint256 newLendExchangeRateX96)
 1556      {
 1557          uint256 oldDebtExchangeRateX96 = lastDebtExchangeRateX96;
 1558          uint256 oldLendExchangeRateX96 = lastLendExchangeRateX96;
 1559  
 1560          // always growing or equal
 1561          uint256 lastRateUpdate = lastExchangeRateUpdate;
 1562          uint256 timeElapsed = (block.timestamp - lastRateUpdate);
 1563  
 1564          if (timeElapsed > 0 && lastRateUpdate != 0) {
 1565              (uint256 balance,) = _getBalanceAndReserves(oldDebtExchangeRateX96, oldLendExchangeRateX96);
 1566              uint256 debt = _convertToAssets(debtSharesTotal, oldDebtExchangeRateX96, Math.Rounding.Ceil);
 1567              (uint256 borrowRateX64, uint256 supplyRateX64) = interestRateModel.getRatesPerSecondX64(balance, debt);
 1568              supplyRateX64 = supplyRateX64.mulDiv(Q32 - reserveFactorX32, Q32);
 1569  
 1570              newDebtExchangeRateX96 = oldDebtExchangeRateX96 + oldDebtExchangeRateX96 * timeElapsed * borrowRateX64 / Q64;
 1571              newLendExchangeRateX96 = oldLendExchangeRateX96 + oldLendExchangeRateX96 * timeElapsed * supplyRateX64 / Q64;
 1572          } else {
 1573              newDebtExchangeRateX96 = oldDebtExchangeRateX96;
 1574              newLendExchangeRateX96 = oldLendExchangeRateX96;
 1575          }
 1576      }
```

**Exploit steps**

1. Set up a vault with outstanding debt and/or lender shares, and let time pass after the vault's last exchange-rate update.
2. Before any state-changing vault interaction accrues that interval, call InterestRateModel.setValues with materially different rates.
3. Call any vault function that invokes _updateGlobalInterest, such as borrow, repay, deposit, withdraw, or liquidation.
4. V4Vault._calculateGlobalInterest reads the new model parameters and applies them to the full elapsed interval, including the period before setValues was called.

---

<a id="f13"></a>

### 13. [MEDIUM] Admin executor denial revokes paid auction or lease rights without compensation

- **Location:** `hook/HookAuctionController.sol:setExecutorDenied() and HookLeaseController.sol:setExecutorDenied()`
- **Found by:** admin_config#1
- **Judge's note:** 1 pass(es): admin_config#1. Condition: Governance denies an executor while it has an active auction bid or lease. Denylisting removes the executor's discount but does not refund the auction bid or stop lease rent accrual. A user can therefore lose paid-for rights without compensation through an administrator action.

**Description**

The denylist is checked on every beforeSwap, but denying an active executor does not refund its auction bid or lease rent. For a lease, rent accounting continues even though the denied executor receives no discount.

**Impact**

A winning auction executor can lose the remainder of a paid-for epoch without compensation. An active lessee can continue paying rent and lose its discount until exit, while its price deposit and accrued rent remain locked in the lease.

**Vulnerable code** (read from your files)

`hook/HookAuctionController.sol` lines 491-495

```solidity
  491      function setExecutorDenied(address executor, bool denied) external {
  492          _checkOwner();
  493          executorDenied[executor] = denied;
  494          emit ExecutorDeniedSet(executor, denied);
  495      }
```

`hook/HookLeaseController.sol` lines 603-607

```solidity
  603      function setExecutorDenied(address executor, bool denied) external {
  604          _checkOwner();
  605          executorDenied[executor] = denied;
  606          emit ExecutorDeniedSet(executor, denied);
  607      }
```

**Exploit steps**

1. Admit an executor and let it win an auction epoch or start a solvent lease.
2. Have the controller owner call setExecutorDenied(executor, true) while the epoch or lease is still active.
3. Have the executor call PoolManager.swap through the configured pool; beforeSwap no longer returns the discounted fee.
4. For a lease, continue until exitLease(); rent is accrued normally and no refund is made for the period during which the discount was denied.

---

<a id="f14"></a>

### 14. [MEDIUM] Collateral-factor reductions apply retroactively and can force-liquidate existing loans

- **Location:** `vault/V4Vault.sol:setTokenConfig and _checkLoanIsHealthy`
- **Found by:** admin_config#2
- **Judge's note:** 1 pass(es): admin_config#2. Condition: Governance lowers a collateral factor while loans relying on the previous factor remain active. Health checks use the current token factors for existing loans, so a reduction can immediately make previously healthy positions liquidatable. This is a trusted-admin action that can directly harm borrowers.

**Description**

setTokenConfig overwrites collateralFactorX32 for a token without grandfathering existing loans or applying a transition period. _checkLoanIsHealthy calculates every live loan's collateral value using the current minimum factor of its two tokens.

**Impact**

Lowering a factor, including setting it to zero, can immediately make previously healthy loans unhealthy and expose them to permissionless liquidation. Borrowers can lose collateral solely because a governance configuration change was applied retroactively.

**Vulnerable code** (read from your files)

`vault/V4Vault.sol` lines 1132-1143

```solidity
 1132      function setTokenConfig(address token, uint32 collateralFactorX32, uint32 collateralValueLimitFactorX32)
 1133          external
 1134          onlyOwner
 1135      {
 1136          if (collateralFactorX32 > MAX_COLLATERAL_FACTOR_X32) {
 1137              revert CollateralFactorExceedsMax();
 1138          }
 1139          TokenConfig storage config = tokenConfigs[token];
 1140          config.collateralFactorX32 = collateralFactorX32;
 1141          config.collateralValueLimitFactorX32 = collateralValueLimitFactorX32;
 1142          emit SetTokenConfig(token, collateralFactorX32, collateralValueLimitFactorX32);
 1143      }
```

`vault/V4Vault.sol` lines 1671-1687

```solidity
 1671      function _checkLoanIsHealthy(uint256 tokenId, uint256 debt)
 1672          internal
 1673          view
 1674          returns (
 1675              bool isHealthy,
 1676              uint256 fullValue,
 1677              uint256 collateralValue,
 1678              uint256 feeValue,
 1679              uint256 price0X96,
 1680              uint256 price1X96
 1681          )
 1682      {
 1683          (fullValue, feeValue, price0X96, price1X96) = oracle.getValue(tokenId, address(asset));
 1684          uint256 collateralFactorX32 = _calculateTokenCollateralFactorX32(tokenId);
 1685          collateralValue = fullValue.mulDiv(collateralFactorX32, Q32);
 1686          isHealthy = collateralValue >= debt;
 1687      }
```

**Exploit steps**

1. Create a healthy loan whose collateral contains token X.
2. The owner calls setTokenConfig(X, 0, ...) or lowers X's collateral factor substantially.
3. Call loanInfo for the existing loan; its collateralValue is recalculated using the new factor and may fall below debt.
4. A third-party liquidator calls liquidate and receives the configured liquidation share of the now-underwater position.

---

<a id="f15"></a>

### 15. [MEDIUM] Borrowers can self-liquidate through an intermediary and capture the liquidation subsidy

- **Location:** `vault/V4Vault.sol:917-924 and vault/V4Vault.sol:1445-1490`
- **Found by:** adversarial#1, adversarial#2
- **Judge's note:** 2 pass(es): adversarial#1, adversarial#2. Condition: A borrower controls a second account or intermediary, and the loan enters the reserve-subsidized liquidation branch. The vault blocks only the direct owner and recipient addresses. A borrower can transfer the loan to a controlled address, liquidate through it, and capture collateral while the reserve subsidy covers part of the debt.

**Description**

The borrower check only rejects `msg.sender == loanOwner` and `params.recipient == loanOwner`. A borrower can deploy or use an intermediary contract, which becomes both the liquidation caller and collateral recipient while remaining controlled by the borrower. The liquidation formula intentionally charges a discounted `liquidatorCost` when `fullValue < debt * (1 + MAX_LIQUIDATION_PENALTY)`, with the difference funded by reserves or lenders. The vault therefore treats a borrower-controlled intermediary as an independent liquidator and pays it the liquidation spread.

**Impact**

A borrower can deliberately let a position become liquidatable, self-liquidate it through a second address, have the debt removed, and recover the collateral while paying less than its realized value. The resulting spread is paid by protocol reserves and, once reserves are exhausted, by lenders. The flash-loan helper does not prevent this: the borrower can call it through an intermediary, causing the helper to be the vault caller and the intermediary to receive the final reward.

**Vulnerable code** (read from your files)

`vault/V4Vault.sol` lines 915-926

```solidity
  915          }
  916  
  917          // The reserve-backed branch of _calculateLiquidation charges the liquidator less than the debt and
  918          // socializes the rest, a subsidy meant for an independent liquidator. A borrower must not collect
  919          // it on their own loan, neither directly nor by naming themselves as the collateral recipient
  920          // (the flash-loan helper path). A second address remains possible; that residual is a property of
  921          // the subsidy design, this closes the documented direct paths.
  922          address loanOwner = tokenOwner[params.tokenId];
  923          if (msg.sender == loanOwner || params.recipient == loanOwner) {
  924              revert Unauthorized();
  925          }
  926
```

`vault/V4Vault.sol` lines 1443-1492

```solidity
 1443      //  if position is too valuable - not all of the position is liquididated - only needed amount
 1444      //  if position is not valuable enough - missing part is covered by reserves - if not enough reserves - collectively by other borrowers
 1445      function _calculateLiquidation(uint256 debt, uint256 fullValue, uint256 collateralValue)
 1446          internal
 1447          pure
 1448          returns (uint256 liquidationValue, uint256 liquidatorCost, uint256 reserveCost)
 1449      {
 1450          // in a standard liquidation - liquidator pays complete debt (and get part or all of position)
 1451          // if position has less than enough value - liquidation cost maybe less - rest is payed by protocol or lenders collectively
 1452          liquidatorCost = debt;
 1453  
 1454          // position value needed to pay debt at max penalty
 1455          uint256 maxPenaltyValue = debt * (Q32 + MAX_LIQUIDATION_PENALTY_X32) / Q32;
 1456  
 1457          // if position is more valuable than debt with max penalty
 1458          if (fullValue >= maxPenaltyValue) {
 1459              if (collateralValue > 0) {
 1460                  // position value when position started to be liquidatable. Full-precision
 1461                  // division: debt and fullValue can each approach 2^144 for a valid large position,
 1462                  // so the checked product would overflow and block loanInfo() and liquidate().
 1463                  uint256 startLiquidationValue = Math.mulDiv(debt, fullValue, collateralValue);
 1464                  uint256 penaltyFractionX96 =
 1465                      (Q96 - Math.mulDiv(fullValue - maxPenaltyValue, Q96, startLiquidationValue - maxPenaltyValue));
 1466                  uint256 penaltyX32 = MIN_LIQUIDATION_PENALTY_X32
 1467                      + (MAX_LIQUIDATION_PENALTY_X32 - MIN_LIQUIDATION_PENALTY_X32) * penaltyFractionX96 / Q96;
 1468  
 1469                  liquidationValue = debt * (Q32 + penaltyX32) / Q32;
 1470              } else {
 1471                  liquidationValue = maxPenaltyValue;
 1472              }
 1473          } else {
 1474              uint256 penalty = debt * MAX_LIQUIDATION_PENALTY_X32 / Q32;
 1475  
 1476              // @custom:accepted-risk AUDIT-ACCEPTED-LIQUIDATION-RESERVE-SUBSIDY
 1477              // When debt <= fullValue < debt*(1+maxPenalty), the liquidator is charged fullValue-penalty
 1478              // and the shortfall (debt - liquidatorCost) is drawn from reserves even though the collateral
 1479              // alone still covers the debt. This subsidy (bounded by maxPenalty of debt, from the protocol's
 1480              // own reserves) is intentional to keep liquidations incentivized right at the solvency boundary (L-a).
 1481              // if value is enough to pay penalty
 1482              if (fullValue > penalty) {
 1483                  liquidatorCost = fullValue - penalty;
 1484              } else {
 1485                  // this extreme case leads to free liquidation
 1486                  liquidatorCost = 0;
 1487              }
 1488  
 1489              liquidationValue = fullValue;
 1490              reserveCost = debt - liquidatorCost; // Remaining to pay is taken from reserves
 1491          }
 1492      }
```

**Exploit steps**

1. Borrow against a position and control a separate intermediary contract or account.
2. Allow the position to become unhealthy while retaining positive liquidation value, for example with `fullValue` below `debt * 1.10`.
3. Have the intermediary call `FlashloanLiquidator.liquidate`, or directly call `V4Vault.liquidate` after funding the liquidation cost, with the intermediary as `params.recipient`.
4. The direct checks pass because neither `msg.sender` nor `params.recipient` equals the recorded loan owner.
5. The vault computes a discounted `liquidatorCost`, deletes the borrower debt, and transfers the liquidation collateral to the intermediary.
6. Withdraw the collateral and liquidation reward from the intermediary; the reserve-funded discount is the borrower's profit and protocol/lender loss.

---

<a id="f16"></a>

### 16. [MEDIUM] Removing one partially popped trigger deletes other positions' triggers

- **Location:** `hook/lib/TickLinkedList.sol:278-293`
- **Found by:** adversarial#1
- **Judge's note:** 1 pass(es): adversarial#1. Condition: At least two active token IDs share a tick and the first active entry is removed. _removeFromTickMapping reports the tick empty when the post-pop length equals startIndex, even if a swapped active entry remains. The linked-list node is then deleted and other positions lose their automation trigger.

**Description**

`_removeFromTickMapping` determines whether a tick is empty using `length - 1 == startIndex` after swapping the last array element into the removed slot. If the active region has at least two entries and the first active entry is removed, the new array length minus one equals `startIndex`, so the function incorrectly returns `empty = true` even though the swapped entry remains active. `remove` then deletes the entire token array and unlinks the tick at lines 173-177, silently discarding the other positions registered at that tick.

**Impact**

An attacker can cause another position's automation trigger to be permanently removed from the linked list. The affected position remains configured but its auto-exit, auto-range, auto-lend, or auto-leverage trigger will not execute until the owner manually reconfigures it. This can leave a position unmanaged while the market is beyond its intended trigger.

**Vulnerable code** (read from your files)

`hook/lib/TickLinkedList.sol` lines 276-295

```solidity
  276      /// @return removed True if tokenId was removed, false if it was not present
  277      /// @return empty True if the array is empty after removal, false otherwise
  278      function _removeFromTickMapping(uint256[] storage tickPositions, uint256 startIndex, uint256 tokenId)
  279          internal
  280          returns (bool removed, bool empty)
  281      {
  282          uint256 length = tickPositions.length;
  283          if (length <= startIndex) {
  284              return (false, true);
  285          }
  286  
  287          for (uint256 i = startIndex; i < length;) {
  288              if (tickPositions[i] == tokenId) {
  289                  // Swap with last element and pop
  290                  tickPositions[i] = tickPositions[length - 1];
  291                  tickPositions.pop();
  292                  return (true, length - 1 == startIndex);
  293              }
  294              unchecked {
  295                  ++i;
```

**Exploit steps**

1. Create at least 34 positions whose configurations register the same trigger tick, placing the attacker's positions before the victim's position in the tick array.
2. Move the pool across that tick. The hook's `_MAX_EXECUTIONS_PER_SWAP` limit pops only 32 entries, leaving at least two active entries with `tokenIdStart` greater than zero.
3. Ensure the first remaining active entry is an attacker-controlled position and the next entry is the victim's position.
4. From the owner of the first remaining attacker position, disable or reconfigure its automation. `_removePositionTriggersWithConfig` calls `TickLinkedList.remove` for the shared tick.
5. `_removeFromTickMapping` swaps the victim ID into the removed slot but incorrectly reports the tick as empty. `remove` deletes the entire array and unlinks the tick.
6. The victim's trigger is now absent from the trigger list and will not be dispatched by future swaps.

---

<a id="f17"></a>

### 17. [MEDIUM] Trigger linked lists have unbounded gas growth

- **Location:** `hook/lib/TickLinkedList.sol:38-65, 97-149, 254-297; hook/RevertHookTriggers.sol:316-340`
- **Found by:** adversarial#1, edge_case_boundary#1, edge_case_boundary#2
- **Judge's note:** 3 pass(es): adversarial#1, edge_case_boundary#1, edge_case_boundary#2. Condition: An attacker accumulates many trigger-bearing positions or many initialized trigger ticks in a pool. Trigger registration and traversal use unbounded arrays and linked-list walks, while execution is capped per swap. Sufficiently large attacker-controlled lists can delay other automation or make configuration and swap paths exceed the block gas limit.

**Description**

Trigger registration and traversal use storage arrays and linked-list walks with no protocol-level bound. _addToTickMapping scans every active token ID at a tick, _unlinkTick scans every initialized tick when removing a node, and searchFirstAfter always starts at the list head and walks until it reaches the requested cursor. Any position owner can add another trigger-bearing position, so the number of token IDs per tick and initialized ticks in a pool can grow indefinitely.

**Impact**

An attacker willing to create and configure many positions can make trigger registration, configuration changes, or afterSwap traversal exceed the block gas limit. Once a relevant list becomes too large, swaps that traverse it can revert from out-of-gas, preventing price movement and delaying or blocking unrelated users' automation and pool interactions.

**Vulnerable code** (read from your files)

`hook/lib/TickLinkedList.sol` lines 36-67

```solidity
   36       * @return int24 The first tick after the given tick, or 0 if none exists.
   37       */
   38      function searchFirstAfter(List storage self, int24 tick) internal view returns (bool, int24) {
   39          if (self.size == 0) {
   40              return (false, 0);
   41          }
   42  
   43          int24 current = self.head;
   44          uint32 count = self.size;
   45  
   46          if (self.increasing) {
   47              // Ascending order: find first tick > tick
   48              while (current <= tick && count > 0) {
   49                  current = self.next[current];
   50                  count--;
   51              }
   52          } else {
   53              // Descending order: find first tick < tick
   54              while (current >= tick && count > 0) {
   55                  current = self.next[current];
   56                  count--;
   57              }
   58          }
   59  
   60          // If we've traversed the entire list without finding a match
   61          if (count == 0) {
   62              return (false, 0);
   63          }
   64  
   65          return (true, current);
   66      }
   67
```

`hook/lib/TickLinkedList.sol` lines 95-151

```solidity
   95       * @return bool True if success, false if tick already exists.
   96       */
   97      function insert(List storage self, int24 _tick, uint256 _tokenId) internal returns (bool) {
   98          bool added = _addToTickMapping(self.tokenIds[_tick], self.tokenIdStart[_tick], _tokenId);
   99          if (!added) {
  100              return false;
  101          }
  102  
  103          // if empty list, insert at head
  104          if (self.size == 0) {
  105              self.head = _tick;
  106              self.size++;
  107              return true;
  108          }
  109  
  110          int24 current = self.head;
  111  
  112          // If the tick is before the current head, insert at the head
  113          if (self.increasing && _tick < current || !self.increasing && _tick > current) {
  114              self.next[_tick] = current;
  115              self.head = _tick;
  116              self.size++;
  117              return true;
  118          }
  119  
  120          // Find the correct position to insert (maintain sorted order based on increasing)
  121          int24 insertAfter;
  122          uint32 count = self.size;
  123  
  124          // Traverse to find insertion point
  125          if (self.increasing) {
  126              // Ascending order: find first tick >= _tick
  127              while (current < _tick && count > 0) {
  128                  insertAfter = current;
  129                  current = self.next[current];
  130                  count--;
  131              }
  132          } else {
  133              // Descending order: find first tick <= _tick
  134              while (current > _tick && count > 0) {
  135                  insertAfter = current;
  136                  current = self.next[current];
  137                  count--;
  138              }
  139          }
  140  
  141          // tick does not exist or end reached
  142          if (current != _tick || count == 0) {
  143              self.next[insertAfter] = _tick;
  144              // insert inbetween
  145              if (count > 0) {
  146                  self.next[_tick] = current;
  147              }
  148              self.size++;
  149          }
  150  
  151          return true;
```

`hook/lib/TickLinkedList.sol` lines 252-299

```solidity
  252      /// @param tokenId The tokenId to add
  253      /// @return bool True if tokenId was added, false if it was already present
  254      function _addToTickMapping(uint256[] storage tickPositions, uint256 startIndex, uint256 tokenId)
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
  272      /// @notice Removes a tokenId from a tick mapping array
  273      /// @param tickPositions The storage array reference
  274      /// @param startIndex First active index in tickPositions
  275      /// @param tokenId The tokenId to remove
  276      /// @return removed True if tokenId was removed, false if it was not present
  277      /// @return empty True if the array is empty after removal, false otherwise
  278      function _removeFromTickMapping(uint256[] storage tickPositions, uint256 startIndex, uint256 tokenId)
  279          internal
  280          returns (bool removed, bool empty)
  281      {
  282          uint256 length = tickPositions.length;
  283          if (length <= startIndex) {
  284              return (false, true);
  285          }
  286  
  287          for (uint256 i = startIndex; i < length;) {
  288              if (tickPositions[i] == tokenId) {
  289                  // Swap with last element and pop
  290                  tickPositions[i] = tickPositions[length - 1];
  291                  tickPositions.pop();
  292                  return (true, length - 1 == startIndex);
  293              }
  294              unchecked {
  295                  ++i;
  296              }
  297          }
  298          return (false, length <= startIndex);
  299      }
```

`hook/RevertHookTriggers.sol` lines 314-342

```solidity
  314      // ==================== Trigger Management ====================
  315  
  316      /// @notice Adds position triggers based on the current position configuration
  317      function _addPositionTriggers(uint256 tokenId, PoolKey memory poolKey) internal {
  318          PositionConfig storage config = _positionConfigs[tokenId];
  319  
  320          if (!PositionModeFlags.hasTriggers(config.modeFlags)) {
  321              return;
  322          }
  323  
  324          PoolId poolId = poolKey.toId();
  325  
  326          // The afterSwap loop leaves the tick cursor stale while a pool has never registered a
  327          // trigger (it skips all trigger bookkeeping for gas). Re-baseline the cursor to the
  328          // current bucket when the first trigger registers, so price movement from before
  329          // registration can never fire it. The flag is sticky: a pool that once had triggers keeps
  330          // the full afterSwap path, which is the pre-gate behaviour.
  331          TriggerCursor storage triggerCursor = _triggerCursors[poolId];
  332          if (!triggerCursor.hasTriggers) {
  333              triggerCursor.tickLowerLast = _getTickLower(_getCurrentTick(poolId), poolKey.tickSpacing);
  334              triggerCursor.tickLowerOpposite = triggerCursor.tickLowerLast;
  335              triggerCursor.hasTriggers = true;
  336          }
  337  
  338          (, PositionInfo posInfo) = _getPoolAndPositionInfo(tokenId);
  339          int24[4] memory ticks = _computeTriggerTicks(tokenId, poolKey, config, posInfo.tickLower(), posInfo.tickUpper());
  340          _insertTriggerTicks(poolId, tokenId, ticks);
  341      }
  342
```

**Exploit steps**

1. Create many valid positions in the same pool and configure their trigger-bearing automation so that their lower or upper trigger is the same tick, or create positions with many distinct trigger ticks.
2. Each configuration calls RevertHookTriggers._addPositionTriggers(), which eventually performs an O(n) scan of the token ID array or linked-list insertion path.
3. After the list is sufficiently large, submit a swap that makes _afterSwap process that direction.
4. RevertHookCallbacks._afterSwap calls searchFirstAfter(), which traverses from the list head and may consume the entire transaction gas budget before reaching the cursor or trigger.
5. Repeat configurations or swaps remain unavailable until the attacker-controlled trigger collection is reduced.

---

<a id="f18"></a>

### 18. [MEDIUM] AutoRange mints using a stale pool price after its rebalance swap

- **Location:** `automators/AutoRange.sol:_executeRangeChange and _mintNewPosition`
- **Found by:** temporal_staleness#1
- **Judge's note:** 1 pass(es): temporal_staleness#1. Condition: The operator-supplied rebalance route can move the same position pool before the replacement mint. AutoRange snapshots slot0 before the optional swap and reuses that price for liquidity sizing. If the swap changes the pool price, the replacement can be minted with an incorrect composition and liquidity amount.

**Description**

_executeRangeChange snapshots state.sqrtPriceX96 from slot0 before collecting liquidity and before the optional external router swap. The swap at _executeRangeChange lines 180-197 can change the same position pool's price, because the supplied router data is not restricted to a different pool. _mintNewPosition then calls _calculateLiquidity using the stale state.sqrtPriceX96 rather than rereading slot0 after the swap. The mint therefore sizes liquidity against a price that may no longer be the price at which the replacement position is created.

**Impact**

A route that moves the position pool between the snapshot and mint causes the replacement range to be minted with incorrect liquidity sizing and token composition. The operation can leave materially more assets idle, underfund the intended replacement position, or fail to provide the expected range-management result even when swap and amount-minimum checks pass.

**Vulnerable code** (read from your files)

`automators/AutoRange.sol` lines 133-192

```solidity
  133      function _executeRangeChange(
  134          ExecuteParams calldata params,
  135          PositionConfig memory config,
  136          PoolKey memory poolKey,
  137          PositionInfo positionInfo
  138      ) internal {
  139          Currency token0 = poolKey.currency0;
  140          Currency token1 = poolKey.currency1;
  141  
  142          // Reuse the current slot0 for both planning and liquidity math.
  143          ExecuteState memory state;
  144          int24 currentTick;
  145          (state.sqrtPriceX96, currentTick,,) = StateLibrary.getSlot0(poolManager, PoolIdLibrary.toId(poolKey));
  146          int24 tickLower = positionInfo.tickLower();
  147          int24 tickUpper = positionInfo.tickUpper();
  148  
  149          // Check if position is out of range enough
  150          if (
  151              !AutoRangeLib.isReady(
  152                  currentTick,
  153                  tickLower,
  154                  tickUpper,
  155                  int24(config.lowerTickLimit),
  156                  int24(config.upperTickLimit)
  157              )
  158          ) {
  159              revert NotReady();
  160          }
  161  
  162          // Calculate new range
  163          (int24 newTickLower, int24 newTickUpper) = AutoRangeLib.plan(
  164              currentTick,
  165              poolKey.tickSpacing,
  166              int24(config.lowerTickDelta),
  167              int24(config.upperTickDelta)
  168          );
  169  
  170          if (!AutoRangeLib.isValidRange(newTickLower, newTickUpper)) {
  171              revert InvalidConfig();
  172          }
  173          if (AutoRangeLib.isSameRange(tickLower, tickUpper, newTickLower, newTickUpper)) {
  174              revert SameRange();
  175          }
  176  
  177          _collectNetAmounts(params, config, token0, token1, state);
  178  
  179          // Swap to rebalance for new range
  180          if (params.amountIn > 0) {
  181              (uint256 amountInDelta, uint256 amountOutDelta) = _routerSwapWithSlippageCheck(
  182                  RouterSwapParams(
  183                      params.swap0To1 ? token0 : token1,
  184                      params.swap0To1 ? token1 : token0,
  185                      params.amountIn,
  186                      params.amountOutMin,
  187                      params.swapData
  188                  ),
  189                  params.swap0To1 ? config.token0SlippageBps : config.token1SlippageBps
  190              );
  191              if (params.swap0To1) {
  192                  state.amount0 -= amountInDelta;
       ...
```

`automators/AutoRange.sol` lines 286-325

```solidity
  286      function _mintNewPosition(
  287          ExecuteParams calldata params,
  288          PoolKey memory poolKey,
  289          Currency token0,
  290          Currency token1,
  291          int24 tickLower,
  292          int24 tickUpper,
  293          uint256 amount0,
  294          uint256 amount1,
  295          uint256 protocolFee0,
  296          uint256 protocolFee1,
  297          uint160 sqrtPriceX96
  298      ) internal returns (uint256 newTokenId) {
  299          uint128 liquidity = _calculateLiquidity(sqrtPriceX96, tickLower, tickUpper, amount0, amount1);
  300          if (liquidity == 0) {
  301              revert NoLiquidity();
  302          }
  303  
  304          _handleApproval(permit2, token0, amount0);
  305          _handleApproval(permit2, token1, amount1);
  306  
  307          (bytes memory actions, bytes[] memory paramsArray) =
  308              _buildActionsForIncreasingLiquidity(uint8(Actions.MINT_POSITION), token0, token1);
  309          paramsArray[0] = abi.encode(
  310              poolKey, tickLower, tickUpper, liquidity, type(uint128).max, type(uint128).max, address(this), params.mintHookData
  311          );
  312  
  313          positionManager.modifyLiquidities{value: _getNativeAmount(token0, token1, amount0, amount1)}(
  314              abi.encode(actions, paramsArray), params.deadline
  315          );
  316  
  317          newTokenId = positionManager.nextTokenId() - 1;
  318  
  319          // Check minimum amounts added
  320          uint256 added0 = amount0 - _netBalanceAfterReserved(token0, protocolFee0);
  321          uint256 added1 = amount1 - _netBalanceAfterReserved(token1, protocolFee1);
  322          if (added0 < params.amountAddMin0 || added1 < params.amountAddMin1) {
  323              revert InsufficientAmountAdded();
  324          }
  325      }
```

**Exploit steps**

1. Configure a position for AutoRange and invoke execute with a nonzero amountIn and swapData that performs an exact-input swap through the position's own V4 pool or otherwise changes that pool's slot0 during the router call.
2. During _executeRangeChange, observe that state.sqrtPriceX96 is captured before the router swap.
3. Allow the router swap to move the pool price.
4. The contract calls _mintNewPosition with the pre-swap sqrtPriceX96; _calculateLiquidity computes the replacement liquidity from that stale price.
5. The PositionManager mints at the post-swap price, leaving the replacement position incorrectly sized and returning the resulting imbalance as leftovers.

---

<a id="f19"></a>

### 19. [LOW] Vault assumes fee-on-transfer assets transfer the requested amount

- **Location:** `vault/V4Vault.sol:1166-1203, 1247-1289, 908-968`
- **Found by:** external_calls#1, external_calls#2
- **Judge's note:** 2 pass(es): external_calls#1, external_calls#2. Condition: The configured lending asset has fee-on-transfer or similarly non-standard transfer behavior. Vault accounting uses requested amounts rather than measured balance changes for deposits, repayments, and liquidations. Such tokens can cause over-minted shares, excessive debt forgiveness, or underfunded liquidations, but the issue requires exotic token behavior.

**Description**

The vault updates accounting using the requested asset amount without measuring the amount actually received. `_deposit` mints shares for `assets` after `safeTransferFrom` without checking the vault balance increase. `_repay` decreases debt shares based on `assets` even though the transfer can deliver less. `liquidate` similarly removes the full loan debt after transferring `liquidatorCost` from the liquidator without verifying the received amount. SafeERC20 only validates call success; it does not protect against fee-on-transfer tokens.

**Impact**

With a fee-on-transfer lending asset, deposits over-mint lender shares and dilute existing lenders. Borrowers can repay a nominal amount while the vault receives less, permanently forgiving more debt than was paid. Liquidations can likewise remove the full debt while the vault receives less liquidation payment, creating protocol bad debt. A token whose transfer fee is routed to the attacker can turn the repayment mismatch into direct borrower profit.

**Vulnerable code** (read from your files)

`vault/V4Vault.sol` lines 906-965

```solidity
  906      /// @custom:security Liquidator must approve sufficient assets before calling
  907      /// @custom:security Penalty calculation: linear interpolation from 2% (just liquidatable) to 10% (fully underwater)
  908      function liquidate(LiquidateParams calldata params) external override returns (uint256 amount0, uint256 amount1) {
  909          // liquidation is not allowed during transformer mode
  910          if (transformedTokenId != 0) {
  911              revert TransformNotAllowed();
  912          }
  913          if (liquidatingTokenId != 0 && liquidatingTokenId == params.tokenId) {
  914              revert Reentrancy();
  915          }
  916  
  917          // The reserve-backed branch of _calculateLiquidation charges the liquidator less than the debt and
  918          // socializes the rest, a subsidy meant for an independent liquidator. A borrower must not collect
  919          // it on their own loan, neither directly nor by naming themselves as the collateral recipient
  920          // (the flash-loan helper path). A second address remains possible; that residual is a property of
  921          // the subsidy design, this closes the documented direct paths.
  922          address loanOwner = tokenOwner[params.tokenId];
  923          if (msg.sender == loanOwner || params.recipient == loanOwner) {
  924              revert Unauthorized();
  925          }
  926  
  927          LiquidateState memory state;
  928  
  929          (state.newDebtExchangeRateX96, state.newLendExchangeRateX96) = _updateGlobalInterest();
  930  
  931          _resetDailyDebtIncreaseLimit(state.newLendExchangeRateX96, false);
  932  
  933          uint256 debtShares = loans[params.tokenId].debtShares;
  934  
  935          state.debt = _convertToAssets(debtShares, state.newDebtExchangeRateX96, Math.Rounding.Ceil);
  936  
  937          // @custom:accepted-risk AUDIT-ACCEPTED-ORACLE-LIQUIDATION-LIVENESS
  938          // Liquidation intentionally depends on live oracle data. Stale or missing
  939          // feeds revert here until governance refreshes feed configuration.
  940          (state.isHealthy, state.fullValue, state.collateralValue, state.feeValue,,) =
  941              _checkLoanIsHealthy(params.tokenId, state.debt);
  942          if (state.isHealthy) {
  943              revert NotLiquidatable();
  944          }
  945  
  946          (state.liquidationValue, state.liquidatorCost, state.reserveCost) =
  947              _calculateLiquidation(state.debt, state.fullValue, state.collateralValue);
  948  
  949          // calculate reserve (before transfering liquidation money - otherwise calculation is off)
  950          if (state.reserveCost > 0) {
  951              state.missing = _handleReserveLiquidation(
  952                  state.reserveCost, state.newDebtExchangeRateX96, state.newLendExchangeRateX96
  953              );
  954          }
  955  
  956          liquidatingTokenId = params.tokenId;
  957  
  958          if (state.liquidatorCost > 0) {
  959              // take value from liquidator
  960              SafeERC20.safeTransferFrom(IERC20(asset), msg.sender, address(this), state.liquidatorCost);
  961          }
  962  
  963          debtSharesTotal = debtSharesTotal - debtShares;
  964  
  965          dailyDebtIncreaseLimitLeft = dailyDebtIncreaseLimitLeft + state.debt;
       ...
```

`vault/V4Vault.sol` lines 1164-1205

```solidity
 1164      ////////////////// INTERNAL FUNCTIONS
 1165  
 1166      function _deposit(address receiver, uint256 amount, bool isShare)
 1167          internal
 1168          returns (uint256 assets, uint256 shares)
 1169      {
 1170          (, uint256 newLendExchangeRateX96) = _updateGlobalInterest();
 1171  
 1172          if (newLendExchangeRateX96 == 0) {
 1173              revert InvalidConfig();
 1174          }
 1175  
 1176          _resetDailyLendIncreaseLimit(newLendExchangeRateX96, false);
 1177  
 1178          if (isShare) {
 1179              shares = amount;
 1180              assets = _convertToAssets(shares, newLendExchangeRateX96, Math.Rounding.Ceil);
 1181          } else {
 1182              assets = amount;
 1183              shares = _convertToShares(assets, newLendExchangeRateX96, Math.Rounding.Floor);
 1184          }
 1185  
 1186          if (shares == 0 || assets == 0) {
 1187              revert AmountError();
 1188          }
 1189  
 1190          uint256 newTotalAssets = _convertToAssets(totalSupply() + shares, newLendExchangeRateX96, Math.Rounding.Ceil);
 1191          if (newTotalAssets > globalLendLimit) {
 1192              revert GlobalLendLimit();
 1193          }
 1194          if (assets > dailyLendIncreaseLimitLeft) {
 1195              revert DailyLendIncreaseLimit();
 1196          }
 1197  
 1198          dailyLendIncreaseLimitLeft = dailyLendIncreaseLimitLeft - assets;
 1199          dailyLendNetInflow += assets;
 1200  
 1201          SafeERC20.safeTransferFrom(IERC20(asset), msg.sender, address(this), assets);
 1202  
 1203          _mint(receiver, shares);
 1204  
 1205          emit Deposit(msg.sender, receiver, assets, shares);
```

`vault/V4Vault.sol` lines 1245-1291

```solidity
 1245      }
 1246  
 1247      function _repay(uint256 tokenId, uint256 amount, bool isShare) internal returns (uint256 assets, uint256 shares) {
 1248          (uint256 newDebtExchangeRateX96, uint256 newLendExchangeRateX96) = _updateGlobalInterest();
 1249  
 1250          Loan storage loan = loans[tokenId];
 1251  
 1252          uint256 currentShares = loan.debtShares;
 1253  
 1254          if (isShare) {
 1255              shares = amount;
 1256              assets = _convertToAssets(amount, newDebtExchangeRateX96, Math.Rounding.Ceil);
 1257          } else {
 1258              assets = amount;
 1259              shares = _convertToShares(amount, newDebtExchangeRateX96, Math.Rounding.Floor);
 1260          }
 1261  
 1262          if (shares == 0) {
 1263              revert NoSharesRepayed();
 1264          }
 1265  
 1266          // if too much repayed - just set to max
 1267          if (shares > currentShares) {
 1268              shares = currentShares;
 1269              assets = _convertToAssets(shares, newDebtExchangeRateX96, Math.Rounding.Ceil);
 1270          }
 1271  
 1272          // nothing to repay (debt-free loan or unknown token): this must stay a pure no-op. In particular
 1273          // the daily debt quota is only refreshed by a real repayment, otherwise anyone could pin the
 1274          // day's quota on a still unfunded lender pool with a zero-value call.
 1275          if (shares == 0) {
 1276              return (0, 0);
 1277          }
 1278  
 1279          _resetDailyDebtIncreaseLimit(newLendExchangeRateX96, false);
 1280  
 1281          if (assets > 0) {
 1282              // fails if not enough token approved
 1283              SafeERC20.safeTransferFrom(IERC20(asset), msg.sender, address(this), assets);
 1284          }
 1285  
 1286          uint256 loanDebtShares = currentShares - shares;
 1287          loan.debtShares = loanDebtShares;
 1288          debtSharesTotal = debtSharesTotal - shares;
 1289  
 1290          // when amounts are repayed - they maybe borrowed again
 1291          dailyDebtIncreaseLimitLeft = dailyDebtIncreaseLimitLeft + assets;
```

**Exploit steps**

1. Deploy or configure a vault whose lending asset charges a transfer fee, or use an existing deployment with such an asset.
2. For the lender-loss path, deposit 100 asset units. The vault receives less than 100 but `_deposit` mints shares as if 100 were received.
3. For the debt-forgiveness path, create a collateralized loan and borrow 100 asset units.
4. Approve the vault for 100 and call `repay(tokenId, 100, false)`. The asset transfer charges its fee, but `_repay` burns debt shares corresponding to the full 100.
5. Alternatively, liquidate an unhealthy loan. `liquidate` transfers the nominal liquidation cost, receives less, and still cleans up the full debt record.

---

<a id="f20"></a>

### 20. [LOW] Vault has no protection against rebasing lending assets

- **Location:** `vault/V4Vault.sol:1319-1328, 400-430, 1213-1244`
- **Found by:** external_calls#1
- **Judge's note:** 1 pass(es): external_calls#1. Condition: The lending asset undergoes a negative or otherwise balance-changing rebase. The vault values available cash from its raw token balance while lender liabilities and debt shares remain unchanged. A negative rebase can make claims exceed cash and cause withdrawals or redemptions to fail.

**Description**

The vault records lender liabilities through share balances and exchange rates, but obtains available assets from the raw `asset.balanceOf(address(this))`. There is no non-rebasing-token restriction or adjustment when the asset balance changes independently of vault transfers. A negative rebase therefore reduces the vault's cash while lender share liabilities and outstanding debt remain unchanged.

**Impact**

A negative rebase can make lender claims and debt obligations exceed the vault's actual asset balance. Withdrawals and redemptions become partially unavailable or revert, and the loss is socialized across lenders. A positive or negative rebasing asset can also distort reserve and interest calculations because the balance change is treated as ordinary vault cash rather than an asset-supply event.

**Vulnerable code** (read from your files)

`vault/V4Vault.sol` lines 398-432

```solidity
  398  
  399      /// @inheritdoc IERC4626
  400      function maxWithdraw(address owner) external view override returns (uint256) {
  401          (uint256 debtExchangeRateX96, uint256 lendExchangeRateX96) = _calculateGlobalInterest();
  402  
  403          uint256 ownerShareBalance = balanceOf(owner);
  404          uint256 ownerAssetBalance = _convertToAssets(ownerShareBalance, lendExchangeRateX96, Math.Rounding.Floor);
  405  
  406          (uint256 balance,) = _getBalanceAndReserves(debtExchangeRateX96, lendExchangeRateX96);
  407          if (balance > ownerAssetBalance) {
  408              return ownerAssetBalance;
  409          } else {
  410              return balance;
  411          }
  412      }
  413  
  414      /// @inheritdoc IERC4626
  415      function maxRedeem(address owner) external view override returns (uint256) {
  416          (uint256 debtExchangeRateX96, uint256 lendExchangeRateX96) = _calculateGlobalInterest();
  417          if (lendExchangeRateX96 == 0) {
  418              return 0;
  419          }
  420  
  421          uint256 ownerShareBalance = balanceOf(owner);
  422  
  423          (uint256 balance,) = _getBalanceAndReserves(debtExchangeRateX96, lendExchangeRateX96);
  424          uint256 shareBalance = _convertToShares(balance, lendExchangeRateX96, Math.Rounding.Floor);
  425  
  426          if (shareBalance > ownerShareBalance) {
  427              return ownerShareBalance;
  428          } else {
  429              return shareBalance;
  430          }
  431      }
  432
```

`vault/V4Vault.sol` lines 1211-1246

```solidity
 1211          returns (uint256 assets, uint256 shares)
 1212      {
 1213          (uint256 newDebtExchangeRateX96, uint256 newLendExchangeRateX96) = _updateGlobalInterest();
 1214          _resetDailyLendIncreaseLimit(newLendExchangeRateX96, false);
 1215  
 1216          if (isShare) {
 1217              shares = amount;
 1218              assets = _convertToAssets(amount, newLendExchangeRateX96, Math.Rounding.Floor);
 1219          } else {
 1220              assets = amount;
 1221              shares = _convertToShares(amount, newLendExchangeRateX96, Math.Rounding.Ceil);
 1222          }
 1223  
 1224          // if caller has allowance for owners shares - may call withdraw
 1225          if (msg.sender != owner) {
 1226              _spendAllowance(owner, msg.sender, shares);
 1227          }
 1228  
 1229          (uint256 balance,) = _getBalanceAndReserves(newDebtExchangeRateX96, newLendExchangeRateX96);
 1230          if (balance < assets) {
 1231              revert InsufficientLiquidity();
 1232          }
 1233  
 1234          // fails if not enough shares
 1235          _burn(owner, shares);
 1236          SafeERC20.safeTransfer(IERC20(asset), receiver, assets);
 1237  
 1238          // when amounts are withdrawn - they may be deposited again
 1239          dailyLendIncreaseLimitLeft = dailyLendIncreaseLimitLeft + assets;
 1240          // a withdrawal unwinds today's inflow first; supply that was already settled shrinks the bounds at once
 1241          uint256 inflow = dailyLendNetInflow;
 1242          dailyLendNetInflow = assets < inflow ? inflow - assets : 0;
 1243  
 1244          emit Withdraw(msg.sender, receiver, owner, assets, shares);
 1245      }
 1246
```

`vault/V4Vault.sol` lines 1317-1330

```solidity
 1317  
 1318      // checks how much balance is available
 1319      function _getBalanceAndReserves(uint256 debtExchangeRateX96, uint256 lendExchangeRateX96)
 1320          internal
 1321          view
 1322          returns (uint256 balance, uint256 reserves)
 1323      {
 1324          balance = Currency.wrap(asset).balanceOfSelf();
 1325          uint256 debt = _convertToAssets(debtSharesTotal, debtExchangeRateX96, Math.Rounding.Ceil);
 1326          uint256 lent = _convertToAssets(totalSupply(), lendExchangeRateX96, Math.Rounding.Ceil);
 1327          reserves = balance + debt > lent ? balance + debt - lent : 0;
 1328      }
 1329  
 1330      // removes the liquidation share from the position and pays it out
```

**Exploit steps**

1. Configure the vault with an ERC20 whose balance rebases, and have lenders deposit assets and borrowers draw against collateral.
2. Trigger a negative rebase while the vault has outstanding lender shares or debt.
3. Call `maxWithdraw`, `maxRedeem`, or `withdraw` for a lender. The raw balance-based liquidity calculation is now lower than the share liability, so the lender cannot withdraw the amount represented by its shares.
4. The remaining lenders and the protocol absorb the balance shortfall; no vault accounting state records or compensates for the rebase.

---

<a id="f21"></a>

### 21. [LOW] Hook auto-lend custody accounting is incompatible with rebasing ERC4626 share tokens

- **Location:** `hook/RevertHookActionBase.sol:452-462 and hook/RevertHookAutoLendActions.sol:327-355, 501-512`
- **Found by:** external_calls#1
- **Judge's note:** 1 pass(es): external_calls#1. Condition: An ERC4626 share token used for auto-lend custody rebases. custodiedShares records a nominal share amount while sweep calculations use the live balance. Positive rebases can be treated as sweepable funds and negative rebases can make recorded shares unrecoverable; this depends on exotic rebasing behavior.

**Description**

The hook reserves a nominal number of ERC4626 shares in `_custodiedShares`, while `_sweepableBalance` uses the live share-token balance minus that fixed reservation. If the ERC4626 share token rebases, the live balance can diverge from the recorded share count. Any positive rebase becomes an apparent unreserved balance and is swept to the beneficiary of whichever hook action next handles that pool currency; a negative rebase leaves the hook unable to redeem the recorded share amount.

**Impact**

A rebasing share-token gain belonging to existing auto-lend positions can be transferred to an unrelated position owner who triggers a hook action, while the original position retains only its nominal recorded shares. A negative rebase can make `redeem(state.autoLendShares, ...)` revert or return less than the recorded entitlement, locking or reducing users' auto-lend proceeds.

**Vulnerable code** (read from your files)

`hook/RevertHookActionBase.sol` lines 450-464

```solidity
  450      // ==================== Token Transfer Helpers ====================
  451  
  452      /// @notice Balance of `currency` the running action may treat as its own
  453      /// @dev Whole-balance accounting (see the sweep helpers below) minus the ERC4626 shares the
  454      ///      hook custodies for auto-lend positions when `currency` is such a share token. A pool
  455      ///      whose currency is a registered lend vault's share token can therefore never pay another
  456      ///      position's shares out as fees or leftovers (M-01).
  457      function _sweepableBalance(Currency currency) internal view returns (uint256 amount) {
  458          amount = currency.balanceOfSelf();
  459          uint256 custodied = _custodiedShares[Currency.unwrap(currency)];
  460          if (custodied != 0) {
  461              amount = amount > custodied ? amount - custodied : 0;
  462          }
  463      }
  464
```

`hook/RevertHookAutoLendActions.sol` lines 325-357

```solidity
  325          }
  326  
  327          address depositToken = NativeAssetLib.wrapIfNative(weth, lendCurrency, lendAmount);
  328  
  329          SafeERC20.forceApprove(IERC20(depositToken), address(lendVault), lendAmount);
  330          try lendVault.deposit(lendAmount, address(this)) returns (uint256 shares) {
  331              if (shares == 0) {
  332                  SafeERC20.forceApprove(IERC20(depositToken), address(lendVault), 0);
  333                  // A zero-share deposit must not have taken the assets. Measure what the running
  334                  // action may treat as its own: the raw balance would also count ERC4626 shares the
  335                  // hook custodies for other auto-lend positions when the pool currency is such a
  336                  // share token, and the restore below would then rebuild this position out of them.
  337                  if (_sweepableBalance(Currency.wrap(depositToken)) < lendAmount) {
  338                      revert InvalidConfig();
  339                  }
  340                  NativeAssetLib.unwrapIfNative(weth, lendCurrency, lendAmount);
  341                  _restoreAutoLendPosition(
  342                      tokenId, poolKey, positionInfo, currency0, currency1, amount0, amount1, owner, isUpperTrigger
  343                  );
  344                  emit HookAutoLendFailed(address(lendVault), lendCurrency, abi.encodeWithSignature("InvalidConfig()"));
  345                  emit HookActionFailed(tokenId, Mode.AUTO_LEND);
  346                  return;
  347              }
  348  
  349              PositionState storage state = _positionStates[tokenId];
  350              state.autoLendShares = shares;
  351              _custodiedShares[address(lendVault)] += shares;
  352              state.autoLendToken = tokenAddress;
  353              state.autoLendAmount = lendAmount;
  354              state.autoLendVault = address(lendVault);
  355  
  356              _sendLeftoverTokens(tokenId, currency0, currency1, owner);
  357              _removeAutoLendDepositTrigger(tokenId, poolKey, positionInfo, !isUpperTrigger);
```

`hook/RevertHookAutoLendActions.sol` lines 499-514

```solidity
  499      }
  500  
  501      /// @notice Resets the auto-lend state for a position
  502      /// @dev Every caller has already redeemed the recorded shares, so the custody total drops with
  503      ///      the position's record (see RevertHookState._custodiedShares).
  504      function _resetAutoLendState(uint256 tokenId) internal {
  505          PositionState storage state = _positionStates[tokenId];
  506          uint256 custodied = _custodiedShares[state.autoLendVault];
  507          uint256 shares = state.autoLendShares;
  508          _custodiedShares[state.autoLendVault] = custodied > shares ? custodied - shares : 0;
  509          state.autoLendShares = 0;
  510          state.autoLendToken = address(0);
  511          state.autoLendAmount = 0;
  512          state.autoLendVault = address(0);
  513      }
  514
```

**Exploit steps**

1. Configure an ERC4626 auto-lend vault whose share token has rebasing balances, and configure a hook position whose pool uses that share token as a currency.
2. Trigger auto-lend deposit so the hook records the returned shares in `autoLendShares` and increments `_custodiedShares[vault]` by that nominal amount.
3. Cause the share token to positively rebase, increasing the hook's live share balance without changing `_custodiedShares`.
4. Execute another hook action involving that currency, such as an auto-range or collection flow. `_sweepableBalance` treats the rebasing surplus as unreserved and sends it to that action's beneficiary.
5. The original auto-lend position later redeems only its recorded share amount and does not receive the surplus that was swept by the unrelated action.

---

<a id="f22"></a>

### 22. [LOW] Fee-on-transfer collateral can overcredit LiquidationEscrow and consume other beneficiaries' funds

- **Location:** `vault/V4Vault.sol:1389-1398`
- **Found by:** external_calls#2, adversarial#2
- **Judge's note:** 2 pass(es): external_calls#2, adversarial#2. Condition: Liquidation collateral is a fee-on-transfer token and the owner transfer falls back to LiquidationEscrow. The vault credits the escrow with the nominal remainder without checking the escrow's actual balance increase. The beneficiary's claim can then be underfunded or consume tokens backing other claims.

**Description**

When direct surplus delivery fails, `_payLiquidationProceeds` transfers `remainder` to `liquidationEscrow` and then calls `liquidationEscrow.credit(token, owner, remainder)`. It never checks how many tokens the escrow actually received. A fee-on-transfer or recipient-sensitive collateral token can cause the escrow to receive less than `remainder` while the escrow records the full amount as claimable.

**Impact**

The beneficiary's claim can become permanently unclaimable because the escrow lacks the credited amount. If the escrow has other claimable balances for the same token, the overcredited beneficiary can claim against those balances, draining funds belonging to other liquidation beneficiaries or causing their claims to revert.

**Vulnerable code** (read from your files)

`vault/V4Vault.sol` lines 1387-1400

```solidity
 1387              currency.transfer(recipient, share);
 1388          }
 1389          if (remainder > 0) {
 1390              address token = Currency.unwrap(currency);
 1391              if (currency.isAddressZero()) {
 1392                  weth.deposit{value: remainder}();
 1393                  token = address(weth);
 1394              }
 1395              if (!_tryTransfer(token, owner, remainder)) {
 1396                  SafeERC20.safeTransfer(IERC20(token), address(liquidationEscrow), remainder);
 1397                  liquidationEscrow.credit(token, owner, remainder);
 1398              }
 1399          }
 1400      }
```

**Exploit steps**

1. Use a collateral token whose transfer to the escrow charges a transfer fee or otherwise delivers fewer tokens than requested, while transfer to the loan owner is rejected or otherwise causes `_tryTransfer` to fail.
2. Create or control a vault loan whose liquidation generates owner surplus in that token.
3. Liquidate the loan so `_payLiquidationProceeds` sends the owner surplus to `LiquidationEscrow`.
4. The escrow receives less than `remainder`, but `credit(token, owner, remainder)` records the full amount.
5. Claim the credited amount; the claim either reverts due to insufficient escrow balance or consumes tokens backing other beneficiaries' claims.

---

<a id="f23"></a>

### 23. [LOW] Oracle zero tolerances can freeze valuation, repayment, and liquidation

- **Location:** `oracle/V4Oracle.sol:setMaxPoolPriceDifference() and setTokenConfig()`
- **Found by:** admin_config#1, admin_config#2
- **Judge's note:** 2 pass(es): admin_config#1, admin_config#2. Condition: A trusted administrator sets zero pool-price tolerance, zero feed age, or selects an oracle mode whose source is not configured. These setters permit configurations that make normal spot/oracle differences, next-block feed reads, or the selected source revert. The resulting valuation and vault-operation freeze requires an administrator misconfiguration rather than an attacker.

**Description**

setMaxPoolPriceDifference() accepts zero without validation. _loadPositionState() passes this value to _requireMaxDifference(), where any nonzero spot/oracle deviation causes a revert. setTokenConfig() likewise accepts maxFeedAge == 0, requiring a feed update in the current block for future reads.

**Impact**

A live pool with ordinary nonzero spot deviation becomes unvaluatable. V4Vault loanInfo(), health checks, repayment, borrowing, and liquidation can all revert until governance restores the parameter; a zero feed age can produce the same liveness failure on the next block.

**Vulnerable code** (read from your files)

`oracle/V4Oracle.sol` lines 485-544

```solidity
  485      function setTokenConfig(
  486          address token,
  487          AggregatorV3Interface feed,
  488          uint32 maxFeedAge,
  489          IUniswapV3Pool twapPool,
  490          address twapTokenAlias,
  491          uint32 twapSeconds,
  492          Mode mode,
  493          uint16 maxDifference
  494      ) external onlyOwner {
  495          if (!_isValidMode(mode) || address(feed) == address(0)) {
  496              revert InvalidConfig();
  497          }
  498          _requireBoundedSupply(token);
  499  
  500          uint8 feedDecimals = feed.decimals();
  501          uint8 tokenDecimals = address(token) == address(0) ? 18 : IERC20Metadata(token).decimals();
  502          address effectiveTwapToken = twapTokenAlias == address(0) && token != address(0) ? token : twapTokenAlias;
  503          // The TWAP leg is read in the alias's raw unit and applied to the token's, so the alias must carry
  504          // the token's decimals; the token itself as its own alias has them by definition (V4LE-147).
  505          if (
  506              effectiveTwapToken != address(0) && effectiveTwapToken != token
  507                  && IERC20Metadata(effectiveTwapToken).decimals() != tokenDecimals
  508          ) {
  509              revert InvalidConfig();
  510          }
  511  
  512          bool twapTokenIsToken0;
  513          if (_usesTWAP(mode)) {
  514              if (effectiveTwapToken == address(0)) {
  515                  revert InvalidConfig();
  516              }
  517              // @custom:accepted-risk AUDIT-ACCEPTED-ORACLE-ZERO-TWAP-SPOT
  518              // twapSeconds == 0 is intentionally allowed and makes the reference read the pool's slot0
  519              // spot (v3-like), see _getReferencePoolPriceX96 and testZeroTwapWindowUsesPoolSpotLikeV3.
  520              // The owner opts into this per token; spot is manipulable within a block, so it must only be
  521              // configured for references where that is acceptable. A non-zero window is required otherwise (M-6b).
  522              twapTokenIsToken0 = _validateTWAPPool(twapPool, effectiveTwapToken);
  523          } else if (address(twapPool) != address(0)) {
  524              if (effectiveTwapToken == address(0)) {
  525                  revert InvalidConfig();
  526              }
  527              twapTokenIsToken0 = _validateTWAPPool(twapPool, effectiveTwapToken);
  528          }
  529  
  530          TokenConfig memory config = TokenConfig(
  531              feed,
  532              maxFeedAge,
  533              feedDecimals,
  534              tokenDecimals,
  535              twapSeconds,
  536              twapPool,
  537              effectiveTwapToken,
  538              twapTokenIsToken0,
  539              mode,
  540              maxDifference
  541          );
  542  
  543          feedConfigs[token] = config;
  544          emit TokenConfigUpdated(token, config);
       ...
```

`oracle/V4Oracle.sol` lines 570-573

```solidity
  570      function setMaxPoolPriceDifference(uint16 _maxPoolPriceDifference) external onlyOwner {
  571          maxPoolPriceDifference = _maxPoolPriceDifference;
  572          emit SetMaxPoolPriceDifference(_maxPoolPriceDifference);
  573      }
```

**Exploit steps**

1. Ensure a live collateral position's V4 spot price differs from its oracle-derived price by any positive amount.
2. Have the oracle owner call setMaxPoolPriceDifference(0).
3. Call V4Oracle.getValue(), V4Vault.loanInfo(), or a vault repay/liquidate operation for the position.
4. The oracle's deviation check reverts because the allowed difference is zero.

---

<a id="f24"></a>

### 24. [LOW] Removing a live hook fee quoter bricks valuation of all positions using that hook

- **Location:** `oracle/V4Oracle.sol:setHookFeeQuoter and _feeObligation`
- **Found by:** admin_config#1, admin_config#2
- **Judge's note:** 2 pass(es): admin_config#1, admin_config#2. Condition: Governance clears the fee quoter for a nonzero hook. The oracle rejects every valuation of a position using that hook when its quoter is zero. This can freeze dependent operations, but only after a trusted administrator removes a required configuration.

**Description**

setHookFeeQuoter allows a nonzero hook's quoter to be set to address(0). For every hooked position, _feeObligation then reverts with HookFeeQuoterNotConfigured whenever the position is valued.

**Impact**

All live positions using the affected hook become unpriceable. Debt-bearing positions cannot be reliably checked or liquidated, and oracle-dependent vault operations fail, until the quoter is restored.

**Vulnerable code** (read from your files)

`oracle/V4Oracle.sol` lines 215-221

```solidity
  215      function setHookFeeQuoter(address hook, address quoter) external onlyOwner {
  216          if (quoter != address(0) && quoter != address(this) && IPositionFeeQuoter(quoter).hook() != hook) {
  217              revert InvalidFeeQuoter();
  218          }
  219          hookFeeQuoters[hook] = quoter;
  220          emit SetHookFeeQuoter(hook, quoter);
  221      }
```

`oracle/V4Oracle.sol` lines 223-239

```solidity
  223      function _feeObligation(PositionState memory state, uint128 fees0, uint128 fees1)
  224          internal view returns (uint256 owed0, uint256 owed1)
  225      {
  226          address hook = address(state.poolKey.hooks);
  227          if (hook == address(0)) return (0,0);
  228          address quoter = hookFeeQuoters[hook];
  229          if (quoter == address(0)) revert HookFeeQuoterNotConfigured(hook);
  230          if (quoter == address(this)) return (0,0);
  231          (owed0, owed1) = IPositionFeeQuoter(quoter).quoteProtocolFees(state.tokenId,fees0,fees1);
  232          // The hook takes its whole obligation in the fee-first INCREASE(0) of every removal (a remainder
  233          // reverts with ProtocolFeesUnsettled) and narrows the take with SafeCast.toInt128, so an obligation
  234          // at or beyond 2^127 blocks every decrease of the position. Like fees and principal it is reported
  235          // instead of netted, which would have left the other currency counted as collateral (V4LE-113).
  236          if (owed0 >= V4_SETTLEMENT_BOUND || owed1 >= V4_SETTLEMENT_BOUND) {
  237              revert SettlementBoundExceeded();
  238          }
  239      }
```

**Exploit steps**

1. Deposit a position using a nonzero hook into V4Vault and configure its hook fee quoter.
2. The owner calls setHookFeeQuoter(theHook, address(0)) while the position remains live.
3. Call V4Oracle.getValue or V4Vault.loanInfo for the position.
4. The oracle reaches _feeObligation and reverts because the hook has no configured quoter.

---

<a id="f25"></a>

### 25. [LOW] Removing a hook from the vault allowlist can orphan its automation during remint

- **Location:** `vault/V4Vault.sol:setHookAllowList and _migrateHookState`
- **Found by:** admin_config#1, admin_config#2
- **Judge's note:** 2 pass(es): admin_config#1, admin_config#2. Condition: A live hook is removed from the vault allowlist before all positions using it are unwound. _migrateHookState returns without invoking the old hook when it is no longer allowlisted, leaving automation and carried state on the retired token during a later remint. The trigger is a trusted-admin configuration mistake.

**Description**

_migrateHookState returns immediately when hookAllowList[oldHook] is false. The allowlist setter can disable an old hook while positions using it are still live. If such a position is later transformed into a replacement using another allowlisted hook, the vault moves the loan but skips the old hook's migration callback.

**Impact**

The replacement NFT receives no migrated configuration, swap protection, carried protocol-fee state, or triggers. The old token's state is left behind while the live loan is attached to the new token, so the replacement can lose its configured automation and protection.

**Vulnerable code** (read from your files)

`vault/V4Vault.sol` lines 1152-1155

```solidity
 1152      function setHookAllowList(address hook, bool isAllowed) external onlyOwner {
 1153          hookAllowList[hook] = isAllowed;
 1154          emit SetHookAllowList(hook, isAllowed);
 1155      }
```

`vault/V4Vault.sol` lines 1726-1737

```solidity
 1726      function _migrateHookState(address loanOwner, uint256 oldTokenId, uint256 newTokenId) internal {
 1727          (PoolKey memory oldPoolKey,) = positionManager.getPoolAndPositionInfo(oldTokenId);
 1728          address oldHook = address(oldPoolKey.hooks);
 1729          if (oldHook == address(0) || !hookAllowList[oldHook]) {
 1730              return;
 1731          }
 1732          (PoolKey memory newPoolKey,) = positionManager.getPoolAndPositionInfo(newTokenId);
 1733          if (oldHook == address(newPoolKey.hooks) && transformApprovals[loanOwner][oldTokenId][oldHook]) {
 1734              transformApprovals[loanOwner][newTokenId][oldHook] = true;
 1735          }
 1736          IRemintMigrationHook(oldHook).migrateVaultPosition(oldTokenId, newTokenId);
 1737      }
```

**Exploit steps**

1. Deposit a position using oldHook into the vault and configure active automation on oldHook.
2. The vault owner calls setHookAllowList(oldHook, false), while another replacement hook remains allowlisted.
3. Use an approved transformer to remint the position into a pool using the other hook.
4. During transform, _migrateHookState sees oldHook is no longer allowlisted and returns without calling oldHook.migrateVaultPosition.
5. The vault records the loan under the replacement token, but the replacement has no oldHook automation state or triggers.

---

<a id="f26"></a>

### 26. [LOW] Fee recipients can be configured to contracts with no recovery path

- **Location:** `hook/HookFeeController.sol:setProtocolFeeRecipient(), HookAuctionController.sol:configurePool(), and HookLeaseController.sol:configurePool()`
- **Found by:** admin_config#1, admin_config#2
- **Judge's note:** 2 pass(es): admin_config#1, admin_config#2. Condition: A trusted administrator configures a contract fee recipient that cannot receive native ETH, hold tokens, or call the relevant claim function. Recipient setters do not establish a recovery or capability requirement. Direct-send fees can revert or become stuck, while pull-based auction and lease fees can accumulate under an address that cannot claim them.

**Description**

Recipient validation rejects zero and several system addresses but does not require a recoverable recipient or provide a sweep/migration path. HookFeeController sends fees directly, while the auction and lease controllers credit protocolFeesAccrued under the configured recipient address and only that address can claim.

**Impact**

If governance configures a contract that cannot withdraw ERC20 tokens or call claimProtocolFees(), all future direct-send fees or pull-based protocol fees assigned to that address are permanently stranded. Changing the recipient only redirects future fees and does not recover the old balance.

**Vulnerable code** (read from your files)

`hook/HookFeeController.sol` lines 104-109

```solidity
  104      function setProtocolFeeRecipient(address newProtocolFeeRecipient) external {
  105          _checkOwner();
  106          _validateProtocolFeeRecipient(newProtocolFeeRecipient);
  107          _protocolFeeRecipient = newProtocolFeeRecipient;
  108          emit SetProtocolFeeRecipient(newProtocolFeeRecipient);
  109      }
```

`hook/HookAuctionController.sol` lines 399-457

```solidity
  399      function configurePool(PoolKey calldata key, PoolAuctionConfig memory config) external {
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

`hook/HookLeaseController.sol` lines 510-569

```solidity
  510      function configurePool(PoolKey calldata key, PoolLeaseConfig memory config) external {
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

1. Deploy or select a contract recipient that has no token withdrawal function and cannot call the controller's claim function.
2. Configure that address using setProtocolFeeRecipient() or as protocolFeeRecipient in an auction/lease pool configuration.
3. Generate hook swap, auto-lend, auction, or lease protocol fees.
4. Observe that direct fees are held by the recipient contract or pull fees are keyed to its address, with no controller recovery function available.

---

<a id="f27"></a>

### 27. [LOW] Vault registries are append-only and accept arbitrary non-vault addresses

- **Location:** `hook/RevertHookBase.sol:setVault() and vault/transformers/Transformer.sol:setVault()`
- **Found by:** admin_config#1
- **Judge's note:** 1 pass(es): admin_config#1. Condition: A trusted administrator registers an EOA or unrelated contract as a vault. Vault registries accept arbitrary addresses and cannot remove them. Later code may treat the address as an IVault and revert, but the condition is an administrator registration error.

**Description**

Both setters only set vaults[address] = true; neither validates that the address is an actual vault nor provides a removal path. Later owner-resolution and caller-validation code treats any registered address as an IVault and calls ownerOf(), transformedTokenId(), or transform() on it.

**Impact**

A mistaken registration of an EOA or unrelated contract permanently classifies positions held by that address as vault-owned. Hook configuration, auto-collection, position-owner resolution, and transformer execution can then revert, and the admin cannot repair the registry entry. The affected owner must move NFTs to another address as a workaround.

**Vulnerable code** (read from your files)

`hook/RevertHookBase.sol` lines 78-80

```solidity
   78      function setVault(address vault) external payable onlyOwner {
   79          _setVault(vault);
   80      }
```

`vault/transformers/Transformer.sol` lines 22-25

```solidity
   22      function setVault(address _vault) external onlyOwner {
   23          emit VaultSet(_vault);
   24          vaults[_vault] = true;
   25      }
```

**Exploit steps**

1. Have the hook or transformer owner call setVault(unrelatedAddress), where unrelatedAddress is an EOA or contract that does not implement the vault interface.
2. Hold a live position NFT at that address.
3. Call a path that resolves the position owner, such as RevertHook.setPositionConfig(), AutoCollect.autoCollect(), or an automator configuration path.
4. The code sees the address as a registered vault and performs an IVault call that reverts; because there is no unsetVault function, the classification cannot be removed.

---

<a id="f28"></a>

### 28. [LOW] An unbounded recovery period can disable borrowing for years

- **Location:** `oracle/V4Oracle.sol:setRecoveryPeriod`
- **Found by:** admin_config#2
- **Judge's note:** 1 pass(es): admin_config#2. Condition: A trusted administrator sets an excessively large recovery period. The uint32 recovery period is not bounded, so borrowing and risk-increasing actions can be disabled for decades. No unprivileged attacker can create this state.

**Description**

setRecoveryPeriod accepts any uint32 value without an upper bound. After an L2 sequencer restart, validateBorrow requires elapsed time to be at least recoveryPeriods[token] in _requireRecoveredToken.

**Impact**

Setting a large recovery period can prevent new borrowing and risk-increasing transformations for the affected token for up to approximately 136 years. This is a recoverable but protocol-wide denial of service for the token's collateral markets.

**Vulnerable code** (read from your files)

`oracle/V4Oracle.sol` lines 129-132

```solidity
  129      function setRecoveryPeriod(address token, uint32 period) external onlyOwner {
  130          recoveryPeriods[token] = period;
  131          emit SetRecoveryPeriod(token, period);
  132      }
```

**Exploit steps**

1. Have live positions or markets that use a token with an uptime-feed sequencer restart check.
2. The owner calls setRecoveryPeriod(token, type(uint32).max).
3. After a sequencer restart, attempt borrow or any operation that calls validateBorrow.
4. The oracle reverts with SourceNotRecovered until the configured period expires or governance changes the setting.

---

<a id="f29"></a>

### 29. [LOW] Liquidation eligibility and collateral sizing use different oracle snapshots

- **Location:** `vault/V4Vault.sol:liquidate and _sendPositionValue`
- **Found by:** temporal_staleness#1
- **Judge's note:** 1 pass(es): temporal_staleness#1. Condition: The vault asset has a transfer callback or other reentrant behavior that changes oracle or pool state during liquidation. Liquidation decides eligibility before transferring the payment but reloads oracle and pool state when sizing the collateral payout. A callback-capable token can make those two valuations differ, but the exploit requires exotic token behavior.

**Description**

liquidate first reads live debt, fullValue, and collateralValue through _checkLoanIsHealthy and uses them to decide liquidation and calculate liquidationValue/liquidatorCost. It then performs the external asset transferFrom at lines 958-961 before calling _sendPositionValue. _sendPositionValue calls oracle.getLiquidityForValue again, which reloads the position, pool state, fees, and oracle sources. There is no snapshot binding the later liquidity sizing to the values used for the liquidation decision. If the vault asset implements a transfer callback, that callback can execute before _sendPositionValue and change a spot-based TWAP source, pool state, or fee state.

**Impact**

Under a reachable reentrant-token or spot-TWAP configuration, the liquidation can be authorized using one valuation and size the collateral payout using another. Depending on the direction of the change, this can over-liquidate collateral, leave insufficient collateral for the recorded debt settlement, or produce an economically incorrect liquidator/owner split.

**Vulnerable code** (read from your files)

`vault/V4Vault.sol` lines 908-967

```solidity
  908      function liquidate(LiquidateParams calldata params) external override returns (uint256 amount0, uint256 amount1) {
  909          // liquidation is not allowed during transformer mode
  910          if (transformedTokenId != 0) {
  911              revert TransformNotAllowed();
  912          }
  913          if (liquidatingTokenId != 0 && liquidatingTokenId == params.tokenId) {
  914              revert Reentrancy();
  915          }
  916  
  917          // The reserve-backed branch of _calculateLiquidation charges the liquidator less than the debt and
  918          // socializes the rest, a subsidy meant for an independent liquidator. A borrower must not collect
  919          // it on their own loan, neither directly nor by naming themselves as the collateral recipient
  920          // (the flash-loan helper path). A second address remains possible; that residual is a property of
  921          // the subsidy design, this closes the documented direct paths.
  922          address loanOwner = tokenOwner[params.tokenId];
  923          if (msg.sender == loanOwner || params.recipient == loanOwner) {
  924              revert Unauthorized();
  925          }
  926  
  927          LiquidateState memory state;
  928  
  929          (state.newDebtExchangeRateX96, state.newLendExchangeRateX96) = _updateGlobalInterest();
  930  
  931          _resetDailyDebtIncreaseLimit(state.newLendExchangeRateX96, false);
  932  
  933          uint256 debtShares = loans[params.tokenId].debtShares;
  934  
  935          state.debt = _convertToAssets(debtShares, state.newDebtExchangeRateX96, Math.Rounding.Ceil);
  936  
  937          // @custom:accepted-risk AUDIT-ACCEPTED-ORACLE-LIQUIDATION-LIVENESS
  938          // Liquidation intentionally depends on live oracle data. Stale or missing
  939          // feeds revert here until governance refreshes feed configuration.
  940          (state.isHealthy, state.fullValue, state.collateralValue, state.feeValue,,) =
  941              _checkLoanIsHealthy(params.tokenId, state.debt);
  942          if (state.isHealthy) {
  943              revert NotLiquidatable();
  944          }
  945  
  946          (state.liquidationValue, state.liquidatorCost, state.reserveCost) =
  947              _calculateLiquidation(state.debt, state.fullValue, state.collateralValue);
  948  
  949          // calculate reserve (before transfering liquidation money - otherwise calculation is off)
  950          if (state.reserveCost > 0) {
  951              state.missing = _handleReserveLiquidation(
  952                  state.reserveCost, state.newDebtExchangeRateX96, state.newLendExchangeRateX96
  953              );
  954          }
  955  
  956          liquidatingTokenId = params.tokenId;
  957  
  958          if (state.liquidatorCost > 0) {
  959              // take value from liquidator
  960              SafeERC20.safeTransferFrom(IERC20(asset), msg.sender, address(this), state.liquidatorCost);
  961          }
  962  
  963          debtSharesTotal = debtSharesTotal - debtShares;
  964  
  965          dailyDebtIncreaseLimitLeft = dailyDebtIncreaseLimitLeft + state.debt;
  966  
  967          // remove debt from loan before external collateral payout callbacks
       ...
```

`vault/V4Vault.sol` lines 1332-1375

```solidity
 1332      function _sendPositionValue(LiquidateParams calldata params, LiquidateState memory state)
 1333          internal
 1334          returns (uint256 amount0, uint256 amount1)
 1335      {
 1336          // when the uncollected fees alone cover the liquidation value the oracle sizes no liquidity
 1337          // and the collected fees are split between liquidator and owner by value share
 1338          uint128 liquidity;
 1339          (liquidity, state.price0X96, state.price1X96, state.quotePriceX96) =
 1340              oracle.getLiquidityForValue(params.tokenId, asset, state.liquidationValue);
 1341          bool feesOnly = liquidity == 0;
 1342  
 1343          (uint256 received0, uint256 received1) = _decreaseLiquidity(
 1344              params.tokenId, liquidity, 0, 0, params.deadline, params.decreaseLiquidityHookData, address(this)
 1345          );
 1346  
 1347          // The quote (fullValue, feeValue, liquidationValue) is oracle-priced and taken before the removal,
 1348          // while the amounts that actually come out are settled at the live pool price (up to
 1349          // maxPoolPriceDifference away) and include whatever the pool hook credits to the position in its
 1350          // before-remove callback (an auction drip donated to in-range liquidity). Both can make the removal
 1351          // worth more than the quote at the oracle's own prices. The liquidator's share is what the quote
 1352          // authorizes: liquidationValue out of the value the removal was sized on, and never more than
 1353          // liquidationValue worth at oracle prices. Anything above stays with the loan owner. Receiving less
 1354          // (a hook skim, a pool price below the oracle) is the liquidator's risk, covered by the penalty; the
 1355          // split is applied to what was actually received so a skim is carried proportionally (L-02).
 1356          // The received amounts are valued with the oracle's raw prices, exactly as the oracle values the
 1357          // position: a per-leg price first rounded to Q96 in asset terms is zero for a leg worth less than
 1358          // one asset unit per raw unit, which would drop that leg from the cap and hand all of it to the
 1359          // liquidator (V4LE-104).
 1360          uint256 base = feesOnly ? state.feeValue : state.liquidationValue;
 1361          uint256 receivedValue = received0.mulDiv(state.price0X96, state.quotePriceX96)
 1362              + received1.mulDiv(state.price1X96, state.quotePriceX96);
 1363          if (receivedValue > base) {
 1364              base = receivedValue;
 1365          }
 1366          if (base > 0) {
 1367              amount0 = received0.mulDiv(state.liquidationValue, base);
 1368              amount1 = received1.mulDiv(state.liquidationValue, base);
 1369          }
 1370  
 1371          (Currency currency0, Currency currency1) = _getPositionTokens(params.tokenId);
 1372          address owner = tokenOwner[params.tokenId];
 1373          _payLiquidationProceeds(currency0, amount0, received0 - amount0, params.recipient, owner);
 1374          _payLiquidationProceeds(currency1, amount1, received1 - amount1, params.recipient, owner);
 1375      }
```

**Exploit steps**

1. Use a vault whose asset token performs a callback during transferFrom, and configure the oracle for a source that can change within the transaction, such as the explicitly permitted zero-second TWAP spot mode.
2. Call liquidate for a position that is unhealthy under the initial oracle read.
3. During the asset transferFrom at the start of liquidation, use the token callback to trade against the configured TWAP pool or otherwise alter the state used by the oracle.
4. After the callback returns, V4Vault calls _sendPositionValue, which invokes oracle.getLiquidityForValue using the changed state rather than the values used to compute liquidationValue.
5. The vault removes and distributes collateral according to the second valuation while retaining the first valuation's liquidation terms.

---

<a id="f30"></a>

### 30. [LOW] Q96 price conversion floors valid extreme ratios to zero

- **Location:** `oracle/V4Oracle.sol:_getReferenceTokenPriceX96/getPoolSqrtPriceX96 at lines 369-376 and _loadPositionState at lines 930-951`
- **Found by:** edge_case_boundary#1
- **Judge's note:** 1 pass(es): edge_case_boundary#1. Condition: The oracle price ratio is an extreme valid value below the Q96 raw-unit threshold. The oracle floors the price ratio before taking its square root, so an extremely small nonzero ratio can become zero and either revert in pool-price reads or clamp valuation to the minimum price boundary.

**Description**

The raw price ratio is converted with `FullMath.mulDiv(price0X96, Q96, price1X96)`, which floors before taking the square root. Any valid raw ratio below 1/Q96 becomes zero even though Uniswap's valid price domain extends down to approximately 2^-128. `getPoolSqrtPriceX96` then reverts because the computed sqrt price is below `MIN_SQRT_PRICE`, while position valuation clamps the same zero-derived sqrt price to `MIN_SQRT_PRICE`, materially changing the valuation.

**Impact**

Pools containing assets whose raw-unit price ratio is sufficiently small cannot be used by oracle-dependent automation, and position valuations can be systematically mispriced at the minimum tick boundary. This can cause incorrect collateral values, health checks, liquidation sizing, or permanent automation failures for otherwise valid low-value/high-decimal asset pairs.

**Vulnerable code** (read from your files)

`oracle/V4Oracle.sol` lines 363-380

```solidity
  363      function getPoolSqrtPriceX96(address token0, address token1) external view returns (uint160) {
  364          if (token0 == token1) {
  365              return SafeCast.toUint160(Q96);
  366          }
  367          _requireSequencerUp();
  368  
  369          (uint256 price0X96, uint256 chainlinkReferencePriceX96) = _getReferenceTokenPriceX96(token0, 0);
  370          (uint256 price1X96,) = _getReferenceTokenPriceX96(token1, chainlinkReferencePriceX96);
  371          uint256 sqrtPriceX96 = _sqrtPriceX96FromPriceX96(FullMath.mulDiv(price0X96, Q96, price1X96));
  372          // Callers use this value numerically (swap floors, oracle ticks), so a ratio outside the
  373          // sqrt-price domain is reported as such instead of surfacing as a SafeCast revert (above)
  374          // or a silent zero (below).
  375          if (sqrtPriceX96 < TickMath.MIN_SQRT_PRICE || sqrtPriceX96 > TickMath.MAX_SQRT_PRICE) {
  376              revert SqrtPriceOutOfRange();
  377          }
  378          // forge-lint: disable-next-line(unsafe-typecast)
  379          return uint160(sqrtPriceX96);
  380      }
```

`oracle/V4Oracle.sol` lines 589-648

```solidity
  589      function _getReferenceTokenPriceX96(address token, uint256 cachedChainlinkReferencePriceX96)
  590          internal
  591          view
  592          returns (uint256 priceX96, uint256 chainlinkReferencePriceX96)
  593      {
  594          if (token == referenceToken) {
  595              return (Q96, cachedChainlinkReferencePriceX96);
  596          }
  597  
  598          TokenConfig memory feedConfig = feedConfigs[token];
  599          Mode mode = feedConfig.mode;
  600  
  601          if (mode == Mode.NOT_SET) {
  602              revert NotConfigured();
  603          }
  604  
  605          uint256 verifyPriceX96;
  606          // A single-source read (or a two-source read whose deviation check is disabled) has no independent
  607          // price that would expose changed feed or token metadata, so the metadata cached at configuration
  608          // is re-checked against the live contracts; a verified two-source read fails closed on its own
  609          // (a 10^k mis-scaling always exceeds any representable maxDifference) and pays nothing.
  610          bool unverified = !_isTwoSourceMode(mode) || feedConfig.maxDifference == type(uint16).max;
  611          if (_usesChainlink(mode)) {
  612              uint256 chainlinkPriceX96 = _getChainlinkPriceX96(token, unverified);
  613              if (cachedChainlinkReferencePriceX96 == 0) {
  614                  chainlinkReferencePriceX96 = _getChainlinkPriceX96(referenceToken, unverified);
  615              } else {
  616                  chainlinkReferencePriceX96 = cachedChainlinkReferencePriceX96;
  617                  // The cached denominator comes from the other leg's read. When that was a verified
  618                  // two-source read it checked only the ratio of its two feeds, not the reference feed's own
  619                  // scale (a coordinated precision migration of both feeds passes it), so an unverified read
  620                  // re-checks the reference feed it divides by, cache or not (V4LE-112).
  621                  if (unverified) {
  622                      _requireReferenceFeedDecimals();
  623                  }
  624              }
  625              if (unverified) {
  626                  _requireTokenDecimals(referenceToken, referenceTokenDecimals);
  627                  _requireTokenDecimals(token, feedConfig.tokenDecimals);
  628              }
  629              uint256 referencePriceX96 =
  630                  _normalizeChainlinkPrice(feedConfig, chainlinkPriceX96, chainlinkReferencePriceX96);
  631  
  632              if (mode == Mode.TWAP_CHAINLINK_VERIFY) {
  633                  verifyPriceX96 = referencePriceX96;
  634              } else {
  635                  priceX96 = referencePriceX96;
  636              }
  637          }
  638  
  639          if (_usesTWAP(mode)) {
  640              // The TWAP leg is read in the alias's raw unit and applied to the token's: an unverified read
  641              // re-checks that both still carry the unit bound at configuration (V4LE-147). The token as its
  642              // own alias moves with itself and needs no check; in Chainlink-using modes the token was
  643              // checked above.
  644              if (unverified && feedConfig.twapTokenAlias != token) {
  645                  if (mode == Mode.TWAP) {
  646                      _requireTokenDecimals(token, feedConfig.tokenDecimals);
  647                  }
  648                  _requireTokenDecimals(feedConfig.twapTokenAlias, feedConfig.tokenDecimals);
       ...
```

`oracle/V4Oracle.sol` lines 902-957

```solidity
  902      function _loadPositionState(uint256 tokenId) internal view returns (PositionState memory state) {
  903          _requireSequencerUp();
  904          state.tokenId = tokenId;
  905  
  906          // Get position info from PositionManager
  907          (PoolKey memory poolKey, PositionInfo positionInfo) = positionManager.getPoolAndPositionInfo(tokenId);
  908  
  909          state.poolId = PoolIdLibrary.toId(poolKey);
  910          state.poolKey = poolKey;
  911  
  912          // Extract position data
  913          state.tickLower = PositionInfoLibrary.tickLower(positionInfo);
  914          state.tickUpper = PositionInfoLibrary.tickUpper(positionInfo);
  915  
  916          state.poolId = PoolIdLibrary.toId(poolKey);
  917          state.currency0 = poolKey.currency0;
  918          state.currency1 = poolKey.currency1;
  919          state.fee = poolKey.fee;
  920  
  921          // Get basic pool slot0 data (price, tick)
  922          (state.sqrtPriceX96, state.tick,,) = StateLibrary.getSlot0(poolManager, state.poolId);
  923  
  924          // Get price data from chainlink feeds
  925          (state.price0X96, state.cachedChainlinkReferencePriceX96) =
  926              _getReferenceTokenPriceX96(Currency.unwrap(state.currency0), state.cachedChainlinkReferencePriceX96);
  927          (state.price1X96,) =
  928              _getReferenceTokenPriceX96(Currency.unwrap(state.currency1), state.cachedChainlinkReferencePriceX96);
  929  
  930          // Check derived pool price for manipulation attacks
  931          uint256 derivedPoolPriceX96 = FullMath.mulDiv(state.price0X96, Q96, state.price1X96);
  932  
  933          // Current pool price
  934          uint256 priceX96 = _priceX96FromSqrtPriceX96(state.sqrtPriceX96);
  935          _requireMaxDifference(priceX96, derivedPoolPriceX96, maxPoolPriceDifference);
  936  
  937          // Derived sqrt price, used only to split the position's liquidity into token amounts.
  938          // That split saturates outside the position's tick range, and no range extends past the
  939          // TickMath bounds, so clamping the derived price to those bounds yields exactly the
  940          // amounts of the unclamped value. A live pool sitting at the price boundary with an
  941          // honest feed ratio a fraction of a percent higher still passes the deviation check but
  942          // overflows uint160 (MAX_SQRT_PRICE is within 0.01% of it); an unchecked cast would then
  943          // revert here and block valuation, health checks and liquidation of the position.
  944          uint256 derivedSqrtPriceX96 = _sqrtPriceX96FromPriceX96(derivedPoolPriceX96);
  945          if (derivedSqrtPriceX96 > TickMath.MAX_SQRT_PRICE) {
  946              derivedSqrtPriceX96 = TickMath.MAX_SQRT_PRICE;
  947          } else if (derivedSqrtPriceX96 < TickMath.MIN_SQRT_PRICE) {
  948              derivedSqrtPriceX96 = TickMath.MIN_SQRT_PRICE;
  949          }
  950          // forge-lint: disable-next-line(unsafe-typecast)
  951          state.derivedSqrtPriceX96 = uint160(derivedSqrtPriceX96);
  952  
  953          // Get position liquidity and previous fee growth data
  954          (state.liquidity, state.feeGrowthInside0LastX128, state.feeGrowthInside1LastX128) = StateLibrary.getPositionInfo(
  955              poolManager, state.poolId, address(positionManager), state.tickLower, state.tickUpper, bytes32(tokenId)
  956          );
  957      }
```

**Exploit steps**

1. Configure two supported tokens and feeds such that the normalized raw-unit price ratio is, for example, 2^-120, which is within Uniswap's valid price domain but below the Q96 conversion precision.
2. Call `getPoolSqrtPriceX96(token0, token1)` or trigger an automator path that uses it; the intermediate `mulDiv` returns zero and the function reverts with `SqrtPriceOutOfRange`.
3. Call `getValue` for a position in the same pair; `_loadPositionState` derives a zero price and clamps it to `MIN_SQRT_PRICE`, so the valuation is based on a different price than the configured oracle ratio.

---

<a id="f31"></a>

### 31. [LOW] Interest-rate parameters can be permanently floored to zero

- **Location:** `vault/InterestRateModel.sol:setValues at lines 97-115`
- **Found by:** edge_case_boundary#1
- **Judge's note:** 1 pass(es): edge_case_boundary#1. Condition: Governance configures a nonzero annual rate smaller than YEAR_SECS in Q64 units. setValues divides annual parameters by YEAR_SECS and stores the floor, so sufficiently small nonzero annual rates become permanently zero until governance updates them.

**Description**

Annual Q64 rate parameters are divided by `YEAR_SECS` using integer division and the floored values are stored permanently as per-second rates: `baseRatePerSecondX64 = baseRatePerYearX64 / YEAR_SECS`, and likewise for both multipliers. The function validates only upper bounds and accepts nonzero annual values smaller than `YEAR_SECS`, which all become zero.

**Impact**

A valid nonzero rate configuration can silently disable borrowing interest, supply interest, or both for every vault using the model until governance notices and updates the model. Borrowers can accrue no interest and lenders can receive no interest during the entire interval.

**Vulnerable code** (read from your files)

`vault/InterestRateModel.sol` lines 95-117

```solidity
   95      /// @param jumpMultiplierPerYearX64 Multiplier for utilization rate above kink multiplied by Q64
   96      /// @param _kinkX64 Kink percentage multiplied by Q64 (SafeCast to uint64 bounds it below Q64)
   97      function setValues(
   98          uint256 baseRatePerYearX64,
   99          uint256 multiplierPerYearX64,
  100          uint256 jumpMultiplierPerYearX64,
  101          uint256 _kinkX64
  102      ) public onlyOwner {
  103          if (
  104              baseRatePerYearX64 > MAX_BASE_RATE_X64 || multiplierPerYearX64 > MAX_MULTIPLIER_X64
  105                  || jumpMultiplierPerYearX64 > MAX_MULTIPLIER_X64
  106          ) {
  107              revert InvalidConfig();
  108          }
  109  
  110          baseRatePerSecondX64 = SafeCast.toUint64(baseRatePerYearX64 / YEAR_SECS);
  111          multiplierPerSecondX64 = SafeCast.toUint64(multiplierPerYearX64 / YEAR_SECS);
  112          jumpMultiplierPerSecondX64 = SafeCast.toUint64(jumpMultiplierPerYearX64 / YEAR_SECS);
  113          kinkX64 = SafeCast.toUint64(_kinkX64);
  114  
  115          emit SetValues(baseRatePerYearX64, multiplierPerYearX64, jumpMultiplierPerYearX64, _kinkX64);
  116      }
  117  }
```

**Exploit steps**

1. The model owner calls `setValues` with nonzero annual Q64 values below `YEAR_SECS`, for example `baseRatePerYearX64 = YEAR_SECS - 1`, `multiplierPerYearX64 = YEAR_SECS - 1`, and `jumpMultiplierPerYearX64 = YEAR_SECS - 1`.
2. All three stored per-second fields become zero due to integer division.
3. Create debt and supply in a vault using this model and advance time.
4. Calls to `getRatesPerSecondX64` and the vault's global-interest accrual return zero rates, so no interest is added until the configuration is corrected.

---

<a id="f32"></a>

### 32. [LOW] Auto-lend exact trigger boundaries are treated inconsistently

- **Location:** `automators/AutoLend.sol:_validateDepositTrigger at lines 471-480 and _validateWithdrawTrigger at lines 483-499`
- **Found by:** edge_case_boundary#1
- **Judge's note:** 1 pass(es): edge_case_boundary#1. Condition: The pool tick remains exactly on one of the standalone AutoLend trigger boundaries. Deposit and withdrawal checks use inconsistent strict and inclusive comparisons on opposite sides. Automation can therefore be skipped at an exact boundary until the price crosses and recrosses by another tick.

**Description**

The standalone auto-lend trigger checks use asymmetric strictness. A token0-side deposit requires `currentTick < tickLower - lowerTickZone`, so equality is rejected, while an upper-side deposit accepts equality with `>=`. For withdrawals, token0-lent positions accept equality at `tickLower - lowerTickZoneWithdraw`, but token1-lent positions reject equality at `tickUpper + upperTickZoneWithdraw` because of `if (currentTick >= ...) revert NotReady()`.

**Impact**

At the exact configured boundary, valid out-of-range or re-entry conditions are skipped depending on the side of the position. Capital can remain in the wrong strategy leg indefinitely while the price remains pinned at the boundary, causing missed LP exposure or delayed lending yield and making automation behavior dependent on a one-tick recross.

**Vulnerable code** (read from your files)

`automators/AutoLend.sol` lines 469-501

```solidity
  469      }
  470  
  471      function _validateDepositTrigger(PositionConfig memory config, int24 tickLower, int24 tickUpper, int24 currentTick)
  472          internal
  473          pure
  474          returns (bool isAbove)
  475      {
  476          isAbove = currentTick >= tickUpper + config.upperTickZone;
  477          bool isBelow = currentTick < tickLower - config.lowerTickZone;
  478          if (!isAbove && !isBelow) {
  479              revert NotReady();
  480          }
  481      }
  482  
  483      function _validateWithdrawTrigger(
  484          PositionConfig memory config,
  485          Currency currency0,
  486          address lentToken,
  487          int24 tickLower,
  488          int24 tickUpper,
  489          int24 currentTick
  490      ) internal pure returns (bool isToken0Lent) {
  491          isToken0Lent = lentToken == Currency.unwrap(currency0);
  492          if (isToken0Lent) {
  493              if (currentTick < tickLower - config.lowerTickZoneWithdraw) {
  494                  revert NotReady();
  495              }
  496          } else if (currentTick >= tickUpper + config.upperTickZoneWithdraw) {
  497              revert NotReady();
  498          }
  499      }
  500  
  501      function _resolveAutoLendVault(Currency idleToken) internal view returns (IERC4626 lendVault) {
```

**Exploit steps**

1. Configure an active auto-lend position with a zero or positive withdrawal zone and trigger it so token1 is lent.
2. Move the pool tick exactly to `tickUpper + upperTickZoneWithdraw`.
3. Call `withdraw`; `_validateWithdrawTrigger` reverts with `NotReady` even though the tick is exactly at the configured withdrawal boundary.
4. Likewise, for a token0-side deposit, place the tick exactly at `tickLower - lowerTickZone`; `deposit` rejects the transition because the lower check is strict.

---

<a id="f33"></a>

### 33. [LOW] Oracle accepts the invalid MAX_SQRT_PRICE sentinel

- **Location:** `oracle/V4Oracle.sol:363-379`
- **Found by:** edge_case_boundary#2
- **Judge's note:** 1 pass(es): edge_case_boundary#2. Condition: The derived oracle square-root price is exactly TickMath.MAX_SQRT_PRICE. getPoolSqrtPriceX96 accepts equality with the exclusive maximum sentinel, while downstream TickMath conversions reject it. This exact-boundary configuration can make oracle-based swap validation and automation revert.

**Description**

getPoolSqrtPriceX96 rejects values greater than TickMath.MAX_SQRT_PRICE but accepts equality: `if (sqrtPriceX96 < MIN_SQRT_PRICE || sqrtPriceX96 > MAX_SQRT_PRICE)`. Uniswap's TickMath domain requires sqrtPriceX96 to be strictly less than MAX_SQRT_PRICE. When the derived oracle ratio produces exactly MAX_SQRT_PRICE, this function returns an invalid boundary value. Downstream callers such as RevertHookActionBase._validateSwapPoolPrice pass it to TickMath.getTickAtSqrtPrice(), whose valid upper bound is exclusive, causing the action or trigger path to revert.

**Impact**

A valid-looking boundary oracle configuration or price ratio can make oracle-based swap validation and automation paths revert. Depending on the caller, this can block hook-managed swaps, immediate actions, and trigger execution until the oracle ratio moves away from the exact boundary.

**Vulnerable code** (read from your files)

`oracle/V4Oracle.sol` lines 361-381

```solidity
  361      /// @param token1 Token address to quote the price in (use address(0) for native ETH)
  362      /// @return priceX96 Price of token in quote token terms in X96
  363      function getPoolSqrtPriceX96(address token0, address token1) external view returns (uint160) {
  364          if (token0 == token1) {
  365              return SafeCast.toUint160(Q96);
  366          }
  367          _requireSequencerUp();
  368  
  369          (uint256 price0X96, uint256 chainlinkReferencePriceX96) = _getReferenceTokenPriceX96(token0, 0);
  370          (uint256 price1X96,) = _getReferenceTokenPriceX96(token1, chainlinkReferencePriceX96);
  371          uint256 sqrtPriceX96 = _sqrtPriceX96FromPriceX96(FullMath.mulDiv(price0X96, Q96, price1X96));
  372          // Callers use this value numerically (swap floors, oracle ticks), so a ratio outside the
  373          // sqrt-price domain is reported as such instead of surfacing as a SafeCast revert (above)
  374          // or a silent zero (below).
  375          if (sqrtPriceX96 < TickMath.MIN_SQRT_PRICE || sqrtPriceX96 > TickMath.MAX_SQRT_PRICE) {
  376              revert SqrtPriceOutOfRange();
  377          }
  378          // forge-lint: disable-next-line(unsafe-typecast)
  379          return uint160(sqrtPriceX96);
  380      }
  381
```

**Exploit steps**

1. Configure token price sources whose normalized ratio makes _sqrtPriceX96FromPriceX96() return exactly TickMath.MAX_SQRT_PRICE.
2. Call V4Oracle.getPoolSqrtPriceX96() for that pair; the `>` check accepts the boundary and returns MAX_SQRT_PRICE.
3. Trigger a hook action or swap validation that calls RevertHookActionBase._validateSwapPoolPrice().
4. The validator calls TickMath.getTickAtSqrtPrice() with MAX_SQRT_PRICE, which is outside the strict valid domain and reverts, preventing the action.

---

## Rejected by the judge

Kept for the record: check these if you disagree.

- **Native auto-lend withdrawals unwrap only net proceeds and strand the protocol fee** (`hook/RevertHookAutoLendActions.sol:269-290 and 389-413`): The code does not strand the protocol fee: hook auto-lend withdrawal unwraps the gross redeemed amount, and force-exit ignores the net return while also unwrapping the gross amount before sending the fee.
- **Partial AutoLend redemption strands residual shares on the old NFT** (`automators/AutoLend.sol:withdraw()`): The old NFT remains owned by the position owner, not AutoLend, when a residual redemption leaves state behind. forceExit authorizes the current NFT owner and can recover the residual shares.
- **Hook auto-lend force exit cannot recover non-redeemable ERC4626 shares** (`hook/RevertHookAutoLendActions.sol:autoLendForceExit at lines 269-290`): The current force-exit implementation uses maxRedeem to redeem only currently available shares and transfers residual shares directly to the owner. It therefore does not require full redemption or strand shares behind a withdrawal limit.
