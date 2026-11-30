import io
import json
import os
import shutil
import subprocess
import urllib.error
from pathlib import Path

import pytest

import context as ctxmod
import decide as decmod
import docs_sync
import lint
import prbody
from gitio import Repo, write_branch_files
from llm import LLMClient, LLMError, run_agent
from paths import PathRules
from tools import RunContext, Toolbox, nav_insert, nav_remove, ToolError

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[1]
RULES = PathRules.load(REPO_ROOT / ".github" / "docs-sync" / "paths.yml")


def sh(cwd, *args, env=None):
  full = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com",
          "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.com", **(env or {})}
  return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True, env=full).stdout.strip()


def commit_file(repo: Path, path: str, content: str, message: str) -> str:
  target = repo / path
  target.parent.mkdir(parents=True, exist_ok=True)
  target.write_text(content)
  sh(repo, "add", path)
  sh(repo, "commit", "-q", "-m", message)
  return sh(repo, "rev-parse", "HEAD")


def init_repo(path: Path) -> Path:
  path.mkdir(parents=True, exist_ok=True)
  sh(path, "init", "-q", "-b", "testing")
  return path



LINE = ["a", "b", "c", "d", "e", "f"]


def linear_ancestor(x, y):
  return LINE.index(x) <= LINE.index(y)


def mb(x, y):
  return LINE[min(LINE.index(x), LINE.index(y))]


def state(synced="b", promoted="b", pending=None):
  return {"testing_synced": synced, "stable_promoted": promoted, "pending": pending}


def test_no_state_is_a_noop():
  d = decmod.decide(None, None, "b", "d", linear_ancestor, mb)
  assert d.sync is None and d.state is None and "bootstrap" in d.reason


def test_fresh_sync_from_synced_to_testing():
  d = decmod.decide(state(), None, "b", "d", linear_ancestor, mb)
  assert d.sync.base == "b" and d.sync.cap == "d" and d.sync.append_pr is None and d.promotion is None


def test_open_pr_appends_from_its_target():
  d = decmod.decide(state(pending={"pr": 5, "target": "c", "commits": 10}), "open", "b", "e", linear_ancestor, mb)
  assert d.sync.base == "c" and d.sync.append_pr == 5 and d.sync.commits_so_far == 10


def test_merged_pr_advances_synced():
  d = decmod.decide(state(pending={"pr": 5, "target": "c", "commits": 10}), "merged", "b", "e", linear_ancestor, mb)
  assert d.state["testing_synced"] == "c" and d.state["pending"] is None and d.sync.base == "c" and d.sync.append_pr is None


def test_closed_pr_counts_as_reviewed():
  d = decmod.decide(state(pending={"pr": 5, "target": "c"}), "closed", "b", "c", linear_ancestor, mb)
  assert d.state["testing_synced"] == "c" and d.sync is None


def test_fresh_mode_closes_open_pr():
  d = decmod.decide(state(pending={"pr": 5, "target": "c"}), "open", "b", "e", linear_ancestor, mb, mode="fresh")
  assert d.close_pr == 5 and d.sync.base == "b" and d.sync.append_pr is None


def test_stable_move_triggers_release_prep_capped_at_stable():
  d = decmod.decide(state(), None, "d", "f", linear_ancestor, mb)
  assert d.sync.kind == "release-prep" and d.sync.cap == "d" and d.promotion is None


def test_promotes_when_synced_reaches_stable_then_keeps_syncing():
  d = decmod.decide(state(synced="d"), None, "d", "f", linear_ancestor, mb)
  assert d.promotion.stable == "d" and d.promotion.overshoot is None
  assert d.state["stable_promoted"] == "d" and d.sync.base == "d" and d.sync.cap == "f"


def test_overshoot_promotes_and_lists_range():
  d = decmod.decide(state(synced="e"), None, "d", "f", linear_ancestor, mb)
  assert d.promotion.overshoot == ("d", "e")


def test_diverged_stable_uses_merge_base():
  def anc(x, y):
    if x == "x":
      return y == "x"
    if y == "x":
      return linear_ancestor(x, "b")
    return linear_ancestor(x, y)
  d = decmod.decide(state(synced="a", promoted="a"), None, "x", "e", anc, lambda a, b: "b")
  assert d.sync.kind == "release-prep" and d.sync.cap == "b" and d.notes


def test_release_prep_falls_back_when_open_pr_is_past_stable():
  d = decmod.decide(state(pending={"pr": 3, "target": "e"}), "open", "d", "f", linear_ancestor, mb)
  assert d.sync.kind == "sync" and d.sync.cap == "f"


def test_paused_when_pr_is_full():
  d = decmod.decide(state(pending={"pr": 5, "target": "c", "commits": 200}), "open", "b", "e", linear_ancestor, mb)
  assert d.sync is None and d.reason.startswith("paused")


def test_already_synced():
  d = decmod.decide(state(synced="d"), None, "b", "d", linear_ancestor, mb)
  assert d.sync is None and "synced" in d.reason


def test_after_write_variants():
  fresh = decmod.SyncRange("b", "d", "sync", None, 0)
  st = decmod.after_write(state(), fresh, "d", True, 7, 12)
  assert st["pending"] == {"pr": 12, "target": "d", "kind": "sync", "commits": 7, "base": "b"}
  assert decmod.after_write(state(), fresh, "d", False, 7, None)["testing_synced"] == "d"
  append = decmod.SyncRange("c", "e", "sync", 12, 7)
  st = decmod.after_write(state(pending={"pr": 12, "target": "c", "commits": 7, "base": "b"}), append, "e", False, 3, 12)
  assert st["pending"]["target"] == "e" and st["pending"]["commits"] == 10 and st["pending"]["base"] == "b"



@pytest.mark.parametrize("text", [
  "This toggle is now available on all cars.",
  "Speed Limit Controller no longer needs a restart.",
  "Previously the button was blue.",
  "The option was renamed to **Boost**.",
  "As of this release you can pick a model.",
  "Supported in v0.9.4 and later.",
  "Added in November 2026.",
  "A seamless experience.",
  "It serves as the entry point.",
  "Use it in order to save time.",
  "Pick one \u2014 or both.",
  "Coming soon to more cars.",
  "This feature has been added for Honda.",
])
def test_lint_flags(text):
  assert lint.lint_line("x.md", 1, text)


