STARPILOT_WEB = "https://github.com/StarPilotHQ/StarPilot"
SITE_URL = "https://wiki.firestar.link/"
MAX_BODY = 60_000
MAX_VISIBLE_ITEMS = 8

COMMANDS = [
  ("/docs-bot revise <instructions>", "rework this PR with your instructions"),
  ("/docs-bot apply <H#> <option>", "apply a suggested fix for a Needs a human item"),
  ("/docs-bot answer <H#> <your answer>", "resolve a Needs a human item with your own answer"),
  ("/docs-bot create-page <path>", "write a suggested page"),
  ("/docs-bot remove-page <path>", "drop a page the bot added, with its navigation entry"),
  ("/docs-bot skip <docs/path.md>", "drop the bot's edits to one existing page"),
]


def sha_link(sha: str) -> str:
  return f"[`{sha[:8]}`]({STARPILOT_WEB}/commit/{sha})"


def page_url(doc_path: str) -> str:
  page = doc_path.removeprefix("docs/").removesuffix(".md")
  if page == "index":
    return ""
  return page.removesuffix("/index") + "/" if page.endswith("/index") else page + "/"


def assign_ids(notes: list[dict]) -> list[dict]:
  used = {n["id"] for n in notes if n.get("id")}
  counter = 0
  out = []
  for note in notes:
    if note["kind"] == "needs_human" and not note.get("id"):
      counter += 1
      while f"H{counter}" in used:
        counter += 1
      note = {**note, "id": f"H{counter}"}
      used.add(note["id"])
    out.append(note)
  return out


def merge_record(record: dict | None, run: dict) -> dict:
  record = dict(record or {})
  record.setdefault("range", [run["base"], run["target"]])
  record["range"] = [record["range"][0], run["target"]]
  record["notes"] = assign_ids((record.get("notes") or []) + run.get("notes", []))
  record["skipped"] = record.get("skipped", 0) + run.get("skipped", 0)
  record["commits"] = record.get("commits", 0) + run.get("commits", 0)
  for key in ("findings", "lint", "stats", "unexpanded", "truncated", "dependency_truncated", "kind", "paused", "draft"):
    if key in run:
      record[key] = run[key]
  record["skip_files"] = sorted(set(record.get("skip_files", [])) | set(run.get("skip_files", [])))
  record["removed_pages"] = sorted(set(record.get("removed_pages", [])) | set(run.get("removed_pages", [])))
  record["resolved"] = {**record.get("resolved", {}), **run.get("resolved", {})}
  return record


def human_item(note: dict) -> list[str]:
  where = f"`{note['doc_path']}`: " if note.get("doc_path") else ""
  lines = [f"- [ ] **{note['id']}** {where}{note['text']} {links_for(note)}".rstrip()]
  options = note.get("options") or []
  summary = f"{len(options)} suggested fix{'es' if len(options) != 1 else ''}" if options else "Answer it"
  lines += [f"  <details><summary>{summary}</summary>", ""]
  for number, option in enumerate(options, 1):
    lines.append(f"  {number}. **{option['confidence']}**: {option['text']}<br>`/docs-bot apply {note['id']} {number}`")
  if options:
    lines.append("")
  lines += [f"  {'Or answer it yourself' if options else 'Tell the bot what is right'}: `/docs-bot answer {note['id']} <your answer>`",
            "  </details>"]
  return lines


def links_for(note: dict) -> str:
  return " ".join([sha_link(s) for s in note.get("shas", [])] + [f"`{r}`" for r in note.get("refs", [])])


