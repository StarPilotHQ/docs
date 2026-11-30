import argparse
import base64
import json
import logging
import os
import re
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import yaml

import context as ctxmod
import decide as decmod
import lint
import prbody
from gitio import Commit, GitError, Repo, blobless_clone, ls_remote, prefetch, tree_blobs, write_branch_files
from llm import LLMClient, run_agent
from paths import PathRules
from tools import Dependency, RunContext, ToolError, Toolbox, environment_is_clean, nav_remove

log = logging.getLogger("docs_sync")

ROOT = Path(os.environ.get("DOCS_SYNC_DOCS_ROOT") or Path(__file__).resolve().parents[2]).resolve()
CONFIG = Path(os.environ.get("DOCS_SYNC_CONFIG") or ROOT / ".github" / "docs-sync").resolve()
SHA = re.compile(r"[0-9a-f]{7,40}")
STATE_BRANCH = "docs-sync-state"
BOT = ("github-actions[bot]", "41898282+github-actions[bot]@users.noreply.github.com")
BOT_ENV = {"GIT_AUTHOR_NAME": BOT[0], "GIT_AUTHOR_EMAIL": BOT[1], "GIT_COMMITTER_NAME": BOT[0], "GIT_COMMITTER_EMAIL": BOT[1]}
LABELS = {"docs-sync": "1d76db", "docs-release": "0e8a16", "docs-split": "d93f0b"}
WRITE_PERMISSIONS = {"admin", "maintain", "write"}
COMMAND = re.compile(r"^/docs-bot\s+(revise|create-page|remove-page|skip|apply|answer)\b[ \t]*(.*)", re.S)
NOTE_ID = re.compile(r"H\d{1,4}")
PAGE_PATH = re.compile(r"[A-Za-z0-9_./-]+\.md")


def env_int(name: str, default: int) -> int:
  return int(os.environ.get(name) or default)


def work_dir() -> Path:
  path = Path(os.environ.get("DOCS_SYNC_WORK") or ROOT / ".docs-sync-work").resolve()
  path.mkdir(parents=True, exist_ok=True)
  return path


def starpilot_url() -> str:
  return os.environ.get("STARPILOT_URL", "https://github.com/StarPilotHQ/StarPilot.git")


def repo_slug() -> str:
  slug = os.environ.get("GITHUB_REPOSITORY")
  if slug:
    return slug
  url = Repo(ROOT).run("remote", "get-url", "origin").strip()
  match = re.search(r"github\.com[:/](.+?)(?:\.git)?$", url)
  if not match:
    raise SystemExit("cannot determine the GitHub repository; set GITHUB_REPOSITORY")
  return match.group(1)


def configure_git_auth() -> None:
  token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
  if not token:
    return
  header = base64.b64encode(f"x-access-token:{token}".encode()).decode()
  count = int(os.environ.get("GIT_CONFIG_COUNT", "0"))
  os.environ[f"GIT_CONFIG_KEY_{count}"] = "http.https://github.com/.extraheader"
  os.environ[f"GIT_CONFIG_VALUE_{count}"] = f"AUTHORIZATION: basic {header}"
  os.environ["GIT_CONFIG_COUNT"] = str(count + 1)


def gh(*args: str, check: bool = True, input: str | None = None) -> str:
  result = subprocess.run(["gh", *args], capture_output=True, text=True, input=input)
  if check and result.returncode != 0:
    raise RuntimeError(f"gh {' '.join(args[:2])} failed: {result.stderr.strip()[:800]}")
  return result.stdout


def gh_json(*args: str):
  return json.loads(gh(*args) or "null")


def pr_status(number: int) -> str | None:
  data = gh_json("pr", "view", str(number), "-R", repo_slug(), "--json", "state")
  return {"OPEN": "open", "MERGED": "merged", "CLOSED": "closed"}.get((data or {}).get("state"))


def ensure_labels() -> None:
  for name, color in LABELS.items():
    gh("label", "create", name, "--color", color, "--force", "-R", repo_slug(), check=False)


def dispatch_publish() -> None:
  out = subprocess.run(["gh", "workflow", "run", "publish.yml", "--ref", "main", "-R", repo_slug()],
                       capture_output=True, text=True)
  if out.returncode != 0:
    log.warning("could not dispatch publish.yml: %s", out.stderr.strip())


def docs_repo() -> Repo:
  return Repo(ROOT)


def fetch_docs(repo: Repo) -> None:
  repo.run("fetch", "--quiet", "--prune", "origin", "+refs/heads/*:refs/remotes/origin/*")


def load_state(repo: Repo) -> tuple[dict | None, dict]:
  raw = repo.read(f"refs/remotes/origin/{STATE_BRANCH}", "state.json")
  return (json.loads(raw) if raw else None), {}


def load_record(repo: Repo, pr: int) -> dict | None:
  raw = repo.read(f"refs/remotes/origin/{STATE_BRANCH}", f"notes/pr-{pr}.json")
  return json.loads(raw) if raw else None


def save_state(repo: Repo, state: dict | None, records: dict[int, dict] | None = None, message: str = "update docs sync state") -> None:
  files = {}
  if state is not None:
    files["state.json"] = json.dumps(state, indent=2) + "\n"
  for pr, record in (records or {}).items():
    files[f"notes/pr-{pr}.json"] = json.dumps(record, indent=1) + "\n"
  if not files:
    return
  for attempt in range(2):
    try:
      write_branch_files(repo, "origin", STATE_BRANCH, files, message, BOT)
      return
    except GitError:
      if attempt:
        raise
      log.warning("%s moved under us; refetching and retrying", STATE_BRANCH)
      repo.run("fetch", "--quiet", "origin", f"+refs/heads/{STATE_BRANCH}:refs/remotes/origin/{STATE_BRANCH}", check=False)


RANGE_TRAILER = re.compile(r"^Docs-Sync-Range: ([0-9a-f]{40})\.\.([0-9a-f]{40})$", re.M)


def remote_sha(repo: Repo, branch: str) -> str:
  return repo.run("rev-parse", "--verify", "--quiet", f"refs/remotes/origin/{branch}^{{commit}}", check=False).strip()


def open_pr_for_head(branch: str) -> int | None:
  prs = gh_json("pr", "list", "-R", repo_slug(), "--head", branch, "--state", "open", "--json", "number") or []
  return prs[0]["number"] if prs else None


def recover_pending(repo: Repo, state: dict) -> dict:
  if state.get("pending"):
    return state
  prs = gh_json("pr", "list", "-R", repo_slug(), "--label", "docs-sync", "--state", "open", "--json", "number,headRefName") or []
  for pr in prs:
    out = repo.run("log", "-n", "50", "--format=%ae%x1f%B%x1e", f"refs/remotes/origin/{pr['headRefName']}", check=False)
    messages = [body for email, _, body in (entry.strip("\n").partition("\x1f") for entry in out.split("\x1e")) if email == BOT[1]]
    match = RANGE_TRAILER.search(messages[0]) if messages else None
    if match:
      log.warning("recovered untracked rolling PR #%s from its commit trailer", pr["number"])
      return {**state, "pending": {"pr": pr["number"], "base": match.group(1), "target": match.group(2), "kind": "sync", "commits": 0}}
  return state


