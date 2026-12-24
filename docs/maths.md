# Maths

Every formula in evobots, with a worked example, the function that implements it, and the test that checks it (`docs/design_spec.md` §14.2). The worked examples use the real numbers of [capital_sizing.md](capital_sizing.md). Each was reproduced from the downloaded MISO archive in round 21 ([data/claude_science_check.csv](data/claude_science_check.csv)).

Notation: W is equity (USD); b the daily risk budget (a fraction); L₉₉ the 1-in-100-day loss at full size (USD); D the operating day; x_t the full-size always-INC P&L on day t (USD; always-DEC is −x_t).

## 1. Capital and sizing

### 1.1 The sizing rule
s(D) = min(1, b · W(D−1) / L₉₉(D)), and s = 0 when L₉₉ is not yet available (warm-up).
- Full size is reached at C_full = L₉₉ / b.
- **Worked example:**
  - b = 0.02 and the full-sample L₉₉ = $27,897, so C_full = $1,394,850;
  - at W = $1.5M: s = min(1, 30,000 / 27,897) = 1;
  - at W = $250k: s = 5,000 / 27,897 = 0.1792.
- **Function:** `evobots.sizing.position_scale`; `CapitalSettings.full_size_capital_usd`.
- **Run as a doctest** (`pytest` collects the examples in this file):

  ```python
  >>> from evobots.sizing import position_scale
  >>> round(position_scale(250_000, 27_897, 0.02), 4)
  0.1792

  ```
- **Tests:** `tests/test_sizing.py::test_position_scale_rules`, `tests/test_calibration_tables.py::test_capital_sweep`.

### 1.2 Caps, footprint and benchmark P&L
- **Cap at hub h:** cap_h = round₀.₁( min(M, φ · median_h) ), with M = 5 MW and φ = 0.05. MISO's bid step is 0.1 MW; halves round up.
- **Footprint:** Σ_h cap_h × 24 MWh/day.
- **INC P&L of q MW in one hour:** q · (DA − RT).
- **Worked example:**
  - MS.HUB: min(5, 0.05 × 79.0) = 3.95 → 4.0 MW; every other hub gets 5 MW;
  - footprint (7 × 5 + 4) × 24 = **936 MWh/day**;
  - before MS.HUB existed (to 2017-11): 35 × 24 = 840.
- **Function:** `CapitalSettings.hub_caps_mw`, `CapitalSettings.full_size_mwh_per_day`, `evobots.calibration.full_size_benchmark_daily_pnl`.
- **Tests:** `tests/test_capital.py::test_full_size_is_936_not_960_mwh_per_day`, `::test_full_size_before_ms_hub_existed_is_840_mwh_per_day`, `::test_caps_are_five_mw_except_ms_hub`.

### 1.3 Collateral and the Virtual MWh Limit
- **Collateral** (Attachment L): L_MWh × max(MPD, 12) × VMEW, with VMEW = 2 days ([market_rules.md](market_rules.md) §4.1).
- **Limit the pledged credit supports:** L_MWh = c · C / (max(MPD, 12) · 2), where c is the credit share.
- **Worked example:**
  - 936 × 12 × 2 = **$22,464**;
  - with c = 0.25 and C = $1.5M: 375,000 / 24 = **15,625 MWh/day**, 16.7 × the footprint.
- **Function:** `CapitalSettings.virtual_mwh_limit`.
- **Tests:** `tests/test_capital.py::test_collateral_at_full_size_is_22464_usd`, `::test_virtual_mwh_limit_at_defaults_is_about_15600`.

### 1.4 The point-in-time 1-in-100-day loss
L₉₉(D) = max( Q₉₉(−x), Q₉₉(x) ) over x_t for t ∈ [D−6−364, D−6]. The window expands from the start; with fewer than 90 visible days, L₉₉ is undefined and s = 0.
- Q₉₉ is the 99th percentile with linear interpolation (NumPy's default; it reproduces Claude Science's values exactly).
- D−6 is the newest operating day whose final RT price is known at the decision on D−1 ([market_rules.md](market_rules.md) §2.2).
- **Worked example** (2019 cold-start sample):
  - the first estimate exists for D = 2019-04-06;
  - on Uri's worst day, D = 2021-02-18, L₉₉ = $12,261 (the storm is not yet visible);
  - on 2021-02-25 it is $18,777.
- **Function:** `evobots.sizing.trailing_p99_daily_loss`, `trailing_p99_series`.
- **Tests:** `tests/test_sizing.py::test_trailing_p99_equals_claude_science_on_every_day`, `::test_section_4b_table`, `::test_look_ahead_changing_the_five_newest_days_changes_nothing`, `::test_breach_rate_by_year_2015_2025`.

### 1.5 The worst k-day loss as a share of equity
worst = max over i of ( −Σ_{t=i}^{i+k−1} p_t ) / W_i, where p_t is the sized P&L and W_i the equity before day i; k = 20.
- **Worked example:** at C = $1.5M with point-in-time sizing, always-DEC, the run ending 2021-03-08 (Uri) costs **24.57 %** of equity. The headroom to a $1M floor is 33.3 %, so the default survives.
- **Function:** `evobots.sizing.worst_rolling_loss_fraction` with `simulate_benchmark_equity`.
- **Tests:** `tests/test_sizing.py::test_worst_20_day_loss_point_in_time`, `tests/test_calibration_tables.py::test_headroom_trailing`.

### 1.6 Fitness with and without storm days
F = ln(W_T / W_0) − r_f · T. Returns are r_t = p_t / W_{t−1}, compounded as W_t = W_{t−1}(1 + r_t), with r_t set to 0 on storm days; compounding stops when W falls to or below a floor, if one is set.
- **Worked example:**
  - a single −10 % day gives F = ln 0.9 = −0.1054;
  - always-INC at $1.5M with a $1M floor: F = 0.540, and 0.684 without storms (Uri +0.069, Elliott −0.212).
- **Function:** `evobots.storms.compounded_fitness`, `fitness_with_and_without_storms`.
- **Tests:** `tests/test_storms.py`.

### 1.7 Fixed costs per cleared MWh, and the capital they need
- **Cost per cleared MWh:** cost = F_fixed / (s · 936 · 365 · σ), where σ is the share of hub-hours with a cleared position.
- **Capital floor:** C_min = F_fixed · L₉₉ / (b · target · 936 · 365 · σ). It is infinite when even full size can't reach the target.
- **Worked example:**
  - F_fixed = $50,000 and σ = 1: 50,000 / 341,640 = **$0.146/MWh**;
  - C_min for $1/MWh: 50,000 × 27,897 / (0.02 × 341,640) = **$204,140**;
  - σ = 0.1 gives $1.46/MWh even at full size, so C_min is infinite.
