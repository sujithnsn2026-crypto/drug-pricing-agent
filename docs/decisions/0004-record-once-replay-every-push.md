# 4. Record once, replay on every push

**Decision.** A live eval run saves every model reply to a file. Every push replays that file through the real agent code and
the same gate. Live runs happen only when a prompt, a tool or the model changes.

**Why.** Live runs are slow, cost money and vary a little each time. Replay is free, takes seconds and gives the same result
each time, so it can block a bad change like any unit test.

**How it stays honest.** The key for each saved reply covers the prompt, the tools and the messages. Change any of them and the
replay fails with "record again". It cannot quietly pass on old answers.

**What it cannot catch.** The model itself changing. That is why the deployment has automatic upgrades switched off.

**It has already paid off.** Prompt version 2 fixed two questions and broke a third. The comparison showed it before release,
and version 3 fixed all of them.

Code: [`llm.py`](../../src/dpa/agent/llm.py), classes `RecordingClient` and `ReplayClient`.