def ensure_starpilot(work: Path, extra_shas: tuple[str, ...] = ()) -> Repo:
  dest = work / "starpilot.git"
  repo = blobless_clone(starpilot_url(), dest, branch="testing")
  repo.run("fetch", "--quiet", "--no-tags", "--update-head-ok", "--filter=blob:none", starpilot_url(),
           "+refs/heads/testing:refs/heads/testing", "+refs/heads/stable:refs/heads/stable")
  missing = [sha for sha in extra_shas if sha and not repo.has(sha)]
  if missing:
    repo.run("fetch", "--quiet", "--no-tags", "--filter=blob:none", starpilot_url(), *missing)
  return repo


def commit_dict(c: Commit) -> dict:
  return {"sha": c.sha, "author": c.author, "email": c.email, "subject": c.subject, "files": list(c.files)}


def commit_from(d: dict) -> Commit:
  return Commit(d["sha"], d["author"], d["email"], d["subject"], tuple(d["files"]))


def range_plan(rng: ctxmod.RangeContext) -> dict:
  return {
    "base": rng.base, "target": rng.target, "commits": [commit_dict(c) for c in rng.commits],
    "skipped": rng.skipped, "truncated": rng.truncated,
    "dependencies": [vars(b) for b in rng.bumps if b.name not in rng.unexpanded],
    "dependency_commits": [[name, commit_dict(c)] for name, c in rng.dependency_commits],
    "unexpanded": rng.unexpanded, "dependency_truncated": rng.dependency_truncated,
  }


def prefetch_target(sp: Repo, rev: str, rules: PathRules) -> None:
  try:
    prefetch(sp, starpilot_url(), tree_blobs(sp, rev, rules.relevant).values())
  except GitError as err:
    log.warning("blob prefetch failed, tools will fetch lazily: %s", err)


def maintainer_edits(repo: Repo, base_ref: str) -> str:
  rows = repo.run("log", "--format=%H%x1f%ae%x1f%an", f"{base_ref}..HEAD").splitlines()
  out = []
  for row in rows:
    sha, email, name = row.split("\x1f")
    if email == BOT[1]:
      continue
    out.append(repo.run("show", "--format=commit %H by %an%n%s", sha, "--", "docs", "mkdocs.yml")[:6000])
  return "\n\n".join(out)


def write_plan(plan: dict) -> None:
  (work_dir() / "plan.json").write_text(json.dumps(plan, indent=1))
  github_output("mode", plan["mode"])


def github_output(key: str, value: str) -> None:
  path = os.environ.get("GITHUB_OUTPUT")
  if path:
    with open(path, "a") as fh:
      fh.write(f"{key}={value}\n")


def promote(repo: Repo, sp: Repo, rules: PathRules, promotion: decmod.Promotion, previous_stable: str | None) -> int | None:
  branch = f"docs-release/{promotion.stable[:8]}"
  if not repo.run("diff", "--name-only", "refs/remotes/origin/main", "refs/remotes/origin/testing", "--", "docs", "mkdocs.yml").strip():
    log.info("testing docs match main; nothing to promote for %s", promotion.stable[:10])
    return None
  existing = gh_json("pr", "list", "-R", repo_slug(), "--head", branch, "--state", "open", "--json", "number")
  if existing:
    return existing[0]["number"]
  repo.run("push", "--quiet", "origin", f"refs/remotes/origin/testing:refs/heads/{branch}")
  lines = [f"Promotes the testing docs for StarPilot stable [`{promotion.stable[:8]}`]({prbody.STARPILOT_WEB}/commit/{promotion.stable})."]
  if previous_stable:
    lines.append(f"Stable range: [{previous_stable[:8]}...{promotion.stable[:8]}]({prbody.STARPILOT_WEB}/compare/{previous_stable}...{promotion.stable})")
  if promotion.diverged:
    lines.append("\n> [!WARNING]\n> Stable is not a straight ancestor of testing; check every change against stable.")
  if promotion.overshoot:
    start, end = promotion.overshoot
    lines.append("\n> [!WARNING]\n> Testing docs already cover commits after this stable cut. Back out docs for these if they describe behavior stable does not have:")
    try:
      over, _ = ctxmod.relevant_commits(sp, start, end, rules)
      lines += [f"> - {prbody.sha_link(c.sha)} {c.subject}" for c in over[:80]]
    except GitError as err:
      lines.append(f"> (could not list commits: {err})")
  body = "\n".join(lines)
  for pr in gh_json("pr", "list", "-R", repo_slug(), "--label", "docs-release", "--state", "open", "--json", "number") or []:
    gh("pr", "close", str(pr["number"]), "-R", repo_slug(), "--comment", "Superseded by a newer stable promotion.", check=False)
  url = gh("pr", "create", "-R", repo_slug(), "--base", "main", "--head", branch, "--label", "docs-release",
           "--title", f"docs: promote testing docs for StarPilot stable {promotion.stable[:8]}", "--body", body).strip()
  number = int(url.rstrip("/").rsplit("/", 1)[-1])
  save_state(repo, None, {number: {"kind": "release", "range": [previous_stable or promotion.stable, promotion.stable],
                                   "notes": [], "commits": 0, "skipped": 0}}, "record promotion")
  return number