- **Function:** `evobots.calibration.fixed_cost_usd_per_cleared_mwh`, `capital_floor_for_fixed_costs`.
- **Tests:** `tests/test_calibration_tables.py::test_fixed_cost_capital_floor`, `::test_capital_sweep`.

## 2. Why prices differ by location: the DC optimal power flow (O0)

Notation: buses n, lines l, generators k with marginal cost c_k ($/MWh) and capacity Ḡ_k (MW); demand d_n (MW); line limits F_l (MW); line reactances x_l. The walk-through is in [explanations/lmp_from_opf.md](explanations/lmp_from_opf.md).

### 2.1 Power transfer distribution factors
With a reference bus r, the DC power flow gives bus angles θ = B_r⁻¹ p, where B is the susceptance matrix (B_nn = Σ 1/x_l over the lines at n; B_nm = −1/x_l for the line n–m), with the reference row and column removed. The flow on line l from i to j is (θ_i − θ_j) / x_l. So PTDF[l, n] = (X[i, n] − X[j, n]) / x_l, with X = B_r⁻¹ padded with zeros at r.
- **Worked example:** a triangle A–B–C of equal reactances, reference C. 1 MW injected at A splits 2/3 on the direct line A–C and 1/3 on the path A–B–C. So the PTDFs of lines (A–B, A–C, B–C) are (1/3, 2/3, 1/3) for bus A and (−1/3, 1/3, 2/3) for bus B.
- **Function:** `evobots.orfe.dc_opf.ptdf_matrix`.
- **Tests:** the docstring example; `tests/test_dc_opf.py::test_ptdf_flows_satisfy_kirchhoff`.

### 2.2 The linear program and its duals
minimise Σ_k c_k g_k over 0 ≤ g_k ≤ Ḡ_k, subject to
- power balance: Σ_k g_k = Σ_n d_n, with dual λ;
- line limits: −F_l ≤ Σ_n PTDF[l, n] (G_n − d_n) ≤ F_l, with duals μ_l, where G_n is the output at bus n.

**LMP:** LMP_n = ∂cost/∂d_n = λ + Σ_l μ_l PTDF[l, n].
- With μ_l the signed dual of line l, λ is the **energy component**, the price at the reference bus.
- Σ_l μ_l PTDF[l, n] is the **congestion component**, MISO's MCC. It is zero at every bus when no line binds.
- The DC model is lossless, so there is no loss component (MLC).
- The LMPs do not depend on the reference bus. The split into energy and congestion does.

**Function:** `evobots.orfe.dc_opf.solve_dc_opf` (HiGHS through `scipy.optimize.linprog`; duals from its marginals).

### 2.3 Worked example (the three-bus network)
- **Network:**
  - generator at A: $20/MWh;
  - generator at B: $50/MWh;
  - load 150 MW at C;
  - limit 80 MW on line A–C.
