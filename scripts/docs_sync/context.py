import json
import logging
import re
from dataclasses import dataclass, field
from pathlib import Path

from gitio import Commit, GitError, Repo, blobless_clone, snapshot
from paths import PathRules

log = logging.getLogger("docs_sync.context")

GITLINK = re.compile(r"^:(\d{6}) (\d{6}) ([0-9a-f]{40}) ([0-9a-f]{40}) \w+\t(.+)$")


@dataclass
class DependencyBump:
  name: str
  url: str
  old: str
  new: str
  prefix: str


@dataclass
class RangeContext:
  base: str
  target: str
  commits: list[Commit]
  skipped: int
  truncated: bool
  bumps: list[DependencyBump] = field(default_factory=list)
  dependency_commits: list[tuple[str, Commit]] = field(default_factory=list)
  unexpanded: list[str] = field(default_factory=list)
  dependency_truncated: bool = False


def relevant_commits(repo: Repo, base: str, target: str, rules: PathRules) -> tuple[list[Commit], int]:
  kept, skipped = [], 0
  for commit in repo.commits(base, target):
    files = tuple(rules.relevant_files(commit.files))
    if files:
      kept.append(Commit(commit.sha, commit.author, commit.email, commit.subject, files))
    else:
      skipped += 1
  return kept, skipped


def parse_upstream_sync(text: str | None) -> dict[str, tuple[str, str]]:
  if not text:
    return {}
  try:
    data = json.loads(text)
  except json.JSONDecodeError:
    return {}
  pins = {}
  upstream = data.get("upstream") or {}
  if upstream.get("url") and upstream.get("commit"):
    pins["upstream"] = (upstream["url"], upstream["commit"])
  for dep in data.get("dependencies") or []:
    if dep.get("path") and dep.get("url") and dep.get("commit"):
      pins[dep["path"]] = (dep["url"], dep["commit"])
  return pins


def parse_gitmodules(text: str | None) -> dict[str, str]:
  if not text:
    return {}
  modules, current = {}, {}
  for line in text.splitlines() + ["[submodule]"]:
    line = line.strip()
    if line.startswith("["):
      if current.get("path") and current.get("url"):
        modules[current["path"]] = current["url"]
      current = {}
      continue
    key, sep, value = line.partition("=")
    if sep:
      current[key.strip()] = value.strip()
  return modules


def dependency_bumps(repo: Repo, base: str, target: str, rules: PathRules) -> list[DependencyBump]:
  bumps = []
  old_pins = parse_upstream_sync(repo.read(base, "upstream-sync.json"))
  new_pins = parse_upstream_sync(repo.read(target, "upstream-sync.json"))
  for name, (url, new) in new_pins.items():
    old = old_pins.get(name, (url, None))[1]
    if old and old != new:
      prefix = rules.upstream_path if name == "upstream" else name
      bumps.append(DependencyBump(name, url, old, new, prefix))
  modules = parse_gitmodules(repo.read(target, ".gitmodules"))
  for line in repo.run("diff", "--raw", "--no-abbrev", base, target).splitlines():
    match = GITLINK.match(line)
    if not match or "160000" not in (match.group(1), match.group(2)):
      continue
    old, new, path = match.group(3), match.group(4), match.group(5)
    if set(old) == {"0"} or set(new) == {"0"} or path not in modules:
      continue
    bumps.append(DependencyBump(path, modules[path], old, new, path))
  return bumps


def expand_dependency(bump: DependencyBump, cache: Path, rules: PathRules) -> tuple[Repo, list[Commit]]:
  dest = cache / re.sub(r"[^A-Za-z0-9_.-]", "_", bump.name)
  repo = blobless_clone(bump.url, dest)
  missing = [sha for sha in (bump.old, bump.new) if not repo.has(sha)]
  if missing:
    repo.fetch(bump.url, *missing)
  commits = []
  for commit in repo.commits(bump.old, bump.new):
    rooted = tuple(f"{bump.prefix}/{f}" if bump.prefix else f for f in commit.files)
    files = tuple(rules.relevant_files(rooted))
    if files:
      commits.append(Commit(commit.sha, commit.author, commit.email, commit.subject, files))
  return repo, commits


def build_range(repo: Repo, base: str, cap: str, rules: PathRules, max_commits: int, dep_cache: Path | None) -> RangeContext:
  commits, skipped = relevant_commits(repo, base, cap, rules)
  target, truncated = cap, False
  if len(commits) > max_commits:
    commits = commits[:max_commits]
    target, truncated = commits[-1].sha, True
    _, skipped = relevant_commits(repo, base, target, rules)
  ctx = RangeContext(base, target, commits, skipped, truncated)
  if dep_cache is None:
    return ctx
  ctx.bumps = dependency_bumps(repo, base, target, rules)
  room = max(max_commits - len(commits), 0)
  for bump in ctx.bumps:
    if not rules.covers_prefix(bump.prefix):
      continue
    try:
      _, dep_commits = expand_dependency(bump, dep_cache, rules)
    except GitError as err:
      log.warning("could not expand %s: %s", bump.name, err)
      ctx.unexpanded.append(bump.name)
      continue
    if len(dep_commits) > room:
      dep_commits = dep_commits[:room]
      ctx.dependency_truncated = True
    room -= len(dep_commits)
    ctx.dependency_commits.extend((bump.name, c) for c in dep_commits)
  return ctx


BOLD = re.compile(r"\*\*([^*\n]{3,60})\*\*")
CODE_ID = re.compile(r"`([A-Za-z][A-Za-z0-9_]{3,60})`")


def evidence_pack(docs_root: Path, repo: Repo, stable: str, testing: str, rules: PathRules,
                  docs_repo: Repo, since_rev: str) -> dict:
  labels: dict[str, list[str]] = {}
  for path in sorted((docs_root / "docs").rglob("*.md")):
    rel = path.relative_to(docs_root).as_posix()
    for n, line in enumerate(path.read_text().splitlines(), 1):
      for match in BOLD.findall(line) + CODE_ID.findall(line):
        labels.setdefault(match.strip(), []).append(f"{rel}:{n}")
  texts = {name: snapshot(repo, rev, rules.relevant) for name, rev in (("stable", stable), ("testing", testing))}
  candidates = []
  for label, where in sorted(labels.items()):
    counts = {name: sum(text.count(label) for text in files.values()) for name, files in texts.items()}
    if counts["testing"] > 0 and counts["stable"] == 0:
      candidates.append({"label": label, "doc_lines": where, **counts})
  since = repo.commit_date(since_rev)
  doc_commits = docs_repo.run("log", f"--since={since}", "--format=%h %an %cI %s", "refs/remotes/origin/main", "--", "docs").strip()
  doc_files = docs_repo.run("log", f"--since={since}", "--name-only", "--format=", "refs/remotes/origin/main", "--", "docs").split()
  return {"labels_only_in_testing": candidates, "docs_commits_since_stable_cut": doc_commits.splitlines(),
          "docs_files_since_cut": sorted(set(doc_files))}