def cmd_prepare(args) -> None:
  configure_git_auth()
  dry = args.mode == "dry_run"
  repo = docs_repo()
  fetch_docs(repo)
  rules = PathRules.load(CONFIG / "paths.yml")
  state, _ = load_state(repo)
  if state is None:
    log.info("no %s branch; run the split bootstrap first", STATE_BRANCH)
    return write_plan({"mode": "none", "reason": "no state"})
  state = recover_pending(repo, state)
  pending = state.get("pending")
  status = pr_status(pending["pr"]) if pending and pending.get("pr") else None
  for value in (args.base_sha, args.target_sha):
    if value and not SHA.fullmatch(value):
      raise SystemExit(f"not a commit SHA: {value!r}")
  work = work_dir()
  sp = ensure_starpilot(work, (args.target_sha, args.base_sha))
  testing = sp.rev(args.target_sha or "refs/heads/testing")
  stable = sp.rev("refs/heads/stable")
  decision = decmod.decide(state, status, stable, testing, sp.is_ancestor, sp.merge_base,
                           mode="fresh" if args.mode == "fresh" else "append",
                           max_pr_commits=env_int("DOCS_SYNC_MAX_PR_COMMITS", decmod.MAX_PR_COMMITS),
                           base_override=sp.rev(args.base_sha) if args.base_sha else None)
  if decision.stable_only:
    start, end = decision.stable_only
    relevant, _ = ctxmod.relevant_commits(sp, start, end, rules)
    if relevant:
      log.warning("stable-only commits touch user-facing code; check the stable docs by hand: %s",
                  ", ".join(f"{c.sha[:10]} {c.subject}" for c in relevant))
  for note in decision.notes:
    log.warning(note)
  new_state = decision.state
  if not dry:
    ensure_labels()
    persisted = state
    if decision.close_pr:
      save_state(repo, new_state, message="start a fresh docs sync")
      persisted = new_state
      gh("pr", "close", str(decision.close_pr), "-R", repo_slug(), "--comment", "Superseded by a fresh docs sync run.", check=False)
    if decision.promotion:
      promote(repo, sp, rules, decision.promotion, state.get("stable_promoted"))
    if new_state != persisted:
      save_state(repo, new_state, message="reconcile docs sync state")
  if decision.sync is None:
    log.info("nothing to sync: %s", decision.reason)
    if decision.reason.startswith("paused") and not dry and new_state.get("pending"):
      pr = new_state["pending"]["pr"]
      record = load_record(repo, pr) or {}
      if not record.get("paused"):
        record["paused"] = decision.reason
        gh("pr", "edit", str(pr), "-R", repo_slug(), "--body", prbody.render(record, sync_title(record), pr), check=False)
        save_state(repo, None, {pr: record}, "pause rolling PR")
    return write_plan({"mode": "none", "reason": decision.reason})

  sync = decision.sync
  rng = ctxmod.build_range(sp, sync.base, sync.cap, rules, env_int("DOCS_SYNC_MAX_COMMITS", decmod.MAX_COMMITS), work / "deps")
  retries = dict((new_state or {}).get("deferred") or {})
  retry_commits = deferred_commits(sp, rules, retries, {c.sha for c in rng.commits})
  prefetch_target(sp, rng.target, rules)
  record = {}
  if sync.append_pr:
    head = gh_json("pr", "view", str(sync.append_pr), "-R", repo_slug(), "--json", "headRefName")["headRefName"]
    repo.run("checkout", "--quiet", "-B", head, f"refs/remotes/origin/{head}")
    edits = maintainer_edits(repo, "refs/remotes/origin/testing")
    record = load_record(repo, sync.append_pr) or {}
  else:
    head = f"docs-sync/{sync.base[:8]}"
    repo.run("checkout", "--quiet", "-B", head, "refs/remotes/origin/testing")
    edits = ""
  write_plan({
    "mode": "sync", "role": "writer", "kind": sync.kind, "dry_run": dry, "branch": head, "pr": sync.append_pr,
    "remote_head": remote_sha(repo, head),
    "pr_base": "testing", "state": new_state, "sync": vars(sync), "compare_rev": None,
    "maintainer_edits": edits, "skip_files": record.get("skip_files", []), **range_plan(rng),
    "removed_pages": record.get("removed_pages", []), "max_new_pages": env_int("DOCS_SYNC_MAX_NEW_PAGES", 2),
    "carry_notes": [] if sync.append_pr else (new_state or {}).get("carry_notes", []),
    "retries": retries, "retry_shas": [c.sha for c in retry_commits],
  } | {"commits": [commit_dict(c) for c in retry_commits] + [commit_dict(c) for c in rng.commits]})


def deferred_commits(sp: Repo, rules: PathRules, retries: dict, skip: set[str]) -> list[Commit]:
  out = []
  for sha in retries:
    if sha in skip:
      continue
    try:
      found = sp.commits(f"{sha}^", sha)
    except GitError as err:
      log.warning("deferred commit %s is unreadable: %s", sha[:10], err)
      continue
    for commit in found:
      files = tuple(rules.relevant_files(commit.files))
      if files:
        out.append(Commit(commit.sha, commit.author, commit.email, commit.subject, files))
  return out


def settle_deferred(plan: dict, notes: list[dict]) -> tuple[dict, dict | None]:
  retries = plan.get("retries") or {}
  deferred = {sha for n in notes if n["kind"] == "deferred" for sha in n.get("shas", [])}
  queue, gave_up = {}, []
  for sha in sorted(deferred):
    count = retries.get(sha, 0) + 1
    if count > MAX_RETRIES:
      gave_up.append(sha)
    else:
      queue[sha] = count
  note = None
  if gave_up:
    note = {"kind": "unfinished", "text": f"Not finished after {MAX_RETRIES} retries; check these by hand.",
            "doc_path": None, "shas": gave_up}
  return queue, note


def cmd_prepare_split(args) -> None:
  configure_git_auth()
  repo = docs_repo()
  fetch_docs(repo)
  rules = PathRules.load(CONFIG / "paths.yml")
  state, _ = load_state(repo)
  if state is not None and not args.force:
    raise SystemExit("docs-sync-state already exists; the split bootstrap has run")
  work = work_dir()
  sp = ensure_starpilot(work)
  stable, testing = sp.rev("refs/heads/stable"), sp.rev("refs/heads/testing")
  rng = ctxmod.build_range(sp, stable, testing, rules, env_int("DOCS_SYNC_SPLIT_MAX_COMMITS", 400), work / "deps")
  head = "docs-split/stable"
  repo.run("checkout", "--quiet", "-B", head, "refs/remotes/origin/main")
  evidence = ctxmod.evidence_pack(ROOT, sp, stable, testing, rules, repo, stable)
  (work / "evidence.json").write_text(json.dumps(evidence, indent=1))
  plan = {"mode": "split", "role": "split", "kind": "split", "dry_run": args.dry_run, "branch": head, "pr": None,
          "remote_head": remote_sha(repo, head),
          "pr_base": "main", "state": None, "compare_rev": testing, "evidence": evidence,
          "maintainer_edits": "", "skip_files": [], **range_plan(rng)}
  plan["base"] = plan["target"] = stable
  plan["testing"] = testing
  write_plan(plan)


def parse_command_args(text: str) -> tuple[str, dict]:
  opts = dict(re.findall(r'(\w+)="([^"]*)"', text))
  rest = re.sub(r'\w+="[^"]*"', "", text).strip()
  return rest, opts


