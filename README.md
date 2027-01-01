<img src="docs/img/banner.png" alt="Which GP practices should a sales team visit? 78.5% of large, climbing practices clearly increased the following year, against 25.0% of all practices (2025-26, a group defined after the one-time test)." width="100%">

<div align="center">

![Python](https://img.shields.io/badge/Python_3.13-3776AB?style=flat-square&logo=python&logoColor=white)
![DuckDB](https://img.shields.io/badge/DuckDB-FFF000?style=flat-square&logo=duckdb&logoColor=black)
![scikit-learn](https://img.shields.io/badge/scikit--learn-F7931E?style=flat-square&logo=scikitlearn&logoColor=white)
![XGBoost](https://img.shields.io/badge/XGBoost_%2B_SHAP-0F6E7F?style=flat-square)
![Data licence](https://img.shields.io/badge/Data-Open_Government_Licence_v3.0-0F3D4C?style=flat-square)

[**Client deck**](reports/client_deck.pdf) &nbsp;·&nbsp; [**Methods note**](reports/methods_note.md) &nbsp;·&nbsp; [**Notebooks**](notebooks/) &nbsp;·&nbsp; [**Claims and their limits**](CLAIMS.md)

</div>

## The answer

> **Visit larger practices whose prescribing is already climbing.**

A pharma company's sales team cannot visit every GP practice in England. This project asks which ones to visit for one class of diabetes medicines (GLP-1 medicines and tirzepatide), from November 2026 to October 2027.

| Visit order | Group | Practices now | Clearly increased the following year\* | Extra items per practice\* |
|:---:|---|---:|---:|---:|
| 🥇 | **Large and climbing** | 225 | **78.5%** | **650** |
| 🥈 | Smaller and climbing | 384 | 72.1% | 280 |
| Only for total volume | Large, not climbing fast | 571 | 17.5% | 560 |

**Climbing:** top 10% for the rise in items per 1,000 patients from November–April to May–October. **Large:** patient list at or above the middle practice.

<sub>\* Measured on 2025-26. <b>Exploratory:</b> these groups were defined after the one-time test, so they are a guide, not a second test.</sub>

## A one-line rule did as well as the model

Each method picked the top 10% of 6,086 practices using data to October 2025. The test then ran **once** on the following year.

<img src="docs/img/test_results.png" alt="Share of each method's top 10% that clearly increased: half-year rise rule 74.5%, logistic regression 73.7%, grew most 65.4%, prescribes most 55.7%, biggest practices 21.0%, all practices 25.0%." width="100%">

The model minus the best rule is **-0.8 points** (95% range -2.8 to +1.5), so the recommendation uses the rule.

- The half-year rule was **not** in the approved plan. It was added after earlier years showed how close it came, and before the test year was read. Against the three planned rules the model led by 8.4 points.
- Without tirzepatide the model was ahead of the rule, 63.1% against 57.0%. This side check was fixed beforehand.
- The model's probabilities were poorly calibrated. Only its ordering is usable.
- **The score moves a lot by year.** On the three earlier years used to choose settings, the rule scored 64% (2022-23), 48% (2023-24) and 81% (2024-25), so do not expect 74.5% every year.

**Is the rule just arithmetic?** A practice that only holds its May to October level shows a rise the next year, equal to the rule's own score. Only 7% of the rule's picks would have counted as "clearly increased" on that carry-over alone. Counting only growth beyond it, the rule's picks still scored 53.7% against 25.0% for all practices. <sub>Exploratory: checked after the test, by [`scripts/carry_over_check.py`](scripts/carry_over_check.py).</sub>

## Where to go

<img src="docs/img/areas.png" alt="Share of practices in a climbing group by area: North East and North Cumbria 29.0% is highest and South East London 1.6% is lowest; England is 10%." width="100%">

Climbing practices are far from evenly spread, so an even spread of visits would miss them.

## Where the market is heading

<img src="docs/img/forecast.png" alt="GLP-1 and tirzepatide items per working day since 2019, with a forecast to October 2027." width="100%">

About **7.6 million items** are forecast for November 2026 to October 2027, 26% more than the year before. Read it loosely: the average monthly error has been 10.9% (against 13.9% for simply repeating the latest month, and 21.6% for repeating last year), and the 80% range held only 42% of the time in past data.

## What else the data showed

| Question | Finding |
|---|---|
| What is driving growth? | All the national growth in this class since 2023 is tirzepatide. |
| Why did dulaglutide fall 64%? | 82% from fewer items per practice, 18% from fewer practices prescribing it. It fell in all 36 areas. The timing fits a supply shortage but does not prove it was the cause. |
| Do fast growers keep growing? | Yes. 54.4% clearly increased again, against 15.2% of the rest (2025-26). |
| Did practices switch from dulaglutide to tirzepatide? | **Not shown.** Heavy dulaglutide users did use more tirzepatide later, but heavy semaglutide users did too, by about the same amount. |
| Are there types of practice? | Three rough groups, weakly separated. About one practice in four changes group in a year. |
| Would XGBoost do better? | Not clearly: 75.5% against 74.5% (95% range -0.7 to +3.0 points). Exploratory, run after the test. |

## What this cannot tell you

- **Whether a visit changes anything.** It predicts growth, not response to selling.
- **Diabetes use only.** Tirzepatide for weight loss cannot be separated from use for diabetes.
- **Anything about hospital or private prescribing, diagnoses or patients.** Items are prescriptions, not people.
- **Whether the pattern lasts.** There is one test year, during fast growth.
- **Revenue.** Net Ingredient Cost is a list-price measure.

## How it was built

```mermaid
flowchart LR
    A["NHSBSA prescribing API<br/>+ NHS patient lists"] --> B["Quality checks<br/>and merger matching"]
    B --> C["SQL and<br/>exploration"]
    C --> D["Freeze settings"]
    D --> E["One test<br/>on an unseen year"]
    E --> F["Recommendation<br/>and client deck"]
```

- Only section 6.1 (diabetes) rows are downloaded through the API, never the full monthly files.
- Practice detail adds up to the national totals every month, and the old and new datasets agree.
- Closed practices are folded into a successor only where distance, patient lists and items all agree.
- The test year was held apart at practice level, and the test script refuses a second run.

| Notebook | Contents |
|---|---|
| [01 · SQL analysis](notebooks/01_sql_analysis.ipynb) | Ten questions with window functions, self-joins and subqueries |
| [02 · Exploration](notebooks/02_eda.ipynb) | Trends, outliers, concentration |
| [03 · Root cause](notebooks/03_root_cause.ipynb) | Why dulaglutide fell |
| [04 · Model and test](notebooks/04_model_and_test.ipynb) | Model, rules and the one-time test |
| [05 · Recommendation](notebooks/05_recommendation.ipynb) | Groups, areas and a pilot |
| [06 · Further analyses](notebooks/06_further_analyses.ipynb) | Statistics tests, areas, clustering, forecasting, XGBoost |

## Run it

<details>
<summary><b>Setup and commands</b></summary>

<br>

Python 3.13.

```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

Patient lists are downloaded by hand: every April and October file from October 2020 to October 2026 (13 files) from NHS England's *Patients Registered at a GP Practice*, saved in `data/raw/patient_lists/`. Then:

```
python run.py all
python -m pytest
python scripts/build_deck.py
python scripts/readme_figures.py
```

`results/test_run.json` records the single test run, with fingerprints of the code and predictions. While it exists the test script will not run again. A full rebuild from a fresh copy of this repository has not been tried; tests that need the downloaded data are skipped there.

</details>

## Repository map

| Folder | What is in it |
|---|---|
| `src/nhsrx/` | Reusable code: download, checks, mergers, model, forecasting |
| `scripts/`, `run.py` | The steps that produce every result |
| `sql/` | The SQL analyses |
| `tests/` | Tests, including ones that block the model from seeing the future |
| `results/` | Every reported number, with its source, in [`results.json`](results/results.json) |
| `reports/` | Client deck and methods note |

[PLAN.md](PLAN.md) holds the plan written before the build, and its changes.

## Data and credit

- Source: NHS Business Services Authority, English Prescribing Dataset. NHSBSA Copyright 2021-2026. Licensed under the [Open Government Licence v3.0](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/).
- Patient lists: NHS England. Practice list: NHS Organisation Data Service.
- AI use: an AI coding agent (Claude Code) helped write the code, the analysis and the text.
- This analysis has not been reviewed or approved by NHSBSA.

Outside facts used: [NICE type 2 diabetes update, February 2026 (summary)](https://diabetesonthenet.com/diabetes-primary-care/factsheet-nice-ng28-feb-2026/) · [tirzepatide funding for obesity in primary care (summary)](https://diabetesonthenet.com/diabetes-primary-care/tirzepatide-rollout-nhs-england/) · [NHS Constitution handbook](https://www.gov.uk/government/publications/supplements-to-the-nhs-constitution-for-england/the-handbook-to-the-nhs-constitution-for-england) on funding NICE-recommended medicines · [ABPI Code of Practice 2024](https://www.abpi.org.uk/reputation/abpi-2024-code-of-practice/)
