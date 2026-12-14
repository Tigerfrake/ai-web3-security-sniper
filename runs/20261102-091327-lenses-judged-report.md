# Audit report: shared

_2026-11-02 · pipeline `lenses-judged` · model `openai/gpt-5.6-luna`_

> These findings and proofs of concept were written by a model. Nothing in this report has been compiled, run or reviewed by a person. Confirm every finding against the code before relying on it, and run every PoC before trusting it.

**Scope:** `/home/tigefrake/Documents/Web3/Contests/Cantina/v4lend/src/shared`
**Findings:** 15 (1 high, 9 medium, 5 low)

## Summary

| # | Severity | Title | Location | PoC |
|---|---|---|---|---|
| 1 | high | [Caller-controlled router commands can send approved funds to an arbitrary recipient](#f1) | `swap/Swapper.sol:90-136 (_routerSwap)` | - |
| 2 | medium | [Fee-first liquidity removal cannot account for fee outflows](#f2) | `swap/Swapper.sol:222-249` | - |
| 3 | medium | [Missing swap data silently produces a successful zero-output swap](#f3) | `Swapper.sol:82-137` | - |
| 4 | medium | [Native-fee liquidity removals do not forward ETH to the position manager](#f4) | `swap/Swapper.sol:230-244 (_decreaseLiquidity)` | - |
| 5 | medium | [Same-pool tick traversal result is discarded and stale pre-crossing state is used](#f5) | `math/LiquidityCalculator.sol:568-661, 857-945` | - |
| 6 | medium | [Constant-liquidity quotes report input that the capped route cannot consume](#f6) | `math/LiquidityCalculator.sol:_planConstantLiquidity and _routeOutput (` | - |
| 7 | medium | [Saturating liquidity comparison can select the wrong swap direction](#f7) | `math/LiquidityCalculator.sol:1218-1222, 1227-1235` | - |
| 8 | medium | [Same-pool analytic quote rounds fee gross-up down](#f8) | `math/LiquidityCalculator.sol:696-710 and 729-743` | - |
| 9 | medium | [Same-pool planning has an attacker-controlled unbounded tick-crossing loop](#f9) | `math/LiquidityCalculator.sol:650-651 and _traverseTicks at lines 857-9` | - |
| 10 | medium | [One-unit in-range surpluses are always treated as zero swap](#f10) | `math/LiquidityCalculator.sol:527-555 (_solveRouteInputInRange) and 406` | - |
| 11 | low | [Liquidity-removal minimums do not account for fee-on-transfer deductions](#f11) | `Swapper.sol:_decreaseLiquidity (lines 230-248)` | - |
| 12 | low | [Balance-delta accounting is unsafe for rebasing tokens](#f12) | `Swapper.sol:_routerSwap (lines 83-84 and 129-130), Swapper.sol:_decrea` | - |
| 13 | low | [Large swap amounts are truncated or overflow when cast to int256](#f13) | `math/LiquidityCalculator.sol:374-377 and 891-915` | - |
| 14 | low | [Token1-to-token0 quote overflows before applying the price ceiling](#f14) | `math/LiquidityCalculator.sol:509-513` | - |
| 15 | low | [Proportional liquidity removal uses an overflowing multiply instead of mulDiv](#f15) | `planning/AutoLeverageLib.sol:141-145` | - |

## Findings

<a id="f1"></a>

### 1. [HIGH] Caller-controlled router commands can send approved funds to an arbitrary recipient

- **Location:** `swap/Swapper.sol:90-136 (_routerSwap)`
- **Found by:** accounting#2, external_calls#2
- **Judge's note:** 2 pass(es): accounting#2, external_calls#2. Condition: An untrusted caller can reach a derived public entrypoint that exposes arbitrary Universal Router calldata and amountIn against Swapper-held or newly deposited funds. The Swapper transfers the full input to Universal Router without validating commands, recipient, consumption, or returned input, and accepts zero output when amountOutMin is zero. A supplied SWEEP command can therefore send the transferred tokens to an attacker.

**Description**

The function forwards caller-supplied Universal Router or 0x calldata without validating the commands, recipient, or that a real swap occurred. For Universal Router calls, the contract first transfers `params.amountIn` to the router at line 105, after which the supplied commands can simply sweep those tokens to an attacker. The only postcondition is `amountOutDelta >= amountOutMin`; when `amountOutMin` is zero, an output of zero is accepted.

**Impact**

A public derived entrypoint that forwards user-supplied swap data can be used to drain the Swapper's existing token balance, up to the supplied `amountIn`, without providing any output.

**Vulnerable code** (read from your files)

`swap/Swapper.sol` lines 78-137

```solidity
   78      function _routerSwap(RouterSwapParams memory params) //@audit-ok
   79          internal
   80          returns (uint256 amountInDelta, uint256 amountOutDelta)
   81      {
   82          if (params.amountIn > 0) {
   83              uint256 balanceInBefore = params.tokenIn.balanceOfSelf();
   84              uint256 balanceOutBefore = params.tokenOut.balanceOfSelf();
   85  
   86              // Check for direct WETH/ETH swaps
   87              bool isDirectWethSwap = NativeAssetLib.isDirectWrappedNativeSwap(weth, params.tokenIn, params.tokenOut);
   88              if (isDirectWethSwap) {
   89                  NativeAssetLib.handleDirectWrappedNativeSwap(weth, params.tokenIn, params.tokenOut, params.amountIn);
   90              } else if (params.swapData.length > 0) {
   91                  // Check if this is Universal Router data by looking at first 32 bytes
   92                  bool isUniversalRouter;
   93                  bytes memory swapData = params.swapData;
   94                  address uniRouter = universalRouter;
   95                  assembly {
   96                      let firstWord := mload(add(swapData, 32))
   97                      isUniversalRouter := eq(firstWord, uniRouter)
   98                  }
   99  
  100                  if (isUniversalRouter) {
  101                      // Handle Universal Router case
  102                      (, bytes memory routerData) = abi.decode(params.swapData, (address, bytes));
  103                      UniversalRouterData memory data = abi.decode(routerData, (UniversalRouterData));
  104                      if (!params.tokenIn.isAddressZero()) {
  105                          params.tokenIn.transfer(universalRouter, params.amountIn);
  106                      }
  107                      IUniversalRouter(universalRouter)
  108                      .execute{value: params.tokenIn.isAddressZero() ? params.amountIn : 0}(
  109                          data.commands, data.inputs, data.deadline
  110                      );
  111                  } else {
  112                      if (!params.tokenIn.isAddressZero()) {
  113                          IERC20 tokenIn = IERC20(Currency.unwrap(params.tokenIn));
  114                          SafeERC20.forceApprove(tokenIn, zeroxAllowanceHolder, params.amountIn);
  115                          (bool success,) = zeroxAllowanceHolder.call(params.swapData);
  116                          if (!success) {
  117                              revert SwapFailed();
  118                          }
  119                          SafeERC20.forceApprove(tokenIn, zeroxAllowanceHolder, 0);
  120                      } else {
  121                          (bool success,) = zeroxAllowanceHolder.call{value: params.amountIn}(params.swapData);
  122                          if (!success) {
  123                              revert SwapFailed();
  124                          }
  125                      }
  126                  }
  127              }
  128  
  129              amountInDelta = balanceInBefore - params.tokenIn.balanceOfSelf();
  130              amountOutDelta = params.tokenOut.balanceOfSelf() - balanceOutBefore;
  131  
  132              if (amountOutDelta < params.amountOutMin) {
  133                  revert SlippageError();
  134              }
  135  
  136              emit Swap(Currency.unwrap(params.tokenIn), Currency.unwrap(params.tokenOut), amountInDelta, amountOutDelta);
  137          }
       ...
```

**Exploit steps**

1. Call a derived public function that invokes `_routerSwap` with an ERC20 `tokenIn`, an amount backed by the contract's balance, `amountOutMin = 0`, and `swapData` identifying the configured Universal Router.
2. Encode a Universal Router `SWEEP` command that sends the transferred `tokenIn` balance to the attacker's address instead of performing a swap.
3. The contract transfers `amountIn` to the Universal Router, which sweeps it to the attacker.
4. The output-token balance remains unchanged, so `amountOutDelta` is zero and the check at line 132 succeeds because the minimum is zero.

---

<a id="f2"></a>

### 2. [MEDIUM] Fee-first liquidity removal cannot account for fee outflows

- **Location:** `swap/Swapper.sol:222-249`
- **Found by:** accounting#1
- **Judge's note:** 1 pass(es): accounting#1. Condition: The fee-first settlement succeeds but its token outflow exceeds the liquidity-removal proceeds for that currency. The function snapshots balances before paying the removal fee and then unconditionally subtracts the snapshot from the final balance. If fee settlement causes a larger outflow than the subsequent removal inflow, the balance-delta subtraction underflows and blocks the removal.

**Description**

_decreaseLiquidity() records the contract balance before the fee-settling zero-liquidity increase, then unconditionally computes the result as `currency.balanceOfSelf() - balanceBefore` at lines 247-248. The fee-first batch intentionally settles the hook's protocol-fee obligation before the decrease (lines 226-244), which can transfer fee tokens out of this contract. If the fee owed is greater than the principal released by the requested liquidity removal, the final balance is lower than the initial balance and the subtraction underflows. The function cannot represent a negative net delta or return the gross removal amount separately from the fee payment.

**Impact**

A position with an outstanding protocol fee larger than the requested removal proceeds, including a zero- or small-liquidity removal, can be permanently unable to use this removal path while the fee condition remains. The transaction reverts even though the PositionManager fee settlement and removal operation itself can complete.

**Vulnerable code** (read from your files)

`swap/Swapper.sol` lines 220-251

```solidity
  220          Currency currency1 = poolKey.currency1;
  221  
  222          // check balance before decreasing liquidity
  223          amount0 = currency0.balanceOfSelf();
  224          amount1 = currency1.balanceOfSelf();
  225  
  226          // fee-first removal: INCREASE(0) settles the hook's protocol fee, then DECREASE and TAKE_PAIR
  227          // @custom:accepted-risk AUDIT-ACCEPTED-SLIPPAGE-U128
  228          // Uniswap v4 encodes amount minima as uint128. Callers/operators are trusted
  229          // to pass uint128-sized slippage minima; larger values intentionally narrow.
  230          positionManager.modifyLiquidities(
  231              FeeFirstRemovalLib.encodeDecrease(
  232                  tokenId,
  233                  liquidityRemove,
  234                  // forge-lint: disable-next-line(unsafe-typecast)
  235                  uint128(amount0Min),
  236                  // forge-lint: disable-next-line(unsafe-typecast)
  237                  uint128(amount1Min),
  238                  decreaseLiquidityHookData,
  239                  currency0,
  240                  currency1,
  241                  address(this)
  242              ),
  243              deadline
  244          );
  245  
  246          // calculate delta
  247          amount0 = currency0.balanceOfSelf() - amount0;
  248          amount1 = currency1.balanceOfSelf() - amount1;
  249      }
  250  
  251      // recieves ETH from swaps
```

**Exploit steps**

1. Create or use a position whose hook has accrued a token0 or token1 protocol-fee obligation.
2. Ensure the Swapper has enough of that token for the zero-liquidity INCREASE to settle the fee, but request a liquidity removal whose released amount is smaller than the fee.
3. Call a derived contract path that invokes _decreaseLiquidity() with that tokenId and liquidityRemove.
4. The fee-first INCREASE transfers the fee from the Swapper, and the DECREASE/TAKE_PAIR returns less than the fee amount.
5. At line 247 or 248, the final balance is subtracted from the smaller pre-operation balance, causing an arithmetic underflow and reverting the entire removal.

---

<a id="f3"></a>

### 3. [MEDIUM] Missing swap data silently produces a successful zero-output swap

- **Location:** `Swapper.sol:82-137`
- **Found by:** accounting#2, external_calls#2, adversarial#1, adversarial#2, edge_case_boundary#2
- **Judge's note:** 5 pass(es): accounting#2, external_calls#2, adversarial#1, adversarial#2, edge_case_boundary#2. Condition: amountIn is nonzero, the swap is not a direct WETH/native conversion, swapData is empty, and amountOutMin is zero. The empty-data branch performs no swap, then reports zero balance deltas and succeeds without using the declared MissingSwapData error. Swap-dependent callers can consequently continue with unconverted and potentially unbalanced assets.

**Description**

When `params.amountIn > 0`, the pair is not a direct WETH/native conversion, and `params.swapData.length == 0`, execution skips both the Universal Router and 0x branches. The function then measures unchanged balances and returns `(0, 0)` without reverting. The declared `MissingSwapData` error is never used.

**Impact**

A derived money-moving operation can proceed after a requested swap was not executed, leaving the position or collateral with the wrong token composition while the caller receives no failure signal from `_routerSwap`. This breaks the expected accounting invariant that a nonzero requested swap either executes or reverts, and can cause downstream logic that treats the call as successful to underfund liquidity or leverage operations.

**Vulnerable code** (read from your files)

`swap/Swapper.sol` lines 80-139

```solidity
   80          returns (uint256 amountInDelta, uint256 amountOutDelta)
   81      {
   82          if (params.amountIn > 0) {
   83              uint256 balanceInBefore = params.tokenIn.balanceOfSelf();
   84              uint256 balanceOutBefore = params.tokenOut.balanceOfSelf();
   85  
   86              // Check for direct WETH/ETH swaps
   87              bool isDirectWethSwap = NativeAssetLib.isDirectWrappedNativeSwap(weth, params.tokenIn, params.tokenOut);
   88              if (isDirectWethSwap) {
   89                  NativeAssetLib.handleDirectWrappedNativeSwap(weth, params.tokenIn, params.tokenOut, params.amountIn);
   90              } else if (params.swapData.length > 0) {
   91                  // Check if this is Universal Router data by looking at first 32 bytes
   92                  bool isUniversalRouter;
   93                  bytes memory swapData = params.swapData;
   94                  address uniRouter = universalRouter;
   95                  assembly {
   96                      let firstWord := mload(add(swapData, 32))
   97                      isUniversalRouter := eq(firstWord, uniRouter)
   98                  }
   99  
  100                  if (isUniversalRouter) {
  101                      // Handle Universal Router case
  102                      (, bytes memory routerData) = abi.decode(params.swapData, (address, bytes));
  103                      UniversalRouterData memory data = abi.decode(routerData, (UniversalRouterData));
  104                      if (!params.tokenIn.isAddressZero()) {
  105                          params.tokenIn.transfer(universalRouter, params.amountIn);
  106                      }
  107                      IUniversalRouter(universalRouter)
  108                      .execute{value: params.tokenIn.isAddressZero() ? params.amountIn : 0}(
  109                          data.commands, data.inputs, data.deadline
  110                      );
  111                  } else {
  112                      if (!params.tokenIn.isAddressZero()) {
  113                          IERC20 tokenIn = IERC20(Currency.unwrap(params.tokenIn));
  114                          SafeERC20.forceApprove(tokenIn, zeroxAllowanceHolder, params.amountIn);
  115                          (bool success,) = zeroxAllowanceHolder.call(params.swapData);
  116                          if (!success) {
  117                              revert SwapFailed();
  118                          }
  119                          SafeERC20.forceApprove(tokenIn, zeroxAllowanceHolder, 0);
  120                      } else {
  121                          (bool success,) = zeroxAllowanceHolder.call{value: params.amountIn}(params.swapData);
  122                          if (!success) {
  123                              revert SwapFailed();
  124                          }
  125                      }
  126                  }
  127              }
  128  
  129              amountInDelta = balanceInBefore - params.tokenIn.balanceOfSelf();
  130              amountOutDelta = params.tokenOut.balanceOfSelf() - balanceOutBefore;
  131  
  132              if (amountOutDelta < params.amountOutMin) {
  133                  revert SlippageError();
  134              }
  135  
  136              emit Swap(Currency.unwrap(params.tokenIn), Currency.unwrap(params.tokenOut), amountInDelta, amountOutDelta);
  137          }
  138      }
  139
```

**Exploit steps**

1. Call a derived entrypoint that invokes `_routerSwap` for a non-direct ERC20 pair with `amountIn > 0`.
2. Provide an empty `swapData` payload and an `amountOutMin` of zero.
3. The helper skips both external swap branches, leaves all balances unchanged, and returns `amountInDelta = 0` and `amountOutDelta = 0` without reverting.
4. Allow the derived entrypoint to continue using its normal post-swap logic; the requested conversion has silently been omitted.

---

<a id="f4"></a>

### 4. [MEDIUM] Native-fee liquidity removals do not forward ETH to the position manager

- **Location:** `swap/Swapper.sol:230-244 (_decreaseLiquidity)`
- **Found by:** lifecycle#1, external_calls#2
- **Judge's note:** 2 pass(es): lifecycle#1, external_calls#2. Condition: The removed position contains a native currency and its fee-first hook settlement requires a positive native-token payment. modifyLiquidities is called without msg.value, so the position manager cannot receive native ETH for the fee-settling increase action even if the Swapper holds ETH. The removal therefore reverts until another fee-settlement or recovery path is available.

**Description**

`positionManager.modifyLiquidities` is called without a `{value: ...}` modifier. The removal batch begins with a zero-liquidity `INCREASE_LIQUIDITY` specifically to settle hook fees, and that settlement can require native ETH. `NativeAssetLib.balanceIfNative` exists for forwarding the contract's ETH balance to payable position-manager calls, but it is not used here. ETH held by the Swapper is not automatically available as `msg.value` to the external call.

**Impact**

Removing liquidity from a native-token pool whose hook fee is payable in native ETH reverts during the fee-settlement increase, permanently blocking the removal path until the contract is upgraded or the position is otherwise recovered.

**Vulnerable code** (read from your files)

`swap/Swapper.sol` lines 207-249

```solidity
  207      function _decreaseLiquidity( //@audit-ok
  208          uint256 tokenId,
  209          uint128 liquidityRemove,
  210          uint256 amount0Min,
  211          uint256 amount1Min,
  212          uint256 deadline,
  213          bytes memory decreaseLiquidityHookData
  214      ) internal returns (uint256 amount0, uint256 amount1) {
  215          // Get position info to determine currencies for TAKE_PAIR
  216          (PoolKey memory poolKey,) = positionManager.getPoolAndPositionInfo(tokenId);
  217  
  218          // Cache currencies to save gas
  219          Currency currency0 = poolKey.currency0;
  220          Currency currency1 = poolKey.currency1;
  221  
  222          // check balance before decreasing liquidity
  223          amount0 = currency0.balanceOfSelf();
  224          amount1 = currency1.balanceOfSelf();
  225  
  226          // fee-first removal: INCREASE(0) settles the hook's protocol fee, then DECREASE and TAKE_PAIR
  227          // @custom:accepted-risk AUDIT-ACCEPTED-SLIPPAGE-U128
  228          // Uniswap v4 encodes amount minima as uint128. Callers/operators are trusted
  229          // to pass uint128-sized slippage minima; larger values intentionally narrow.
  230          positionManager.modifyLiquidities(
  231              FeeFirstRemovalLib.encodeDecrease(
  232                  tokenId,
  233                  liquidityRemove,
  234                  // forge-lint: disable-next-line(unsafe-typecast)
  235                  uint128(amount0Min),
  236                  // forge-lint: disable-next-line(unsafe-typecast)
  237                  uint128(amount1Min),
  238                  decreaseLiquidityHookData,
  239                  currency0,
  240                  currency1,
  241                  address(this)
  242              ),
  243              deadline
  244          );
  245  
  246          // calculate delta
  247          amount0 = currency0.balanceOfSelf() - amount0;
  248          amount1 = currency1.balanceOfSelf() - amount1;
  249      }
```

**Exploit steps**

1. Create or use a position whose pool contains native ETH and whose hook charges a native-token protocol fee during removal.
2. Ensure the Swapper holds enough ETH to pay the fee, or that the removal would otherwise produce native ETH.
3. Invoke a derived function that calls `_decreaseLiquidity`.
4. The fee-first batch reaches the zero-liquidity increase, but `modifyLiquidities` has `msg.value == 0`; native settlement fails and the entire removal reverts.

---

<a id="f5"></a>

### 5. [MEDIUM] Same-pool tick traversal result is discarded and stale pre-crossing state is used

- **Location:** `math/LiquidityCalculator.sol:568-661, 857-945`
- **Found by:** lifecycle#2, temporal_staleness#2
- **Judge's note:** 2 pass(es): lifecycle#2, temporal_staleness#2. Condition: The balancing traversal crosses at least one initialized tick. calculateSamePool passes a copied SwapState and sqrtPrice into _traverseTicks, whose updates remain in the temporary parameter struct. The caller then reads stale pre-crossing liquidity, amounts, and price, producing an incorrectly sized or optimistic balancing quote.

**Description**

calculateSamePool constructs a new TraverseTicksParams memory struct at line 651 and passes the current SwapState and sqrtPrice into _traverseTicks. _traverseTicks updates params.state, params.sqrtPrice, and params.state amounts/liquidity while crossing initialized ticks, but it does not return the updated values. Because the nested SwapState and scalar sqrtPrice were copied into the temporary TraverseTicksParams struct, the caller's original state and sqrtPrice remain at their pre-traversal snapshots. Lines 653-661 then read lastLiquidity, lastAmount0, lastAmount1, and sqrtPriceLast from this stale state, causing the analytic solver and returned final price to ignore liquidity changes at crossed ticks.

**Impact**

For a same-pool balancing swap whose path crosses an initialized tick, the calculator returns an input amount, output amount, and final sqrtPrice based on the old liquidity and token balances rather than the post-crossing pool state. An integrating liquidity manager can therefore execute an incorrectly sized swap, leaving the deposit imbalanced or causing an optimistic quote to be used for downstream slippage and accounting decisions.

**Vulnerable code** (read from your files)

`math/LiquidityCalculator.sol` lines 566-625

```solidity
  566      /// @return zeroForOne Direction: true for token0->token1, false for token1->token0
  567      /// @return sqrtPrice Final sqrt price after optimal swap
  568      function calculateSamePool(
  569          V4PoolInfo memory pool,
  570          int24 lowerTick,
  571          int24 upperTick,
  572          uint256 amount0,
  573          uint256 amount1,
  574          uint24 outputFeePips
  575      ) external view returns (uint256 inputAmount, uint256 outputAmount, bool zeroForOne, uint160 sqrtPrice) {
  576          if (outputFeePips >= MAX_FEE_PIPS) revert Invalid_Fee();
  577          if (lowerTick >= upperTick || lowerTick < TickMath.MIN_TICK || upperTick > TickMath.MAX_TICK) {
  578              revert Invalid_Tick_Range();
  579          }
  580          RouteState memory route;
  581          route.pool = pool;
  582          uint24 packedProtocolFee;
  583          uint24 lpFee;
  584          (route.sqrtPrice, route.tick, packedProtocolFee, lpFee) = pool.poolMgr.getSlot0(pool.poolIdentifier);
  585          if (route.sqrtPrice == 0) revert Invalid_Pool();
  586          route.liquidity = pool.poolMgr.getLiquidity(pool.poolIdentifier);
  587          uint160 lower = TickMath.getSqrtPriceAtTick(lowerTick);
  588          uint160 upper = TickMath.getSqrtPriceAtTick(upperTick);
  589          zeroForOne = _shouldSwap0to1(amount0, amount1, route.sqrtPrice, lower, upper);
  590          uint16 protocolFee = zeroForOne ? packedProtocolFee.getZeroForOneFee() : packedProtocolFee.getOneForZeroFee();
  591          route.feeRate = protocolFee == 0 ? lpFee : protocolFee.calculateSwapFee(lpFee);
  592          if (route.feeRate >= MAX_FEE_PIPS) revert Invalid_Fee();
  593          route.outputMultiplier = MAX_FEE_PIPS - uint256(outputFeePips);
  594          _prepareRoute(route, zeroForOne);
  595          // The ending price of every candidate's quote fixes the ratio the range needs there.
  596          inputAmount = _solveInputOnQuote(route, amount0, amount1, 0, lower, upper);
  597          (outputAmount, sqrtPrice,,) = _quoteThroughTicksState(route, inputAmount);
  598          if (outputAmount == 0) inputAmount = 0;
  599      }
  600  
  601      function calculateSamePool(
  602          V4PoolInfo memory pool,
  603          int24 lowerTick,
  604          int24 upperTick,
  605          uint256 amount0Target,
  606          uint256 amount1Target
  607      ) external view returns (uint256 inputAmount, uint256 outputAmount, bool swapDir0to1, uint160 sqrtPrice) {
  608          if (amount0Target == 0 && amount1Target == 0) return (0, 0, false, 0);
  609          if (lowerTick >= upperTick || lowerTick < TickMath.MIN_TICK || upperTick > TickMath.MAX_TICK) {
  610              revert Invalid_Tick_Range();
  611          }
  612          SwapState memory state;
  613          uint24 packedProtocolFee;
  614          uint24 lpFeeRate;
  615          // Populate state with liquidity, price, amounts, and fee
  616          {
  617              int24 tickValue;
  618              (sqrtPrice, tickValue, packedProtocolFee, lpFeeRate) = pool.poolMgr.getSlot0(pool.poolIdentifier);
  619              if (sqrtPrice == 0) {
  620                  revert Invalid_Pool();
  621              }
  622              uint128 liquidity = pool.poolMgr.getLiquidity(pool.poolIdentifier);
  623              int24 tickSpacing = pool.tickSpacing;
  624              assembly ("memory-safe") {
  625                  mstore(state, liquidity) // offset 0x00
       ...
```

`math/LiquidityCalculator.sol` lines 855-914

```solidity
  855      /// @dev Simulates crossing initialized ticks until swap direction reverses or price target reached
  856      /// @param params Parameters including pool, state, current price, and swap direction
  857      function _traverseTicks(TraverseTicksParams memory params) private view {
  858          int24 nextTick;
  859          int16 wordPosition = type(int16).min;
  860          uint256 tickBitmap;
  861          do {
  862              // Find next initialized tick
  863              NextInitializedTickResult memory result = _locateNextTick(
  864                  NextInitializedTickParams({
  865                      pool: params.pool,
  866                      tickValue: params.state.tickValue,
  867                      tickSpacing: params.state.tickSpacing,
  868                      swapDir0to1: params.swapDir0to1,
  869                      wordPosition: wordPosition,
  870                      tickBitmap: tickBitmap
  871                  })
  872              );
  873              nextTick = result.nextTick;
  874              wordPosition = result.wordPosition;
  875              tickBitmap = result.tickBitmap;
  876  
  877              if (nextTick < TickMath.MIN_TICK) {
  878                  nextTick = TickMath.MIN_TICK;
  879              } else if (nextTick > TickMath.MAX_TICK) {
  880                  nextTick = TickMath.MAX_TICK;
  881              }
  882  
  883              uint160 sqrtPriceNext = TickMath.getSqrtPriceAtTick(nextTick);
  884              uint256 amount0Target;
  885              uint256 amount1Target;
  886              unchecked {
  887                  if (!params.swapDir0to1) {
  888                      // Swapping token1 -> token0
  889                      uint256 inputAmount;
  890                      uint256 feeAmt;
  891                      (params.sqrtPrice, inputAmount, amount0Target, feeAmt) = SwapMath.computeSwapStep(
  892                          uint160(params.state.sqrtPrice),
  893                          sqrtPriceNext,
  894                          params.state.liquidity,
  895                          -int256(params.state.amount1Target),
  896                          uint24(params.state.feeRate)
  897                      );
  898                      amount1Target = inputAmount + feeAmt; // Total amount consumed
  899                      amount0Target = params.state.amount0Target + amount0Target;
  900                      amount1Target = params.state.amount1Target - amount1Target;
  901                  } else {
  902                      // Swapping token0 -> token1
  903                      uint256 inputAmount;
  904                      uint256 feeAmt;
  905                      (params.sqrtPrice, inputAmount, amount1Target, feeAmt) = SwapMath.computeSwapStep(
  906                          uint160(params.state.sqrtPrice),
  907                          sqrtPriceNext,
  908                          params.state.liquidity,
  909                          -int256(params.state.amount0Target),
  910                          uint24(params.state.feeRate)
  911                      );
  912                      amount0Target = inputAmount + feeAmt; // Total amount consumed
  913                      amount0Target = params.state.amount0Target - amount0Target;
  914                      amount1Target = params.state.amount1Target + amount1Target;
       ...
```

**Exploit steps**

1. Use a V4 pool with an initialized tick between the current price and the price movement required by the supplied token amounts, with a liquidityNet change at that tick.
2. Call calculateSamePool with amounts that make _traverseTicks cross that initialized tick.
3. _traverseTicks updates only its local TraverseTicksParams.state and TraverseTicksParams.sqrtPrice, then returns without exposing those updates.
4. calculateSamePool reads the original state at lines 657-661 and computes the final swap using the pre-crossing liquidity and amounts.
5. Apply the returned plan to the actual pool; the actual swap encounters the crossed-tick liquidity configuration, so its result differs from the calculator's stale plan.

---

<a id="f6"></a>

### 6. [MEDIUM] Constant-liquidity quotes report input that the capped route cannot consume

- **Location:** `math/LiquidityCalculator.sol:_planConstantLiquidity and _routeOutput (lines 472-488, 495-516)`
- **Found by:** math_precision#1
- **Judge's note:** 1 pass(es): math_precision#1. Condition: The constant-liquidity route input would drive the simulated price to a price-domain bound before consuming the full planned input. _planConstantLiquidity retains the full surplus amount while _routeOutput caps only the resulting price and output. The returned plan can therefore claim an input larger than the route actually prices or consumes.

**Description**

_planConstantLiquidity sets inputAmount to the entire surplus-side balance, while _routeOutput caps nextSqrtPrice at MIN_SQRT_PRICE + 1 or MAX_SQRT_PRICE - 1 when the supplied input would move the route beyond the valid price domain. The capped output is returned, but the input is never reduced to the amount actually consumed to reach that bound. Thus the returned plan can claim that a large amount was swapped while outputAmount only prices the smaller amount that reaches the price bound.

**Impact**

Integrators executing the returned plan can transfer or approve more input than the quoted output supports. Depending on router behavior, the unused input can remain stranded in the router, the swap can revert because the exact-input amount cannot be fully consumed, or downstream accounting can treat unspent input as swapped. This also breaks the calculator's input/output economic invariant.

**Vulnerable code** (read from your files)

`math/LiquidityCalculator.sol` lines 449-490

```solidity
  449      function _planConstantLiquidity(
  450          RouteQuote memory route,
  451          uint160 positionSqrtPrice,
  452          int24 lowerTick,
  453          int24 upperTick,
  454          uint256 amount0,
  455          uint256 amount1
  456      ) private pure returns (uint256 inputAmount, uint256 outputAmount, bool swapDir0to1) {
  457          if (amount0 == 0 && amount1 == 0) return (0, 0, false);
  458          if (lowerTick >= upperTick || lowerTick < TickMath.MIN_TICK || upperTick > TickMath.MAX_TICK) {
  459              revert Invalid_Tick_Range();
  460          }
  461  
  462          uint160 sqrtLower = TickMath.getSqrtPriceAtTick(lowerTick);
  463          uint160 sqrtUpper = TickMath.getSqrtPriceAtTick(upperTick);
  464  
  465          // Determine swap direction from the position pool
  466          swapDir0to1 = _shouldSwap0to1(amount0, amount1, positionSqrtPrice, sqrtLower, sqrtUpper);
  467  
  468          // A route without active liquidity cannot deliver anything; plan no swap rather than
  469          // pricing against an empty book (the action then proceeds with what it holds).
  470          if (route.liquidity == 0) return (0, 0, swapDir0to1);
  471  
  472          if (positionSqrtPrice <= sqrtLower) {
  473              // Below range: only token0 is needed, swap all token1
  474              if (amount1 == 0) return (0, 0, swapDir0to1);
  475              inputAmount = amount1;
  476          } else if (positionSqrtPrice >= sqrtUpper) {
  477              // Above range: only token1 is needed, swap all token0
  478              if (amount0 == 0) return (0, 0, swapDir0to1);
  479              inputAmount = amount0;
  480          } else {
  481              inputAmount =
  482                  _solveRouteInputInRange(route, positionSqrtPrice, sqrtLower, sqrtUpper, amount0, amount1, swapDir0to1);
  483              if (inputAmount == 0) return (0, 0, swapDir0to1);
  484          }
  485          outputAmount = _routeOutput(route, swapDir0to1, inputAmount);
  486          // an input that buys nothing (a price at which the whole holding is worth less than one
  487          // unit of the other token) is not worth swapping
  488          if (outputAmount == 0) return (0, 0, swapDir0to1);
  489      }
  490
```

`math/LiquidityCalculator.sol` lines 493-518

```solidity
  493      ///      curve from the route's current sqrt price, and the price is capped at the pool's
  494      ///      sqrt price bounds the way the real swap would stop there. Output is rounded down.
  495      function _routeOutput(RouteQuote memory route, bool zeroForOne, uint256 amountIn)
  496          private
  497          pure
  498          returns (uint256 outputAmount)
  499      {
  500          uint256 amountInNet = FullMath.mulDiv(amountIn, route.inputMultiplier, MAX_FEE_PIPS);
  501          if (amountInNet == 0) return 0;
  502  
  503          uint160 nextSqrtPrice;
  504          if (zeroForOne) {
  505              nextSqrtPrice = SqrtPriceMath.getNextSqrtPriceFromInput(route.sqrtPrice, route.liquidity, amountInNet, true);
  506              if (nextSqrtPrice <= TickMath.MIN_SQRT_PRICE) nextSqrtPrice = TickMath.MIN_SQRT_PRICE + 1;
  507              outputAmount = SqrtPriceMath.getAmount1Delta(nextSqrtPrice, route.sqrtPrice, route.liquidity, false);
  508          } else {
  509              // getNextSqrtPriceFromInput's uint160 cast reverts past the price ceiling; the real
  510              // swap stops there instead, so cap the price the same way.
  511              uint256 nextRaw = uint256(route.sqrtPrice) + FullMath.mulDiv(amountInNet, FixedPoint96.Q96, route.liquidity);
  512              nextSqrtPrice = nextRaw >= TickMath.MAX_SQRT_PRICE ? TickMath.MAX_SQRT_PRICE - 1 : uint160(nextRaw);
  513              outputAmount = SqrtPriceMath.getAmount0Delta(route.sqrtPrice, nextSqrtPrice, route.liquidity, false);
  514          }
  515          outputAmount = FullMath.mulDiv(outputAmount, route.outputMultiplier, MAX_FEE_PIPS);
  516      }
  517  
  518      /// @notice Largest input that still leaves the input token in surplus for the range
```

**Exploit steps**

1. Call the constant-liquidity calculateSimple overload with nonzero swapLiquidity, a route sqrt price close to MIN_SQRT_PRICE or MAX_SQRT_PRICE, valid fees, and a position outside its range so the planner selects the entire surplus balance as input.
2. Choose amount0 or amount1 large enough that the net input would move the route past the corresponding TickMath price bound.
3. Observe that _routeOutput caps nextSqrtPrice and computes only the output available up to that bound, but _planConstantLiquidity still returns the original full surplus amount as inputAmount.
4. Execute a swap using the returned inputAmount; the route can only consume the bounded amount, causing unspent-input handling, a revert, or incorrect accounting.

---

<a id="f7"></a>

### 7. [MEDIUM] Saturating liquidity comparison can select the wrong swap direction

- **Location:** `math/LiquidityCalculator.sol:1218-1222, 1227-1235`
- **Found by:** math_precision#1, adversarial#1
- **Judge's note:** 2 pass(es): math_precision#1, adversarial#1. Condition: The liquidity comparison reaches uint256 saturation, including cases where intermediate products overflow or both side estimates clamp to uint256.max. _checkSwapDirectionInRange uses saturating arithmetic that does not preserve ordering under overflow and can also saturate before the final Q96 scaling. The planner can consequently choose the wrong surplus token and swap direction.

**Description**

_checkSwapDirectionInRange compares the two liquidity requirements after _mulDivSaturating has clamped every result that does not fit uint256 to type(uint256).max. Saturation does not preserve ordering when both sides overflow. For example, with sqrtPrice = 2**96, ticks -1 and 1, amount0 = 2**245, and amount1 = 2**244, the true token0-supported liquidity is greater than the token1-supported liquidity, so the direction should be token0-to-token1. Both calculated values overflow and become uint256.max, causing liquidity0 > liquidity1 to be false and selecting token1-to-token0 instead.

**Impact**

A caller using swapDirection or any planner that relies on _shouldSwap0to1 can swap the non-surplus token, charging unnecessary fees and materially worsening the deposit balance. The inputs are valid uint256 values and can be supplied by a large-token or high-decimal asset.

**Vulnerable code** (read from your files)

`math/LiquidityCalculator.sol` lines 1216-1237

```solidity
 1216      ) private pure returns (bool) {
 1217          unchecked {
 1218              uint256 liquidity0 = _mulDivSaturating(
 1219                  amount0Target, _mulDivSaturating(sqrtPrice, sqrtUpper, sqrtUpper - sqrtPrice), FixedPoint96.Q96
 1220              );
 1221              uint256 liquidity1 = _mulDivSaturating(amount1Target, FixedPoint96.Q96, sqrtPrice - sqrtLower);
 1222              return liquidity0 > liquidity1;
 1223          }
 1224      }
 1225  
 1226      /// @dev floor(a * b / denominator), or type(uint256).max when the result does not fit
 1227      function _mulDivSaturating(uint256 a, uint256 b, uint256 denominator) private pure returns (uint256) { //@audit-ok
 1228          uint256 prod1;
 1229          assembly ("memory-safe") {
 1230              let mm := mulmod(a, b, not(0))
 1231              let prod0 := mul(a, b)
 1232              prod1 := sub(sub(mm, prod0), lt(mm, prod0))
 1233          }
 1234          if (prod1 >= denominator) return type(uint256).max;
 1235          return FullMath.mulDiv(a, b, denominator);
 1236      }
 1237
```

**Exploit steps**

1. Use an in-range position with lowerTick = -1, upperTick = 1 and sqrtPriceX96 = 2**96.
2. Supply amount0 = 2**245 and amount1 = 2**244 to swapDirection or a calculateSimple/calculateSamePool call.
3. The token0 liquidity calculation and token1 liquidity calculation both saturate to uint256.max, even though the uncapped token0 requirement is larger.
4. Observe that the function returns false, selecting token1-to-token0 rather than the correct token0-to-token1 direction.
5. Execute the returned plan; the planner can consume token1 and pay swap fees despite token0 being the surplus side.

---

<a id="f8"></a>

### 8. [MEDIUM] Same-pool analytic quote rounds fee gross-up down

- **Location:** `math/LiquidityCalculator.sol:696-710 and 729-743`
- **Found by:** math_precision#2
- **Judge's note:** 1 pass(es): math_precision#2. Condition: The fee gross-up quotient is non-integral and the returned input is used as an exact-input amount or as the basis for amountOutMinimum. The same-pool solver floors the fee gross-up, whereas reaching the computed net amount may require rounding up. Its input can thus be one unit short of the amount needed for the quoted price movement, causing optimistic quotes or valid swaps to revert.

**Description**

The analytic same-pool solver converts the net token amount required to move the price into a gross amount including the pool fee with `mulDiv(MAX_FEE_PIPS, MAX_FEE_PIPS - state.feeRate)`, which floors the result. Uniswap's exact-input swap logic charges the fee with rounding up, so the required gross amount is `ceil(netAmount * MAX_FEE_PIPS / (MAX_FEE_PIPS - fee))`. When the quotient is non-integral, the returned `inputAmount` is one unit too small while `outputAmount` is calculated for the larger target price movement.

**Impact**

The returned plan can claim an output that the actual pool swap cannot produce. Integrators using the calculator's output as `amountOutMinimum` can have valid swaps revert; if no matching minimum is enforced, the position receives less output than quoted and can remain imbalanced.

**Vulnerable code** (read from your files)

`math/LiquidityCalculator.sol` lines 694-712

```solidity
  694                      } else {
  695                          // Swap to lower bound and update state
  696                          lastAmount1 -= SqrtPriceMath.getAmount1Delta(sqrtPriceLast, sqrtLower, lastLiquidity, true)
  697                              .mulDiv(MAX_FEE_PIPS, MAX_FEE_PIPS - state.feeRate);
  698                          lastAmount0 += SqrtPriceMath.getAmount0Delta(sqrtPriceLast, sqrtLower, lastLiquidity, false);
  699                          sqrtPriceLast = sqrtLower;
  700                          state.sqrtPrice = sqrtPriceLast;
  701                          state.amount0Target = lastAmount0;
  702                          state.amount1Target = lastAmount1;
  703                      }
  704                  }
  705                  // If price is in range, use analytic solution
  706                  if (sqrtPriceLast >= sqrtLower) {
  707                      sqrtPrice = _calculateSwap1to0(state);
  708                      inputAmount = amount1Target - lastAmount1
  709                          + SqrtPriceMath.getAmount1Delta(sqrtPrice, sqrtPriceLast, lastLiquidity, true)
  710                              .mulDiv(MAX_FEE_PIPS, MAX_FEE_PIPS - state.feeRate);
  711                  }
  712                  outputAmount = lastAmount0 - amount0Target
```

`math/LiquidityCalculator.sol` lines 727-745

```solidity
  727                      } else {
  728                          // Swap to upper bound and update state
  729                          lastAmount0 -= SqrtPriceMath.getAmount0Delta(sqrtUpper, sqrtPriceLast, lastLiquidity, true)
  730                              .mulDiv(MAX_FEE_PIPS, MAX_FEE_PIPS - state.feeRate);
  731                          lastAmount1 += SqrtPriceMath.getAmount1Delta(sqrtUpper, sqrtPriceLast, lastLiquidity, false);
  732                          sqrtPriceLast = sqrtUpper;
  733                          state.sqrtPrice = sqrtPriceLast;
  734                          state.amount0Target = lastAmount0;
  735                          state.amount1Target = lastAmount1;
  736                      }
  737                  }
  738                  // If price is in range, use analytic solution
  739                  if (sqrtPriceLast <= sqrtUpper) {
  740                      sqrtPrice = _calculateSwap0to1(state);
  741                      inputAmount = amount0Target - lastAmount0
  742                          + SqrtPriceMath.getAmount0Delta(sqrtPrice, sqrtPriceLast, lastLiquidity, true)
  743                              .mulDiv(MAX_FEE_PIPS, MAX_FEE_PIPS - state.feeRate);
  744                  }
  745                  outputAmount = lastAmount1 - amount1Target
```

**Exploit steps**

1. Use a pool with a nonzero fee and an in-range position whose analytic partial swap requires a net input amount `N` such that `N * 1e6` is not divisible by `1e6 - feeRate`.
2. Provide token amounts that cause `calculateSamePool` to enter the analytic branch at lines 705-710 or 738-743.
3. Observe that the function returns `floor(N * 1e6 / (1e6 - feeRate))` as part of `inputAmount`, whereas the pool's `SwapMath.computeSwapStep` requires the rounded-up gross amount.
4. Execute the returned input amount against the pool. The pool consumes one less unit of effective input than the quoted price movement and returns less than the reported `outputAmount`, causing an exact quoted minimum to revert or leaving the minted position underfunded.

---

<a id="f9"></a>

### 9. [MEDIUM] Same-pool planning has an attacker-controlled unbounded tick-crossing loop

- **Location:** `math/LiquidityCalculator.sol:650-651 and _traverseTicks at lines 857-945`
- **Found by:** adversarial#1, adversarial#2, edge_case_boundary#1
- **Judge's note:** 3 pass(es): adversarial#1, adversarial#2, edge_case_boundary#1. Condition: A permissionless pool participant can initialize many successive ticks and a state-changing vault, hook, or automator invokes calculateSamePool over that span. _traverseTicks has no crossing or total-work bound and performs bitmap searches and pool-manager reads for each tick. A pool with sufficiently many initialized ticks can make the dependent state-changing operation exceed its gas limit and revert.

**Description**

calculateSamePool calls _traverseTicks without any maximum crossing count or total-work bound. _traverseTicks repeatedly searches for and crosses initialized ticks until the simulated balance direction reverses. Unlike the external-route planner, which enforces MAX_ROUTE_QUOTE_CROSSINGS, the same-pool planner can process an arbitrarily large number of initialized ticks and performs external getTickLiquidity calls for every crossing.

**Impact**

An attacker can populate a permissionless V4 pool with many dust positions at successive initialized ticks while maintaining nonzero active liquidity. A sufficiently large one-sided calculation then traverses those ticks and can exhaust the transaction gas limit. Any synchronous deposit, rebalance, leverage, or automation flow that relies on calculateSamePool can be made to revert, preventing users from executing the affected operation.

**Vulnerable code** (read from your files)

`math/LiquidityCalculator.sol` lines 648-653

```solidity
  648              revert Invalid_Fee();
  649          }
  650          // Simulate optimal swap by crossing ticks until direction reverses
  651          _traverseTicks(TraverseTicksParams({pool: pool, state: state, sqrtPrice: sqrtPrice, swapDir0to1: swapDir0to1}));
  652          // Load final state after crossing ticks
  653          uint128 lastLiquidity;
```

`math/LiquidityCalculator.sol` lines 855-914

```solidity
  855      /// @dev Simulates crossing initialized ticks until swap direction reverses or price target reached
  856      /// @param params Parameters including pool, state, current price, and swap direction
  857      function _traverseTicks(TraverseTicksParams memory params) private view {
  858          int24 nextTick;
  859          int16 wordPosition = type(int16).min;
  860          uint256 tickBitmap;
  861          do {
  862              // Find next initialized tick
  863              NextInitializedTickResult memory result = _locateNextTick(
  864                  NextInitializedTickParams({
  865                      pool: params.pool,
  866                      tickValue: params.state.tickValue,
  867                      tickSpacing: params.state.tickSpacing,
  868                      swapDir0to1: params.swapDir0to1,
  869                      wordPosition: wordPosition,
  870                      tickBitmap: tickBitmap
  871                  })
  872              );
  873              nextTick = result.nextTick;
  874              wordPosition = result.wordPosition;
  875              tickBitmap = result.tickBitmap;
  876  
  877              if (nextTick < TickMath.MIN_TICK) {
  878                  nextTick = TickMath.MIN_TICK;
  879              } else if (nextTick > TickMath.MAX_TICK) {
  880                  nextTick = TickMath.MAX_TICK;
  881              }
  882  
  883              uint160 sqrtPriceNext = TickMath.getSqrtPriceAtTick(nextTick);
  884              uint256 amount0Target;
  885              uint256 amount1Target;
  886              unchecked {
  887                  if (!params.swapDir0to1) {
  888                      // Swapping token1 -> token0
  889                      uint256 inputAmount;
  890                      uint256 feeAmt;
  891                      (params.sqrtPrice, inputAmount, amount0Target, feeAmt) = SwapMath.computeSwapStep(
  892                          uint160(params.state.sqrtPrice),
  893                          sqrtPriceNext,
  894                          params.state.liquidity,
  895                          -int256(params.state.amount1Target),
  896                          uint24(params.state.feeRate)
  897                      );
  898                      amount1Target = inputAmount + feeAmt; // Total amount consumed
  899                      amount0Target = params.state.amount0Target + amount0Target;
  900                      amount1Target = params.state.amount1Target - amount1Target;
  901                  } else {
  902                      // Swapping token0 -> token1
  903                      uint256 inputAmount;
  904                      uint256 feeAmt;
  905                      (params.sqrtPrice, inputAmount, amount1Target, feeAmt) = SwapMath.computeSwapStep(
  906                          uint160(params.state.sqrtPrice),
  907                          sqrtPriceNext,
  908                          params.state.liquidity,
  909                          -int256(params.state.amount0Target),
  910                          uint24(params.state.feeRate)
  911                      );
  912                      amount0Target = inputAmount + feeAmt; // Total amount consumed
  913                      amount0Target = params.state.amount0Target - amount0Target;
  914                      amount1Target = params.state.amount1Target + amount1Target;
       ...
```

**Exploit steps**

1. In a pool used by an integrating caller, create many initialized ticks in the intended swap direction by adding small-liquidity positions with successive boundaries.
2. Maintain enough base liquidity that the simulated route continues crossing the initialized ticks rather than stopping immediately at zero liquidity.
3. Submit or cause an integration call to calculateSamePool with a sufficiently large surplus amount and a range whose balancing point lies beyond the attacker-created tick ladder.
4. _traverseTicks enters its do-while loop and processes every initialized tick without a crossing limit until the caller runs out of gas, reverting the surrounding state-changing operation.

---

<a id="f10"></a>

### 10. [MEDIUM] One-unit in-range surpluses are always treated as zero swap

- **Location:** `math/LiquidityCalculator.sol:527-555 (_solveRouteInputInRange) and 406-445 (_solveInputOnQuote)`
- **Found by:** edge_case_boundary#1
- **Judge's note:** 1 pass(es): edge_case_boundary#1. Condition: The surplus-side amount is exactly one raw unit and swapping it would produce at least one unit of the deficient token. Both bisection solvers return the lower bracket and skip iteration when the high bound is one, so a one-unit surplus is always planned as no swap. This can strand an economically meaningful unit for zero-decimal or otherwise coarse tokens.

**Description**

Both in-range bisection solvers return the lower bracket. When the surplus-side input is exactly one raw unit, `hi == 1`, so `_solveRouteInputInRange` fails its `hi - lo > 1` loop condition and returns `0`; `_solveInputOnQuote` likewise has `tolerance == 1`, skips its loop, and returns `0`. This occurs even when swapping that one unit would produce at least one unit of the deficient token.

**Impact**

A valid in-range deposit containing a one-unit surplus is planned as a no-op. For zero-decimal tokens, that single raw unit can be an economically significant whole token; the resulting liquidity deposit can mint no or materially less liquidity and leave the user's surplus asset stranded or cause the downstream mint/rebalance operation to revert.

**Vulnerable code** (read from your files)

`math/LiquidityCalculator.sol` lines 404-447

```solidity
  404      /// @param positionSqrtPrice Price fixing the range's ratio; zero to use the quote's ending
  405      ///        price (same-pool swap), nonzero for a route into another pool (position price fixed)
  406      function _solveInputOnQuote( //@audit
  407          RouteState memory route,
  408          uint256 amount0,
  409          uint256 amount1,
  410          uint160 positionSqrtPrice,
  411          uint160 sqrtLower,
  412          uint160 sqrtUpper
  413      ) private view returns (uint256 inputAmount) {
  414          bool zeroForOne = route.zeroForOne;
  415          uint256 low;
  416          uint256 high = zeroForOne ? amount0 : amount1;
  417          uint256 tolerance = (high >> ROUTE_SOLVE_PRECISION_SHIFT) + 1;
  418          // whether `high` was last lowered by a step-bound truncation rather than by the balance
  419          // flipping (or the pool's price bound)
  420          bool highTruncated;
  421          while (high - low > tolerance) {
  422              uint256 mid = low + (high - low) / 2;
  423              (uint256 out, uint160 price, uint256 unspent, bool truncated) = _quoteThroughTicksState(route, mid);
  424              if (unspent != 0) {
  425                  high = mid;
  426                  highTruncated = truncated;
  427                  continue;
  428              }
  429              bool stillExcess0 = _shouldSwap0to1(
  430                  zeroForOne ? amount0 - mid : amount0 + out,
  431                  zeroForOne ? amount1 + out : amount1 - mid,
  432                  positionSqrtPrice == 0 ? price : positionSqrtPrice,
  433                  sqrtLower,
  434                  sqrtUpper
  435              );
  436              if (stillExcess0 == zeroForOne) {
  437                  low = mid;
  438              } else {
  439                  high = mid;
  440                  highTruncated = false;
  441              }
  442          }
  443          if (highTruncated) revert Quote_Truncated();
  444          inputAmount = low;
  445      }
  446  
  447      /// @dev The constant-liquidity plan shared by both calculateSimple variants (validation of the
```

`math/LiquidityCalculator.sol` lines 525-557

```solidity
  525      ///      prices near MIN_TICK (sqrt prices ~2^32) and the planner reverted on the division
  526      ///      (external audit V4LE-145).
  527      function _solveRouteInputInRange(
  528          RouteQuote memory route,
  529          uint160 positionSqrtPrice,
  530          uint160 sqrtLower,
  531          uint160 sqrtUpper,
  532          uint256 amount0,
  533          uint256 amount1,
  534          bool swapDir0to1
  535      ) private pure returns (uint256 inputAmount) {
  536          uint256 lo;
  537          uint256 hi = swapDir0to1 ? amount0 : amount1;
  538          while (hi - lo > 1 && hi - lo > (hi >> ROUTE_SOLVE_PRECISION_SHIFT)) {
  539              uint256 mid = (lo + hi) / 2;
  540              uint256 out = _routeOutput(route, swapDir0to1, mid);
  541              bool stillExcess0 = _shouldSwap0to1(
  542                  swapDir0to1 ? amount0 - mid : amount0 + out,
  543                  swapDir0to1 ? amount1 + out : amount1 - mid,
  544                  positionSqrtPrice,
  545                  sqrtLower,
  546                  sqrtUpper
  547              );
  548              if (stillExcess0 == swapDir0to1) {
  549                  lo = mid;
  550              } else {
  551                  hi = mid;
  552              }
  553          }
  554          inputAmount = lo;
  555      }
  556  
  557      /// @notice Calculate optimal swap amount for double-sided liquidity deposit
```

**Exploit steps**

1. Select a valid in-range position and a route with zero or low fees and sufficient liquidity such that one unit of token0 produces at least one unit of token1.
2. Call either `calculateSimple` with `amount0 = 1, amount1 = 0` or the corresponding same-pool planner with the same one-unit surplus.
3. The direction check selects token0-to-token1, but the solver's high bracket is `1`; its loop does not execute and it returns `inputAmount = 0` and `outputAmount = 0`.
4. Execute the returned plan; no balancing swap occurs even though a one-unit swap was feasible, leaving the deposit one-sided or causing the subsequent in-range liquidity mint to fail.

---

<a id="f11"></a>

### 11. [LOW] Liquidity-removal minimums do not account for fee-on-transfer deductions

- **Location:** `Swapper.sol:_decreaseLiquidity (lines 230-248)`
- **Found by:** external_calls#1
- **Judge's note:** 1 pass(es): external_calls#1. Condition: A fee-on-transfer token is used as a position currency. PositionManager minimums can be checked against gross removal amounts before TAKE_PAIR, while the transfer to the Swapper may deliver less. The returned net balance delta can therefore fall below the requested minimum; this depends on exotic token transfer behavior.

**Description**

The supplied minima are encoded into the PositionManager's DECREASE_LIQUIDITY action, while the subsequent TAKE_PAIR transfers the withdrawn tokens to address(this). The code then reports the balance difference after that transfer. For a fee-on-transfer token, the PositionManager can validate the gross liquidity-withdrawal amount against amount0Min/amount1Min, while the token transfer to this contract deducts a fee. There is no post-TAKE_PAIR check that the net balance increase still satisfies the requested minimum.

**Impact**

A caller can receive less than the requested minimum amount even though the removal succeeds. The transfer-tax recipient, potentially controlled by the token issuer, captures the difference; downstream accounting also treats the reduced net amount as the removal result.

**Vulnerable code** (read from your files)

`swap/Swapper.sol` lines 207-250

```solidity
  207      function _decreaseLiquidity( //@audit-ok
  208          uint256 tokenId,
  209          uint128 liquidityRemove,
  210          uint256 amount0Min,
  211          uint256 amount1Min,
  212          uint256 deadline,
  213          bytes memory decreaseLiquidityHookData
  214      ) internal returns (uint256 amount0, uint256 amount1) {
  215          // Get position info to determine currencies for TAKE_PAIR
  216          (PoolKey memory poolKey,) = positionManager.getPoolAndPositionInfo(tokenId);
  217  
  218          // Cache currencies to save gas
  219          Currency currency0 = poolKey.currency0;
  220          Currency currency1 = poolKey.currency1;
  221  
  222          // check balance before decreasing liquidity
  223          amount0 = currency0.balanceOfSelf();
  224          amount1 = currency1.balanceOfSelf();
  225  
  226          // fee-first removal: INCREASE(0) settles the hook's protocol fee, then DECREASE and TAKE_PAIR
  227          // @custom:accepted-risk AUDIT-ACCEPTED-SLIPPAGE-U128
  228          // Uniswap v4 encodes amount minima as uint128. Callers/operators are trusted
  229          // to pass uint128-sized slippage minima; larger values intentionally narrow.
  230          positionManager.modifyLiquidities(
  231              FeeFirstRemovalLib.encodeDecrease(
  232                  tokenId,
  233                  liquidityRemove,
  234                  // forge-lint: disable-next-line(unsafe-typecast)
  235                  uint128(amount0Min),
  236                  // forge-lint: disable-next-line(unsafe-typecast)
  237                  uint128(amount1Min),
  238                  decreaseLiquidityHookData,
  239                  currency0,
  240                  currency1,
  241                  address(this)
  242              ),
  243              deadline
  244          );
  245  
  246          // calculate delta
  247          amount0 = currency0.balanceOfSelf() - amount0;
  248          amount1 = currency1.balanceOfSelf() - amount1;
  249      }
  250
```

**Exploit steps**

1. Use a fee-on-transfer ERC20 as one of the position currencies and create a position containing that token.
2. Call a derived contract operation that invokes _decreaseLiquidity with amount0Min or amount1Min equal to the expected gross withdrawal.
3. The DECREASE_LIQUIDITY action passes its gross output minimum, then TAKE_PAIR transfers the token to the Swapper contract.
4. The token deducts its transfer fee during TAKE_PAIR, so the Swapper's post-operation balance increase is below the requested minimum even though the PositionManager call does not revert.

---

<a id="f12"></a>

### 12. [LOW] Balance-delta accounting is unsafe for rebasing tokens

- **Location:** `Swapper.sol:_routerSwap (lines 83-84 and 129-130), Swapper.sol:_decreaseLiquidity (lines 222-248)`
- **Found by:** external_calls#1, external_calls#2
- **Judge's note:** 2 pass(es): external_calls#1, external_calls#2. Condition: A rebasing, callback-mutating, or otherwise non-standard token changes balances during the router or removal external call. The router and removal helpers treat balance differences as if the intended transfer were the only balance change. Rebases or transfer-side effects can fabricate output or proceeds, inflate deltas, or make checked subtractions revert; this requires non-standard token behavior.

**Description**

Both helpers assume that the difference between pre-call and post-call token balances is exclusively caused by the intended transfer. _routerSwap computes amountOutDelta as balanceOutAfter - balanceOutBefore and amountInDelta as balanceInBefore - balanceInAfter; _decreaseLiquidity uses the same pattern for removal proceeds. A rebasing token can change the contract's balance during the external router, WETH, hook, or PositionManager call. A positive rebase of an output token is counted as swap output or liquidity proceeds, while a negative rebase can cause the subtraction to underflow and revert.

**Impact**

If a derived contract credits, deposits, mints shares, or sizes liquidity using these returned amounts, an attacker-controlled or callback-triggered positive rebase can cause it to over-credit value that was not received from the swap or withdrawal. Negative rebases can permanently make swaps or withdrawals involving the token revert until the token balance changes again.

**Vulnerable code** (read from your files)

`swap/Swapper.sol` lines 78-137

```solidity
   78      function _routerSwap(RouterSwapParams memory params) //@audit-ok
   79          internal
   80          returns (uint256 amountInDelta, uint256 amountOutDelta)
   81      {
   82          if (params.amountIn > 0) {
   83              uint256 balanceInBefore = params.tokenIn.balanceOfSelf();
   84              uint256 balanceOutBefore = params.tokenOut.balanceOfSelf();
   85  
   86              // Check for direct WETH/ETH swaps
   87              bool isDirectWethSwap = NativeAssetLib.isDirectWrappedNativeSwap(weth, params.tokenIn, params.tokenOut);
   88              if (isDirectWethSwap) {
   89                  NativeAssetLib.handleDirectWrappedNativeSwap(weth, params.tokenIn, params.tokenOut, params.amountIn);
   90              } else if (params.swapData.length > 0) {
   91                  // Check if this is Universal Router data by looking at first 32 bytes
   92                  bool isUniversalRouter;
   93                  bytes memory swapData = params.swapData;
   94                  address uniRouter = universalRouter;
   95                  assembly {
   96                      let firstWord := mload(add(swapData, 32))
   97                      isUniversalRouter := eq(firstWord, uniRouter)
   98                  }
   99  
  100                  if (isUniversalRouter) {
  101                      // Handle Universal Router case
  102                      (, bytes memory routerData) = abi.decode(params.swapData, (address, bytes));
  103                      UniversalRouterData memory data = abi.decode(routerData, (UniversalRouterData));
  104                      if (!params.tokenIn.isAddressZero()) {
  105                          params.tokenIn.transfer(universalRouter, params.amountIn);
  106                      }
  107                      IUniversalRouter(universalRouter)
  108                      .execute{value: params.tokenIn.isAddressZero() ? params.amountIn : 0}(
  109                          data.commands, data.inputs, data.deadline
  110                      );
  111                  } else {
  112                      if (!params.tokenIn.isAddressZero()) {
  113                          IERC20 tokenIn = IERC20(Currency.unwrap(params.tokenIn));
  114                          SafeERC20.forceApprove(tokenIn, zeroxAllowanceHolder, params.amountIn);
  115                          (bool success,) = zeroxAllowanceHolder.call(params.swapData);
  116                          if (!success) {
  117                              revert SwapFailed();
  118                          }
  119                          SafeERC20.forceApprove(tokenIn, zeroxAllowanceHolder, 0);
  120                      } else {
  121                          (bool success,) = zeroxAllowanceHolder.call{value: params.amountIn}(params.swapData);
  122                          if (!success) {
  123                              revert SwapFailed();
  124                          }
  125                      }
  126                  }
  127              }
  128  
  129              amountInDelta = balanceInBefore - params.tokenIn.balanceOfSelf();
  130              amountOutDelta = params.tokenOut.balanceOfSelf() - balanceOutBefore;
  131  
  132              if (amountOutDelta < params.amountOutMin) {
  133                  revert SlippageError();
  134              }
  135  
  136              emit Swap(Currency.unwrap(params.tokenIn), Currency.unwrap(params.tokenOut), amountInDelta, amountOutDelta);
  137          }
       ...
```

`swap/Swapper.sol` lines 207-250

```solidity
  207      function _decreaseLiquidity( //@audit-ok
  208          uint256 tokenId,
  209          uint128 liquidityRemove,
  210          uint256 amount0Min,
  211          uint256 amount1Min,
  212          uint256 deadline,
  213          bytes memory decreaseLiquidityHookData
  214      ) internal returns (uint256 amount0, uint256 amount1) {
  215          // Get position info to determine currencies for TAKE_PAIR
  216          (PoolKey memory poolKey,) = positionManager.getPoolAndPositionInfo(tokenId);
  217  
  218          // Cache currencies to save gas
  219          Currency currency0 = poolKey.currency0;
  220          Currency currency1 = poolKey.currency1;
  221  
  222          // check balance before decreasing liquidity
  223          amount0 = currency0.balanceOfSelf();
  224          amount1 = currency1.balanceOfSelf();
  225  
  226          // fee-first removal: INCREASE(0) settles the hook's protocol fee, then DECREASE and TAKE_PAIR
  227          // @custom:accepted-risk AUDIT-ACCEPTED-SLIPPAGE-U128
  228          // Uniswap v4 encodes amount minima as uint128. Callers/operators are trusted
  229          // to pass uint128-sized slippage minima; larger values intentionally narrow.
  230          positionManager.modifyLiquidities(
  231              FeeFirstRemovalLib.encodeDecrease(
  232                  tokenId,
  233                  liquidityRemove,
  234                  // forge-lint: disable-next-line(unsafe-typecast)
  235                  uint128(amount0Min),
  236                  // forge-lint: disable-next-line(unsafe-typecast)
  237                  uint128(amount1Min),
  238                  decreaseLiquidityHookData,
  239                  currency0,
  240                  currency1,
  241                  address(this)
  242              ),
  243              deadline
  244          );
  245  
  246          // calculate delta
  247          amount0 = currency0.balanceOfSelf() - amount0;
  248          amount1 = currency1.balanceOfSelf() - amount1;
  249      }
  250
```

**Exploit steps**

1. Provide an accepted rebasing token as tokenOut, or as a position currency, and ensure the Swapper already holds a balance of that token.
2. Invoke a derived swap or liquidity-removal operation; the helper records the pre-call balances.
3. During the external call, trigger a positive rebase affecting the Swapper, either through the token's transfer behavior or another callable token operation.
4. The helper subtracts the old balance from the rebased balance and reports the rebase increase as amountOutDelta or removal proceeds; downstream logic can then credit or mint against the inflated amount.
5. Alternatively, trigger a negative rebase of tokenIn between the snapshots; the balance-after value becomes smaller than the balance-before value and the subtraction at _routerSwap line 129 or _decreaseLiquidity line 247 reverts.

---

<a id="f13"></a>

### 13. [LOW] Large swap amounts are truncated or overflow when cast to int256

- **Location:** `math/LiquidityCalculator.sol:374-377 and 891-915`
- **Found by:** edge_case_boundary#1, edge_case_boundary#2
- **Judge's note:** 2 pass(es): edge_case_boundary#1, edge_case_boundary#2. Condition: The quoted input or traversal target exceeds type(int256).max. Casting such uint256 values to int256 and negating them truncates values such as uint256.max to an effective input of one, while the minimum signed value can revert or wrap. The calculator can therefore return a severely undersized quote or fail for extreme-sized inputs.

**Description**

The tick-walking paths convert caller-supplied uint256 amounts to int256 and negate them: `-int256(remaining)` and `-int256(params.state.amount0Target/amount1Target)`. Values above `type(int256).max` do not represent the original amount. For example, `type(uint256).max` converts to `-1` and negates to `1`, while `2**255` can overflow during negation. The resulting quote therefore prices only a tiny amount or reverts instead of processing the supplied amount.

**Impact**

A caller holding a token balance above the signed-integer limit can receive a materially undersized or reverting liquidity-balancing plan. If a consuming contract trusts the returned plan, it can execute an unbalanced swap or be unable to process the deposit.

**Vulnerable code** (read from your files)

`math/LiquidityCalculator.sol` lines 372-379

```solidity
  372              TickStep memory next = route.ladder[steps];
  373  
  374              (uint160 sqrtPriceAfter, uint256 stepIn, uint256 stepOut, uint256 stepFee) =
  375                  SwapMath.computeSwapStep(sqrtPrice, next.sqrtPrice, liquidity, -int256(remaining), route.feeRate);
  376              amountOut += stepOut;
  377              remaining -= stepIn + stepFee;
  378              sqrtPrice = sqrtPriceAfter;
  379              // the input ran out inside this tick range, or the pool's price bound was reached
```

`math/LiquidityCalculator.sol` lines 889-917

```solidity
  889                      uint256 inputAmount;
  890                      uint256 feeAmt;
  891                      (params.sqrtPrice, inputAmount, amount0Target, feeAmt) = SwapMath.computeSwapStep(
  892                          uint160(params.state.sqrtPrice),
  893                          sqrtPriceNext,
  894                          params.state.liquidity,
  895                          -int256(params.state.amount1Target),
  896                          uint24(params.state.feeRate)
  897                      );
  898                      amount1Target = inputAmount + feeAmt; // Total amount consumed
  899                      amount0Target = params.state.amount0Target + amount0Target;
  900                      amount1Target = params.state.amount1Target - amount1Target;
  901                  } else {
  902                      // Swapping token0 -> token1
  903                      uint256 inputAmount;
  904                      uint256 feeAmt;
  905                      (params.sqrtPrice, inputAmount, amount1Target, feeAmt) = SwapMath.computeSwapStep(
  906                          uint160(params.state.sqrtPrice),
  907                          sqrtPriceNext,
  908                          params.state.liquidity,
  909                          -int256(params.state.amount0Target),
  910                          uint24(params.state.feeRate)
  911                      );
  912                      amount0Target = inputAmount + feeAmt; // Total amount consumed
  913                      amount0Target = params.state.amount0Target - amount0Target;
  914                      amount1Target = params.state.amount1Target + amount1Target;
  915                  }
  916              }
  917              // Stop if we didn't reach the next tick or if direction reversed
```

**Exploit steps**

1. Use a valid V4 pool and position range with a nonzero active liquidity value.
2. Call the live-route `calculateSimple` with the position below or above its range so the full surplus amount is selected as `inputAmount`, and supply an amount greater than `type(int256).max`.
3. The quote reaches `_quoteThroughTicksState`, where `-int256(remaining)` truncates the amount or overflows.
4. Observe that the calculator returns a quote for only a small portion of the requested amount or reverts instead of producing a quote for the full input.

---

<a id="f14"></a>

### 14. [LOW] Token1-to-token0 quote overflows before applying the price ceiling

- **Location:** `math/LiquidityCalculator.sol:509-513`
- **Found by:** edge_case_boundary#2
- **Judge's note:** 1 pass(es): edge_case_boundary#2. Condition: A token1-to-token0 quote has a sufficiently large input and low liquidity that the computed next price plus the current price overflows uint256. The constant-liquidity path performs the addition before checking the maximum sqrt-price ceiling, so checked arithmetic reverts instead of returning a capped quote. This is limited to extreme-sized inputs and shallow liquidity.

**Description**

The token1-to-token0 constant-liquidity path computes `uint256 nextRaw = uint256(route.sqrtPrice) + FullMath.mulDiv(amountInNet, FixedPoint96.Q96, route.liquidity);` and only then checks whether `nextRaw >= TickMath.MAX_SQRT_PRICE`. With a sufficiently large valid input, the addition itself overflows before the intended ceiling clamp is reached.

**Impact**

Valid maximum-sized token1 inputs can make the public calculator revert instead of returning a capped quote. This can block a deposit or automated liquidity operation whenever a large surplus amount is passed to the planner.

**Vulnerable code** (read from your files)

`math/LiquidityCalculator.sol` lines 507-515

```solidity
  507              outputAmount = SqrtPriceMath.getAmount1Delta(nextSqrtPrice, route.sqrtPrice, route.liquidity, false);
  508          } else {
  509              // getNextSqrtPriceFromInput's uint160 cast reverts past the price ceiling; the real
  510              // swap stops there instead, so cap the price the same way.
  511              uint256 nextRaw = uint256(route.sqrtPrice) + FullMath.mulDiv(amountInNet, FixedPoint96.Q96, route.liquidity);
  512              nextSqrtPrice = nextRaw >= TickMath.MAX_SQRT_PRICE ? TickMath.MAX_SQRT_PRICE - 1 : uint160(nextRaw);
  513              outputAmount = SqrtPriceMath.getAmount0Delta(route.sqrtPrice, nextSqrtPrice, route.liquidity, false);
  514          }
  515          outputAmount = FullMath.mulDiv(outputAmount, route.outputMultiplier, MAX_FEE_PIPS);
```

**Exploit steps**

1. Call the pure `calculateSimple` overload with a nonzero route price, `swapLiquidity = 2**96`, `feeRate = 0`, and `outputFeePips = 0`.
2. Set the position price below `sqrtLower` and provide `amount1 = type(uint256).max`, `amount0 = 0`, so the planner selects the token1-to-token0 out-of-range branch and attempts to quote the full amount.
3. The expression `FullMath.mulDiv(amountInNet, Q96, swapLiquidity)` evaluates to approximately `type(uint256).max`.
4. Adding `route.sqrtPrice` to that result overflows before the `nextRaw >= MAX_SQRT_PRICE` check executes, causing the calculation to revert.

---

<a id="f15"></a>

### 15. [LOW] Proportional liquidity removal uses an overflowing multiply instead of mulDiv

- **Location:** `planning/AutoLeverageLib.sol:141-145`
- **Found by:** edge_case_boundary#2
- **Judge's note:** 1 pass(es): edge_case_boundary#2. Condition: The product currentLiquidity * removeValue exceeds uint256.max, or removeValue exceeds totalValue in a way that makes the narrowing cast relevant. liquidityToRemove multiplies before dividing and narrows to uint128 before its cap check. Large otherwise-valid value parameters can therefore revert or produce an incorrect removal amount, though the condition requires unusually large scaling.

**Description**

`liquidityToRemove` calculates `uint128(uint256(currentLiquidity) * removeValue / totalValue)`. The multiplication occurs before division in uint256 arithmetic, so it can overflow even when `removeValue <= totalValue` and the final proportional result would fit in uint128. The subsequent cap check is also performed after the narrowing cast, so values exceeding uint128 can be truncated before being compared.

**Impact**

A leverage or deleverage operation using large but valid value parameters can revert during liquidity sizing, denying the operation. If the proportional result exceeds uint128, the post-cast cap check can also return an incorrect, under-sized liquidity amount.

**Vulnerable code** (read from your files)

`planning/AutoLeverageLib.sol` lines 139-147

```solidity
  139          }
  140  
  141          // forge-lint: disable-next-line(unsafe-typecast)
  142          liquidity = uint128(uint256(currentLiquidity) * removeValue / totalValue);
  143          if (liquidity > currentLiquidity) {
  144              liquidity = currentLiquidity;
  145          }
  146      }
  147  }
```

**Exploit steps**

1. Invoke a consuming leverage component with `currentLiquidity = type(uint128).max`, `removeValue = 2**255`, and `totalValue = type(uint256).max`.
2. These values satisfy `removeValue <= totalValue`, but `uint256(currentLiquidity) * removeValue` exceeds uint256.
3. The multiplication at line 142 overflows and the sizing call reverts before calculating the valid proportional result.
4. For an oversized final quotient, observe that the uint128 cast truncates it before line 143, preventing the cap from reliably limiting the result to `currentLiquidity`.

---

## Rejected by the judge

Kept for the record: check these if you disagree.

- **Same-pool planner crosses beyond the requested range before solving** (`math/LiquidityCalculator.sol:857-945 and 679-747`): The traversal mutates a copied TraverseTicksParams state, so the caller never observes a post-crossing price outside the range. The caller's original in-range or out-of-range price therefore follows the corresponding branch, making the claimed crossed-state underflow path unreachable.
