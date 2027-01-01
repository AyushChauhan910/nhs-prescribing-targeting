# Plan: which GP practices should a diabetes sales team focus on?

Version 4. Approved with changes on 31 December 2026; widened from five areas to all of England on 1 January 2027, before any modelling.
Version 5, 1 January 2027: a fourth simple rule added after the pre-test years and before the test (section 5).

## Summary

- **Question.** Which groups of GP practices in England should a limited sales team focus on over the next 12 months for one class of diabetes medicines, and why?
- **Class.** GLP-1 medicines plus tirzepatide. National October items: 219,627 (2023), 462,548 (2025), 585,184 (2026). These include weight-loss brands, removed in the build.
- **Method.** Predict which practices will clearly increase items per 1,000 patients. Test once on November 2025 to October 2026 against four simple rules.
- **Order.** Build the minimum version end to end, including the single test, before adding anything.
- **Output.** Ranked practice *groups*, with the gain over the best simple rule and its uncertainty. If a rule wins, that is the finding.

## Data and its limits

**Source:** NHSBSA Open Data Portal. The retired English Prescribing Dataset (EPD) covers January 2014 to June 2025 [1]. The EPD with SNOMED Code covers November 2020 onwards [1]. Patient lists come from NHS England [4]; the practice list from the NHS Organisation Data Service [5].

| Checked | Result |
|---|---|
| Test query: dulaglutide, Greater Manchester, October 2026 | 827 rows, 27 columns, 2.6 seconds |
| Row limit | 32,000. Above it the API reports success but returns no rows |
| Rate limit | Exists; "100 requests per minute" is given only as an example [3] |
| Small numbers | Not hidden; 463 of the 827 rows had 1 item [2] |
| Old and new datasets | Section 6.1 totals matched exactly in 9 sampled months; the build checks all 56 |

**Things that will catch us out**

- Column names change: `BNF_CODE` became `BNF_PRESENTATION_CODE` in early 2025. November 2020 uses `STP_CODE` where later months use `ICB_CODE`.
- The data includes non-GP prescribers. We keep GP practices only.
- Section 6.1 includes test strips and glucose. We exclude them.
- Wegovy and Saxenda are removed by name. Mounjaro has one name for diabetes and obesity, so those uses **cannot** be separated [8].
- An item may cover 28 or 56 days, so key results are repeated using quantity, product by product.
- Data arrives about two months late, so a real ranking starts partly into its window.

**Limits stated in the README, deck and note:** community prescriptions from GP practices, not hospital use; no private prescriptions; no patient details or diagnoses; some medicines have other uses; Net Ingredient Cost is a list-price measure, not revenue; national and local guidance limits what sales can influence.

## Protecting the test year

The test year is November 2025 to October 2026.

- Its practice-level data is saved in `data/holdout/` and left out of the analysis database.
- Only automatic quality checks (which report pass or fail, not values) and the single test script may read it.
- No SQL, EDA, root cause, statistics or clustering result at practice or area level may include it until the test is done. National totals are fine.
- After the test, the descriptive work is refreshed with all the data.

**Already seen during planning, before this rule:** one month (October 2026) of section 6.1 items by area, the Greater Manchester dulaglutide rows, a sample row, and counts of prescribing practices per area for October 2025 and 2026. No practice or area growth was calculated.

## The build

### 1. Data pipeline

One command, `python run.py all`: download, filter, clean, store, check. Finished steps are skipped. Full monthly files are never downloaded.

| Step | What |
|---|---|
| National history | Monthly totals by medicine, January 2014 to October 2026 |
| Practice detail | Every practice in England, 72 months, split by practice code to stay under the row limit |
| Patient lists | 13 files downloaded by hand: every April and October, October 2020 to October 2026 |
| Stored result | Parquet and DuckDB |

**Coverage:** all of England (36 areas today).

**One area per practice, across all 72 months**

- Each practice gets one area from the current official list, which already uses the April 2026 merged codes, closed practices included.
- The data's own area column (`STP_CODE` or `ICB_CODE`, depending on the month) uses the code of the day, so it is only used as a check.
- Every GP practice with prescribing must be on the roster. Closed practices stay on it, and closures are reconciled with the official list.