def cmd_prepare_command(args) -> None:
  configure_git_auth()
  event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text())
  comment, issue = event.get("comment") or {}, event.get("issue") or {}
  match = COMMAND.match((comment.get("body") or "").strip())
  labels = {label["name"] for label in issue.get("labels", [])}
  if not match or not issue.get("pull_request") or not labels & set(LABELS):
    return write_plan({"mode": "none", "reason": "not a bot command on a bot PR"})
  slug, number, login = repo_slug(), issue["number"], comment["user"]["login"]
  permission_out = gh("api", f"repos/{slug}/collaborators/{login}/permission", check=False)
  try:
    permission = json.loads(permission_out or "{}").get("permission")
  except json.JSONDecodeError:
    permission = None
  if permission not in WRITE_PERMISSIONS:
    gh("api", f"repos/{slug}/issues/comments/{comment['id']}/reactions", "-f", "content=confused", check=False)
    return write_plan({"mode": "none", "reason": f"{login} lacks write permission"})
  gh("api", f"repos/{slug}/issues/comments/{comment['id']}/reactions", "-f", "content=eyes", check=False)
  verb, rest = match.group(1), match.group(2).strip()
  pr = gh_json("pr", "view", str(number), "-R", slug, "--json", "headRefName,baseRefName,state,isCrossRepository")
  repo = docs_repo()
  fetch_docs(repo)
  record = load_record(repo, number)
  reply = {"pr": number, "comment_id": comment["id"], "login": login, "verb": verb}
  if pr["state"] != "OPEN" or pr["isCrossRepository"] or record is None:
    return write_plan({"mode": "none", "reason": "PR is closed, from a fork, or has no bot record", "reply": reply})
  head = pr["headRefName"]
  repo.run("checkout", "--quiet", "-B", head, f"refs/remotes/origin/{head}")
  plan = {"mode": "command", "verb": verb, "dry_run": False, "branch": head, "pr": number, "pr_base": pr["baseRefName"],
          "remote_head": remote_sha(repo, head),
          "reply": reply, "state": None, "maintainer_edits": maintainer_edits(repo, f"refs/remotes/origin/{pr['baseRefName']}"),
          "skip_files": record.get("skip_files", []), "kind": record.get("kind", "sync")}
  plan["removed_pages"] = record.get("removed_pages", [])
  if verb == "remove-page":
    target = rest.split()[0].removeprefix("docs/") if rest else ""
    added = {n["doc_path"] for n in record.get("notes", []) if n["kind"] == "new_page"}
    if target not in added or target in plan["removed_pages"]:
      return write_plan({**plan, "mode": "none", "reason": f"{target!r} is not a page the bot added in this PR"})
    if repo.read(f"refs/remotes/origin/{pr['baseRefName']}", f"docs/{target}") is not None:
      return write_plan({**plan, "mode": "none", "reason": f"docs/{target} exists on {pr['baseRefName']}; use skip instead"})
    repo.run("rm", "--quiet", "--ignore-unmatch", f"docs/{target}")
    mkdocs = ROOT / "mkdocs.yml"
    try:
      mkdocs.write_text(nav_remove(mkdocs.read_text(), target))
    except ToolError as err:
      log.warning("could not remove the nav entry for %s: %s", target, err)
    plan["removed_pages"] = sorted(set(plan["removed_pages"]) | {target})
    plan["role"] = None
    return write_plan(plan)
  if verb == "skip":
    target = rest.split()[0].removeprefix("docs/") if rest else ""
    if not PAGE_PATH.fullmatch(target) or ".." in target:
      return write_plan({**plan, "mode": "none", "reason": f"bad path {target!r}"})
    path = f"docs/{target}"
    if repo.read(f"refs/remotes/origin/{pr['baseRefName']}", path) is None:
      repo.run("rm", "--quiet", "--ignore-unmatch", path)
    else:
      repo.run("checkout", f"refs/remotes/origin/{pr['baseRefName']}", "--", path)
    plan["skip_files"] = sorted(set(plan["skip_files"]) | {target})
    plan["role"] = None
    return write_plan(plan)
  rules = PathRules.load(CONFIG / "paths.yml")
  work = work_dir()
  base, target = record["range"]
  sp = ensure_starpilot(work, (base, target, record.get("compare", "")))
  compare = record.get("compare")
  rng = ctxmod.build_range(sp, base, compare or target, rules, env_int("DOCS_SYNC_MAX_PR_COMMITS", decmod.MAX_PR_COMMITS), work / "deps")
  plan |= range_plan(rng)
  plan["base"], plan["target"], plan["compare_rev"] = base, target, compare
  plan["role"] = "split" if record.get("kind") == "split" else "writer"
  if compare:
    plan["evidence"] = record.get("evidence")
  if verb == "revise":
    if not rest:
      return write_plan({**plan, "mode": "none", "reason": "revise needs instructions"})
    plan["instructions"] = rest
  elif verb in ("apply", "answer"):
    note_id, _, detail = rest.partition(" ")
    note_id, detail = note_id.upper(), detail.strip()
    note = next((n for n in record.get("notes", []) if n.get("id") == note_id and n["kind"] == "needs_human"), None)
    if not NOTE_ID.fullmatch(note_id) or note is None:
      return write_plan({**plan, "mode": "none", "reason": f"no Needs a human item {note_id!r} in this PR"})
    if note_id in record.get("resolved", {}):
      return write_plan({**plan, "mode": "none", "reason": f"{note_id} is already resolved"})
    page = note.get("doc_path") or "the page it concerns"
    context = f"Needs a human item {note_id} on {page}: {note['text']}"
    if verb == "apply":
      options = note.get("options") or []
      if not detail.isdigit() or not 1 <= int(detail) <= len(options):
        return write_plan({**plan, "mode": "none", "reason": f"{note_id} has options 1-{len(options)}" if options else f"{note_id} has no suggested fixes; use answer"})
      choice = options[int(detail) - 1]["text"]
      plan["instructions"] = f"{context}\nA maintainer chose this fix. Apply it to {page}: {choice}"
      plan["resolve"] = {note_id: f"applied fix {detail} for @{login}"}
    else:
      if not detail:
        return write_plan({**plan, "mode": "none", "reason": "answer needs text"})
      plan["instructions"] = f"{context}\nA maintainer answered it. Update {page} to match: {detail}"
      plan["resolve"] = {note_id: f"answered by @{login}"}
  else:
    path_text, opts = parse_command_args(rest)
    wanted = path_text.split()[0].removeprefix("docs/") if path_text else ""
    note = next((n for n in record.get("notes", []) if n["kind"] == "missing_page" and n.get("doc_path") == wanted), None)
    if note is None:
      return write_plan({**plan, "mode": "none", "reason": f"no suggested page {wanted!r} in this PR"})
    plan["approved_page"] = {"path": wanted, "title": opts.get("title", note["title"]),
                             "nav_after": opts.get("after", note["nav_after"]), "purpose": note["text"]}
  prefetch_target(sp, target, rules)
  write_plan(plan)


def build_ctx(plan: dict, sp: Repo, rules: PathRules, work: Path) -> RunContext:
  deps = {}
  for d in plan.get("dependencies", []):
    dest = work / "deps" / re.sub(r"[^A-Za-z0-9_.-]", "_", d["name"])
    if dest.exists():
      deps[d["name"]] = Dependency(d["name"], d["prefix"], Repo(dest), d["old"], d["new"])
  return RunContext(
    docs_root=ROOT, starpilot=sp, base=plan["base"], target=plan["target"], rules=rules,
    commits=[commit_from(c) for c in plan.get("commits", [])],
    dependency_commits=[(name, commit_from(c)) for name, c in plan.get("dependency_commits", []) if name in deps],
    dependencies=deps, compare_rev=plan.get("compare_rev"), approved_page=plan.get("approved_page"),
    skip_files=frozenset(plan.get("skip_files", [])), focus_pages=tuple(plan.get("focus_pages", ())),
    max_new_pages=int(plan.get("max_new_pages", 0) or 0), removed_pages=frozenset(plan.get("removed_pages", [])),
  )