@pytest.mark.parametrize("text", [
  "Tap **Manage** beside the group you need.",
  "The model is used to steer the car.",
  "Create a new ticket in Discord.",
  "Run `pip install mkdocs==1.6.1` first.",
  "See [the guide](https://example.com/v1.2.3/page).",
  "Hold the button for 2 seconds, then release it.",
  "Select coverage under **Canada \u2014 Provinces and territories**.",
  "Tap **New Ticket** in Discord.",
])
def test_lint_allows(text):
  assert not lint.lint_line("x.md", 1, text)


def test_added_lines_tracks_numbers():
  diff = "diff --git a/docs/a.md b/docs/a.md\n--- a/docs/a.md\n+++ b/docs/a.md\n@@ -3,0 +4,2 @@\n+first is now here\n+second\n"
  assert lint.added_lines(diff) == {"docs/a.md": [(4, "first is now here"), (5, "second")]}
  assert [v.line for v in lint.lint_diff(diff)] == [4]



@pytest.mark.parametrize("path,ok", [
  ("openpilot/starpilot/galaxy/web/js/app.js", True),
  ("openpilot/starpilot/car/gm/tests/test_x.py", False),
  ("opendbc_repo/opendbc/car/subaru/carstate.py", True),
  ("opendbc_repo/opendbc/safety/modes/subaru.h", True),
  ("opendbc_repo/opendbc/safety/tests/test_subaru.py", False),
  ("services/companion-bot/referrals.mjs", False),
  ("tinygrad_repo/tinygrad/llm/serve.py", False),
  ("upstream-sync.json", True),
  ("launch_env.sh", True),
  (".github/workflows/x.yml", False),
  ("openpilot/selfdrive/ui/assets/icon.png", False),
])
def test_path_rules(path, ok):
  assert RULES.relevant(path) is ok



@pytest.fixture
def docs_root(tmp_path):
  root = tmp_path / "docs-repo"
  (root / "docs" / "usage").mkdir(parents=True)
  (root / "docs" / "usage" / "settings.md").write_text(
    "---\ntitle: Settings\ndescription: Configure things.\n---\n\n# Settings\n\nTap **Manage** to open a group.\n\nOther text.\n")
  (root / "docs" / "faq.md").write_text("# FAQ\n\nSee [settings](./usage/settings.md).\n")
  shutil.copy(REPO_ROOT / "mkdocs.yml", root / "mkdocs.yml")
  return root


def make_ctx(root, **kw):
  sp = kw.pop("starpilot", Repo(root))
  return RunContext(docs_root=root, starpilot=sp, base="HEAD", target="HEAD", rules=RULES, **kw)


def test_read_and_search(docs_root):
  box = Toolbox(make_ctx(docs_root), "writer")
  assert "Tap **Manage**" in box.call("read_doc", {"path": "usage/settings.md"})
  assert "usage/settings.md:8" in box.call("search_docs", {"pattern": "Manage"})
  assert "nav:" in box.call("list_docs", {})


@pytest.mark.parametrize("path", ["../mkdocs.yml", "/etc/passwd", "usage/../../mkdocs.yml", "mkdocs.yml", "usage/settings.txt"])
def test_path_guards(docs_root, path):
  box = Toolbox(make_ctx(docs_root), "writer")
  assert box.call("read_doc", {"path": path}).startswith("error")


def test_symlink_rejected(docs_root, tmp_path):
  outside = tmp_path / "outside.md"
  outside.write_text("secret")
  (docs_root / "docs" / "link.md").symlink_to(outside)
  box = Toolbox(make_ctx(docs_root), "writer")
  assert box.call("read_doc", {"path": "link.md"}).startswith("error")


def test_edit_doc_unique_and_lint_feedback(docs_root):
  box = Toolbox(make_ctx(docs_root), "writer")
  assert "found 0 times" in box.call("edit_doc", {"path": "usage/settings.md", "old": "nope", "new": "x"})
  result = box.call("edit_doc", {"path": "usage/settings.md", "old": "Other text.", "new": "This is now different."})
  assert result.startswith("edited, but fix") and "changelog" in result
  assert "This is now different." in (docs_root / "docs" / "usage" / "settings.md").read_text()
  assert box.edited == {"usage/settings.md"}


def test_edit_doc_guards(docs_root):
  box = Toolbox(make_ctx(docs_root, skip_files=frozenset({"faq.md"})), "writer")
  assert "front matter" in box.call("edit_doc", {"path": "usage/settings.md", "old": "title: Settings\ndescription", "new": "title: Settings\nhide: [nav]\ndescription"})
  assert box.call("edit_doc", {"path": "usage/settings.md", "old": "title: Settings", "new": "title: Driving settings"}) == "edited"
  assert "images" in box.call("edit_doc", {"path": "usage/settings.md", "old": "Other text.", "new": "![x](a.png)"})
  assert "excluded" in box.call("edit_doc", {"path": "faq.md", "old": "FAQ", "new": "Questions"})


def test_reader_has_no_code_or_write_tools(docs_root):
  names = Toolbox(make_ctx(docs_root), "reader").names()
  assert "edit_doc" not in names and not any(n.startswith("starpilot") for n in names) and "report_finding" in names


def test_reviewer_cannot_edit(docs_root):
  names = Toolbox(make_ctx(docs_root), "reviewer").names()
  assert "edit_doc" not in names and "starpilot_show" in names


def test_create_doc_only_for_approved_page(docs_root):
  ctx = make_ctx(docs_root, approved_page={"path": "usage/boost.md"})
  box = Toolbox(ctx, "writer")
  assert "only usage/boost.md" in box.call("create_doc", {"path": "usage/other.md", "title": "T", "description": "D", "nav_after": "usage/settings.md", "body": "x"})
  out = box.call("create_doc", {"path": "usage/boost.md", "title": "End to End Boost", "description": "Tune boost.", "nav_after": "usage/settings.md", "body": "Boost raises acceleration."})
  assert out == "created"
  nav = (docs_root / "mkdocs.yml").read_text()
  assert "          - Settings: usage/settings.md\n          - End to End Boost: usage/boost.md\n" in nav
  assert "create_doc" in box.names()


def test_nav_insert_errors():
  text = "nav:\n  - A: a.md\n  - B: b.md\n"
  with pytest.raises(ToolError):
    nav_insert(text, "missing.md", "X", "x.md")
  with pytest.raises(ToolError):
    nav_insert(text, "a.md", "X", "b.md")
  assert nav_insert(text, "a.md", "X: y", "x.md") == "nav:\n  - A: a.md\n  - X - y: x.md\n  - B: b.md\n"


