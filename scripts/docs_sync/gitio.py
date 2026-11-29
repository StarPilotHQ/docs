import os
import subprocess
from dataclasses import dataclass
from pathlib import Path

EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"


class GitError(RuntimeError):
  pass


@dataclass(frozen=True)
class Commit:
  sha: str
  author: str
  email: str
  subject: str
  files: tuple[str, ...]


def git(cwd: Path | str, *args: str, check: bool = True, env: dict | None = None, input: str | None = None) -> str:
  merged_env = {**os.environ, "GIT_TERMINAL_PROMPT": "0", **(env or {})}
  result = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, env=merged_env, input=input)
  if check and result.returncode != 0:
    raise GitError(f"git {' '.join(args[:3])} failed: {result.stderr.strip()[:800]}")
  return result.stdout


@dataclass(frozen=True)
class Repo:
  path: Path

  def run(self, *args: str, check: bool = True, env: dict | None = None, input: str | None = None) -> str:
    return git(self.path, *args, check=check, env=env, input=input)

  def rev(self, ref: str) -> str:
    return self.run("rev-parse", "--verify", f"{ref}^{{commit}}").strip()

  def has(self, ref: str) -> bool:
    return bool(self.run("rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}", check=False).strip())

  def is_ancestor(self, ancestor: str, descendant: str) -> bool:
    result = subprocess.run(["git", "merge-base", "--is-ancestor", ancestor, descendant], cwd=self.path,
                            capture_output=True, text=True)
    if result.returncode not in (0, 1):
      raise GitError(f"merge-base --is-ancestor failed: {result.stderr.strip()}")
    return result.returncode == 0

  def merge_base(self, a: str, b: str) -> str:
    return self.run("merge-base", a, b).strip()

  def commits(self, base: str, target: str) -> list[Commit]:
    sep, end = "\x1f", "\x1e"
    out = self.run("log", "--no-merges", "--reverse", "--topo-order", "--name-only",
                   f"--format={end}%H{sep}%an{sep}%ae{sep}%s", f"{base}..{target}")
    commits = []
    for block in out.split(end):
      block = block.strip("\n")
      if not block:
        continue
      header, _, rest = block.partition("\n")
      sha, author, email, subject = header.split(sep, 3)
      files = tuple(line for line in rest.splitlines() if line.strip())
      commits.append(Commit(sha, author, email, subject, files))
    return commits

  def read(self, rev: str, path: str) -> str | None:
    result = subprocess.run(["git", "show", f"{rev}:{path}"], cwd=self.path, capture_output=True, text=True)
    return result.stdout if result.returncode == 0 else None

  def commit_date(self, rev: str) -> str:
    return self.run("show", "-s", "--format=%cI", rev).strip()

  def fetch(self, remote: str, *refs: str) -> None:
    self.run("fetch", "--quiet", "--no-tags", remote, *refs)


def ls_remote(url: str, ref: str) -> str:
  out = git(".", "ls-remote", url, ref).split()
  if not out:
    raise GitError(f"{ref} not found at {url}")
  return out[0]


def blobless_clone(url: str, dest: Path, branch: str | None = None) -> Repo:
  if (dest / "HEAD").exists() or (dest / ".git").exists():
    return Repo(dest)
  dest.parent.mkdir(parents=True, exist_ok=True)
  args = ["clone", "--quiet", "--filter=blob:none", "--no-checkout", "--bare"]
  if branch:
    args += ["--single-branch", "--branch", branch]
  git(".", *args, url, str(dest))
  return Repo(dest)


def write_branch_files(repo: Repo, remote: str, branch: str, files: dict[str, str | None], message: str,
                       author: tuple[str, str], push: bool = True) -> str:
  parent = repo.run("rev-parse", "--verify", "--quiet", f"refs/remotes/{remote}/{branch}", check=False).strip()
  index = repo.path / ".git" / f"docs-sync-index-{os.getpid()}"
  if not (repo.path / ".git").is_dir():
    index = repo.path / f"docs-sync-index-{os.getpid()}"
  env = {"GIT_INDEX_FILE": str(index), "GIT_AUTHOR_NAME": author[0], "GIT_AUTHOR_EMAIL": author[1],
         "GIT_COMMITTER_NAME": author[0], "GIT_COMMITTER_EMAIL": author[1]}
  try:
    repo.run("read-tree", parent or EMPTY_TREE, env=env)
    for path, content in files.items():
      if content is None:
        repo.run("update-index", "--force-remove", path, env=env)
        continue
      blob = repo.run("hash-object", "-w", "--stdin", input=content).strip()
      repo.run("update-index", "--add", "--cacheinfo", f"100644,{blob},{path}", env=env)
    tree = repo.run("write-tree", env=env).strip()
    args = ["commit-tree", tree, "-m", message] + (["-p", parent] if parent else [])
    commit = repo.run(*args, env=env).strip()
  finally:
    index.unlink(missing_ok=True)
  if push:
    lease = f"--force-with-lease=refs/heads/{branch}:{parent}" if parent else f"--force-with-lease=refs/heads/{branch}:"
    repo.run("push", "--quiet", lease, remote, f"{commit}:refs/heads/{branch}")
    repo.run("update-ref", f"refs/remotes/{remote}/{branch}", commit)
  return commit


def tree_blobs(repo: Repo, rev: str, keep) -> dict[str, str]:
  blobs = {}
  for line in repo.run("ls-tree", "-r", "--full-tree", rev).splitlines():
    meta, _, path = line.partition("\t")
    parts = meta.split()
    if len(parts) == 3 and parts[1] == "blob" and keep(path):
      blobs[path] = parts[2]
  return blobs


def prefetch(repo: Repo, remote: str, oids, batch: int = 2000) -> None:
  missing = repo.run("cat-file", "--batch-check=%(objectname) %(objecttype)", input="\n".join(oids) + "\n",
                     env={"GIT_NO_LAZY_FETCH": "1"}, check=False)
  wanted = [line.split()[0] for line in missing.splitlines() if line.endswith(" missing")]
  for i in range(0, len(wanted), batch):
    repo.run("-c", "fetch.negotiationAlgorithm=noop", "fetch", "--quiet", "--no-tags", "--no-write-fetch-head",
             "--filter=blob:none", "--stdin", remote, input="\n".join(wanted[i:i + batch]) + "\n")


def snapshot(repo: Repo, rev: str, keep, remote: str = "origin") -> dict[str, str]:
  blobs = tree_blobs(repo, rev, keep)
  prefetch(repo, remote, blobs.values())
  proc = subprocess.run(["git", "cat-file", "--batch"], cwd=repo.path, input="\n".join(blobs.values()).encode() + b"\n",
                        capture_output=True)
  if proc.returncode != 0:
    raise GitError(f"cat-file --batch failed: {proc.stderr.decode(errors='replace')[:400]}")
  data, out, pos = proc.stdout, {}, 0
  for path in blobs:
    header_end = data.index(b"\n", pos)
    header = data[pos:header_end].split()
    if len(header) != 3:
      pos = header_end + 1
      continue
    size = int(header[2])
    body = data[header_end + 1:header_end + 1 + size]
    pos = header_end + 1 + size + 1
    if b"\x00" not in body[:8000]:
      out[path] = body.decode(errors="replace")
  return out
