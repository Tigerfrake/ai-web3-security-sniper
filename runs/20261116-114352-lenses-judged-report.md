# Audit report: BitChill-Audit

_2026-11-16 · pipeline `lenses-judged` · model `openai/gpt-5.6-luna`_

> These findings and proofs of concept were written by a model. Nothing in this report has been compiled, run or reviewed by a person. Confirm every finding against the code before relying on it, and run every PoC before trusting it.

**Scope:** `/home/tigefrake/Documents/Web3/Contests/KannAudits/BitChill-Audit/src`
**Findings:** 14 (5 medium, 9 low)

## Summary

| # | Severity | Title | Location | PoC |
|---|---|---|---|---|
| 1 | medium | [Lending withdrawals can overpay when share conversion rounds up](#f1) | `LendingHandler.sol:164-177 and LendingHandler.sol:334-347` | - |
| 2 | medium | [Lending batch redemption can overfund a row and redistribute another user's principal](#f2) | `LendingHandler.sol:197-209 and PurchaseRbtc.sol:164-169` | - |
| 3 | medium | [MoC purchase handlers never approve the MoC proxy to pull stablecoins](#f3) | `PurchaseMoc.sol:43-53` | - |
| 4 | medium | [Allowlisted swapper can permanently lock all user exits without executing a purchase](#f4) | `DcaManager.sol:370-380` | - |
| 5 | medium | [Allowlisted swappers can bypass the caller slippage bound](#f5) | `DcaManager.sol:521-542; PurchaseRbtc.sol:55-65` | - |
| 6 | low | [Zero valid oracle price causes a division-by-zero denial of service](#f6) | `PurchaseUniswap.sol:270-279 (_getAmountOutLowerBound)` | - |
| 7 | low | [Fee-on-transfer withdrawals debit the full amount while paying less](#f7) | `TokenHandler.sol:80-84 and DcaManager.sol:748-760` | - |
| 8 | low | [Oracle setter accepts non-contract addresses and can halt live Uniswap purchases](#f8) | `PurchaseUniswap.sol:178-185` | - |
| 9 | low | [Fee collector changes can permanently strand accumulated rBTC fees](#f9) | `PurchaseFees.sol:setFeeCollector; PurchaseRbtc.sol:_creditFee and _wit` | - |
| 10 | low | [Token purchase minimum can exceed the schedule's representable range](#f10) | `DcaManager.sol:418-423` | - |
| 11 | low | [Handler assignment is not bound to the DcaManager serving the pair](#f11) | `OperationsAdmin.sol:102-105` | - |
| 12 | low | [Zero schedule cap disables all new schedule creation](#f12) | `DcaManager.sol:412-415` | - |
| 13 | low | [Owner can disable the Uniswap oracle price floor](#f13) | `PurchaseUniswap.sol:162-176` | - |
| 14 | low | [Zero-valued lending positions can be debited without any payout](#f14) | `DcaManager.sol:737-760 and LendingHandler.sol:164-177` | - |

## Findings

<a id="f1"></a>

### 1. [MEDIUM] Lending withdrawals can overpay when share conversion rounds up

- **Location:** `LendingHandler.sol:164-177 and LendingHandler.sol:334-347`
- **Found by:** accounting#1, math_precision#2, adversarial#1, adversarial#2
- **Judge's note:** 4 pass(es): accounting#1, math_precision#2, adversarial#1, adversarial#2. Condition: A lending position uses a share-to-stablecoin conversion where the requested amount is not an exact multiple of the exchange rate. Ceiling conversion burns shares worth more than the requested principal or accrued interest, while the manager debits only the requested amount. This can leave the lending position undercollateralized and shifts the shortfall to remaining claims.

**Description**

A requested stablecoin amount is converted to receipt shares with `Math.ceilDiv` in `_stablecoinToShares`. The handler then redeems those shares and returns the entire measured stablecoin proceeds, without constraining the proceeds to the requested amount. Meanwhile, DcaManager debits only the requested amount at `DcaManager.sol:748-760`. For exchange rates where the rounded-up share amount is worth more than the request, the excess is paid from the user's principal while the schedule is reduced only by the smaller request. The same issue exists for `withdrawInterest`, where a small positive interest amount can round up to a full share redemption and consume principal-backed shares.

**Impact**

Users can split withdrawals or interest withdrawals into many small requests and extract rounding excess from their lending position. The schedule ledger and virtual share balance become under-collateralized because the handler pays more stablecoin than the manager debits.

**Vulnerable code** (read from your files)

`LendingHandler.sol` lines 162-179

```solidity
  162       *      Shares worth nothing redeem nothing, and no zero transfer is made.
  163       */
  164      function _withdrawToken(address user, uint256 withdrawalAmount) internal virtual override returns (uint256) { //@audit-ok
  165          uint256 exchangeRate = _exchangeRate();
  166          uint256 userShares = s_shares[user];
  167          uint256 totalStablecoinInLending = _sharesToStablecoin(userShares, exchangeRate);
  168  
  169          if (totalStablecoinInLending < withdrawalAmount) {
  170              emit LendingHandler__WithdrawalAmountAdjusted(user, withdrawalAmount, totalStablecoinInLending);
  171              withdrawalAmount = totalStablecoinInLending;
  172          }
  173  
  174          // Pay out what the redemption actually produced, which may be less than requested
  175          withdrawalAmount = _redeemShares(user, userShares, withdrawalAmount, exchangeRate);
  176          if (withdrawalAmount == 0) return 0;
  177          return super._withdrawToken(user, withdrawalAmount);
  178      }
  179
```

`LendingHandler.sol` lines 332-349

```solidity
  332       *      Zero shares is a no-op, and a positive burn with no payout reverts.
  333       */
  334      function _redeemShares(address user, uint256 userShares, uint256 stablecoinAmount, uint256 exchangeRate) //@audit-ok
  335          private
  336          returns (uint256 stablecoinReceived)
  337      {
  338          uint256 sharesToRedeem = _stablecoinToShares(stablecoinAmount, exchangeRate);
  339          if (sharesToRedeem == 0) {
  340              return 0;
  341          }
  342          _setUserShares(user, userShares, userShares - sharesToRedeem);
  343          stablecoinReceived = _measuredProtocolRedeem(sharesToRedeem, exchangeRate);
  344          if (stablecoinReceived == 0) {
  345              revert LendingHandler__ZeroStablecoinReceived(sharesToRedeem);
  346          }
  347          emit LendingHandler__SharesRedeemed(user, stablecoinReceived, sharesToRedeem);
  348      }
  349
```

**Exploit steps**

1. Use a lending route whose exchange rate is not an exact integral conversion between stablecoin units and receipt shares.
2. Ensure the account has enough booked shares and schedule balance for repeated withdrawals.
3. Choose a withdrawal amount `x` such that `ceil(x * exchangeRateDecimals / exchangeRate)` is one or more shares whose rounded-down stablecoin value is greater than `x`.
4. Call `withdrawToken` with `x`; the manager reduces the schedule by only `x`, while the handler burns the rounded-up shares and transfers the larger measured redemption amount.
5. Repeat with additional small or deliberately chosen amounts while shares remain, extracting the cumulative rounding excess.
6. The same sequence can be performed through `withdrawTokenAndInterest` or bulk interest withdrawal when the calculated interest is smaller than the value of the rounded-up share debit.

---

<a id="f2"></a>

### 2. [MEDIUM] Lending batch redemption can overfund a row and redistribute another user's principal

- **Location:** `LendingHandler.sol:197-209 and PurchaseRbtc.sol:164-169`
- **Found by:** accounting#1, math_precision#2, adversarial#2
- **Judge's note:** 3 pass(es): accounting#1, math_precision#2, adversarial#2. Condition: A lending batch has multiple rows and share rounding causes a row's redeemed value to exceed its nominal purchase amount. The handler burns rounded-up shares but leaves nominal purchase amounts unchanged when users have sufficient shares. PurchaseRbtc then allocates output and fees using nominal weights, redistributing rounding surplus between rows.

**Description**

LendingHandler._batchRetrieveStablecoin converts each nominal purchase amount to shares with Math.ceil(amount * scale / exchangeRate). When the buyer has enough shares, it leaves purchaseAmounts[i] unchanged even though redeeming the rounded-up share amount can produce more stablecoin than the nominal amount. PurchaseRbtc then allocates the measured redemption output using the unchanged nominal purchaseAmounts as the denominator. Thus a row's extra redeemed value is distributed to all rows according to nominal amounts rather than according to the value actually redeemed by each buyer.

**Impact**

A malicious allowlisted swapper who is also a buyer can include a victim's due lending schedule in the same batch as the attacker's schedule. The victim's row can burn receipt shares worth materially more than its nominal schedule debit, while the attacker receives an outsized share of the resulting rBTC. The victim's lending position loses the excess value and the DCA schedule is reduced only by the nominal amount.

**Vulnerable code** (read from your files)

`LendingHandler.sol` lines 195-211

```solidity
  195          uint256 purchaseCount = users.length;
  196          for (uint256 i; i < purchaseCount; ++i) {
  197              uint256 sharesToRedeem = _stablecoinToShares(purchaseAmounts[i], exchangeRate);
  198              uint256 userShares = s_shares[users[i]];
  199              if (sharesToRedeem > userShares) {
  200                  purchaseAmounts[i] = _sharesToStablecoin(userShares, exchangeRate);
  201                  if (purchaseAmounts[i] == 0) {
  202                      revert LendingHandler__ZeroShareValue(users[i], sharesToRedeem, userShares);
  203                  }
  204                  sharesToRedeem = userShares;
  205              }
  206              unchecked {
  207                  _setUserShares(users[i], userShares, userShares - sharesToRedeem);
  208              }
  209              totalSharesToRedeem += sharesToRedeem;
  210              // Per-user facts on this path are `UserSharesUpdated` (exact virtual debit) and, after
  211              // the protocol call, one measured `SharesRedeemedBatch`. Do not emit `SharesRedeemed`
```

`PurchaseRbtc.sol` lines 162-171

```solidity
  162      ) private {
  163          uint256 purchaseCount = buyers.length;
  164          for (uint256 i; i < purchaseCount; ++i) {
  165              uint256 userRbtc;
  166              unchecked {
  167                  userRbtc = totalPurchasedRbtc * netWeights[i] / purchaseAmountsSum;
  168              }
  169              uint256 userStablecoinSpent = totalStablecoinRetrieved * purchaseAmounts[i] / purchaseAmountsSum;
  170              // Skip zero floors so a never-credited user is not marked live.
  171              if (userRbtc != 0) _creditRbtc(buyers[i], userRbtc);
```

**Exploit steps**

1. Use a lending handler whose exchange rate is 3 times its share scale, and configure the token minimum purchase amount to 1 base unit. A corresponding state can arise after lending interest accrues.
2. Have a victim hold one receipt share and a due schedule with purchaseAmount = 1 and tokenBalance = 1.
3. Have the attacker hold sufficient shares and a due schedule with purchaseAmount = 100 and tokenBalance = 100.
4. As an allowlisted swapper, submit one batch containing the victim row and the attacker's row, with zero caller minimum output if necessary.
5. For the victim row, _stablecoinToShares(1, 3*scale) returns 1 share, which is not greater than the victim's available shares, so purchaseAmounts[0] remains 1. The protocol redemption nevertheless produces 3 stablecoin units for that row's share.
6. The attacker row nominally contributes 100, while the batch actually redeems approximately 105 stablecoin units. PurchaseRbtc allocates output using the nominal denominator 101, giving the attacker 100/101 of the rBTC instead of approximately 102/105 based on actual redeemed value.
7. The victim receives only 1/101 of the output despite losing approximately 3 stablecoin units of lending value, and the victim's schedule balance decreases by only 1.

---

<a id="f3"></a>

### 3. [MEDIUM] MoC purchase handlers never approve the MoC proxy to pull stablecoins

- **Location:** `PurchaseMoc.sol:43-53`
- **Found by:** accounting#2, edge_case_boundary#1
- **Judge's note:** 2 pass(es): accounting#2, edge_case_boundary#1. Condition: The deployed MoC proxy implements redeemFreeDoc by pulling DOC from msg.sender with transferFrom. PurchaseMoc calls redeemFreeDoc without approving or transferring stablecoins to the proxy, while the handler's existing approvals target only the lending spender or swap router. Under the standard MoC pull flow, all MoC purchase routes revert.

**Description**

The MoC purchase path calls `i_mocProxy.redeemFreeDoc(stablecoinAmount)` but never transfers stablecoins to the proxy and never approves `i_mocProxy` to spend `i_stablecoin`. Standard MoC proxy redemption pulls DOC from `msg.sender` using `transferFrom`; here `msg.sender` is the handler, while the only approvals configured by lending handlers are to their lending spender and Uniswap handlers approve only the swap router.

**Impact**

Every MoC-backed route (`IdleDocHandlerMoc`, `LayerBankDocHandlerMoc`, `SovrynDocHandlerMoc`, and `TropykusDocHandlerMoc`) cannot execute purchases: `redeemFreeDoc` reverts for insufficient allowance or otherwise cannot consume the handler's DOC, so DCA purchases on all MoC routes are unavailable. Deposited principal remains withdrawable, but the core purchase functionality is broken.

**Vulnerable code** (read from your files)

`PurchaseMoc.sol` lines 41-55

```solidity
   41       *      PurchaseRbtc separately proves that MoC consumed the complete DOC amount supplied here.
   42       */
   43      function _purchaseRbtc( //@audit-ok
   44          uint256 stablecoinAmount,
   45          uint256 /* minRbtcOut */
   46      )
   47          internal
   48          override
   49          returns (uint256 rbtcReceived)
   50      {
   51          uint256 balancePrev = address(this).balance;
   52          i_mocProxy.redeemFreeDoc(stablecoinAmount);
   53          if (address(this).balance > balancePrev) {
   54              unchecked {
   55                  rbtcReceived = address(this).balance - balancePrev;
```

**Exploit steps**

1. Deploy or register any handler inheriting `PurchaseMoc` with a standard MoC proxy and fund a schedule with DOC.
2. Wait until the schedule is eligible and have an allowlisted swapper call `DcaManager.batchBuyRbtc` for that schedule.
3. The manager debits the schedule and invokes the handler's `batchBuyRbtc`; the handler calls `_purchaseRbtc`, which invokes `redeemFreeDoc` without any DOC approval for the MoC proxy.
4. The MoC proxy attempts to pull DOC from the handler and reverts because the allowance is zero, causing every MoC purchase to fail.

---

<a id="f4"></a>

### 4. [MEDIUM] Allowlisted swapper can permanently lock all user exits without executing a purchase

- **Location:** `DcaManager.sol:370-380`
- **Found by:** external_calls#1, adversarial#2
- **Judge's note:** 2 pass(es): external_calls#1, adversarial#2. Condition: A malicious or compromised allowlisted swapper can submit activation transactions at each window expiry. Window activation is independent of purchase execution and uses one global lock, allowing a swapper to refresh it every five blocks. This can indefinitely block users from withdrawing or mutating schedules.

**Description**

activateProtectedPurchaseWindow() only checks that the previous window expired and then sets s_userMutationsAllowedFromBlock to block.number + 5. It does not require the swapper to submit a purchase batch, nor does it bind the window to a specific batch or schedule. The guarded user operations therefore remain unavailable for the entire window even when no purchase is performed.

**Impact**

A malicious or compromised allowlisted swapper can repeatedly activate the global window every fifth block. By submitting the activation transaction first in each eligible block, it can keep amount/period edits, pause changes, schedule deletion, principal withdrawals, interest withdrawals, and lending-share withdrawals permanently unavailable for every user. Existing principal cannot be exited through the normal withdrawal or deletion paths while the attack continues.

**Vulnerable code** (read from your files)

`DcaManager.sol` lines 368-382

```solidity
  368  
  369      /// @inheritdoc IDcaManager
  370      function activateProtectedPurchaseWindow() external override onlySwapper { //@audit-ok
  371          uint256 userMutationsAllowedFromBlock = s_userMutationsAllowedFromBlock;
  372          if (block.number < userMutationsAllowedFromBlock) {
  373              revert DcaManager__ProtectedPurchaseWindowStillActive(userMutationsAllowedFromBlock);
  374          }
  375  
  376          unchecked {
  377              userMutationsAllowedFromBlock = block.number + PROTECTED_PURCHASE_WINDOW_BLOCKS;
  378          }
  379          s_userMutationsAllowedFromBlock = userMutationsAllowedFromBlock;
  380          emit DcaManager__ProtectedPurchaseWindowActivated(msg.sender, userMutationsAllowedFromBlock);
  381      }
  382
```

**Exploit steps**

1. Obtain or compromise an address that OperationsAdmin recognizes as a swapper.
2. Call DcaManager.activateProtectedPurchaseWindow() in block N and do not submit any purchase.
3. During blocks N through N+4, any user's guarded mutation reverts because block.number is below s_userMutationsAllowedFromBlock.
4. In block N+5, submit another activateProtectedPurchaseWindow() transaction before users' transactions. The new allowed block becomes N+10.
5. Repeat the activation every five blocks, keeping all guarded user exits unavailable indefinitely.

---

<a id="f5"></a>

### 5. [MEDIUM] Allowlisted swappers can bypass the caller slippage bound

- **Location:** `DcaManager.sol:521-542; PurchaseRbtc.sol:55-65`
- **Found by:** adversarial#1
- **Judge's note:** 1 pass(es): adversarial#1. Condition: A malicious or compromised allowlisted swapper executes a MoC batch and sets minRbtcOut to zero or inflates quotedStablecoinIn. The manager scales the caller minimum using unvalidated quoted input, and the MoC handler supplies no independent venue floor. The swapper can therefore execute scheduled purchases at an arbitrarily poor measured redemption rate.

**Description**

The swapper supplies both `minRbtcOut` and `quotedStablecoinIn`, and the handler rescales the minimum as `minRbtcOut * totalStablecoinRetrieved / quotedStablecoinIn` without validating that `quotedStablecoinIn` represents the actual batch input. A swapper can set `minRbtcOut` to zero, which explicitly disables the caller minimum, or inflate `quotedStablecoinIn` to reduce a nonzero minimum arbitrarily. `PurchaseMoc._purchaseRbtc` does not enforce any independent venue floor, so the weakened value is the only protection before the batch is accepted.

**Impact**

A compromised or self-dealing allowlisted swapper can execute due schedules through a MoC handler at an arbitrarily poor redemption rate, while still satisfying the contract's weakened minimum. Users' schedules are debited before the handler call and their rBTC allocation is based on the poor measured output.

**Vulnerable code** (read from your files)

`DcaManager.sol` lines 519-544

```solidity
  519  
  520      /// @dev Validate one handler's batch, debit every named schedule, then call that handler.
  521      function _batchBuyRbtc(Batch calldata batch) private { //@audit-ok
  522          uint256 purchaseCount = batch.scheduleIds.length;
  523          if (purchaseCount == 0) revert DcaManager__EmptyBatchPurchaseArrays();
  524          // What each row spends, and who it is bought for, are read from the schedule rather than taken
  525          // from the caller: the handler is paid the amounts the ledger holds and credits the accounts
  526          // the ledger names, so a batch can neither spend an amount a schedule does not hold nor send
  527          // one account's rBTC to another.
  528          address[] memory buyers = new address[](purchaseCount);
  529          uint256[] memory purchaseAmounts = new uint256[](purchaseCount);
  530          for (uint256 i; i < purchaseCount; ++i) {
  531              (address buyer, uint256 schedulePurchaseAmount, uint256 scheduleRouteIndex) =
  532                  _rbtcPurchaseChecksEffects(batch.token, batch.scheduleIds[i]);
  533              if (scheduleRouteIndex != batch.routeIndex) {
  534                  revert DcaManager__RouteIndexMismatch(
  535                      batch.token, batch.scheduleIds[i], scheduleRouteIndex, batch.routeIndex
  536                  );
  537              }
  538              buyers[i] = buyer;
  539              purchaseAmounts[i] = schedulePurchaseAmount;
  540          }
  541          IPurchaseRbtc(address(_handler(batch.token, batch.routeIndex)))
  542              .batchBuyRbtc(buyers, batch.scheduleIds, purchaseAmounts, batch.minRbtcOut, batch.quotedStablecoinIn);
  543      }
  544
```

`PurchaseRbtc.sol` lines 53-67

```solidity
   53          uint256 quotedStablecoinIn
   54      ) external override onlyDcaManager {
   55          if (minRbtcOut != 0 && quotedStablecoinIn == 0) {
   56              revert PurchaseRbtc__ZeroQuotedStablecoinInput();
   57          }
   58          uint256[] memory netWeights;
   59          uint256 purchaseAmountsSum;
   60          uint256 totalFee;
   61          // Retrieve stablecoin first so the potentially clamped amounts are used to calculate fees and net weights.
   62          uint256 totalStablecoinRetrieved = _batchRetrieveStablecoin(buyers, purchaseAmounts);
   63          if (minRbtcOut != 0) {
   64              minRbtcOut = Math.mulDiv(minRbtcOut, totalStablecoinRetrieved, quotedStablecoinIn, Math.Rounding.Ceil);
   65          }
   66          (totalFee, netWeights, purchaseAmountsSum) = _calculateFeeAndNetWeights(purchaseAmounts);
   67
```

**Exploit steps**

1. Obtain or compromise an address on the OperationsAdmin swapper allowlist.
2. Identify due schedules using a `PurchaseMoc` handler.
3. Submit `batchBuyRbtc` for those schedules with `minRbtcOut = 0`, or provide a very large `quotedStablecoinIn` relative to the actual retrieved input.
4. DcaManager debits every schedule and the handler retrieves the full stablecoin amount.
5. MoC redeems the stablecoin at the available venue rate; any nonzero output is accepted because the effective caller minimum was disabled or reduced to a negligible value.
6. The resulting poor rBTC amount is credited to users and the fee collector.

---

<a id="f6"></a>

### 6. [LOW] Zero valid oracle price causes a division-by-zero denial of service

- **Location:** `PurchaseUniswap.sol:270-279 (_getAmountOutLowerBound)`
- **Found by:** math_precision#2, external_calls#1, external_calls#2, edge_case_boundary#2
- **Judge's note:** 4 pass(es): math_precision#2, external_calls#1, external_calls#2, edge_case_boundary#2. Condition: The configured oracle returns a price of zero while reporting isValid=true. _getAmountOutLowerBound divides by the oracle price without rejecting zero, so every Uniswap purchase reverts. This depends on an external oracle returning the malformed zero-valid response.

**Description**

The function checks only `isValid` and then divides by `currentPrice`: `minimumRbtcAmount = (stablecoinAmount * i_stablecoinToUsdScale * s_amountOutMinimumPercent) / currentPrice;`. A price of zero marked valid is not rejected, so every Uniswap purchase reverts with a division-by-zero panic.

**Impact**

All purchases through the affected Uniswap handler become unavailable while the oracle reports `(0, true, ...)`. Existing users cannot execute DCA purchases and any multi-handler purchase containing the route reverts. Recovery requires governance to replace or correct the oracle.

**Vulnerable code** (read from your files)

`PurchaseUniswap.sol` lines 268-281

```solidity
  268       *      a binding deadline would have to come from the swapper as a new batch argument.
  269       */
  270      function _getAmountOutLowerBound(uint256 stablecoinAmountToSpend)
  271          internal
  272          view
  273          returns (uint256 minimumRbtcAmount)
  274      {
  275          (uint256 currentPrice, bool isValid,) = s_mocOracle.getPriceInfo();
  276          if (!isValid) revert PurchaseUniswap__OutdatedPrice();
  277          minimumRbtcAmount =
  278              (stablecoinAmountToSpend * i_stablecoinToUsdScale * s_amountOutMinimumPercent) / currentPrice;
  279      }
  280  
  281      /// @dev Purchases accumulate WRBTC; unwrap the withdrawal to native rBTC before paying the signer.
```

**Exploit steps**

1. Configure or cause the handler's oracle to return `currentPrice = 0` and `isValid = true`.
2. An authorized swapper submits a non-empty batch for the affected handler.
3. PurchaseUniswap calls `_getAmountOutLowerBound`.
4. The division by `currentPrice` reverts before the swap, so the batch cannot execute.

---

<a id="f7"></a>

### 7. [LOW] Fee-on-transfer withdrawals debit the full amount while paying less

- **Location:** `TokenHandler.sol:80-84 and DcaManager.sol:748-760`
- **Found by:** external_calls#1
- **Judge's note:** 1 pass(es): external_calls#1. Condition: A nonstandard token accepts deposits without an exact-receipt failure but charges a fee on handler-to-user transfers. TokenHandler measures only the handler's balance decrease, and DcaManager debits the requested amount, so the recipient can receive less than the schedule debit. Standard fee-on-transfer tokens generally fail the deposit exact-delta check, making this dependent on unusual token behavior.

**Description**

`TokenHandler._withdrawToken` calls `safeTransfer(user, withdrawalAmount)` but does not verify how many tokens the recipient actually receives. It only measures the handler's balance decrease. `DcaManager._withdrawToken` always reduces the schedule balance by the requested `withdrawalAmount` and ignores the handler's measured return value. A token that applies a transfer fee when the handler sends to a user can therefore make the user receive less than the amount by which their schedule was debited. The deposit path checks an exact balance increase, but there is no equivalent recipient-side withdrawal check.

**Impact**

Users can lose withdrawal value on a fee-on-transfer or other non-standard stablecoin: their schedule liability is reduced by the full requested amount while their wallet receives only the post-fee amount. Depending on the token's fee mechanics, the handler can also lose more than the schedule debit, reducing backing for other users.

**Vulnerable code** (read from your files)

`TokenHandler.sol` lines 78-86

```solidity
   78  
   79      /// @dev Pay `withdrawalAmount` of the stablecoin to `user` and return the measured balance delta.
   80      function _withdrawToken(address user, uint256 withdrawalAmount) internal virtual returns (uint256 withdrawnAmount) { //@audit-ok
   81          uint256 balanceBefore = i_stablecoin.balanceOf(address(this));
   82          i_stablecoin.safeTransfer(user, withdrawalAmount);
   83          withdrawnAmount = balanceBefore - i_stablecoin.balanceOf(address(this));
   84          emit TokenHandler__TokenWithdrawn(address(i_stablecoin), user, withdrawnAmount);
   85      }
   86  }
```

`DcaManager.sol` lines 746-762

```solidity
  746              revert DcaManager__WithdrawalAmountExceedsBalance(token, withdrawalAmount, tokenBalance);
  747          }
  748          // Subtract the requested withdrawal amount, not the amount the handler paid out.
  749          // Fits in uint128: withdrawalAmount <= tokenBalance.
  750          uint128 newTokenBalance;
  751          unchecked {
  752              newTokenBalance = uint128(uint256(tokenBalance) - withdrawalAmount);
  753          }
  754          routeIndex = dcaSchedule.routeIndex;
  755          dcaSchedule.tokenBalance = newTokenBalance;
  756          emit DcaManager__TokenBalanceUpdated(token, scheduleId, newTokenBalance);
  757          // Lending success means the external share claim was fully consumed; cash may still be net of
  758          // a fee. The measured return is deliberately unused for the principal debit.
  759          handler = _handler(token, routeIndex);
  760          handler.withdrawToken(msg.sender, withdrawalAmount);
  761      }
  762
```

**Exploit steps**

1. Governance assigns a stablecoin whose `transfer` succeeds but charges a fee when the handler transfers tokens to an externally owned account; the token does not charge the handler when receiving deposits.
2. A user creates and funds a schedule through `createDcaSchedule`, which succeeds because the handler receives the exact requested deposit.
3. The user calls `withdrawToken` for amount X.
4. `DcaManager` reduces the schedule balance by X before calling the handler.
5. `TokenHandler` invokes `safeTransfer(user, X)`, but the user receives less than X because of the token fee; the manager does not restore the shortfall.

---

<a id="f8"></a>

### 8. [LOW] Oracle setter accepts non-contract addresses and can halt live Uniswap purchases

- **Location:** `PurchaseUniswap.sol:178-185`
- **Found by:** admin_config#1, admin_config#2
- **Judge's note:** 2 pass(es): admin_config#1, admin_config#2. Condition: The owner sets the oracle to an EOA or incompatible contract. setMocOracle checks only for the zero address, while purchases unconditionally ABI-decode getPriceInfo(). Such a trusted-admin misconfiguration disables Uniswap purchases until corrected.

**Description**

setMocOracle checks only for the zero address and does not require contract code or validate the oracle interface. Purchase execution unconditionally calls s_mocOracle.getPriceInfo() in _getAmountOutLowerBound.

**Impact**

Setting the oracle to a non-contract address such as address(1) causes every purchase through the handler to revert during return-data decoding. Existing stablecoin positions cannot execute their scheduled purchases until governance restores a valid oracle.

**Vulnerable code** (read from your files)

`PurchaseUniswap.sol` lines 176-187

```solidity
  176      }
  177  
  178      /// @inheritdoc IPurchaseUniswap
  179      function setMocOracle(address newOracle) external override onlyOwner { //@audit-ok
  180          if (newOracle == address(0)) {
  181              revert PurchaseUniswap__InvalidOracleAddress();
  182          }
  183          emit PurchaseUniswap__OracleUpdated(address(s_mocOracle), newOracle);
  184          s_mocOracle = ICoinPairPrice(newOracle);
  185      }
  186  
  187      /// @inheritdoc IPurchaseUniswap
```

**Exploit steps**

1. The handler owner calls setMocOracle(address(1)).
2. An allowlisted swapper submits a valid batch purchase.
3. PurchaseUniswap._getAmountOutLowerBound calls getPriceInfo() on address(1), which returns no ABI-encoded data.
4. The call reverts while decoding the oracle response, so all Uniswap purchases through that handler fail.

---

<a id="f9"></a>

### 9. [LOW] Fee collector changes can permanently strand accumulated rBTC fees

- **Location:** `PurchaseFees.sol:setFeeCollector; PurchaseRbtc.sol:_creditFee and _withdrawRbtcChecksEffects`
- **Found by:** admin_config#1, admin_config#2
- **Judge's note:** 2 pass(es): admin_config#1, admin_config#2. Condition: The owner changes the fee collector to an address that cannot call the manager or receive native rBTC. Fee balances remain keyed to the original collector and are not migrated when the collector changes. A burn address or non-claimable/rejecting contract can therefore permanently strand fees.

**Description**

setFeeCollector accepts any nonzero address, including a burn address or a contract that rejects native rBTC. Fees from later purchases are booked under the current collector by _creditFee, but accumulated balances are keyed permanently by the original collector address. Changing the collector again does not migrate prior credits, and withdrawals always pay the exact credited address through a native call. There is no owner rescue or migration path for a collector whose address cannot receive or control rBTC.

**Impact**

Protocol fee rBTC can be irrecoverably burned or locked. A rejecting collector contract cannot withdraw its recorded balance, and a burn address has no private key with which to initiate the manager-mediated withdrawal.

**Vulnerable code** (read from your files)

`PurchaseFees.sol` lines 78-82

```solidity
   78      function setFeeCollector(address feeCollector) external override onlyOwner { //@audit-ok
   79          if (feeCollector == address(0)) revert PurchaseFees__InvalidFeeCollector();
   80          s_feeCollector = feeCollector;
   81          emit PurchaseFees__FeeCollectorAddressSet(feeCollector);
   82      }
```

`PurchaseRbtc.sol` lines 181-189

```solidity
  181      function _creditFee(uint256 feeRbtc, uint256 totalFee, uint256 purchaseAmountsSum, uint256 totalStablecoinRetrieved)
  182          private
  183      { //@audit-ok
  184          if (feeRbtc == 0) return;
  185          uint256 feeStablecoin = totalStablecoinRetrieved * totalFee / purchaseAmountsSum;
  186          address collector = s_feeCollector;
  187          _creditRbtc(collector, feeRbtc);
  188          emit PurchaseFees__FeeCredited(collector, feeRbtc, feeStablecoin);
  189      }
```

`PurchaseRbtc.sol` lines 204-213

```solidity
  204      function _withdrawRbtcChecksEffects(address user) private returns (uint256 rbtcBalance) {
  205          uint256 stored = s_accumulatedRbtc[user];
  206          // `0` = never credited; `1` = fully withdrawn sentinel. Both mean nothing to pay.
  207          if (stored <= 1) revert PurchaseRbtc__NoAccumulatedRbtcToWithdraw();
  208  
  209          unchecked {
  210              rbtcBalance = stored - 1;
  211          }
  212          s_accumulatedRbtc[user] = 1;
  213      }
```

**Exploit steps**

1. The handler owner calls setFeeCollector with a nonzero burn address or a contract whose receive/fallback function rejects native rBTC.
2. A purchase executes with a nonzero calculated fee, causing _creditFee to record the fee under that collector address.
3. The collector attempts to withdraw through DcaManager.withdrawAllAccumulatedRbtc, or the burn address cannot call at all.
4. The native payment in _withdrawRbtc fails or cannot be initiated, while changing the fee collector only directs future fees elsewhere and leaves the old credit stranded.

---

<a id="f10"></a>

### 10. [LOW] Token purchase minimum can exceed the schedule's representable range

- **Location:** `DcaManager.sol:418-423`
- **Found by:** admin_config#1, admin_config#2
- **Judge's note:** 2 pass(es): admin_config#1, admin_config#2. Condition: The owner configures a token minimum purchase amount above uint96.max. Schedule purchase amounts are stored as uint96, so no representable amount can satisfy the configured minimum. This is a recoverable denial of schedule creation and amount updates caused by trusted configuration.

**Description**

setTokenMinPurchaseAmount accepts any nonzero uint256, even values greater than uint96.max. Schedule purchase amounts are first cast to uint96 in createDcaSchedule and updatePurchaseAmount, so no representable purchase amount can satisfy a configured minimum above uint96.max.

**Impact**

A mistaken or compromised owner can permanently disable new schedules and purchase-amount updates for a token until the minimum is manually corrected. The configuration is inconsistent with the storage width used by all live schedule purchase amounts.

**Vulnerable code** (read from your files)

`DcaManager.sol` lines 416-425

```solidity
  416  
  417      /// @inheritdoc IDcaManager
  418      function setTokenMinPurchaseAmount(address token, uint256 minPurchaseAmount) external override onlyOwner { //@audit-ok
  419          if (minPurchaseAmount == 0) {
  420              revert DcaManager__TokenMinPurchaseAmountMustBeGreaterThanZero(token);
  421          }
  422          s_tokenMinPurchaseAmounts[token] = minPurchaseAmount;
  423          emit DcaManager__TokenMinPurchaseAmountSet(token, minPurchaseAmount);
  424      }
  425
```

**Exploit steps**

1. The owner calls setTokenMinPurchaseAmount(token, type(uint96).max + 1).
2. A user attempts to create a schedule for token with any purchase amount; amounts above uint96.max revert during the cast, while amounts within uint96.max fail the minimum check.
3. A user with an existing schedule attempts updatePurchaseAmount; every representable new amount is below the configured minimum and reverts.
4. No new schedule or purchase amount update for that token succeeds until the owner lowers the setting.

---

<a id="f11"></a>

### 11. [LOW] Handler assignment is not bound to the DcaManager serving the pair

- **Location:** `OperationsAdmin.sol:102-105`
- **Found by:** admin_config#1, admin_config#2
- **Judge's note:** 2 pass(es): admin_config#1, admin_config#2. Condition: The owner assigns a handler bound to a different DcaManager that shares the same OperationsAdmin. assignHandler validates registry affiliation but not equality with the manager serving the pair. The add-only assignment can permanently occupy the pair with a handler that rejects calls from the intended manager.

**Description**

assignHandler validates only that the handler's reported manager points to a manager whose i_operationsAdmin() equals this registry. It does not compare that manager with the DcaManager that will resolve and call the pair. Since handler assignments are add-only and there is no removal or reassignment path, a handler bound to another manager can permanently occupy the pair.

**Impact**

A handler can pass registry validation while rejecting every call from the intended DcaManager through onlyDcaManager. The token-route pair then becomes unusable through that manager, and the assignment cannot be corrected except by deploying and using a different route index.

**Vulnerable code** (read from your files)

`OperationsAdmin.sol` lines 100-107

```solidity
  100              revert OperationsAdmin__HandlerTokenMismatch(token, handler);
  101          }
  102          address dcaManager = IDcaManagerAccessControl(handler).i_dcaManager();
  103          if (address(IDcaManager(dcaManager).i_operationsAdmin()) != address(this)) {
  104              revert OperationsAdmin__HandlerDcaManagerMismatch(handler, dcaManager);
  105          }
  106  
  107          s_tokenRoute[token][route].handler = handler;
```

**Exploit steps**

1. Deploy a second DcaManager M2 that references the same OperationsAdmin, and deploy a handler H whose immutable i_dcaManager is M2.
2. Ensure H reports the expected stablecoin and advertises the required token-handler interfaces.
3. The OperationsAdmin owner calls assignHandler(token, routeIndex, H); the registry accepts it because M2.i_operationsAdmin() equals the registry.
4. The intended DcaManager M resolves H and calls H.depositToken during createDcaSchedule or depositToken.
5. H's onlyDcaManager check sees msg.sender == M rather than M2 and reverts.
6. Because the pair and handler are add-only, the owner cannot remove H or assign a correct handler to the same pair.

---

<a id="f12"></a>

### 12. [LOW] Zero schedule cap disables all new schedule creation

- **Location:** `DcaManager.sol:412-415`
- **Found by:** admin_config#2
- **Judge's note:** 1 pass(es): admin_config#2. Condition: The owner sets maxSchedulesPerToken to zero. Every schedule creation then fails the length-greater-than-or-equal-to-zero check. Existing schedules remain usable, so this is a trusted-configuration denial of new schedule creation.

**Description**

setMaxSchedulesPerToken stores the caller-provided value without requiring it to be nonzero. When the value is zero, createDcaSchedule always reaches `if (scheduleIds.length >= settings.maxSchedulesPerToken)` and reverts because every length is greater than or equal to zero.

**Impact**

A governance misconfiguration or compromised owner can globally disable creation of all new schedules. Existing schedules remain usable, but no new schedule can be opened until governance restores the value.

**Vulnerable code** (read from your files)

`DcaManager.sol` lines 410-417

```solidity
  410  
  411      /// @inheritdoc IDcaManager
  412      function setMaxSchedulesPerToken(uint256 maxSchedulesPerToken) external override onlyOwner { //@audit-ok
  413          s_protocolSettings.maxSchedulesPerToken = maxSchedulesPerToken.toUint16();
  414          emit DcaManager__MaxSchedulesPerTokenModified(maxSchedulesPerToken);
  415      }
  416  
  417      /// @inheritdoc IDcaManager
```

**Exploit steps**

1. The owner calls setMaxSchedulesPerToken(0).
2. A user approves the handler and calls createDcaSchedule with otherwise valid parameters.
3. The handler deposit is attempted, but the transaction reverts at the zero-cap check and no schedule is created.
4. Every subsequent schedule creation remains unavailable while the cap is zero.

---

<a id="f13"></a>

### 13. [LOW] Owner can disable the Uniswap oracle price floor

- **Location:** `PurchaseUniswap.sol:162-176`
- **Found by:** admin_config#2
- **Judge's note:** 1 pass(es): admin_config#2. Condition: The owner first lowers the safety check to zero and then sets the live minimum-output percentage to zero. The setters permit both values to be zero, allowing an allowlisted swapper to execute Uniswap purchases with no protocol-enforced oracle price floor. This requires trusted configuration and subsequent adverse execution.

**Description**

The slippage setters allow amountOutMinimumSafetyCheck to be zero and allow amountOutMinimumPercent to be reduced to that zero value. There is no positive lower bound. Once both are zero, _getAmountOutLowerBound returns zero and a batch with minRbtcOut == 0 reaches Uniswap without any protocol-enforced price floor.

**Impact**

A compromised or mistaken owner can remove the route's price-protection guarantee. An allowlisted swapper can then execute purchases during adverse liquidity or price manipulation, spending users' stablecoins for arbitrarily poor positive WRBTC output.

**Vulnerable code** (read from your files)

`PurchaseUniswap.sol` lines 160-178

```solidity
  160      }
  161  
  162      /// @inheritdoc IPurchaseUniswap
  163      function setAmountOutMinimumPercent(uint256 amountOutMinimumPercent) external onlyOwner { //@audit-ok
  164          _validateSlippageSettings(amountOutMinimumPercent, s_amountOutMinimumSafetyCheck);
  165          emit PurchaseUniswap__AmountOutMinimumPercentUpdated(s_amountOutMinimumPercent, amountOutMinimumPercent);
  166          s_amountOutMinimumPercent = amountOutMinimumPercent.toUint64();
  167      }
  168  
  169      /// @inheritdoc IPurchaseUniswap
  170      function setAmountOutMinimumSafetyCheck(uint256 amountOutMinimumSafetyCheck) external onlyOwner { //@audit-ok
  171          _validateSlippageSettings(s_amountOutMinimumPercent, amountOutMinimumSafetyCheck);
  172          emit PurchaseUniswap__AmountOutMinimumSafetyCheckUpdated(
  173              s_amountOutMinimumSafetyCheck, amountOutMinimumSafetyCheck
  174          );
  175          s_amountOutMinimumSafetyCheck = amountOutMinimumSafetyCheck.toUint64();
  176      }
  177  
  178      /// @inheritdoc IPurchaseUniswap
```

**Exploit steps**

1. The owner calls setAmountOutMinimumSafetyCheck(0).
2. The owner calls setAmountOutMinimumPercent(0).
3. An allowlisted swapper submits a batch with minRbtcOut == 0 and quotedStablecoinIn == 0.
4. PurchaseUniswap computes amountOutLowerBound as zero and uses zero as the router amountOutMinimum.
5. The router executes at the available pool price, even if the output is near zero, and PurchaseRbtc credits the measured output after the stablecoin input has been spent.

---

<a id="f14"></a>

### 14. [LOW] Zero-valued lending positions can be debited without any payout

- **Location:** `DcaManager.sol:737-760 and LendingHandler.sol:164-177`
- **Found by:** edge_case_boundary#2
- **Judge's note:** 1 pass(es): edge_case_boundary#2. Condition: A lending position has a positive exchange rate and share balance whose floored stablecoin value is zero. The lending handler returns zero without redeeming shares, while DcaManager has already debited the requested schedule balance. A literal zero exchange rate would instead revert during ceilDiv, but the positive sub-unit-value case reaches the described no-payout path.

**Description**

DcaManager debits a requested withdrawal from the schedule and ignores the handler's returned amount. LendingHandler computes `totalStablecoinInLending = _sharesToStablecoin(userShares, exchangeRate)`; if that value is zero, it clamps `withdrawalAmount` to zero, `_redeemShares` returns zero without redeeming anything, and `_withdrawToken` returns zero. The manager nevertheless permanently stores `tokenBalance - requestedAmount`.

**Impact**

If a lending market reports a zero exchange rate or a rate/share combination whose floored value is zero, a user can withdraw a positive schedule balance successfully while receiving no stablecoins. The schedule liability is erased, so the user cannot recover the balance later if the lending market's exchange rate recovers.

**Vulnerable code** (read from your files)

`DcaManager.sol` lines 735-762

```solidity
  735       * @return handler The handler that paid out, so a caller need not resolve it again.
  736       */
  737      function _withdrawToken(address token, uint64 scheduleId, uint256 withdrawalAmount)
  738          private
  739          returns (uint256 routeIndex, ITokenHandler handler)
  740      { //@audit-ok
  741          DcaSchedule storage dcaSchedule = _callersSchedule(token, scheduleId);
  742          uint128 tokenBalance = dcaSchedule.tokenBalance;
  743          if (withdrawalAmount == type(uint256).max) withdrawalAmount = tokenBalance;
  744          if (withdrawalAmount == 0) revert DcaManager__WithdrawalAmountMustBeGreaterThanZero();
  745          if (withdrawalAmount > tokenBalance) {
  746              revert DcaManager__WithdrawalAmountExceedsBalance(token, withdrawalAmount, tokenBalance);
  747          }
  748          // Subtract the requested withdrawal amount, not the amount the handler paid out.
  749          // Fits in uint128: withdrawalAmount <= tokenBalance.
  750          uint128 newTokenBalance;
  751          unchecked {
  752              newTokenBalance = uint128(uint256(tokenBalance) - withdrawalAmount);
  753          }
  754          routeIndex = dcaSchedule.routeIndex;
  755          dcaSchedule.tokenBalance = newTokenBalance;
  756          emit DcaManager__TokenBalanceUpdated(token, scheduleId, newTokenBalance);
  757          // Lending success means the external share claim was fully consumed; cash may still be net of
  758          // a fee. The measured return is deliberately unused for the principal debit.
  759          handler = _handler(token, routeIndex);
  760          handler.withdrawToken(msg.sender, withdrawalAmount);
  761      }
  762
```

`LendingHandler.sol` lines 162-179

```solidity
  162       *      Shares worth nothing redeem nothing, and no zero transfer is made.
  163       */
  164      function _withdrawToken(address user, uint256 withdrawalAmount) internal virtual override returns (uint256) { //@audit-ok
  165          uint256 exchangeRate = _exchangeRate();
  166          uint256 userShares = s_shares[user];
  167          uint256 totalStablecoinInLending = _sharesToStablecoin(userShares, exchangeRate);
  168  
  169          if (totalStablecoinInLending < withdrawalAmount) {
  170              emit LendingHandler__WithdrawalAmountAdjusted(user, withdrawalAmount, totalStablecoinInLending);
  171              withdrawalAmount = totalStablecoinInLending;
  172          }
  173  
  174          // Pay out what the redemption actually produced, which may be less than requested
  175          withdrawalAmount = _redeemShares(user, userShares, withdrawalAmount, exchangeRate);
  176          if (withdrawalAmount == 0) return 0;
  177          return super._withdrawToken(user, withdrawalAmount);
  178      }
  179
```

**Exploit steps**

1. Create and fund a schedule on a lending route, leaving a positive `tokenBalance`.
2. Have the lending adapter report an exchange rate of zero, or otherwise make `_sharesToStablecoin(userShares, exchangeRate)` equal zero while the schedule still has a positive balance.
3. Call `DcaManager.withdrawToken(token, scheduleId, positiveAmount)` or delete the schedule.
4. DcaManager subtracts the requested amount from `tokenBalance` and calls the handler.
5. LendingHandler clamps the request to zero, performs no redemption or transfer, and returns zero.
6. The manager ignores that return value and leaves the user with a permanently reduced or deleted schedule balance despite paying nothing.

---
