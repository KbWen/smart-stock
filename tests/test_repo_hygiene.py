"""Regression guards for the Tier 1 repo hygiene contract.

These pin decisions that are easy to silently undo with a stray `git add`:

* runtime artifacts (`stock_list_cache.json`, `tw_stocks_analysis_refined.csv`)
  are produced by `core/config.py` / `fetch_stocks.py` at runtime and must stay
  out of version control — a committed cache goes stale and gets served as if
  it were current;
* `deploy_brain.*` installer wrappers live under `installers/` only. The old
  root copies lacked the cache-origin verification in
  `installers/deploy_brain.sh`, so re-adding them would reintroduce a path that
  pulls and execs a framework source without checking where it came from;
* `.env` may hold a model signing key, and the docs promise that git ignores it;
* the scripts the README tells users to run must be executable in a fresh clone;
* archived Work Log filenames must end in `.md`, or every `*.md` validator
  silently skips them (this is how two files accumulated years of unnoticed
  content defects).

No network and no Docker needed — these read the repo and ask git what it tracks.
"""
import os
import shutil
import subprocess

import pytest

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

RUNTIME_ARTIFACTS = ("stock_list_cache.json", "tw_stocks_analysis_refined.csv")
WRAPPERS = ("deploy_brain.sh", "deploy_brain.ps1", "deploy_brain.cmd")
EXECUTABLE_SCRIPTS = (
    "quickstart.sh", "start.sh", "daily_run.sh", "scripts/daily_run.sh",
    "docker-entrypoint.sh",
)


def _git(*args):
    """Run a git command in the repo, or skip if git/the repo is unavailable."""
    if shutil.which("git") is None:
        pytest.skip("git not available")
    proc = subprocess.run(
        ("git", *args), cwd=_ROOT, capture_output=True, text=True
    )
    if proc.returncode != 0:
        pytest.skip(f"git {' '.join(args)} failed: {proc.stderr.strip()}")
    return proc.stdout


def _ignored(*paths):
    """The subset of paths that .gitignore matches, tracked or not."""
    if shutil.which("git") is None:
        pytest.skip("git not available")
    # check-ignore exits 1 when nothing matches, so _git (which skips on
    # non-zero) cannot be used here. --no-index also judges tracked files.
    proc = subprocess.run(
        ("git", "check-ignore", "--no-index", "--stdin"),
        cwd=_ROOT, input="\n".join(paths), capture_output=True, text=True,
        encoding="utf-8",
    )
    if proc.returncode not in (0, 1):
        pytest.skip(f"git check-ignore failed: {proc.stderr.strip()}")
    return set(proc.stdout.splitlines())


def _read(name):
    with open(os.path.join(_ROOT, name), encoding="utf-8") as f:
        return f.read()


def test_runtime_artifacts_are_not_tracked():
    tracked = set(_git("ls-files").splitlines())
    for artifact in RUNTIME_ARTIFACTS:
        assert artifact not in tracked, (
            f"{artifact} is a runtime artifact and must not be committed — "
            "a committed copy goes stale and is served as if current"
        )


def test_runtime_artifacts_are_gitignored():
    ignored = _read(".gitignore").splitlines()
    for artifact in RUNTIME_ARTIFACTS:
        assert artifact in ignored, f"{artifact} must be listed in .gitignore"


def test_env_files_are_gitignored_but_the_example_is_not():
    secret_files = {".env", ".env.local", ".env.production", "frontend/v4/.env"}
    assert _ignored(*secret_files, ".env.example") == secret_files
    assert ".env.example" in _git("ls-files").splitlines()


def test_generated_local_files_are_neither_tracked_nor_trackable():
    """Database copies hold a user's own data; Playwright output holds local paths."""
    generated = {
        "storage.db",
        "storage.db.bak.20261224_0900",
        "storage_20261224.db",
        "storage_clean.db",
        "recovered.db",
        "frontend/v4/playwright-report/index.html",
        "frontend/v4/test-results/trace.zip",
    }
    assert _ignored(*generated) == generated
    tracked = _git("ls-files").splitlines()
    assert not [p for p in tracked if "playwright-report/" in p or "test-results/" in p]


