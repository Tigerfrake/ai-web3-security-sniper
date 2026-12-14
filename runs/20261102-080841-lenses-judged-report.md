# Audit report: automators

_2026-11-02 · pipeline `lenses-judged` · model `openai/gpt-5.6-luna`_

> These findings and proofs of concept were written by a model. Nothing in this report has been compiled, run or reviewed by a person. Confirm every finding against the code before relying on it, and run every PoC before trusting it.

**Scope:** `/home/tigefrake/Documents/Web3/Contests/Cantina/v4lend/src/automators`
**Findings:** 16 (1 high, 9 medium, 6 low)

## Summary

| # | Severity | Title | Location | PoC |
|---|---|---|---|---|
| 1 | high | [AutoLend deposits are vulnerable to ERC4626 share-price inflation attacks](#f1) | `AutoLend.sol:203-213` | - |
| 2 | medium | [Leverage-up can leave borrowed assets outside the collateral position](#f2) | `AutoLeverage.sol:_leverageUp (lines 223-286) and AutoLeverage.sol:_exe` | - |
| 3 | medium | [Leverage-down credits fee balances toward repayment without requiring them to be repaid](#f3) | `AutoLeverage.sol:_leverageDown (lines 300-366)` | - |
| 4 | medium | [AutoLend shares become unrecoverable after the NFT leaves its original owner](#f4) | `AutoLend.sol:216-219, AutoLend.sol:248 and AutoLend.sol:368-377` | - |
| 5 | medium | [Exact-input swap delta signs are inverted](#f5) | `AuctionArbExecutor.sol:_amountsForExactInput (lines 138-147)` | - |
| 6 | medium | [Full AutoLend withdrawal can leave stale active configuration](#f6) | `AutoLend.sol:withdraw (lines 328-343)` | - |
| 7 | medium | [AutoExit cannot repay debt for native-ETH pools using a WETH vault](#f7) | `AutoExit.sol:178-188` | - |
| 8 | medium | [AutoRange calculates mint liquidity from a stale pool price](#f8) | `AutoRange.sol:142-213 and AutoRange.sol:287-317` | - |
| 9 | medium | [AutoCollect executes positions without an owner configuration](#f9) | `AutoCollect.sol:106-117` | - |
| 10 | medium | [AutoLeverage validates direction against a pre-collection leverage ratio](#f10) | `AutoLeverage.sol:137-154 and AutoLeverage.sol:168-195` | - |
| 11 | low | [Rebasing ERC4626 shares can permanently lock AutoLend positions](#f11) | `AutoLend.sol:382-418 and AutoLend.sol:262-335` | - |
| 12 | low | [Protocol fee recipient can redirect fees to the automator or brick native executions](#f12) | `Automator.sol:67-72, Automator.sol:105-126, Automator.sol:146-155` | - |
| 13 | low | [Unbounded int24 tick-zone arithmetic causes valid AutoLend configurations to revert](#f13) | `AutoLend.sol:472-500` | - |
| 14 | low | [AuctionArbExecutor accepts a zero pool manager and is permanently unusable](#f14) | `AuctionArbExecutor.sol:58-60` | - |
| 15 | low | [AutoLend withdrawal re-enters using a stale price and tick](#f15) | `AutoLend.sol:254-272 and AutoLend.sol:291-321` | - |
| 16 | low | [Token-1 AutoLend withdrawal rejects the exact upper-zone boundary](#f16) | `AutoLend.sol:484-500` | - |

## Findings

<a id="f1"></a>

### 1. [HIGH] AutoLend deposits are vulnerable to ERC4626 share-price inflation attacks

- **Location:** `AutoLend.sol:203-213`
- **Found by:** external_calls#1, adversarial#1, adversarial#2
- **Judge's note:** 3 pass(es): external_calls#1, adversarial#1, adversarial#2. Condition: The configured ERC4626 vault is susceptible to donation-based share-price inflation and lacks effective virtual-share or equivalent protection. AutoLend deposits without a minimum-share or preview check, allowing a permissionless donor to inflate the exchange rate and make a user's deposit receive severely undervalued shares or zero shares. The latter case also provides a repeatable deposit-griefing path.

**Description**

The contract deposits the entire idle balance into the configured ERC4626 vault with `lendVault.deposit(idleAmount, address(this))` but supplies no minimum-share constraint and only checks that the returned share amount is nonzero. A permissionless vault attacker can seed shares and donate assets to inflate the vault exchange rate before the operator's deposit. The position then receives a nonzero but severely under-valued share balance, while the attacker-owned shares capture part of the victim's deposit.

**Impact**

A front-runner can extract a substantial portion of the idle liquidity removed from a user's position. The loss is recorded as the user's lending principal and is realized when the position is withdrawn or force-exited.

**Vulnerable code** (read from your files)

`AutoLend.sol` lines 201-215

```solidity
  201          IERC4626 lendVault = _resolveAutoLendVault(idleToken);
  202  
  203          // Deposit into ERC4626 vault (wrap native ETH to WETH first if needed)
  204          address depositTokenAddr = idleTokenAddr;
  205          if (idleToken.isAddressZero()) {
  206              weth.deposit{value: idleAmount}();
  207              depositTokenAddr = address(weth);
  208          }
  209          SafeERC20.forceApprove(IERC20(depositTokenAddr), address(lendVault), idleAmount);
  210          uint256 shares = lendVault.deposit(idleAmount, address(this));
  211          SafeERC20.forceApprove(IERC20(depositTokenAddr), address(lendVault), 0);
  212          if (shares == 0) {
  213              revert InvalidConfig();
  214          }
  215
```

**Exploit steps**

1. Ensure the configured ERC4626 vault is empty or otherwise susceptible to share-price inflation and that a user's configured position is ready for `deposit`.
2. Calculate the position's expected `idleAmount` from its liquidity and current pool state.
3. Front-run the operator's `AutoLend.deposit` transaction by depositing a small amount into the vault to obtain shares, then donating a calibrated amount of the vault asset directly to the vault so that the victim's deposit will mint only one or another very small nonzero number of shares.
4. Allow the operator's `deposit` call to remove the user's liquidity and execute `lendVault.deposit(idleAmount, address(this))`; the only protection is `shares == 0`, so the transaction succeeds when the victim receives a small nonzero share amount.
5. Redeem the attacker's pre-existing shares from the vault. The redemption includes a material fraction of the victim's deposited assets, leaving the user's recorded shares worth substantially less than the removed liquidity.

---

<a id="f2"></a>

### 2. [MEDIUM] Leverage-up can leave borrowed assets outside the collateral position

- **Location:** `AutoLeverage.sol:_leverageUp (lines 223-286) and AutoLeverage.sol:_execute (lines 197-212)`
- **Found by:** accounting#1
- **Judge's note:** 1 pass(es): accounting#1. Condition: The vault asset is not one of the pool currencies, borrowed funds are not swapped into collateral, and the tolerance check still accepts the resulting ratio. Leverage-up borrows the full target amount but does not require the operator-provided swaps to consume it. For a third-token lend asset, the unconverted balance is swept to the position owner while the vault debt remains increased.

**Description**

The function borrows the full `borrowAmount`, but never requires the operator-provided `amountIn0` and `amountIn1` to consume that borrow or otherwise accounts for the unused lend-token balance. The swap inputs are entirely operator-controlled, and any leftover lend-token balance is swept to the position owner at `_execute` lines 199-202. The only final check is `landsWithinTolerance`, which validates the debt/collateral ratio but does not require the borrowed assets to have been converted into collateral or repaid.

**Impact**

A leverage-up execution can increase the vault debt by the full borrow amount while adding little or no collateral. The unused borrowed assets are transferred to the position owner, leaving the vault with an undercollateralized loan and potentially causing losses when the position is liquidated. This is reachable whenever the configured tolerance accepts the resulting ratio and the increase-liquidity call can complete using fees or a small swap.

**Vulnerable code** (read from your files)

`AutoLeverage.sol` lines 216-275

```solidity
  216      function _leverageUp( //@audit-ok
  217          ExecuteParams calldata params,
  218          IVault vault,
  219          PositionConfig memory config,
  220          ExecuteContext memory ctx,
  221          ExecuteState memory state
  222      ) internal {
  223          uint256 amount0;
  224          uint256 amount1;
  225  
  226          {
  227              uint256 borrowAmount = AutoLeverageLib.borrowAmountToTarget(
  228                  ctx.currentDebt, ctx.fullValue, ctx.collateralValue, config.targetLeverageBps
  229              );
  230              if (borrowAmount == 0) revert NotReady();
  231  
  232              // Borrow from vault
  233              vault.borrow(params.tokenId, borrowAmount);
  234  
  235              amount0 = _netBalanceAfterReserved(ctx.token0, state.protocolFee0);
  236              amount1 = _netBalanceAfterReserved(ctx.token1, state.protocolFee1);
  237          }
  238  
  239          // Swap borrowed lend token to position tokens
  240          if (params.amountIn0 > 0) {
  241              (uint256 amountIn, uint256 amountOut) = _routerSwapWithSlippageCheck(
  242                  RouterSwapParams(ctx.lendToken, ctx.token0, params.amountIn0, params.amountOut0Min, params.swapData0),
  243                  config.maxSwapSlippageBps
  244              );
  245              if (ctx.lendToken == ctx.token1) amount1 -= amountIn;
  246              amount0 += amountOut;
  247          }
  248          if (params.amountIn1 > 0) {
  249              (uint256 amountIn, uint256 amountOut) = _routerSwapWithSlippageCheck(
  250                  RouterSwapParams(ctx.lendToken, ctx.token1, params.amountIn1, params.amountOut1Min, params.swapData1),
  251                  config.maxSwapSlippageBps
  252              );
  253              if (ctx.lendToken == ctx.token0) amount0 -= amountIn;
  254              amount1 += amountOut;
  255          }
  256  
  257          // Increase liquidity
  258          _handleApproval(permit2, ctx.token0, amount0);
  259          _handleApproval(permit2, ctx.token1, amount1);
  260  
  261          {
  262              uint128 liquidity = _calculateLiquidity(
  263                  ctx.positionInfo.tickLower(), ctx.positionInfo.tickUpper(), ctx.poolKey, amount0, amount1
  264              );
  265  
  266              // Track balances before increase to check minimum amounts added
  267              uint256 balanceBeforeAdd0 = ctx.token0.balanceOfSelf();
  268              uint256 balanceBeforeAdd1 = ctx.token1.balanceOfSelf();
  269  
  270              (bytes memory actions, bytes[] memory paramsArray) =
  271                  _buildActionsForIncreasingLiquidity(uint8(Actions.INCREASE_LIQUIDITY), ctx.token0, ctx.token1);
  272              paramsArray[0] = abi.encode(
  273                  params.tokenId, liquidity, type(uint128).max, type(uint128).max, params.increaseLiquidityHookData
  274              );
  275  
       ...
```

`AutoLeverage.sol` lines 124-183

```solidity
  124      function _execute(ExecuteParams calldata params) external nonReentrant { //@audit-ok
  125          if (!vaults[msg.sender]) {
  126              revert Unauthorized();
  127          }
  128          _validateCaller(positionManager, params.tokenId);
  129  
  130          PositionConfig memory config = positionConfigs[params.tokenId];
  131          if (!config.isActive) {
  132              revert NotConfigured();
  133          }
  134          _checkRemintClaim(params.increaseLiquidityHookData, params.tokenId);
  135  
  136          IVault vault = IVault(msg.sender);
  137          (uint256 currentDebt, uint256 fullValue, uint256 collateralValue,,) = vault.loanInfo(params.tokenId);
  138  
  139          // Check if rebalancing is needed
  140          uint256 currentRatio = AutoLeverageLib.currentRatio(currentDebt, collateralValue);
  141          uint256 targetRatio = uint256(config.targetLeverageBps);
  142          uint256 threshold = uint256(config.rebalanceThresholdBps);
  143  
  144          if (AutoLeverageLib.isWithinThreshold(currentRatio, targetRatio, threshold)) {
  145              revert NotReady();
  146          }
  147  
  148          // Validate direction matches current state before collecting fees
  149          if (params.leverageUp && currentRatio >= targetRatio) {
  150              revert InvalidConfig();
  151          }
  152          if (!params.leverageUp && currentRatio <= targetRatio) {
  153              revert InvalidConfig();
  154          }
  155  
  156          ExecuteContext memory ctx;
  157          (ctx.poolKey, ctx.positionInfo) = positionManager.getPoolAndPositionInfo(params.tokenId);
  158          ctx.token0 = ctx.poolKey.currency0;
  159          ctx.token1 = ctx.poolKey.currency1;
  160          ctx.lendToken = Currency.wrap(vault.asset());
  161          ctx.currentDebt = currentDebt;
  162          ctx.fullValue = fullValue;
  163          ctx.collateralValue = collateralValue;
  164          ctx.isThirdToken = !(ctx.lendToken == ctx.token0) && !(ctx.lendToken == ctx.token1);
  165  
  166          ExecuteState memory state;
  167  
  168          // Collect fees first and reserve protocol fees until the end of execution.
  169          // Note: fee == total since liquidity decrease is 0 (onlyFees is always true effectively).
  170          (uint256 feeAmount0, uint256 feeAmount1) = _decreaseLiquidity(
  171              params.tokenId, 0, 0, 0, params.deadline, params.decreaseLiquidityHookData
  172          );
  173          if (params.rewardX64 > config.maxRewardX64) {
  174              revert ExceedsMaxReward();
  175          }
  176          (feeAmount0, feeAmount1, state.protocolFee0, state.protocolFee1) =
  177              _quoteProtocolFees(feeAmount0, feeAmount1, feeAmount0, feeAmount1, true, params.rewardX64);
  178          state.netFee0 = feeAmount0;
  179          state.netFee1 = feeAmount1;
  180  
  181          // Adjust collateral: deduct only the protocol fee value because net fees are reused.
  182          {
  183              uint256 postFullValue;
       ...
```

**Exploit steps**

1. Configure a vault-owned position for leverage-up with a tolerance wide enough to accept a ratio that is above the target after only a partial collateral increase.
2. Have an authorized operator call `execute` with `leverageUp = true` and swap parameters whose total input is materially less than the amount borrowed, including zero or a small amount where the position has enough collected fees for the increase-liquidity call to succeed.
3. The vault borrows the full `borrowAmount` at `_leverageUp` line 233, but only the requested swap inputs are converted into pool tokens.
4. The unused lend-token borrow remains on the automator and is transferred to `vault.ownerOf(tokenId)` by `_execute`.
5. The vault debt remains increased by the full borrow amount, while the collateral reflects only the liquidity actually added; if the ratio tolerance passes, execution succeeds without any reconciliation of the unused borrow.

---

<a id="f3"></a>

### 3. [MEDIUM] Leverage-down credits fee balances toward repayment without requiring them to be repaid

- **Location:** `AutoLeverage.sol:_leverageDown (lines 300-366)`
- **Found by:** accounting#1
- **Judge's note:** 1 pass(es): accounting#1. Condition: The lend asset is outside the pool currencies and the operator does not convert the fee balances into the lend token. Leverage-down subtracts conservative fee value from the repayment and liquidity-removal plan, but only operator-supplied swap amounts are actually converted and repaid. The credited fees can instead be swept to the owner, leaving debt higher than the plan assumes.

**Description**

`netFeeLendValue` is subtracted from the target repayment amount at lines 304-308 as though the net collected fees will be converted into the lend token. However, the subsequent swaps use only the operator-supplied `params.amountIn0` and `params.amountIn1` at lines 342-356; there is no requirement that these amounts consume the fee balances or that the credited fee value is actually included in `lendAmount`. Any unconsumed fee balance is later swept to the position owner by `_execute`, while the vault receives less repayment than the sizing calculation assumed.

**Impact**

The position can remain more leveraged than the repayment plan represents: liquidity removal is reduced by the value of fees, but those fees can be sent to the owner instead of being used to repay debt. The vault suffers a debt-repayment shortfall, and the final ratio guard does not enforce that the fee value was actually applied to repayment; it only checks whether the resulting ratio falls within the configured tolerance.

**Vulnerable code** (read from your files)

`AutoLeverage.sol` lines 290-349

```solidity
  290      function _leverageDown( //@audit-ok
  291          ExecuteParams calldata params,
  292          IVault vault,
  293          PositionConfig memory config,
  294          ExecuteContext memory ctx,
  295          ExecuteState memory state
  296      ) internal {
  297          uint128 liquidityToRemove;
  298          uint256 netFeeLendValue;
  299          {
  300              uint256 repayAmount = AutoLeverageLib.repayAmountToTarget(
  301                  ctx.currentDebt, ctx.fullValue, ctx.collateralValue, config.targetLeverageBps
  302              );
  303  
  304              // Net fees that can be conservatively converted into the lend token reduce how much liquidity must be removed.
  305              netFeeLendValue =
  306                  _quoteConservativeLendValue(ctx.token0, ctx.lendToken, state.netFee0, config.maxSwapSlippageBps)
  307                  + _quoteConservativeLendValue(ctx.token1, ctx.lendToken, state.netFee1, config.maxSwapSlippageBps);
  308              repayAmount = repayAmount > netFeeLendValue ? repayAmount - netFeeLendValue : 0;
  309  
  310              if (repayAmount > 0) {
  311                  uint128 currentLiquidity = positionManager.getPositionLiquidity(params.tokenId);
  312                  if (currentLiquidity == 0) revert NoLiquidity();
  313  
  314                  // repayAmount is denominated in full position value, so use
  315                  // the oracle's undiscounted position value here. Dividing by
  316                  // collateralValue would remove too much liquidity whenever
  317                  // the vault applies a collateral-factor haircut.
  318                  (uint256 positionValue,,,) = v4Oracle.getValue(params.tokenId, Currency.unwrap(ctx.lendToken));
  319                  liquidityToRemove = AutoLeverageLib.liquidityToRemove(currentLiquidity, repayAmount, positionValue);
  320              }
  321              if (liquidityToRemove == 0 && netFeeLendValue == 0) revert NotReady();
  322          }
  323  
  324          uint256 amount0;
  325          uint256 amount1;
  326          if (liquidityToRemove > 0) {
  327              _decreaseLiquidity(
  328                  params.tokenId,
  329                  liquidityToRemove,
  330                  params.amountRemoveMin0,
  331                  params.amountRemoveMin1,
  332                  params.deadline,
  333                  params.decreaseLiquidityHookData
  334              );
  335          }
  336          amount0 = _netBalanceAfterReserved(ctx.token0, state.protocolFee0);
  337          amount1 = _netBalanceAfterReserved(ctx.token1, state.protocolFee1);
  338  
  339          // Swap position tokens to lend token
  340          uint256 lendAmount = ctx.lendToken == ctx.token0 ? amount0 : (ctx.lendToken == ctx.token1 ? amount1 : 0);
  341  
  342          if (params.amountIn0 > 0 && !(ctx.lendToken == ctx.token0)) {
  343              (uint256 amountIn, uint256 amountOut) = _routerSwapWithSlippageCheck(
  344                  RouterSwapParams(ctx.token0, ctx.lendToken, params.amountIn0, params.amountOut0Min, params.swapData0),
  345                  config.maxSwapSlippageBps
  346              );
  347              amount0 -= amountIn;
  348              lendAmount += amountOut;
  349          }
       ...
```

**Exploit steps**

1. Configure a vault position for leverage-down with oracle slippage protection enabled and collect nonzero fees, including fees in a pool token that is not the vault lend token.
2. Call `execute` with a repayment route that swaps only the liquidity-removal proceeds and leaves the collected fee balance untouched.
3. `_leverageDown` values the net fees through `_quoteConservativeLendValue` and subtracts that value from `repayAmount` before calculating `liquidityToRemove`.
4. The function removes less liquidity than would otherwise be required, while the operator-supplied swaps do not convert the fee balance into the lend token.
5. The vault is repaid only from the converted proceeds, and the untouched fee balance is swept to the position owner. If the configured tolerance accepts the remaining ratio, execution succeeds with the debt higher than the fee-adjusted plan assumed.

---

<a id="f4"></a>

### 4. [MEDIUM] AutoLend shares become unrecoverable after the NFT leaves its original owner

- **Location:** `AutoLend.sol:216-219, AutoLend.sol:248 and AutoLend.sol:368-377`
- **Found by:** accounting#1, accounting#2, lifecycle#1, lifecycle#2, access_control#1, math_precision#1, math_precision#2, admin_config#1, adversarial#2, temporal_staleness#1, edge_case_boundary#1
- **Judge's note:** 11 pass(es): accounting#1, accounting#2, lifecycle#1, lifecycle#2, access_control#1, math_precision#1, math_precision#2, admin_config#1, adversarial#2, temporal_staleness#1, edge_case_boundary#1. Condition: A lent NFT is transferred to a registered vault without a forwarding/recovery path, or the emptied NFT is burned. AutoLend rejects withdrawals for vault-owned NFTs and authorizes forceExit only to the current NFT owner; burning makes ownerOf revert entirely. Thus the recorded shares can become inaccessible until the vault returns or actively exits the position, with burning being the self-inflicted variant.

**Description**

After `deposit`, the lend shares are held by AutoLend and keyed by `tokenId`. `withdraw` rejects any position whose current NFT owner is a registered vault through `_requireNonVaultPosition`. The recovery path `forceExit` independently requires `msg.sender` to equal the current NFT owner. If the NFT is subsequently deposited into a vault, no owner account can satisfy `forceExit`, while the normal withdrawal path is explicitly blocked. Burning the now-empty NFT is even worse because both paths call `ownerOf` and revert.

**Impact**

The ERC4626 shares attributed to the position can become permanently locked in AutoLend, along with any accrued value, when the NFT is later used as vault collateral or burned. The strategy has no migration or vault-assisted recovery path.

**Vulnerable code** (read from your files)

`AutoLend.sol` lines 214-221

```solidity
  214          }
  215  
  216          lendStates[params.tokenId] =
  217              LendState({lentToken: idleTokenAddr, shares: shares, amount: idleAmount, vault: address(lendVault)});
  218          vaultPositionCount[address(lendVault)]++;
  219          custodiedShares[address(lendVault)] += shares;
  220  
  221          _sendProtocolFees(poolKey.currency0, poolKey.currency1, protocolFee0, protocolFee1);
```

`AutoLend.sol` lines 246-250

```solidity
  246          _checkRemintClaim(params.hookData, params.tokenId);
  247  
  248          address posOwner = _requireNonVaultPosition(params.tokenId);
  249  
  250          (PoolKey memory poolKey, PositionInfo positionInfo) = positionManager.getPoolAndPositionInfo(params.tokenId);
```

`AutoLend.sol` lines 366-379

```solidity
  366      /// `maxRedeem` below the recorded balance) are transferred to the owner as vault shares instead, so the
  367      /// entitlement is never stranded behind the vault's limit (V4LE-96). No protocol fee is taken on them.
  368      function forceExit(uint256 tokenId) external nonReentrant { //@audit
  369          LendState memory state = lendStates[tokenId];
  370          if (state.shares == 0) {
  371              revert NotConfigured();
  372          }
  373  
  374          address posOwner = IERC721(address(positionManager)).ownerOf(tokenId);
  375          //! Users that have deposited their nfts in vault as collat lose funds
  376          if (posOwner != msg.sender) {
  377              revert Unauthorized();
  378          }
  379
```

**Exploit steps**

1. Configure an AutoLend position and execute `deposit`, leaving a nonzero `lendStates[tokenId].shares` balance.
2. Transfer the now-liquidity-free NFT into a registered vault as collateral, or burn the empty position NFT.
3. When the position is otherwise eligible, have an operator call `withdraw`; `_requireNonVaultPosition` reverts for a vault-owned NFT, and `ownerOf` reverts for a burned NFT.
4. Have the former position owner call `forceExit`; it reverts because the current owner is the vault, or because `ownerOf` no longer succeeds.
5. The shares remain recorded as custodied by AutoLend with no callable recovery path.

---

<a id="f5"></a>

### 5. [MEDIUM] Exact-input swap delta signs are inverted

- **Location:** `AuctionArbExecutor.sol:_amountsForExactInput (lines 138-147)`
- **Found by:** accounting#2
- **Judge's note:** 1 pass(es): accounting#2. For normal exact-input V4 swaps, the input currency delta is positive and the output delta is negative, but _amountsForExactInput requires the opposite signs. Consequently, ordinary exact-input routes revert before profit settlement.

**Description**

Uniswap v4 returns a positive delta for the exact-input currency owed by the caller and a negative delta for the output currency received by the caller. The helper requires the opposite shape: for zeroForOne it reverts when delta0 is nonnegative or delta1 is nonpositive, and for oneForZero it reverts when delta1 is nonnegative or delta0 is nonpositive.

**Impact**

Every normal exact-input route reverts at _amountsForExactInput, so the executor cannot complete arbitrage routes or settle the intended profit. An admitted auction or lease executor becomes unusable.

**Vulnerable code** (read from your files)

`AuctionArbExecutor.sol` lines 133-149

```solidity
  133      function _amountsForExactInput(BalanceDelta delta, bool zeroForOne) //@audit-ok
  134          internal
  135          pure
  136          returns (uint256 amountOwed, uint256 amountOut)
  137      {
  138          int128 delta0 = delta.amount0();
  139          int128 delta1 = delta.amount1();
  140          if (zeroForOne) {
  141              if (delta0 >= 0 || delta1 <= 0) revert UnexpectedSwapDelta();
  142              return (_absNegative(delta0), uint256(uint128(delta1)));
  143          }
  144  
  145          if (delta1 >= 0 || delta0 <= 0) revert UnexpectedSwapDelta();
  146          return (_absNegative(delta1), uint256(uint128(delta0)));
  147      }
  148  
  149      function _absNegative(int128 value) internal pure returns (uint256) { //@audit-ok
```

**Exploit steps**

1. Deploy or admit AuctionArbExecutor and configure a valid ERC20 Uniswap v4 pool route.
2. Have the owner call executeV4Route with a nonzero exact-input hop.
3. PoolManager.swap returns a positive input delta and a negative output delta for the hop.
4. The helper reverts on the sign checks at lines 141 or 145, preventing the route from completing.

---

<a id="f6"></a>

### 6. [MEDIUM] Full AutoLend withdrawal can leave stale active configuration

- **Location:** `AutoLend.sol:withdraw (lines 328-343)`
- **Found by:** accounting#2
- **Judge's note:** 1 pass(es): accounting#2. Condition: A full withdrawal re-enters liquidity on the existing NFT with addToExisting=true, and the NFT is later reused or transferred with automator approval. When newTokenId remains zero, full withdrawal deletes lend state but does not delete the original position configuration. The stale active configuration can authorize a later deposit without a fresh configuration for the current owner.

**Description**

When all shares are redeemed, the function deletes lendStates[tokenId] and decrements vaultPositionCount, but it only deletes positionConfigs[tokenId] inside the newTokenId > 0 branch. If AutoLendLib.planOneSidedReentry returns addToExisting=true, newTokenId remains zero and the original configuration is never cleared.

**Impact**

A position that has fully exited lending remains marked with an active AutoLend configuration despite having no lend state. An authorized operator can later call deposit again without a fresh owner configuration. If the NFT is subsequently transferred to another owner who has granted the automator approval, the stale configuration can cause that owner's position to be automatically removed and lent under the previous owner's settings.

**Vulnerable code** (read from your files)

`AutoLend.sol` lines 229-288

```solidity
  229      function withdraw(WithdrawParams calldata params) external nonReentrant { //@audit-ok
  230          if (!operators[msg.sender]) {
  231              revert Unauthorized();
  232          }
  233  
  234          LendState memory state = lendStates[params.tokenId];
  235          if (state.shares == 0) {
  236              revert NotConfigured();
  237          }
  238  
  239          PositionConfig memory config = positionConfigs[params.tokenId];
  240          // deactivation revokes the operator's authority for both strategy legs; the owner-only
  241          // forceExit remains the recovery path for an already-lent position
  242          if (!config.isActive) {
  243              revert NotConfigured();
  244          }
  245          // the re-entry mint / increase forwards this hookData: a hook remint claim may only name this position
  246          _checkRemintClaim(params.hookData, params.tokenId);
  247  
  248          address posOwner = _requireNonVaultPosition(params.tokenId);
  249  
  250          (PoolKey memory poolKey, PositionInfo positionInfo) = positionManager.getPoolAndPositionInfo(params.tokenId);
  251          _requireNoShareTokenPool(poolKey);
  252          int24 tickLower = positionInfo.tickLower();
  253          int24 tickUpper = positionInfo.tickUpper();
  254          (uint160 sqrtPriceX96, int24 currentTick,,) = StateLibrary.getSlot0(poolManager, PoolIdLibrary.toId(poolKey));
  255  
  256          bool isToken0Lent =
  257              _validateWithdrawTrigger(config, poolKey.currency0, state.lentToken, tickLower, tickUpper, currentTick);
  258  
  259          // A compliant ERC4626 vault may cap maxRedeem below the balance (withdrawal limit, cooldown,
  260          // queue). Redeem what it permits now and keep the rest custodied for a later withdraw or the
  261          // owner's forceExit instead of asking for everything and reverting (V4LE-96).
  262          uint256 sharesToRedeem = _redeemableShares(state);
  263          if (sharesToRedeem == 0) {
  264              revert NoRedeemableShares();
  265          }
  266          uint256 principalRedeemed = _principalFor(state, sharesToRedeem);
  267  
  268          // @custom:accepted-risk AUDIT-ACCEPTED-AUTOLEND-REDEEM-FLOOR
  269          // Standalone AutoLend withdraw accepts current ERC4626 redeem value without a
  270          // minimum-assets guard; operator/vault selection is trusted for this path.
  271          custodiedShares[state.vault] -= sharesToRedeem;
  272          uint256 redeemedAmount = IERC4626(state.vault).redeem(sharesToRedeem, address(this), address(this));
  273  
  274          if (params.rewardX64 > config.maxRewardX64) {
  275              revert ExceedsMaxReward();
  276          }
  277  
  278          Currency lendCurrency = Currency.wrap(state.lentToken);
  279          uint256 protocolFee;
  280          {
  281              uint256 yieldAmount = redeemedAmount > principalRedeemed ? redeemedAmount - principalRedeemed : 0;
  282              (redeemedAmount, protocolFee) = _calculateProtocolFee(redeemedAmount, yieldAmount, params.rewardX64);
  283          }
  284  
  285          // If lent token is native ETH (stored as WETH in vault), unwrap the full redeemed amount so
  286          // protocol fees and the re-entry amount are both handled in native ETH.
  287          if (state.lentToken == address(0)) {
  288              weth.withdraw(redeemedAmount + protocolFee);
       ...
```

**Exploit steps**

1. The position owner configures AutoLend and deposits the out-of-range position.
2. When the withdrawal trigger is reached, call withdraw for the full remaining share balance.
3. Use a range and current tick for which planOneSidedReentry returns addToExisting=true, so newTokenId is zero.
4. Observe that lendStates[tokenId] is deleted at line 331 but positionConfigs[tokenId] is not deleted because lines 337-343 are skipped.
5. After the position later becomes eligible for deposit again, an authorized operator calls deposit and AutoLend accepts the stale configuration without the owner reconfiguring the strategy.

---

<a id="f7"></a>

### 7. [MEDIUM] AutoExit cannot repay debt for native-ETH pools using a WETH vault

- **Location:** `AutoExit.sol:178-188`
- **Found by:** lifecycle#1, math_precision#2, external_calls#2, adversarial#2, edge_case_boundary#1, edge_case_boundary#2
- **Judge's note:** 6 pass(es): lifecycle#1, math_precision#2, external_calls#2, adversarial#2, edge_case_boundary#1, edge_case_boundary#2. Condition: The position is vault-owned, the pool contains native ETH, the vault asset is WETH, and outstanding debt is nonzero. AutoExit compares Currency.wrap(address(0)) with Currency.wrap(WETH) without normalizing the wrapped/native pair. It therefore reverts before debt settlement and cannot complete the configured exit.

**Description**

For vault-owned positions, the lend token is set to Currency.wrap(vault.asset()). A vault holding native-ETH collateral normally reports WETH as its ERC4626 asset, while a Uniswap pool containing native ETH represents that currency as address(0). The equality checks at lines 183-184 therefore fail even though WETH is the wrapped representation of the pool's native currency. When debt is nonzero, execution unconditionally reverts with InvalidConfig before _settleVaultDebt is called. The repayment route fields cannot fix this because the function rejects the position before attempting conversion.

**Impact**

A vault-owned position containing native ETH cannot be automatically exited while it has outstanding debt. At a trigger tick, every AutoExit execution reverts, leaving the position and debt outstanding and potentially exposing the user to continued interest, liquidation, or other vault health consequences.

**Vulnerable code** (read from your files)

`AutoExit.sol` lines 176-190

```solidity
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
  186                      //! For a native-ETH pool `token0 == Currency.wrap(address(0))`. With a WETH vault `state.lendToken == Currency.wrap(WETH)`. Neither equality holds, so with outstanding debt the function reverts before any liquidity is removed or debt repaid
  187                      revert InvalidConfig();
  188                  }
  189              } else {
  190                  _settleVaultDebt(params, config, vault, token0, token1, state);
```

**Exploit steps**

1. Create or use a registered vault whose asset is WETH.
2. Deposit a position into that vault whose pool contains native ETH (Currency.wrap(address(0))) and another token, and ensure the position has positive vault debt.
3. Configure AutoExit for the position and move the pool tick to either configured trigger boundary.
4. Have an authorized operator call executeWithVault, allowing the vault to invoke execute.
5. The function sets lendToken to WETH, finds that it equals neither the native-ETH pool currency nor the other token, observes debt > 0, and reverts with InvalidConfig before any debt repayment or exit can occur.

---

<a id="f8"></a>

### 8. [MEDIUM] AutoRange calculates mint liquidity from a stale pool price

- **Location:** `AutoRange.sol:142-213 and AutoRange.sol:287-317`
- **Found by:** lifecycle#1, math_precision#1, math_precision#2, temporal_staleness#1, temporal_staleness#2
- **Judge's note:** 5 pass(es): lifecycle#1, math_precision#1, math_precision#2, temporal_staleness#1, temporal_staleness#2. Condition: The rebalance swap moves the same pool price enough that post-swap token requirements differ materially from the pre-swap calculation. AutoRange snapshots sqrtPriceX96 before collecting liquidity and executing the optional swap, then sizes the replacement mint using that stale price. The mint can revert for insufficient balances or mint less liquidity than the post-swap balances support.

**Description**

AutoRange snapshots slot0 before collecting/removing liquidity and before the optional router swap. The cached `state.sqrtPriceX96` is then passed to `_calculateLiquidity`, even though `params.amountIn` can execute a swap against the same pool and materially change its price before the replacement mint. `PositionManager.modifyLiquidities` calculates the actual token requirements at the post-swap pool price, so the liquidity amount computed from the old price can exceed the available token balances and make the mint revert, or can understate liquidity and create a replacement position with a materially different amount/range than intended.

**Impact**

A normal rebalance route can become permanently or repeatedly unexecutable whenever its own swap moves the pool price enough, causing a denial of the range-replacement strategy. If the mint does not revert, the replacement can receive less liquidity than the available proceeds support and leave the position outside the intended post-swap allocation.

**Vulnerable code** (read from your files)

`AutoRange.sol` lines 140-199

```solidity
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
  193                  state.amount1 += amountOutDelta;
  194              } else {
  195                  state.amount1 -= amountInDelta;
  196                  state.amount0 += amountOutDelta;
  197              }
  198          }
  199  
       ...
```

`AutoRange.sol` lines 285-319

```solidity
  285      }
  286  
  287      function _mintNewPosition( //@audit
  288          ExecuteParams calldata params,
  289          PoolKey memory poolKey,
  290          Currency token0,
  291          Currency token1,
  292          int24 tickLower,
  293          int24 tickUpper,
  294          uint256 amount0,
  295          uint256 amount1,
  296          uint256 protocolFee0,
  297          uint256 protocolFee1,
  298          uint160 sqrtPriceX96
  299      ) internal returns (uint256 newTokenId) {
  300          //! uses stale sqrtPriceX96 for liquidity math, but the actual mint executes at the real pool price.
  301          uint128 liquidity = _calculateLiquidity(sqrtPriceX96, tickLower, tickUpper, amount0, amount1);
  302          if (liquidity == 0) {
  303              revert NoLiquidity();
  304          }
  305  
  306          _handleApproval(permit2, token0, amount0);
  307          _handleApproval(permit2, token1, amount1);
  308  
  309          (bytes memory actions, bytes[] memory paramsArray) =
  310              _buildActionsForIncreasingLiquidity(uint8(Actions.MINT_POSITION), token0, token1);
  311          paramsArray[0] = abi.encode(
  312              poolKey, tickLower, tickUpper, liquidity, type(uint128).max, type(uint128).max, address(this), params.mintHookData
  313          );
  314  
  315          positionManager.modifyLiquidities{value: _getNativeAmount(token0, token1, amount0, amount1)}(
  316              abi.encode(actions, paramsArray), params.deadline
  317          );
  318  
  319          newTokenId = positionManager.nextTokenId() - 1;
```

**Exploit steps**

1. Configure an AutoRange position and wait until its range-change trigger is satisfied.
2. Call `execute` with `amountIn > 0` and `swapData` that swaps through the position's pool, moving its sqrt price substantially.
3. The contract snapshots `sqrtPriceX96` before the swap, removes liquidity, executes the swap, and then computes mint liquidity using the stale snapshot.
4. The PositionManager attempts to mint that liquidity at the new pool price; if the stale-price calculation overstates the required side, the mint reverts, preventing the position migration, otherwise it mints using a stale liquidity estimate.

---

<a id="f9"></a>

### 9. [MEDIUM] AutoCollect executes positions without an owner configuration

- **Location:** `AutoCollect.sol:106-117`
- **Found by:** access_control#1
- **Judge's note:** 1 pass(es): access_control#1. Condition: The position owner has approved AutoCollect and an authorized operator invokes execute without an active configuration. AutoCollect never verifies that positionConfigs[tokenId] is configured, so a zero-value configuration remains executable. Resetting configuration to zero values also does not revoke the operator's ability to collect or mutate the position.

**Description**

execute() validates only that msg.sender is an authorized operator or an authorized vault callback, then loads positionConfigs[tokenId] and proceeds. It never verifies that the position was configured by its owner. Because PositionConfig has no active flag, an unconfigured position receives the zero-value configuration and remains executable. This bypasses the documented requirement that positions be approved and configured before automation, and also means an owner cannot disable automation by resetting the configuration to zero values.

**Impact**

An authorized operator can force collection, harvesting, compounding, liquidity mutation, and operator-supplied hook execution on any directly owned position for which the automator has approval, even when the owner never opted that position into AutoCollect or intended to disable it. In AUTO_COLLECT mode, the operator can force accrued fees back into liquidity; in harvest modes, the operator can choose the destination mode and swap parameters.

**Vulnerable code** (read from your files)

`AutoCollect.sol` lines 104-119

```solidity
  104  
  105      /// @notice Adjust token directly or via vault transform
  106      function execute(ExecuteParams calldata params) external nonReentrant { //@audit-ok
  107          _validateExecuteCaller(params.tokenId);
  108          // the operator's hookData reaches the position's increase; a tagged remint claim may only name
  109          // this token (V4LE-115, same binding as AutoRange / AutoLend / AutoLeverage)
  110          _checkRemintClaim(params.hookData, params.tokenId);
  111  
  112          (PoolKey memory poolKey, PositionInfo positionInfo) = positionManager.getPoolAndPositionInfo(params.tokenId);
  113          Currency token0 = poolKey.currency0;
  114          Currency token1 = poolKey.currency1;
  115          PositionConfig memory config = positionConfigs[params.tokenId];
  116  
  117          ExecuteState memory state = _collectNetFees(params, config);
  118          address owner = _positionOwner(params.tokenId);
  119          (uint256 a0, uint256 a1) = _executeMode(params, config, poolKey, positionInfo, token0, token1, owner, state);
```

**Exploit steps**

1. A position owner approves AutoCollect for a position NFT but does not call configToken for that tokenId, or resets the configuration fields to zero intending to disable automation.
2. The authorized operator calls execute() for that tokenId with mode AUTO_COLLECT or a harvest mode, rewardX64 set to zero, and otherwise valid parameters.
3. _validateExecuteCaller() succeeds because the caller is an enabled operator and the NFT is not held by a registered vault.
4. execute() reads the zero-value positionConfigs[tokenId] without rejecting it, collects the position fees, and performs the operator-selected collection or compounding operation.

---

<a id="f10"></a>

### 10. [MEDIUM] AutoLeverage validates direction against a pre-collection leverage ratio

- **Location:** `AutoLeverage.sol:137-154 and AutoLeverage.sol:168-195`
- **Found by:** temporal_staleness#2
- **Judge's note:** 1 pass(es): temporal_staleness#2. Condition: Fee collection changes the vault valuation enough to cross the configured threshold or reverse the leverage direction. AutoLeverage validates readiness and direction before collecting fees, then refreshes valuation without recomputing those checks. It can consequently execute an outdated leverage-up or leverage-down plan and incur unnecessary position changes and rewards.

**Description**

The contract computes `currentRatio`, checks the rebalance threshold, and validates `params.leverageUp` before the external zero-liquidity `_decreaseLiquidity` call. That call collects fees and can change the vault's loan valuation. The code subsequently refreshes `currentDebt`, `fullValue`, and `collateralValue` from `vault.loanInfo`, but never recomputes the ratio or rechecks the threshold and direction against those refreshed values.

**Impact**

When fee collection changes the vault valuation enough to move the position into the configured tolerance band or across the target ratio, the contract can still perform the originally selected leverage-up or leverage-down operation. This can cause an unnecessary borrow, liquidity removal, repayment, and automation reward charge, or make the operation revert only after consuming the operator's execution opportunity.

**Vulnerable code** (read from your files)

`AutoLeverage.sol` lines 135-156

```solidity
  135  
  136          IVault vault = IVault(msg.sender);
  137          (uint256 currentDebt, uint256 fullValue, uint256 collateralValue,,) = vault.loanInfo(params.tokenId);
  138  
  139          // Check if rebalancing is needed
  140          uint256 currentRatio = AutoLeverageLib.currentRatio(currentDebt, collateralValue);
  141          uint256 targetRatio = uint256(config.targetLeverageBps);
  142          uint256 threshold = uint256(config.rebalanceThresholdBps);
  143  
  144          if (AutoLeverageLib.isWithinThreshold(currentRatio, targetRatio, threshold)) {
  145              revert NotReady();
  146          }
  147  
  148          // Validate direction matches current state before collecting fees
  149          if (params.leverageUp && currentRatio >= targetRatio) {
  150              revert InvalidConfig();
  151          }
  152          if (!params.leverageUp && currentRatio <= targetRatio) {
  153              revert InvalidConfig();
  154          }
  155  
  156          ExecuteContext memory ctx;
```

`AutoLeverage.sol` lines 166-197

```solidity
  166          ExecuteState memory state;
  167  
  168          // Collect fees first and reserve protocol fees until the end of execution.
  169          // Note: fee == total since liquidity decrease is 0 (onlyFees is always true effectively).
  170          (uint256 feeAmount0, uint256 feeAmount1) = _decreaseLiquidity(
  171              params.tokenId, 0, 0, 0, params.deadline, params.decreaseLiquidityHookData
  172          );
  173          if (params.rewardX64 > config.maxRewardX64) {
  174              revert ExceedsMaxReward();
  175          }
  176          (feeAmount0, feeAmount1, state.protocolFee0, state.protocolFee1) =
  177              _quoteProtocolFees(feeAmount0, feeAmount1, feeAmount0, feeAmount1, true, params.rewardX64);
  178          state.netFee0 = feeAmount0;
  179          state.netFee1 = feeAmount1;
  180  
  181          // Adjust collateral: deduct only the protocol fee value because net fees are reused.
  182          {
  183              uint256 postFullValue;
  184              uint256 postCollateral;
  185              (ctx.currentDebt, postFullValue, postCollateral,,) = vault.loanInfo(params.tokenId);
  186              ctx.fullValue = postFullValue + (ctx.fullValue - postFullValue) * (Q64 - params.rewardX64) / Q64;
  187              ctx.collateralValue =
  188                  postCollateral + (ctx.collateralValue - postCollateral) * (Q64 - params.rewardX64) / Q64;
  189          }
  190  
  191          if (params.leverageUp) {
  192              _leverageUp(params, vault, config, ctx, state);
  193          } else {
  194              _leverageDown(params, vault, config, ctx, state);
  195          }
  196  
  197          address owner = vault.ownerOf(params.tokenId);
```

**Exploit steps**

1. Configure a vault position whose leverage ratio is just outside the rebalance threshold and select the corresponding direction.
2. Accrue enough position fees that collecting them changes the vault's reported collateral or full value materially.
3. Call `execute` so the initial ratio and direction checks pass.
4. The zero-liquidity decrease collects the fees, after which `vault.loanInfo` reports a ratio that is now within the threshold or no longer matches the requested direction.
5. Because the checks are not repeated, the contract continues into `_leverageUp` or `_leverageDown` and performs the rebalance using the changed state.

---

<a id="f11"></a>

### 11. [LOW] Rebasing ERC4626 shares can permanently lock AutoLend positions

- **Location:** `AutoLend.sol:382-418 and AutoLend.sol:262-335`
- **Found by:** external_calls#1, external_calls#2
- **Judge's note:** 2 pass(es): external_calls#1, external_calls#2. Condition: The configured ERC4626 share token is elastic or otherwise suffers a downward balance reduction after AutoLend records the share amount. AutoLend treats recorded shares as fixed and can attempt to transfer residual shares that no longer exist after a downward rebase or slash, causing forceExit to revert and stranding the position. This depends on exotic non-standard share-token behavior.

**Description**

AutoLend stores a fixed raw share count in `lendStates[tokenId].shares` and `custodiedShares[vault]`. If the ERC4626 share token rebases downward, the contract's actual share balance can become lower than the recorded share count. `forceExit` computes `residualShares = state.shares - sharesToRedeem`, redeems the currently available shares, and then unconditionally transfers the residual recorded shares at line 417. After a downward rebase, that transfer exceeds the contract's balance and reverts. The partial `withdraw` path similarly records a residual share amount after redeeming the available balance, after which future withdrawals can no longer redeem or transfer the missing shares.

**Impact**

A negative rebase or other elastic-share balance decrease can make the user's AutoLend shares permanently inaccessible. `forceExit` cannot complete because the residual transfer reverts, while subsequent withdrawals either see no redeemable shares or retain an unbacked residual state.

**Vulnerable code** (read from your files)

`AutoLend.sol` lines 380-420

```solidity
  380          Currency lendCurrency = Currency.wrap(state.lentToken);
  381  
  382          uint256 sharesToRedeem = _redeemableShares(state);
  383          uint256 residualShares = state.shares - sharesToRedeem;
  384  
  385          // @custom:accepted-risk AUDIT-ACCEPTED-AUTOLEND-REDEEM-FLOOR
  386          // Accepts current ERC4626 redeem value without a minimum-assets guard; the owner
  387          // explicitly opts into exiting at the vault's current rate.
  388          // All custody is released here: the redeemed part becomes assets, the residual leaves as shares.
  389          custodiedShares[state.vault] -= state.shares;
  390          uint256 redeemedAmount =
  391              sharesToRedeem > 0 ? IERC4626(state.vault).redeem(sharesToRedeem, address(this), address(this)) : 0;
  392  
  393          uint256 protocolFee;
  394          {
  395              uint256 principalRedeemed = _principalFor(state, sharesToRedeem);
  396              uint256 yieldAmount = redeemedAmount > principalRedeemed ? redeemedAmount - principalRedeemed : 0;
  397              (redeemedAmount, protocolFee) =
  398                  _calculateProtocolFee(redeemedAmount, yieldAmount, positionConfigs[tokenId].maxRewardX64);
  399          }
  400  
  401          // If lent token is native ETH (stored as WETH in vault), unwrap the full redeemed amount so
  402          // protocol fees and owner proceeds are both handled in native ETH.
  403          if (state.lentToken == address(0) && redeemedAmount + protocolFee > 0) {
  404              weth.withdraw(redeemedAmount + protocolFee);
  405          }
  406  
  407          // Clear all position state before external sends
  408          vaultPositionCount[state.vault]--;
  409          delete lendStates[tokenId];
  410          delete positionConfigs[tokenId];
  411  
  412          // Redemption only produces the lent currency, so sweeping it covers all proceeds without
  413          // depending on the position's pool key.
  414          _sendProtocolFee(lendCurrency, protocolFee);
  415          _sendSweepableBalance(posOwner, lendCurrency);
  416          if (residualShares > 0) {
  417              SafeERC20.safeTransfer(IERC20(state.vault), posOwner, residualShares);
  418          }
  419  
  420          emit AutoLendForceExit(tokenId, state.lentToken, redeemedAmount, sharesToRedeem);
```

`AutoLend.sol` lines 260-319

```solidity
  260          // queue). Redeem what it permits now and keep the rest custodied for a later withdraw or the
  261          // owner's forceExit instead of asking for everything and reverting (V4LE-96).
  262          uint256 sharesToRedeem = _redeemableShares(state);
  263          if (sharesToRedeem == 0) {
  264              revert NoRedeemableShares();
  265          }
  266          uint256 principalRedeemed = _principalFor(state, sharesToRedeem);
  267  
  268          // @custom:accepted-risk AUDIT-ACCEPTED-AUTOLEND-REDEEM-FLOOR
  269          // Standalone AutoLend withdraw accepts current ERC4626 redeem value without a
  270          // minimum-assets guard; operator/vault selection is trusted for this path.
  271          custodiedShares[state.vault] -= sharesToRedeem;
  272          uint256 redeemedAmount = IERC4626(state.vault).redeem(sharesToRedeem, address(this), address(this));
  273  
  274          if (params.rewardX64 > config.maxRewardX64) {
  275              revert ExceedsMaxReward();
  276          }
  277  
  278          Currency lendCurrency = Currency.wrap(state.lentToken);
  279          uint256 protocolFee;
  280          {
  281              uint256 yieldAmount = redeemedAmount > principalRedeemed ? redeemedAmount - principalRedeemed : 0;
  282              (redeemedAmount, protocolFee) = _calculateProtocolFee(redeemedAmount, yieldAmount, params.rewardX64);
  283          }
  284  
  285          // If lent token is native ETH (stored as WETH in vault), unwrap the full redeemed amount so
  286          // protocol fees and the re-entry amount are both handled in native ETH.
  287          if (state.lentToken == address(0)) {
  288              weth.withdraw(redeemedAmount + protocolFee);
  289          }
  290  
  291          uint256 newTokenId;
  292          (bool addToExisting, int24 newLower, int24 newUpper) =
  293              AutoLendLib.planOneSidedReentry(currentTick, poolKey.tickSpacing, tickLower, tickUpper, isToken0Lent);
  294  
  295          if (addToExisting) {
  296              _handleApproval(permit2, isToken0Lent ? poolKey.currency0 : poolKey.currency1, redeemedAmount);
  297              _increaseLiquidityOnExisting(
  298                  params.tokenId,
  299                  poolKey,
  300                  positionInfo,
  301                  isToken0Lent ? redeemedAmount : 0,
  302                  isToken0Lent ? 0 : redeemedAmount,
  303                  sqrtPriceX96,
  304                  params.deadline,
  305                  params.hookData
  306              );
  307          } else {
  308              (newLower, newUpper) = _normalizeRange(newLower, newUpper, poolKey.tickSpacing);
  309              if (newLower >= newUpper) {
  310                  revert InvalidConfig();
  311              }
  312              _handleApproval(permit2, isToken0Lent ? poolKey.currency0 : poolKey.currency1, redeemedAmount);
  313              newTokenId = _mintOneSidedPosition(
  314                  poolKey,
  315                  newLower,
  316                  newUpper,
  317                  isToken0Lent ? redeemedAmount : 0,
  318                  isToken0Lent ? 0 : redeemedAmount,
  319                  sqrtPriceX96,
       ...
```

**Exploit steps**

1. Configure an ERC4626 vault whose share token is rebasing or otherwise capable of reducing holder balances independently of transfers.
2. Execute `AutoLend.deposit` for a position so that `lendStates[tokenId].shares` records `S` shares.
3. Trigger a negative rebase that reduces the automator's actual vault-share balance below `S`.
4. Call `forceExit(tokenId)`: `maxRedeem` returns at most the reduced balance, `residualShares` remains positive, and the final `safeTransfer` of the recorded residual shares reverts because the contract does not own that many shares.
5. Alternatively, call `withdraw(tokenId)` to redeem the currently available shares. The contract records `state.shares - sharesToRedeem` as a residual even if the actual balance is zero, causing all later withdrawal and force-exit attempts to fail.

---

<a id="f12"></a>

### 12. [LOW] Protocol fee recipient can redirect fees to the automator or brick native executions

- **Location:** `Automator.sol:67-72, Automator.sol:105-126, Automator.sol:146-155`
- **Found by:** admin_config#1, admin_config#2
- **Judge's note:** 2 pass(es): admin_config#1, admin_config#2. Condition: The owner configures the protocol fee recipient as the automator itself or as a non-payable/reverting contract. Native fee transfers then revert and brick executions, while an ERC20 self-recipient leaves the reserved fee in the automator to be swept to the position owner. This is a trusted administrative misconfiguration with a recoverable fix.

**Description**

setProtocolFeeRecipient only rejects the zero address and permits the recipient to equal address(this) or any non-payable contract. If the recipient is the automator itself, an ERC20 self-transfer in _sendProtocolFee leaves the fee in the automator, after which _sendRemainingBalances or _sendSweepableBalances transfers that reserved fee to the position owner. For native currency, the self-call (or a call to any non-payable recipient) fails because the automator has no payable receive/fallback, causing the entire automation transaction to revert.

**Impact**

The protocol can silently lose all protocol fees for ERC20 executions to position owners, or all native-currency executions with nonzero fees can be denied until the owner changes the recipient.

**Vulnerable code** (read from your files)

`Automator.sol` lines 65-74

```solidity
   65  
   66      /// @notice Owner controlled function to set protocol fee recipient
   67      function setProtocolFeeRecipient(address newProtocolFeeRecipient) public onlyOwner { //@audit-ok
   68          if (newProtocolFeeRecipient == address(0)) {
   69              revert InvalidConfig();
   70          }
   71          emit ProtocolFeeRecipientChanged(newProtocolFeeRecipient);
   72          _protocolFeeRecipient = newProtocolFeeRecipient;
   73      }
   74
```

`Automator.sol` lines 103-128

```solidity
  103      }
  104  
  105      function _sendProtocolFee(Currency token, uint256 protocolFee) internal { //@audit-ok
  106          _transferToken(_protocolFeeRecipient, token, protocolFee);
  107      }
  108  
  109      function _sendProtocolFees(Currency token0, Currency token1, uint256 protocolFee0, uint256 protocolFee1) internal { //@audit-ok
  110          _sendProtocolFee(token0, protocolFee0);
  111          _sendProtocolFee(token1, protocolFee1);
  112      }
  113  
  114      function _sendRemainingBalance(address recipient, Currency token) internal returns (uint256 amount) { //@audit-ok
  115          amount = token.balanceOfSelf();
  116          _transferToken(recipient, token, amount);
  117      }
  118  
  119      function _sendRemainingBalances(address recipient, Currency token0, Currency token1) //@audit-ok
  120          internal
  121          returns (uint256 amount0, uint256 amount1)
  122      {
  123          amount0 = token0.balanceOfSelf();
  124          amount1 = token1.balanceOfSelf();
  125          _transferToken(recipient, token0, amount0);
  126          _transferToken(recipient, token1, amount1);
  127      }
  128
```

`Automator.sol` lines 144-157

```solidity
  144      /// @param token Token to transfer
  145      /// @param amount Amount to transfer
  146      function _transferToken(address to, Currency token, uint256 amount) internal { //@audit-ok
  147          if (amount == 0) return;
  148          if (token.isAddressZero()) {
  149              (bool sent,) = to.call{value: amount}("");
  150              if (!sent) {
  151                  revert EtherSendFailed();
  152              }
  153          } else {
  154              SafeERC20.safeTransfer(IERC20(Currency.unwrap(token)), to, amount);
  155          }
  156      }
  157
```

**Exploit steps**

1. The Automator owner calls setProtocolFeeRecipient(address(automator)) or sets it to a contract without a payable receive function.
2. An operator executes an automation that calculates a nonzero protocol fee.
3. For an ERC20 pair, _sendProtocolFees performs a token self-transfer and the subsequent remaining-balance sweep sends the reserved fee to the position owner.
4. For a native-currency pair, _transferToken calls the non-payable recipient with value and reverts, so the automation cannot complete.

---

<a id="f13"></a>

### 13. [LOW] Unbounded int24 tick-zone arithmetic causes valid AutoLend configurations to revert

- **Location:** `AutoLend.sol:472-500`
- **Found by:** admin_config#1, edge_case_boundary#1
- **Judge's note:** 2 pass(es): admin_config#1, edge_case_boundary#1. Condition: An active AutoLend configuration uses a large valid int24 zone whose addition or subtraction overflows for the position ticks. The configuration only checks that zones are nonnegative, while execution performs checked int24 arithmetic. Such a configuration makes deposit or withdrawal revert until the owner replaces it.

**Description**

The configuration accepts any nonnegative int24 zone value, but execution performs checked int24 arithmetic in `tickUpper + config.upperTickZone`, `tickLower - config.lowerTickZone`, `tickLower - config.lowerTickZoneWithdraw`, and `tickUpper + config.upperTickZoneWithdraw`. A valid pool tick near the int24 range combined with a large, valid int24 zone overflows and reverts instead of saturating or widening the trigger range.

**Impact**

Boundary configurations can permanently make deposit or withdraw automation revert for the position. For example, a maximum upper zone overflows for every normal Uniswap tick, so the operator cannot execute the corresponding AutoLend leg until the owner changes the configuration.

**Vulnerable code** (read from your files)

`AutoLend.sol` lines 470-502

```solidity
  470      }
  471  
  472      function _validateDepositTrigger(PositionConfig memory config, int24 tickLower, int24 tickUpper, int24 currentTick) //@audit-ok
  473          internal
  474          pure
  475          returns (bool isAbove)
  476      {
  477          isAbove = currentTick >= tickUpper + config.upperTickZone;
  478          bool isBelow = currentTick < tickLower - config.lowerTickZone;
  479          if (!isAbove && !isBelow) {
  480              revert NotReady();
  481          }
  482      }
  483  
  484      function _validateWithdrawTrigger( //@audit-ok
  485          PositionConfig memory config,
  486          Currency currency0,
  487          address lentToken,
  488          int24 tickLower,
  489          int24 tickUpper,
  490          int24 currentTick
  491      ) internal pure returns (bool isToken0Lent) {
  492          isToken0Lent = lentToken == Currency.unwrap(currency0);
  493          if (isToken0Lent) {
  494              if (currentTick < tickLower - config.lowerTickZoneWithdraw) {
  495                  revert NotReady();
  496              }
  497          } else if (currentTick >= tickUpper + config.upperTickZoneWithdraw) {
  498              revert NotReady();
  499          }
  500      }
  501  
  502      function _resolveAutoLendVault(Currency idleToken) internal view returns (IERC4626 lendVault) { //@audit-ok
```

**Exploit steps**

1. Configure a position with `upperTickZone = type(int24).max` and otherwise valid nonnegative zones.
2. Call deposit while the position is eligible for processing.
3. The expression `tickUpper + config.upperTickZone` overflows as an int24 and reverts before the trigger decision is made.
4. Alternatively, configure `lowerTickZoneWithdraw = type(int24).max` for a token-0-lent state and call withdraw; `tickLower - config.lowerTickZoneWithdraw` underflows and reverts.

---

<a id="f14"></a>

### 14. [LOW] AuctionArbExecutor accepts a zero pool manager and is permanently unusable

- **Location:** `AuctionArbExecutor.sol:58-60`
- **Found by:** admin_config#1
- **Judge's note:** 1 pass(es): admin_config#1. Condition: The executor is deployed with a zero or non-contract pool manager address. The immutable dependency is used for unlock without constructor validation, so an invalid deployment cannot execute routes and cannot be repaired after deployment. This requires a trusted deployment mistake.

**Description**

The constructor assigns _poolManager to the immutable poolManager without checking that it is nonzero or that it contains contract code. executeV4Route unconditionally calls poolManager.unlock and ABI-decodes its return value. A zero or non-contract address cannot provide the unlock result, and there is no setter or recovery path because the dependency is immutable.

**Impact**

A deployment with an invalid pool manager is permanently unable to execute any route, with no way to repair the deployed executor or recover its admitted role.

**Vulnerable code** (read from your files)

`AuctionArbExecutor.sol` lines 56-62

```solidity
   56      error OwnershipNotTransferable();
   57  
   58      constructor(IPoolManager _poolManager, address initialOwner) Ownable(initialOwner) { //@audit-ok
   59          poolManager = _poolManager;
   60      }
   61  
   62      /// @notice The admitted operator is bound to this instance for its lifetime (see contract docs).
```

**Exploit steps**

1. Deploy AuctionArbExecutor with address(0) or an EOA as _poolManager.
2. The owner calls executeV4Route with any otherwise valid route.
3. The external unlock call produces no valid ABI-encoded uint256 return value, so the call or decode reverts.
4. Because poolManager is immutable, every future route execution remains unusable.

---

<a id="f15"></a>

### 15. [LOW] AutoLend withdrawal re-enters using a stale price and tick

- **Location:** `AutoLend.sol:254-272 and AutoLend.sol:291-321`
- **Found by:** temporal_staleness#1
- **Judge's note:** 1 pass(es): temporal_staleness#1. Condition: The configured ERC4626 vault's redeem call changes the relevant pool price before AutoLend performs its re-entry. AutoLend caches price and tick before the arbitrary external redeem call and uses them for re-entry planning and liquidity sizing. A vault implementation that moves the pool can therefore cause an incorrect or reverting re-entry, but the condition depends on unusual external vault behavior.

**Description**

`withdraw` reads `sqrtPriceX96` and `currentTick` before calling the external ERC4626 vault's `redeem`. It then uses those cached values to choose the re-entry plan and calculate liquidity. An ERC4626 `redeem` call is arbitrary external code and can perform a pool swap or otherwise cause the relevant pool price to move before the position is re-entered.

**Impact**

The withdrawal can plan a one-sided re-entry for the wrong market state, calculate an invalid or excessive liquidity amount, and revert or re-enter with materially less liquidity than the redeemed assets support. This can repeatedly deny automated withdrawals while the position is eligible.

**Vulnerable code** (read from your files)

`AutoLend.sol` lines 252-274

```solidity
  252          int24 tickLower = positionInfo.tickLower();
  253          int24 tickUpper = positionInfo.tickUpper();
  254          (uint160 sqrtPriceX96, int24 currentTick,,) = StateLibrary.getSlot0(poolManager, PoolIdLibrary.toId(poolKey));
  255  
  256          bool isToken0Lent =
  257              _validateWithdrawTrigger(config, poolKey.currency0, state.lentToken, tickLower, tickUpper, currentTick);
  258  
  259          // A compliant ERC4626 vault may cap maxRedeem below the balance (withdrawal limit, cooldown,
  260          // queue). Redeem what it permits now and keep the rest custodied for a later withdraw or the
  261          // owner's forceExit instead of asking for everything and reverting (V4LE-96).
  262          uint256 sharesToRedeem = _redeemableShares(state);
  263          if (sharesToRedeem == 0) {
  264              revert NoRedeemableShares();
  265          }
  266          uint256 principalRedeemed = _principalFor(state, sharesToRedeem);
  267  
  268          // @custom:accepted-risk AUDIT-ACCEPTED-AUTOLEND-REDEEM-FLOOR
  269          // Standalone AutoLend withdraw accepts current ERC4626 redeem value without a
  270          // minimum-assets guard; operator/vault selection is trusted for this path.
  271          custodiedShares[state.vault] -= sharesToRedeem;
  272          uint256 redeemedAmount = IERC4626(state.vault).redeem(sharesToRedeem, address(this), address(this));
  273  
  274          if (params.rewardX64 > config.maxRewardX64) {
```

`AutoLend.sol` lines 289-323

```solidity
  289          }
  290  
  291          uint256 newTokenId;
  292          (bool addToExisting, int24 newLower, int24 newUpper) =
  293              AutoLendLib.planOneSidedReentry(currentTick, poolKey.tickSpacing, tickLower, tickUpper, isToken0Lent);
  294  
  295          if (addToExisting) {
  296              _handleApproval(permit2, isToken0Lent ? poolKey.currency0 : poolKey.currency1, redeemedAmount);
  297              _increaseLiquidityOnExisting(
  298                  params.tokenId,
  299                  poolKey,
  300                  positionInfo,
  301                  isToken0Lent ? redeemedAmount : 0,
  302                  isToken0Lent ? 0 : redeemedAmount,
  303                  sqrtPriceX96,
  304                  params.deadline,
  305                  params.hookData
  306              );
  307          } else {
  308              (newLower, newUpper) = _normalizeRange(newLower, newUpper, poolKey.tickSpacing);
  309              if (newLower >= newUpper) {
  310                  revert InvalidConfig();
  311              }
  312              _handleApproval(permit2, isToken0Lent ? poolKey.currency0 : poolKey.currency1, redeemedAmount);
  313              newTokenId = _mintOneSidedPosition(
  314                  poolKey,
  315                  newLower,
  316                  newUpper,
  317                  isToken0Lent ? redeemedAmount : 0,
  318                  isToken0Lent ? 0 : redeemedAmount,
  319                  sqrtPriceX96,
  320                  params.deadline,
  321                  params.hookData
  322              );
  323          }
```

**Exploit steps**

1. Configure AutoLend with an ERC4626 vault whose `redeem` implementation can execute a swap against the position's pool before returning.
2. Move the position into its withdrawal zone and call `withdraw`.
3. Allow the function to snapshot the pool price and tick at lines 254-255.
4. During `redeem`, move the pool price across the planned re-entry state or materially change it.
5. Observe that `AutoLendLib.planOneSidedReentry` and `_calculateLiquidity` still use the pre-redemption tick and price, causing an invalid/reverting re-entry or an incorrectly sized position.

---

<a id="f16"></a>

### 16. [LOW] Token-1 AutoLend withdrawal rejects the exact upper-zone boundary

- **Location:** `AutoLend.sol:484-500`
- **Found by:** edge_case_boundary#1
- **Judge's note:** 1 pass(es): edge_case_boundary#1. Condition: The current tick is exactly tickUpper plus the configured token-1 withdrawal zone. The token-1 withdrawal guard uses a rejecting >= comparison, so the exact boundary is treated as not ready while the token-0 path accepts its corresponding boundary. This causes a narrow, recoverable delay rather than fund loss.

**Description**

The token-1 withdrawal path reverts when currentTick >= tickUpper + upperTickZoneWithdraw. Consequently, the exact configured upper withdrawal boundary is treated as not ready. The token-0 path uses the opposite inequality and accepts its exact boundary (`currentTick >= tickLower - lowerTickZoneWithdraw`), and deposit treats the upper boundary as inclusive (`currentTick >= tickUpper + upperTickZone`).

**Impact**

An operator cannot withdraw a token-1-lent position at the exact upper withdrawal threshold. If price moves away immediately afterward, the position may remain outside the withdrawal zone and continue to be unavailable for re-entry until price returns, delaying access to the lent funds.

**Vulnerable code** (read from your files)

`AutoLend.sol` lines 482-502

```solidity
  482      }
  483  
  484      function _validateWithdrawTrigger( //@audit-ok
  485          PositionConfig memory config,
  486          Currency currency0,
  487          address lentToken,
  488          int24 tickLower,
  489          int24 tickUpper,
  490          int24 currentTick
  491      ) internal pure returns (bool isToken0Lent) {
  492          isToken0Lent = lentToken == Currency.unwrap(currency0);
  493          if (isToken0Lent) {
  494              if (currentTick < tickLower - config.lowerTickZoneWithdraw) {
  495                  revert NotReady();
  496              }
  497          } else if (currentTick >= tickUpper + config.upperTickZoneWithdraw) {
  498              revert NotReady();
  499          }
  500      }
  501  
  502      function _resolveAutoLendVault(Currency idleToken) internal view returns (IERC4626 lendVault) { //@audit-ok
```

**Exploit steps**

1. Deposit a position while it is above range so that token1 is recorded as the lent token.
2. Configure upperTickZoneWithdraw to N.
3. Move the pool tick to exactly tickUpper + N.
4. Call withdraw; _validateWithdrawTrigger reaches the token-1 branch and reverts with NotReady because the comparison uses >= instead of >.

---
