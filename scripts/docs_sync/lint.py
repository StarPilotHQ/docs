import re
from dataclasses import dataclass

MONTHS = r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)"

RULES: list[tuple[str, re.Pattern, str]] = [
  ("em-dash", re.compile("\u2014"), "Use a comma, period, colon or parentheses instead of an em dash."),
  ("changelog", re.compile(r"\bno longer\b", re.I), "Describe current behavior, not what stopped."),
  ("changelog", re.compile(r"\bpreviously\b", re.I), "Describe current behavior, not history."),
  ("changelog", re.compile(r"\brecently\b", re.I), "Docs describe the present state, not when it changed."),
  ("changelog", re.compile(r"\b(?:has|have|was|were) been (?:added|changed|removed|renamed|updated|moved|replaced|introduced|fixed|improved)\b", re.I), "State what it does, not that it changed."),
  ("changelog", re.compile(r"\b(?:was|were) (?:added|changed|removed|renamed|updated|moved|replaced|introduced|fixed|improved)\b", re.I), "State what it does, not that it changed."),
  ("changelog", re.compile(r"\b(?:is|are) now\b", re.I), "Drop \"now\"; state the behavior."),
  ("changelog", re.compile(r"\bnow (?:supports?|uses?|shows?|has|have|includes?|offers?|lets|allows?|requires?|works?|available)\b", re.I), "Drop \"now\"; state the behavior."),
  ("changelog", re.compile(r"\bas of\b", re.I), "Docs describe the present state; no \"as of\"."),
  ("changelog", re.compile(r"\b(?:newly|new feature|new option|new toggle|new setting)\b", re.I), "Do not call things new."),
  ("changelog", re.compile(r"\b(?:introduced|introduces)\b", re.I), "Do not narrate introductions."),
  ("changelog", re.compile(r"(?<!is )(?<!are )(?<!be )(?<!been )(?<!gets )(?<!get )\bused to\b", re.I), "Do not describe past behavior."),
  ("changelog", re.compile(r"\b(?:coming soon|upcoming release|in a future (?:release|update))\b", re.I), "Do not promise future behavior."),
  ("changelog", re.compile(r"\bin (?:the )?(?:latest|newest|current) (?:release|version|update|build)\b", re.I), "Do not reference releases."),
  ("version-or-date", re.compile(r"\bv?\d+\.\d+\.\d+\b"), "No version numbers in prose."),
  ("version-or-date", re.compile(rf"\b{MONTHS}\.? (?:\d{{1,2}}, )?\d{{4}}\b"), "No dates in prose."),
  ("version-or-date", re.compile(r"\b20\d\d-[01]\d-[0-3]\d\b"), "No dates in prose."),
  ("vocabulary", re.compile(r"\b(?:leverag(?:e|es|ed|ing)|seamless(?:ly)?|robust|powerful|intuitive(?:ly)?|streamlined?|comprehensive|crucial|pivotal|delv(?:e|es|ing)|effortless(?:ly)?|cutting[- ]edge|game[- ]changer)\b", re.I), "Plain words only."),
  ("vocabulary", re.compile(r"\b(?:serves|serve|stands|functions) as\b", re.I), "Use \"is\"."),
  ("vocabulary", re.compile(r"\bin order to\b", re.I), "Use \"to\"."),
  ("vocabulary", re.compile(r"\bnot only\b.*\bbut also\b", re.I), "State it directly."),
]

INLINE_CODE = re.compile(r"`[^`]*`")
UI_LABEL = re.compile(r"\*\*[^*\n]+\*\*")
LINK_TARGET = re.compile(r"\]\([^)]*\)|<https?://[^>]*>|https?://\S+")


@dataclass(frozen=True)
class Violation:
  file: str
  line: int
  rule: str
  hint: str
  excerpt: str

  def render(self) -> str:
    return f"{self.file}:{self.line} [{self.rule}] {self.hint} :: {self.excerpt}"


def scrub(line: str) -> str:
  return UI_LABEL.sub("**label**", LINK_TARGET.sub("]", INLINE_CODE.sub("``", line)))


def lint_line(file: str, line_no: int, line: str) -> list[Violation]:
  text = scrub(line)
  found = []
  for rule, pattern, hint in RULES:
    if pattern.search(text):
      found.append(Violation(file, line_no, rule, hint, line.strip()[:160]))
  return found


def lint_lines(file: str, lines: list[tuple[int, str]]) -> list[Violation]:
  out = []
  for line_no, line in lines:
    out.extend(lint_line(file, line_no, line))
  return out


def added_lines(diff: str) -> dict[str, list[tuple[int, str]]]:
  result: dict[str, list[tuple[int, str]]] = {}
  current = None
  line_no = 0
  for raw in diff.splitlines():
    if raw.startswith("+++ "):
      target = raw[4:]
      current = target[2:] if target.startswith("b/") else None
      continue
    if raw.startswith("@@"):
      match = re.search(r"\+(\d+)", raw)
      line_no = int(match.group(1)) if match else 0
      continue
    if current is None:
      continue
    if raw.startswith("+"):
      result.setdefault(current, []).append((line_no, raw[1:]))
      line_no += 1
    elif raw.startswith(" "):
      line_no += 1
  return result


def lint_diff(diff: str) -> list[Violation]:
  out = []
  for file, lines in added_lines(diff).items():
    if file.endswith(".md"):
      out.extend(lint_lines(file, lines))
  return out


def new_lines(old: str, new: str) -> list[str]:
  old_set = set(old.splitlines())
  return [line for line in new.splitlines() if line not in old_set]