def test_add_note_validates(docs_root):
  box = Toolbox(make_ctx(docs_root), "writer")
  assert box.call("add_note", {"kind": "bogus", "text": "x"}).startswith("error")
  assert "missing_page needs" in box.call("add_note", {"kind": "missing_page", "text": "x"})
  assert "kept as plain references" in box.call("add_note", {"kind": "source", "text": "x", "shas": ["deadbeef"]})
  assert box.call("add_note", {"kind": "needs_human", "text": "recapture screenshot", "doc_path": "docs/faq.md"}) == "noted"
  assert box.notes[-1]["doc_path"] == "faq.md"


def test_unknown_tool_and_bad_args(docs_root):
  box = Toolbox(make_ctx(docs_root), "writer")
  assert box.call("bash", {}).startswith("error: unknown tool")
  assert box.call("read_doc", {"nope": 1}).startswith("error: bad arguments")



@pytest.fixture
def histories(tmp_path):
  dep = init_repo(tmp_path / "opendbc")
  d1 = commit_file(dep, "opendbc/car/honda/values.py", "a=1\n", "honda base")
  commit_file(dep, "opendbc/car/honda/tests/test_x.py", "t\n", "honda tests")
  d3 = commit_file(dep, "opendbc/car/honda/values.py", "a=2\n", "Add Honda Accord 2026")
  sp = init_repo(tmp_path / "starpilot")
  pins = lambda c: json.dumps({"upstream": {"url": "https://example.invalid/openpilot.git", "commit": "1" * 40},
                               "dependencies": [{"path": "opendbc_repo", "url": dep.as_uri(), "commit": c}]})
  base = commit_file(sp, "upstream-sync.json", pins(d1), "pin")
  commit_file(sp, "openpilot/starpilot/car/gm/tests/test_volt.py", "x\n", "Test Volt resume cadence")
  c2 = commit_file(sp, "openpilot/starpilot/galaxy/web/js/toggles.js", "label('End to End Boost')\n", "Add End to End Boost")
  commit_file(sp, "services/companion-bot/x.mjs", "y\n", "bot thing")
  c4 = commit_file(sp, "upstream-sync.json", pins(d3), "sync opendbc")
  return {"dep": dep, "sp": sp, "base": base, "c2": c2, "c4": c4, "d1": d1, "d3": d3}


def test_relevant_commits_and_cap(histories):
  repo = Repo(histories["sp"])
  commits, skipped = ctxmod.relevant_commits(repo, histories["base"], histories["c4"], RULES)
  assert [c.subject for c in commits] == ["Add End to End Boost", "sync opendbc"] and skipped == 2
  rng = ctxmod.build_range(repo, histories["base"], histories["c4"], RULES, 1, None)
  assert rng.truncated and rng.target == histories["c2"] and len(rng.commits) == 1


def test_dependency_pin_bump_expansion(histories, tmp_path):
  repo = Repo(histories["sp"])
  rng = ctxmod.build_range(repo, histories["base"], histories["c4"], RULES, 60, tmp_path / "deps")
  assert [b.name for b in rng.bumps] == ["opendbc_repo"]
  assert [(n, c.subject) for n, c in rng.dependency_commits] == [("opendbc_repo", "Add Honda Accord 2026")]
  assert rng.dependency_commits[0][1].files == ("opendbc_repo/opendbc/car/honda/values.py",)


def test_dependency_clone_failure_is_reported(histories, tmp_path):
  sp = histories["sp"]
  data = json.loads((sp / "upstream-sync.json").read_text())
  data["dependencies"][0]["url"] = (tmp_path / "gone").as_uri()
  data["dependencies"][0]["commit"] = "2" * 40
  c5 = commit_file(sp, "upstream-sync.json", json.dumps(data), "broken pin")
  rng = ctxmod.build_range(Repo(sp), histories["c4"], c5, RULES, 60, tmp_path / "deps")
  assert rng.unexpanded == ["opendbc_repo"] and not rng.dependency_commits


def test_gitlink_detection(tmp_path):
  dep = init_repo(tmp_path / "panda")
  p1 = commit_file(dep, "board/safety.h", "1\n", "one")
  p2 = commit_file(dep, "board/safety.h", "2\n", "two")
  sp = init_repo(tmp_path / "sp2")
  (sp / ".gitmodules").write_text(f'[submodule "panda"]\n\tpath = panda\n\turl = {dep.as_uri()}\n')
  sh(sp, "add", ".gitmodules")
  sh(sp, "update-index", "--add", "--cacheinfo", f"160000,{p1},panda")
  sh(sp, "commit", "-q", "-m", "add panda")
  base = sh(sp, "rev-parse", "HEAD")
  sh(sp, "update-index", "--cacheinfo", f"160000,{p2},panda")
  sh(sp, "commit", "-q", "-m", "bump panda")
  target = sh(sp, "rev-parse", "HEAD")
  bumps = ctxmod.dependency_bumps(Repo(sp), base, target, RULES)
  assert [(b.name, b.old, b.new, b.url) for b in bumps] == [("panda", p1, p2, dep.as_uri())]


def test_parse_gitmodules():
  text = '[submodule "a"]\n\tpath = a\n\turl = https://x/a.git\n[submodule "b"]\n\tpath = lib/b\n\turl = ../b.git\n'
  assert ctxmod.parse_gitmodules(text) == {"a": "https://x/a.git", "lib/b": "../b.git"}


def test_evidence_pack_finds_testing_only_labels(histories, tmp_path):
  sp = histories["sp"]
  root = tmp_path / "docs-repo"
  (root / "docs").mkdir(parents=True)
  (root / "docs" / "op.md").write_text("Turn on **End to End Boost** for more pull.\nTap **Manage**.\n")
  init_docs = root
  sh(init_docs, "init", "-q", "-b", "main")
  sh(init_docs, "add", ".")
  sh(init_docs, "commit", "-q", "-m", "docs")
  sh(init_docs, "update-ref", "refs/remotes/origin/main", "HEAD")
  pack = ctxmod.evidence_pack(root, Repo(sp), histories["base"], histories["c4"], RULES, Repo(root), histories["base"])
  labels = {c["label"]: c for c in pack["labels_only_in_testing"]}
  assert "End to End Boost" in labels and labels["End to End Boost"]["doc_lines"] == ["docs/op.md:1"]
  assert "Manage" not in labels


