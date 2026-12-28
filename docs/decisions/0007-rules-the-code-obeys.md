# 7. Rules the code obeys

**The problem.** Most AI policies are documents. A document cannot stop an agent from using a new tool on a busy Friday.

**Decision.** The policy is a file the program loads. An agent with an unlisted model or tool does not start. The check also sits
inside the model client, so no code path can reach a paid model around it. Every control names its code and its test, and the build
fails if either one disappears. The [governance report](../governance.md) is written by code from those checks.

**Three choices worth questioning.**

1. **The privacy filter is plain pattern matching.** It is free, fast and easy to explain, and it misses names with no clue word next
   to them. The report prints every miss. A company with real patient data should add a trained recogniser and a reviewed process.
2. **No record, no answer.** If the audit log is on and cannot be written, the answer is withheld. A price tool can afford that. An
   emergency system could not.
3. **The rules live next to the code.** One person can review a pull request here. A large company would keep the policy in a central
   service with its own owners, so the team being governed cannot edit its own rules.

**What it found.** Building this turned up a real gap. The Price-Watch agents read FDA text through a path that skipped the filter
for hidden instructions. It is written up as incident I4.

It also caught the privacy filter damaging real questions. Run over 121,000 questions made from every real product name, the first
version read "800 mg DR tablet" as a street address. Now none of them are changed.

Code: [`src/dpa/governance`](../../src/dpa/governance), [`governance/`](../../governance), `tests/test_governance.py`.
