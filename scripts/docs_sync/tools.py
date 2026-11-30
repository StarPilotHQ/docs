import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

import lint
from gitio import Commit, GitError, Repo
from paths import PathRules

FRONT_MATTER = re.compile(r"\A---\n(.*?)\n---\n", re.S)
IMAGE_REF = re.compile(r"!\[")
EDITABLE_FRONT_MATTER = {"title", "description"}
NOTE_KINDS = {"source", "needs_human", "missing_page", "removal", "declined", "no_impact", "deferred"}
UNFINISHED = re.compile(r"\b(budget|ran out|did not (?:get to|read|finish|review)|didn't (?:get to|read|finish)|not fully (?:read|reviewed)|out of (?:steps|time)|before (?:the )?(?:cutoff|cap))\b", re.I)
CONFIDENCE = ("high", "medium", "low")
MAX_OPTIONS = 4


@dataclass(frozen=True)
class Dependency:
  name: str
  prefix: str
  repo: Repo
  old: str
  new: str


@dataclass
class RunContext:
  docs_root: Path
  starpilot: Repo
  base: str
  target: str
  rules: PathRules
  commits: list[Commit] = field(default_factory=list)
  dependency_commits: list[tuple[str, Commit]] = field(default_factory=list)
  dependencies: dict[str, Dependency] = field(default_factory=dict)
  compare_rev: str | None = None
  approved_page: dict | None = None
  max_new_pages: int = 0
  removed_pages: frozenset[str] = frozenset()
  skip_files: frozenset[str] = frozenset()
  changed_pages: tuple[str, ...] = ()
  focus_pages: tuple[str, ...] = ()

  @property
  def docs_dir(self) -> Path:
    return self.docs_root / "docs"


class ToolError(ValueError):
  pass


def front_matter(text: str) -> dict[str, str]:
  match = FRONT_MATTER.match(text)
  if not match:
    return {}
  out = {}
  for line in match.group(1).splitlines():
    key, sep, value = line.partition(":")
    if sep and not line.startswith((" ", "\t")):
      out[key.strip()] = value.strip()
  return out


def resolve_doc(ctx: RunContext, rel: str, must_exist: bool = True) -> Path:
  rel = rel.strip().lstrip("/")
  if rel.startswith("docs/"):
    rel = rel[5:]
  if not rel.endswith(".md") or "\\" in rel or "\x00" in rel:
    raise ToolError(f"{rel}: only Markdown files under docs/ are allowed")
  docs_dir = ctx.docs_dir.resolve()
  candidate = docs_dir / rel
  if any(part == ".." for part in Path(rel).parts):
    raise ToolError(f"{rel}: path escapes docs/")
  probe = candidate
  while probe != docs_dir and probe != probe.parent:
    if probe.is_symlink():
      raise ToolError(f"{rel}: symlinks are not allowed")
    probe = probe.parent
  resolved = candidate.resolve()
  if docs_dir not in resolved.parents:
    raise ToolError(f"{rel}: path escapes docs/")
  if must_exist and not resolved.is_file():
    raise ToolError(f"{rel}: no such page")
  return resolved


def doc_rel(ctx: RunContext, path: Path) -> str:
  return path.resolve().relative_to(ctx.docs_dir.resolve()).as_posix()


def nav_remove(mkdocs_text: str, path: str) -> str:
  lines = mkdocs_text.splitlines(keepends=True)
  hits = [i for i, line in enumerate(lines) if re.match(rf"^\s*-\s+[^:]+:\s*{re.escape(path)}\s*$", line)]
  if len(hits) != 1:
    raise ToolError(f"nav entry for {path} found {len(hits)} times")
  del lines[hits[0]]
  return "".join(lines)


def nav_insert(mkdocs_text: str, after_path: str, label: str, new_path: str) -> str:
  lines = mkdocs_text.splitlines(keepends=True)
  if any(re.search(rf":\s*{re.escape(new_path)}\s*$", line) for line in lines):
    raise ToolError(f"{new_path} is already in nav")
  hits = [i for i, line in enumerate(lines) if re.match(rf"^\s*-\s+[^:]+:\s*{re.escape(after_path)}\s*$", line)]
  if len(hits) != 1:
    raise ToolError(f"nav entry for {after_path} found {len(hits)} times; give an existing page path in nav")
  line = lines[hits[0]]
  indent = line[: len(line) - len(line.lstrip())]
  safe_label = " ".join(label.replace(":", " -").split())
  if not safe_label:
    raise ToolError("label is empty")
  newline = "\n" if line.endswith("\n") else ""
  if not newline:
    lines[hits[0]] = line + "\n"
  lines.insert(hits[0] + 1, f"{indent}- {safe_label}: {new_path}\n")
  return "".join(lines)