def prompt_text(*names: str) -> str:
  return "\n\n".join((CONFIG / name).read_text() for name in names)


def commit_lines(plan: dict) -> str:
  rows = [f"- {c['sha'][:10]} {c['author']}: {c['subject']}" for c in plan.get("commits", [])]
  for name, c in plan.get("dependency_commits", []):
    rows.append(f"- [{name}] {c['sha'][:10]} {c['author']}: {c['subject']}")
  return "\n".join(rows) or "(none)"


def split_pages(plan: dict) -> list[str]:
  evidence = plan.get("evidence") or {}
  pages = {line.split(":", 1)[0].removeprefix("docs/") for c in evidence.get("labels_only_in_testing", []) for line in c["doc_lines"]}
  pages |= {p.removeprefix("docs/") for p in evidence.get("docs_files_since_cut", [])}
  return sorted(p for p in pages if p.endswith(".md"))


def writer_batches(plan: dict, size: int) -> list[dict]:
  if plan.get("instructions") or plan.get("approved_page"):
    return [plan]
  if plan["role"] == "split":
    pages = split_pages(plan)
    chunks = [pages[i:i + 2] for i in range(0, len(pages), 2)]
    return [{**plan, "focus_pages": chunk, "batch": f"{n} of {len(chunks)}"} for n, chunk in enumerate(chunks, 1)] or [plan]
  if plan["role"] != "writer":
    return [plan]
  items = [("", c) for c in plan.get("commits", [])] + [(name, c) for name, c in plan.get("dependency_commits", [])]
  if len(items) <= size:
    return [plan]
  chunks = [items[i:i + size] for i in range(0, len(items), size)]
  batches = []
  for number, chunk in enumerate(chunks, 1):
    batches.append({**plan, "commits": [c for name, c in chunk if not name],
                    "dependency_commits": [[name, c] for name, c in chunk if name],
                    "batch": f"{number} of {len(chunks)}"})
  return batches


def writer_prompt(plan: dict, findings: list[str] | None = None) -> str:
  parts = []
  if plan.get("focus_pages"):
    parts.append(f"This is pass {plan['batch']}. Work only on these pages: {', '.join(plan['focus_pages'])}. Other passes "
                 "cover the rest. Record problems you notice on other pages with add_note(kind=needs_human).")
  elif plan.get("batch"):
    parts.append(f"This is batch {plan['batch']} of the commits in this run. Other batches run separately, and earlier "
                 "batches may already have edited pages: read a page before editing it, and do not redo their work.")
  if plan["role"] == "split":
    parts.append(f"Stable revision: {plan['target']}\nTesting revision: {plan.get('compare_rev') or plan.get('testing')}\n"
                 "StarPilot read tools are pinned to Stable. Commits below exist only in Testing.")
    parts.append("Evidence pack (labels found in Testing code but not Stable, and docs commits since the Stable cut):\n"
                 + json.dumps(plan.get("evidence") or {}, indent=1)[:30000])
  else:
    parts.append(f"StarPilot range: {plan['base']}..{plan['target']} ({plan.get('kind', 'sync')}).")
  parts.append(f"{len(plan.get('commits', []))} user-facing commits in scope ({plan.get('skipped', 0)} internal commits were dropped):\n"
               + commit_lines(plan))
  if plan.get("maintainer_edits"):
    parts.append("Maintainer edits already on this branch. Keep them as written:\n" + plan["maintainer_edits"][:20000])
  if plan.get("skip_files"):
    parts.append("Do not edit these pages: " + ", ".join(plan["skip_files"]))
  if plan.get("instructions"):
    parts.append("A maintainer asked for this revision. Apply it within the style rules:\n" + plan["instructions"])
  if plan.get("approved_page"):
    page = plan["approved_page"]
    parts.append(f"A maintainer approved creating {page['path']} titled {page['title']!r} after {page['nav_after']} in the navigation. "
                 f"Purpose: {page['purpose']}. Use create_doc, then move any content that belongs on it from other pages instead of duplicating it.")
  if findings:
    parts.append("Fix pass. Resolve these findings. Lint and binding findings must be fixed. For advisory findings, fix them "
                 "within the style rules or record add_note(kind=declined) with a reason. Only change text this run already "
                 "changed, unless a binding finding points elsewhere. Do not add sections or rewrite unrelated text:\n"
                 + "\n".join(findings))
  return "\n\n".join(parts)


def docs_diff(repo: Repo) -> str:
  repo.run("add", "--intent-to-add", "--", "docs")
  return repo.run("diff", "--unified=0", "HEAD", "--", "docs", "mkdocs.yml")


def diff_stats(repo: Repo) -> dict:
  out = repo.run("diff", "--numstat", "HEAD", "--", "docs", "mkdocs.yml")
  added = removed = files = 0
  for line in out.splitlines():
    a, r, _ = line.split("\t", 2)
    if a.isdigit():
      added, removed, files = added + int(a), removed + int(r), files + 1
  return {"added": added, "removed": removed, "files": files}


class EnvTagLoader(yaml.SafeLoader):
  pass


def _env_tag(loader, node):
  values = loader.construct_sequence(node) if isinstance(node, yaml.SequenceNode) else [loader.construct_scalar(node)]
  for name in values[:-1] if len(values) > 1 else values:
    if isinstance(name, str) and name in os.environ:
      return os.environ[name]
  return values[-1] if len(values) > 1 else None


EnvTagLoader.add_constructor("!ENV", _env_tag)
GATE_SKIP_PLUGINS = {"social", "git-committers", "git-revision-date-localized"}


def mkdocs_gate(work: Path) -> tuple[bool, str]:
  try:
    config = yaml.load((ROOT / "mkdocs.yml").read_text(), Loader=EnvTagLoader)
  except yaml.YAMLError as err:
    return False, f"mkdocs.yml does not parse: {err}"
  plugins = []
  for plugin in config.get("plugins") or []:
    name = next(iter(plugin)) if isinstance(plugin, dict) else plugin
    if name not in GATE_SKIP_PLUGINS:
      plugins.append(plugin)
  config["plugins"] = plugins
  with tempfile.NamedTemporaryFile("w", suffix=".yml", dir=ROOT, prefix=".docs-sync-gate-", delete=False) as fh:
    yaml.safe_dump(config, fh, sort_keys=False)
    gate_config = Path(fh.name)
  try:
    result = subprocess.run([sys.executable, "-m", "mkdocs", "build", "--strict", "-f", str(gate_config),
                             "--site-dir", str(work / "gate-site")], cwd=ROOT, capture_output=True, text=True)
  finally:
    gate_config.unlink(missing_ok=True)
  if result.returncode != 0 and "No module named mkdocs" in result.stderr and os.environ.get("DOCS_SYNC_ALLOW_NO_MKDOCS") == "1":
    log.warning("mkdocs is not installed; skipping the build gate (DOCS_SYNC_ALLOW_NO_MKDOCS=1)")
    return True, "mkdocs not installed"
  return result.returncode == 0, (result.stderr + result.stdout)[-4000:]


