# 5. A rejection became a rule

**What happened.** On 19 October 2026 Price-Watch flagged a Dilantin 100 mg package that went from $0.145 to $1.739, up 1,099%.
The agent said the labeler had raised its price. Every number passed the code check. The reviewer still rejected it.

**Why it was wrong.** Three sister packages of the same product already cost $1.739. This package had only caught up with them.
The agent had looked at whether other packages *moved*. Nobody had told it to look at what they already *cost*.

**Decision.** The lesson went into code in three places:

1. **Detection** now counts sister packages that already had the new price the day before the change.
2. **The verifier** rejects "the labeler raised its price" when that count is above zero, and the agent gets one retry.
3. **A test** rebuilds the case, so it cannot come back.

On the real data, the new count for that package is 3.

**The principle.** A person should have to catch each kind of mistake only once. Rejections are the most useful data a review step
produces, because each one shows a gap between "the numbers are right" and "the story is right".

**What it does not solve.** The next wrong story will have a new shape. That is why a person still has the last word.

Code: `sisters` in the SQL of [`pricewatch.py`](../../src/dpa/ai/pricewatch.py), and
`test_verifier_catches_the_cause_a_reviewer_once_had_to_reject`.