def render(record: dict, title_line: str, pr: int | None = None) -> str:
  base, target = record["range"]
  notes = record.get("notes", [])
  resolved = record.get("resolved", {})
  removed = set(record.get("removed_pages", []))
  out = [title_line, ""]
  if record.get("paused"):
    out += [f"> [!NOTE]\n> {record['paused']}", ""]
  out.append(f"StarPilot range: [{base[:8]}...{target[:8]}]({STARPILOT_WEB}/compare/{base}...{target}), "
             f"{record.get('commits', 0)} user-facing commits read, {record.get('skipped', 0)} skipped as internal.")
  if record.get("truncated"):
    out.append("The range hit the per-run commit cap; the next run continues from here.")
  if record.get("dependency_truncated"):
    out.append("Upstream dependency commits were truncated to fit the cap.")
  if record.get("unexpanded"):
    out.append("Dependency bumps not expanded (clone failed): " + ", ".join(f"`{d}`" for d in record["unexpanded"]))
  stats = record.get("stats")
  if stats:
    out.append(f"Docs diff: +{stats['added']} / -{stats['removed']} lines across {stats['files']} files.")

  by_file: dict[str, list[dict]] = {}
  for note in notes:
    if note["kind"] in ("source", "removal"):
      by_file.setdefault(note.get("doc_path") or "(general)", []).append(note)
  if by_file:
    out += ["", "## Changes"]
    for path in sorted(by_file):
      out.append(f"\n**`{path}`**")
      for note in by_file[path]:
        label = "Removed: " if note["kind"] == "removal" else ""
        out.append(f"- {label}{note['text']} {links_for(note)}".rstrip())

  new_pages = [n for n in notes if n["kind"] == "new_page" and n["doc_path"] not in removed]
  if new_pages:
    out += ["", "## New pages"]
    for note in new_pages:
      preview = f" ([preview]({SITE_URL}preview/pr-{pr}/{page_url(note['doc_path'])}))" if pr else ""
      out.append(f"- **{note['title']}** (`{note['doc_path']}`){preview}: {note['text']} {links_for(note)}".rstrip())
      out.append(f"  Remove it: `/docs-bot remove-page {note['doc_path']}`")

  human = [n for n in notes if n["kind"] == "needs_human"]
  open_items = [n for n in human if n["id"] not in resolved]
  actionable = [n for n in open_items if n.get("options")][:MAX_VISIBLE_ITEMS]
  questions = [n for n in open_items if n not in actionable]
  done = [n for n in human if n["id"] in resolved]
  if actionable:
    out += ["", "## Needs a human"]
    for note in actionable:
      out += human_item(note)
  if questions:
    out += ["", f"<details><summary>Open questions ({len(questions)})</summary>", ""]
    for note in questions:
      out += human_item(note)
    out += ["", "</details>"]
  if done:
    out += ["", f"<details><summary>Resolved ({len(done)})</summary>", ""]
    out += [f"- [x] **{n['id']}** `{n.get('doc_path') or ''}`: {n['text']}<br>Resolved: {resolved[n['id']]}" for n in done]
    out += ["", "</details>"]

  pages = [n for n in notes if n["kind"] == "missing_page"]
  if pages:
    out += ["", "## Suggested pages", "Comment the command to have the bot write the page and add it to the navigation."]
    for note in pages:
      out.append(f"- **{note['title']}** (`{note['doc_path']}`, after `{note['nav_after']}`): {note['text']}\n"
                 f"  `/docs-bot create-page {note['doc_path']}`")

  findings = record.get("findings") or []
  binding = [f for f in findings if f.get("severity") == "binding"]
  if binding or record.get("lint"):
    out += ["", "## Unresolved review findings"]
    for f in binding:
      loc = f"{f['file']}:{f['line']}" if f.get("line") else f["file"]
      out.append(f"- `{loc}` [{f['category']}] {f['text']}")
    for line in record.get("lint") or []:
      out.append(f"- lint: {line}")

  queued = sorted({sha for n in notes if n["kind"] == "deferred" for sha in n.get("shas", [])} -
                  {sha for n in notes if n["kind"] in ("source", "no_impact", "unfinished") for sha in n.get("shas", [])})
  if queued:
    out += ["", f"Queued for the next run: {' '.join(sha_link(s) for s in queued)}"]

  unfinished = [n for n in notes if n["kind"] == "unfinished"]
  if unfinished:
    count = sum(len(n.get("shas", [])) for n in unfinished)
    out += ["", f"<details><summary>Commits the bot could not finish ({count})</summary>", ""]
    out += [f"- {links_for(n)} {n['text']}" for n in unfinished]
    out += ["", "</details>"]

  no_impact = [n for n in notes if n["kind"] == "no_impact"]
  if no_impact:
    count = sum(len(n.get("shas", [])) for n in no_impact)
    out += ["", f"<details><summary>Commits with no docs impact ({count})</summary>", ""]
    out += [f"- {links_for(n)} {n['text']}" for n in no_impact]
    out += ["", "</details>"]

  declined = [n for n in notes if n["kind"] == "declined"]
  if declined:
    out += ["", "<details><summary>Review findings not applied</summary>", ""]
    out += [f"- {n['text']}" for n in declined]
    out += ["", "</details>"]

  if record.get("skip_files"):
    out += ["", "Excluded by maintainers: " + ", ".join(f"`{p}`" for p in record["skip_files"])]
  if removed:
    out += ["", "Pages removed by maintainers: " + ", ".join(f"`{p}`" for p in sorted(removed))]

  out += ["", "## Bot commands", "Post each command as its own comment on this PR. Accounts with write access only.", ""]
  out += [f"- `{command}`: {meaning}" for command, meaning in COMMANDS]
  body = "\n".join(out)
  if len(body) > MAX_BODY:
    body = body[:MAX_BODY] + "\n\n(truncated; full notes are in the workflow artifact)"
  return body
