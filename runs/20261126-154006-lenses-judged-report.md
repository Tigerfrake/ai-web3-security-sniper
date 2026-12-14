# Audit report: Onlend__onlend-contracts

_2026-11-26 · pipeline `lenses-judged` · model `openai/gpt-5.6-luna`_

> These findings and proofs of concept were written by a model. Nothing in this report has been compiled, run or reviewed by a person. Confirm every finding against the code before relying on it, and run every PoC before trusting it.

**Scope:** `/home/tigefrake/Documents/Web3/Contests/Sherlock/Onlend/Onlend__onlend-contracts/src`
**Findings:** 19 (1 high, 11 medium, 7 low)

## Summary

| # | Severity | Title | Location | PoC |
|---|---|---|---|---|
| 1 | high | [Partial liquidation can transfer an entire pool share for a one-unit underlying seizure](#f1) | `pool/CollateralisableBorrowablePool.sol:238-248 (_seizeCollateral)` | - |
| 2 | medium | [Partial repayments can transfer assets without reducing debt](#f2) | `pool/lib/InterestMath.sol:67-75; pool/abstract/Borrowable.sol:493-499` | - |
| 3 | medium | [Permissionless fee claims can perpetuate stale fee and interest-rate configuration](#f3) | `pool/abstract/Borrowable.sol:196-225` | - |
| 4 | medium | [Aggregate debt rounds down relative to the sum of account debts](#f4) | `pool/debt/MultiInterestDebtToken.sol:375-399, balanceOf() and totalSup` | - |
| 5 | medium | [Replacing NodeOracle's node manager can orphan every live pool mapping](#f5) | `oracle/NodeOracle.sol:setNodeManager and _setNodeManager` | - |
| 6 | medium | [Zero-valued debt oracle prices bypass collateral checks](#f6) | `loan/FactorLoanEvaluator.sol:239-259; oracle/node-manager/lib/nodes/Ag` | - |
| 7 | medium | [Live evaluator replacement can bypass collateral checks or freeze positions](#f7) | `lending-core/LendingCore.sol:setLoanEvaluator` | - |
| 8 | medium | [Stateful IRMs can be added with an unusable borrow-rate caller](#f8) | `pool/irm/ComposedIRM.sol:initialize and pool/debt/MultiInterestDebtTok` | - |
| 9 | medium | [Adaptive borrow rates are manipulable with temporary liquidity](#f9) | `pool/irm/modules/borrow-rate/AdaptiveCurveBorrowRate.sol:197-218; pool` | - |
| 10 | medium | [Zero-valued borrowable collateral can bypass bad-debt liquidation and later be withdrawn](#f10) | `lending-core/LendingCore.sol:443-452; pool/collateral/BorrowableCollat` | - |
| 11 | medium | [Staleness circuit breaker accepts an unchecked stale fallback](#f11) | `oracle/node-manager/lib/nodes/StalenessCircuitBreakerNode.sol:34-38` | - |
| 12 | medium | [Sequencer uptime node accepts an invalid zero timestamp](#f12) | `oracle/node-manager/lib/nodes/SequencerUptimeNode.sol:45-53` | - |
| 13 | low | [Fee-on-transfer assets are booked at the requested amount](#f13) | `pool/abstract/Borrowable.sol:575-579; pool/abstract/Borrowable.sol:493` | - |
| 14 | low | [Rebasing assets desynchronize pool accounting from the token balance](#f14) | `pool/abstract/Borrowable.sol:406-408; pool/abstract/Borrowable.sol:573` | - |
| 15 | low | [NodeOracle accepts arbitrary asset decimals, enabling severe mispricing or valuation denial of service](#f15) | `oracle/NodeOracle.sol:76-81 and oracle/NodeOracle.sol:127-130` | - |
| 16 | low | [Unbounded liquidation bonuses can manufacture bad debt](#f16) | `liquidation/TargetHealthLiquidationEngine.sol:399-405 and 493-510` | - |
| 17 | low | [LendingCore can permanently list a pool bound to a different router](#f17) | `lending-core/LendingCore.sol:591-599` | - |
| 18 | low | [Future-dated oracle observations bypass staleness protection](#f18) | `oracle/node-manager/lib/nodes/AggregatorV3Node.sol:27-40 and oracle/no` | - |
| 19 | low | [Liquidation after-hooks receive stale write-off amounts](#f19) | `lending-core/LendingCore.sol:443-462` | - |

## Findings

<a id="f1"></a>

### 1. [HIGH] Partial liquidation can transfer an entire pool share for a one-unit underlying seizure

- **Location:** `pool/CollateralisableBorrowablePool.sol:238-248 (_seizeCollateral)`
- **Found by:** math_precision#1
- **Judge's note:** 1 pass(es): math_precision#1. Condition: A borrowable collateral pool has shares worth more than one underlying base unit and a partial liquidation requests a smaller underlying amount. previewWithdraw rounds the requested seizure up to a whole share, but the liquidation engine prices the seizure using only the requested underlying amount. A liquidator can thus receive a substantially more valuable share than the collateral and health calculations account for.

**Description**

Borrowable collateral is represented by whole pool shares, but liquidation requests are denominated in underlying units. `_seizeCollateral` calculates `shares = previewWithdraw(assets)`, burns that many collateral-token units, transfers the entire number of pool shares, and returns the requested `assets` unchanged. When one share is worth more than one underlying base unit, `previewWithdraw(1)` rounds up to one share even though that share may represent hundreds or thousands of underlying units. The liquidation engine prices the seizure as only one underlying unit, so its entitlement and post-liquidation health checks do not account for the extra share value actually transferred.

**Impact**

A liquidator can receive substantially more collateral value than the liquidation engine approved. The engine may believe collateral remains after a partial seizure while the pool has actually transferred the only whole share, leaving the violator undercollateralized or creating bad debt. If bad-debt socialisation is enabled, the unbacked remaining debt is written off against pool depositors. Even without socialisation, the violator loses excess collateral and the pool retains unrecovered debt.

**Vulnerable code** (read from your files)

`pool/CollateralisableBorrowablePool.sol` lines 230-250

```solidity
  230      function _seizeCollateral(address violator, uint256 assets, address receiver)
  231          internal
  232          override(BasePool)
  233          returns (uint256, uint256)
  234      { //@audit-ok
  235          /// @dev Seizures are underlying-denominated, so an amount is always required.
  236          if (assets == 0) revert InvalidCollateralArgs();
  237  
  238          _accrueInterest();
  239  
  240          uint256 shares = previewWithdraw(assets);
  241  
  242          /// @dev Burn the violator's collateral tokens and transfer the escrowed share tokens to the receiver.
  243          _collateralToken.burn(violator, shares);
  244          ERC20Upgradeable._transfer(address(this), receiver, shares);
  245  
  246          _updateInterestRates();
  247  
  248          return (assets, shares);
  249      }
  250
```

**Exploit steps**

1. Use a CollateralisableBorrowablePool whose share price has risen above one underlying base unit per share, for example through accrued interest.
2. Ensure a borrower has one escrowed pool share as collateral, so `collateralOf` reports a large underlying amount such as 1,000 units, and give the borrower slightly more than that amount of debt so the loan is liquidatable.
3. Call the target-health liquidation engine with a collateral request of 1 underlying unit and a borrow repayment request of 1 underlying unit. Configure the amounts so the entitlement, target-health, and dust checks pass; those checks operate on the modeled 1-unit seizure.
4. During LendingCore liquidation, `_seizeCollateral` calls `previewWithdraw(1)`, which rounds up to 1 share, burns the violator's one collateral token, and transfers the entire share to the liquidator.
5. The liquidator receives the share worth approximately 1,000 units while paying for and receiving credit for only 1 unit. The modeled loan still appears to retain 999 collateral units, although the actual share position is empty.

---

<a id="f2"></a>

### 2. [MEDIUM] Partial repayments can transfer assets without reducing debt

- **Location:** `pool/lib/InterestMath.sol:67-75; pool/abstract/Borrowable.sol:493-499`
- **Found by:** accounting#1, lifecycle#2, math_precision#1, math_precision#2, adversarial#1, edge_case_boundary#1, edge_case_boundary#2
- **Judge's note:** 7 pass(es): accounting#1, lifecycle#2, math_precision#1, math_precision#2, adversarial#1, edge_case_boundary#1, edge_case_boundary#2. Condition: The borrow index is above 1e18 and the repayment is smaller than one scaled debt unit; liquidation must also be permitted for the affected loan. Repayment transfers the requested underlying before floor-converting it to scaled debt, and a zero scaled amount is accepted by the debt token. In liquidation, the engine and LendingCore can treat the nonzero transfer as repayment and seize collateral even though no debt was burned.

**Description**

Borrowable computes the scaled debt to burn with `toScaledRepayment(amount, borrowIndex)`, which rounds down. When `amount * 1e18 < borrowIndex`, the result is zero. The pool nevertheless transfers the nonzero `repayment` from the caller before invoking `IDebtToken.burn`. `DebtToken.burn` only rejects a raw zero amount, and `MultiInterestDebtToken._burnDebt` permits a zero scaled amount, so the caller's assets are received while the borrower's debt and aggregate debt remain unchanged.

**Impact**

A liquidator can submit repeated small repayments that do not reduce the violator's debt but still seize collateral. With bad-debt socialisation enabled, the liquidator can drain collateral through such partial liquidations and cause the unchanged remaining debt to be written off, creating protocol losses. The same flaw also causes ordinary users or third parties to lose repayment assets without receiving any debt reduction.

**Vulnerable code** (read from your files)

`pool/lib/InterestMath.sol` lines 65-77

```solidity
   65      }
   66  
   67      /// @notice Converts a repayment into the scaled amount of debt it clears.
   68      /// @dev    Inverts `toActualDebt` exactly, so repaying a full balance clears a position to zero rather than leaving
   69      ///         scaled dust behind. Holds in that direction only.
   70      /// @param  amount      Repayment amount.
   71      /// @param  borrowIndex Borrow index the repayment is made at, scaled to 18dp.
   72      /// @return Scaled amount of debt cleared, rounded down.
   73      function toScaledRepayment(uint256 amount, uint256 borrowIndex) internal pure returns (uint256) { //@audit-ok
   74          return amount.mulDiv(MathUtils.ONE_18_DP, borrowIndex, Math.Rounding.Floor);
   75      }
   76  
   77      /// @notice Returns the interest accrued on a scaled debt amount as a borrow index moves forward.
```

`pool/abstract/Borrowable.sol` lines 491-501

```solidity
  491          if (debt == 0) revert NoDebt(receiver);
  492  
  493          repayment = Math.min(amount, debt);
  494  
  495          // LendingCore binds `caller` to the account providing the repayment funds.
  496          // slither-disable-next-line arbitrary-send-erc20
  497          _transferIn(caller, repayment);
  498          _debtToken.burn(receiver, repayment);
  499  
  500          _updateInterestRates();
  501      }
```

**Exploit steps**

1. Use a borrowable pool whose debt index has grown above 1e18, and create or wait for a liquidatable loan.
2. Submit a TargetHealthLiquidationEngine request with a nonzero borrow repayment smaller than `borrowIndex / 1e18` and a collateral seizure whose value is covered by that repayment under the configured bonus.
3. LendingCore accepts the request because the engine models the requested repayment as reducing the debt, but Borrowable transfers the repayment amount and `toScaledRepayment` returns zero.
4. The debt token burns zero scaled debt, leaving the violator's debt unchanged while the requested collateral is transferred to the liquidator.
5. Repeat the liquidation while collateral remains. If the last collateral is removed and socialisation is enabled, LendingCore writes off the remaining debt even though the liquidator never reduced it.

---

<a id="f3"></a>

### 3. [MEDIUM] Permissionless fee claims can perpetuate stale fee and interest-rate configuration

- **Location:** `pool/abstract/Borrowable.sol:196-225`
- **Found by:** accounting#1, accounting#2, lifecycle#1, lifecycle#2, math_precision#1, external_calls#1, admin_config#1, adversarial#2, temporal_staleness#1, temporal_staleness#2
- **Judge's note:** 10 pass(es): accounting#1, accounting#2, lifecycle#1, lifecycle#2, math_precision#1, external_calls#1, admin_config#1, adversarial#2, temporal_staleness#1, temporal_staleness#2. Condition: The fee registry or a stateful/utilization-sensitive IRM changes while fee claims are the only pool operations and claims accrue nonzero fee shares. claimFeeShares accrues interest and advances the debt-token timestamp but omits _updateInterestRates, leaving cached IRM rates and Onlend fee parameters stale. Repeated permissionless claims can therefore defer a rate or fee change and cause fee leakage or undercharged interest.

**Description**

claimFeeShares() calls _accrueInterest(), claims the stored fee shares, and mints them, but never calls _updateInterestRates(). The cached _fixedFeeBps, _splitFeeBps, and debt-token borrow rates are refreshed only by _updateInterestRates(), while _accrueInterest() applies the cached values. Consequently, after an administrator changes the fee registry or the IRM configuration, a permissionless claim continues accruing subsequent interest under the old cached configuration until some other caller performs a rate update.

**Impact**

An attacker can repeatedly call claimFeeShares() after each accrual period to keep a newly increased Onlend fee or borrow rate from taking effect in an otherwise inactive pool. This can deny fee revenue and allow debt to accrue at a stale lower rate. The attack remains effective until another user or operator calls syncInterestRate() or performs another operation that updates rates.

**Vulnerable code** (read from your files)

`pool/abstract/Borrowable.sol` lines 194-227

```solidity
  194      /// @return operatorFeeShares Operator fee shares claimed.
  195      /// @return onlendFeeShares   Onlend fee shares claimed.
  196      function claimFeeShares() external returns (uint256 operatorFeeShares, uint256 onlendFeeShares) { //@audit
  197          address operatorFeeRecipient_ = _operatorFeeRecipient;
  198          address onlendFeeRecipient = _feeRegistry.feeRecipient();
  199  
  200          _fireHook(
  201              Phase.BEFORE,
  202              ActionLib.POOL_CLAIM_FEE_SHARES,
  203              abi.encode(msg.sender, operatorFeeRecipient_, onlendFeeRecipient)
  204          );
  205  
  206          _accrueInterest();
  207  
  208          operatorFeeShares = _storedOperatorFeeShares;
  209          onlendFeeShares = _storedOnlendFeeShares;
  210          if (operatorFeeShares == 0 && onlendFeeShares == 0) revert ZeroAmount();
  211  
  212          _storedOperatorFeeShares = 0;
  213          _storedOnlendFeeShares = 0;
  214          if (operatorFeeShares > 0) ERC20Upgradeable._mint(operatorFeeRecipient_, operatorFeeShares);
  215          if (onlendFeeShares > 0) ERC20Upgradeable._mint(onlendFeeRecipient, onlendFeeShares);
  216  
  217          emit FeeSharesClaimed(msg.sender, operatorFeeRecipient_, onlendFeeRecipient, operatorFeeShares, onlendFeeShares);
  218  
  219          _fireHook(
  220              Phase.AFTER,
  221              ActionLib.POOL_CLAIM_FEE_SHARES,
  222              abi.encode(msg.sender, operatorFeeRecipient_, onlendFeeRecipient, operatorFeeShares, onlendFeeShares)
  223          );
  224          
  225          //! Missing _updateInterestRates();
  226      }
  227
```

**Exploit steps**

1. Deploy or use a Borrowable pool whose cached fee configuration and borrow rate are lower than the configuration that will be installed in the fee registry or IRM.
2. Have the authorized administrator update the fee registry or IRM configuration.
3. Wait until interest accrues, then call the permissionless claimFeeShares() function. _accrueInterest() uses the old cached fee and borrow-rate values, and the missing _updateInterestRates() leaves those values cached.
4. Repeat claimFeeShares() after each subsequent accrual interval. Each claim realizes interest without refreshing the new configuration, so the old fee/rate remains active.
5. The stale configuration ends only when a different caller invokes syncInterestRate() or another pool operation that reaches _updateInterestRates().

---

<a id="f4"></a>

### 4. [MEDIUM] Aggregate debt rounds down relative to the sum of account debts

- **Location:** `pool/debt/MultiInterestDebtToken.sol:375-399, balanceOf() and totalSupply()`
- **Found by:** accounting#2
- **Judge's note:** 1 pass(es): accounting#2. Condition: Multiple accounts in an IRM bucket have small scaled balances and the borrow index produces nonintegral per-account debt. Account balances round each debt position up separately, while totalSupply rounds the aggregate bucket once, so aggregate debt can be lower than the sum owed by borrowers. Pool asset, cap, and share-price accounting that relies on totalDebt can consequently be understated.

**Description**

Individual account debt is calculated as ceil(scaledBalance * borrowIndex / 1e18) in balanceOf(), while totalSupply() calculates ceil(totalScaledDebt * borrowIndex / 1e18) once for the aggregate bucket. Since ceil(x) is not additive, totalSupply() can be lower than the sum of all account balances. For example, with two accounts each holding scaled debt 1 and a borrow index of 1.5e18, each balanceOf() returns 2 while totalSupply() returns ceil(2 * 1.5) = 3, leaving one unit of debt unaccounted for.

**Impact**

Borrowable.totalAssets(), exposure caps, and other pool accounting that rely on totalDebt() understate the debt actually owed by borrowers. The discrepancy can be amplified by creating many small debt positions and causes the pool's share price and depositor claims to understate accrued debt until repayments settle the individual rounded balances, redistributing value between depositors who exit before and after those repayments.

**Vulnerable code** (read from your files)

`pool/debt/MultiInterestDebtToken.sol` lines 373-401

```solidity
  373      /// @param  account Account to query.
  374      /// @return Current debt balance of `account`.
  375      function balanceOf(address account) public view override(IERC20, ERC20Upgradeable) returns (uint256) { //@audit-ok
  376          /// @dev An account holding no debt has no IRM assigned, so has no borrow index to state it at.
  377          uint256 scaledBalance = scaledBalanceOf(account);
  378          if (scaledBalance == 0) return 0;
  379  
  380          /// @dev State the account's scaled debt at the IRM's current borrow index to reflect interest accrued.
  381          return InterestMath.toActualDebt(scaledBalance, updatedBorrowIndex(_accountIrmId[account]));
  382      }
  383  
  384      /// @notice Returns an account's scaled debt, i.e. its debt normalised by the borrow index of its assigned IRM.
  385      /// @dev    Unlike `balanceOf` this does not grow as interest accrues; it only changes when debt is minted, burned
  386      ///         or moved to another IRM.
  387      /// @param  account Account to query.
  388      /// @return Scaled debt of `account`.
  389      function scaledBalanceOf(address account) public view returns (uint256) { //@audit-ok
  390          return ERC20Upgradeable.balanceOf(account);
  391      }
  392  
  393      /// @notice Returns the total outstanding debt across all IRMs including interest accrued to the current block.
  394      /// @return totalDebt Current total debt.
  395      function totalSupply() public view override(IERC20, ERC20Upgradeable) returns (uint256 totalDebt) { //@audit-ok
  396          for (uint256 i; i < _supportedIrmIds.length; i++) {
  397              totalDebt += updatedTotalDebt(_supportedIrmIds[i]);
  398          }
  399      }
  400  
  401      /// @notice Returns an IRM's borrow index including interest accrued to the current block.
```

**Exploit steps**

1. Create a pool using MultiInterestDebtToken and borrow from it on at least two distinct accounts while the borrow index is 1e18, so each account receives one unit of scaled debt.
2. Allow interest to accrue until the assigned IRM's borrow index is 1.5e18 (or any index where the per-account ceiling does not aggregate exactly).
3. Query each account's debt: balanceOf(account1) and balanceOf(account2) each return ceil(1 * 1.5) = 2.
4. Query totalSupply(): it returns ceil((1 + 1) * 1.5) = 3 instead of the sum of account debts, 4.
5. Use the pool while this state persists: totalDebt() and totalAssets() account for only 3 units of debt, and an exiting depositor receives a share price based on that understated total rather than the 4 units recoverable from the borrowers.

---

<a id="f5"></a>

### 5. [MEDIUM] Replacing NodeOracle's node manager can orphan every live pool mapping

- **Location:** `oracle/NodeOracle.sol:setNodeManager and _setNodeManager`
- **Found by:** lifecycle#2, admin_config#1, admin_config#2
- **Judge's note:** 3 pass(es): lifecycle#2, admin_config#1, admin_config#2. Condition: A trusted updater replaces the node manager with a valid manager that does not contain equivalent definitions for existing node IDs. Existing pool-to-node mappings are retained when the manager is replaced, but node registration is manager-local. Price reads can therefore revert for every affected pool, blocking health checks, borrowing, withdrawals, and liquidations.

**Description**

setNodeManager validates only ERC-165 support for INodeManager. It does not verify that the replacement manager contains or can process any node IDs already stored in _poolNodes. getPrice continues sending those old IDs to the new manager.

**Impact**

Switching to a valid but differently populated node manager makes price reads revert with NodeNotRegistered for existing pools. Loan health checks, liquidations, withdrawals, and borrows that depend on those prices revert, potentially locking live collateral and preventing liquidations until the original manager or an equivalent registry is restored.

**Vulnerable code** (read from your files)

`oracle/NodeOracle.sol` lines 70-72

```solidity
   70      function setNodeManager(address nodeManager) external override onlyRole(NODE_UPDATER_ROLE) {
   71          _setNodeManager(nodeManager);
   72      }
```

`oracle/NodeOracle.sol` lines 135-141

```solidity
  135      function _setNodeManager(address nodeManager) private {
  136          if (!ERC165Checker.supportsInterface(nodeManager, type(INodeManager).interfaceId)) {
  137              revert InvalidNodeManager(nodeManager);
  138          }
  139          _nodeManager = INodeManager(nodeManager);
  140          emit NodeManagerSet(nodeManager);
  141      }
```

**Exploit steps**

1. Configure NodeOracle with manager A and assign a valid node ID from A to a live pool P.
2. Deploy or select manager B that supports INodeManager but does not contain P's node ID.
3. Call setNodeManager(B) using NODE_UPDATER_ROLE.
4. Call a LendingCore operation such as withdrawCollateral, borrow, or liquidate for a position involving P.
5. NodeOracle.getPrice calls B.process(oldNodeId), which reverts because the mapping was not migrated or revalidated.

---

<a id="f6"></a>

### 6. [MEDIUM] Zero-valued debt oracle prices bypass collateral checks

- **Location:** `loan/FactorLoanEvaluator.sol:239-259; oracle/node-manager/lib/nodes/AggregatorV3Node.sol:30-40`
- **Found by:** math_precision#2, edge_case_boundary#1, edge_case_boundary#2
- **Judge's note:** 3 pass(es): math_precision#2, edge_case_boundary#1, edge_case_boundary#2. Condition: The configured oracle path returns a zero price, either from an AggregatorV3 answer of zero or from vault-share exchange-rate rounding. Zero-valued AggregatorV3 and vault-share prices are propagated into FactorLoanEvaluator, which treats any zero effective borrow value as maximum health. Nonzero debt can consequently bypass collateral checks, liquidation, and related value caps.

**Description**

FactorLoanEvaluator treats a loan as maximally healthy whenever effectiveBorrow is zero. OracleConsumer's conversion preserves a zero price, while AggregatorV3Node explicitly accepts an oracle answer of zero and returns a zero price. The same condition can arise from a VaultSharePriceNode rate rounding down to zero for a sufficiently cheap share. Consequently, a nonzero debt position can be valued as zero instead of causing the oracle read or health check to fail.

**Impact**

If the configured debt asset has a zero-valued oracle price, an attacker can borrow pool liquidity without collateral because the resulting loan health is type(uint256).max. The pool can lose all available idle liquidity, and the zero price also bypasses USD-denominated exposure caps.

**Vulnerable code** (read from your files)

`loan/FactorLoanEvaluator.sol` lines 237-261

```solidity
  237      ///      runs against the loan: collateral is valued down and borrows are valued up.
  238      /// @return effectiveCollateral / effectiveBorrow scaled to 18dp; type(uint256).max if no borrows.
  239      function getLoanHealth(ILendingCore.Loan calldata loan) public view override returns (uint256) { //@audit-ok
  240          uint256 effectiveCollateral;
  241          uint256 collateralsLength = loan.collaterals.length;
  242          for (uint256 i; i < collateralsLength; ++i) {
  243              ILendingCore.LoanPosition calldata collateral = loan.collaterals[i];
  244              uint16 collateralFactor = _getPoolFactorsStorage(collateral.pool).collateralFactor;
  245              effectiveCollateral += _oracleValue(collateral.pool, collateral.amount, Math.Rounding.Floor)
  246                  .mulDiv(collateralFactor, MathUtils.ONE_4_DP, Math.Rounding.Floor);
  247          }
  248  
  249          uint256 effectiveBorrow;
  250          uint256 borrowsLength = loan.borrows.length;
  251          for (uint256 i; i < borrowsLength; ++i) {
  252              ILendingCore.LoanPosition calldata borrow = loan.borrows[i];
  253              uint32 borrowFactor = _getPoolFactorsStorage(borrow.pool).borrowFactor;
  254              effectiveBorrow += _oracleValue(borrow.pool, borrow.amount, Math.Rounding.Ceil)
  255                  .mulDiv(borrowFactor, MathUtils.ONE_4_DP, Math.Rounding.Ceil);
  256          }
  257  
  258          if (effectiveBorrow == 0) return type(uint256).max;
  259          return effectiveCollateral.mulDiv(MathUtils.ONE_18_DP, effectiveBorrow);
  260      }
  261
```

`oracle/node-manager/lib/nodes/AggregatorV3Node.sol` lines 28-42

```solidity
   28          IAggregatorV3 aggregator = IAggregatorV3(abi.decode(parameters, (address)));
   29  
   30          (, int256 answer,, uint256 updatedAt,) = aggregator.latestRoundData();
   31          if (updatedAt == 0) revert ZeroUpdatedAt(address(aggregator));
   32  
   33          uint8 feedDecimals = aggregator.decimals();
   34  
   35          uint256 price = SafeCast.toUint256(answer);
   36          price = feedDecimals > PRECISION
   37              ? price / 10 ** (feedDecimals - PRECISION)
   38              : price * 10 ** (PRECISION - feedDecimals);
   39  
   40          return NodeOutput.Data(price, updatedAt, NodeDefinition.NodeType.AGGREGATOR_V3, 0, 0);
   41      }
   42
```

**Exploit steps**

1. Configure a FactorLoanEvaluator and active borrowable pool whose debt asset is priced through an oracle path that returns zero, such as an AggregatorV3 feed with answer 0 or a VaultSharePriceNode whose convertToAssets result rounds to zero.
2. Ensure the pool has idle liquidity and the attacker has no collateral.
3. Call LendingCore.borrow for an amount no greater than the pool's idle liquidity.
4. The evaluator computes effectiveBorrow as zero and returns maximum health at FactorLoanEvaluator.sol:258, so LendingCore accepts the borrow and transfers the assets to the attacker.
5. Repeat against the pool or other pools using the same zero-valued debt asset until available liquidity is drained.

---

<a id="f7"></a>

### 7. [MEDIUM] Live evaluator replacement can bypass collateral checks or freeze positions

- **Location:** `lending-core/LendingCore.sol:setLoanEvaluator`
- **Found by:** admin_config#1
- **Judge's note:** 1 pass(es): admin_config#1. Condition: A trusted loan updater replaces the live evaluator without ensuring semantic compatibility and complete configuration for existing pools. setLoanEvaluator validates only ERC-165 support, so a live core can be switched to an evaluator that treats all loans as healthy or reverts for existing pools. This can permit uncollateralized borrowing or freeze health-dependent operations.

**Description**

setLoanEvaluator checks only ERC-165 support for ILoanEvaluator and performs no compatibility or migration check against existing pools and positions. Legitimate evaluators with radically different semantics are accepted, including NoCollateralLoanEvaluator, which always reports maximum health, and a FactorLoanEvaluator that lacks factor entries for already-listed pools.

**Impact**

Replacing a collateral evaluator with NoCollateralLoanEvaluator lets existing borrowers withdraw all collateral and borrow more without any health restriction, leaving pool lenders with uncollateralised debt. Replacing it with an incompletely configured FactorLoanEvaluator makes health checks revert, freezing withdrawals, new borrows, and liquidations for affected positions.

**Vulnerable code** (read from your files)

`lending-core/LendingCore.sol` lines 256-258

```solidity
  256      function setLoanEvaluator(address newLoanEvaluator) external onlyRole(LOAN_UPDATER_ROLE) { //@audit-ok
  257          _setLoanEvaluator(newLoanEvaluator);
  258      }
```

**Exploit steps**

1. Create a LendingCore with a live collateralisable pool and an account holding collateral-backed debt.
2. Deploy a NoCollateralLoanEvaluator clone and call setLoanEvaluator(noCollateralEvaluator) using LOAN_UPDATER_ROLE.
3. The borrower calls withdrawCollateral for all of its collateral; _requireLoanHealthy calls the new evaluator, which returns true unconditionally.
4. The borrower can also call borrow without collateral, because the post-borrow health check still returns true.
5. Alternatively, set the evaluator to a valid FactorLoanEvaluator with no factor entry for an existing pool; subsequent health checks revert with PoolUnknown and prevent risk-sensitive operations.

---

<a id="f8"></a>

### 8. [MEDIUM] Stateful IRMs can be added with an unusable borrow-rate caller

- **Location:** `pool/irm/ComposedIRM.sol:initialize and pool/debt/MultiInterestDebtToken.sol:_addIrm`
- **Found by:** admin_config#1, admin_config#2
- **Judge's note:** 2 pass(es): admin_config#1, admin_config#2. Condition: A trusted deployer/configurator initializes ComposedIRM or AdaptiveCurveBorrowRate with a zero or non-debt-token borrow-rate caller. Rate modules restrict stateful borrowRate calls to the configured caller, but the wiring is not validated against the MultiInterestDebtToken. An invalid caller causes every pool rate refresh that reaches the module to revert, blocking ordinary pool operations.

**Description**

ComposedIRM.initialize accepts any borrowRateCaller, including address(0) or an address unrelated to the MultiInterestDebtToken that will call it. MultiInterestDebtToken._addIrm validates only IIRM ERC-165 support and does not verify that borrowRate() can be called by this debt token. ComposedIRM's borrowRate is protected by onlyBorrowRateCaller, so a mismatched caller makes every rate update revert.

**Impact**

Adding such an IRM to a live debt token can make all pool operations that refresh rates revert, including deposits, repayments, withdrawals, borrowing, and liquidations. The failure occurs even when the bad IRM has no debt because _updateBorrowRates iterates over every supported IRM.

**Vulnerable code** (read from your files)

`pool/irm/ComposedIRM.sol` lines 151-176

```solidity
  151      function initialize(
  152          address borrowRateCaller_,
  153          BorrowRateType borrowRateType_,
  154          bytes calldata borrowRateParams_,
  155          RetentionRateType retentionRateType_,
  156          bytes calldata retentionRateParams_,
  157          ConditionType conditionType_,
  158          bytes calldata conditionParams_,
  159          address defaultAdmin,
  160          address borrowRateUpdater,
  161          address retentionRateUpdater,
  162          address conditionUpdater
  163      ) external initializer {
  164          __AccessControlEnumerable_init();
  165  
  166          _borrowRateCaller = borrowRateCaller_;
  167  
  168          _setBorrowRate(borrowRateType_, borrowRateParams_);
  169          _setRetentionRate(retentionRateType_, retentionRateParams_);
  170          _setCondition(conditionType_, conditionParams_);
  171  
  172          if (defaultAdmin != address(0)) _grantRole(DEFAULT_ADMIN_ROLE, defaultAdmin);
  173          if (borrowRateUpdater != address(0)) _grantRole(BORROW_RATE_UPDATER_ROLE, borrowRateUpdater);
  174          if (retentionRateUpdater != address(0)) _grantRole(RETENTION_RATE_UPDATER_ROLE, retentionRateUpdater);
  175          if (conditionUpdater != address(0)) _grantRole(CONDITION_UPDATER_ROLE, conditionUpdater);
  176      }
```

`pool/debt/MultiInterestDebtToken.sol` lines 430-448

```solidity
  430      function _addIrm(address irmId, uint8 priority) internal { //@audit-ok
  431          if (!ERC165Checker.supportsInterface(irmId, type(IIRM).interfaceId)) revert InvalidIrm(irmId);
  432          if (isIrmSupported(irmId)) revert IrmAlreadyAdded(irmId);
  433          if (priority > _activeIrmIds.length) revert InvalidIrmPriority(priority);
  434          if (_activeIrmIds.length >= MAX_ACTIVE_IRMS) revert MaxActiveIrmsReached();
  435          if (_supportedIrmIds.length >= MAX_SUPPORTED_IRMS) revert MaxSupportedIrmsReached();
  436  
  437          _irmData[irmId] = IrmData({
  438              status: IrmStatus.ACTIVE,
  439              storedBorrowIndex: MathUtils.ONE_18_DP,
  440              borrowRate: 0,
  441              retentionRate: 0,
  442              totalScaledDebt: 0
  443          });
  444          _activeIrmIds.insertAt(irmId, priority);
  445          _supportedIrmIds.push(irmId);
  446  
  447          emit IrmAdded(irmId, priority);
  448      }
```

**Exploit steps**

1. Deploy a ComposedIRM clone with valid module parameters but borrowRateCaller set to address(0), or to an address other than the MultiInterestDebtToken.
2. Call MultiInterestDebtToken.addIrm(badIrm, priority) using IRM_UPDATER_ROLE; the interface check succeeds.
3. Trigger any Borrowable pool operation that calls _updateInterestRates.
4. MultiInterestDebtToken._updateIrmBorrowRate calls badIrm.borrowRate, but ComposedIRM's onlyBorrowRateCaller check rejects the debt token.
5. The pool operation reverts until the invalid IRM is removed or otherwise replaced.

---

<a id="f9"></a>

### 9. [MEDIUM] Adaptive borrow rates are manipulable with temporary liquidity

- **Location:** `pool/irm/modules/borrow-rate/AdaptiveCurveBorrowRate.sol:197-218; pool/abstract/Borrowable.sol:597-600`
- **Found by:** adversarial#1
- **Judge's note:** 1 pass(es): adversarial#1. Condition: A pool uses AdaptiveCurveBorrowRate and an attacker can obtain temporary liquidity to trigger low- and then high-utilization updates in the same transaction. The adaptive target is updated from instantaneous utilization, and the second update has zero elapsed time. Temporary liquidity can therefore depress the target before utilization rises, reducing subsequent borrowing rates until the model adapts.

**Description**

AdaptiveCurveBorrowRate adapts its target rate from the instantaneous utilization supplied on every stateful `borrowRate` call. Borrowable invokes that stateful call from permissionless operations such as deposits, withdrawals, and `syncInterestRate`, with no averaging or manipulation resistance. An attacker can temporarily add a large amount of liquidity, trigger a rate update while utilization is low, and remove the liquidity in the same transaction. The subsequent high-utilization update has zero elapsed time and therefore preserves the depressed target rate.

**Impact**

A borrower can repeatedly force the adaptive target rate downward immediately before an accrual period, reducing interest paid on outstanding debt. Depositors lose the corresponding interest yield. The manipulation is inexpensive when the attacker can use temporary capital or a flash-funded deposit and can be repeated whenever sufficient time has passed for target adaptation.

**Vulnerable code** (read from your files)

`pool/irm/modules/borrow-rate/AdaptiveCurveBorrowRate.sol` lines 195-220

```solidity
  195          returns (uint256 rate, TargetRateUpdate memory next)
  196      {
  197          uint256 utilisation = InterestMath.calcUtilisation(idleLiquidity, totalDebt);
  198          TargetRateUpdate memory last = _lastUpdate;
  199  
  200          uint256 targetRate;
  201          if (last.timestamp == 0) {
  202              targetRate = p.initialTargetRate;
  203          } else {
  204              /// @dev The target rate adapts over the period since the last update by the utilisation it was left at.
  205              ///      Cannot overflow: `isValid` bounds the adjustment speed by 1,000 per year and the normalised
  206              ///      distance is within [-1, 1].
  207              int256 speed = p.adjustmentSpeed.toInt256() * _err(last.utilisation, p.optimalUtilisation) / ONE_18_DP_INT;
  208              /// @dev Cannot overflow: the elapsed time fits the 48-bit timestamp it is measured from.
  209              int256 exponent = speed * (block.timestamp - last.timestamp).toInt256();
  210              /// @dev The cast cannot underflow as the exponential is non-negative. The result cannot overflow: the
  211              ///      stored target rate is bounded by the maximum borrow rate and the exponential by
  212              ///      `ExpLib.WEXP_UPPER_VALUE`.
  213              uint256 adaptedTargetRate =
  214                  Math.mulDiv(last.targetRate, ExpLib.wExp(exponent).toUint256(), MathUtils.ONE_18_DP);
  215  
  216              /// @dev Clamped on every update, not only after adapting, as the bounds may have changed since the last.
  217              targetRate = Math.min(Math.max(adaptedTargetRate, p.targetRateMin), p.targetRateMax);
  218          }
  219  
  220          /// @dev The casts in cannot overflow as `isValid` bounds the target rate and multiplier. The cast out cannot
```

`pool/abstract/Borrowable.sol` lines 595-602

```solidity
  595      ///      to interest already accruing. Emits `PoolStateUpdated` with the resulting pool state, reading the stored
  596      ///      supply since, with interest accrued, no fee shares are pending.
  597      function _updateInterestRates() internal { //@audit-ok
  598          _debtToken.updateBorrowRates(_idleLiquidity);
  599          _updateOnlendFeeConfig();
  600  
  601          emit PoolStateUpdated(_idleLiquidity, totalDebt(), _storedSupply());
  602      }
```

**Exploit steps**

1. Use a pool configured with an AdaptiveCurveBorrowRate module and maintain outstanding debt while utilization is high.
2. Temporarily deposit a large amount of the pool asset, using external capital or a flash-funded position, so the pool's accounted idle liquidity makes utilization fall below the target.
3. Let the deposit operation's `_updateInterestRates` call AdaptiveCurveBorrowRate with the low utilization; the module adapts its target downward over the elapsed period and records the low utilization.
4. Withdraw the temporary deposit in the same block. The withdrawal updates rates again, but no time has elapsed, so the target remains depressed while utilization returns to its prior high level.
5. Keep the debt outstanding and allow interest to accrue at the manipulated lower target rate, or repeat the temporary-liquidity cycle before later updates.

---

<a id="f10"></a>

### 10. [MEDIUM] Zero-valued borrowable collateral can bypass bad-debt liquidation and later be withdrawn

- **Location:** `lending-core/LendingCore.sol:443-452; pool/collateral/BorrowableCollateralToken.sol:46-53`
- **Found by:** adversarial#1, adversarial#2
- **Judge's note:** 2 pass(es): adversarial#1, adversarial#2. Condition: A borrowable pool's share price is below one underlying base unit, the violator has nonzero shares whose conversion rounds to zero, and bad-debt socialization is enabled. LendingCore omits such share balances because collateralOf rounds them to zero, then may treat the loan as collateral-free and write off its debt without burning the shares. Splitting dust shares across accounts can retain collateral that may become valuable if the share price recovers.

**Description**

LendingCore.loanOf() includes collateral only when pool.collateralOf(account) is nonzero, and the socialisation branch treats loanAfter.collaterals.length == 0 as proof that the violator has no collateral. For BorrowableCollateralToken, collateralBalanceOf() is IERC4626(pool()).convertToAssets(balanceOf(account)), rounded down. Therefore, a nonzero escrowed share balance whose current conversion rounds to zero is omitted from the loan entirely. During a TargetHealthLiquidationEngine liquidation, an attacker can request a small nonzero repayment with no collateral seizure; the engine accepts this when the projected loan has no collateral, and LendingCore then writes off all remaining debt because the omitted share balance makes loanAfter.collaterals empty. The collateral-token shares are never burned and remain withdrawable.

**Impact**

When socialiseBadDebt is enabled, an attacker who holds debt and borrowable-collateral shares that currently round to zero can cause nearly all of their debt to be written off while retaining the shares. The loss is charged to pool depositors. If the pool share price later recovers, the retained shares can become materially valuable, making the attacker’s retained collateral more than mere dust.

**Vulnerable code** (read from your files)

`lending-core/LendingCore.sol` lines 441-454

```solidity
  441          ///      only non-zero positions, so an empty collateral list means every collateral amount in underlying is
  442          ///      zero.
  443          LoanPosition[] memory borsWrittenOff;
  444          if (_socialiseBadDebt) {
  445              ILendingCore.Loan memory loanAfter = loanOf(violator);
  446              if (loanAfter.collaterals.length == 0) {
  447                  borsWrittenOff = loanAfter.borrows;
  448                  for (uint256 i = 0; i < borsWrittenOff.length; i++) {
  449                      LoanPosition memory borWrittenOff = borsWrittenOff[i];
  450                      borWrittenOff.amount = borWrittenOff.pool.writeOffDebt(violator);
  451                      emit BadDebtSocialised(borWrittenOff.pool, violator, msg.sender, borWrittenOff.amount);
  452                  }
  453              }
  454          }
```

`pool/collateral/BorrowableCollateralToken.sol` lines 44-54

```solidity
   44  
   45      /// @inheritdoc ICollateralToken
   46      function collateralBalanceOf(address account) public view override(ICollateralToken) returns (uint256) { //@audit-ok
   47          return IERC4626(pool()).convertToAssets(ERC20Upgradeable.balanceOf(account));
   48      }
   49  
   50      /// @inheritdoc ICollateralToken
   51      function totalCollateral() public view override(ICollateralToken) returns (uint256) { //@audit-ok
   52          return IERC4626(pool()).convertToAssets(ERC20Upgradeable.totalSupply());
   53      }
   54  }
```

**Exploit steps**

1. Use a CollateralisableBorrowablePool with socialiseBadDebt enabled and a TargetHealthLiquidationEngine configured as the LendingCore liquidation engine.
2. Obtain borrowable collateral shares and borrow against them while their convertToAssets value is nonzero and the loan is initially valid.
3. Cause or wait for the pool share price to fall sufficiently that the attacker’s nonzero collateral-token balance converts to zero underlying units under BorrowableCollateralToken.collateralBalanceOf(). This can occur after a pool loss or bad-debt write-off.
4. Call LendingCore.liquidate() against the attacker’s own account, requesting no collateral positions and a small nonzero repayment for one borrow position.
5. TargetHealthLiquidationEngine resolves no collateral seizure, accepts the small repayment because the collateral entitlement is zero, and leaves remaining collateral and debt arrays empty/nonzero respectively.
6. LendingCore repays the small amount, sees loanAfter.collaterals.length == 0, and calls writeOffDebt() for the remaining debt.
7. After the debt is written off, withdraw the still-held collateral shares through withdrawCollateral(). Any subsequent recovery in the pool share price benefits the attacker while the written-off debt remains a loss to depositors.

---

<a id="f11"></a>

### 11. [MEDIUM] Staleness circuit breaker accepts an unchecked stale fallback

- **Location:** `oracle/node-manager/lib/nodes/StalenessCircuitBreakerNode.sol:34-38`
- **Found by:** temporal_staleness#1
- **Judge's note:** 1 pass(es): temporal_staleness#1. Condition: The primary oracle output is stale and the configured fallback output is also stale or otherwise overvalues collateral. StalenessCircuitBreakerNode checks freshness only for the primary and returns the fallback without validating it. During a primary outage, an old fallback price can therefore be used for borrowing and liquidation decisions.

**Description**

When the primary output exceeds the staleness tolerance, the node immediately returns the optional fallback output without checking the fallback timestamp or recursively enforcing its freshness. A fallback AggregatorV3, constant, or external node can therefore be arbitrarily old while still being accepted as the current price.

**Impact**

During a primary-feed outage or stale period, lending valuations can silently switch to an old price. If the fallback overvalues collateral, an attacker can borrow or withdraw against collateral at a price that is no longer realizable, causing losses to pool depositors.

**Vulnerable code** (read from your files)

`oracle/node-manager/lib/nodes/StalenessCircuitBreakerNode.sol` lines 32-40

```solidity
   32          }
   33  
   34          if (parentNodeOutputs.length == 2) {
   35              return parentNodeOutputs[1];
   36          }
   37  
   38          revert StalenessToleranceExceeded(parentNodeOutputs[0].nodeType, parentNodeOutputs[0].timestamp);
   39      }
   40
```

**Exploit steps**

1. Configure a staleness circuit breaker with a primary price feed and a fallback feed whose last observation is sufficiently old.
2. Allow the primary feed to become stale while the fallback remains unchanged.
3. Wait for the primary output timestamp to fall outside the configured tolerance.
4. Call the oracle through the lending evaluator; the circuit breaker returns the stale fallback instead of reverting.
5. Borrow the maximum amount or withdraw collateral using the inflated fallback valuation, leaving the pool with undercollateralised debt.

---

<a id="f12"></a>

### 12. [MEDIUM] Sequencer uptime node accepts an invalid zero timestamp

- **Location:** `oracle/node-manager/lib/nodes/SequencerUptimeNode.sol:45-53`
- **Found by:** temporal_staleness#1, edge_case_boundary#2
- **Judge's note:** 2 pass(es): temporal_staleness#1, edge_case_boundary#2. Condition: The sequencer feed reports the up status with startedAt equal to zero. SequencerUptimeNode accepts startedAt == 0 and regards the sequencer as having been up longer than the grace period. An incomplete uptime observation can therefore release stale parent prices during an L2 outage.

**Description**

The node rejects nonzero sequencer answers but never rejects startedAt == 0. With answer == 0 and startedAt == 0, block.timestamp - startedAt is always larger than any ordinary grace period, so the node immediately returns the parent price. A zero timestamp represents an uninitialized or incomplete status observation, not a valid sequencer restart time.

**Impact**

A price graph can be treated as sequencer-safe immediately after an invalid or incomplete uptime-feed response. During or immediately after an L2 outage, stale parent prices can therefore be used for borrowing, health checks, and liquidation decisions, potentially allowing undercollateralized borrowing or incorrect liquidations.

**Vulnerable code** (read from your files)

`oracle/node-manager/lib/nodes/SequencerUptimeNode.sol` lines 43-55

```solidity
   43          returns (NodeOutput.Data memory)
   44      {
   45          (address sequencerUptimeFeed, uint256 gracePeriod) = abi.decode(parameters, (address, uint256));
   46  
   47          (, int256 answer, uint256 startedAt,,) = IAggregatorV3(sequencerUptimeFeed).latestRoundData();
   48          if (answer != 0) revert SequencerDown(sequencerUptimeFeed);
   49  
   50          // forge-lint: disable-next-line(block-timestamp)
   51          if (block.timestamp - startedAt < gracePeriod) revert GracePeriodNotOver(sequencerUptimeFeed);
   52  
   53          return parentNodeOutputs[0];
   54      }
   55
```

**Exploit steps**

1. Register a SEQUENCER_UPTIME node around a parent price node with a positive grace period.
2. Have the uptime feed return answer 0 and startedAt 0.
3. Process the node before the configured grace period that should have followed a real sequencer restart.
4. The check at line 51 evaluates block.timestamp - 0 < gracePeriod as false for a normal grace period, so the stale parent output is returned instead of reverting.
5. Use the resulting oracle price in LendingCore borrowing or liquidation operations while the parent price is stale.

---

<a id="f13"></a>

### 13. [LOW] Fee-on-transfer assets are booked at the requested amount

- **Location:** `pool/abstract/Borrowable.sol:575-579; pool/abstract/Borrowable.sol:493-499; pool/CollateralisablePool.sol:110-114`
- **Found by:** accounting#1, external_calls#1, external_calls#2
- **Judge's note:** 3 pass(es): accounting#1, external_calls#1, external_calls#2. Condition: The configured underlying token charges a transfer fee or otherwise delivers less than the requested amount. Incoming transfers are accounted for at the requested amount, both for idle liquidity and protected collateral, without measuring the balance delta. This can over-credit shares or collateral and leave later withdrawals, borrows, or redemptions underfunded.

**Description**

Incoming token transfers are treated as successful for the full requested amount without measuring the pool's balance delta. Borrowable._transferIn calls the ERC-4626 transfer and then increments _idleLiquidity by assets, while _repay burns the full repayment amount after the transfer. CollateralisablePool similarly mints the full requested collateral amount after safeTransferFrom. SafeERC20 only handles return-value compatibility; it does not ensure that a fee-on-transfer token delivered the requested amount.

**Impact**

A fee-on-transfer asset makes pool accounting exceed the assets actually held. Repayments can burn a borrower's full debt while delivering less to the pool, and collateral deposits can mint claims larger than the underlying received. Existing depositors absorb the shortfall, and withdrawals, borrows, seizures, or redemptions can later revert when the pool lacks the accounted balance.

**Vulnerable code** (read from your files)

`pool/abstract/Borrowable.sol` lines 573-581

```solidity
  573      /// @dev Books the underlying into idle liquidity once it has arrived, so a reentrant caller never sees liquidity
  574      ///      the pool has not received.
  575      function _transferIn(address from, uint256 assets) internal override(ERC4626Upgradeable) { //@audit-ok
  576          super._transferIn(from, assets);
  577  
  578          _idleLiquidity += assets;
  579      }
  580  
  581      /// @inheritdoc ERC4626Upgradeable
```

`pool/abstract/Borrowable.sol` lines 491-501

```solidity
  491          if (debt == 0) revert NoDebt(receiver);
  492  
  493          repayment = Math.min(amount, debt);
  494  
  495          // LendingCore binds `caller` to the account providing the repayment funds.
  496          // slither-disable-next-line arbitrary-send-erc20
  497          _transferIn(caller, repayment);
  498          _debtToken.burn(receiver, repayment);
  499  
  500          _updateInterestRates();
  501      }
```

`pool/CollateralisablePool.sol` lines 108-116

```solidity
  108          if (assets == 0 || shares != 0) revert InvalidCollateralArgs();
  109  
  110          // LendingCore binds `caller` to the account providing the collateral assets.
  111          // slither-disable-next-line arbitrary-send-erc20
  112          SafeERC20.safeTransferFrom(_asset, caller, address(this), assets);
  113          _collateralToken.mint(receiver, assets);
  114  
  115          return (assets, 0);
  116      }
```

**Exploit steps**

1. Deploy or configure a pool with an ERC-20 whose transferFrom charges a fee, which is accepted because the pool only checks the token interface and decimals.
2. Deposit or repay an amount such as 100 tokens; the token transfers only 90 to the pool while the contract books 100 in _idleLiquidity or burns 100 debt.
3. Repeat the operation or use the inflated accounting to withdraw, borrow, or redeem the full booked amount.
4. The pool either pays the missing amount from other depositors' liquidity or reverts once its actual token balance is insufficient.

---

<a id="f14"></a>

### 14. [LOW] Rebasing assets desynchronize pool accounting from the token balance

- **Location:** `pool/abstract/Borrowable.sol:406-408; pool/abstract/Borrowable.sol:573-587; pool/CollateralisablePool.sol:89-92`
- **Found by:** external_calls#1, external_calls#2
- **Judge's note:** 2 pass(es): external_calls#1, external_calls#2. Condition: The configured underlying token rebases without a corresponding pool accounting operation. The pool relies on stored liquidity and nominal collateral-token balances rather than reconciling token balances. A negative rebase can make accounted withdrawals or seizures unpayable, while a positive rebase is omitted from normal accounting.

**Description**

Borrowable.totalAssets is derived from the stored _idleLiquidity and debt rather than the underlying token balance, and _idleLiquidity is changed only when the contract itself accounts for a transfer. CollateralisablePool.totalAssets and totalCollateral are likewise based on nominal collateral-token balances. No rebasing detection or balance reconciliation is performed.

**Impact**

A negative rebase leaves the pool owing more assets than it holds, causing later withdrawals, collateral seizures, or borrow transfers to revert and potentially locking users' funds. A positive rebase creates token balance that is not reflected in share or collateral accounting, so the excess is not claimable through normal pool operations and can make reported share prices and caps incorrect.

**Vulnerable code** (read from your files)

`pool/abstract/Borrowable.sol` lines 404-410

```solidity
  404      /// @dev Includes idle liquidity and outstanding debt. The operator's and Onlend's fees are not deducted; they are
  405      ///      claimed by the operator and Onlend fee shares counted in `totalSupply`.
  406      function totalAssets() public view virtual override(BasePool, ERC4626Upgradeable) returns (uint256) { //@audit-ok
  407          return _idleLiquidity + totalDebt();
  408      }
  409  
  410      /// @inheritdoc BasePool
```

`pool/abstract/Borrowable.sol` lines 571-589

```solidity
  571  
  572      /// @inheritdoc ERC4626Upgradeable
  573      /// @dev Books the underlying into idle liquidity once it has arrived, so a reentrant caller never sees liquidity
  574      ///      the pool has not received.
  575      function _transferIn(address from, uint256 assets) internal override(ERC4626Upgradeable) { //@audit-ok
  576          super._transferIn(from, assets);
  577  
  578          _idleLiquidity += assets;
  579      }
  580  
  581      /// @inheritdoc ERC4626Upgradeable
  582      /// @dev Books the underlying out of idle liquidity before it leaves, so a reentrant caller never sees liquidity the
  583      ///      pool has already committed.
  584      function _transferOut(address to, uint256 assets) internal override(ERC4626Upgradeable) { //@audit-ok
  585          _idleLiquidity -= assets;
  586  
  587          super._transferOut(to, assets);
  588      }
  589
```

`pool/CollateralisablePool.sol` lines 87-94

```solidity
   87  
   88      /// @inheritdoc BasePool
   89      /// @dev All assets accounted for by a collateralisable pool are collateral, so this equals `totalCollateral()`.
   90      function totalAssets() public view override(BasePool) returns (uint256) { //@audit-ok
   91          return totalCollateral();
   92      }
   93  
   94      /// @notice Applies protected collateral deposit accounting.
```

**Exploit steps**

1. Configure a pool with a rebasing ERC-20 and have users deposit collateral or ERC-4626 liquidity.
2. Trigger a negative rebase that reduces the pool's token balance without changing _idleLiquidity, debt, or collateral-token balances.
3. Attempt to withdraw, redeem, seize collateral, or transfer a borrow amount that the stored accounting permits.
4. The pool's token transfer reverts once the actual balance is below the nominal amount, leaving the remaining claims locked or the pool insolvent.

---

<a id="f15"></a>

### 15. [LOW] NodeOracle accepts arbitrary asset decimals, enabling severe mispricing or valuation denial of service

- **Location:** `oracle/NodeOracle.sol:76-81 and oracle/NodeOracle.sol:127-130`
- **Found by:** external_calls#2, admin_config#1, admin_config#2
- **Judge's note:** 3 pass(es): external_calls#2, admin_config#1, admin_config#2. Condition: A trusted node updater supplies assetDecimals that do not match the pool asset or are unsafe for the exponentiation. NodeOracle trusts the caller-supplied decimals instead of checking the pool asset, so valuation can be scaled by powers of ten or revert for an extreme exponent. Exploitation requires trusted oracle misconfiguration.

**Description**

setNodeId accepts any uint8 assetDecimals and only validates that the node can be processed. It does not compare assetDecimals with pool.asset().decimals() or enforce a safe exponent range. OracleConsumer later computes amount * price / 10 ** priceFeed.assetDecimals at oracle-consumer/abstract/OracleConsumer.sol:73-75. A wrong decimal count changes valuation by powers of ten, while a value such as 255 makes the exponentiation revert.

**Impact**

A configuration update can make collateral appear vastly more valuable than it is, allowing borrowers to take substantially undercollateralized loans and drain pool liquidity. Conversely, it can make positions appear worthless or make every health, liquidation, and USD-cap check revert.

**Vulnerable code** (read from your files)

`oracle/NodeOracle.sol` lines 74-83

```solidity
   74      /// @inheritdoc INodeOracle
   75      /// @dev Reverts if `nodeId` cannot be processed so a pool's node can be replaced but not removed.
   76      function setNodeId(address pool, bytes32 nodeId, uint8 assetDecimals)
   77          external
   78          override
   79          onlyRole(NODE_UPDATER_ROLE)
   80      {
   81          _setNodeId(pool, nodeId, assetDecimals);
   82      }
   83
```

`oracle/NodeOracle.sol` lines 125-132

```solidity
  125      /// @param  nodeId         Identifier of the node in the node manager
  126      /// @param  assetDecimals  Decimals of the pool's underlying asset
  127      function _setNodeId(address pool, bytes32 nodeId, uint8 assetDecimals) private {
  128          _nodeManager.process(nodeId);
  129          _poolNodes[IPool(pool)] = OracleNode({nodeId: nodeId, assetDecimals: assetDecimals});
  130          emit NodeIdSetForPool(IPool(pool), nodeId, assetDecimals);
  131      }
  132
```

**Exploit steps**

1. Configure a live pool's node with a valid nodeId but pass an assetDecimals value different from the underlying token's actual decimals, such as 6 for an 18-decimal asset.
2. Have a FactorLoanEvaluator or TargetHealthLiquidationEngine use this NodeOracle and evaluate a loan.
3. The evaluator values the same base-unit amount using the wrong denominator, potentially overstating collateral by 10^12 and allowing an excessive borrow.
4. Alternatively, call setNodeId with assetDecimals equal to 255.
5. Any valuation path reaches 10 ** 255 in OracleConsumer._oracleValue and reverts, blocking health-dependent operations and liquidation.

---

<a id="f16"></a>

### 16. [LOW] Unbounded liquidation bonuses can manufacture bad debt

- **Location:** `liquidation/TargetHealthLiquidationEngine.sol:399-405 and 493-510`
- **Found by:** admin_config#1, admin_config#2, edge_case_boundary#1, edge_case_boundary#2
- **Judge's note:** 4 pass(es): admin_config#1, admin_config#2, edge_case_boundary#1, edge_case_boundary#2. Condition: A trusted liquidation configurator sets bonuses incompatible with the evaluator, especially a very large maxBonus, and a position becomes liquidatable. Bonus validation only checks minBonus <= maxBonus, allowing values that can pay out all collateral against a fraction of the debt; the no-collateral-left path skips the dust check. This can manufacture bad debt for depositors, but requires privileged misconfiguration.

**Description**

Collateral bonuses are validated only with minBonus <= maxBonus. A uint16 maximum bonus, including 10000 bps or more, is accepted without checking it against the loan evaluator's collateral factor. The entitlement formula allows a liquidator to seize all collateral while repaying collateralValue / (1 + bonus). When all collateral is seized, the target-health and dust checks are skipped even if substantial debt remains.

**Impact**

With a sufficiently large valid bonus, a borrower can self-liquidate a nearly solvent position, repay only a fraction of its debt, recover all collateral, and leave the remaining debt as bad debt. If socialiseBadDebt is enabled, the remaining debt is immediately written off against pool depositors.

**Vulnerable code** (read from your files)

`liquidation/TargetHealthLiquidationEngine.sol` lines 397-407

```solidity
  397      /// @param minBonus Bonus paid at or above the ramp's start health, with 4 decimals.
  398      /// @param maxBonus Bonus paid at or below the ramp's end health, with 4 decimals.
  399      function _addPool(IPool pool, uint16 minBonus, uint16 maxBonus) internal { //@audit-ok
  400          if (isPoolAdded(pool)) revert PoolAlreadyAdded(pool);
  401          _checkBonusRange(minBonus, maxBonus);
  402  
  403          _bonuses[pool] = CollateralBonus({minBonus: minBonus, maxBonus: maxBonus, isAdded: true});
  404  
  405          emit PoolAdded(pool, minBonus, maxBonus);
  406      }
  407
```

`liquidation/TargetHealthLiquidationEngine.sol` lines 491-512

```solidity
  491      /// @param health The loan's health before the liquidation, which fixes the bonus each seizure earns.
  492      /// @return repayValue The value of the borrows to repay, rounded down.
  493      function _checkEntitlement( //@audit-ok
  494          ILendingCore.LoanPosition[] memory colsToSeize,
  495          ILendingCore.LoanPosition[] memory borsToRepay,
  496          uint256 health
  497      ) private view returns (uint256 repayValue) {
  498          uint256 requiredValue;
  499          for (uint256 i; i < colsToSeize.length; ++i) {
  500              ILendingCore.LoanPosition memory colToSeize = colsToSeize[i];
  501              if (colToSeize.amount == 0) continue;
  502  
  503              uint256 bonus = _bonus(colToSeize.pool, health);
  504              requiredValue += _oracleValue(colToSeize.pool, colToSeize.amount, Math.Rounding.Ceil)
  505                  .mulDiv(MathUtils.ONE_4_DP, MathUtils.ONE_4_DP + bonus, Math.Rounding.Ceil);
  506          }
  507  
  508          repayValue = _totalValue(borsToRepay);
  509  
  510          if (repayValue < requiredValue) revert InsufficientRepayment(repayValue, requiredValue);
  511      }
  512
```

**Exploit steps**

1. Configure FactorLoanEvaluator with a collateral factor of 10000 bps and a borrow factor of 10000 bps.
2. Configure TargetHealthLiquidationEngine with maxBonus = 10000 bps for that collateral; the configuration passes _checkBonusRange.
3. Create a position with collateral value 99 and debt value 100, making health slightly below 1e18 and therefore liquidatable.
4. Have the borrower call liquidate on itself, requesting all collateral and a repayment of 50.
5. The engine calculates the required repayment for 99 collateral at a 100% bonus as ceil(99 / 2) = 50, so entitlement passes.
6. The remaining loan has debt but no collateral, so _checkTargetHealth and _checkDust do not prevent the liquidation.
7. The borrower receives all collateral while 50 debt remains; with bad-debt socialisation enabled, LendingCore writes off that remainder.

---

<a id="f17"></a>

### 17. [LOW] LendingCore can permanently list a pool bound to a different router

- **Location:** `lending-core/LendingCore.sol:591-599`
- **Found by:** admin_config#2
- **Judge's note:** 1 pass(es): admin_config#2. Condition: A trusted pool lister adds an IPool implementation bound to a different LendingCore or otherwise unsuitable for this core. LendingCore does not verify pool.lendingCore() and cannot remove listed pools, so a foreign pool remains in every loan traversal and can add failing calls or excessive gas. The trigger is privileged pool-listing misconfiguration.

**Description**

_addPool validates only IPool ERC-165 support. It does not check that IPool(pool).lendingCore() equals address(this). Listed pools cannot be removed; they can only be deprecated, and deprecated pools remain in _pools and are still queried by loanOf.

**Impact**

An incorrectly listed pool cannot execute routed operations through this LendingCore because BasePool.onlyLendingCore rejects the calls. Since it remains permanently listed, it continues to add external calls to every loan construction and can make health-dependent operations fail or consume excessive gas. If the foreign pool has positions, those positions are also included in this core's loanOf results even though this core cannot operate the pool.

**Vulnerable code** (read from your files)

`lending-core/LendingCore.sol` lines 589-601

```solidity
  589      }
  590  
  591      /// @dev Does not check that the `pool` is bound to `this` contract. Every listed pool, deprecated or not, adds two
  592      ///      external calls to each loan built by `loanOf`, and so to every withdrawal, borrow and liquidation. Pools
  593      ///      cannot be delisted so the cost only grows. It's the lister's responsibility to ensure a reasonable length.
  594      function _addPool(address pool) internal { //@audit-ok
  595          if (!ERC165Checker.supportsInterface(pool, type(IPool).interfaceId)) revert InvalidPool(pool);
  596          if (_pools.contains(pool)) revert PoolAlreadyAdded(pool);
  597  
  598          _pools.set(pool, uint256(PoolStatus.ACTIVE));
  599          emit PoolAdded(pool);
  600      }
  601
```

**Exploit steps**

1. Deploy or select a valid IPool whose lendingCore() is another LendingCore address, or whose lendingCore is address(0).
2. Grant POOL_LISTING_ROLE to an administrator and call addPool(foreignPool).
3. Call depositCollateral, withdrawCollateral, borrow, repay, or liquidate through this LendingCore for the listed pool.
4. The call reaches the pool, but BasePool.onlyLendingCore reverts with NotLendingCoreCaller because msg.sender is this LendingCore rather than the pool's configured router.
5. Deprecating the pool does not remove it from loanOf or restore routed access.

---

<a id="f18"></a>

### 18. [LOW] Future-dated oracle observations bypass staleness protection

- **Location:** `oracle/node-manager/lib/nodes/AggregatorV3Node.sol:27-40 and oracle/node-manager/lib/nodes/StalenessCircuitBreakerNode.sol:25-38`
- **Found by:** temporal_staleness#1, temporal_staleness#2, edge_case_boundary#1
- **Judge's note:** 3 pass(es): temporal_staleness#1, temporal_staleness#2, edge_case_boundary#1. Condition: A configured feed or yield adapter reports a future-dated observation. Future timestamps pass the staleness comparison and are also treated as having zero age by YieldTrackingBorrowRate, allowing stale prices or APRs to remain active. This depends on malformed or manipulated external feed data.

**Description**

AggregatorV3Node.process accepts the aggregator's updatedAt value without checking that it is not in the future. StalenessCircuitBreakerNode then considers an observation fresh whenever block.timestamp - stalenessTolerance <= primaryNode.timestamp. A future timestamp therefore remains fresh regardless of how old the actual answer is. The same future-timestamp assumption exists in YieldTrackingBorrowRate._targetRate(), where Math.saturatingSub(block.timestamp, updatedAt) evaluates to zero for a future updatedAt.

**Impact**

A stale or manipulated price can remain accepted by a staleness circuit breaker and be used by FactorLoanEvaluator or TargetHealthLiquidationEngine, allowing borrowing against an outdated inflated price or delaying liquidations. A stale future-dated APR can also bypass the fallback rate and keep borrowing rates based on obsolete data.

**Vulnerable code** (read from your files)

`oracle/node-manager/lib/nodes/AggregatorV3Node.sol` lines 25-42

```solidity
   25      ///         revert on overflow of the scaling factor.
   26      /// @param  parameters  ABI-encoded aggregator address
   27      function process(bytes memory parameters) internal view returns (NodeOutput.Data memory) {
   28          IAggregatorV3 aggregator = IAggregatorV3(abi.decode(parameters, (address)));
   29  
   30          (, int256 answer,, uint256 updatedAt,) = aggregator.latestRoundData();
   31          if (updatedAt == 0) revert ZeroUpdatedAt(address(aggregator));
   32  
   33          uint8 feedDecimals = aggregator.decimals();
   34  
   35          uint256 price = SafeCast.toUint256(answer);
   36          price = feedDecimals > PRECISION
   37              ? price / 10 ** (feedDecimals - PRECISION)
   38              : price * 10 ** (PRECISION - feedDecimals);
   39  
   40          return NodeOutput.Data(price, updatedAt, NodeDefinition.NodeType.AGGREGATOR_V3, 0, 0);
   41      }
   42
```

`oracle/node-manager/lib/nodes/StalenessCircuitBreakerNode.sol` lines 23-40

```solidity
   23          returns (NodeOutput.Data memory)
   24      {
   25          uint256 stalenessTolerance = abi.decode(parameters, (uint256));
   26  
   27          /// @dev Cannot underflow: `isValid` rejects any tolerance above `block.timestamp` at registration, and
   28          ///      `block.timestamp` never decreases, so the stored tolerance stays at or below it.
   29          // forge-lint: disable-next-line(block-timestamp)
   30          if (block.timestamp - stalenessTolerance <= parentNodeOutputs[0].timestamp) {
   31              return parentNodeOutputs[0];
   32          }
   33  
   34          if (parentNodeOutputs.length == 2) {
   35              return parentNodeOutputs[1];
   36          }
   37  
   38          revert StalenessToleranceExceeded(parentNodeOutputs[0].nodeType, parentNodeOutputs[0].timestamp);
   39      }
   40
```

**Exploit steps**

1. Use or configure an AggregatorV3-compatible feed that returns an outdated answer together with an updatedAt timestamp greater than the current block timestamp.
2. Register an AGGREGATOR_V3 node for that feed and place it behind a STALENESS_CIRCUIT_BREAKER node.
3. After the real-world observation should be stale, call the configured NodeOracle or a consumer such as FactorLoanEvaluator. The breaker accepts the primary output because its future timestamp satisfies the freshness comparison.
4. Use the resulting stale price in a collateral valuation and borrow against the overstated collateral, or configure the same future-dated observation as a YieldTrackingBorrowRate source so the stale fallback is not selected.

---

<a id="f19"></a>

### 19. [LOW] Liquidation after-hooks receive stale write-off amounts

- **Location:** `lending-core/LendingCore.sol:443-462`
- **Found by:** edge_case_boundary#1
- **Judge's note:** 1 pass(es): edge_case_boundary#1. Condition: An after-liquidation hook or integration consumes the borsWrittenOff payload. The write-off loop updates only a local LoanPosition copy, so the array passed to the after-hook still contains the pre-write-off debt amounts. Integrations using that payload can record or reward incorrect write-off values.

**Description**

During bad-debt socialisation, borsWrittenOff is copied from loanAfter.borrows. The loop assigns LoanPosition memory borWrittenOff = borsWrittenOff[i] and updates borWrittenOff.amount, which modifies only the local copy. The borsWrittenOff array itself retains the original pre-write-off debt amounts, yet that unchanged array is passed to the LC_LIQUIDATE AFTER hook.

**Impact**

Liquidation integrations that use the AFTER hook's write-off amounts can record or reward the wrong value. A hook can believe the original debt was written off even when the pool wrote off a different amount, resulting in incorrect external accounting or overpayment of liquidation-related rewards.

**Vulnerable code** (read from your files)

`lending-core/LendingCore.sol` lines 441-464

```solidity
  441          ///      only non-zero positions, so an empty collateral list means every collateral amount in underlying is
  442          ///      zero.
  443          LoanPosition[] memory borsWrittenOff;
  444          if (_socialiseBadDebt) {
  445              ILendingCore.Loan memory loanAfter = loanOf(violator);
  446              if (loanAfter.collaterals.length == 0) {
  447                  borsWrittenOff = loanAfter.borrows;
  448                  for (uint256 i = 0; i < borsWrittenOff.length; i++) {
  449                      LoanPosition memory borWrittenOff = borsWrittenOff[i];
  450                      borWrittenOff.amount = borWrittenOff.pool.writeOffDebt(violator);
  451                      emit BadDebtSocialised(borWrittenOff.pool, violator, msg.sender, borWrittenOff.amount);
  452                  }
  453              }
  454          }
  455  
  456          emit Liquidated(violator, msg.sender, health);
  457  
  458          _fireHook(
  459              Phase.AFTER,
  460              ActionLib.LC_LIQUIDATE,
  461              abi.encode(violator, msg.sender, msg.sender, cols, bors, borsWrittenOff)
  462          );
  463      }
  464
```

**Exploit steps**

1. Enable bad-debt socialisation and configure a custom LC_LIQUIDATE AFTER hook that decodes and acts on borsWrittenOff.
2. Liquidate a position that retains debt after collateral seizure.
3. LendingCore calls pool.writeOffDebt and receives the actual written-off amount, but stores it only in the local borWrittenOff copy.
4. The AFTER hook receives borsWrittenOff with the original remaining debt amount instead of the actual write-off amount.
5. The hook records or distributes value using the stale amount.

---