def test_starpilot_tools_on_fixture(histories, docs_root):
  sp = Repo(histories["sp"])
  commits, _ = ctxmod.relevant_commits(sp, histories["base"], histories["c4"], RULES)
  ctx = RunContext(docs_root=docs_root, starpilot=sp, base=histories["base"], target=histories["c4"], rules=RULES, commits=commits)
  box = Toolbox(ctx, "writer")
  assert "Add End to End Boost" in box.call("starpilot_commits", {})
  assert "End to End Boost" in box.call("starpilot_show", {"sha": histories["c2"][:10]})
  assert "outside the user-facing" in box.call("starpilot_diff", {"path": "services/companion-bot/x.mjs"})
  assert "toggles.js:1" in box.call("starpilot_grep", {"pattern": "Boost"})
  assert "not one of the commits" in box.call("starpilot_show", {"sha": histories["base"][:10]})
  assert box.call("add_note", {"kind": "source", "text": "Documented Boost", "doc_path": "usage/settings.md", "shas": [histories["c2"][:8]]}) == "noted"
  assert box.notes[0]["shas"] == [histories["c2"]]


def test_write_branch_files_roundtrip(tmp_path):
  remote = tmp_path / "remote.git"
  sh(tmp_path, "init", "-q", "--bare", str(remote))
  local = init_repo(tmp_path / "local")
  commit_file(local, "README.md", "x\n", "init")
  sh(local, "remote", "add", "origin", str(remote))
  repo = Repo(local)
  first = write_branch_files(repo, "origin", "docs-sync-state", {"state.json": "{}\n"}, "seed", ("bot", "bot@x"))
  second = write_branch_files(repo, "origin", "docs-sync-state", {"notes/pr-1.json": "[]\n"}, "notes", ("bot", "bot@x"))
  assert sh(remote, "rev-parse", "docs-sync-state") == second
  assert sh(remote, "rev-parse", f"{second}^") == first
  assert sh(remote, "show", "docs-sync-state:state.json") == "{}"
  assert sh(remote, "ls-tree", "-r", "--name-only", "docs-sync-state").split() == ["notes/pr-1.json", "state.json"]
  assert sh(local, "status", "--porcelain") == ""



class FakeHTTP:
  def __init__(self, responses):
    self.responses = list(responses)
    self.requests = []

  def __call__(self, request, timeout):
    self.requests.append(json.loads(request.data))
    item = self.responses.pop(0)
    if isinstance(item, Exception):
      raise item
    return io.BytesIO(json.dumps(item).encode())


