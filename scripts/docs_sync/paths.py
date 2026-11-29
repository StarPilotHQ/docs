import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import yaml


@lru_cache(maxsize=None)
def glob_regex(pattern: str) -> re.Pattern:
  out = []
  i = 0
  while i < len(pattern):
    if pattern.startswith("**/", i):
      out.append("(?:.*/)?")
      i += 3
    elif pattern.startswith("**", i):
      out.append(".*")
      i += 2
    elif pattern[i] == "*":
      out.append("[^/]*")
      i += 1
    elif pattern[i] == "?":
      out.append("[^/]")
      i += 1
    else:
      out.append(re.escape(pattern[i]))
      i += 1
  return re.compile("".join(out) + r"\Z")


def matches(path: str, patterns) -> bool:
  return any(glob_regex(p).match(path) for p in patterns)


@dataclass(frozen=True)
class PathRules:
  include: tuple[str, ...]
  exclude: tuple[str, ...]
  upstream_path: str = "openpilot"

  @classmethod
  def load(cls, path: Path) -> "PathRules":
    data = yaml.safe_load(path.read_text())
    return cls(tuple(data["include"]), tuple(data.get("exclude", ())), data.get("upstream_path", "openpilot"))

  def relevant(self, path: str) -> bool:
    return matches(path, self.include) and not matches(path, self.exclude)

  def relevant_files(self, files) -> list[str]:
    return [f for f in files if self.relevant(f)]

  def covers_prefix(self, prefix: str) -> bool:
    if not prefix:
      return True
    root = prefix.rstrip("/") + "/"
    if matches(root, self.exclude) or matches(root + "x", self.exclude):
      return False
    return any(p.startswith(root) or p.startswith("**") or root.startswith(p.split("*", 1)[0]) and "*" in p for p in self.include)