- **Without the limit:** A would supply all 150 MW, sending 100 MW on A–C, so the limit binds.
- **Flow on A–C:** (2/3)g_A + (1/3)g_B = 50 + g_A/3 ≤ 80. So g_A = 90, g_B = 60, and the cost is 90·20 + 60·50 = **$4,800**.
- **Duals:** both generators are marginal, so
  - 20 = λ − μ·(2/3) and 50 = λ − μ·(1/3);
  - hence μ = 90 (the line's shadow price, $ per MW of extra limit) and λ = 80.
- **LMPs:**
  - **A: $20/MWh** (congestion −60);
  - **B: $50/MWh** (−30);
  - **C: $80/MWh** (0).
- **Check:** one more MW at C needs g_A = 89 and g_B = 62, so the cost rises by exactly $80. That is the price at C, above both generators' costs.
- **Run as a doctest:**

  ```python
  >>> from evobots.orfe.dc_opf import THREE_BUS_EXAMPLE, solve_dc_opf
  >>> result = solve_dc_opf(THREE_BUS_EXAMPLE)
  >>> [round(price, 2) for price in result["lmp_usd_per_mwh"]], round(result["total_cost_usd"])
  ([20.0, 50.0, 80.0], 4800)

  ```
- **Tests:** `tests/test_dc_opf.py`:
  - `::test_three_bus_hand_derivation`;
  - `::test_lmp_equals_cost_of_one_more_mw` (re-solves with +1 MW at each bus);
  - `::test_line_shadow_price_equals_saving_from_one_more_mw_of_limit`;
  - `::test_prices_do_not_depend_on_the_reference_bus`.

## 3. Data series

### 3.1 The risk-free rate from the 3-month Treasury bill
- **Quote:** FRED's DTB3 gives the bill's discount rate in percent (decided round 28); the reader stores it as a fraction d. A 91-day bill quoted at d costs P = 1 − d · 91/360 per dollar of face value.
- **Daily log return:** holding it to maturity earns r = −ln(P) / 91 per calendar day. In fitness (§10.2 of `docs/design_spec.md`), r_f T is the sum of r over the days of the window, each day using the newest quote visible at its decision time.
- **Worked example:** d = 0.05 (quoted 5.00 %):
  - P = 1 − 0.05 × 91/360 = 0.987361;
  - −ln P = 0.0127194, so r = 0.000139774 per day;
  - over 365 days, 5.1018 % continuously compounded.
- **Function:** `evobots.data.sources.series.daily_risk_free_log_return`.
- **Run as a doctest:**

  ```python
  >>> from evobots.data.sources.series import daily_risk_free_log_return
  >>> round(daily_risk_free_log_return(0.05) * 365, 6)
  0.051018

  ```
- **Test:** `tests/test_series.py::test_daily_risk_free_log_return_worked_example`.

### 3.2 Hub spread statistics: excess kurtosis
- **Formula:** for spreads s₁ … sₙ with mean s̄, central moments m₂ = Σ(sᵢ − s̄)²/n and m₄ = Σ(sᵢ − s̄)⁴/n, the moment estimate is g₂ = m₄/m₂² − 3, and the bias-corrected sample estimate is G₂ = ((n + 1) g₂ + 6)(n − 1) / ((n − 2)(n − 3)).
- **Which one `hub_price_stats.csv` uses:** G₂ (round 28). For ARKANSAS.HUB 2019-01-01 → 2025-09-21 (n = 58,944 hours): g₂ = 3,165.124 and G₂ = 3,165.393, the recorded value.
- **Worked example:** s = (5, −5, 0, 2, −2): s̄ = 0, m₂ = 58/5 = 11.6, m₄ = 1,282/5 = 256.4, so g₂ = 256.4/134.56 − 3 = −1.0945 and G₂ = ((6)(−1.0945) + 6)(4)/((3)(2)) = −0.3781.

  ```python
  >>> import numpy as np
  >>> from evobots.data.build import hub_price_statistics
  >>> statistics = hub_price_statistics(np.array([5.0, -5, 0, 2, -2]), np.zeros(5))
  >>> round(statistics["spread_excess_kurtosis"], 4)
  -0.3781

  ```
- **Function:** `evobots.data.build.hub_price_statistics`. **Check:** `evobots data build --stage A` compares all 176 values with the recorded file.

## 4. The market simulator (M3)

Notation: for trader k, day D, hour h and location n: side σ ∈ {+1 DEC, −1 INC, 0}, limit b, full-size power m (MW), position scale s, DA price P^DA, RT price P^RT.

### 4.1 Clearing and P&L
- **Cleared:** c = 1 when σ = +1 and P^DA ≤ b, or σ = −1 and P^DA ≥ b; else 0. Hours without both prices don't trade.
- **Power bid:** q = ⌊10 · s · m⌋ / 10 MW (MISO's 0.1 MW step; below it is no bid).
- **Gross P&L:** Σ_{h,n} c · σ · q · (P^RT − P^DA). DEC earns RT − DA, INC earns DA − RT.
- **Function:** `evobots.simulate.settlement.settle` (fast) and `settle_reference` (readable).
- **Tests:** `tests/test_settlement.py::test_fast_kernel_agrees_with_reference`, `::test_simulator_equals_the_calibrated_sizing_module`, `::test_real_benchmarks_reproduce_capital_sizing` (worst days $492,173 and $176,554; storm fitness 0.540 and −0.411).

### 4.2 Fees with MISO's netting
With net(n, h) = Σ cleared DEC MW − Σ cleared INC MW at node n:
- admin = r_A · Σ_n |net(n, h)|; DA RSG = r_D · Σ_n max(net, 0); DDC = r_R(h) · max(−Σ_n net, 0) ([market_rules.md](market_rules.md) §3.2).
- **Worked example** (rates of 2024, estimates: r_A = $0.0902, r_D = $0.05, r_R = $0.11): 2 MW DEC at one hub and 5 MW INC at another in one hour pays 0.0902 × 7 + 0.05 × 2 + 0.11 × 3 = **$1.0614**. In 2010 (r_R = $1.80) the same hour pays **$6.1314**.

  ```python
  >>> import datetime
  >>> from evobots.simulate.fees import CostTable, hourly_fees_usd
  >>> table = CostTable.estimates()
  >>> round(hourly_fees_usd([2.0, -5.0], table.rates_for_day(datetime.date(2024, 1, 1))), 4)
  1.0614
  >>> round(hourly_fees_usd([2.0, -5.0], table.rates_for_day(datetime.date(2010, 6, 1))), 4)
  6.1314

  ```
- **Function:** `evobots.simulate.fees.hourly_fees_usd`, `CostTable`. **Test:** `tests/test_settlement.py::test_fee_netting_matches_the_rules`.

### 4.3 Daily limits: the trader's cap and the Virtual MWh Limit
The scale is cut so that submitted MWh (cleared or not) stay within both limits:
s' = s · min(1, cap_k / (s · Σ m), c · W / (MPD · 2) / (s · Σ m)).
- **Worked example:** W = $10,000, credit share c = 0.25, MPD $12: the limit is 2,500 / 24 = 104.2 MWh. Bidding 5 MW at 192 hub-hours (960 MWh) at s = 1 is cut to 0.5425 MW per bid, rounded down to **0.5 MW**, so **96 MWh** are submitted.
- **Test:** `tests/test_settlement.py::test_credit_limit_cuts_bids_instead_of_refusing_them`.

### 4.4 Death: out of money (L0)
Dead from the day equity ≤ 0.1 MW × MPD × 2 days = **$2.40** (at the $12 floor): it can no longer post the smallest bid's collateral. Equity then stays frozen.
- **Function:** `AccountRules.out_of_money_equity_usd`. **Test:** `tests/test_settlement.py::test_out_of_money_death_freezes_the_account`.

## 5. Career model and fitness (M5, O6)

### 5.1 Fitness
F = E[ln(W_τ/W₀) − r_f·τ] − μ·size, with τ the end of the career (window end, a hard stop, or an L3 quit), r_f the FRED DTB3 log return per day summed over the days traded, and μ = 0.002 per tree node. With L3 on: E = Σ_m S_{m−1} h_m g_m + S_M g_M, where g_m is the excess log growth to month m and S_m = Π_{j≤m}(1 − h_j).
- **Worked example:** a trader with 3 nodes ending at W_T = $1.65M from $1.5M, r_f = 0, no L3: F = ln(1.1) − 0.006 = **0.0893**.
- **Function:** `evobots.career.model.apply_career`. **Tests:** `tests/test_career.py::test_default_career_is_out_of_money_only`, `::test_fitness_is_deterministic_with_the_quit_hazard`.

### 5.2 L3 quit hazard, fitted by simulated moments
h_m = logistic(β₀ + β₁·cum + β₂·r6 + β₃·dd + β₄·age). β₂ = −1, β₃ = 1 and β₄ = −0.3 per year are assumptions (three moments cannot identify five coefficients). β₀ and β₁ minimise Σ_k (S̄(12k) − target_k)² for targets 44 %, 24 % and 15 % (Barber et al. 2020), with bootstrap standard errors.
- **Function:** `evobots.career.hazard.fit_quit_hazard`. **Test:** `tests/test_career.py::test_quit_hazard_reproduces_the_survival_targets` (within 2.5 points on a simulated losing population).

### 5.3 L4: Page's CUSUM and its average run length
S_m = max(0, S_{m−1} + k − z_m), signal when S_m > h, with z the standardised monthly excess return over (r_f + fixed costs ÷ capital). Siegmund: ARL ≈ (e^{−2Δb} + 2Δb − 1)/(2Δ²), Δ = k − μ, b = h + 1.166 (b² when Δ = 0).
- **Worked example:** k = 0.5, h = 4: ARL 338 months while the edge is a full standard deviation (μ = 1), and 8.3 months once it is gone (μ = 0). 3,000 simulated careers per case agree within 6 %.

  ```python
  >>> from evobots.career.sequential import siegmund_average_run_length
  >>> round(siegmund_average_run_length(1.0, 0.5, 4.0)), round(siegmund_average_run_length(0.0, 0.5, 4.0), 1)
  (338, 8.3)

  ```
- **Threshold chosen for one false retirement per 10 years (ARL 120 months) when the edge is intact,** and the detection delay once it is gone:

  | Edge (σ per month) | k | h | Delay (months) |
  |---|---|---|---|
  | 0.25 | 0.25 | 9.79 | 35.9 |
  | 0.25 | 0.50 | 30.83 | 62.0 |
  | 0.50 | 0.25 | 4.72 | 16.0 |
  | 0.50 | 0.50 | 9.79 | 19.9 |
  | 1.00 | 0.25 | 2.13 | 6.7 |
  | 1.00 | 0.50 | 3.01 | 6.4 |

  A small edge takes years to tell apart from none: the honest consequence of monthly data. The L4 default (k = 0.5, h = 5) is a documented choice, off unless switched on.
- **Function:** `evobots.career.sequential` (CUSUM, Siegmund, simulation, Shiryaev–Roberts, Bayesian online change-point detection). **Tests:** `tests/test_career.py::test_siegmund_approximation_matches_simulation`, `::test_cusum_and_shiryaev_roberts_detect_a_lost_edge`, `::test_bocpd_puts_the_change_where_it_happened`.

### 5.4 Quitting as optimal stopping
V_n(m) = max(0, m + E[V_{n+1}(m′)]), m′ ~ N(m, s_n² − s_{n+1}²), s_n² = 1/(1/s₀² + n/σ²). The trader stops when its posterior mean edge falls below the threshold b_n.
- **Worked example:** with two months left, b₀ solves m + mΦ(m/√v) + √v φ(m/√v) = 0. With one month left, b = 0.
- **Function:** `evobots.career.stopping.stopping_thresholds`. **Test:** `tests/test_career.py::test_stopping_threshold_against_a_two_month_hand_solution`.

### 5.5 Survival of careers
Kaplan–Meier S(t) = Π(1 − d_i/n_i), Greenwood variance; Cox h(t|x) = h₀(t)e^{βx} (Breslow partial likelihood, Newton–Raphson); Schoenfeld-residual check of proportional hazards.
- **Worked example:** durations 2, 3, 3⁺, 5, 6⁺, 6 give S = 0.833, 0.667, 0.444, 0.222.
- **Function:** `evobots.career.survival`. **Tests:** `tests/test_career.py::test_kaplan_meier_and_greenwood_by_hand`, `::test_cox_recovers_a_known_coefficient`.

## 6. The deployment gates and inference (M7, O7)

### 6.1 Expected maximum Sharpe ratio, deflated Sharpe ratio and MinBTL
- E[max of N unskilled trials] = σ((1 − γ)Φ⁻¹(1 − 1/N) + γΦ⁻¹(1 − 1/(Ne))), γ = 0.5772.
- DSR = Φ((ŜR − SR₀)√(T − 1) / √(1 − γ₃ŜR + (γ₄ − 1)ŜR²/4)), with SR₀ the expected maximum for the effective trials and per-day σ = √(1/(T − 1)) (the null; round 37).
- MinBTL = (E[max of N] / SR)² years for annual SR.
- **Worked example:** N = 100 gives E[max] = 2.531σ. At annual SR = 1, 45 trials need **5.0 years**, the figure of §12.3.

  ```python
  >>> from evobots.assess.statistics import expected_maximum_sharpe, minimum_backtest_length_years
  >>> round(float(expected_maximum_sharpe(1.0, 100)), 3), round(float(minimum_backtest_length_years(1.0, 45)), 1)
  (2.531, 5.0)

  ```
- **Function:** `evobots.assess.statistics`. **Test:** doctests there; `tests/test_report_card.py`.

### 6.2 Effective number of trials
N_eff = (Σλ)²/Σλ² × distinct behaviours ÷ reservoir size, with λ the eigenvalues of the correlation matrix of a reservoir of the run's daily P&L streams. Identical streams give a ratio of 1; independent ones give the number of streams.
- **Function:** `evobots.qd.gates.effective_trials`.

### 6.3 Stationary bootstrap and its block length
Blocks start at random positions; their lengths are geometric with mean b. b comes from the automatic rule of Politis & White (2004, corrected 2009): b = (2Ĝ²/D̂)^{1/3} n^{1/3}, with flat-top lag-window estimates of Ĝ = Σ|k|γ(k) and the spectral sum.
- **Worked example:** for an AR(1) series with φ = 0.7 and n = 3,000, b ≈ 34 days; for white noise, b = 1.
- **Function:** `evobots.assess.statistics.politis_white_block_length`, `stationary_bootstrap_indices`.

### 6.4 Probability of backtest overfitting (CSCV)
Split the days into S = 8 blocks. For each of the C(8, 4) = 70 ways to train on half of them, take the in-sample best by Sharpe and find its out-of-sample relative rank ω. The logit is λ = ln(ω/(1 − ω)), and PBO = P(λ ≤ 0).
- **Function:** `evobots.assess.statistics.probability_of_backtest_overfitting`.

### 6.5 Reality Check, SPA, Romano–Wolf, model confidence set, power
- **Reality Check:** V = max_k √T·d̄_k against the bootstrap of max_k √T(d̄*_k − d̄_k).
- **SPA:** studentised; strategies far below the benchmark are recentred to 0 rather than d̄_k.
- **Romano–Wolf step-down:** adjusted p-values by sequentially removing the strongest rejections.
- **Model confidence set:** eliminate the worst model by T_max until the equal-performance hypothesis is not rejected at α = 0.10.
- **Smallest detectable annual Sharpe:** (z₀.₉₅ + z₀.₈₀)/√years, plus E[max of N]/√years for N trials.
- **Worked example:** with one trial and 20.5 years, **0.549**. The project's whole history can only reliably detect a strategy with an annual Sharpe above about 0.55, before any search.

  ```python
  >>> from evobots.assess.inference import minimum_detectable_sharpe
  >>> round(minimum_detectable_sharpe(years=20.5), 3)
  0.549

  ```
- **Function:** `evobots.assess.inference`.

## 7. The ORFE track (O1–O5, O8, O9 and the leaderboard)

Results of every section: [orfe_report/report.md](orfe_report/report.md), computed by `tools/build_orfe_results.py` into [data/orfe/](data/orfe/).

### 7.1 Scenarios (O1) and how they are scored
- **Stationary block bootstrap:** whole visible days (spreads up to D − 6) resampled in blocks of geometric length with the Politis–White mean (§6.3).
- **Regime model:** a two-state hidden Markov chain on the daily mean spread m_t with Student-t emissions, ν = 4: m_t | (state j) ~ μ_j + σ_j·t_ν. It is fitted by EM, writing t_ν as a normal scale mixture (weights w_t = (ν + 1)/(ν + z_t²)).
- **Mean-reverting jumps (levels):** P_{t+1} − P_t = κ(θ − P_t) + σε_t + J_t, fitted by least squares on the AR(1) form P_{t+1} = a + b·P_t + residual, so κ = 1 − b (per day) and θ = a/κ; residuals beyond 3 standard deviations are the jumps: J_t ~ Bernoulli(their share) × Normal(their mean, their deviation); σ is the deviation of the rest. Each hour adds its average shape.
- **Analogue days:** the K visible days nearest tomorrow in standardised (forecast high, gas price, month) space.
- **CRPS of an ensemble** x₁…x_K against the outcome y: CRPS = (1/K)Σ|x_k − y| − (1/(2K²))Σ_{j,k}|x_j − x_k|. For one member it is the absolute error.
- **Pinball loss at quantile τ:** max(τ(y − q_τ), (τ − 1)(y − q_τ)), with q_τ the ensemble's τ-quantile, averaged over τ ∈ {0.1, 0.5, 0.9}.
- **Function:** `evobots.orfe.scenarios`. **Tests:** `tests/test_orfe.py::test_scenarios_see_nothing_after_the_newest_visible_day`, `::test_regime_model_recovers_two_scales`, `::test_crps_of_a_point_ensemble_is_the_absolute_error`.

### 7.2 The mean-CVaR bidder, the perfect-foresight bound and DPDS (O2)
- **Sample-average LP** over K scenarios of the gain g = RT − DA (Rockafellar & Uryasev 2000):

  max (1/K)Σ_k π_k − λ·[ζ + (1/((1 − α)K))Σ_k u_k]
  subject to u_k ≥ −π_k − ζ, u_k ≥ 0, π_k = Σ_{h,n}(q⁺ − q⁻)g_{k,h,n} − f·Σ(q⁺ + q⁻), 0 ≤ q± ≤ cap_n, Σ(q⁺ + q⁻) ≤ the daily MWh limit.
- **Perfect foresight:** the same LP with the realised day as its only scenario; an upper bound.
- **DPDS** (Baltaoglu, Tong & Zhao 2018): for each option k (hub, hour, side), the translated bid x′ clears when x′ ≥ λ′ and pays π′ − λ′. The empirical payoff r̄_k(x′) = (1/t)Σ_s (π′_s − λ′_s)·1{x′ ≥ λ′_s} is a step function. The budget B is spread by dynamic programming on the grid {0, B/α, …, B}: V_k(b) = max_{x ≤ b} r̄_k(x) + V_{k−1}(b − x). The risk-averse variant maximises r̄_k − ρ·(sample variance).
- **Function:** `evobots.orfe.optimizer`. **Tests:** `tests/test_orfe.py::test_mean_cvar_lp_matches_brute_force`, `::test_dpds_budget_allocation_matches_brute_force`, `::test_perfect_foresight_is_an_upper_bound`.

### 7.3 Portfolios of elites (O3)
With R the (T × m) matrix of the elites' daily returns and w ≥ 0, Σw = 1:
- **mean-CVaR:** max mean(Rw) − λ·CVaR_α(−Rw), the LP of 7.2 with returns for gains;
- **mean-variance:** max mean(Rw) − (γ/2)·wᵀΣw;
- **growth-optimal:** max Σ_t ln(1 + R_t·w); **fractional Kelly** puts the share f of it in the elites and 1 − f in cash. For one asset with mean μ and variance σ², w ≈ μ/σ²;
- **risk parity:** w_i(Σw)_i equal for every i;
- **why the caps still hold:** |Σ_i w_i q_i| ≤ Σ_i w_i|q_i| ≤ cap.
- **Function:** `evobots.orfe.portfolio`. **Tests:** `tests/test_orfe.py::test_portfolio_models_agree_on_small_cases`, `::test_growth_optimal_weight_matches_kelly_for_one_asset`.

### 7.4 The battery (O4)
- **Dynamics:** e_{t+1} = e_t + η_c·c_t − d_t/η_d, 0 ≤ e_t ≤ E, 0 ≤ c_t, d_t ≤ P, with η_c = η_d = √0.82.
- **Revenue of a day:** Σ_t p_t(d_t − c_t) − κΣ_t(c_t + d_t), plus the end-of-day energy settled at the day's mean price p̄: a surplus Δ = e_24 − e_0 > 0 earns Δ·p̄·η_d, a deficit costs |Δ|·p̄/η_c. Without it a policy that ends the day emptier than it started is paid for energy it never bought, and could beat the perfect-foresight bound.
- **Stochastic DP:** V_t(e) = E_p[max_{c,d} p(d − c) − κ(c + d) + V_{t+1}(e′)] on a grid of states, with V_24 the end-of-day settlement value.
- **Bound ratio** of a policy: its revenue ÷ the perfect-foresight revenue over the same days.
- **Worked example** (`schedule_lp` docstring): prices 10, 50, 30, a 1 MW / 1 MWh lossless battery starting empty: charge at 10, sell at 50, revenue $40.
- **Function:** `evobots.orfe.battery`. **Tests:** `tests/test_orfe.py::test_battery_lp_matches_a_hand_solved_three_hours`, `::test_exclusive_milp_and_lp_differ_only_when_prices_turn_negative`, `::test_dynamic_program_agrees_with_brute_force_on_a_tiny_grid`.

### 7.5 Value at risk, expected shortfall and their backtests (O5)
- **EVT peaks over threshold:** above u (the 90th percentile of losses), excesses follow a generalised Pareto(ξ, β). With N_u exceedances of n: VaR_p = u + (β/ξ)[((n/N_u)(1 − p))^{−ξ} − 1] and ES_p = (VaR_p + β − ξu)/(1 − ξ).
- **GARCH(1,1) filtered historical simulation:** σ²_t = ω + αL²_{t−1} + βσ²_{t−1}; VaR = σ̂_{t+1}·quantile_p(L_s/σ_s).
- **Cornish–Fisher:** z_CF = z + (z² − 1)S/6 + (z³ − 3z)K/24 − (2z³ − 5z)S²/36, with S the skewness and K the excess kurtosis. It stops being monotone in z at extreme K; the 2022–2025 failure in the results is that breakdown.
- **Kupiec:** LR = −2 ln[(1 − p)^{T−x}p^x / ((1 − x/T)^{T−x}(x/T)^x)] ~ χ²₁, with x breaches in T days.
- **Christoffersen independence:** a likelihood ratio of a two-state Markov chain of breaches against independence, χ²₁. Conditional coverage adds Kupiec, χ²₂.
- **Acerbi–Székely Z₂:** Z₂ = Σ_t L_t·1{L_t > VaR_t}/(T(1 − p)·ES_t) − 1, with losses positive. It is near 0 when VaR and ES are right, positive when the tail beyond VaR is worse than forecast, and −1 with no breach. Its significance is one-sided: the share of statistics simulated under the forecast tail (breaches at rate 1 − p, each VaR plus an exponential excess of mean ES − VaR) at least as large as the observed one, so a small value means the tail is under-forecast. Days without a finite VaR and a finite, positive ES are left out (an EVT tail with shape ≥ 1 has no finite ES). The direction was corrected in round 43; before, the lower-tail share was reported.
- **Worked example:** 2 breaches in 100 days at p = 0.01 give Kupiec significance 0.376 (the `risk` module doctest).
- **Function:** `evobots.orfe.risk`. **Tests:** `tests/test_orfe.py::test_kupiec_and_estimators_on_normal_losses`, `::test_shortfall_test_rejects_an_under_forecast_tail_and_only_that`, `::test_evt_tail_on_pareto_losses`.

### 7.6 The search as an OR problem (O8)
- **Successive halving:** at each rung keep ⌈η⁻¹·n⌉ candidates; cost = Σ_rungs n_r × fidelity_r (trader-years).
- **OCBA** (Chen et al. 2000): for non-best i, j, N_i/N_j = (σ_i/δ_i)²/(σ_j/δ_j)², δ the gap to the best b; N_b = σ_b·√(Σ_{i≠b} N_i²/σ_i²).
- **NSGA-II:** fast non-dominated sorting, then crowding distance d_i = Σ_objectives (f_{i+1} − f_{i−1})/(f_max − f_min) inside a front; (μ + μ) survival by (rank, −distance).
- **Hypervolume** against a reference point r: the Monte Carlo share of the box [r, max] dominated by the front, times its volume.
- **CMA-ES** (Hansen 2016): rank-one and rank-μ covariance updates with cumulative step-size adaptation.
- **Function:** `evobots.orfe.search_or`. **Tests:** `tests/test_orfe.py::test_ocba_picks_the_best_more_often_than_equal_allocation`, `::test_cma_es_minimises_rosenbrock`, `::test_nsga2_returns_a_spread_non_dominated_front`, `::test_successive_halving_counts_cost`.

### 7.7 Price impact (O9)
- **Regression with hub × hour fixed effects:** s_{h,d,t} = a_{h,t} + β·net_{h,d,t} + ε, estimated on values demeaned within each (hub, hour); net = DEC − INC cleared MW. Standard errors are clustered by day, with a bootstrap over days for the interval.
- **Implied spread change** of our own position of q MW: β·q. Under linear impact its cost is β·q² per hub-hour, which `AccountRules.price_impact_usd_per_mwh_per_mw` charges in a sensitivity run.
- **Worked example:** β = −0.00077 $/MWh per MW (obs.) and q = 5 MW give −0.004 $/MWh.
- **Function:** `evobots.orfe.price_impact`. **Test:** its doctest (a planted β is recovered within 3 clustered standard errors).

### 7.8 Stage D groups (M8)
Spearman correlation ρ of the daily mean spreads over the 365 visible days before a year; average-linkage clustering on 1 − ρ, cut at 0.25; one representative per group of at least 2 (a trading hub if there is one, else last year's representative, else the medoid argmax_i mean_j ρ_ij).
- **Function:** `evobots.data.clusters`. **Test:** `tests/test_scale_up.py::test_clusters_find_the_groups_point_in_time_and_prefer_hubs`.

## 8. The public-policy track (P2: collateral as a risk model)

Results: [policy/credit_laboratory.md](policy/credit_laboratory.md), computed by `evobots policy credit` into [data/policy/credit.json](data/policy/credit.json).

- **Exposure blocks:** a trader's study days are cut into consecutive blocks b of W days, with W = VMEW = 2 under the tariff. A final partial block is dropped, and so is a block without bids.
- **Collateral:** C_b = max_{d∈b} M_d × MPD_b × W, with M_d the MWh submitted on day d (what the Virtual MWh Limit counts) and MPD_b the MPD in force on the block's first day.
- **Loss and breach:** L_b = −Σ_{d∈b} π_d, with π_d the day's P&L after fees. A breach is 1{L_b > C_b}. The breach rate is tested against 1 − 0.99 by Kupiec and Christoffersen (§7.5).
- **Unsecured loss:** U_b(K) = max(0, L_b − C_b − K), with K the trader's other loss-absorbing capital (0, or the $1M net-worth route). It is reported per year and per GWh submitted.
- **Risk-based MPD:**
  - **Reference losses:** each reference position j is INC or DEC at one hub, with daily loss per MWh ℓ_{j,d} = ±mean_h(RT − DA) over the day's hours with both prices.
  - **Rolling block losses:** S_{j,t} = Σ_{k=0}^{W−1} ℓ_{j,t−k}.
  - **The MPD:** MPD = max(floor, max_j Q_q(S_j) / W), where Q_q(S_j) is the q-quantile of S_{j,t} over the estimation window.
  - **The window, reset yearly:** blocks ending April 1 of year Y−1 … March 31 of year Y, applied May 1 of year Y … April 30 of year Y+1.
  - **The window, updated daily:** blocks ending d − 6 − 364 … d − 6.
  - **The tail forecast,** per MWh-day: ES = mean{S_{j*,t} ≥ Q_q(S_{j*})} / W, for j* the position that sets the MPD.
- **Acerbi–Székely Z₂** for a risk-based rule: Z₂ = Σ_b L_b·1{L_b > C_b}/(B(1 − q)·ES_b) − 1, with ES_b = M_b × ES × W. It is positive when losses beyond the collateral are worse than forecast. The laboratory's significance is the share of simulated statistics at least as large.
- **Procyclicality:** max_d MPD_d / MPD_{d−30}.
- **Frontier:** with c the mean of C_b / max_d M_d (collateral per MWh of limit) and u the unsecured loss per GWh, a rule r is efficient when no rule s has c_s ≤ c_r and u_s ≤ u_r, one of them strictly.
- **Worked example** (the module doctest):
  - Setup: daily P&L −10, −40, +5, −100 on 1 MWh a day, at $12 × 2 days.
  - Collateral: C = $24 in each block.
  - Losses: L = 50 and 95, so both blocks breach.
  - Unsecured: U(0) = 26 and 71; U(60) = 0 and 11.
- **Function:** `evobots.policy.credit_laboratory`. **Tests:** `tests/test_credit_laboratory.py::test_blocks_breaches_and_unsecured_losses_by_hand`, `::test_todays_rule_reproduces_the_simulators_collateral`, `::test_risk_based_mpd_is_point_in_time`, `::test_annual_reset_holds_from_may_to_april_and_floors_apply`, `::test_a_higher_floor_asks_more_and_leaves_less_unsecured`.

## 9. Crowding among evolved traders (P8)

Results: [policy/crowding.md](policy/crowding.md), computed by `evobots policy crowding` into [data/policy/crowding.json](data/policy/crowding.json).

- **Populations.** One run selects on data up to its last window. Three populations of the same size N come from it:
  - the **archive**: one elite per map cell;
  - the **profit-ranked** traders: the highest fitness on the final training window, one per behaviour id;
  - **random** traders.

  Each trader is settled alone over the test period: the days after the last window, through 2025-09-21. Its daily P&L is π_{i,d}, and its net cleared position is n_{i,d} = DEC MWh − INC MWh.
- **Mean pairwise correlation:** ρ̄ = (Σ_{i≠j} ρ_ij) / (N_a(N_a − 1)) over the N_a traders whose P&L varies.
- **Independent strategies:** N_eff = (Σλ)² / Σλ², with λ the eigenvalues of the P&L correlation matrix (`assess.statistics.effective_trial_count`). It is reported as N_eff / N_a: 1 when all are uncorrelated, 1/N_a when all are identical.
- **Herding:** H = mean_d |Σ_i sign n_{i,d}| / #{i : n_{i,d} ≠ 0}, over days with at least 5 traders holding a position. It is 1 when everyone is on the same side, and about √(2/(πk)) for k independent coin-flip sides.
- **Co-crash:** W_i is the set of trader i's worst ⌈0.01·T⌉ days. The measure is max_d #{i : d ∈ W_i} / N_a. Independence gives about 1 %.
- **Co-breach:** the largest share, over 2-day blocks, of active traders whose block loss exceeds $12 × max MWh × 2 (§8).
- **Tail concentration:** C = −min_d Σ_i π_{i,d} / Σ_i (−min_d π_{i,d}). It is 1 when every trader's worst day is the same day.
- **Inference:** the difference D = measure(profit-ranked) − measure(archive) is recomputed on stationary-bootstrap resamples of the test days. Both populations use the same resampled days, with the Politis–White mean block length on the populations' mean P&L. The 5th and 95th percentiles of D give the 90 % interval.
- **Worked example** (the module doctest): four identical traders and one mirror image give N_eff = 25/25 = 1, so N_eff / N_a = 0.2, and herding |4 − 1| / 5 = 0.6.
- **Function:** `evobots.policy.crowding`. **Tests:** `tests/test_crowding.py::test_identical_traders_are_fully_crowded`, `::test_independent_traders_are_not`, `::test_half_long_half_short_every_day_is_no_herding`, `::test_simultaneous_breach_counts_collateral_breaches_in_one_block`, `::test_bootstrap_separates_crowded_from_independent`.

## 10. Margin dampeners (P9)

Results: [policy/margin_dampeners.md](policy/margin_dampeners.md), computed by `evobots policy margin` into [data/policy/margin.json](data/policy/margin.json).

- **Base model:** B_d = max(floor, max_j Q_0.99(S_j over blocks ending d − 6 − 364 … d − 6) / W), the daily risk-based MPD of §8. A rule's `lookback_days` sets the window: 365 here, 3,650 for the ten-year rules.
- **(a) Buffer** (Article 28(1)(a)): M_d = max(B_d, min((1 + b)·B_d, g·M_{d−1})), with b = 0.25 and g = (1 + b)^{1/30}. The buffer absorbs a rise until M_d reaches B_d, then refills by at most g per day.
- **(b) Stressed weighting** (Article 28(1)(b)): M_d = (1 − w)·B_d + w·max_{t≤d} B_t, with w = 0.25.
- **(c) Ten-year floor** (Article 28(1)(c)): M_d = max(B_d, B_d^{10y}), with B^{10y} the same quantile over ten years of visible blocks.
- **Ten-year yearly rule:** the §8 yearly reset with the estimation window April 1 of year Y − 10 to March 31 of year Y, applied May 1 of year Y to April 30 of year Y + 1.
- **Peak-to-trough:** max_d M_d / min_d M_d.
- **n-day procyclicality:** max_d M_d / M_{d−n}, for n = 1, 5 and 30.
- **Call after a shock** [f, l]: M_{l+5} / M_{f−1}.
- **Largest 30-day call:** 936 MWh × W × max_d (M_d − M_{d−30}), in USD for a full-size trader.
- **Frontier:** a rule is efficient when no other rule has a lower or equal breach rate, largest 30-day rise and collateral per MWh of limit, with at least one strictly lower.
- **Worked example** (the module doctest):
  - **Buffer:** a base of 10, 10, 30, 30, 30 with a 2-day refill gives 12.5, 12.5, 30, 33.54 and 37.5. The rise is absorbed in part, then the buffer refills.
  - **Stressed weighting:** a base of 10, 30, 10, 10 gives 10, 30, 15 and 15.
- **Function:** `evobots.policy.margin_dampeners`. **Tests:** `tests/test_margin_dampeners.py::test_buffer_absorbs_a_small_rise_and_only_part_of_a_large_one`, `::test_stressed_weight_and_floor`, `::test_procyclicality_measures_by_hand`, `::test_every_dampened_margin_is_point_in_time`, `::test_the_ten_year_yearly_rule_resets_only_on_may_first`.

## 11. Cover 2 (P10)

Results: [policy/cover_two.md](policy/cover_two.md), computed by `evobots policy cover2` into [data/policy/cover2.json](data/policy/cover2.json).

- **Exposure:** E_{i,b} = max(0, L_{i,b} − C_{i,b}) for member i in 2-day block b, with L and C as in §8. A block without bids has E = 0.
- **Funds sized on the sizing blocks S:** with E_{(1),b} ≥ E_{(2),b} ≥ … the exposures of block b in decreasing order,
  - Cover 1 = max_{b∈S} E_{(1),b};
  - Cover 2 = max_{b∈S} (E_{(1),b} + E_{(2),b});
  - cover-all = max_{b∈S} Σ_i E_{i,b}.
- **Test on the unseen blocks T:**
  - the realised mutualised loss is R_b = Σ_i E_{i,b};
  - the worst block is b* = argmax_{b∈T} R_b;
  - the multiple is M = R_{b*} / Cover 2.
- **Decomposition:** M = severity × breadth, with severity = (E_{(1),b*} + E_{(2),b*}) / Cover 2 and breadth = R_{b*} / (E_{(1),b*} + E_{(2),b*}).
- **The boundary:** sizing blocks end on or before the run's last seen day, and test blocks start after it. A block that straddles the boundary is dropped.
- **Worked example** (the `stress_outcome` doctest):
  - Setup: a Cover 2 fund of 10; the storm block has exposures 30, 20, 20 and 10.
  - The multiple is M = 80 / 10 = 8.
  - Severity = (30 + 20) / 10 = 5, and breadth = 80 / 50 = 1.6.
- **Function:** `evobots.policy.cover_two`. **Tests:** `tests/test_cover_two.py::test_exposures_are_losses_beyond_collateral`, `::test_funds_and_their_scenarios`, `::test_the_multiple_splits_into_severity_and_breadth`, `::test_sizing_sees_only_seen_days_and_the_test_only_unseen_ones`.

## 12. Limits to arbitrage by RSG regime (P1)

Results: [policy/arbitrage_regimes.md](policy/arbitrage_regimes.md), computed by `evobots policy arbitrage` into [data/policy/arbitrage.json](data/policy/arbitrage.json).

- **Regimes** r ∈ {0, 1, 2}: no RSG on virtuals (2005-04-01 → 2008-10-31), high RSG (2008-11-01 → 2011-03-31), reformed RSG (2011-04-01 → 2025-09-21). Each has estimated rates (§4, `simulate.fees`): DDC_r = $0, $1.80, $0.11/MWh; DA RSG_r = $0, $0.05, $0.05/MWh; administration a = $0.0902/MWh.
- **The premium:** π_d = mean over hours h and hubs k ∈ {Illinois, Michigan, Minnesota} of DA_{d,h,k} − RT_{d,h,k}; the absolute spread |π|_d uses |DA − RT| inside the mean. Weekly means y_w over consecutive 7-day blocks.
- **What a constant position keeps after fees** in regime r: INC (virtual supply) π̄_r − a − DDC_r; DEC (virtual demand) −π̄_r − a − DA RSG_r.
- **Regime regression:** y_w = Σ_r α_r·1[w ∈ r] + Σ_c δ_c·1[w ≥ t_c] + x_wᵀβ + ε_w, with the confounder steps t_c (MISO South 2013-12-19, extended LMP 2015-03-01, bid deadline 2016-11-05) and the centred controls x_w (log Henry Hub gas, the mean over the hubs of |(forecast high + low)/2 − 65 °F| issued on D−1, eleven month indicators). α_r is regime r's level at mean controls with every step off. Standard errors: Newey–West, Bartlett kernel, ⌊4(T/100)^{2/9}⌋ lags.
- **Break dates** (Bai & Perron 1998, 2003; partial structural change): y_w = μ_j + x_wᵀβ + ε_w for w in segment j = 0 … m, β common. For a given m, alternate (i) breaks = argmin Σ_j SSR_j of y − Xβ by dynamic programming over segments of at least h = 52 weeks and (ii) (μ, β) by OLS given the breaks, until the breaks repeat. m = 0 … 8 is chosen by BIC = T ln(SSR/T) + p ln T and, for comparison, LWZ = T ln(SSR/(T − p)) + 0.299·p·(ln T)^{2.1}, with p = (m + 1) + q + m. The fit is repeated with y winsorised at its 1 % and 99 % quantiles.
- **Searches:** blocks B of equal length L = 881 days (the high-RSG regime's): the last L days of regime 0, regime 1, and the first ⌊5288/L⌋ = 6 consecutive blocks of regime 2. In each, one MAP-Elites run with the same budget, training on the first L − 365 days; the last 365 are unseen. For the best elite by training fitness: the deflated Sharpe ratio DSR = PSR(SR*) with SR* the expected maximum of N_eff unskilled trials (§6, variance 1/(T − 1)); for the archive: PBO by CSCV with 8 blocks (§6).
- **Counterfactual rules:** the top 10 elites of block B are re-scored on all of B with the rates of each regime r′ in every month, prices unchanged. The rule effect is the change in P&L per cleared MWh.
- **Worked example** (the module doctest): a series at 2 for 60 weeks and −1 for 60, with noise of standard deviation 0.3; one break with segments of at least 20 weeks is found at week 60.
- **Function:** `evobots.policy.arbitrage_regimes`. **Tests:** `tests/test_arbitrage_regimes.py`.

## 13. A pre-registered transmission baseline (P6)

Results: [policy/transmission_baseline.md](policy/transmission_baseline.md), computed by `evobots policy baseline` into [data/policy/transmission.json](data/policy/transmission.json).

- **Years** y run 22 September → 21 September; the baseline holds y = 2005–06 … 2024–25 (2005-09-22 → 2025-09-21). H_y is the set of the year's hours.
- **Panels:** P = Midwest core {Illinois, Michigan, Minnesota}; S = South {Arkansas, Louisiana, Texas}. A location enters a year's measures when it is priced in at least 90 % of the year's hours.
- **Separation:** with c_{h,k} the DA congestion component of hub k in hour h and n the panel's size, G_y = mean_{h ∈ H_y} [ (n(n − 1)/2)⁻¹ Σ_{i<j} |c_{h,i} − c_{h,j}| ], $/MWh. Computed by the sorted-order identity Σ_{i<j} |x_i − x_j| = Σ_k (2k − n − 1) x_(k).
- **Relative separation** (primary): R_y = G_y / p̄_y, with p̄_y the panel's mean DA LMP over H_y.
- **Congestion share** of hub k: mean_h |c_{h,k}| / mean_h p_{h,k}, when the mean price exceeds $1/MWh.
- **Separated hours:** the share of h ∈ H_y with max_k c_{h,k} − min_k c_{h,k} > $5/MWh.
- **Price groups:** §7.8's grouping (Spearman ρ of daily mean c, average linkage, cut at 1 − ρ ≤ 0.25) of the year's locations; at the hubs groups of one count, at the nodes they are dropped.
- **Change** of a window W of two years against reference years F: Δ = ln(mean_{y∈W} R_y) − ln(mean_{y∈F} R_y). The real evaluation: F = 2020–21 … 2024–25, W = 2030–31, 2031–32, five years after F ends.
- **Placebos:** Δ for every W = (t, t + 1) inside the baseline with F = (t − 10, …, t − 6), the same gap; the threshold τ is their 5th percentile (linear interpolation).
- **Difference in differences:** D = Δ_P − Δ_S over the same F and W.
- **Decision rule:** H1 is supported when Δ_P < τ and D < 0.
- **Seal:** SHA-256 of the UTF-8 JSON of the baseline and the plan with sorted keys and no spaces.
- **Worked example** (the tests): congestion components 0, 4 and 0 at three hubs in every hour give G = (4 + 0 + 4)/3 = 2.67 $/MWh; at a price of $40, R = 6.7 %. Reference values R = 0.2 for five years and a window at 0.1 give Δ = ln 0.5 = −0.69; with South unchanged D = −0.69, and against τ = −0.3 H1 is supported.
- **Function:** `evobots.policy.transmission_baseline`. **Tests:** `tests/test_transmission_baseline.py`.