def test_scripts_users_run_are_executable_in_git():
    """`./quickstart.sh` is the first command of the README. Committed as 100644 it
    fails with "Permission denied" in every fresh clone on Linux and macOS.
    """
    modes = {
        line.split("\t")[1]: line.split()[0]
        for line in _git("ls-files", "-s", "--", *EXECUTABLE_SCRIPTS).splitlines()
    }
    assert modes == {script: "100755" for script in EXECUTABLE_SCRIPTS}


def test_installer_wrappers_live_only_under_installers():
    for wrapper in WRAPPERS:
        assert not os.path.exists(os.path.join(_ROOT, wrapper)), (
            f"{wrapper} must not exist at the repo root — the root copy skipped "
            "the cache-origin check that installers/deploy_brain.sh performs"
        )
        assert os.path.exists(os.path.join(_ROOT, "installers", wrapper)), (
            f"installers/{wrapper} is the canonical wrapper and must exist"
        )


def test_manifest_records_only_the_installers_wrappers():
    manifest = _read(".agentcortex-manifest")
    for wrapper in WRAPPERS:
        assert f"installers/{wrapper}" in manifest
        assert f"\nwrapper {wrapper}" not in manifest, (
            f"manifest must not record a root-level {wrapper}"
        )


def test_docs_and_framework_docs_namespaces_stay_disjoint():
    """docs/ is project-owned; .agentcortex/docs/ is framework-owned.

    An older AgentCortex version deployed framework documentation into docs/,
    leaving 17 same-named files whose content then drifted from the copies the
    framework actually maintains. Re-introducing that overlap makes it
    impossible for a reader to tell which copy is authoritative.
    Ref: docs/specs/retire-legacy-docs-layout.md
    """
    tracked = _git("ls-files").splitlines()
    project = {p[len("docs/"):] for p in tracked if p.startswith("docs/")}
    framework = {
        p[len(".agentcortex/docs/"):]
        for p in tracked
        if p.startswith(".agentcortex/docs/")
    }
    overlap = sorted(project & framework)
    assert not overlap, (
        "these paths are tracked under BOTH docs/ and .agentcortex/docs/: "
        f"{overlap} — framework docs belong only under .agentcortex/docs/"
    )


def test_archived_worklog_filenames_end_in_md():
    archive = os.path.join(_ROOT, ".agentcortex", "context", "archive")
    for entry in os.listdir(archive):
        path = os.path.join(archive, entry)
        if os.path.isdir(path) or entry.startswith("."):
            continue
        assert entry.endswith((".md", ".jsonl")), (
            f"archived file {entry!r} has a malformed name — every *.md "
            "validator silently skips files that do not end in .md"
        )


def test_deployed_framework_files_are_not_gitignored():
    """A file the framework deploys but git ignores exists only on the machine
    that ran the deployer. A blanket `.claude/` ignore did exactly that: a fresh
    clone (CI, a cloud session, a new contributor) lacked 24 files, among them
    every review/implement agent, /spec and /hotfix, and validate.sh failed there
    while it passed for the maintainer.
    """
    entries = [
        line.split(" ")[1]
        for line in _read(".agentcortex-manifest").splitlines()
        if line.startswith(("core ", "scaffold ", "wrapper "))
    ]
    assert entries, "no entries parsed from .agentcortex-manifest"
    ignored = _ignored(*entries)
    assert not ignored, f"deployed framework files are gitignored: {sorted(ignored)}"


def test_shell_scripts_are_checked_out_with_lf():
    """The framework's .gitattributes covers only its own files, and a framework
    update replaces an unedited copy. Losing this project's `*.sh` rule makes a
    Windows clone (core.autocrlf=true) build a Docker image whose entrypoint
    cannot start.
    """
    scripts = [p for p in _git("ls-files", "*.sh").splitlines() if p]
    assert "docker-entrypoint.sh" in scripts
    attrs = _git("check-attr", "eol", "--", *scripts).splitlines()
    wrong = [a for a in attrs if not a.endswith(": eol: lf")]
    assert not wrong, f"shell scripts without eol=lf: {wrong}"