def changed_pages(repo: Repo) -> list[str]:
  out = repo.run("diff", "--name-only", "HEAD", "--", "docs")
  return [line.removeprefix("docs/") for line in out.splitlines() if line.endswith(".md") and (ROOT / line).exists()]


CAPPED: list[str] = []
MAX_RETRIES = 2
WRAP_UP_BY_ROLE = {
  "writer": ("You have used most of your budget for this run. Stop investigating. Make the edits you already have evidence "
             "for. Record every commit you have not finished with add_note(kind=deferred) and its shas; the next run "
             "picks them up. Unfinished work is never a needs_human note. Then call finish."),
  "split": ("You have used most of your budget for this pass. Stop investigating, make the edits you have evidence for, "
            "record anything uncertain with add_note(kind=needs_human), then call finish."),
  "reviewer": "You have used most of your budget. Report the findings you have confirmed, then call finish.",
  "reader": "You have used most of your budget. Report the findings you have, then call finish.",
}
STEP_DEFAULTS = {"writer": 40, "split": 80, "reviewer": 25, "reader": 12, "fix": 30}


def step_cap(kind: str) -> int:
  return env_int(f"DOCS_SYNC_STEPS_{kind.upper()}", STEP_DEFAULTS[kind])


def changed_lines(diff: str) -> dict[str, set[int]]:
  return {path.removeprefix("docs/"): {n for n, _ in lines} for path, lines in lint.added_lines(diff).items()}


def in_scope(finding: dict, changed: dict[str, set[int]], slack: int = 3) -> bool:
  lines = changed.get((finding.get("file") or "").removeprefix("docs/"))
  line = finding.get("line")
  return bool(lines) and isinstance(line, int) and any(abs(line - n) <= slack for n in lines)


def run_role(client: LLMClient, plan: dict, role: str, system_files: tuple[str, ...], user: str, sp: Repo,
             rules: PathRules, work: Path, tag: str, steps: int | None = None) -> Toolbox:
  ctx = build_ctx(plan, sp, rules, work)
  ctx.changed_pages = tuple(changed_pages(docs_repo()))
  box = Toolbox(ctx, role)
  result = run_agent(client, prompt_text(*system_files), user, box,
                     max_steps=steps or step_cap(role),
                     token_budget=env_int("DOCS_SYNC_TOKEN_BUDGET", 4_000_000),
                     transcript=work / "transcripts" / f"{tag}.json",
                     wrap_up=WRAP_UP_BY_ROLE.get(role, WRAP_UP_BY_ROLE["reviewer"]))
  log.info("%s finished in %d steps, %d tokens: %s", tag, result.steps, result.tokens, result.summary[:300])
  if result.capped:
    CAPPED.append(tag)
  return box


def review_prompt(plan: dict, diff: str, notes: list[dict] | None = None) -> str:
  no_impact = [n for n in notes or [] if n["kind"] == "no_impact"]
  claims = "\n".join(f"- {', '.join(s[:10] for s in n.get('shas', []))}: {n['text']}" for n in no_impact)
  return (f"StarPilot range: {plan['base']}..{plan['target']}. Commits in scope:\n{commit_lines(plan)}\n\n"
          + (f"Maintainer edits on this branch (the bot must not revert them):\n{plan['maintainer_edits'][:10000]}\n\n" if plan.get("maintainer_edits") else "")
          + (f"The writer marked these commits as needing no docs change. Check each against the docs with search_docs "
             f"(vehicle names, feature names, setting labels) and report any that an existing page covers as category "
             f"missed:\n{claims}\n\n" if claims else "")
          + (f"Docs diff to review:\n{diff[:60000]}" if diff.strip() else "The writer made no docs edits in this run."))


def reader_prompt(changed: dict[str, set[int]]) -> str:
  rows = [f"- {page}: lines {', '.join(str(n) for n in sorted(lines))}" for page, lines in sorted(changed.items()) if page.endswith(".md")]
  return ("Read the changed lines below as the driver described in your instructions. Read each page around those lines for "
          "context, but report only problems in the changed lines, with the line number. Open another page only when a changed "
          "line links to it. Then finish.\nChanged lines in this pull request:\n" + "\n".join(rows))


