STARPILOT_WEB = "https://github.com/StarPilotHQ/StarPilot"
MAX_BODY = 60_000


def sha_link(sha: str) -> str:
  return f"[`{sha[:8]}`]({STARPILOT_WEB}/commit/{sha})"


def merge_record(record: dict | None, run: dict) -> dict:
  record = dict(record or {})
  record.setdefault("range", [run["base"], run["target"]])
  record["range"] = [record["range"][0], run["target"]]
  record["notes"] = (record.get("notes") or []) + run.get("notes", [])
  record["skipped"] = record.get("skipped", 0) + run.get("skipped", 0)
  record["commits"] = record.get("commits", 0) + run.get("commits", 0)
  for key in ("findings", "lint", "stats", "unexpanded", "truncated", "dependency_truncated", "kind", "paused", "draft"):
    if key in run:
      record[key] = run[key]
  record["skip_files"] = sorted(set(record.get("skip_files", [])) | set(run.get("skip_files", [])))
  return record


def render(record: dict, title_line: str) -> str:
  base, target = record["range"]
  notes = record.get("notes", [])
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
        links = " ".join([sha_link(s) for s in note.get("shas", [])] + [f"`{r}`" for r in note.get("refs", [])])
        label = "Removed: " if note["kind"] == "removal" else ""
        out.append(f"- {label}{note['text']} {links}".rstrip())

  human = [n for n in notes if n["kind"] == "needs_human"]
  if human:
    out += ["", "## Needs a human"]
    for note in human:
      where = f"`{note['doc_path']}`: " if note.get("doc_path") else ""
      links = " ".join(sha_link(s) for s in note.get("shas", []))
      out.append(f"- [ ] {where}{note['text']} {links}".rstrip())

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

  declined = [n for n in notes if n["kind"] == "declined"]
  if declined:
    out += ["", "<details><summary>Review findings not applied</summary>", ""]
    out += [f"- {n['text']}" for n in declined]
    out += ["", "</details>"]

  if record.get("skip_files"):
    out += ["", "Excluded by maintainers: " + ", ".join(f"`{p}`" for p in record["skip_files"])]

  out += ["", "<details><summary>Bot commands</summary>", "",
          "- `/docs-bot revise <instructions>`: rework this PR with your instructions",
          "- `/docs-bot create-page <path>`: write a suggested page",
          "- `/docs-bot skip <docs/path.md>`: drop the bot's edits to one file",
          "", "Only accounts with write access can run commands.", "</details>"]
  body = "\n".join(out)
  if len(body) > MAX_BODY:
    body = body[:MAX_BODY] + "\n\n(truncated; full notes are in the workflow artifact)"
  return body
