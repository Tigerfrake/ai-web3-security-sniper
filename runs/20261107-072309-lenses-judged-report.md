# Audit report: uniswap__v4-periphery

_2026-11-07 · pipeline `lenses-judged` · model `openai/gpt-5.6-luna`_

> These findings and proofs of concept were written by a model. Nothing in this report has been compiled, run or reviewed by a person. Confirm every finding against the code before relying on it, and run every PoC before trusting it.

**Scope:** `/home/tigefrake/Documents/Web3/Contests/Sherlock/workspace/uniswap__v4-periphery/src`
**Findings:** 12 (7 medium, 5 low)

## Summary

| # | Severity | Title | Location | PoC |
|---|---|---|---|---|
| 1 | medium | [Permissionless execute plans can sweep residual MarginRouter funds from other users](#f1) | `MarginRouter.sol:366-374, 541-545, 788-796` | - |
| 2 | medium | [Full close cannot exit debt-only accounts](#f2) | `MarginRouter.sol:_closePosition and _decreasePlan` | - |
| 3 | medium | [Delta-based liquidity minting is manipulable because it lacks a minimum-liquidity bound](#f3) | `PositionManager.sol:308-333 and PositionManager.sol:394-415` | - |
| 4 | medium | [Permissioned emergency unwind skips the burn lifecycle callback](#f4) | `hooks/permissionedPools/PermissionedPositionManager.sol:76-121` | - |
| 5 | medium | [PositionManager residual balances can be swept by any caller](#f5) | `PositionManager.sol:182-187 and PositionManager.sol:271-274, PositionM` | - |
| 6 | medium | [Unauthenticated permissioned claim action can drain claims held by the manager](#f6) | `hooks/permissionedPools/PermissionedPositionManager.sol:292-304` | - |
| 7 | medium | [Permissionless pool initialization allows permanent initial-price front-running](#f7) | `base/PoolInitializer_v4.sol:13-18` | - |
| 8 | low | [PositionManager accepts a zero WETH9 address and burns user ETH during WRAP](#f8) | `base/NativeWrapper.sol:17-19; PositionManager.sol:275-279` | - |
| 9 | low | [Unbounded unsubscribe gas configuration can permanently brick subscribed positions](#f9) | `base/Notifier.sol:22-24 and base/Notifier.sol:67-81` | - |
| 10 | low | [MarginAccountFactory accepts non-contract implementations and deploys unusable accounts](#f10) | `MarginAccountFactory.sol:35-40 and 60-64` | - |
| 11 | low | [ImmutableState accepts a zero PoolManager and silently deploys unusable routers](#f11) | `base/ImmutableState.sol:22-24` | - |
| 12 | low | [Exact-input quotes mis-handle amounts above int128.max](#f12) | `lens/V4Quoter.sol:103-105 and lens/V4Quoter.sol:114-115` | - |

## Findings

<a id="f1"></a>

### 1. [MEDIUM] Permissionless execute plans can sweep residual MarginRouter funds from other users

- **Location:** `MarginRouter.sol:366-374, 541-545, 788-796`
- **Found by:** accounting#1, access_control#2, external_calls#1, adversarial#1
- **Judge's note:** 4 pass(es): accounting#1, access_control#2, external_calls#1, adversarial#1. Condition: The router holds a nonzero ERC-20 or native residual balance from a prior execute plan or unsolicited transfer. execute exposes SWEEP without associating balances with the creating caller, and address(1) resolves to the current caller. A later caller can therefore transfer residual router funds to itself.

**Description**

The public `execute` interpreter exposes `Actions.SWEEP` to every caller. `_handleCoreAction` maps the caller-supplied recipient and invokes `_sweep`, which transfers the router's entire balance of the selected currency without any per-user accounting or authorization. Although the documentation says execute plans should clear residuals, the contract does not enforce that residuals belong to the current caller or that the router is zeroed before another caller can sweep them.

**Impact**

A later untrusted caller can take ERC-20 or native currency left on the shared MarginRouter by a previous user's arbitrary execute plan, a malformed route, or another residual-producing path. The attacker can select themselves as the sweep recipient and drain the entire residual balance.

**Vulnerable code** (read from your files)

`MarginRouter.sol` lines 364-376

```solidity
  364      }
  365  
  366      /// @inheritdoc IMarginRouter
  367      function execute(bytes calldata unlockData, uint256 deadline) external payable isNotLocked checkDeadline(deadline) {
  368          _executeActions(unlockData);
  369          // clear the active account so it cannot leak into a later multicall leg within the same
  370          // transaction (transient storage persists for the whole tx, not per external call). The
  371          // NoActiveAccount guard is the backstop, and any residual value is scoped to this locker's
  372          // own account regardless, so this is defense in depth.
  373          TransientPlanState.setActiveAccount(address(0));
  374      }
  375  
  376      /// @inheritdoc IMarginRouter
```

`MarginRouter.sol` lines 539-547

```solidity
  539      ///         other opcode goes to V4Router, which reverts `UnsupportedAction` for one it does not
  540      ///         define.
  541      function _handleCoreAction(uint256 action, bytes calldata params) private {
  542          if (action == Actions.SWEEP) {
  543              (Currency currency, address to) = params.decodeCurrencyAndAddress();
  544              _sweep(currency, _mapRecipient(to));
  545          } else if (action == Actions.WRAP) {
  546              _requireWeth9();
  547              _wrap(
```

`MarginRouter.sol` lines 786-798

```solidity
  786      }
  787  
  788      /// @notice Sweeps the router's entire balance of `currency` (native included) to `to`.
  789      /// @dev The plan-builder's tool for netting the router to zero at the end of an `execute` plan.
  790      ///      Identical to PositionManager's sweep semantics.
  791      /// @param currency The token to sweep.
  792      /// @param to The recipient (already resolved through `_mapRecipient`).
  793      function _sweep(Currency currency, address to) private {
  794          uint256 balance = currency.balanceOfSelf();
  795          if (balance > 0) currency.transfer(to, balance);
  796      }
  797  
  798      /// @notice Pays the PoolManager. When the payer is this router, transfers directly; any other
```

**Exploit steps**

1. Have a victim execute a plan that leaves currency `X` on the MarginRouter, such as a route or take action whose output is retained by the router instead of being swept in the same plan.
2. Call `MarginRouter.execute` with unlock data containing a single `Actions.SWEEP` action encoded as `(X, attackerAddress)` and a valid deadline.
3. During the unlock callback, `_handleCoreAction` calls `_sweep`, which transfers the router's full `X` balance to `attackerAddress` without checking the victim or any ownership record.

---

<a id="f2"></a>

### 2. [MEDIUM] Full close cannot exit debt-only accounts

- **Location:** `MarginRouter.sol:_closePosition and _decreasePlan`
- **Found by:** lifecycle#1, edge_case_boundary#2
- **Judge's note:** 2 pass(es): lifecycle#1, edge_case_boundary#2. Condition: A position has nonzero debt but zero collateral, typically after liquidation or another venue-side state change. Full close passes zero as the withdrawal amount, but zero is OPEN_DELTA and is replaced with the router's swap collateral debt. The account then attempts to withdraw collateral from a position with none, causing the close to revert.

**Description**

When a position has nonzero debt but zero collateral, _closePosition calls _decreasePlan with collateralBefore == 0. The plan encodes ACCOUNT_WITHDRAW_COLLATERAL with amount 0, but 0 is OPEN_DELTA. During execution, _withdrawCollateral replaces OPEN_DELTA with _getFullDebt(market.collateral), which is the collateral consumed by the swap and therefore nonzero. The account then attempts to withdraw that amount from a lending position whose collateral balance is zero, causing the close to revert. The code's own interface documentation acknowledges that debt against zero collateral cannot be closed through this flow.

**Impact**

A debt-only account, which can arise after liquidation or venue-side state changes leaving residual debt, cannot be closed through the advertised decreasePosition full-close path. The user's position remains stuck in the router flow and requires an out-of-band owner escape-hatch or custom execute plan.

**Vulnerable code** (read from your files)

`MarginRouter.sol` lines 148-180

```solidity
  148      function _closePosition(DecreaseParams calldata params, address account) private {
  149          (uint256 collateralBefore, uint256 debt) = params.adapter.positionOf(account, params.market);
  150  
  151          if (debt == 0) {
  152              if (collateralBefore > 0) {
  153                  IMarginAccount(account).withdrawCollateral(params.adapter, params.market, collateralBefore, msgSender());
  154              }
  155              // no unlock ran, so no action handler emitted the snapshot; emit the terminal one here
  156              (bool read, PositionData memory position) = _readPosition(params.adapter, params.market, account);
  157              if (read) _emitPosition(params.market, account, position);
  158              _emitClosed(params, account, 0, collateralBefore, collateralBefore);
  159              return;
  160          }
  161  
  162          if (params.maxCollateralIn == 0) revert SlippageBoundRequired();
  163  
  164          // the route must deliver at least the current debt; repay all so no dust remains (resolved by
  165          // the adapter in the venue's own terms); withdraw everything; no health bound, since the
  166          // position ends empty
  167          uint256 balanceBefore = params.market.collateral.balanceOfSelf();
  168          (bytes memory actions, bytes[] memory actionParams) =
  169              _decreasePlan(params, account, debt, type(uint256).max, collateralBefore, Ltv.wrap(0));
  170          _unlockAs(account, actions, actionParams);
  171  
  172          // a route quoted with an accrual buffer over-buys debt, which repay-all leaves in the account;
  173          // return it to the caller
  174          uint256 debtOver = params.market.debt.balanceOf(account);
  175          if (debtOver > 0) IMarginAccount(account).sweep(params.market.debt, debtOver, msgSender());
  176  
  177          // the withdrawn collateral beyond what the swap consumed is the realized PnL
  178          uint256 residual = _returnCollateralGain(params.market.collateral, balanceBefore);
  179          _emitClosed(params, account, debt, collateralBefore, residual);
  180      }
```

`MarginRouter.sol` lines 260-307

```solidity
  260      function _decreasePlan(
  261          DecreaseParams calldata params,
  262          address account,
  263          uint256 requiredDelivery,
  264          uint256 repayAmount,
  265          uint256 withdrawAmount,
  266          Ltv healthBound
  267      ) private view returns (bytes memory actions, bytes[] memory actionParams) {
  268          actions = abi.encodePacked(
  269              uint8(MarginActions.ROUTE_SWAP),
  270              uint8(MarginActions.ASSERT_ACCOUNT_BALANCE),
  271              uint8(MarginActions.ACCOUNT_REPAY),
  272              uint8(MarginActions.ACCOUNT_WITHDRAW_COLLATERAL),
  273              uint8(Actions.SETTLE),
  274              uint8(MarginActions.ASSERT_HEALTH)
  275          );
  276          actionParams = new bytes[](6);
  277          // ROUTE_SWAP (universalRouter, input, maxIn, commands, inputs)
  278          // Flash-take up to maxCollateralIn of collateral and run the caller's route, which buys the
  279          // debt exact-output into the account. The unspent take is settled back, so the router then
  280          // owes the pool exactly what the swap consumed.
  281          actionParams[0] = abi.encode(
  282              params.universalRouter,
  283              params.market.collateral,
  284              uint256(params.maxCollateralIn),
  285              params.routeCommands,
  286              params.routeInputs
  287          );
  288          // ASSERT_ACCOUNT_BALANCE (currency, minAmount)
  289          // The floor is what the account held going into the unlock plus the required delivery, so
  290          // the absolute check enforces the swap delta and a pre-existing or donated balance cannot
  291          // mask a short fill.
  292          actionParams[1] = abi.encode(params.market.debt, params.market.debt.balanceOf(account) + requiredDelivery);
  293          // ACCOUNT_REPAY (adapter, market, amount)
  294          // type(uint256).max repays all, resolved by the adapter in the venue's own terms (see
  295          // ILendingAdapter.encodeRepay).
  296          actionParams[2] = abi.encode(params.adapter, params.market, repayAmount);
  297          // ACCOUNT_WITHDRAW_COLLATERAL (adapter, market, amount, to)
  298          // To the router, which pays the swap from it. OPEN_DELTA resolves to the router's remaining
  299          // collateral debt to the pool, which is what the swap consumed.
  300          actionParams[3] = abi.encode(params.adapter, params.market, withdrawAmount, address(this));
  301          // SETTLE (currency, amount, payerIsUser)
  302          // Pay the swap's collateral from the router's own balance.
  303          actionParams[4] = abi.encode(params.market.collateral, uint256(ActionConstants.OPEN_DELTA), false);
  304          // ASSERT_HEALTH (adapter, market, maxLtv)
  305          // A zero bound skips the check.
  306          actionParams[5] = abi.encode(params.adapter, params.market, healthBound);
  307      }
```

**Exploit steps**

1. Create a margin account with debt and collateral in a supported lending venue.
2. Cause the collateral to be fully removed or liquidated while leaving a nonzero residual debt.
3. Call decreasePosition with debtToRepay set to type(uint256).max and a valid nonzero maxCollateralIn.
4. Provide a route that sells collateral for enough debt to satisfy ASSERT_ACCOUNT_BALANCE.
5. The plan reaches ACCOUNT_WITHDRAW_COLLATERAL with amount OPEN_DELTA because collateralBefore was zero.
6. _withdrawCollateral resolves this to the router's nonzero collateral delta and the lending venue reverts because the account has no collateral to withdraw; the entire close transaction fails.

---

<a id="f3"></a>

### 3. [MEDIUM] Delta-based liquidity minting is manipulable because it lacks a minimum-liquidity bound

- **Location:** `PositionManager.sol:308-333 and PositionManager.sol:394-415`
- **Found by:** lifecycle#2, math_precision#1, math_precision#2, adversarial#1, adversarial#2, temporal_staleness#1, temporal_staleness#2
- **Judge's note:** 7 pass(es): lifecycle#2, math_precision#1, math_precision#2, adversarial#1, adversarial#2, temporal_staleness#1, temporal_staleness#2. Condition: The victim uses the deprecated delta-based mint or increase path and the pool price can be moved before execution. Both paths calculate liquidity from current spot price and positive credits, then enforce only maximum token-input bounds. Price manipulation can therefore make the transaction succeed with materially less liquidity than the supplied credits would otherwise produce.

**Description**

The deprecated `_increaseFromDeltas` and `_mintFromDeltas` paths derive the liquidity amount from the PoolManager's current token credits using `LiquidityAmounts.getLiquidityForAmounts(...)`, then only validate `amount0Max` and `amount1Max`. These are upper bounds on token consumption and do not assert a minimum amount of liquidity minted. A trader can therefore manipulate the pool price before the victim's transaction so that the same credited token amounts produce substantially less liquidity, while the maximum-input checks still pass. The source comments explicitly acknowledge that these paths are vulnerable to sandwich attacks and that the max checks do not protect against reduced liquidity.

**Impact**

A victim using either public delta-based action can receive materially less liquidity and therefore a smaller fee-earning position than expected despite supplying the intended token credits. An attacker can front-run and back-run the pool price around the victim's transaction to cause this adverse execution.

**Vulnerable code** (read from your files)

`PositionManager.sol` lines 306-335

```solidity
  306      /// @dev Same issue as _mintFromDeltas -- the delta-based approach provides no minimum
  307      /// liquidity protection. Use _increase() instead.
  308      function _increaseFromDeltas(uint256 tokenId, uint128 amount0Max, uint128 amount1Max, bytes calldata hookData)
  309          internal
  310          virtual
  311          onlyIfApproved(msgSender(), tokenId)
  312      {
  313          (PoolKey memory poolKey, PositionInfo info) = getPoolAndPositionInfo(tokenId);
  314  
  315          uint256 liquidity;
  316          {
  317              (uint160 sqrtPriceX96,,,) = poolManager.getSlot0(poolKey.toId());
  318  
  319              // Use the credit on the pool manager as the amounts for the mint.
  320              liquidity = LiquidityAmounts.getLiquidityForAmounts(
  321                  sqrtPriceX96,
  322                  TickMath.getSqrtPriceAtTick(info.tickLower()),
  323                  TickMath.getSqrtPriceAtTick(info.tickUpper()),
  324                  _getFullCredit(poolKey.currency0),
  325                  _getFullCredit(poolKey.currency1)
  326              );
  327          }
  328  
  329          // Note: The tokenId is used as the salt for this position, so every minted position has unique storage in the pool manager.
  330          (BalanceDelta liquidityDelta, BalanceDelta feesAccrued) =
  331              _modifyLiquidity(info, poolKey, liquidity.toInt256(), bytes32(tokenId), hookData);
  332          // Slippage checks should be done on the principal liquidityDelta which is the liquidityDelta - feesAccrued
  333          (liquidityDelta - feesAccrued).validateMaxIn(amount0Max, amount1Max);
  334      }
  335
```

`PositionManager.sol` lines 392-417

```solidity
  392      /// less liquidity is minted, and the max check never triggers.
  393      /// Use _mint() instead, which takes an explicit liquidity amount with proper slippage protection.
  394      function _mintFromDeltas(
  395          PoolKey calldata poolKey,
  396          int24 tickLower,
  397          int24 tickUpper,
  398          uint128 amount0Max,
  399          uint128 amount1Max,
  400          address owner,
  401          bytes calldata hookData
  402      ) internal {
  403          (uint160 sqrtPriceX96,,,) = poolManager.getSlot0(poolKey.toId());
  404  
  405          // Use the credit on the pool manager as the amounts for the mint.
  406          uint256 liquidity = LiquidityAmounts.getLiquidityForAmounts(
  407              sqrtPriceX96,
  408              TickMath.getSqrtPriceAtTick(tickLower),
  409              TickMath.getSqrtPriceAtTick(tickUpper),
  410              _getFullCredit(poolKey.currency0),
  411              _getFullCredit(poolKey.currency1)
  412          );
  413  
  414          _mint(poolKey, tickLower, tickUpper, liquidity, amount0Max, amount1Max, owner, hookData);
  415      }
  416  
  417      /// @dev this is overloaded with ERC721Permit_v4._burn
```

**Exploit steps**

1. The victim constructs a transaction that credits token0/token1 to the PositionManager and invokes `MINT_POSITION_FROM_DELTAS` or `INCREASE_LIQUIDITY_FROM_DELTAS` with only `amount0Max` and `amount1Max` bounds.
2. An attacker front-runs the transaction with a swap that moves the pool price close to or beyond one of the victim's tick boundaries.
3. During the victim's transaction, `_mintFromDeltas` or `_increaseFromDeltas` reads the manipulated `sqrtPriceX96` and computes liquidity from the current price using `getLiquidityForAmounts`.
4. The computed liquidity is limited by the now-unfavorable side of the position and is substantially lower than it would have been at the expected price.
5. The position modification succeeds because the resulting principal amounts do not exceed the supplied maximums; no minimum-liquidity or minimum-position-size check rejects the reduced result.
6. The attacker back-runs the price toward its original level, leaving the victim with an under-sized liquidity position.

---

<a id="f4"></a>

### 4. [MEDIUM] Permissioned emergency unwind skips the burn lifecycle callback

- **Location:** `hooks/permissionedPools/PermissionedPositionManager.sol:76-121`
- **Found by:** lifecycle#2
- **Judge's note:** 1 pass(es): lifecycle#2. Condition: A permissioned admin calls unwindPosition on a subscribed position whose subscriber depends on notifyBurn. The emergency path unsubscribes and clears the subscriber before burning, so it never invokes notifyBurn. Subscriber-side escrow or terminal accounting that requires that callback can remain stale or locked after the forced unwind.

**Description**

`unwindPosition` removes the subscriber and calls `BURN_POSITION`, but it never invokes `_removeSubscriberAndNotifyBurn`. The normal `PositionManager._burn` path invokes `notifyBurn` with the owner, position information, liquidity, and accrued fees. The emergency path instead only attempts `notifyUnsubscribe` and then deletes any reattached subscriber before burning, so a subscriber receives no burn notification for the destroyed position.

**Impact**

Subscriber contracts that use `notifyBurn` to finalize accounting, release escrow, settle claims, or record the terminal liquidity/fee state retain stale lifecycle state after the NFT and underlying position have been destroyed. This can leave subscriber-managed user funds or accounting permanently locked or inconsistent specifically on the administrator force-close path.

**Vulnerable code** (read from your files)

`hooks/permissionedPools/PermissionedPositionManager.sol` lines 74-123

```solidity
   74      /// @dev Non-zero bounds revert the burn instead of executing it below them.
   75      /// @dev Unsubscribes before burning, so the subscriber gets notifyUnsubscribe but not notifyBurn.
   76      function unwindPosition(uint256 tokenId, uint128 amount0Min, uint128 amount1Min, bytes calldata hookData)
   77          external
   78          isNotLocked
   79      {
   80          (PoolKey memory poolKey,) = getPoolAndPositionInfo(tokenId);
   81          address admin0 = _getOwner(poolKey.currency0);
   82          address admin1 = _getOwner(poolKey.currency1);
   83          if (msg.sender != admin0 && msg.sender != admin1) revert Unauthorized();
   84  
   85          address lp = ownerOf(tokenId);
   86  
   87          // Unsubscribe with the PoolManager locked so notifyUnsubscribe can't strand a delta and brick the unlock.
   88          if (positionInfo[tokenId].hasSubscriber()) {
   89              _unsubscribe(tokenId);
   90              // The locked callback can still re-attach via subscribe; clear it so a reverting notifyBurn can't brick the burn.
   91              // Its notifyUnsubscribe is deliberately not called (attacker-chosen), but emit Unsubscription so indexers stay balanced.
   92              if (positionInfo[tokenId].hasSubscriber()) {
   93                  address reattached = address(subscriber[tokenId]);
   94                  delete subscriber[tokenId];
   95                  _setUnsubscribed(tokenId);
   96                  emit Unsubscription(tokenId, reattached);
   97              }
   98          }
   99  
  100          // Approve so BURN_POSITION passes onlyIfApproved.
  101          // ERC-721 _burn clears getApproved as part of its teardown, so the approval is self-cleaning.
  102          getApproved[tokenId] = msg.sender;
  103  
  104          // Burn the position; settle both currencies as 6909 claims to this contract.
  105          bytes memory actions =
  106              abi.encodePacked(uint8(Actions.BURN_POSITION), uint8(Actions.MINT_6909), uint8(Actions.MINT_6909));
  107          bytes[] memory params = new bytes[](3);
  108          params[0] = abi.encode(tokenId, amount0Min, amount1Min, hookData);
  109          params[1] = abi.encode(poolKey.currency0);
  110          params[2] = abi.encode(poolKey.currency1);
  111          poolManager.unlock(abi.encode(actions, params));
  112  
  113          // Reads the full 6909 balance, not a burn delta: the burn output plus any stray MINT_6909 claims
  114          // parked in this contract.
  115          uint256 amount0 = poolManager.balanceOf(address(this), poolKey.currency0.toId());
  116          uint256 amount1 = poolManager.balanceOf(address(this), poolKey.currency1.toId());
  117  
  118          // Deliver the real asset to the LP, then the admin; on any grief, hand over the 6909 claim instead.
  119          _deliverCurrency(poolKey.currency0, lp, tokenId, amount0);
  120          _deliverCurrency(poolKey.currency1, lp, tokenId, amount1);
  121      }
  122  
  123      /// @notice Burn an ERC-6909 claim on the PoolManager and transfer the underlying currency to `to`.
```

**Exploit steps**

1. An LP mints a permissioned position and subscribes it to a subscriber contract whose terminal accounting is performed in `notifyBurn`.
2. The permissioned-token administrator calls `unwindPosition` for that NFT, using the emergency path rather than the normal user burn path.
3. `unwindPosition` calls `_unsubscribe` and may notify `notifyUnsubscribe`, but then executes `BURN_POSITION`; the dispatcher clears the NFT and liquidity without calling `notifyBurn`.
4. The subscriber's burn-dependent cleanup never executes even though the position has irreversibly left the NFT and PoolManager lifecycle, leaving its external state or escrow stale.

---

<a id="f5"></a>

### 5. [MEDIUM] PositionManager residual balances can be swept by any caller

- **Location:** `PositionManager.sol:182-187 and PositionManager.sol:271-274, PositionManager.sol:498-502`
- **Found by:** access_control#2, adversarial#1
- **Judge's note:** 2 pass(es): access_control#2, adversarial#1. Condition: PositionManager holds a nonzero native or ERC-20 balance reachable by SWEEP. modifyLiquiditiesWithoutUnlock is externally callable without a PoolManager authorization check, and its dispatcher permits SWEEP to the caller. Any residual manager balance can consequently be taken by an arbitrary caller.

**Description**

modifyLiquiditiesWithoutUnlock is callable by anyone and only applies isNotLocked; it does not require the PoolManager to be unlocked or otherwise restrict execution to an authorized caller. Its dispatcher supports SWEEP, and _sweep transfers the PositionManager's entire balance of the selected currency to the supplied recipient. Because address(1) is mapped to msgSender, any caller can direct residual native or ERC-20 balances to themselves.

**Impact**

Any native currency or ERC-20 tokens left in PositionManager, including excess msg.value or dust from a user's liquidity operation, can be permanently stolen by the next permissionless caller.

**Vulnerable code** (read from your files)

`PositionManager.sol` lines 180-189

```solidity
  180  
  181      /// @inheritdoc IPositionManager
  182      function modifyLiquiditiesWithoutUnlock(bytes calldata actions, bytes[] calldata params)
  183          external
  184          payable
  185          isNotLocked
  186      {
  187          _executeActionsWithoutUnlock(actions, params);
  188      }
  189
```

`PositionManager.sol` lines 269-276

```solidity
  269                  _clearOrTake(currency, amountMax);
  270                  return;
  271              } else if (action == Actions.SWEEP) {
  272                  (Currency currency, address to) = params.decodeCurrencyAndAddress();
  273                  _sweep(currency, _mapRecipient(to));
  274                  return;
  275              } else if (action == Actions.WRAP) {
  276                  uint256 amount = params.decodeUint256();
```

`PositionManager.sol` lines 496-504

```solidity
  496      }
  497  
  498      /// @notice Sweeps the entire contract balance of specified currency to the recipient
  499      function _sweep(Currency currency, address to) internal virtual {
  500          uint256 balance = currency.balanceOfSelf();
  501          if (balance > 0) currency.transfer(to, balance);
  502      }
  503  
  504      /// @dev if there is a subscriber attached to the position, this function will notify the subscriber
```

**Exploit steps**

1. A user calls modifyLiquidities with more native value than the actions consume, or otherwise leaves an ERC-20 balance on PositionManager.
2. After the user's transaction completes, an attacker calls modifyLiquiditiesWithoutUnlock with one SWEEP action.
3. The attacker encodes the residual currency and recipient address(1).
4. The call passes isNotLocked, dispatches SWEEP without needing a PoolManager unlock, maps address(1) to the attacker, and transfers the entire PositionManager balance to the attacker.

---

<a id="f6"></a>

### 6. [MEDIUM] Unauthenticated permissioned claim action can drain claims held by the manager

- **Location:** `hooks/permissionedPools/PermissionedPositionManager.sol:292-304`
- **Found by:** external_calls#2
- **Judge's note:** 1 pass(es): external_calls#2. Condition: PermissionedPositionManager holds a nonzero ERC-6909 claim for the selected currency. UNWIND_WITH_FALLBACK burns claims owned by the manager and sends the underlying to an arbitrary recipient without checking the caller. A caller can therefore drain any claim balance parked on the manager.

**Description**

The PermissionedPositionManager action dispatcher exposes UNWIND_WITH_FALLBACK through the public modifyLiquidities action interpreter. Unlike withdrawClaim, this branch does not verify that the caller owns the ERC-6909 claim or is an authorized operator, and it accepts an arbitrary recipient: it calls poolManager.burn(address(this), currency.toId(), amount) followed by poolManager.take(currency, to, amount). Any ERC-6909 claims held by the PositionManager contract can therefore be transferred to an attacker. The same dispatcher also exposes MINT_6909 at lines 293-297, allowing a user to leave liquidity-withdrawal claims parked on the manager; _deliverCurrency subsequently reads the manager's entire claim balance at lines 113-120 rather than only the claims generated by the current unwind.

**Impact**

Any claim balance held by the PermissionedPositionManager can be stolen by an arbitrary caller. Claims accidentally or intentionally created with MINT_6909 can also become inaccessible to the originating LP and may be misallocated to a later unwind recipient.

**Vulnerable code** (read from your files)

`hooks/permissionedPools/PermissionedPositionManager.sol` lines 290-306

```solidity
  290      ///      plus the BURN_6909 primitive used by `withdrawClaim`. All other actions fall through to the base
  291      ///      PositionManager dispatcher.
  292      function _handleAction(uint256 action, bytes calldata params) internal override {
  293          if (action == Actions.MINT_6909) {
  294              // Settle this contract's full positive delta for `currency` as a 6909 claim to itself.
  295              Currency currency = params.decodeCurrency();
  296              poolManager.mint(address(this), currency.toId(), _getFullCredit(currency));
  297              return;
  298          }
  299          if (action == Actions.UNWIND_WITH_FALLBACK) {
  300              // Burn this contract's claim for `currency` and take the real asset to `to`.
  301              (Currency currency, address to, uint256 amount) = params.decodeCurrencyAddressAndUint256();
  302              poolManager.burn(address(this), currency.toId(), amount);
  303              poolManager.take(currency, to, amount);
  304              return;
  305          }
  306          if (action == Actions.BURN_6909) {
```

**Exploit steps**

1. Cause the PermissionedPositionManager to hold an ERC-6909 claim, for example by owning a position, decreasing its liquidity, and submitting a plan containing DECREASE_LIQUIDITY followed by MINT_6909; MINT_6909 mints the positive delta to address(this).
2. As an unrelated attacker, call PermissionedPositionManager.modifyLiquidities with one action byte equal to Actions.UNWIND_WITH_FALLBACK (0x19).
3. Encode the action parameters as the claimed currency, the attacker's address, and an amount up to poolManager.balanceOf(address(permissionedPositionManager), currency.toId()).
4. The dispatcher burns the manager-held claim and takes the underlying currency directly to the attacker without checking claim ownership or authorization.

---

<a id="f7"></a>

### 7. [MEDIUM] Permissionless pool initialization allows permanent initial-price front-running

- **Location:** `base/PoolInitializer_v4.sol:13-18`
- **Found by:** adversarial#2
- **Judge's note:** 1 pass(es): adversarial#2. Condition: The pool is uninitialized and a victim submits an initialize-plus-mint flow based on an assumed initial price. Anyone can initialize the pool first at an arbitrary price, while the victim's initializer catches the failure and continues. The subsequent mint can then execute at an attacker-selected composition or revert due to the victim's bounds.

**Description**

initializePool() is callable by anyone and directly forwards the caller-supplied sqrtPriceX96 to PoolManager.initialize(). If initialization fails because another transaction initialized the pool first, the function catches the failure and returns type(int24).max instead of reverting. This is specifically usable inside multicall: a victim's initializePool followed by mint action can continue against the attacker-selected initial price.

**Impact**

An attacker can front-run a not-yet-initialized pool and permanently choose its starting price. A victim's atomic create-and-mint transaction can then mint at an attacker-selected price, exceed its intended token composition bounds and revert, or execute with materially adverse asset proportions. The attacker can repeatedly grief pool creators until they adjust their transaction.

**Vulnerable code** (read from your files)

`base/PoolInitializer_v4.sol` lines 11-20

```solidity
   11  abstract contract PoolInitializer_v4 is ImmutableState, IPoolInitializer_v4 {
   12      /// @inheritdoc IPoolInitializer_v4
   13      function initializePool(PoolKey calldata key, uint160 sqrtPriceX96) external payable returns (int24) {
   14          try poolManager.initialize(key, sqrtPriceX96) returns (int24 tick) {
   15              return tick;
   16          } catch {
   17              return type(int24).max;
   18          }
   19      }
   20  }
```

**Exploit steps**

1. Identify a pool key for which PoolManager.getSlot0(poolId) is uninitialized.
2. Before the legitimate creator's initializePool-plus-mint transaction is mined, submit initializePool(poolKey, attackerChosenSqrtPriceX96).
3. PoolManager initializes the pool at the attacker's price.
4. The victim's transaction reaches initializePool(); PoolManager.initialize() reverts because the pool already exists, but PoolInitializer_v4 catches the revert and returns type(int24).max.
5. The remaining multicall mint actions execute against the attacker-selected pool price, causing adverse token amounts or a denial of the intended mint.

---

<a id="f8"></a>

### 8. [LOW] PositionManager accepts a zero WETH9 address and burns user ETH during WRAP

- **Location:** `base/NativeWrapper.sol:17-19; PositionManager.sol:275-279`
- **Found by:** admin_config#2
- **Judge's note:** 1 pass(es): admin_config#2. Condition: Deployment sets WETH9 to address(0) or another nonfunctional address and a user invokes WRAP with ETH. PositionManager's WRAP path does not validate WETH9 before calling deposit. With a zero or invalid target, the call can succeed while the supplied ETH is transferred away without producing wrapped tokens.

**Description**

NativeWrapper accepts any WETH9 address, including address(0), without validating that it contains contract code. Unlike MarginRouter, PositionManager's WRAP action does not call a WETH9-support check before invoking `_wrap`. With WETH9 set to address(0), `_wrap` executes `WETH9.deposit{value: amount}()` against an account with no code. The call succeeds while transferring the ETH value to the zero address, and the PositionManager receives no WETH.

**Impact**

On a PositionManager deployment configured with a zero or invalid WETH9 address, users invoking the payable WRAP action permanently lose the ETH supplied to the action. The transaction can succeed without producing wrapped tokens.

**Vulnerable code** (read from your files)

`base/NativeWrapper.sol` lines 15-21

```solidity
   15      error InvalidEthSender();
   16  
   17      constructor(IWETH9 _weth9) {
   18          WETH9 = _weth9;
   19      }
   20  
   21      /// @dev The amount should already be <= the current balance in this contract.
```

`PositionManager.sol` lines 273-281

```solidity
  273                  _sweep(currency, _mapRecipient(to));
  274                  return;
  275              } else if (action == Actions.WRAP) {
  276                  uint256 amount = params.decodeUint256();
  277                  _wrap(_mapWrapUnwrapAmount(CurrencyLibrary.ADDRESS_ZERO, amount, Currency.wrap(address(WETH9))));
  278                  return;
  279              } else if (action == Actions.UNWRAP) {
  280                  uint256 amount = params.decodeUint256();
  281                  _unwrap(_mapWrapUnwrapAmount(Currency.wrap(address(WETH9)), amount, CurrencyLibrary.ADDRESS_ZERO));
```

**Exploit steps**

1. Deploy PositionManager with `IWETH9(address(0))` or another non-contract address as `_weth9`.
2. Call `modifyLiquidities` with nonzero `msg.value` and an action sequence containing `Actions.WRAP`.
3. Use a WRAP parameter amount equal to the supplied ETH.
4. PositionManager calls `_wrap`, which calls `deposit` on the invalid WETH9 address and transfers the ETH away without minting WETH.
5. The call completes without a WETH balance being created, leaving the supplied ETH irrecoverable.

---

<a id="f9"></a>

### 9. [LOW] Unbounded unsubscribe gas configuration can permanently brick subscribed positions

- **Location:** `base/Notifier.sol:22-24 and base/Notifier.sol:67-81`
- **Found by:** admin_config#2
- **Judge's note:** 1 pass(es): admin_config#2. Condition: The manager is deployed with an unsubscribeGasLimit that cannot be met, especially when subscribed callbacks are present. The constructor accepts an infeasible gas limit, while _unsubscribe reverts before the callback when gasleft is below that limit. Such a configuration can prevent unsubscribe, and subscriber callbacks can then block modification or burning.

**Description**

The constructor stores `_unsubscribeGasLimit` without an upper-bound or feasibility check. `_unsubscribe` reverts whenever `gasleft() < unsubscribeGasLimit` before attempting the unsubscribe callback. If the configured value exceeds the maximum gas available in a transaction, every unsubscribe attempt permanently reverts. A malicious subscriber can additionally revert modification and burn callbacks, leaving no usable exit path.

**Impact**

A misconfigured PositionManager can permanently prevent holders from unsubscribing positions. If a subscribed contract reverts `notifyModifyLiquidity` and `notifyBurn`, the associated liquidity position cannot be modified or burned, stranding its underlying liquidity.

**Vulnerable code** (read from your files)

`base/Notifier.sol` lines 20-26

```solidity
   20      mapping(uint256 tokenId => ISubscriber subscriber) public subscriber;
   21  
   22      constructor(uint256 _unsubscribeGasLimit) {
   23          unsubscribeGasLimit = _unsubscribeGasLimit;
   24      }
   25  
   26      /// @notice Only allow callers that are approved as spenders or operators of the tokenId
```

`base/Notifier.sol` lines 65-83

```solidity
   65      }
   66  
   67      function _unsubscribe(uint256 tokenId) internal {
   68          ISubscriber _subscriber = subscriber[tokenId];
   69  
   70          if (_subscriber == NO_SUBSCRIBER) revert NotSubscribed();
   71          _setUnsubscribed(tokenId);
   72  
   73          delete subscriber[tokenId];
   74  
   75          if (address(_subscriber).code.length > 0) {
   76              // require that the remaining gas is sufficient to notify the subscriber
   77              // otherwise, users can select a gas limit where .notifyUnsubscribe hits OutOfGas yet the
   78              // transaction/unsubscription can still succeed
   79              if (gasleft() < unsubscribeGasLimit) GasLimitTooLow.selector.revertWith();
   80              try _subscriber.notifyUnsubscribe{gas: unsubscribeGasLimit}(tokenId) {} catch {}
   81          }
   82  
   83          emit Unsubscription(tokenId, address(_subscriber));
```

**Exploit steps**

1. Deploy PositionManager with `unsubscribeGasLimit` set above the maximum practical transaction gas, such as `type(uint256).max`.
2. Mint a liquidity-position NFT and subscribe it to a contract whose `notifySubscribe` succeeds but whose `notifyModifyLiquidity` and `notifyBurn` callbacks revert.
3. Attempt to call `unsubscribe`; `_unsubscribe` always sees `gasleft() < unsubscribeGasLimit` and reverts with `GasLimitTooLow`.
4. Attempt to decrease or burn the position; the subscriber callback reverts those operations as well.
5. The position remains subscribed and its liquidity cannot be exited through the PositionManager.

---

<a id="f10"></a>

### 10. [LOW] MarginAccountFactory accepts non-contract implementations and deploys unusable accounts

- **Location:** `MarginAccountFactory.sol:35-40 and 60-64`
- **Found by:** admin_config#2
- **Judge's note:** 1 pass(es): admin_config#2. Condition: A trusted deployment supplies a non-contract, nonzero account implementation. The factory checks only for address(0), so clones can delegate to an EOA or other code-less address. Those accounts are unusable and funds sent to them may be irrecoverable.

**Description**

The factory validates only that `accountImplementation_ != address(0)` and never checks `accountImplementation_.code.length`. A nonzero EOA or otherwise invalid address can therefore be used as the clone implementation. Clones deployed against an EOA delegate calls to an address with no code, returning empty data instead of executing MarginAccount logic.

**Impact**

A router deployed with a non-contract implementation cannot operate its MarginAccounts: account primitives revert during return-data decoding or otherwise perform no account logic. Any tokens sent directly to the resulting clone addresses have no functional owner or sweep path and can be permanently locked.

**Vulnerable code** (read from your files)

`MarginAccountFactory.sol` lines 33-42

```solidity
   33      event AccountCreated(address indexed owner, address indexed account, uint256 subId);
   34  
   35      /// @param accountImplementation_ The MarginAccount implementation that clones delegate to.
   36      constructor(address accountImplementation_) { //@audit-ok
   37          if (accountImplementation_ == address(0)) revert ZeroAddress();
   38          accountImplementation = accountImplementation_;
   39          manager = address(this);
   40      }
   41  
   42      /// @notice The deterministic address of an owner's account for a given subId, whether or not it
```

`MarginAccountFactory.sol` lines 58-66

```solidity
   58      /// @param subId The sub-account index.
   59      /// @return account The deployed (or already-existing) account address.
   60      function createAccount(address owner, uint256 subId) public virtual returns (address account) { //@audit-ok
   61          account = accountOf(owner, subId);
   62          if (account.code.length == 0) {
   63              LibClone.cloneDeterministic(accountImplementation, _args(owner), _salt(owner, subId));
   64              emit AccountCreated(owner, account, subId);
   65          }
   66      }
```

**Exploit steps**

1. Deploy MarginRouter with a nonzero EOA address as `accountImplementation_`.
2. Call `createAccount(owner, subId)` to deploy the deterministic clone; the factory accepts the configuration.
3. Call `addCollateral`, `increasePosition`, or another account primitive for that account; the clone delegates to the EOA and returns no valid function result, causing the operation to revert or fail.
4. Transfer ERC-20 tokens directly to the predicted clone address.
5. Because the clone has no functioning MarginAccount implementation, no owner or manager operation can sweep or recover those tokens.

---

<a id="f11"></a>

### 11. [LOW] ImmutableState accepts a zero PoolManager and silently deploys unusable routers

- **Location:** `base/ImmutableState.sol:22-24`
- **Found by:** admin_config#2
- **Judge's note:** 1 pass(es): admin_config#2. Condition: A trusted deployment supplies a zero or nonfunctional PoolManager address. ImmutableState accepts the address without validating code or nonzero status, allowing deployments whose unlock and callback paths cannot operate.

**Description**

The ImmutableState constructor stores `_poolManager` without checking for address(0) or contract code. SafeCallback subsequently requires `msg.sender == address(poolManager)`, which is impossible when the configured address is zero, and all unlock entry points call the zero address as if it were the PoolManager.

**Impact**

PositionManager deployments cannot execute liquidity actions, and MarginRouter deployments cannot execute leveraged increase/decrease or arbitrary unlock plans when configured with a zero PoolManager. The deployment succeeds despite the protocol's core execution paths being permanently unusable.

**Vulnerable code** (read from your files)

`base/ImmutableState.sol` lines 20-25

```solidity
   20      }
   21  
   22      constructor(IPoolManager _poolManager) {
   23          poolManager = _poolManager;
   24      }
   25  }
```

**Exploit steps**

1. Deploy PositionManager or MarginRouter with `IPoolManager(address(0))`.
2. Call a core operation such as `modifyLiquidities` on PositionManager or `increasePosition` on MarginRouter.
3. The contract attempts to call `unlock` on address(0), which has no implementation and produces no valid return data.
4. The operation reverts, while `unlockCallback` can never be reached because `onlyPoolManager` would require a call from address(0).
5. All future PoolManager-dependent operations remain unavailable because the address is immutable.

---

<a id="f12"></a>

### 12. [LOW] Exact-input quotes mis-handle amounts above int128.max

- **Location:** `lens/V4Quoter.sol:103-105 and lens/V4Quoter.sol:114-115`
- **Found by:** adversarial#2, edge_case_boundary#1
- **Judge's note:** 2 pass(es): adversarial#2, edge_case_boundary#1. Condition: The quoter receives an exact amount greater than type(int128).max. The exact-input quote paths downcast uint128 amounts to int128 before negation, so large values can become positive exact-output specifications. This produces an invalid quote, but the required amount is an extreme boundary condition.

**Description**

The exact-input quote paths convert the caller-supplied `uint128 exactAmount` to `int128` before converting it to `int256`: `-int256(int128(amountIn))` and `-int256(int128(params.exactAmount))`. Values above `type(int128).max` wrap during the signed downcast. For example, `uint128.max` becomes `int128(-1)`, and applying the unary minus produces a positive amount specification of 1, changing the simulated swap from exact-input to exact-output.

**Impact**

The quoter returns a result for a different trade than the one requested. A route builder or integration using the quote can set slippage limits and funding amounts based on a fabricated quote, potentially causing a large exact-input trade to execute with an invalid minimum-output bound or causing the trade to fail unexpectedly.

**Vulnerable code** (read from your files)

`lens/V4Quoter.sol` lines 101-107

```solidity
  101              (PoolKey memory poolKey, bool zeroForOne) = pathKey.getPoolAndSwapDirection(inputCurrency);
  102  
  103              swapDelta = _swap(poolKey, zeroForOne, -int256(int128(amountIn)), pathKey.hookData);
  104  
  105              amountIn = zeroForOne ? uint128(swapDelta.amount1()) : uint128(swapDelta.amount0());
  106              inputCurrency = pathKey.intermediateCurrency;
  107          }
```

`lens/V4Quoter.sol` lines 112-117

```solidity
  112      /// @dev external function called within the _unlockCallback, to simulate a single-hop exact input swap, then revert with the result
  113      function _quoteExactInputSingle(QuoteExactSingleParams calldata params) external selfOnly returns (bytes memory) {
  114          BalanceDelta swapDelta =
  115              _swap(params.poolKey, params.zeroForOne, -int256(int128(params.exactAmount)), params.hookData);
  116  
  117          // the output delta of a swap is positive
```

**Exploit steps**

1. Call `quoteExactInputSingle` or `quoteExactInput` with `exactAmount = type(uint128).max` or any value greater than `type(int128).max`.
2. The quoter casts the value to `int128`, wrapping it into a negative signed number.
3. The unary negation converts the wrapped value into a positive `amountSpecified`, so PoolManager simulates an exact-output swap rather than the requested exact-input swap.
4. The quoter catches the simulated revert and returns the resulting quote as if it corresponded to the original large exact-input amount.

---

## Rejected by the judge

Kept for the record: check these if you disagree.

- **Per-hop price bounds ignore token decimal differences** (`V4Router.sol:96-100, V4Router.sol:124-127, V4Router.sol:152-156, V4Router.sol:190-193`): The router and interface explicitly define minHopPriceX36 as amountOut multiplied by 1e36 and divided by raw amountIn. Decimal normalization is not part of this API, so callers using human-unit prices are supplying incompatible bounds rather than exposing a code contradiction.