**Medicine mapping:** `data/drug_class_map.csv` lists code, name, class, combination flag and reason. You approve it.

**Quality checks, which stop the run:** truncated or empty API replies; unknown column layouts; missing months; practice detail that differs from the national totals; old and new datasets that differ in any shared month; unmapped section 6.1 codes; more than 1% of items from practice-months with no patient count (a few always have none).

### Mergers

Patient lists are six months apart, so each closure is compared across the lists before and after it.

| Signal | Definition |
|---|---|
| Distance | Receiving practice within 5 km (by postcode) |
| List jump | Its list rises, beyond the area's usual change, by at least half the closed practice's last list |
| Item step | Its average monthly diabetes items, 6 months after against 6 before, rise by at least half the closed practice's monthly average |

- **Strong:** distance, list jump and item step. Histories are combined.
- **Weak:** distance and one of the other two, or the same postcode only. Listed for you; not combined unless you say so.
- Several receivers for one closure are treated as patients dispersing, and marked weak.
- You see the list. For closures in the test year it shows names, distance and strength only.
- Every main result is re-run without any practice involved in a match.

### 2. SQL analysis (data to October 2025 until the test is done)

1. National items by class and yearly growth (`LAG`).
2. Market share by class, then by medicine within our class.
3. Area rank by items per 1,000 patients, and rank changes (`RANK`).
4. Items per 1,000 patients by practice (join to patient lists).
5. Share of class items from the top 10% of practices (`NTILE`).
6. Practices above their own area's average (subquery).
7. How quickly practices first prescribed tirzepatide.
8. Practices starting, continuing and stopping each medicine (self-join).
9. Did practices that cut dulaglutide gain tirzepatide?
10. Rolling 12-month totals by practice (window frame).

### 3. Exploratory analysis

Trends per working day (marking the pandemic, the 2023-24 shortage and the 2025 obesity rollout), outliers, concentration, and whether conclusions hold using quantity or without tirzepatide.

### 4. Root cause: dulaglutide (Trulicity)

National October items fell from 106,709 (2023) to 38,041 (2026), and prescribing organisations from 6,048 to 5,034.

- **Minimum version:** national split into fewer practices versus fewer items per practice, using a midpoint formula that adds up exactly.
- **Later:** split by area and competing medicine.
- **Outside explanations, kept separate and cited:** the 2023 and 2024 shortage alerts [9]; NHS England reportedly allowing tirzepatide when Trulicity was unavailable [10]; NICE guidance on tirzepatide [7]. Timing alone does not prove cause.

### 5. Prediction model

**Windows** run November to October:

| W1 | W2 | W3 | W4 | W5 | W6 (test) |
|---|---|---|---|---|---|
| 2020-21 | 2021-22 | 2022-23 | 2023-24 | 2024-25 | 2025-26 |

**Rate** = class items in a window (`C`) ÷ average registered patients (`L`) x 1,000. `L` is the mean of the October, April and October lists spanning the window.

**"Clearly increased"** means both:

1. The rise in rate is in the **top quarter** of practices that year.
2. The rise is more than **2 x the normal wobble** `s`:

```
s = (1000 / L) x sqrt( 2 x phi x max(C, 12) )      C and L from the year before
phi = max(1, median over practices and years of phi_i)
phi_i = (1/11) x sum over 12 months of (c_m - mu_m)^2 / mu_m
mu_m = C x (area's class items in month m / area's class items in the year)
```

- `phi` says how much noisier monthly counts are than pure chance. It uses only the two years before the predicted year (one year, W1, when predicting W2), and practices with at least 120 class items in the year.
- Small practices get a wider band because `s / rate` grows as `C` shrinks. The floor of 12 stops zero-count practices passing on one item.
- The formula, the 2, the 12 and the 120 are **frozen before the choosing stage**. `phi` is recalculated each stage from earlier data.
- It measures month-to-month chance noise, not ordinary yearly drift. I will report how often rule 2 removes a top-quarter practice.

**Which years train the model**

