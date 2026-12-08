"""Fetch the code repository: a shallow clone of a public GitHub repo.

Local folders are accepted only when SARAL_MAPPING_ALLOW_LOCAL=1 (for
development), so a hosted server can't be asked to read its own disk.
"""
import hashlib
import os
import re
import shutil
import subprocess
from pathlib import Path

REPOS_DIR = Path("temp/repos")
CLONE_TIMEOUT_S = 120
GITHUB_URL = re.compile(r"^https://github\.com/[\w.-]+/[\w.-]+?(?:\.git)?/?$")

_local_repos = {}  # repo_id -> Path, for local folders (dev only)


def _repo_id(key: str) -> str:
    return hashlib.sha1(key.encode("utf-8")).hexdigest()[:12]


def load_repo(repo: str):
    """Returns (repo_id, path). Re-uses an earlier clone of the same URL."""
    repo = repo.strip()

    if GITHUB_URL.match(repo):
        url = repo.rstrip("/")
        repo_id = _repo_id(url.lower().removesuffix(".git"))
        path = REPOS_DIR / repo_id
        if not path.exists():
            REPOS_DIR.mkdir(parents=True, exist_ok=True)
            try:
                subprocess.run(
                    ["git", "clone", "--depth", "1", "--quiet", url, str(path)],
                    check=True,
                    capture_output=True,
                    text=True,
                    timeout=CLONE_TIMEOUT_S,
                    env={**os.environ, "GIT_TERMINAL_PROMPT": "0"},  # never hang on a login prompt
                )
            except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as e:
                shutil.rmtree(path, ignore_errors=True)
                detail = getattr(e, "stderr", "") or "timed out"
                raise RuntimeError(f"Could not clone {url}: {detail.strip()}") from e
        return repo_id, path

    if os.getenv("SARAL_MAPPING_ALLOW_LOCAL") == "1" and Path(repo).is_dir():
        path = Path(repo).resolve()
        repo_id = "local-" + _repo_id(str(path))
        _local_repos[repo_id] = path
        return repo_id, path

    raise ValueError("Enter a public GitHub repository URL, e.g. https://github.com/owner/repo")


def get_repo_path(repo_id: str) -> Path:
    if repo_id in _local_repos:
        return _local_repos[repo_id]
    if not re.fullmatch(r"[0-9a-f]{12}", repo_id):
        raise ValueError("Unknown repository id")
    path = REPOS_DIR / repo_id
    if not path.is_dir():
        raise ValueError("Repository not found; run the mapping again")
    return path


def resolve_inside(root: Path, relative_file: str) -> Path:
    """Resolve a repo-relative path, refusing anything that escapes the repo."""
    root = root.resolve()
    target = (root / relative_file).resolve()
    if root != target and root not in target.parents:
        raise ValueError("Path is outside the repository")
    if not target.is_file():
        raise ValueError("File not found in the repository")
    return target
