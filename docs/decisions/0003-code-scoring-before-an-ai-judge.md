# 3. Score with code before using an AI judge

**Decision.** Every metric in the quality gate is calculated by code: the expected numbers, the right tool, the refusals, the
path the agent took. No model grades another model yet.

**Why.** A judge model has its own mistakes, costs money on every run, and can change when its version changes. If the gate
turns red, we want to know the agent got worse, not wonder about the judge.

**What we gave up.** Code cannot tell a clear explanation from a confusing one.

**When a judge comes in.** After it is tested itself: grade a sample by hand, measure how often the judge agrees, and publish
that number next to its scores. It will report first and block nothing until the agreement is good.

**Small numbers, said honestly.** 39 of 39 is not "100% accurate". The report prints a 95% range (Wilson interval), which for
39 of 39 is 91% to 100%, and for 6 of 6 attacks is 61% to 100%.

Code: [`scoring.py`](../../src/dpa/evals/scoring.py), [`trajectory.py`](../../src/dpa/evals/trajectory.py),
[`stats.py`](../../src/dpa/evals/stats.py).
