import copy
from dataclasses import dataclass, field
from typing import Callable

MAX_COMMITS = 60
MAX_PR_COMMITS = 180


@dataclass
class Promotion:
  stable: str
  overshoot: tuple[str, str] | None = None
  diverged: bool = False


@dataclass
class SyncRange:
  base: str
  cap: str
  kind: str
  append_pr: int | None
  commits_so_far: int = 0


@dataclass
class Decision:
  state: dict | None
  promotion: Promotion | None = None
  sync: SyncRange | None = None
  close_pr: int | None = None
  stable_only: tuple[str, str] | None = None
  reason: str = ""
  notes: list[str] = field(default_factory=list)


def decide(state: dict | None, pr_status: str | None, stable: str, testing: str,
           is_ancestor: Callable[[str, str], bool], merge_base: Callable[[str, str], str],
           mode: str = "append", max_pr_commits: int = MAX_PR_COMMITS, base_override: str | None = None) -> Decision:
  if state is None:
    return Decision(None, reason="no docs-sync-state yet; run the split bootstrap first")
  st = copy.deepcopy(state)
  pending = st.get("pending")
  if pending and pr_status in ("merged", "closed"):
    st["testing_synced"] = pending["target"]
    st["pending"] = pending = None
  open_pr = pending if pending and pr_status == "open" else None
  if base_override and not open_pr:
    st["testing_synced"] = base_override
  decision = Decision(st)

  if mode == "fresh" and open_pr:
    decision.close_pr = open_pr["pr"]
    st["pending"] = None
    open_pr = None

  synced = st["testing_synced"]
  kind = "sync"
  cap = testing

  promoted = st.get("stable_promoted")
  if stable != promoted:
    effective = stable
    diverged = False
    if not is_ancestor(stable, testing):
      effective = merge_base(stable, testing)
      diverged = True
      decision.notes.append(f"stable {stable[:10]} is not an ancestor of testing; using merge-base {effective[:10]}")
    if diverged and promoted and is_ancestor(effective, promoted):
      decision.stable_only = (promoted, stable)
      decision.notes.append(f"stable moved {promoted[:10]}..{stable[:10]} with commits that are not on testing; no docs promotion")
      st["stable_promoted"] = stable
    elif synced == effective:
      decision.promotion = Promotion(stable, diverged=diverged)
      st["stable_promoted"] = stable
    elif is_ancestor(synced, effective):
      kind = "release-prep"
      cap = effective
    elif is_ancestor(effective, synced):
      decision.promotion = Promotion(stable, overshoot=(effective, synced), diverged=diverged)
      st["stable_promoted"] = stable
    else:
      decision.promotion = Promotion(stable, overshoot=(effective, synced), diverged=True)
      st["stable_promoted"] = stable
      decision.notes.append("testing docs and stable have diverged; review the promotion carefully")

  base = open_pr["target"] if open_pr else synced
  if open_pr and kind == "release-prep" and not is_ancestor(open_pr["target"], cap):
    kind, cap = "sync", testing
  if base == cap or is_ancestor(cap, base):
    decision.reason = "docs are synced to the target"
    return decision
  if open_pr and open_pr.get("commits", 0) >= max_pr_commits:
    decision.reason = f"paused: PR #{open_pr['pr']} covers {open_pr['commits']} commits; merge it to continue"
    return decision
  decision.sync = SyncRange(base, cap, kind, open_pr["pr"] if open_pr else None,
                            open_pr.get("commits", 0) if open_pr else 0)
  return decision


def after_write(state: dict, sync: SyncRange, target: str, changed: bool, commits: int, pr: int | None) -> dict:
  st = copy.deepcopy(state)
  previous = st.get("pending") or {}
  total = sync.commits_so_far + commits
  if sync.append_pr:
    st["pending"] = {**previous, "target": target, "kind": sync.kind, "commits": total}
  elif changed:
    st["pending"] = {"pr": pr, "target": target, "kind": sync.kind, "commits": total, "base": sync.base}
  else:
    st["testing_synced"] = target
  return st
