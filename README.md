# Drug Pricing Intelligence Agent

An AI system that watches 30,000 US drug prices. It finds unusual jumps, looks for the cause, checks every number in
code, and lets a person decide.

**[Open the live page](https://sujithnsn2026-crypto.github.io/drug-pricing-agent/)**: this week's strangest price moves,
from real public data. It rebuilds itself every week and costs nothing to run.

![The system in one picture: data half and AI half of a capsule](site/assets/overview.webp)

## What it found

On its first real run, a blood pressure capsule (verapamil 240 mg) was up **176% in 90 days**. Two makers had moved
together, and the FDA listed no shortage.

In a later run every number in a finding was right, but the AI's reason was wrong. A person rejected it. That rejection is
now [a rule in the code](docs/decisions/0005-a-rejection-became-a-rule.md), with a test.

## Results

| What | Result | How sure |
|---|---|---|
| Data | 4.3 million price rows cleaned, about 1 million price versions kept | Row counts are [proven from the tables](docs/build-log.md#92b-proof-from-sql-the-tables-answer-for-themselves) |
| Ask agent | 39 of 39 test questions right | Small set: the true rate is likely 91% or higher |
| Attacks | 6 of 6 resisted | Very small set: likely 61% or higher |
| Agent path | 97% clean: right tool, no repeated or failed calls | Scored on every push |
| Cost and speed | $0.0008 per answer, 95% of answers within 7.4 seconds | Live run, 19 October 2026 |
| Price-Watch | First run: 6 of 6 findings passed the code check, $0.0146 in total | A person approved 5 and rejected 1 |

## How it works

| | |
|---|---|
| ![Clean the data](site/assets/story-2-clean.webp) | ![Six read-only tools](site/assets/story-4-ask-agent.webp) |
| **Clean.** Databricks and Spark turn messy government files into a full price history. | **Ask.** The agent answers questions with six tools that can only read. |
| ![Price-Watch radar](site/assets/story-5-price-watch.webp) | ![A person decides](site/assets/story-6-decision.webp) |
| **Hunt.** SQL finds the jumps. One agent investigates each jump, in parallel. | **Decide.** Code checks every number. A person approves or rejects. |

```mermaid
flowchart LR
    SRC[CMS and FDA<br/>public files] --> DBX[Databricks<br/>Bronze, Silver, Gold<br/>data-quality checks]
    DBX --> TOOLS[Six read-only tools<br/>MCP server + SQL guard]
    LAB[FDA drug labels] --> SEARCH[Azure AI Search] --> TOOLS
    TOOLS --> ASK[Ask agent]
    TOOLS --> PW[Price-Watch<br/>SQL detects, agents investigate]
    PW --> CHECK[Code verifies<br/>every number] --> PERSON{{Person decides}} --> BRIEF[Weekly brief]
    DBX --> PAGE[Free public page<br/>rebuilt weekly]
    EVAL[39-question eval gate<br/>on every push] -.-> ASK
```

## Try it in two minutes

You need Python 3.11 or newer. No cloud account and no API key: the AI's answers are replayed from a recorded run.

```bash
git clone https://github.com/sujithnsn2026-crypto/drug-pricing-agent && cd drug-pricing-agent
python -m venv .venv && source .venv/bin/activate
pip install -e ".[agent]" -c constraints-agent.txt

dpa-ask --mode replay "Which generic drug had the biggest price increase over the last 90 days?"
dpa-eval run --mode replay --out evals/runs/try && dpa-eval gate evals/runs/try
```

The first command answers one test question and shows the tools, tokens and cost. The second runs all 39 questions and the
quality gate. To run the data pipeline or deploy to Azure, see the [build log](docs/build-log.md#run-it-locally-no-azure-needed).

## Decisions worth questioning

| Decision | Why |
|---|---|
| [SQL finds, AI explains, code checks](docs/decisions/0001-sql-finds-ai-explains-code-checks.md) | Use a model only where judgment is needed |
| [Numbers must come from tools](docs/decisions/0002-numbers-must-come-from-tools.md) | A model that does arithmetic will sometimes be wrong, with confidence |
| [Score with code before using an AI judge](docs/decisions/0003-code-scoring-before-an-ai-judge.md) | A judge needs its own proof first |
| [Record once, replay on every push](docs/decisions/0004-record-once-replay-every-push.md) | Evals become a free unit test |
| [A rejection became a rule](docs/decisions/0005-a-rejection-became-a-rule.md) | A person should have to catch each mistake only once |
| [Keep a free page live, not a paid app](docs/decisions/0006-a-free-page-stays-live.md) | A demo that is switched off proves nothing |

## What it does not do yet

- **No AI judge.** Code can check numbers, not whether an explanation is convincing. A judge is next, tested first against
  answers graded by hand.
- **Small test sets.** 39 questions and 6 attacks. Every bug found adds a case.
- **The live agent is off.** It ran on Azure on 19 and 20 October 2026 and was taken down to stop charges.
  [One template](infra/main.bicep) brings it back.
- **The model retires on 14 April 2027.** Moving to a newer one means recording the eval set again and passing the same gate.
- **Shortages match by exact drug code.** Matching by ingredient would find more.

## Where things are

| Folder | What is inside |
|---|---|
| [`src/dpa`](src/dpa) | Data pipeline: ingest, Bronze, Silver, Gold, quality checks |
| [`src/dpa/agent`](src/dpa/agent) | The Ask agent loop, its tools and the SQL guard |
| [`src/dpa/ai`](src/dpa/ai) | MCP server, label search, Price-Watch, web app |
| [`src/dpa/evals`](src/dpa/evals) | Scoring, path checks, confidence ranges, the quality gate |
| [`src/dpa/site.py`](src/dpa/site.py), [`site`](site) | The free public page |
| [`infra`](infra) | The whole Azure stack as one Bicep template, with no API keys |
| [`docs/build-log.md`](docs/build-log.md) | Every step of the build, with 67 screenshots and a plain-words glossary |

## Data

[CMS NADAC](https://data.medicaid.gov) (average price pharmacies pay), the
[FDA drug directory](https://open.fda.gov/apis/drug/ndc/) and [FDA shortages](https://open.fda.gov/apis/drug/drugshortages/).
All public. The test data in this repo has made-up prices. This is a portfolio project, not medical or pricing advice.
