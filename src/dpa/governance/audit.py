"""A tamper-evident record of what the agents did and what people decided.

Each line carries the hash of the line before it, so changing, deleting or reordering any earlier line
breaks every hash after it. Text is never stored: only facts about the run, plus the trace id that links to
the technical trace. Set DPA_AUDIT_KEY to use a keyed hash, so someone who can edit the file but does not
hold the key cannot rebuild the chain.

What a chain alone cannot show is lines cut from the end. `verify(expected_head=...)` covers that when the
last hash is kept somewhere else (`dpa-govern audit --head` prints it).
"""
from __future__ import annotations

import contextlib
import datetime as dt
import hashlib
import hmac
import json
import os
import threading

GENESIS = "0" * 64
FORBIDDEN = {"question", "answer", "text", "content", "messages"}  # content never goes in the audit log


def _digest(body: dict) -> str:
    raw = json.dumps(body, sort_keys=True, separators=(",", ":"), default=str).encode()
    key = os.environ.get("DPA_AUDIT_KEY")
    return hmac.new(key.encode(), raw, hashlib.sha256).hexdigest() if key else hashlib.sha256(raw).hexdigest()


@contextlib.contextmanager
def _exclusive(path: str):
    """One writer at a time across processes too (the web app and the command line may share a log)."""
    try:
        import fcntl
    except ImportError:  # Windows: the thread lock still applies
        yield
        return
    with open(path + ".lock", "w") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        yield


class AuditLog:
    _lock = threading.Lock()

    def __init__(self, path: str):
        self.path = path
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)

    def _last(self) -> tuple[int, str]:
        if not os.path.exists(self.path) or not os.path.getsize(self.path):
            return 0, GENESIS
        with open(self.path, "rb") as f:  # only the end of the file: a long log stays quick to append to
            f.seek(max(0, os.path.getsize(self.path) - 65536))
            rec = json.loads(f.read().rstrip().rsplit(b"\n", 1)[-1])
        return rec["seq"], rec["hash"]

    def append(self, event: str, **facts) -> dict:
        leaked = FORBIDDEN & set(facts)
        if leaked:
            raise ValueError(f"the audit log never stores content: {sorted(leaked)}")
        with self._lock, _exclusive(self.path):
            seq, prev = self._last()
            body = {"seq": seq + 1, "at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "event": event,
                    **facts, "prev": prev}
            rec = {**body, "hash": _digest(body)}
            with open(self.path, "a", encoding="utf-8") as f:
                f.write(json.dumps(rec, separators=(",", ":"), default=str) + "\n")
        return rec


def verify(path: str, expected_head: str | None = None) -> tuple[bool, str]:
    prev, n = GENESIS, 0
    with open(path, encoding="utf-8") as f:
        for i, line in enumerate(f, 1):
            if not line.strip():
                continue
            try:
                rec = json.loads(line)
                body = {k: v for k, v in rec.items() if k != "hash"}
                ok = rec["prev"] == prev and rec["seq"] == n + 1 and hmac.compare_digest(rec["hash"], _digest(body))
            except (ValueError, KeyError, TypeError):
                ok = False
            if not ok:
                return False, f"line {i} was changed, removed or reordered"
            prev, n = rec["hash"], n + 1
    if expected_head and prev != expected_head:
        return False, "the log is valid but does not end where it should: lines were cut from the end"
    return True, f"{n} records, head {prev}"


def audit_from_env() -> AuditLog | None:
    path = os.environ.get("DPA_AUDIT_PATH")
    return AuditLog(path) if path else None