| Stage | Trains on outcomes of (inputs from the year before) | Predicts, using |
|---|---|---|
| Tune 1 | W2 | W3, using W2 |
| Tune 2 | W2, W3 | W4, using W3 |
| Choose | W2, W3, W4 | W5, using W4 |
| **Test, once** | W2, W3, W4, W5 | W6, using W5 |
| Real ranking | W2 to W6 | November 2026 to October 2027, using W6 |

All settings are frozen before the test. Every year is used only for the real ranking.

**Inputs**, all from one window so every training row is built the same way: current rate; change from first to second half of the year; class share of diabetes items; semaglutide items per 1,000; SGLT2 share of diabetes items; list size; area trend.

**Tirzepatide is not a model input.** It had 4 items nationally in the whole of W3 and reached 148 organisations only in February 2024, so tuning years cannot teach the model from it.

**Who is included:** GP practices in England with at least 1,000 patients, open for the whole input window. Zero items count. Practices closing in the predicted year are reported separately, with a check treating them as "did not increase".

**Four simple rules:** biggest practices (list size); practices that grew most last year; highest current items per 1,000; practices whose rate rose most from the first to the second half of the input year. The model is compared with whichever does best.

*The fourth rule was not in the approved plan.* On the pre-test years it scored close to the model, so it was added, with approval, before the test year was read. It can only make the comparison harder.

**Measures:** precision in the top 10% of practices (about 610) is the main one; also extra items captured, AUC, precision, recall and calibration. 95% ranges come from 1,000 resamples by practice, re-picking the best rule each time. Expect roughly plus or minus 4 points on precision (estimated from practice counts).

**One single test run produces:**

- **Main result: including tirzepatide.** Fixed now.
- Sensitivity: excluding tirzepatide (labels, inputs and rules rebuilt, same settings).
- Each of those without merged practices, and the closure check.

The script refuses a second run. **Anything added afterwards, including XGBoost and SHAP, is labelled exploratory.** The minimum version is logistic regression.

*Main weakness to state:* no tirzepatide appears in the tuning outcomes, while the test year includes heavy growth in it.

### 6. Later additions (after the test)

**Statistics**

| Test | Question | Method |
|---|---|---|
| A. Momentum | Are last year's fastest growers more likely to grow clearly again? | Difference in proportions, 95% interval |
| B. Switching | Did heavy dulaglutide users have more tirzepatide later? | Compare **within groups of similar list size and similar other diabetes prescribing**; difference in medians, shuffle test and bootstrap interval |

Neighbouring practices are not independent, so resampling is also done by local area. A gap under 5 points (A) or 10% of the average rate (B) is too small to change the plan. **Practice-level data cannot show individual patients switching.**

**Clustering:** k-means with 3 to 6 groups on practices with at least 500 diabetes items a year. Check stability (target adjusted Rand index 0.75) and compare with size tiers. Plain-word names.

**Forecasting:** national monthly items per working day by class. Compare smoothing and regression with "same month last year" over past 12-month periods. Report error and a range from past errors.

**XGBoost and SHAP:** exploratory. SHAP shows association, not cause.

### 7. Recommendation and what sales can influence

- Ranked practice groups with size, rate, growth, profile and action; gain over the best rule; risks; data to buy (call records, local formularies, diabetes patient counts, hospital-started and private prescribing).
- The model finds practices *likely to grow*, not ones that grow *because a rep visits*. Recommend a small pilot with a comparison group.
- NICE sets who should be considered for these medicines, and ICBs must normally fund appraised treatments within three months [7][8]. Much growth is decided above practice level. Promotion must follow the ABPI Code [11].

### 8. Deliverables

SQL files, reusable code and tests; five notebooks; README with the answer first and a note on AI help; five-slide deck; one-page methods and limits note; `results/results.json` for every reported number; `CLAIMS.md` for resume numbers.

**Credit on every deliverable:** "Source: NHS Business Services Authority, English Prescribing Dataset. NHSBSA Copyright 2021-2026. Licensed under the Open Government Licence v3.0." Published work also discloses AI use and that NHSBSA has not reviewed or approved it [1]. NHS England is credited for patient lists.

## Build order

