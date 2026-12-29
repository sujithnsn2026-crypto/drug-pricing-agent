# 1. SQL finds, AI explains, code checks

**Decision.** Price-Watch uses a model for one step only: finding the likely cause of a price jump. SQL finds the jumps, and
code re-checks every fact in the model's answer.

**Why.** "Which prices moved more than 20%?" has one right answer. SQL gives it for free, the same way every time. "Why did
it move?" needs several lookups and judgment, which is what an agent is good at. "Is that number right?" has one right
answer again, so it goes back to code.

**What we gave up.** SQL only finds jumps we thought to define. A slow rise of 3% a month never crosses the line.

**What would change our mind.** If reviewers keep finding important moves that the SQL misses, detection needs more than one rule.

Code: [`pricewatch.py`](../../src/dpa/ai/pricewatch.py), functions `detect`, `investigate_all` and `verify`.
