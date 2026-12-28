# Drug Pricing Intelligence Agent

An AI system that watches 30,000 US drug prices. It finds unusual jumps, looks for the cause, checks every number in
code, and lets a person decide.

**[Open the live page](https://sujithnsn2026-crypto.github.io/drug-pricing-agent/)**: this week's strangest price moves,
from real public data. It rebuilds itself every week and costs nothing to run.

![The whole project: collect, clean, remember, ask, hunt, decide, with rules on every step and tests on every change](site/assets/journey.webp)

| Step | What happens to one capsule, verapamil 240 mg |
|---|---|
| **1. Collect** | Government files arrive every week. The FDA and CMS write its code in two different ways. |
| **2. Clean** | Databricks turns both into one code, so its price and its FDA details meet. |
| **3. Remember** | Every past price is kept: $1.37 in December 2023, $3.15 in September 2026. |
| **4. Ask** | "Which generics rose most in 90 days?" The agent uses a tool and puts it first, up 176%. |
| **5. Hunt** | SQL flags the jump. An agent finds that other makers moved too, with no FDA shortage. |
| **6. Decide** | Code checks every number. Then a person approves or rejects the finding. |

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
| Personal details | 35 of 39 planted details removed before the AI sees them | [Every miss is listed](docs/governance.md#what-gets-past-a-layer) |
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

## AI governance

The rules are [a file the program loads](governance/policy.yaml), not a document. The full [governance report](docs/governance.md) is
written by code, and the build fails if any claim in it loses its proof.

| Question a large company asks | Answer here |
|---|---|
| What AI do you run, and who owns it? | An inventory with purpose, limits, owner and review date. An agent outside the list does not start. |
| What about sensitive data? | None is needed. Personal details are removed before the model, traces and log. Every column has a class, and a new one fails the build. |
| Who is accountable for a decision? | A person approves each finding. A rejection needs a reason. |
| Can you prove what happened? | A tamper-evident log. If a line cannot be written, the answer is held back. |
| Can you stop it? | One file stops every paid model call, even in the middle of a run. |
| Which standards? | Mapped to the NIST AI Risk Management Framework and both OWASP Top 10 lists for 2026: 17 of 20 risks have a control, 3 are partly covered. |

It is aligned with these guides, not certified. Nobody outside has audited it, and it is not approved for patient data.

## Try it in two minutes

You need Python 3.11 or newer. No cloud account and no API key: the AI's answers are replayed from a recorded run.

```bash
git clone https://github.com/sujithnsn2026-crypto/drug-pricing-agent && cd drug-pricing-agent
python -m venv .venv && source .venv/bin/activate
pip install -e ".[agent]" -c constraints-agent.txt

dpa-ask --mode replay "Which generic drug had the biggest price increase over the last 90 days?"
dpa-eval run --mode replay --out evals/runs/try && dpa-eval gate evals/runs/try
dpa-govern check && dpa-govern measure
```

The first command answers one test question and shows the tools, tokens and cost. The second runs all 39 questions and the
quality gate. The third proves the governance claims and attacks the guards. To run the data pipeline or deploy to Azure, see the [build log](docs/build-log.md#run-it-locally-no-azure-needed).

## Decisions worth questioning

| Decision | Why |
|---|---|
| [SQL finds, AI explains, code checks](docs/decisions/0001-sql-finds-ai-explains-code-checks.md) | Use a model only where judgment is needed |
| [Numbers must come from tools](docs/decisions/0002-numbers-must-come-from-tools.md) | A model that does arithmetic will sometimes be wrong, with confidence |
| [Score with code before using an AI judge](docs/decisions/0003-code-scoring-before-an-ai-judge.md) | A judge needs its own proof first |
| [Record once, replay on every push](docs/decisions/0004-record-once-replay-every-push.md) | Evals become a free unit test |
| [A rejection became a rule](docs/decisions/0005-a-rejection-became-a-rule.md) | A person should have to catch each mistake only once |
| [Rules the code obeys](docs/decisions/0007-rules-the-code-obeys.md) | A document cannot stop an agent |
| [Keep a free page live, not a paid app](docs/decisions/0006-a-free-page-stays-live.md) | A demo that is switched off proves nothing |

## What it does not do yet

- **No AI judge.** Code can check numbers, not whether an explanation is convincing. A judge is next, tested first against
  answers graded by hand.
- **The privacy filter is simple.** It matches patterns, so it misses a name with no clue word beside it. Real patient data would
  need a trained recogniser and a reviewed process.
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
| [`src/dpa/governance`](src/dpa/governance), [`governance`](governance) | The rulebook, privacy filter, audit log, risk register, and the code that proves them |
| [`src/dpa/evals`](src/dpa/evals) | Scoring, path checks, confidence ranges, the quality gate |
| [`src/dpa/site.py`](src/dpa/site.py), [`site`](site) | The free public page |
| [`infra`](infra) | The whole Azure stack as one Bicep template, with no API keys |
| [`docs/build-log.md`](docs/build-log.md) | Every step of the build, with 67 screenshots and a plain-words glossary |

## Data

[CMS NADAC](https://data.medicaid.gov) (average price pharmacies pay), the
[FDA drug directory](https://open.fda.gov/apis/drug/ndc/) and [FDA shortages](https://open.fda.gov/apis/drug/drugshortages/).
All public. The test data in this repo has made-up prices. This is a portfolio project, not medical or pricing advice.