def cmd_write(args) -> None:
  if not environment_is_clean():
    raise SystemExit("refusing to run the LLM step with a GitHub token in the environment")
  work = work_dir()
  plan = json.loads((work / "plan.json").read_text())
  result = {"changed": False, "notes": [], "findings": [], "lint": [], "draft": False}
  if plan["mode"] == "none":
    return
  repo = docs_repo()
  if plan.get("role") is None:
    result["changed"] = bool(repo.run("status", "--porcelain", "--", "docs").strip())
    result["stats"] = diff_stats(repo)
    (work / "result.json").write_text(json.dumps(result, indent=1))
    return
  for key in ("OPENAI_ENDPOINT", "OPENAI_API_KEY", "OPENAI_MODEL"):
    if not os.environ.get(key):
      raise SystemExit(f"{key} is not set")
  client = LLMClient(os.environ["OPENAI_ENDPOINT"], os.environ["OPENAI_API_KEY"], os.environ["OPENAI_MODEL"])
  rules = PathRules.load(CONFIG / "paths.yml")
  sp = Repo(work / "starpilot.git")
  writer_files = ("style.md", "split.md" if plan["role"] == "split" else "writer.md")
  baseline_ok, _ = mkdocs_gate(work)

  def review(diff: str, with_reader: bool, tag: str) -> tuple[list[str], list[dict]]:
    with_reader = with_reader and bool(diff.strip())
    lint_found = [v.render() for v in lint.lint_diff(diff)]
    gate_ok, gate_log = mkdocs_gate(work)
    found = [] if gate_ok or not baseline_ok else [{"source": "mkdocs", "category": "build", "file": "mkdocs build --strict",
                                                    "line": None, "text": gate_log, "severity": "binding"}]
    roles = [("reviewer", ("style.md", "reviewer.md"), review_prompt(plan, diff, notes))]
    if with_reader:
      roles.append(("reader", ("style.md", "reader.md"), reader_prompt(changed_lines(diff))))
    with ThreadPoolExecutor(max_workers=len(roles)) as pool:
      boxes = list(pool.map(lambda r: run_role(client, plan, r[0], r[1], r[2], sp, rules, work, f"{r[0]}-{tag}"), roles))
    scope = changed_lines(diff)
    reported = [f for box in boxes for f in box.findings]
    kept = [f for f in reported if f["source"] != "reader" or in_scope(f, scope)]
    if len(kept) != len(reported):
      log.info("dropped %d reader findings outside the lines this run changed", len(reported) - len(kept))
    return lint_found, found + kept

  notes = []
  pages_left = int(plan.get("max_new_pages", 0) or 0)
  for index, batch in enumerate(writer_batches(plan, env_int("DOCS_SYNC_BATCH", 4))):
    batch = {**batch, "max_new_pages": pages_left}
    writer = run_role(client, batch, plan["role"], writer_files, writer_prompt(batch), sp, rules, work, f"writer-{index}")
    notes += writer.notes
    pages_left = max(pages_left - len(writer.created), 0)
  findings: list[dict] = []
  lint_left: list[str] = []
  diff = docs_diff(repo)
  if diff.strip() or any(n["kind"] == "no_impact" for n in notes):
    lint_left, findings = review(diff, True, "0")
    if lint_left or findings:
      rendered = [f"- lint: {line}" for line in lint_left]
      rendered += [f"- [{f['severity']}/{f['source']}] {f['file']}{':' + str(f['line']) if f.get('line') else ''} "
                   f"{f['category']}: {f['text']}" for f in findings]
      fixer = run_role(client, {**plan, "max_new_pages": 0}, plan["role"], writer_files, writer_prompt(plan, rendered), sp, rules, work, "writer-fix",
                       steps=step_cap("fix"))
      notes += fixer.notes
      had_binding = bool(lint_left) or any(f["severity"] == "binding" for f in findings)
      diff = docs_diff(repo)
      if diff.strip() and had_binding:
        lint_left, findings = review(diff, False, "1")
      elif diff.strip():
        lint_left = [v.render() for v in lint.lint_diff(diff)]
        gate_ok, gate_log = mkdocs_gate(work)
        findings = [] if gate_ok or not baseline_ok else [{"source": "mkdocs", "category": "build",
                                                          "file": "mkdocs build --strict", "line": None,
                                                          "text": gate_log, "severity": "binding"}]
      else:
        lint_left, findings = [], []

  diff = docs_diff(repo)
  result["changed"] = bool(diff.strip())
  result["findings"] = [f for f in findings if f["severity"] == "binding"]
  result["lint"] = lint_left
  for tag in CAPPED:
    notes.append({"kind": "needs_human", "text": f"The {tag} pass stopped at its budget before finishing, so its coverage "
                  "may be incomplete. Check the pages it touched and anything it did not reach.", "doc_path": None, "shas": []})
  result["notes"] = notes
  result["draft"] = bool(result["findings"] or lint_left or CAPPED)
  result["stats"] = diff_stats(repo)
  (work / "diff.patch").write_text(repo.run("diff", "HEAD", "--", "docs", "mkdocs.yml"))
  (work / "result.json").write_text(json.dumps(result, indent=1))


def sync_title(record: dict) -> str:
  kind = record.get("kind", "sync")
  if kind == "split":
    return "Removes docs for behavior that exists only in StarPilot Testing, so the stable docs match Stable."
  if kind == "release-prep":
    return "Syncs the testing docs up to the StarPilot commit about to be promoted to Stable."
  return "Keeps the testing docs in step with StarPilot `testing`."


def pr_title(plan: dict) -> str:
  if plan.get("kind") == "split":
    return "docs: split testing-only content out of the stable docs"
  if plan.get("kind") == "release-prep":
    return f"docs: sync testing docs up to StarPilot stable {plan['target'][:8]}"
  return "docs: sync testing docs with StarPilot testing"


def cmd_finalize(args) -> None:
  configure_git_auth()
  work = work_dir()
  plan = json.loads((work / "plan.json").read_text())
  if plan["mode"] == "none":
    if plan.get("reply"):
      reply(plan["reply"], f"Nothing to do: {plan.get('reason', '')}")
    return
  if not (work / "result.json").exists():
    if plan.get("reply"):
      run_url = f"{os.environ.get('GITHUB_SERVER_URL', 'https://github.com')}/{repo_slug()}/actions/runs/{os.environ.get('GITHUB_RUN_ID', '')}"
      reply(plan["reply"], f"The run failed before it produced a result: {run_url}")
    raise SystemExit("write step produced no result.json")
  result = json.loads((work / "result.json").read_text())
  repo = docs_repo()
  fetch_docs(repo)
  number = plan.get("pr")
  deferred_queue, unfinished = settle_deferred(plan, result["notes"]) if plan["mode"] == "sync" else ({}, None)
  if unfinished:
    result["notes"].append(unfinished)
  record = load_record(repo, number) if number else None
  fresh_pr = plan["mode"] == "sync" and number is None
  run_notes = (plan.get("carry_notes", []) if fresh_pr else []) + result["notes"]
  run = {"base": plan["base"], "target": plan["target"], "notes": run_notes, "findings": result["findings"],
         "lint": result["lint"], "stats": result.get("stats"), "kind": plan.get("kind"), "draft": result["draft"],
         "skip_files": plan.get("skip_files", []), "removed_pages": plan.get("removed_pages", [])}
  if result["changed"]:
    run["resolved"] = plan.get("resolve", {})
  if plan["mode"] in ("sync", "split"):
    run |= {"skipped": plan.get("skipped", 0), "commits": len(plan.get("commits", [])), "truncated": plan.get("truncated"),
            "unexpanded": plan.get("unexpanded", []), "dependency_truncated": plan.get("dependency_truncated")}
  merged = prbody.merge_record(record, run)
  if plan["mode"] == "split":
    merged |= {"compare": plan.get("compare_rev"), "evidence": plan.get("evidence")}
  body = prbody.render(merged, sync_title(merged), number)
  (work / "pr-body.md").write_text(body)
  if plan.get("dry_run"):
    log.info("dry run: diff, PR body and plan are in %s", work)
    return

  if not result["changed"]:
    if plan["mode"] == "sync":
      sync = decmod.SyncRange(**plan["sync"])
      state = decmod.after_write(plan["state"], sync, plan["target"], False, len(plan["commits"]), number)
      state["deferred"] = deferred_queue
      records = {}
      marker = f"docs: sync testing docs with StarPilot testing (no docs changes)\n\nDocs-Sync-Range: {plan['base']}..{plan['target']}"
      if number and pr_status(number) == "open":
        repo.run("commit", "--quiet", "--allow-empty", "-m", marker, env=BOT_ENV)
        push_branch(repo, plan["branch"], plan.get("remote_head", ""), rebase=True)
        gh("pr", "edit", str(number), "-R", repo_slug(), "--body", body, check=False)
        records[number] = merged
      elif number is None:
        keep = [n for n in result["notes"] if n["kind"] in ("needs_human", "missing_page")]
        state["carry_notes"] = (state.get("carry_notes") or []) + keep
        testing = remote_sha(repo, "testing")
        repo.run("checkout", "--quiet", "--detach", testing)
        repo.run("commit", "--quiet", "--allow-empty", "-m", marker, env=BOT_ENV)
        repo.run("push", "--quiet", f"--force-with-lease=refs/heads/testing:{testing}", "origin", "HEAD:refs/heads/testing")
      save_state(repo, state, records, message=f"advance docs sync to {plan['target'][:10]} (no docs changes)")
      dispatch_publish()
    elif plan["mode"] == "command":
      reply(plan["reply"], "No docs changes came out of that.")
    else:
      log.info("split found nothing to change; run split-finalize")
    return

  if number and pr_status(number) != "open":
    log.warning("PR #%s is no longer open; dropping this run", number)
    return
  if number is None:
    number = open_pr_for_head(plan["branch"])
  repo.run("add", "--all", "--", "docs", "mkdocs.yml")
  message = pr_title(plan) if plan["mode"] != "command" else f"docs: {plan['verb']} via /docs-bot ({plan['reply']['login']})"
  if plan["mode"] in ("sync", "split"):
    message += f"\n\nDocs-Sync-Range: {plan['base']}..{plan['target']}"
  repo.run("commit", "--quiet", "-m", message, env=BOT_ENV)
  push_branch(repo, plan["branch"], plan.get("remote_head", ""), rebase=number is not None)

  if number is None:
    number = create_pr(plan, body, result["draft"])
    gh("pr", "edit", str(number), "-R", repo_slug(), "--body", prbody.render(merged, sync_title(merged), number), check=False)
  else:
    gh("pr", "edit", str(number), "-R", repo_slug(), "--body", body)
    if result["draft"]:
      gh("pr", "ready", str(number), "--undo", "-R", repo_slug(), check=False)

  state = None
  if plan["mode"] == "sync":
    sync = decmod.SyncRange(**plan["sync"])
    state = decmod.after_write(plan["state"], sync, plan["target"], True, len(plan["commits"]), number)
    state["deferred"] = deferred_queue
    if fresh_pr:
      state.pop("carry_notes", None)
  save_state(repo, state, {number: merged}, f"record docs sync run for PR #{number}")
  dispatch_publish()
  if plan["mode"] == "command":
    reply(plan["reply"], f"Done. Pushed {repo.rev('HEAD')[:8]}." + (" Some findings are unresolved; see the PR body." if result["draft"] else ""))


