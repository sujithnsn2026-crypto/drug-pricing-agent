"""The policy file is the rulebook, and this module makes the code obey it.

governance/policy.yaml says which models, tools and data the agents may use, who must approve what, and
whether each system is switched on. A rule that only lives in a document gets forgotten; a rule loaded at
start-up stops the system when it is broken.
"""
from __future__ import annotations

import functools
import os
from dataclasses import dataclass, field

import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
GOVERNANCE_DIR = os.path.join(ROOT, "governance")
POLICY_FILE = os.path.join(GOVERNANCE_DIR, "policy.yaml")
KILL_SWITCH_ENV = "DPA_KILL_SWITCH"  # on = no model calls. Read at every call, but a setting needs a restart to change.
KILL_SWITCH_FILE_ENV = "DPA_KILL_SWITCH_FILE"  # if this file exists, no model calls: works on a running app


class PolicyViolation(RuntimeError):
    """Something tried to run outside the approved policy."""


def killed() -> bool:
    stop_file = os.environ.get(KILL_SWITCH_FILE_ENV)
    return (os.environ.get(KILL_SWITCH_ENV, "").strip().lower() in ("1", "true", "yes", "on")
            or bool(stop_file and os.path.exists(stop_file)))


@dataclass(frozen=True)
class Policy:
    version: str
    owner: str
    reviewed: str
    next_review: str
    systems: dict
    models: dict
    tools: dict
    approvals: dict
    privacy: dict
    limits: dict = field(default_factory=dict)

    # ---- switches
    def enabled(self, system: str) -> bool:
        return not killed() and bool(self._system(system).get("enabled", False))

    def _system(self, system: str) -> dict:
        try:
            return self.systems[system]
        except KeyError:
            raise PolicyViolation(f"'{system}' is not in the AI inventory (governance/policy.yaml)") from None

    def check_live_call(self, model: str) -> None:
        """Called inside the model client itself, so no code path can reach a paid model around the policy."""
        if killed():
            raise PolicyViolation("the off switch is on: no model calls")
        if model not in self.models:
            raise PolicyViolation(f"model '{model}' is not an approved model")

    # ---- what a system may use
    def check_model(self, system: str, model: str) -> None:
        if model not in self.models or model not in self._system(system).get("models", []):
            raise PolicyViolation(f"model '{model}' is not approved for '{system}'")

    def check_tools(self, system: str, names) -> None:
        allowed = set(self._system(system).get("tools", []))
        for name in names:
            rule = self.tools.get(name)
            if rule is None or name not in allowed:
                raise PolicyViolation(f"tool '{name}' is not approved for '{system}'")
            if rule.get("action") != "read":
                raise PolicyViolation(f"tool '{name}' can {rule.get('action')}: only read tools may run without a person")

    def check_steps(self, system: str, max_steps: int) -> None:
        cap = int(self.limits.get("max_steps", max_steps))
        if max_steps > cap:
            raise PolicyViolation(f"'{system}' asked for {max_steps} steps; the policy allows {cap}")

    def needs_reason(self, decision: str) -> bool:
        return decision in self.approvals.get("reason_required_for", [])


REQUIRED = ("version", "owner", "reviewed", "next_review", "systems", "models", "tools", "approvals", "privacy")


def parse_policy(doc: dict) -> Policy:
    missing = [k for k in REQUIRED if not doc.get(k)]
    if missing:
        raise PolicyViolation(f"policy is missing: {', '.join(missing)}")
    known = {k: doc[k] for k in (*REQUIRED, "limits") if k in doc}
    p = Policy(**{**known, "version": str(doc["version"]), "reviewed": str(doc["reviewed"]),
                  "next_review": str(doc["next_review"])})
    for name, s in p.systems.items():
        for k in ("purpose", "risk_tier", "not_for", "models", "tools", "data_classes"):
            if not s.get(k):
                raise PolicyViolation(f"system '{name}' does not state its {k}")
    return p


@functools.lru_cache(maxsize=4)
def load_policy(path: str = POLICY_FILE) -> Policy:
    with open(path, encoding="utf-8") as f:
        return parse_policy(yaml.safe_load(f))