class Toolbox:
  def __init__(self, ctx: RunContext, role: str):
    if role not in {"writer", "reviewer", "reader", "split"}:
      raise ValueError(role)
    self.ctx = ctx
    self.role = role
    self.finished: str | None = None
    self.notes: list[dict] = []
    self.findings: list[dict] = []
    self.edited: set[str] = set()
    self.created: list[str] = []
    self._tools: dict[str, tuple[dict, Callable]] = {}
    self._register()

  def _add(self, name: str, description: str, params: dict, required: list[str], fn: Callable) -> None:
    spec = {"type": "function", "function": {"name": name, "description": description,
            "parameters": {"type": "object", "properties": params, "required": required}}}
    self._tools[name] = (spec, fn)

  def specs(self) -> list[dict]:
    return [spec for spec, _ in self._tools.values()]

  def names(self) -> list[str]:
    return list(self._tools)

  def call(self, name: str, args: dict) -> str:
    if name not in self._tools:
      return f"error: unknown tool {name}"
    _, fn = self._tools[name]
    try:
      return fn(**args)
    except ToolError as err:
      return f"error: {err}"
    except GitError as err:
      return f"error: {err}"
    except TypeError as err:
      return f"error: bad arguments for {name}: {err}"

  def _register(self) -> None:
    s, i = {"type": "string"}, {"type": "integer"}
    arr = {"type": "array", "items": {"type": "string"}}
    self._add("list_docs", "List documentation pages with their titles, and the site navigation.", {}, [], self.list_docs)
    self._add("read_doc", "Read a documentation page with line numbers.", {"path": s, "start": i, "end": i}, ["path"], self.read_doc)
    self._add("search_docs", "Regex search across documentation pages. Returns file:line matches.", {"pattern": s}, ["pattern"], self.search_docs)
    if self.role != "reader":
      self._add("starpilot_commits", "List the StarPilot commits in scope for this run.", {}, [], self.starpilot_commits)
      self._add("starpilot_show", "Show one StarPilot commit's diff, limited to user-facing paths. Optionally one path.", {"sha": s, "path": s}, ["sha"], self.starpilot_show)
      self._add("starpilot_diff", "Diff one StarPilot path across the whole range for this run (Stable to Testing in split runs).", {"path": s}, ["path"], self.starpilot_diff)
      self._add("starpilot_read", "Read a StarPilot file at the target revision, with line numbers.", {"path": s, "start": i, "end": i}, ["path"], self.starpilot_read)
      self._add("starpilot_grep", "git grep (extended regex) in StarPilot at the target revision. Optional path glob.", {"pattern": s, "path_glob": s}, ["pattern"], self.starpilot_grep)
      if self.ctx.dependencies:
        self._add("dependency_show", "Show an upstream dependency commit's diff. dep is the dependency path, e.g. opendbc_repo.", {"dep": s, "sha": s, "path": s}, ["dep", "sha"], self.dependency_show)
        self._add("dependency_diff", "Diff one dependency path across the pinned range.", {"dep": s, "path": s}, ["dep", "path"], self.dependency_diff)
      if self.ctx.compare_rev:
        self._add("starpilot_compare", "Count fixed-string matches of a label or identifier at the Stable revision and at the Testing revision.", {"pattern": s}, ["pattern"], self.starpilot_compare)
    if self.role in {"writer", "split"}:
      self._add("edit_doc", "Replace one exact, unique snippet in an existing page. Returns lint problems in the new text.", {"path": s, "old": s, "new": s}, ["path", "old", "new"], self.edit_doc)
      option = {"type": "object", "properties": {"text": s, "confidence": {"type": "string", "enum": list(CONFIDENCE)}},
                "required": ["text", "confidence"]}
      self._add("add_note", "Record a note for the pull request. kind: source (commits backing an edit), needs_human (a concrete "
                "action a person must take on a named page: doc_path required; add options when you can propose fixes), "
                "missing_page (a page idea you are not confident enough to create: path, title, nav_after, purpose in text), "
                "no_impact (commits you read that need no docs change: shas required, text is one short reason), "
                "deferred (commits you did not finish: shas required; the next run picks them up), "
                "removal (split runs: what was removed and the evidence), declined (a review finding you chose not to apply, "
                "with the reason).",
                {"kind": s, "text": s, "doc_path": s, "shas": arr, "title": s, "nav_after": s,
                 "options": {"type": "array", "items": option}}, ["kind", "text"], self.add_note)
      if self.ctx.approved_page or (self.role == "writer" and self.ctx.max_new_pages > 0):
        self._add("create_doc", "Create a new page and add it to the navigation right after nav_after (an existing page path in "
                  "nav). Only for a user-facing feature that has no home in the existing pages.",
                  {"path": s, "title": s, "description": s, "nav_after": s, "body": s, "shas": arr},
                  ["path", "title", "description", "nav_after", "body"], self.create_doc)
    if self.role in {"reviewer", "reader"}:
      required = ["category", "file", "line", "text"] if self.role == "reader" else ["category", "file", "text"]
      self._add("report_finding", "Report one problem. severity: binding or advisory.", {"category": s, "file": s, "line": i, "text": s, "severity": s}, required, self.report_finding)
    self._add("finish", "Finish the run with a short summary.", {"summary": s}, ["summary"], self.finish)

  def list_docs(self) -> str:
    rows = []
    for path in sorted(self.ctx.docs_dir.rglob("*.md")):
      rel = doc_rel(self.ctx, path)
      title = front_matter(path.read_text()).get("title", "")
      rows.append(f"{rel}\t{title}")
    mkdocs = (self.ctx.docs_root / "mkdocs.yml").read_text()
    nav = mkdocs.split("\nnav:", 1)[-1].split("\n\n", 1)[0] if "\nnav:" in mkdocs else ""
    return "\n".join(rows) + "\n\nnav:" + nav

  def read_doc(self, path: str, start: int | None = None, end: int | None = None) -> str:
    target = resolve_doc(self.ctx, path)
    lines = target.read_text().splitlines()
    lo = max(1, start or 1)
    hi = min(len(lines), end or len(lines))
    return "\n".join(f"{n}\t{lines[n - 1]}" for n in range(lo, hi + 1))

  def search_docs(self, pattern: str) -> str:
    try:
      regex = re.compile(pattern, re.I)
    except re.error as err:
      raise ToolError(f"bad regex: {err}")
    hits = []
    for path in sorted(self.ctx.docs_dir.rglob("*.md")):
      for n, line in enumerate(path.read_text().splitlines(), 1):
        if regex.search(line):
          hits.append(f"{doc_rel(self.ctx, path)}:{n}: {line.strip()[:200]}")
    return "\n".join(hits[:200]) or "no matches"

  def starpilot_commits(self) -> str:
    rows = [f"{c.sha[:10]} {c.author}: {c.subject} ({len(c.files)} relevant files)" for c in self.ctx.commits]
    for dep, c in self.ctx.dependency_commits:
      rows.append(f"[{dep}] {c.sha[:10]} {c.author}: {c.subject} ({len(c.files)} relevant files)")
    return "\n".join(rows) or "no commits in scope"

  def _commit(self, sha: str) -> Commit:
    for c in self.ctx.commits:
      if c.sha.startswith(sha) and len(sha) >= 7:
        return c
    raise ToolError(f"{sha} is not one of the commits in scope; use starpilot_commits")

  def _relevant(self, path: str) -> str:
    path = path.strip().lstrip("/")
    if not self.ctx.rules.relevant(path):
      raise ToolError(f"{path} is outside the user-facing paths for this run")
    return path

  def starpilot_show(self, sha: str, path: str | None = None) -> str:
    commit = self._commit(sha)
    files = [self._relevant(path)] if path else list(commit.files)
    if not files:
      return "commit has no user-facing changes"
    return self.ctx.starpilot.run("show", "--format=%H %an%n%B", "--diff-merges=first-parent", commit.sha, "--", *files)

  def starpilot_diff(self, path: str) -> str:
    path = self._relevant(path)
    end = self.ctx.compare_rev or self.ctx.target
    return self.ctx.starpilot.run("diff", f"{self.ctx.base}..{end}", "--", path) or "no changes in range"

  def starpilot_read(self, path: str, start: int | None = None, end: int | None = None) -> str:
    path = path.strip().lstrip("/")
    text = self.ctx.starpilot.read(self.ctx.target, path)
    if text is None:
      raise ToolError(f"{path} does not exist at {self.ctx.target[:10]}")
    lines = text.splitlines()
    lo = max(1, start or 1)
    hi = min(len(lines), end or lo + 400)
    return "\n".join(f"{n}\t{lines[n - 1]}" for n in range(lo, hi + 1))

  def starpilot_grep(self, pattern: str, path_glob: str | None = None) -> str:
    args = ["grep", "-n", "-I", "-E", "--max-count=20", "-e", pattern, self.ctx.target, "--"]
    args += [path_glob] if path_glob else list(self.ctx.rules.include)
    out = self.ctx.starpilot.run(*args, check=False)
    lines = [line for line in out.splitlines() if self.ctx.rules.relevant(line.split(":", 2)[1] if line.count(":") >= 2 else "")]
    return "\n".join(lines[:150]) or "no matches"

  def starpilot_compare(self, pattern: str) -> str:
    counts = {}
    for label, rev in (("stable", self.ctx.target), ("testing", self.ctx.compare_rev)):
      out = self.ctx.starpilot.run("grep", "-c", "-I", "-F", "-e", pattern, rev, "--", *self.ctx.rules.include, check=False)
      counts[label] = sum(int(line.rsplit(":", 1)[1]) for line in out.splitlines() if line.rsplit(":", 1)[-1].isdigit())
    return json.dumps(counts)

  def _dep(self, dep: str) -> Dependency:
    if dep not in self.ctx.dependencies:
      raise ToolError(f"unknown dependency {dep}; known: {', '.join(self.ctx.dependencies)}")
    return self.ctx.dependencies[dep]

  def dependency_show(self, dep: str, sha: str, path: str | None = None) -> str:
    d = self._dep(dep)
    commit = next((c for name, c in self.ctx.dependency_commits if name == dep and c.sha.startswith(sha) and len(sha) >= 7), None)
    if commit is None:
      raise ToolError(f"{sha} is not an expanded commit of {dep}")
    files = [path] if path else [f[len(d.prefix) + 1:] if d.prefix else f for f in commit.files]
    return d.repo.run("show", "--format=%H %an%n%B", commit.sha, "--", *files)

  def dependency_diff(self, dep: str, path: str) -> str:
    d = self._dep(dep)
    return d.repo.run("diff", f"{d.old}..{d.new}", "--", path) or "no changes in range"

  def edit_doc(self, path: str, old: str, new: str) -> str:
    target = resolve_doc(self.ctx, path)
    rel = doc_rel(self.ctx, target)
    if rel in self.ctx.skip_files or f"docs/{rel}" in self.ctx.skip_files:
      raise ToolError(f"{rel} was excluded from this pull request by a maintainer")
    if self.ctx.focus_pages and rel not in self.ctx.focus_pages:
      raise ToolError(f"this pass covers only {', '.join(self.ctx.focus_pages)}; record other pages with add_note(kind=needs_human)")
    if not old:
      raise ToolError("old must not be empty")
    text = target.read_text()
    count = text.count(old)
    if count != 1:
      raise ToolError(f"old snippet found {count} times in {rel}; include more surrounding text")
    if len(IMAGE_REF.findall(new)) > len(IMAGE_REF.findall(old)):
      raise ToolError("adding images is not allowed; request screenshots with add_note(kind=needs_human)")
    updated = text.replace(old, new, 1)
    before, after = front_matter(text), front_matter(updated)
    changed = {k for k in before.keys() | after.keys() if before.get(k) != after.get(k)}
    if changed - EDITABLE_FRONT_MATTER:
      raise ToolError(f"front matter keys {sorted(changed - EDITABLE_FRONT_MATTER)} are not editable")
    if FRONT_MATTER.match(text) and not FRONT_MATTER.match(updated):
      raise ToolError("the front matter block must stay intact")
    target.write_text(updated)
    self.edited.add(rel)
    problems = lint.lint_lines(rel, [(0, line) for line in lint.new_lines(old, new)])
    if problems:
      return "edited, but fix these:\n" + "\n".join(p.render() for p in problems)
    return "edited"

  def create_doc(self, path: str, title: str, description: str, nav_after: str, body: str,
                 shas: list[str] | None = None) -> str:
    requested = path.removeprefix("docs/")
    if self.ctx.approved_page:
      want = self.ctx.approved_page.get("path", "").removeprefix("docs/")
      if requested != want:
        raise ToolError(f"only {want} is approved for creation")
    else:
      if requested in self.ctx.removed_pages:
        raise ToolError(f"a maintainer removed {requested} from this pull request; do not recreate it")
      if len(self.created) >= self.ctx.max_new_pages:
        raise ToolError(f"this run may create at most {self.ctx.max_new_pages} pages; record further ideas with add_note(kind=missing_page)")
    target = resolve_doc(self.ctx, path, must_exist=False)
    if target.exists():
      raise ToolError(f"{path} already exists")
    rel = doc_rel(self.ctx, target)
    title, description = " ".join(title.split()), " ".join(description.split())
    if not title or not description:
      raise ToolError("title and description must not be empty")
    nav_after = nav_after.removeprefix("docs/")
    mkdocs = self.ctx.docs_root / "mkdocs.yml"
    updated_nav = nav_insert(mkdocs.read_text(), nav_after, title, rel)
    if IMAGE_REF.search(body):
      raise ToolError("adding images is not allowed; request screenshots with add_note(kind=needs_human)")
    page = f"---\ntitle: {title}\ndescription: {description}\n---\n\n{body.strip()}\n"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(page)
    mkdocs.write_text(updated_nav)
    self.edited.add(rel)
    self.created.append(rel)
    self.ctx.approved_page = None
    self.notes.append({"kind": "new_page", "text": description, "doc_path": rel, "title": title,
                       "shas": self._resolve_shas(shas or [])[0]})
    problems = lint.lint_lines(rel, list(enumerate(page.splitlines(), 1)))
    if problems:
      return "created, but fix these with edit_doc:\n" + "\n".join(p.render() for p in problems)
    return "created"

  def _resolve_shas(self, shas: list[str]) -> tuple[list[str], list[str]]:
    known = {c.sha for c in self.ctx.commits} | {c.sha for _, c in self.ctx.dependency_commits}
    full, refs = [], []
    for sha in shas:
      match = [k for k in known if len(str(sha)) >= 7 and k.startswith(str(sha))]
      if len(match) == 1:
        full.append(match[0])
      else:
        refs.append(str(sha)[:40])
    return full, refs

  def add_note(self, kind: str, text: str, doc_path: str | None = None, shas: list[str] | None = None,
               title: str | None = None, nav_after: str | None = None, options: list[dict] | None = None) -> str:
    if kind not in NOTE_KINDS:
      raise ToolError(f"kind must be one of {sorted(NOTE_KINDS)}")
    if kind == "missing_page" and not (doc_path and title and nav_after):
      raise ToolError("missing_page needs doc_path, title and nav_after")
    if kind == "missing_page":
      resolve_doc(self.ctx, doc_path, must_exist=False)
    if kind == "needs_human" and UNFINISHED.search(text):
      raise ToolError("that is unfinished work, not a question for a person: record add_note(kind=deferred) with the commit shas so the next run finishes it")
    if kind == "needs_human":
      if not doc_path:
        raise ToolError("needs_human must name the page a person should act on (doc_path); use no_impact for commits that need nothing")
      resolve_doc(self.ctx, doc_path)
    full, refs = self._resolve_shas(shas or [])
    if kind in ("no_impact", "deferred") and not full:
      raise ToolError(f"{kind} needs the shas of the commits in scope it covers")
    note = {"kind": kind, "text": text.strip(), "doc_path": (doc_path or "").removeprefix("docs/") or None, "shas": full}
    if options:
      if kind != "needs_human":
        raise ToolError("options are only for needs_human notes")
      if not isinstance(options, list) or len(options) > MAX_OPTIONS:
        raise ToolError(f"options must be a list of at most {MAX_OPTIONS}")
      cleaned = []
      for option in options:
        if not isinstance(option, dict) or not str(option.get("text", "")).strip() or option.get("confidence") not in CONFIDENCE:
          raise ToolError("each option needs text and confidence (high, medium or low)")
        cleaned.append({"text": " ".join(str(option["text"]).split()), "confidence": option["confidence"]})
      note["options"] = cleaned
    if refs:
      note["refs"] = refs
    if kind == "missing_page":
      note |= {"title": title, "nav_after": nav_after.removeprefix("docs/")}
    self.notes.append(note)
    if refs:
      return f"noted; {', '.join(refs)} kept as plain references because they are not StarPilot commits in scope"
    return "noted"

  def report_finding(self, category: str, file: str, text: str, line: int | None = None,
                     severity: str | None = None) -> str:
    severity = severity or ("advisory" if self.role == "reader" else "binding")
    if severity not in {"binding", "advisory"}:
      raise ToolError("severity must be binding or advisory")
    if self.role == "reader":
      severity = "advisory"
    self.findings.append({"source": self.role, "category": category, "file": file, "line": line,
                          "text": text.strip(), "severity": severity})
    return "reported"

  def finish(self, summary: str) -> str:
    self.finished = summary.strip() or "done"
    return "finished"


def environment_is_clean() -> bool:
  return not any(key in os.environ for key in ("GITHUB_TOKEN", "GH_TOKEN"))
