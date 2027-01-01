# Methods and limits

**Question.** Which groups of GP practices in England should a limited sales team visit between November 2026 and October 2027 for GLP-1 medicines and tirzepatide?

## Data
- NHSBSA English Prescribing Dataset: items dispensed from GP practice prescriptions, November 2020 to October 2026. National totals from 2014.
- NHS England registered patients, every April and October.
- Weight-loss brands such as Wegovy are removed. Tirzepatide has one name for diabetes and obesity, so those uses cannot be separated.
- Closed practices are folded into a successor only where distance, patient list and item changes all agree.

## Measure
- **Rate:** class items in a year (November to October) per 1,000 registered patients.
- **Clearly increased:** the rise is in the top quarter of practices **and** more than twice the normal month-to-month noise. The noise condition removed none of the top quarter in the test year.
- Practices need at least 1,000 patients and three patient lists.

## Methods compared
A logistic regression on seven inputs from the previous year, against four rules: biggest list; grew most last year; highest rate now; rose most from the first to the second half of the year. The fourth rule was added after the earlier years were seen and before the test.

## Test
Settings were chosen on 2022-23 to 2024-25 and frozen. The test year 2025-26 was kept out of all practice-level and area-level work. Predictions were saved first, then compared once. Main measure: share of the top 10% of picks that clearly increased.

## Result
| | Top 10% precision |
|---|---|
| Half-year rise rule | 74.5% |
| Logistic regression | 73.7% |
| All practices | 25.0% |

Difference -0.8 points (95% range -2.8 to +1.5, resampling practices 1,000 times). Removing merged practices, or counting closed practices as "did not increase", does not change this. Without tirzepatide the model led the rule by 6.1 points.

The score varies by year: on the three earlier years used to choose settings, the rule scored 64%, 48% and 81%.

## Supporting tests (run after the main test)
- Fast growers kept growing: 54.4% clearly increased again, against 15.2% of other practices (2025-26).
- Heavy dulaglutide users later had 23.3 more tirzepatide items per 1,000 patients (2024-25). Heavy semaglutide users had 22.9 more, so this does not show switching.
- XGBoost, tried after the test (exploratory), scored 75.5% against the rule's 74.5% (difference 95% range -0.7 to +3.0 points), so it does not replace the rule.

## Recommendation
Visit climbing practices with larger lists first. This split by size was made after the test and is exploratory.

**Pilot before scaling:** randomly assign half of the 225 large climbers to visits. A one-year comparison has an 80% chance of detecting a difference of about 7.0 items per 1,000 patients. This assumes last year's spread and independent practices; neighbours are not fully independent, so the real figure is likely larger.

## Limits
- Predicts growth, not the effect of a visit.
- One test year, during rapid growth.
- No hospital or private prescribing, diagnoses or patient-level data, so switching between medicines cannot be shown.
- Items can cover different lengths of treatment. Quantity per tirzepatide item fell 8.1% between 2024 and 2026.
- Rates are per registered patient, not per person with diabetes.
- Data arrives about two months late.
- Guidance and local funding shape prescribing. Promotion must follow the ABPI Code of Practice.

*Source: NHS Business Services Authority, English Prescribing Dataset. NHSBSA Copyright 2021-2026. Licensed under the Open Government Licence v3.0. Patient lists: NHS England. Not reviewed or approved by NHSBSA.*

*AI use: an AI coding agent (Claude Code) helped write the code, the analysis and the text.*
