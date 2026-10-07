# Audit report: v4lend

_2026-10-07 · pipeline `lenses-judged` · model `openai/gpt-5.6-luna`_

> These findings and proofs of concept were written by a model. Nothing in this report has been compiled, run or reviewed by a person. Confirm every finding against the code before relying on it, and run every PoC before trusting it.

**Scope:** `/home/tigefrake/Documents/Web3/Contests/Cantina/v4lend/src`
**Findings:** 21 (2 high, 13 medium, 6 low)

## Summary

| # | Severity | Title | Location | PoC |
|---|---|---|---|---|
| 1 | high | [Unrestricted flash callback enables borrower self-liquidation](#f1) | `vault/liquidation/FlashloanLiquidator.sol:96-150` | - |
| 2 | high | [Borrowers can sybil-liquidate their own loans and capture the liquidation subsidy](#f2) | `vault/V4Vault.sol:922-924 and vault/V4Vault.sol:1445-1490` | - |
| 3 | medium | [Reminting resets hook fee-accounting checkpoints and grants a fee-free collection period](#f3) | `hook/RevertHookActionBase.sol:134-146; hook/RevertHookMigrationActions` | - |
| 4 | medium | [Transform approvals survive collateral removal and become active after redeposit](#f4) | `vault/V4Vault.sol:592-606, 999-1013` | - |
| 5 | medium | [AutoExit cannot settle debt for native-pool positions backed by a WETH vault](#f5) | `automators/AutoExit.sol:175-189` | - |
| 6 | medium | [Lease termination leaves the previous lease's drip throttle active](#f6) | `hook/HookLeaseController.sol:915-925 and 1066-1075` | - |
| 7 | medium | [Oracle inverse TWAP price can divide by zero at the valid V3 minimum price](#f7) | `oracle/V4Oracle.sol:801-819 and 785-798` | - |
| 8 | medium | [Range planning uses checked int24 arithmetic before applying its boundary clamp](#f8) | `shared/planning/AutoRangeLib.sol:49-55; automators/AutoLend.sol:471-49` | - |
| 9 | medium | [Interest-rate updates retroactively reprice every unaccrued vault interval](#f9) | `vault/InterestRateModel.sol:97-115; vault/V4Vault.sol:1538-1575` | - |
| 10 | medium | [Hook fee-rate setters retroactively reprice already accrued yield](#f10) | `hook/HookFeeController.sol:setLpFeeBps; hook/HookFeeController.sol:set` | - |
| 11 | medium | [Removing a hook from the vault allowlist silently orphans hook state during remints](#f11) | `vault/V4Vault.sol:1152-1155; vault/V4Vault.sol:1726-1737` | - |
| 12 | medium | [Collateral-factor changes immediately invalidate existing loans](#f12) | `vault/V4Vault.sol:setTokenConfig; vault/V4Vault.sol:_checkLoanIsHealth` | - |
| 13 | medium | [Removed AutoLend vault share tokens remain permanently denylisted](#f13) | `automators/AutoLend.sol:setAutoLendVault; automators/AutoLend.sol:_req` | - |
| 14 | medium | [Clearing an active hook fee quoter blocks all hooked collateral valuation](#f14) | `oracle/V4Oracle.sol:215-220, 223-239` | - |
| 15 | medium | [A lessee can front-run lease shutdown and block pool reconfiguration for up to one year](#f15) | `hook/HookLeaseController.sol:372-387, 586-595, 641-657, 566-570` | - |
| 16 | low | [Vault credits deposits and repayments for the requested amount without verifying received assets](#f16) | `vault/V4Vault.sol:1166-1203 and vault/V4Vault.sol:1247-1288` | - |
| 17 | low | [Hook auto-lend shares become permanently locked when the empty NFT is burned](#f17) | `hook/RevertHookAutoLendActions.sol:269-297` | - |
| 18 | low | [Hook fee controller can be initialized with PositionManager as fee recipient](#f18) | `hook/HookFeeController.sol:53-62 and 181-202` | - |
| 19 | low | [Protocol fee rounding permanently discards fee dust](#f19) | `hook/RevertHookAutoLendActions.sol:234-245; hook/HookFeeController.sol` | - |
| 20 | low | [Rebasing ERC4626 share balances are treated as unreserved sweepable funds](#f20) | `hook/RevertHookActionBase.sol:_sweepableBalance (457-462) and hook/Rev` | - |
| 21 | low | [Oracle source configuration can be changed to an incompatible or zero-freshness mode and brick live valuations](#f21) | `oracle/V4Oracle.sol:485-546, 550-559` | - |

## Findings

<a id="f1"></a>

### 1. [HIGH] Unrestricted flash callback enables borrower self-liquidation

- **Location:** `vault/liquidation/FlashloanLiquidator.sol:96-150`
- **Found by:** lifecycle#2, access_control#1, access_control#2, external_calls#1
- **Judge's note:** 4 pass(es): lifecycle#2, access_control#1, access_control#2, external_calls#1. Condition: A caller directly invokes the flash callback, with either an unhealthy loan or tokens retained by the helper. The callback does not authenticate the flash pool or an in-flight liquidation, so a borrower can make the helper appear to be an independent liquidator and route liquidation proceeds back to itself. The same missing authentication permits arbitrary vault calls and sweeping of any retained token balances.

**Description**

uniswapV3FlashCallback accepts calls from any address and never verifies that msg.sender is the flashLoanPool associated with a preceding liquidate call. The borrower restriction is enforced only in liquidate(), where msg.sender is the FlashloanLiquidator contract. A loan owner can therefore call uniswapV3FlashCallback directly with crafted FlashCallbackData; V4Vault sees the helper contract, rather than the borrower, as the liquidator and recipient, so its self-liquidation checks at V4Vault.sol:922-924 are bypassed.

**Impact**

A borrower can liquidate their own unhealthy loan and redirect the collateral liquidation payout to themselves. In the deeply underwater case where the calculated liquidator cost is zero, the borrower can trigger a reserve-funded liquidation without providing any repayment capital, causing the vault's reserves or lenders to absorb the debt loss while the borrower receives the collateral.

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

1. Own a V4Vault loan that becomes liquidatable, preferably one whose collateral value is low enough that _calculateLiquidation returns liquidatorCost == 0.
2. Call FlashloanLiquidator.uniswapV3FlashCallback directly, without calling liquidate() and without using the configured Uniswap V3 pool.
3. Encode FlashCallbackData with the target tokenId and vault, fee0 = 0 and fee1 = 0, liquidationCost = 0, swap amounts of zero, and liquidator set to the loan owner.
4. The helper calls vault.liquidate() with recipient equal to the helper contract. V4Vault's loanOwner checks pass because msg.sender and params.recipient are not the loan owner.
5. The vault removes the loan and transfers the liquidation collateral to the helper, which then forwards the collateral balances to data.liquidator, the borrower.

---

<a id="f2"></a>

### 2. [HIGH] Borrowers can sybil-liquidate their own loans and capture the liquidation subsidy

- **Location:** `vault/V4Vault.sol:922-924 and vault/V4Vault.sol:1445-1490`
- **Found by:** adversarial#1, adversarial#2
- **Judge's note:** 2 pass(es): adversarial#1, adversarial#2. Condition: A borrower controls a second account and has an unhealthy loan eligible for reserve-backed liquidation. The self-dealing check compares only msg.sender and recipient with the loan owner, not economic ownership. A borrower-controlled sybil can therefore liquidate the loan, receive the collateral and liquidation discount, and make reserves or lenders fund the shortfall.

**Description**

The borrower-exclusion check only compares msg.sender and params.recipient against the current loan-owner address. It does not establish that the liquidator or recipient is economically independent from the borrower. A borrower-controlled second account therefore passes the check. When collateral is unhealthy but still worth less than debt plus the maximum penalty, _calculateLiquidation charges liquidatorCost = fullValue - penalty, sets liquidationValue = fullValue, and covers the remaining debt from reserves through reserveCost. The borrower can route the liquidation through a sybil account and receive the collateral while paying only the subsidized liquidatorCost, capturing the liquidation reward intended for an independent liquidator.

**Impact**

A borrower can avoid surrendering the liquidation penalty to an external liquidator and extract the liquidation spread for itself. Protocol reserves or lenders still fund the reserveCost, while the borrower-controlled account receives the collateral and the loan is cleared.

**Vulnerable code** (read from your files)

`vault/V4Vault.sol` lines 920-926

```solidity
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

1. Create a loan-owned position through account A and borrow a substantial amount of the vault asset.
2. Control a separate account B, and move the position price or collateral value until the loan becomes unhealthy with fullValue less than debt multiplied by 1.10.
3. From account B, call V4Vault.liquidate with tokenId set to A's loan and params.recipient set to B. The checks at V4Vault.sol:922-924 pass because neither address equals the loan owner A.
4. Fund B with the calculated liquidatorCost, or use a flash loan, and complete the liquidation.
5. The vault's reserve-backed branch pays the remaining debt shortfall, while the collateral is transferred to B. Since A and B are controlled by the same actor, the borrower captures the liquidation subsidy and the collateral.

---

<a id="f3"></a>

### 3. [MEDIUM] Reminting resets hook fee-accounting checkpoints and grants a fee-free collection period

- **Location:** `hook/RevertHookActionBase.sol:134-146; hook/RevertHookMigrationActions.sol:260-347; hook/RevertHookAutoLendActions.sol:211-246`
- **Found by:** accounting#2
- **Judge's note:** 1 pass(es): accounting#2. Condition: An active hook position is reminted and collects LP fees before its replacement's first fee checkpoint is initialized. Remint migration copies configuration but not lastCollect or accumulatedActiveTime, while initializing lastActivated on the replacement. The first collection therefore reports zero time-weighted protocol fee and can repeatedly leak fees after remints.

**Description**

PositionState.lastCollect and PositionState.accumulatedActiveTime are not migrated when a position is replaced. `_copyPositionConfig` only copies `_positionConfigs[newTokenId]`, initializes `lastActivated` when zero, and updates the leverage base tick; it does not copy `lastCollect` or `accumulatedActiveTime`. `_migratePositionState` likewise migrates swap protection, pending protocol fees, and configuration, but not the active-time fee checkpoint. Consequently, every reminted replacement starts with `lastCollect == 0`. In `_accrueProtocolFee`, `feeTime` is set to zero when `lastCollect == 0`, then `accumulatedActiveTime` is cleared and `lastCollect` is initialized, causing the first fee collection on every replacement to return zero protocol fee regardless of how long the replacement was active.

**Impact**

The position owner can repeatedly replace/remint the position and collect all LP fees generated during the first active period of each replacement without paying the configured time-weighted hook protocol fee. Protocol fee accounting and the accumulated active-time invariant are broken, causing systematic protocol-fee leakage.

**Vulnerable code** (read from your files)

`hook/RevertHookActionBase.sol` lines 132-148

```solidity
  132      // ==================== Position Config Helpers ====================
  133  
  134      /// @notice Copies configuration from one position to a new position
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
  148
```

`hook/RevertHookMigrationActions.sol` lines 258-317

```solidity
  258      ///      replacement above the value minimum. `requireOldDrained` makes a live old position a
  259      ///      refusal instead of a partial migration.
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
       ...
```

`hook/RevertHookAutoLendActions.sol` lines 209-248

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
  248      /// @dev A decrease can pay only from principal (PositionManager validates unsigned min-outs).
```

**Exploit steps**

1. Create or configure a hook-managed position with a nonzero hook LP protocol fee and an automation mode that activates the position.
2. Allow the position to remain active while LP fees accrue, without performing a prior fee-paying collection on that token ID.
3. Use an authorized range-change/remint path such as AutoRange, AutoLend re-entry, or a vault transformer to mint a replacement token and migrate the configuration.
4. Observe that the replacement receives a fresh PositionState with `lastCollect == 0` even though the old position had already been active and collecting fees.
5. Accrue LP fees on the replacement and perform its first fee collection.
6. The callback reaches `_accrueProtocolFee`, computes `feeTime == 0`, clears the active-time accumulator, and takes no protocol fee; repeat the replacement and collection cycle to repeat the leakage.

---

<a id="f4"></a>

### 4. [MEDIUM] Transform approvals survive collateral removal and become active after redeposit

- **Location:** `vault/V4Vault.sol:592-606, 999-1013`
- **Found by:** lifecycle#1
- **Judge's note:** 1 pass(es): lifecycle#1. Condition: The same owner removes and later redeposits the same tokenId without revoking an old transform approval. remove() deletes token ownership but leaves transformApprovals intact, so a previously approved target regains transform and borrowing authority after redeposit without a new approval.

**Description**

approveTransform stores authorization in transformApprovals[owner][tokenId][target], but remove() only removes the token from the owner enumeration and deletes tokenOwner[tokenId]; it never clears transformApprovals. If the same NFT tokenId is later deposited again by the same owner, transform() accepts the old approval at line 693 without requiring a fresh approval.

**Impact**

A previously approved transformer can regain unilateral authority over a newly redeposited collateral position, including the ability to modify the position and borrow during transform. This violates the expected lifecycle boundary that removing collateral revokes permissions granted for that deposit.

**Vulnerable code** (read from your files)

`vault/V4Vault.sol` lines 590-608

```solidity
  590      }
  591  
  592      /// @notice Allows another address to call transform on behalf of owner (on a given token)
  593      /// @dev Approvals are keyed per (owner, tokenId, target) and are NOT cleared by remove(): if the
  594      /// same owner re-deposits the same tokenId later, previously granted approvals are active again.
  595      /// Approvals are also copied to the replacement tokenId when a transform remints the position.
  596      /// Owners who want to revoke access must call this with isActive = false per target.
  597      /// @param tokenId The token to be permitted
  598      /// @param target The address to be allowed
  599      /// @param isActive If it allowed or not
  600      function approveTransform(uint256 tokenId, address target, bool isActive) external override {
  601          if (tokenOwner[tokenId] != msg.sender) {
  602              revert Unauthorized();
  603          }
  604          transformApprovals[msg.sender][tokenId][target] = isActive;
  605  
  606          emit ApprovedTransform(tokenId, msg.sender, target, isActive);
  607      }
  608
```

`vault/V4Vault.sol` lines 997-1015

```solidity
  997      /// @param recipient Address to recieve NFT
  998      /// @param data Optional data to send to reciever
  999      function remove(uint256 tokenId, address recipient, bytes calldata data) external {
 1000          _checkNotLiquidating(tokenId);
 1001  
 1002          address owner = tokenOwner[tokenId];
 1003          if (owner != msg.sender) {
 1004              revert Unauthorized();
 1005          }
 1006  
 1007          if (loans[tokenId].debtShares > 0) {
 1008              revert NeedsRepay();
 1009          }
 1010  
 1011          _removeTokenFromOwner(owner, tokenId);
 1012          IERC721(address(positionManager)).safeTransferFrom(address(this), recipient, tokenId, data);
 1013          emit Remove(tokenId, owner, recipient);
 1014      }
 1015
```

**Exploit steps**

1. Alice deposits NFT tokenId into the vault.
2. Alice calls approveTransform(tokenId, transformer, true).
3. Alice fully repays and calls remove(tokenId, Alice, data); the NFT leaves the vault, but the approval mapping remains.
4. Alice later deposits the same NFT tokenId into the vault again.
5. The previously approved transformer calls transform(tokenId, transformer, maliciousOrUnwantedData) without Alice approving it again.
6. transform() passes the check at V4Vault.sol:692-694 because transformApprovals[loanOwner][tokenId][msg.sender] is still true.

---

<a id="f5"></a>

### 5. [MEDIUM] AutoExit cannot settle debt for native-pool positions backed by a WETH vault

- **Location:** `automators/AutoExit.sol:175-189`
- **Found by:** lifecycle#1
- **Judge's note:** 1 pass(es): lifecycle#1. Condition: A debt-bearing native-ETH pool position uses a vault whose asset is WETH and is configured for standalone AutoExit. Standalone AutoExit compares the vault's WETH currency only against the pool currencies and lacks the native/WETH alias handling used by the hook. Such exits revert while debt remains, leaving the automation path unusable.

**Description**

For a vault exit, state.lendToken is set to Currency.wrap(vault.asset()). The debt path only accepts an exact match with token0 or token1. A native/WETH alias is not recognized: when token0 is native ETH (address(0)) and the vault asset is WETH, state.lendToken is WETH and neither equality check succeeds, so any debt-bearing position reverts with InvalidConfig(). The hook-side implementation explicitly handles this alias through _lendCurrency(), but standalone AutoExit does not.

**Impact**

A valid debt-bearing native-ETH/WETH collateral position can never complete its configured AutoExit. The removal is rolled back by the revert, so the position remains open and the exit automation is permanently unusable until the owner uses a separate manual repayment/removal path.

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

1. Create a vault whose lending asset is WETH and deposit a V4 position whose pool uses native ETH as one currency.
2. Borrow against the position so vault.loanInfo(tokenId).debt is nonzero.
3. The position owner configures AutoExit with an active trigger; configToken() does not reject the asset mismatch.
4. Move the pool tick to the configured trigger and have an authorized operator call executeWithVault().
5. The vault transform invokes execute(), which reaches the debt branch after the fee-first removal logic.
6. At AutoExit.sol:181-187, WETH matches neither native token0 nor token1 and debt is nonzero, so execute() reverts with InvalidConfig().
7. Repeat executions continue to revert because the lifecycle state and configuration are never successfully settled.

---

<a id="f6"></a>

### 6. [MEDIUM] Lease termination leaves the previous lease's drip throttle active

- **Location:** `hook/HookLeaseController.sol:915-925 and 1066-1075`
- **Found by:** lifecycle#2
- **Judge's note:** 1 pass(es): lifecycle#2. Condition: A new lease starts before the previous lease's lastDripTime throttle window expires and liquidity is removed during that window. _clearLease preserves lastDripTime, so the new lease's first accrual can be skipped even though its lastAccrualTime is fresh. Rent earned while the departing LPs were present may then be distributed to a later liquidity set.

**Description**

_clearLease clears the lease fields but deliberately leaves lastDripTime unchanged. The new lease's _accrueAndDrip() returns immediately whenever block.timestamp is less than the old lastDripTime plus minDripSeconds, even though the new lease has its own lastAccrualTime. beforeLiquidityChange() and _settleAccrualForLeaseAction() therefore skip settlement for the new lease during the remainder of the prior lease's throttle window.

**Impact**

The amount of rent accrued by a new lease before the next unthrottled touch can be paid to a later liquidity set rather than the LPs who were present during that interval. A liquidity removal immediately after lease replacement can therefore lose its earned rent, making distribution depend on whether lease termination and liquidity changes occur in the same timestamp/throttle window.

**Vulnerable code** (read from your files)

`hook/HookLeaseController.sol` lines 913-927

```solidity
  913      }
  914  
  915      function _clearLease(PoolLeaseState storage state) internal {
  916          // slot 0: clear only the lease fields - lastDripTime and hasPending keep governing the
  917          // pending bucket, which may still be dripping after the lease is gone
  918          state.executor = address(0);
  919          state.paidThrough = 0;
  920          state.lessee = address(0);
  921          state.lastAccrualTime = 0;
  922          state.price = 0;
  923          state.rentBalance = 0;
  924          state.minimumRentRemaining = 0;
  925      }
  926  
  927      /// @dev Moves rent owed since lastAccrualTime out of the lease: the protocol-fee share to
```

`hook/HookLeaseController.sol` lines 1064-1077

```solidity
 1064      ///      it to the next unthrottled touch loses nothing (a topology change inside a throttle
 1065      ///      window shifts at most minDripSeconds of rent - the slice granularity everywhere).
 1066      function _accrueAndDrip(
 1067          PoolKey memory key,
 1068          PoolId poolId,
 1069          PoolLeaseConfig storage config,
 1070          PoolLeaseState storage state
 1071      ) internal returns (uint256 amountToDonate) {
 1072          uint40 last = state.lastDripTime;
 1073          if (last != 0 && block.timestamp < uint256(last) + config.minDripSeconds) {
 1074              return 0;
 1075          }
 1076  
 1077          uint256 fresh;
```

**Exploit steps**

1. Configure a lease pool with a nonzero minDripSeconds and let an active lease perform a drip, setting lastDripTime.
2. Have the incumbent exit at the same timestamp, or otherwise terminate without creating a pending donation. _clearLease removes the lease but preserves lastDripTime.
3. Start a new lease in the same block/timestamp.
4. Add liquidity and then remove it before lastDripTime + minDripSeconds.
5. The hook's beforeLiquidityChange callback returns early because of the stale timestamp, so the new lease's rent accrued since its start is not settled to the LPs being removed. A later unthrottled touch donates that rent to the then-current liquidity set instead.

---

<a id="f7"></a>

### 7. [MEDIUM] Oracle inverse TWAP price can divide by zero at the valid V3 minimum price

- **Location:** `oracle/V4Oracle.sol:801-819 and 785-798`
- **Found by:** math_precision#1
- **Judge's note:** 1 pass(es): math_precision#1. Condition: A valid TWAP pool reaches the V3 minimum price and the configured TWAP token is token1. The squared minimum sqrt price floors to zero in _getReferencePoolPriceX96, after which the inverse TWAP calculation divides by zero. Oracle reads and dependent borrowing, health, liquidation, and automation operations revert at that boundary.

**Description**

`_getReferencePoolPriceX96` calculates `sqrtPriceX96 * sqrtPriceX96 / Q96` using floor division. At the valid V3 minimum sqrt price (`TickMath.MIN_SQRT_PRICE`, approximately 2^32), the squared value is smaller than Q96 and the result rounds to zero. When the configured TWAP token is token1, `_getTWAPPriceX96` then executes `FullMath.mulDiv(Q96, Q96, priceX96)` with that zero value as the denominator.

**Impact**

A valid extreme-price TWAP pool can make oracle reads revert. `getPoolSqrtPriceX96`, position valuation, vault health checks, borrowing, liquidation, and automation relying on the oracle become unavailable until the pool price moves away from the boundary or governance changes the source.

**Vulnerable code** (read from your files)

`oracle/V4Oracle.sol` lines 783-821

```solidity
  783      }
  784  
  785      function _getTWAPPriceX96(TokenConfig memory feedConfig) internal view returns (uint256 poolTWAPPriceX96) {
  786          if (feedConfig.twapTokenAlias == referenceToken) {
  787              return Q96;
  788          }
  789          if (address(feedConfig.twapPool) == address(0)) {
  790              revert NotConfigured();
  791          }
  792  
  793          uint256 priceX96 = _getReferencePoolPriceX96(feedConfig.twapPool, feedConfig.twapSeconds);
  794          if (feedConfig.twapTokenIsToken0) {
  795              poolTWAPPriceX96 = priceX96;
  796          } else {
  797              poolTWAPPriceX96 = FullMath.mulDiv(Q96, Q96, priceX96);
  798          }
  799      }
  800  
  801      function _getReferencePoolPriceX96(IUniswapV3Pool pool, uint32 twapSeconds) internal view returns (uint256) {
  802          if (twapSeconds == 0) {
  803              (uint160 sqrtPriceX96,,,,,,) = pool.slot0();
  804              return _priceX96FromSqrtPriceX96(sqrtPriceX96);
  805          }
  806  
  807          uint32[] memory secondsAgos = new uint32[](2);
  808          secondsAgos[0] = 0;
  809          secondsAgos[1] = twapSeconds;
  810          (int56[] memory tickCumulatives,) = pool.observe(secondsAgos);
  811  
  812          int56 tickCumulativeDelta = tickCumulatives[0] - tickCumulatives[1];
  813          int56 twapPeriod = int56(uint56(twapSeconds));
  814          int24 tick = int24(tickCumulativeDelta / twapPeriod);
  815          if (tickCumulativeDelta < 0 && tickCumulativeDelta % twapPeriod != 0) {
  816              tick--;
  817          }
  818  
  819          return _priceX96FromSqrtPriceX96(TickMath.getSqrtPriceAtTick(tick));
  820      }
  821
```

**Exploit steps**

1. Configure a token in TWAP or TWAP-verification mode with a V3 TWAP pool where the configured token is token1.
2. Move or initialize the V3 pool at `TickMath.MIN_TICK`, so `slot0.sqrtPriceX96 == TickMath.MIN_SQRT_PRICE`.
3. Call `getPoolSqrtPriceX96` or any operation that values a position using this oracle.
4. `_priceX96FromSqrtPriceX96` floors the reference-pool price to zero.
5. `_getTWAPPriceX96` uses that zero as the denominator when inverting the token1/token0 price and reverts, blocking the dependent protocol operation.

---

<a id="f8"></a>

### 8. [MEDIUM] Range planning uses checked int24 arithmetic before applying its boundary clamp

- **Location:** `shared/planning/AutoRangeLib.sol:49-55; automators/AutoLend.sol:471-499`
- **Found by:** math_precision#1
- **Judge's note:** 1 pass(es): math_precision#1. Condition: An accepted range or AutoLend configuration is executed near an int24 tick boundary with an offset that overflows before clamping. The planners perform checked int24 additions or subtractions before applying boundary clamps. A valid configuration can therefore revert at edge ticks and leave the corresponding automation permanently unexecutable until reconfiguration.

**Description**

The range planners perform additions and subtractions in `int24` before clamping to the TickMath bounds. `AutoRangeLib.plan` computes `newTickLower = baseTick + lowerTickDelta` and `newTickUpper = baseTick + upperTickDelta` before its clamp. Standalone AutoLend similarly evaluates `tickUpper + config.upperTickZone` and `tickLower - config.lowerTickZone` directly in its trigger checks. The standalone configuration validation only checks that the deltas/zones fit in their declared types, not that the subsequent arithmetic remains within the int24 range.

**Impact**

A configuration that is accepted can become permanently unexecutable when the pool reaches an edge tick. The operator action reverts instead of producing the intended clamped range or trigger result, preventing automated range rotation or auto-lend deposit until the owner reconfigures the position.

**Vulnerable code** (read from your files)

`shared/planning/AutoRangeLib.sol` lines 47-57

```solidity
   47          int24 upperTickDelta
   48      ) internal pure returns (int24 newTickLower, int24 newTickUpper) {
   49          int24 baseTick = floorToSpacing(currentTick, tickSpacing);
   50          newTickLower = baseTick + lowerTickDelta;
   51          newTickUpper = baseTick + upperTickDelta;
   52          int24 minTick = TickMath.minUsableTick(tickSpacing);
   53          int24 maxTick = TickMath.maxUsableTick(tickSpacing);
   54          if (newTickLower < minTick) newTickLower = minTick;
   55          if (newTickUpper > maxTick) newTickUpper = maxTick;
   56      }
   57
```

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

1. For AutoRange, configure a pool with tick spacing 1, a position near `TickMath.MAX_TICK`, `lowerTickDelta = -1`, and `upperTickDelta = type(int24).max`; the configuration passes the explicit int24 bounds and `lowerTickDelta < upperTickDelta` checks.
2. Move the pool to the upper tick boundary and invoke `AutoRange.execute` once its readiness limits are met.
3. `floorToSpacing` returns a base tick near 887272, and `baseTick + upperTickDelta` exceeds the int24 maximum before the clamp executes, causing a checked arithmetic revert.
4. Alternatively, configure standalone AutoLend with a valid position near the upper boundary and a large nonnegative `upperTickZone`; when the operator calls `deposit`, `tickUpper + upperTickZone` overflows before the trigger comparison and the deposit reverts.

---

<a id="f9"></a>

### 9. [MEDIUM] Interest-rate updates retroactively reprice every unaccrued vault interval

- **Location:** `vault/InterestRateModel.sol:97-115; vault/V4Vault.sol:1538-1575`
- **Found by:** admin_config#1, admin_config#2
- **Judge's note:** 2 pass(es): admin_config#1, admin_config#2. Condition: Governance changes the shared interest-rate model before a vault accrues its outstanding interval. The vault applies the model's new parameters to the entire elapsed period since its last checkpoint. A rate update can therefore retroactively overcharge borrowers or under-credit lenders for time before the governance change.

**Description**

InterestRateModel.setValues replaces the rates used by the model immediately. V4Vault._calculateGlobalInterest applies the model's current rates to the complete timeElapsed since lastExchangeRateUpdate, rather than using the rate that was active during each portion of that interval. The code comment acknowledges this behavior but only recommends, without enforcing, an accrual in the same transaction.

**Impact**

A rate change can overcharge borrowers or underpay lenders for time that elapsed before the change. Setting rates to zero can erase interest for the entire unaccrued interval, while setting high rates can retroactively create debt and reserves.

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

`vault/V4Vault.sol` lines 1536-1577

```solidity
 1536      }
 1537  
 1538      function _updateGlobalInterest() internal returns (uint256 newDebtExchangeRateX96, uint256 newLendExchangeRateX96) {
 1539          // only needs to be updated once per block (when needed)
 1540          if (block.timestamp > lastExchangeRateUpdate) {
 1541              (newDebtExchangeRateX96, newLendExchangeRateX96) = _calculateGlobalInterest();
 1542              lastDebtExchangeRateX96 = newDebtExchangeRateX96;
 1543              lastLendExchangeRateX96 = newLendExchangeRateX96;
 1544              lastExchangeRateUpdate = uint64(block.timestamp); // never overflows in a loooooong time
 1545              emit ExchangeRateUpdate(newDebtExchangeRateX96, newLendExchangeRateX96);
 1546          } else {
 1547              newDebtExchangeRateX96 = lastDebtExchangeRateX96;
 1548              newLendExchangeRateX96 = lastLendExchangeRateX96;
 1549          }
 1550      }
 1551  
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
 1577
```

**Exploit steps**

1. Ensure the vault has outstanding debt or lender shares and wait while lastExchangeRateUpdate remains unchanged.
2. Call InterestRateModel.setValues with a materially different rate schedule.
3. Do not perform a vault interaction that accrues interest before the update.
4. On the next deposit, withdrawal, borrow, repay, liquidation, or other rate-updating vault action, _calculateGlobalInterest uses the new rates for the whole elapsed interval.

---

<a id="f10"></a>

### 10. [MEDIUM] Hook fee-rate setters retroactively reprice already accrued yield

- **Location:** `hook/HookFeeController.sol:setLpFeeBps; hook/HookFeeController.sol:setAutoLendFeeBps; hook/RevertHookAutoLendActions.sol:_accrueProtocolFee and _processLendingGain`
- **Found by:** admin_config#1, admin_config#2
- **Judge's note:** 2 pass(es): admin_config#1, admin_config#2. Condition: Governance changes LP or auto-lend fee rates before affected positions collect or withdraw. Both fee paths read the current global rate over the entire uncollected period or lending gain, with no historical rate checkpoint. A trusted administrator can consequently reprice already accrued LP fees or auto-lend yield.

**Description**

The hook does not checkpoint fee rates when LP active-time accounting or auto-lend principal is established. _accrueProtocolFee reads the current lpFeeBps when fees accumulated since lastCollect are collected, and _processLendingGain reads the current autoLendFeeBps against the entire redeemed gain. Consequently, changing either setter reprices yield accrued before the change.

**Impact**

Position owners can be charged a higher protocol fee on LP fees or lending yield that was earned under the previous fee policy. Conversely, lowering the rate causes the protocol to under-collect fees for already accrued yield. The result depends on when an operator or owner performs collection or withdrawal.

**Vulnerable code** (read from your files)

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

`hook/RevertHookAutoLendActions.sol` lines 212-246

```solidity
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

1. Activate a hooked LP position or deposit an amount into hook auto-lend and allow fees or yield to accrue.
2. Do not collect the LP fees or withdraw the auto-lend shares yet.
3. The hook owner calls setLpFeeBps or setAutoLendFeeBps with a different rate.
4. Collect the LP fees or redeem the auto-lend shares.
5. The hook calculates the charge using the new rate over the full uncollected fee period or full gain, including the amount accrued before the setter call.

---

<a id="f11"></a>

### 11. [MEDIUM] Removing a hook from the vault allowlist silently orphans hook state during remints

- **Location:** `vault/V4Vault.sol:1152-1155; vault/V4Vault.sol:1726-1737`
- **Found by:** admin_config#1, admin_config#2
- **Judge's note:** 2 pass(es): admin_config#1, admin_config#2. Condition: Governance disables a hook allowlist entry while vault positions using that hook remain live and are later reminted. _migrateHookState() returns without calling the hook when the old hook is no longer allowlisted. The loan can move to a replacement while triggers, automation configuration, swap protection, and carried fees remain attached to the retired token.

**Description**

setHookAllowList permits disabling a hook without checking whether the vault still holds live positions using it. During a later transform, _migrateHookState returns immediately when hookAllowList[oldHook] is false, so the hook's tokenId-keyed configuration, triggers, swap protection, and pending protocol fees are not migrated or retired.

**Impact**

A vault remint can move the loan and NFT to a new token while the old hook state remains attached to the empty old token. The replacement loses automation and protection, while carried protocol fees and trigger state can become permanently inaccessible because the old loan owner record has been removed.

**Vulnerable code** (read from your files)

`vault/V4Vault.sol` lines 1150-1157

```solidity
 1150      ///      its pools, and a hook without that function makes such remints revert. Remove a retired
 1151      ///      hook deployment from the allowlist once its positions are unwound.
 1152      function setHookAllowList(address hook, bool isAllowed) external onlyOwner {
 1153          hookAllowList[hook] = isAllowed;
 1154          emit SetHookAllowList(hook, isAllowed);
 1155      }
 1156  
 1157      /// @notice Updates emergency admin address (onlyOwner)
```

`vault/V4Vault.sol` lines 1724-1739

```solidity
 1724      ///      invalid for the new position, and the owner must reconfigure or disable it before moving
 1725      ///      range rather than end up unprotected.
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
 1738  
 1739      function _checkHookAllowed(uint256 tokenId) internal view {
```

**Exploit steps**

1. Allowlist a hook and deposit a hooked, automated position into the vault.
2. Disable that hook with V4Vault.setHookAllowList(hook, false) while the position is still live.
3. Have the borrower execute an approved transform that remints the position, such as a range change.
4. V4Vault.transform completes the loan migration but _migrateHookState skips the hook callback because the old hook is no longer allowlisted.
5. The new token has no migrated automation state, and any pending hook fees remain keyed to the retired token.

---

<a id="f12"></a>

### 12. [MEDIUM] Collateral-factor changes immediately invalidate existing loans

- **Location:** `vault/V4Vault.sol:setTokenConfig; vault/V4Vault.sol:_checkLoanIsHealthy`
- **Found by:** admin_config#1
- **Judge's note:** 1 pass(es): admin_config#1. Condition: Governance lowers a collateral factor for a token used by existing loans. Health checks always use the current collateral factor, so changing it immediately reduces the collateral value of outstanding loans and can make previously healthy positions liquidatable without a transition period.

**Description**

setTokenConfig changes collateralFactorX32 without checking or grandfathering existing loans. _checkLoanIsHealthy always calculates collateralValue using the current tokenConfigs factor, so lowering a factor applies immediately to all outstanding positions. Setting the factor to zero makes every loan containing that token have zero collateral value.

**Impact**

A live, previously healthy loan can become liquidatable solely because governance changed a collateral parameter. Borrowers receive no transition period, and a global configuration update can trigger liquidations across many positions at once.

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

1. Configure token X with a positive collateral factor and create a healthy loan collateralized by a position containing X.
2. The vault owner calls setTokenConfig(X, 0, existingLimit) or lowers the collateral factor below the loan's current debt ratio.
3. Call loanInfo for the position; _checkLoanIsHealthy uses the new factor and reports the loan unhealthy.
4. A permissionless liquidator calls liquidate and can liquidate the position even though it was healthy under the factor in force when the loan was created.

---

<a id="f13"></a>

### 13. [MEDIUM] Removed AutoLend vault share tokens remain permanently denylisted

- **Location:** `automators/AutoLend.sol:setAutoLendVault; automators/AutoLend.sol:_requireNoShareTokenPool`
- **Found by:** admin_config#1
- **Judge's note:** 1 pass(es): admin_config#1. Condition: Governance removes or replaces an AutoLend vault and later needs to use its former share token in a pool. isKnownVault is never cleared, and pool checks permanently reject any pool containing a formerly registered share token. Removing a vault can therefore permanently disable affected AutoLend configurations for that automator.

**Description**

setAutoLendVault can clear or replace autoLendVaults[token], but it sets isKnownVault[address(vault)] to true and never clears it. _requireNoShareTokenPool rejects any pool containing a token address marked isKnownVault, regardless of whether that vault is still configured or has any custodied shares.

**Impact**

After a vault is removed, pools using its share token remain permanently unusable for AutoLend configuration and deposit/withdraw execution. There is no setter to clear the stale marker, so recovery requires deploying a replacement automator.

**Vulnerable code** (read from your files)

`automators/AutoLend.sol` lines 120-139

```solidity
  120      function setAutoLendVault(address token, IERC4626 vault) external onlyOwner {
  121          if (address(vault) != address(0)) {
  122              // Native ETH positions are wrapped to WETH before vault deposit.
  123              address expectedAsset = token == address(0) ? address(weth) : token;
  124              address vaultAsset;
  125              try vault.asset() returns (address assetAddress) {
  126                  vaultAsset = assetAddress;
  127              } catch {
  128                  revert InvalidConfig();
  129              }
  130              if (vaultAsset != expectedAsset) {
  131                  revert InvalidConfig();
  132              }
  133          }
  134          autoLendVaults[token] = vault;
  135          if (address(vault) != address(0)) {
  136              isKnownVault[address(vault)] = true;
  137          }
  138          emit SetAutoLendVault(token, vault);
  139      }
```

`automators/AutoLend.sol` lines 444-448

```solidity
  444      function _requireNoShareTokenPool(PoolKey memory poolKey) internal view {
  445          if (isKnownVault[Currency.unwrap(poolKey.currency0)] || isKnownVault[Currency.unwrap(poolKey.currency1)]) {
  446              revert ShareTokenPool();
  447          }
  448      }
```

**Exploit steps**

1. Register an ERC4626 auto-lend vault whose share token is S using setAutoLendVault.
2. Remove or replace the vault by calling setAutoLendVault(underlying, address(0)) or assigning a different vault.
3. Create or operate a position whose pool uses S as currency.
4. Call AutoLend.configToken with an active configuration, or call deposit or withdraw for such a pool.
5. _requireNoShareTokenPool sees isKnownVault[S] as permanently true and reverts with ShareTokenPool.

---

<a id="f14"></a>

### 14. [MEDIUM] Clearing an active hook fee quoter blocks all hooked collateral valuation

- **Location:** `oracle/V4Oracle.sol:215-220, 223-239`
- **Found by:** admin_config#2
- **Judge's note:** 1 pass(es): admin_config#2. Condition: The oracle owner clears the fee quoter for a nonzero hook while live positions use that hook. _feeObligation() reverts whenever a nonzero hook has no quoter, so valuation, health checks, borrowing, withdrawals, and permissionless liquidation for affected positions become unavailable until the quoter is restored.

**Description**

setHookFeeQuoter allows the owner to set a nonzero hook's quoter to address(0) without checking for live positions. For any position using that hook, _feeObligation sees quoter == address(0) and reverts with HookFeeQuoterNotConfigured.

**Impact**

V4Oracle.getValue and getLiquidityForValue revert for every affected position. V4Vault.loanInfo and health checks therefore fail, preventing normal collateral operations and permissionless liquidation until the quoter is restored.

**Vulnerable code** (read from your files)

`oracle/V4Oracle.sol` lines 213-241

```solidity
  213      event SetHookFeeQuoter(address indexed hook, address quoter);
  214  
  215      function setHookFeeQuoter(address hook, address quoter) external onlyOwner {
  216          if (quoter != address(0) && quoter != address(this) && IPositionFeeQuoter(quoter).hook() != hook) {
  217              revert InvalidFeeQuoter();
  218          }
  219          hookFeeQuoters[hook] = quoter;
  220          emit SetHookFeeQuoter(hook, quoter);
  221      }
  222  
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
  240  
  241      function _netCurrency(uint256 principal, uint128 fees, uint256 owed)
```

**Exploit steps**

1. Allowlist a hook with live positions and configure its fee quoter.
2. Call setHookFeeQuoter(hook, address(0)) while those positions remain in the vault.
3. Call V4Vault.loanInfo for any affected position or attempt liquidation.
4. _feeObligation reverts because the hook is nonzero but has no configured quoter.

---

<a id="f15"></a>

### 15. [MEDIUM] A lessee can front-run lease shutdown and block pool reconfiguration for up to one year

- **Location:** `hook/HookLeaseController.sol:372-387, 586-595, 641-657, 566-570`
- **Found by:** adversarial#1
- **Judge's note:** 1 pass(es): adversarial#1. Condition: A solvent lessee tops up rent immediately before leasing is disabled. Disabling leasing prevents further top-ups but honors the existing prepaid lease, while reconfiguration is blocked until eviction after paidThrough. The bounded runway still lets a lessee occupy the pool and prevent reconfiguration for up to one year.

**Description**

Disabling leasing stops new actions but does not terminate the active lease. `fundRent` remains callable while leasing is enabled and can extend `paidThrough` up to `MAX_PREPAID_RUNWAY_SECONDS` (365 days). After shutdown, `configurePool` rejects any nonzero `state.lessee`, while `evictLease` rejects until `block.timestamp >= state.paidThrough`; there is no owner-controlled termination path for a solvent lease.

**Impact**

A lessee can front-run the owner's `setLeasingEnabled(false)` transaction, top up rent to the maximum permitted runway, and keep the lease occupying the pool for up to 365 days. During that period the owner cannot reconfigure the auction/lease, change the pool's lease configuration, or reopen the slot to a new lessee. If the lessee's executor remains admitted and undenied, its discounted execution privilege also persists for the prepaid period.

**Vulnerable code** (read from your files)

`hook/HookLeaseController.sol` lines 370-389

```solidity
  370  
  371      /// @notice Tops up the prepaid rent of the caller's lease.
  372      function fundRent(PoolKey calldata key, uint256 amount) external nonReentrant {
  373          PoolId poolId = key.toId();
  374          PoolLeaseConfig storage config = _poolConfigs[poolId];
  375          _checkLeaseActionAllowed(config);
  376          PoolLeaseState storage state = _requireLessee(poolId);
  377          if (amount == 0 || uint256(state.rentBalance) + amount > MAX_ESCROW_AMOUNT) {
  378              revert InvalidRentDeposit();
  379          }
  380  
  381          _settleAccrualForLeaseAction(key, poolId, config, state);
  382          state.rentBalance += uint128(amount);
  383          uint256 rps = _rentPerSecond(config, state.price);
  384          _checkPrepaidRunway(state.rentBalance, rps);
  385          state.paidThrough = _paidThrough(state.lastAccrualTime, state.rentBalance, rps);
  386          _pullExact(config.auctionCurrency, amount);
  387          emit LeaseRentFunded(poolId, msg.sender, amount);
  388      }
  389
```

`hook/HookLeaseController.sol` lines 564-572

```solidity
  564          }
  565  
  566          PoolLeaseState storage state = _poolStates[poolId];
  567          if (state.lessee != address(0) || state.pendingDonation != 0) {
  568              revert PoolStateNotClean();
  569          }
  570          delete _poolStates[poolId];
  571  
  572          _poolConfigs[poolId] = config;
```

`hook/HookLeaseController.sol` lines 584-597

```solidity
  584      ///         while disabled, so the lease ends - and evictLease opens to anyone - within that
  585      ///         bound at the latest.
  586      function setLeasingEnabled(PoolKey calldata key, bool enabled) external {
  587          _checkOwner();
  588          PoolId poolId = key.toId();
  589          PoolLeaseConfig storage config = _poolConfigs[poolId];
  590          if (!_isConfigured(config)) {
  591              revert PoolNotConfigured();
  592          }
  593          config.leasingEnabled = enabled;
  594          emit LeasingEnabledSet(poolId, enabled);
  595      }
  596  
  597      /// @notice Denies (or re-allows) an executor. A denied executor can never be registered via
```

`hook/HookLeaseController.sol` lines 639-659

```solidity
  639      ///         lessee can never be evicted; a lapsed one can re-enter via startLease. Doubles as
  640      ///         the owner's wind-down step once leasing is disabled.
  641      function evictLease(PoolKey calldata key) external nonReentrant returns (uint256 refund) {
  642          PoolId poolId = key.toId();
  643          PoolLeaseConfig storage config = _poolConfigs[poolId];
  644          if (!_isConfigured(config)) {
  645              revert PoolNotConfigured();
  646          }
  647          PoolLeaseState storage state = _poolStates[poolId];
  648          address lessee = state.lessee;
  649          if (lessee == address(0)) {
  650              revert NoActiveLease();
  651          }
  652          // same strict boundary as the discount: at paidThrough the lease no longer covers rent.
  653          // paidThrough is invariant under accrual, so checking it before the settlement is exact
  654          if (block.timestamp < state.paidThrough) {
  655              revert LeaseStillSolvent();
  656          }
  657          refund = _evictInsolvent(key, poolId, config, state, lessee);
  658      }
  659
```

**Exploit steps**

1. Start or hold a lease on a configured pool while leasing is enabled.
2. Observe an owner transaction intended to call `setLeasingEnabled(key, false)`.
3. Front-run that transaction with `fundRent(key, amount)` sufficient to bring `state.rentBalance / rentPerSecond` close to `MAX_PREPAID_RUNWAY_SECONDS`.
4. Allow the owner's disable transaction to execute; it succeeds, but the active lease and its new `paidThrough` remain.
5. Attempt `configurePool`; it reverts at the active-lessee check.
6. Attempt `evictLease`; it reverts with `LeaseStillSolvent` until the prepaid runway expires, forcing the owner to wait as long as 365 days before reconfiguration.

---

<a id="f16"></a>

### 16. [LOW] Vault credits deposits and repayments for the requested amount without verifying received assets

- **Location:** `vault/V4Vault.sol:1166-1203 and vault/V4Vault.sol:1247-1288`
- **Found by:** accounting#1, external_calls#1, external_calls#2
- **Judge's note:** 3 pass(es): accounting#1, external_calls#1, external_calls#2. Condition: The vault asset or collateral token charges a transfer fee or otherwise transfers less than the nominal amount. Deposits, repayments, liquidation surplus escrow credits, and liquidation minimum checks use nominal transfer amounts without balance-delta validation. This can over-credit shares or debt repayment and can underfund escrow claims or liquidator payouts, but requires non-standard fee-on-transfer token behavior.

**Description**

The vault calculates shares and debt-share reductions from the requested `assets` amount, then calls `safeTransferFrom` without measuring the vault's balance increase. A fee-on-transfer or otherwise deflationary lending asset can cause the vault to receive less than the amount used for accounting. `_deposit` mints shares for `assets` at lines 1179-1183 and 1201-1203, while `_repay` reduces the loan by shares calculated from `assets` at lines 1254-1260 and then treats the full requested amount as repaid at lines 1281-1288.

**Impact**

The vault can mint more lender shares than the assets it actually received, or extinguish more borrower debt than the assets it received. Existing lenders and vault reserves absorb the shortfall, breaking the invariant that share/debt accounting is backed by the vault's actual asset balance. The same unchecked transfer pattern also affects liquidation payments and escrow credits.

**Vulnerable code** (read from your files)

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

`vault/V4Vault.sol` lines 1245-1290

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
```

**Exploit steps**

1. Deploy or configure a V4Vault whose lending asset charges a transfer fee on `transferFrom` or otherwise credits the vault less than the requested amount.
2. Have existing lenders supply assets so the vault has redeemable liquidity.
3. Call `deposit(100, attacker)` with an asset whose transferFrom credits the vault only 90 units; `_deposit` still mints shares based on 100.
4. Redeem the resulting shares while liquidity is available; the vault calculates the redemption from the 100-unit share balance even though only 90 units backed it, transferring value from existing lenders.
5. Alternatively, create a loan, then call `repay(tokenId, 100, false)`; the vault reduces debt shares using 100 while the fee-on-transfer asset may credit only 90, leaving the vault undercollateralized by the shortfall.

---

<a id="f17"></a>

### 17. [LOW] Hook auto-lend shares become permanently locked when the empty NFT is burned

- **Location:** `hook/RevertHookAutoLendActions.sol:269-297`
- **Found by:** lifecycle#2
- **Judge's note:** 1 pass(es): lifecycle#2. Condition: The owner burns an empty position NFT while hook auto-lend shares remain recorded for that token. forceExit authorizes through ownerOf(tokenId), which reverts after the NFT is burned, and the hook has no recovery path for the recorded shares. This permanently locks funds, but only after an avoidable user lifecycle mistake.

**Description**

autoLendForceExit resolves authorization through _getOwner(tokenId, true), which ultimately calls PositionManager.ownerOf(tokenId). autoLendDeposit removes all position liquidity but does not prevent the owner from burning the now-empty NFT, and the hook has no burn callback or recovery path. Once the NFT is burned, ownerOf(tokenId) reverts before the recorded auto-lend shares can be redeemed and _resetAutoLendState() can run.

**Impact**

The ERC4626 shares and their underlying assets remain held by the hook indefinitely, while _custodiedShares and the per-token lending state cannot be cleared by the owner. A normal close/burn lifecycle after an auto-lend deposit can permanently lock the user's lent funds.

**Vulnerable code** (read from your files)

`hook/RevertHookAutoLendActions.sol` lines 267-299

```solidity
  267      }
  268  
  269      /// @notice Forces exit from auto-lend position (called by position owner)
  270      /// @param tokenId The token ID of the position
  271      function autoLendForceExit(uint256 tokenId) external {
  272          address owner = _getOwner(tokenId, true);
  273          if (msg.sender != owner) revert Unauthorized();
  274  
  275          (PoolKey memory poolKey,) = positionManager.getPoolAndPositionInfo(tokenId);
  276          _removePositionTriggers(tokenId, poolKey);
  277  
  278          PositionState storage state = _positionStates[tokenId];
  279          uint256 shares = state.autoLendShares;
  280          address autoLendToken = state.autoLendToken;
  281          uint256 autoLendAmount = state.autoLendAmount;
  282          if (shares > 0) {
  283              Currency lendCurrency = Currency.wrap(autoLendToken);
  284              uint256 redeemedAmount = IERC4626(state.autoLendVault).redeem(shares, address(this), address(this));
  285              (, uint256 protocolFee) = _processLendingGain(redeemedAmount, autoLendAmount);
  286              NativeAssetLib.unwrapIfNative(weth, lendCurrency, redeemedAmount);
  287              _resetAutoLendState(tokenId);
  288              _disablePosition(tokenId);
  289              _sendLendingProtocolFee(tokenId, poolKey, lendCurrency, protocolFee);
  290              _sendLeftoverTokens(tokenId, poolKey.currency0, poolKey.currency1, owner);
  291  
  292              emit AutoLendForceExit(tokenId, lendCurrency, redeemedAmount, shares);
  293              return;
  294          }
  295  
  296          _resetAutoLendState(tokenId);
  297          _disablePosition(tokenId);
  298      }
  299
```

**Exploit steps**

1. Configure a non-vault position for hook auto-lend and let the deposit trigger execute.
2. The hook removes all liquidity, deposits the idle token into the configured ERC4626 vault, and records autoLendShares[tokenId] and _custodiedShares[vault].
3. Burn the now-zero-liquidity PositionManager NFT using the normal PositionManager burn lifecycle.
4. Call RevertHook.autoLendForceExit(tokenId) as the former NFT owner.
5. The delegatecalled autoLendForceExit reaches _getOwner(tokenId, true), whose ownerOf(tokenId) call reverts because the NFT no longer exists; the recorded shares remain in the hook and there is no owner-authorized recovery function.

---

<a id="f18"></a>

### 18. [LOW] Hook fee controller can be initialized with PositionManager as fee recipient

- **Location:** `hook/HookFeeController.sol:53-62 and 181-202`
- **Found by:** access_control#1, access_control#2
- **Judge's note:** 2 pass(es): access_control#1, access_control#2. Condition: The fee controller is deployed before the hook and is initialized with the PositionManager as recipient without a subsequent correction. Constructor validation cannot read the not-yet-deployed hook's system-contract getters, allowing the PositionManager as recipient. Its permissionless sweep path can then divert hook fees, but this requires a trusted deployment/configuration mistake.

**Description**

The constructor validates the initial protocol fee recipient by querying getters on the configured hook. When the controller is deployed before the hook, as explicitly anticipated by the code, _hookAddressGetter returns address(0) because the hook has no deployed code. Consequently, the constructor does not reject the PositionManager as the initial protocolFeeRecipient. There is no mandatory post-deployment revalidation or initialization step that fixes this unsafe recipient.

**Impact**

If the controller is initialized with the PositionManager as recipient, hook protocol fees are sent or taken to the PositionManager. The PositionManager's permissionless SWEEP path can then be used by any attacker to withdraw those protocol fees, causing direct loss of protocol revenue.

**Vulnerable code** (read from your files)

`hook/HookFeeController.sol` lines 51-64

```solidity
   51      mapping(PoolId swapPoolId => mapping(uint8 mode => PoolOverride poolOverride)) internal _poolOverrides;
   52  
   53      constructor(address hook_, address protocolFeeRecipient_, uint16 lpFeeBps_, uint16 autoLendFeeBps_)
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

`hook/HookFeeController.sol` lines 179-204

```solidity
  179      ///      rejections are guaranteed only on setProtocolFeeRecipient, and only for the getters the
  180      ///      hook actually exposes.
  181      function _validateProtocolFeeRecipient(address newProtocolFeeRecipient) internal view {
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
  195      function _hookAddressGetter(bytes4 selector) internal view returns (address) {
  196          (bool ok, bytes memory ret) = hook.staticcall(abi.encodeWithSelector(selector));
  197          if (!ok || ret.length != 32) {
  198              return address(0);
  199          }
  200          uint256 word = abi.decode(ret, (uint256));
  201          return word <= type(uint160).max ? address(uint160(word)) : address(0);
  202      }
  203  
  204      function _isSupportedSwapMode(uint8 mode) internal pure returns (bool) {
```

**Exploit steps**

1. Deploy HookFeeController before deploying the hook, passing the predicted hook address and the PositionManager as protocolFeeRecipient_.
2. The constructor's _hookAddressGetter calls the not-yet-deployed hook, returns address(0), and accepts the PositionManager recipient.
3. Deploy the hook at the predicted address and configure a fee-bearing hook position.
4. Trigger a hook fee collection so fees are transferred to or taken into the PositionManager address.
5. Call the PositionManager's permissionless SWEEP action for the fee currency, directing the swept balance to the attacker.

---

<a id="f19"></a>

### 19. [LOW] Protocol fee rounding permanently discards fee dust

- **Location:** `hook/RevertHookAutoLendActions.sol:234-245; hook/HookFeeController.sol:76-80; automators/Automator.sol:129-140`
- **Found by:** math_precision#1
- **Judge's note:** 1 pass(es): math_precision#1. Condition: Protocol-fee bases are repeatedly small enough that integer floor division rounds each fee to zero. LP-fee, auto-lend, and standalone automation fee calculations discard fractional fee obligations without carrying remainders. Repeated dust collections can therefore under-collect protocol fees, although the impact is limited to precision-level amounts.

**Description**

Protocol fees are calculated with integer floor division and no remainder is carried forward. For example, `_accrueProtocolFee` computes `fees0 * accumulatedActiveTime * lpFeeBps / (10000 * feeTime)`, and `Automator._calculateProtocolFee` computes `feeBase * rewardX64 / Q64`. When the fee base is smaller than the reciprocal fee rate, the result is zero and the obligation is discarded rather than added to a per-position remainder. The HookLeaseController explicitly carries sub-basis-point fee remainders, but the corresponding LP-fee, auto-lend-yield, and standalone-automation paths do not.

**Impact**

Users can repeatedly collect small fee or yield amounts while paying zero protocol fee on every collection. The protocol permanently loses its configured percentage rather than merely deferring it as dust; the loss can be scaled across repeated collections or many positions.

**Vulnerable code** (read from your files)

`hook/RevertHookAutoLendActions.sol` lines 232-247

```solidity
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

`automators/Automator.sol` lines 127-142

```solidity
  127      }
  128  
  129      function _calculateProtocolFee(uint256 totalAmount, uint256 feeBase, uint64 rewardX64)
  130          internal
  131          pure
  132          returns (uint256 netAmount, uint256 protocolFee)
  133      {
  134          protocolFee = feeBase * rewardX64 / Q64;
  135          if (protocolFee > totalAmount) {
  136              protocolFee = totalAmount;
  137          }
  138  
  139          netAmount = totalAmount - protocolFee;
  140      }
  141  
  142      /// @notice Transfers the position token to the recipient without changing its representation.
```

**Exploit steps**

1. Configure a position with a nonzero protocol fee, such as `lpFeeBps = 100` or `rewardX64 = Q64 / 100`.
2. Arrange for a collection to realize a small raw fee amount, such as 99 units for a 1% fee.
3. Call the applicable fee-collection path (for example, collect through a hook callback or `AutoCollect.execute`).
4. The integer division evaluates to zero, no pending fee or remainder is recorded, and the entire fee remains with the position owner.
5. Repeat the collection after each small amount accrues; every individual calculation rounds to zero, so the protocol never recovers the cumulative fee.

---

<a id="f20"></a>

### 20. [LOW] Rebasing ERC4626 share balances are treated as unreserved sweepable funds

- **Location:** `hook/RevertHookActionBase.sol:_sweepableBalance (457-462) and hook/RevertHookAutoLendActions.sol:autoLendDeposit (349-354)`
- **Found by:** external_calls#2
- **Judge's note:** 1 pass(es): external_calls#2. Condition: An ERC4626 share token used by hook auto-lend rebases upward. _custodiedShares stores a fixed nominal share count, so an upward share rebase is treated as sweepable balance and can be paid to another action beneficiary. This requires exotic rebasing share-token behavior.

**Description**

Auto-lend custody reserves a fixed nominal share count in `_custodiedShares` when a position deposits into an ERC4626 vault. Later `_sweepableBalance` subtracts that fixed count from the hook's current share-token balance. If the ERC4626 share token rebases upward, the hook balance grows while `_custodiedShares` remains unchanged, and the rebase increase is classified as an unrelated sweepable balance.

**Impact**

A later hook action involving the rebasing share token can transfer another position's rebasing yield to the current action beneficiary. The invariant that all auto-lend shares are excluded from sweepable balances is broken, allowing cross-position value theft or misallocation.

**Vulnerable code** (read from your files)

`hook/RevertHookActionBase.sol` lines 455-464

```solidity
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

`hook/RevertHookAutoLendActions.sol` lines 304-363

```solidity
  304      function autoLendDeposit(PoolKey calldata poolKey, uint256 tokenId, bool isUpperTrigger) external {
  305          address owner = _getOwner(tokenId, false);
  306          (, PositionInfo positionInfo) = positionManager.getPoolAndPositionInfo(tokenId);
  307          Currency lendCurrency = isUpperTrigger ? poolKey.currency1 : poolKey.currency0;
  308          address tokenAddress = Currency.unwrap(lendCurrency);
  309          IERC4626 lendVault = _autoLendVaults[tokenAddress];
  310          if (address(lendVault) == address(0) && lendCurrency.isAddressZero()) {
  311              lendVault = _autoLendVaults[address(weth)];
  312          }
  313          if (address(lendVault) == address(0)) {
  314              emit HookAutoLendFailed(address(0), lendCurrency, abi.encodeWithSignature("InvalidConfig()"));
  315              emit HookActionFailed(tokenId, Mode.AUTO_LEND);
  316              return;
  317          }
  318  
  319          (Currency currency0, Currency currency1, uint256 amount0, uint256 amount1) =
  320              _decreaseLiquidity(poolKey, tokenId, false);
  321          uint256 lendAmount = isUpperTrigger ? amount1 : amount0;
  322          if (amount0 == 0 && amount1 == 0) {
  323              emit HookActionFailed(tokenId, Mode.AUTO_LEND);
  324              return;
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
  358              _addPositionTriggers(tokenId, poolKey);
  359  
  360              emit AutoLendDeposit(tokenId, lendCurrency, lendAmount, shares);
  361          } catch (bytes memory reason) {
  362              SafeERC20.forceApprove(IERC20(depositToken), address(lendVault), 0);
  363              NativeAssetLib.unwrapIfNative(weth, lendCurrency, lendAmount);
       ...
```

**Exploit steps**

1. Register an ERC4626 vault whose share token is rebasing, and configure hook auto-lend to use that vault.
2. Have position A deposit into the vault so the hook records `autoLendShares = S` and `_custodiedShares[vault] = S`.
3. Cause the vault share token balance held by the hook to rebase from `S` to `S + G` without changing the recorded custody count.
4. Create or use a separate hook-managed position whose pool includes the vault share token and execute a hook action that sweeps leftovers.
5. `_sweepableBalance` computes the balance minus the stale reserve and treats `G` as free balance, transferring it to the second position's beneficiary instead of attributing it to position A.

---

<a id="f21"></a>

### 21. [LOW] Oracle source configuration can be changed to an incompatible or zero-freshness mode and brick live valuations

- **Location:** `oracle/V4Oracle.sol:485-546, 550-559`
- **Found by:** admin_config#1, admin_config#2
- **Judge's note:** 2 pass(es): admin_config#1, admin_config#2. Condition: The owner or emergency administrator selects an oracle mode without its source, or configures zero price-difference or feed-age tolerance. The setters permit incompatible source modes and zero freshness/deviation bounds, causing oracle reads and dependent vault operations to revert. This is a trusted configuration mistake rather than an unprivileged attack.

**Description**

setOracleMode validates only that the enum value is syntactically supported; it does not verify that the existing TokenConfig contains the required source for the new mode. For example, a token configured with Chainlink and no TWAP pool can be switched to TWAP, after which _getTWAPPriceX96 reverts with NotConfigured. Separately, setTokenConfig accepts maxFeedAge == 0, which rejects every feed update older than the current timestamp.

**Impact**

All oracle reads involving the affected token can revert, including vault loanInfo, collateral health checks, borrowing, liquidation, and automation valuation. Positions can become unliquidatable or otherwise unusable until governance restores a compatible configuration.

**Vulnerable code** (read from your files)

`oracle/V4Oracle.sol` lines 483-542

```solidity
  483      /// @param mode Oracle source mode
  484      /// @param maxDifference Maximum source price difference expressed in basis points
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
       ...
```

**Exploit steps**

1. Configure a non-reference token in Chainlink mode with no TWAP pool.
2. While live vault positions use that token, call setOracleMode(token, Mode.TWAP) as the owner or emergency admin.
3. Trigger loanInfo or getValue for an affected position.
4. _getTWAPPriceX96 finds no configured TWAP pool and reverts, blocking the dependent vault operations.
5. Alternatively, configure maxFeedAge as zero and wait until the feed update is not in the same timestamp; subsequent Chainlink reads fail the freshness check.

---

## Rejected by the judge

Kept for the record: check these if you disagree.

- **Tagged migration activates fee accounting on an unconfigured replacement** (`hook/RevertHookActionBase.sol:134-146; hook/RevertHookMigrationActions.sol:260-347`): _migratePositionState() returns before activation when the copied configuration has MODE_NONE, so tagged migration cannot activate an unconfigured replacement.