| Phase | Work | Check before moving on |
|---|---|---|
| 0 | Setup; load patient lists | Lists match practice codes |
| 1 | Pipeline, mapping, areas, mergers | All checks pass; you approve mapping and merger list. **I report the extra download time and merger checking for all of England, and you decide before any modelling** |
| 2 | SQL and EDA | Practice totals add up to area totals; holdout not read |
| 3 | National root-cause split | The split adds up exactly |
| 4 | Logistic regression, four rules, **single test** | Leakage tests pass first |
| 5 | README, deck, methods note | **Minimum version complete** |
| 6 | Statistics and area root cause | Outside claims cited |
| 7 | Clustering | Stability reported |
| 8 | Forecasting | Compared with "same month last year" |
| 9 | XGBoost and SHAP (exploratory) | Labelled as such |

After each phase: real results, a beginner's explanation, three interview questions, then I wait. If time runs short, stop after phase 5 and drop later phases from the end.

```
nhs-prescribing-targeting/
  README.md  PLAN.md  CLAIMS.md  run.py  requirements.txt
  config/   data/ (not in git)   sql/   src/nhsrx/   scripts/
  notebooks/   tests/   results/   reports/
```

## Main risks

| Risk | How I catch it |
|---|---|
| Mergers look like growth | Matching rules; re-run without merged practices |
| Combining histories uses knowledge of a later merger | The same re-run shows whether it matters |
| Future information leaks in | A test rebuilds inputs with later months deleted; they must be identical |
| Test year differs from earlier years | Report by year, with and without tirzepatide |
| Patient lists fall through clean-ups, not real moves [4] | Flag sudden drops |
| API silently returns nothing | Row-limit check and separate totals |
| Too few practices for a clear winner | Report ranges; no win claimed if the range includes zero |

## Sources

"Search extract" means I saw quoted passages, not the full page; these are rechecked before being cited in a deliverable.

1. [NHSBSA: EPD with SNOMED Code](https://opendata.nhsbsa.net/dataset/english-prescribing-dataset-epd-with-snomed-code) and [retired EPD](https://opendata.nhsbsa.net/dataset/english-prescribing-data-epd) (read through the API)
2. [NHSBSA release guidance v004](https://github.com/NHSBSA-Open-Data/ODP/raw/a3a50d3efa5b9c1717d509d26b10018388ce806b/EPD_SNOMED_release_guidance_v004.odt) (read in full)
3. [NHSBSA: rate limiting](https://opendata.nhsbsa.net/news/introducing-rate-limiting-on-the-nhsbsa-open-data-portal) (read directly)
4. [NHS England: Patients Registered at a GP Practice](https://digital.nhs.uk/data-and-information/publications/statistical/patients-registered-at-a-gp-practice) (search extract)
5. [NHS Organisation Data Service practice list](https://www.odsdatasearchandexport.nhs.uk/api/getReport?report=epraccur) (read directly)
6. [NHS England: ICB mergers](https://www.england.nhs.uk/long-read/implementing-integrated-care-board-mergers-and-boundary-changes-to-take-effect-in-april-2026-and-2027/) (search extract)
7. NICE: [NG28](https://www.nice.org.uk/guidance/ng28/chapter/Further-medication), [TA924](https://www.nice.org.uk/guidance/ta924/chapter/4-Implementation), [TA1026](https://www.nice.org.uk/guidance/ta1026/chapter/4-Implementation) (search extracts)
8. [NHS England: tirzepatide commissioning guidance](https://www.england.nhs.uk/long-read/interim-commissioning-guidance-nice-ta1026-tirzepatide/) (search extract)
9. [Shortage alert](https://www.cas.mhra.gov.uk/ViewandAcknowledgment/ViewAlert.aspx?AlertID=103245) and [ABCD/PCDS update, March 2024](https://diabetesonthenet.com/wp-content/uploads/GLP-1-RA-Shortage-2024-ABCD-PCDS-FINALISED-170324.pdf) (search extracts)
10. [Diabetes UK shortage FAQs](https://www.diabetes.org.uk/guide-to-diabetes/managing-your-diabetes/treating-your-diabetes/tablets-and-medication/incretin-mimetics/shortage-FAQs) (search extract)
11. [ABPI Code of Practice 2024](https://pmcpa.org.uk/media/r0anf5ya/2024-abpi-code.pdf) (search extract)