def tool_reply(name, args, call_id="c1"):
  return {"choices": [{"message": {"role": "assistant", "content": None, "tool_calls": [
    {"id": call_id, "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}]}}],
    "usage": {"total_tokens": 100}}


def test_agent_loop_runs_tools_and_retries(docs_root):
  rate_limited = urllib.error.HTTPError("u", 429, "slow down", {}, io.BytesIO(b"rate"))
  http = FakeHTTP([rate_limited, tool_reply("read_doc", {"path": "faq.md"}), tool_reply("finish", {"summary": "nothing to do"}, "c2")])
  client = LLMClient("https://llm.example/v1", "k", "m", opener=http, sleep=lambda s: None)
  box = Toolbox(make_ctx(docs_root), "writer")
  result = run_agent(client, "sys", "user", box, transcript=docs_root / "t.json")
  assert result.summary == "nothing to do" and result.steps == 2
  tool_msg = http.requests[-1]["messages"][-1]
  assert tool_msg["role"] == "tool" and "FAQ" in tool_msg["content"]
  assert http.requests[0]["tools"] and json.loads((docs_root / "t.json").read_text())


def test_agent_requires_tool_calling(docs_root):
  text = {"choices": [{"message": {"role": "assistant", "content": "I would edit the docs."}}], "usage": {}}
  client = LLMClient("https://llm.example/v1/chat/completions", "k", "m", opener=FakeHTTP([text, text]), sleep=lambda s: None)
  with pytest.raises(LLMError, match="tool calling"):
    run_agent(client, "s", "u", Toolbox(make_ctx(docs_root), "writer"))


def test_agent_step_cap(docs_root):
  replies = [tool_reply("list_docs", {}, f"c{i}") for i in range(3)]
  client = LLMClient("https://llm.example/v1", "k", "m", opener=FakeHTTP(replies), sleep=lambda s: None)
  result = run_agent(client, "s", "u", Toolbox(make_ctx(docs_root), "writer"), max_steps=3)
  assert result.capped and result.steps == 3


def test_non_retryable_http_error(docs_root):
  bad = urllib.error.HTTPError("u", 401, "nope", {}, io.BytesIO(b"bad key"))
  client = LLMClient("https://llm.example/v1", "k", "m", opener=FakeHTTP([bad]), sleep=lambda s: None)
  with pytest.raises(LLMError, match="HTTP 401"):
    client.chat([], [])



@pytest.mark.parametrize("body,verb,rest", [
  ("/docs-bot revise Use the on-screen label", "revise", "Use the on-screen label"),
  ("/docs-bot create-page usage/boost.md title=\"Boost\"", "create-page", "usage/boost.md title=\"Boost\""),
  ("/docs-bot skip docs/faq.md", "skip", "docs/faq.md"),
])
def test_command_regex(body, verb, rest):
  match = docs_sync.COMMAND.match(body)
  assert match.group(1) == verb and match.group(2).strip() == rest


def test_command_regex_rejects_others():
  assert docs_sync.COMMAND.match("/docs-bot delete everything") is None
  assert docs_sync.COMMAND.match("please /docs-bot revise x") is None


def test_parse_command_args():
  assert docs_sync.parse_command_args('usage/boost.md title="End to End Boost" after="usage/settings.md"') == (
    "usage/boost.md", {"title": "End to End Boost", "after": "usage/settings.md"})


def test_pr_body_renders_sections():
  record = prbody.merge_record(None, {"base": "a" * 40, "target": "b" * 40, "commits": 3, "skipped": 9, "notes": [
    {"kind": "source", "text": "Settings page lists End to End Boost", "doc_path": "usage/settings.md", "shas": ["c" * 40]},
    {"kind": "needs_human", "text": "Recapture the toggles screenshot", "doc_path": "usage/settings.md", "shas": []},
    {"kind": "missing_page", "text": "Explains Boost tuning", "doc_path": "usage/boost.md", "title": "Boost", "nav_after": "usage/settings.md", "shas": []},
  ], "stats": {"added": 4, "removed": 2, "files": 1}})
  body = prbody.render(record, "Title")
  assert "/docs-bot create-page usage/boost.md" in body and "- [ ] **H1** `usage/settings.md`: Recapture" in body
  assert "compare/" + "a" * 40 in body and "\u2014" not in body
  again = prbody.merge_record(record, {"base": "b" * 40, "target": "d" * 40, "commits": 2, "skipped": 1, "notes": []})
  assert again["range"] == ["a" * 40, "d" * 40] and again["commits"] == 5 and len(again["notes"]) == 3


def test_mkdocs_env_tags_load(monkeypatch):
  text = "site_url: !ENV [DOCS_SITE_URL, 'https://wiki.firestar.link/']\nextra:\n  channel: !ENV [DOCS_CHANNEL, stable]\n"
  import yaml
  monkeypatch.delenv("DOCS_SITE_URL", raising=False)
  monkeypatch.setenv("DOCS_CHANNEL", "testing")
  data = yaml.load(text, Loader=docs_sync.EnvTagLoader)
  assert data == {"site_url": "https://wiki.firestar.link/", "extra": {"channel": "testing"}}


def test_real_mkdocs_yml_parses_for_gate():
  import yaml
  config = yaml.load((REPO_ROOT / "mkdocs.yml").read_text(), Loader=docs_sync.EnvTagLoader)
  assert config["nav"] and any((p if isinstance(p, str) else next(iter(p))) == "search" for p in config["plugins"])


def test_writer_prompt_mentions_maintainer_edits_and_findings():
  plan = {"role": "writer", "base": "a" * 40, "target": "b" * 40, "kind": "sync", "commits": [
    {"sha": "c" * 40, "author": "fs", "email": "e", "subject": "Tune Boost", "files": ["x"]}], "skipped": 4,
    "maintainer_edits": "commit 123 by Nate", "skip_files": ["faq.md"], "dependency_commits": []}
  text = docs_sync.writer_prompt(plan, ["- lint: x"])
  assert "Tune Boost" in text and "Keep them as written" in text and "faq.md" in text and "Fix pass" in text


@pytest.mark.parametrize("prefix,ok", [("opendbc_repo", True), ("openpilot", True), ("mapd_repo", True),
                                       ("tinygrad_repo", False), ("msgq_repo", False), ("panda", False)])
def test_covers_prefix(prefix, ok):
  assert RULES.covers_prefix(prefix) is ok


class FakeGH:
  def __init__(self, open_heads=None, statuses=None):
    self.calls = []
    self.open_heads = open_heads or {}
    self.statuses = statuses or {}

  def gh(self, *args, check=True, input=None):
    self.calls.append(args)
    if args[:2] == ("pr", "create"):
      return "https://github.com/o/r/pull/7\n"
    return ""

  def gh_json(self, *args):
    self.calls.append(args)
    if args[:2] == ("pr", "list") and "--head" in args:
      head = args[args.index("--head") + 1]
      return [{"number": self.open_heads[head]}] if head in self.open_heads else []
    if args[:2] == ("pr", "list"):
      return [{"number": n, "headRefName": h} for h, n in self.open_heads.items()]
    return []


@pytest.fixture
def docs_origin(tmp_path, monkeypatch):
  origin = tmp_path / "origin.git"
  sh(tmp_path, "init", "-q", "--bare", "-b", "main", str(origin))
  seed = init_repo(tmp_path / "seed")
  sh(seed, "checkout", "-q", "-b", "main")
  commit_file(seed, "mkdocs.yml", "site_name: T\nnav:\n  - X: x.md\n", "config")
  commit_file(seed, "docs/x.md", "# X\n\nOld text.\n", "init")
  sh(seed, "remote", "add", "origin", str(origin))
  sh(seed, "push", "-q", "origin", "main", "main:testing")
  clone = tmp_path / "clone"
  sh(tmp_path, "clone", "-q", str(origin), str(clone))
  monkeypatch.setattr(docs_sync, "ROOT", clone)
  monkeypatch.setenv("DOCS_SYNC_WORK", str(tmp_path / "work"))
  monkeypatch.setenv("GITHUB_REPOSITORY", "o/r")
  fake = FakeGH()
  monkeypatch.setattr(docs_sync, "gh", fake.gh)
  monkeypatch.setattr(docs_sync, "gh_json", fake.gh_json)
  monkeypatch.setattr(docs_sync, "dispatch_publish", lambda: None)
  monkeypatch.setattr(docs_sync, "pr_status", lambda n: fake.statuses.get(n, "open"))
  return {"origin": origin, "clone": clone, "seed": seed, "fake": fake, "work": tmp_path / "work"}


def stage_run(env, branch, plan_extra, edit="# X\n\nNew text.\n", start="origin/testing"):
  clone = env["clone"]
  sh(clone, "fetch", "-q", "origin")
  sh(clone, "checkout", "-q", "-B", branch, start)
  (clone / "docs" / "x.md").write_text(edit)
  base, target = "a" * 40, "b" * 40
  plan = {"mode": "sync", "kind": "sync", "branch": branch, "pr_base": "testing", "base": base, "target": target,
          "commits": [], "skipped": 0, "dry_run": False, "skip_files": [],
          "state": {"testing_synced": base, "stable_promoted": base, "pending": None},
          "sync": {"base": base, "cap": target, "kind": "sync", "append_pr": None, "commits_so_far": 0}, **plan_extra}
  env["work"].mkdir(exist_ok=True)
  (env["work"] / "plan.json").write_text(json.dumps(plan))
  (env["work"] / "result.json").write_text(json.dumps({"changed": True, "notes": [], "findings": [], "lint": [], "draft": False,
                                                       "stats": {"added": 1, "removed": 1, "files": 1}}))
  return plan


def remote_state(origin):
  return json.loads(sh(origin, "show", "docs-sync-state:state.json"))


def test_finalize_overwrites_branch_left_by_a_crashed_run(docs_origin):
  env = docs_origin
  sh(env["seed"], "push", "-q", "origin", "main:docs-sync/aaaaaaaa")
  orphan = sh(env["origin"], "rev-parse", "docs-sync/aaaaaaaa")
  stage_run(env, "docs-sync/aaaaaaaa", {"pr": None, "remote_head": orphan})
  docs_sync.cmd_finalize(None)
  head_msg = sh(env["origin"], "log", "-1", "--format=%B", "docs-sync/aaaaaaaa")
  assert "Docs-Sync-Range: " + "a" * 40 + ".." + "b" * 40 in head_msg
  assert remote_state(env["origin"])["pending"] == {"pr": 7, "target": "b" * 40, "kind": "sync", "commits": 0, "base": "a" * 40}
  assert sh(env["origin"], "show", "docs-sync-state:notes/pr-7.json")


def test_finalize_rebases_when_a_maintainer_pushed_to_the_pr(docs_origin):
  env = docs_origin
  sh(env["seed"], "checkout", "-q", "-b", "pr", "main")
  first = commit_file(env["seed"], "docs/y.md", "# Y\n", "bot run 1")
  sh(env["seed"], "push", "-q", "origin", "pr:docs-sync/aaaaaaaa")
  sh(env["clone"], "fetch", "-q", "origin")
  plan_extra = {"pr": 3, "remote_head": first,
                "sync": {"base": "a" * 40, "cap": "b" * 40, "kind": "sync", "append_pr": 3, "commits_so_far": 5},
                "state": {"testing_synced": "a" * 40, "stable_promoted": "a" * 40,
                          "pending": {"pr": 3, "target": "a" * 40, "kind": "sync", "commits": 5, "base": "c" * 40}}}
  stage_run(env, "docs-sync/aaaaaaaa", plan_extra, start="origin/docs-sync/aaaaaaaa")
  maintainer = commit_file(env["seed"], "docs/z.md", "# Z\n", "maintainer fix")
  sh(env["seed"], "push", "-q", "origin", "pr:docs-sync/aaaaaaaa")
  docs_sync.cmd_finalize(None)
  log_lines = sh(env["origin"], "log", "--format=%s", "docs-sync/aaaaaaaa").splitlines()
  assert log_lines[:3] == ["docs: sync testing docs with StarPilot testing", "maintainer fix", "bot run 1"]
  assert sh(env["origin"], "rev-parse", "docs-sync/aaaaaaaa^") == maintainer
  pending = remote_state(env["origin"])["pending"]
  assert pending["target"] == "b" * 40 and pending["base"] == "c" * 40 and pending["pr"] == 3


def test_recover_pending_from_commit_trailer(docs_origin):
  env = docs_origin
  stage_run(env, "docs-sync/aaaaaaaa", {"pr": None, "remote_head": ""})
  docs_sync.cmd_finalize(None)
  env["fake"].open_heads["docs-sync/aaaaaaaa"] = 7
  repo = Repo(env["clone"])
  sh(env["clone"], "fetch", "-q", "origin")
  recovered = docs_sync.recover_pending(repo, {"testing_synced": "a" * 40, "stable_promoted": "a" * 40, "pending": None})
  assert recovered["pending"]["pr"] == 7 and recovered["pending"]["target"] == "b" * 40


def test_finalize_drops_run_when_pr_merged_mid_run(docs_origin):
  env = docs_origin
  env["fake"].statuses[3] = "merged"
  stage_run(env, "docs-sync/aaaaaaaa", {"pr": 3, "remote_head": ""})
  docs_sync.cmd_finalize(None)
  assert "docs-sync/aaaaaaaa" not in sh(env["origin"], "branch", "--list")


def test_compact_elides_old_tool_results():
  from llm import compact
  messages = [{"role": "system", "content": "s"}] + [{"role": "tool", "content": "x" * 1000, "tool_call_id": str(i)} for i in range(12)]
  view = compact(messages, keep=10)
  assert "elided" in view[1]["content"] and "elided" in view[2]["content"] and view[3]["content"] == "x" * 1000
  assert messages[1]["content"] == "x" * 1000


def test_agent_gets_wrap_up_then_finish_now(docs_root):
  replies = [tool_reply("list_docs", {}, f"c{i}") for i in range(8)] + [tool_reply("finish", {"summary": "done"}, "c99")]
  http = FakeHTTP(replies)
  client = LLMClient("https://llm.example/v1", "k", "m", opener=http, sleep=lambda s: None)
  result = run_agent(client, "s", "u", Toolbox(make_ctx(docs_root), "writer"), max_steps=10)
  users = [m["content"] for m in result.messages if m["role"] == "user"][1:]
  assert any("Stop investigating" in u for u in users) and any("Call finish now" in u for u in users)
  assert result.summary == "done"


def test_writer_batches():
  commits = [{"sha": f"{i:040x}", "author": "a", "email": "e", "subject": f"c{i}", "files": ["x"]} for i in range(10)]
  plan = {"role": "writer", "commits": commits, "dependency_commits": [["opendbc_repo", commits[0]]]}
  batches = docs_sync.writer_batches(plan, 4)
  assert [len(b["commits"]) + len(b["dependency_commits"]) for b in batches] == [4, 4, 3]
  assert batches[-1]["dependency_commits"] and batches[0]["batch"] == "1 of 3"
  assert docs_sync.writer_batches({**plan, "instructions": "x"}, 4) == [{**plan, "instructions": "x"}]
  assert len(docs_sync.writer_batches({**plan, "role": "split"}, 4)) == 1


def test_reader_findings_scoped_to_changed_lines():
  diff = "+++ b/docs/usage/settings.md\n@@ -10,0 +11,2 @@\n+new a\n+new b\n"
  scope = docs_sync.changed_lines(diff)
  assert scope == {"usage/settings.md": {11, 12}}
  assert docs_sync.in_scope({"file": "usage/settings.md", "line": 13}, scope)
  assert not docs_sync.in_scope({"file": "usage/settings.md", "line": 40}, scope)
  assert not docs_sync.in_scope({"file": "usage/settings.md", "line": None}, scope)
  assert not docs_sync.in_scope({"file": "faq.md", "line": 11}, scope)
  assert "usage/settings.md: lines 11, 12" in docs_sync.reader_prompt(scope)


def test_add_note_keeps_unmatched_refs(docs_root):
  box = Toolbox(make_ctx(docs_root), "split")
  out = box.call("add_note", {"kind": "removal", "text": "Removed End to End naming", "doc_path": "faq.md", "shas": ["749bb60"]})
  assert out.startswith("noted;") and box.notes[0]["refs"] == ["749bb60"] and box.notes[0]["shas"] == []
  body = prbody.render(prbody.merge_record(None, {"base": "a" * 40, "target": "a" * 40, "notes": box.notes}), "T")
  assert "`749bb60`" in body


def test_focus_pages_limit_edits(docs_root):
  box = Toolbox(make_ctx(docs_root, focus_pages=("faq.md",)), "split")
  assert "covers only faq.md" in box.call("edit_doc", {"path": "usage/settings.md", "old": "Other text.", "new": "x"})
  assert box.call("edit_doc", {"path": "faq.md", "old": "# FAQ", "new": "# Questions"}) == "edited"


def test_split_batches_by_page():
  plan = {"role": "split", "base": "a" * 40, "target": "a" * 40, "compare_rev": "b" * 40, "commits": [], "dependency_commits": [], "evidence": {
    "labels_only_in_testing": [{"label": "End to End", "doc_lines": ["docs/usage/galaxy.md:144", "docs/usage/operation.md:161"]}],
    "docs_files_since_cut": ["docs/usage/settings.md", "docs/cars/support.md"]}}
  batches = docs_sync.writer_batches(plan, 8)
  assert [b["focus_pages"] for b in batches] == [["cars/support.md", "usage/galaxy.md"], ["usage/operation.md", "usage/settings.md"]]
  assert "Work only on these pages: cars/support.md, usage/galaxy.md" in docs_sync.writer_prompt(batches[0])


def test_writer_can_create_pages_within_the_limit(docs_root):
  box = Toolbox(make_ctx(docs_root, max_new_pages=1, removed_pages=frozenset({"usage/gone.md"})), "writer")
  assert "create_doc" in box.names()
  assert "removed usage/gone.md" in box.call("create_doc", {"path": "usage/gone.md", "title": "Gone", "description": "D", "nav_after": "usage/settings.md", "body": "x"})
  assert box.call("create_doc", {"path": "usage/lead-line.md", "title": "Lead line", "description": "How the lead line works.", "nav_after": "usage/settings.md", "body": "The driving screen draws a lead line."}) == "created"
  assert "at most 1" in box.call("create_doc", {"path": "usage/other.md", "title": "O", "description": "D", "nav_after": "usage/settings.md", "body": "x"})
  assert box.notes[-1] == {"kind": "new_page", "text": "How the lead line works.", "doc_path": "usage/lead-line.md", "title": "Lead line", "shas": []}
  assert "create_doc" not in Toolbox(make_ctx(docs_root), "writer").names()
  assert "create_doc" not in Toolbox(make_ctx(docs_root, max_new_pages=2), "split").names()


def test_nav_remove():
  text = "nav:\n  - A: a.md\n  - X: x.md\n  - B: b.md\n"
  assert nav_remove(text, "x.md") == "nav:\n  - A: a.md\n  - B: b.md\n"
  with pytest.raises(ToolError):
    nav_remove(text, "missing.md")


def test_needs_human_rules(docs_root):
  box = Toolbox(make_ctx(docs_root), "writer")
  assert "doc_path" in box.call("add_note", {"kind": "needs_human", "text": "check it"})
  assert "no such page" in box.call("add_note", {"kind": "needs_human", "text": "x", "doc_path": "nope.md"})
  assert "confidence" in box.call("add_note", {"kind": "needs_human", "text": "x", "doc_path": "faq.md", "options": [{"text": "y", "confidence": "sure"}]})
  assert "only for needs_human" in box.call("add_note", {"kind": "removal", "text": "x", "options": [{"text": "y", "confidence": "high"}]})
  assert "needs the shas" in box.call("add_note", {"kind": "no_impact", "text": "internal"})
  out = box.call("add_note", {"kind": "needs_human", "text": "Confirm the label", "doc_path": "faq.md",
                              "options": [{"text": "Call it  Boost", "confidence": "high"}, {"text": "Call it Nudge", "confidence": "low"}]})
  assert out == "noted" and box.notes[-1]["options"][0] == {"text": "Call it Boost", "confidence": "high"}


def test_pr_body_ids_options_new_pages_and_commands():
  notes = [
    {"kind": "needs_human", "text": "Confirm the label", "doc_path": "faq.md", "shas": [],
     "options": [{"text": "Call it Boost", "confidence": "high"}]},
    {"kind": "needs_human", "text": "Recapture the screenshot", "doc_path": "usage/galaxy.md", "shas": []},
    {"kind": "new_page", "text": "How the lead line works.", "doc_path": "usage/lead-line.md", "title": "Lead line", "shas": []},
    {"kind": "no_impact", "text": "Leapmotor tuning", "doc_path": None, "shas": ["c" * 40, "d" * 40]},
  ]
  record = prbody.merge_record(None, {"base": "a" * 40, "target": "b" * 40, "notes": notes})
  body = prbody.render(record, "T", 35)
  assert "- [ ] **H1** `faq.md`: Confirm the label" in body and "**H2**" in body
  assert "`/docs-bot apply H1 1`" in body and "`/docs-bot answer H1 <your answer>`" in body and "`/docs-bot answer H2 <your answer>`" in body
  assert "[preview](https://wiki.firestar.link/preview/pr-35/usage/lead-line/)" in body
  assert "`/docs-bot remove-page usage/lead-line.md`" in body
  assert "Commits with no docs impact (2)" in body and "## Bot commands" in body and "<details><summary>Bot commands" not in body
  again = prbody.merge_record(record, {"base": "b" * 40, "target": "e" * 40, "resolved": {"H1": "applied fix 1 for @me"},
                                       "removed_pages": ["usage/lead-line.md"],
                                       "notes": [{"kind": "needs_human", "text": "New one", "doc_path": "faq.md", "shas": []}]})
  body = prbody.render(again, "T", 35)
  assert "- [x] **H1**" in body and "Resolved: applied fix 1 for @me" in body and "**H3** `faq.md`: New one" in body
  assert "## New pages" not in body and "Pages removed by maintainers: `usage/lead-line.md`" in body


def test_page_url():
  assert prbody.page_url("usage/settings.md") == "usage/settings/"
  assert prbody.page_url("index.md") == ""
  assert prbody.page_url("usage/companion-apps/index.md") == "usage/companion-apps/"


@pytest.mark.parametrize("body,verb", [("/docs-bot remove-page usage/x.md", "remove-page"), ("/docs-bot apply H3 2", "apply"),
                                       ("/docs-bot answer H3 It is under Toggles", "answer")])
def test_new_command_verbs(body, verb):
  assert docs_sync.COMMAND.match(body).group(1) == verb


def no_change_result(env, notes):
  (env["work"] / "result.json").write_text(json.dumps({"changed": False, "notes": notes, "findings": [], "lint": [],
                                                       "draft": False, "stats": {"added": 0, "removed": 0, "files": 0}}))


def test_no_change_append_run_updates_the_open_pr(docs_origin):
  env = docs_origin
  plan_extra = {"pr": 3, "remote_head": "",
                "sync": {"base": "a" * 40, "cap": "b" * 40, "kind": "sync", "append_pr": 3, "commits_so_far": 5},
                "state": {"testing_synced": "a" * 40, "stable_promoted": "a" * 40,
                          "pending": {"pr": 3, "target": "a" * 40, "kind": "sync", "commits": 5, "base": "c" * 40}}}
  stage_run(env, "docs-sync/aaaaaaaa", plan_extra)
  no_change_result(env, [{"kind": "missing_page", "text": "Lead line visuals", "doc_path": "lead-line.md", "title": "Lead line",
                          "nav_after": "x.md", "shas": []}])
  docs_sync.cmd_finalize(None)
  record = json.loads(sh(env["origin"], "show", "docs-sync-state:notes/pr-3.json"))
  assert record["notes"][0]["kind"] == "missing_page"
  edits = [c for c in env["fake"].calls if c[:3] == ("pr", "edit", "3")]
  assert edits and "/docs-bot create-page lead-line.md" in edits[-1][edits[-1].index("--body") + 1]
  assert remote_state(env["origin"])["pending"]["target"] == "b" * 40
  assert "Docs-Sync-Range: " + "a" * 40 + ".." + "b" * 40 in sh(env["origin"], "log", "-1", "--format=%B", "docs-sync/aaaaaaaa")


def test_no_change_run_without_pr_carries_notes(docs_origin):
  env = docs_origin
  stage_run(env, "docs-sync/aaaaaaaa", {"pr": None, "remote_head": ""})
  no_change_result(env, [{"kind": "needs_human", "text": "Confirm label", "doc_path": "x.md", "shas": []},
                         {"kind": "no_impact", "text": "internal", "doc_path": None, "shas": ["c" * 40]}])
  docs_sync.cmd_finalize(None)
  state = remote_state(env["origin"])
  assert state["testing_synced"] == "b" * 40 and [n["kind"] for n in state["carry_notes"]] == ["needs_human"]
  head = sh(env["origin"], "log", "-1", "--format=%B", "testing")
  assert "Docs-Sync-Range: " + "a" * 40 + ".." + "b" * 40 in head
  assert sh(env["origin"], "diff", "testing~1", "testing") == ""


def test_review_prompt_lists_no_impact_claims():
  plan = {"base": "a" * 40, "target": "b" * 40, "commits": [], "dependency_commits": []}
  notes = [{"kind": "no_impact", "text": "Tucson recognition, no page", "shas": ["c" * 40]},
           {"kind": "source", "text": "x", "shas": []}]
  text = docs_sync.review_prompt(plan, "", notes)
  assert "cccccccccc: Tucson recognition, no page" in text and "category missed" in text
  assert "made no docs edits" in text


def test_stable_only_move_is_not_a_promotion():
  def anc(x, y):
    if x == "s2":
      return y == "s2"
    if y == "s2":
      return linear_ancestor(x, "b")
    return linear_ancestor(x, y)
  d = decmod.decide(state(synced="d", promoted="b"), None, "s2", "f", anc, lambda a, b: "b")
  assert d.promotion is None and d.stable_only == ("b", "s2") and d.state["stable_promoted"] == "s2"
  assert d.sync.base == "d" and d.sync.cap == "f" and d.sync.kind == "sync"


def test_base_override_survives_merged_pr():
  d = decmod.decide(state(pending={"pr": 35, "target": "d", "commits": 64}), "merged", "b", "f", linear_ancestor, mb,
                    base_override="c")
  assert d.state["testing_synced"] == "c" and d.sync.base == "c"
  d = decmod.decide(state(pending={"pr": 35, "target": "d", "commits": 9}), "open", "b", "f", linear_ancestor, mb,
                    base_override="c")
  assert d.sync.base == "d" and d.sync.append_pr == 35


@pytest.mark.parametrize("text", ["I ran out of budget before reading the page", "Did not read usage/galaxy.md this run",
                                  "The diff was not fully reviewed in this run"])
def test_unfinished_work_is_not_a_question(docs_root, text):
  box = Toolbox(make_ctx(docs_root), "writer")
  assert "kind=deferred" in box.call("add_note", {"kind": "needs_human", "text": text, "doc_path": "faq.md"})


def test_deferred_needs_shas(docs_root, histories):
  sp = Repo(histories["sp"])
  commits, _ = ctxmod.relevant_commits(sp, histories["base"], histories["c4"], RULES)
  box = Toolbox(RunContext(docs_root=docs_root, starpilot=sp, base=histories["base"], target=histories["c4"], rules=RULES, commits=commits), "writer")
  assert "needs the shas" in box.call("add_note", {"kind": "deferred", "text": "later"})
  assert box.call("add_note", {"kind": "deferred", "text": "later", "shas": [histories["c2"][:8]]}) == "noted"


def test_settle_deferred_retries_then_gives_up():
  notes = [{"kind": "deferred", "text": "x", "shas": ["a" * 40, "b" * 40]}]
  queue, note = docs_sync.settle_deferred({"retries": {"b" * 40: 2}}, notes)
  assert queue == {"a" * 40: 1} and note["kind"] == "unfinished" and note["shas"] == ["b" * 40]
  assert docs_sync.settle_deferred({}, [{"kind": "source", "text": "x", "shas": []}]) == ({}, None)


def test_deferred_commits_rebuilds_relevant_commits(histories):
  sp = Repo(histories["sp"])
  found = docs_sync.deferred_commits(sp, RULES, {histories["c2"]: 1, "f" * 40: 1}, set())
  assert [c.sha for c in found] == [histories["c2"]]
  assert docs_sync.deferred_commits(sp, RULES, {histories["c2"]: 1}, {histories["c2"]}) == []


def test_needs_a_human_shows_actionable_items_and_collapses_questions():
  notes = [{"kind": "needs_human", "text": f"fixable {i}", "doc_path": "faq.md", "shas": [],
            "options": [{"text": "edit", "confidence": "high"}]} for i in range(10)]
  notes += [{"kind": "needs_human", "text": "open question", "doc_path": "faq.md", "shas": []},
            {"kind": "unfinished", "text": "Not finished", "doc_path": None, "shas": ["c" * 40]}]
  record = prbody.merge_record(None, {"base": "a" * 40, "target": "b" * 40, "notes": notes})
  body = prbody.render(record, "T", 1)
  visible = body.split("## Needs a human", 1)[1].split("<details><summary>Open questions", 1)[0]
  assert visible.count("- [ ] **H") == 8
  assert "Open questions (3)" in body and "Commits the bot could not finish (1)" in body


def test_queued_commits_are_listed_until_handled():
  notes = [{"kind": "deferred", "text": "later", "shas": ["c" * 40, "d" * 40]},
           {"kind": "source", "text": "done", "doc_path": "faq.md", "shas": ["d" * 40]}]
  body = prbody.render(prbody.merge_record(None, {"base": "a" * 40, "target": "b" * 40, "notes": notes}), "T", 1)
  assert "Queued for the next run: [`cccccccc`]" in body and "Queued for the next run: [`cccccccc`](https://github.com/StarPilotHQ/StarPilot/commit/" + "c" * 40 + ")\n" in body + "\n"
