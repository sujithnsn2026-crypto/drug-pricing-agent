# 6. Keep a free page live, not a paid app

**Decision.** The Azure deployment is switched off. A static page on GitHub Pages stays live and rebuilds every week from fresh
public data.

**Why.** A demo that is switched off proves nothing, and one that is always on costs money for a few visitors. The two parts that
need no model, finding the moves and saying what the data proves, can run free on a GitHub runner every week.

**What the page is careful about.**

- It says "several packages moved together" or "it moved alone". It never claims a reason, because no agent or person has
  checked one that week.
- The agent section replays a recorded run and says so.

**What we gave up.** Visitors cannot ask their own question. One template in [`infra`](../../infra) brings the live agent back.

Code: [`site.py`](../../src/dpa/site.py), [`site.yml`](../../.github/workflows/site.yml).
