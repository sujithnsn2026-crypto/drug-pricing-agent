# 2. Numbers must come from tools

**Decision.** Every number in an answer must appear in a tool result. If one does not, the agent gets one chance to fix it, and
after that the number is flagged to the user.

**Why.** A model can produce a price that looks right and is not. In pricing, a confident wrong number is worse than no answer.
Percentages are calculated in SQL, never by the model.

**What it cannot catch.** A real number used in the wrong place. In October 2026 the live agent said a price last changed in
January, when it had changed in September. The January date really was in the tool result, so this check passed. The cause was
a list sorted oldest first and cut at 25 rows. The fix was to sort newest first, and the case became test question `hist-06`.

**The lesson.** This check proves where a number came from. Only the test set can prove it is the right number.

Code: [`guardrails.py`](../../src/dpa/llmops/guardrails.py), function `check_grounding`.