def push_branch(repo: Repo, branch: str, expected: str, rebase: bool) -> None:
  current = remote_sha(repo, branch)
  if rebase and current and expected and current != expected:
    log.warning("%s moved from %s to %s since prepare; rebasing the bot commit", branch, expected[:10], current[:10])
    try:
      repo.run("rebase", "--quiet", "--onto", current, expected, env=BOT_ENV)
    except GitError:
      repo.run("rebase", "--abort", check=False)
      raise SystemExit(f"{branch} moved and the bot commit does not rebase cleanly; the next run redoes this range")
  repo.run("push", "--quiet", f"--force-with-lease=refs/heads/{branch}:{current}", "origin", f"HEAD:refs/heads/{branch}")


def create_pr(plan: dict, body: str, draft: bool) -> int:
  label = "docs-split" if plan["mode"] == "split" else "docs-sync"
  with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False) as fh:
    fh.write(body)
  try:
    args = ["pr", "create", "-R", repo_slug(), "--base", plan["pr_base"], "--head", plan["branch"], "--label", label,
            "--title", pr_title(plan), "--body-file", fh.name] + (["--draft"] if draft else [])
    try:
      url = gh(*args).strip()
    except RuntimeError:
      existing = open_pr_for_head(plan["branch"])
      if existing is None:
        raise
      return existing
  finally:
    os.unlink(fh.name)
  return int(url.rstrip("/").rsplit("/", 1)[-1])


def reply(info: dict, text: str) -> None:
  gh("pr", "comment", str(info["pr"]), "-R", repo_slug(), "--body", f"@{info['login']} {text}", check=False)


def cmd_split_finalize(args) -> None:
  configure_git_auth()
  repo = docs_repo()
  fetch_docs(repo)
  state, _ = load_state(repo)
  if state is not None and not args.force:
    raise SystemExit("docs-sync-state already exists")
  stable = args.stable_sha
  if stable and not SHA.fullmatch(stable):
    raise SystemExit(f"not a commit SHA: {stable!r}")
  merged = gh_json("pr", "list", "-R", repo_slug(), "--label", "docs-split", "--state", "merged", "--limit", "1", "--json", "number")
  if not stable and merged:
    record = load_record(repo, merged[0]["number"]) or {}
    stable = (record.get("range") or [None])[0]
  if not stable:
    stable = ls_remote(starpilot_url(), "refs/heads/stable")
  if not repo.has("refs/remotes/origin/testing"):
    raise SystemExit("origin/testing does not exist; push main to testing first")
  repo.run("checkout", "--quiet", "-B", "testing", "refs/remotes/origin/testing")
  if not repo.is_ancestor("refs/remotes/origin/main", "HEAD"):
    repo.run("merge", "--quiet", "-s", "ours", "refs/remotes/origin/main", "-m", "Keep testing-only docs across the stable split", env=BOT_ENV)
    repo.run("push", "--quiet", "origin", "HEAD:refs/heads/testing")
  save_state(repo, {"testing_synced": stable, "stable_promoted": stable, "pending": None}, message="seed docs sync state")
  ensure_labels()
  dispatch_publish()
  log.info("seeded %s at StarPilot stable %s", STATE_BRANCH, stable[:10])


def cmd_lint(args) -> None:
  diff = docs_repo().run("diff", "--unified=0", args.base, "--", "docs")
  violations = lint.lint_diff(diff)
  for v in violations:
    print(v.render())
  raise SystemExit(1 if violations else 0)


def main(argv=None) -> None:
  logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
  parser = argparse.ArgumentParser(prog="docs_sync")
  sub = parser.add_subparsers(dest="cmd", required=True)
  p = sub.add_parser("prepare")
  p.add_argument("--mode", choices=["append", "fresh", "dry_run"], default="append")
  p.add_argument("--base-sha", default="")
  p.add_argument("--target-sha", default="")
  p.set_defaults(fn=cmd_prepare)
  p = sub.add_parser("prepare-split")
  p.add_argument("--dry-run", action="store_true")
  p.add_argument("--force", action="store_true")
  p.set_defaults(fn=cmd_prepare_split)
  sub.add_parser("prepare-command").set_defaults(fn=cmd_prepare_command)
  sub.add_parser("write").set_defaults(fn=cmd_write)
  sub.add_parser("finalize").set_defaults(fn=cmd_finalize)
  p = sub.add_parser("split-finalize")
  p.add_argument("--stable-sha", default="")
  p.add_argument("--force", action="store_true")
  p.set_defaults(fn=cmd_split_finalize)
  p = sub.add_parser("lint")
  p.add_argument("--base", default="HEAD")
  p.set_defaults(fn=cmd_lint)
  args = parser.parse_args(argv)
  args.fn(args)


if __name__ == "__main__":
  main()
