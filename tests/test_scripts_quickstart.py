"""quickstart.sh and quickstart.ps1 say "Ready" only when every step worked.

The real scripts run against stand-ins for python, node and npm, so nothing is installed.
"""
import os
import shutil
import subprocess

import pytest

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_NODE = shutil.which("node")

SCRIPTS = [
    pytest.param(["bash", "quickstart.sh"], id="sh"),
    pytest.param(["pwsh", "-NoProfile", "-File", "quickstart.ps1"], id="ps1"),
]


@pytest.fixture(params=SCRIPTS)
def quickstart(request, tmp_path):
    """run(fail="npm ci", node="v18.20.0") -> (exit code, output); node=None: not installed"""
    command = request.param
    if os.name == "nt" or shutil.which(command[0]) is None:
        pytest.skip(f"needs {command[0]} on Linux or macOS")
    (tmp_path / "frontend" / "v4").mkdir(parents=True)
    shutil.copy(os.path.join(_ROOT, command[-1]), tmp_path)
    stubs = tmp_path / "stubs"
    stubs.mkdir()
    for tool in ("bash", "basename", "dirname"):  # the only directory on PATH is stubs/
        os.symlink(shutil.which(tool), stubs / tool)

    def stub(name, body):
        path = stubs / name
        path.write_text(f"#!/bin/bash\n{body}\n", encoding="utf-8")
        path.chmod(0o755)

    def run(fail=None, node="v22.12.0"):
        for name in ("python", "python3") + (("npm",) if node else ()):
            stub(name, f'echo "ran $(basename "$0") $*"; [[ "$(basename "$0") $*" != *"{fail}"* ]]')
        if node:
            # The version check itself runs in the real Node with another version number.
            stub("node", f'if [ "$1" = "-v" ]; then echo {node}; exit; fi\n'
                         f'exec "{_NODE}" -e "Object.defineProperty(process.versions, \'node\', '
                         f'{{value: \'{node[1:]}\'}}); $2"')
        result = subprocess.run(
            [shutil.which(command[0]), *command[1:]], cwd=tmp_path, capture_output=True,
            text=True, encoding="utf-8", env={**os.environ, "PATH": str(stubs)},
        )
        return result.returncode, result.stdout + result.stderr

    return run


needs_node = pytest.mark.skipif(_NODE is None, reason="needs Node.js")


@needs_node
def test_ready_when_everything_worked(quickstart):
    code, out = quickstart()
    assert code == 0, out
    assert "npm run build" in out and "Ready. Launch the app" in out


@needs_node
@pytest.mark.parametrize("step", ["pip install", "seed_demo.py", "npm ci", "npm run build"])
def test_not_ready_when_a_step_failed(quickstart, step):
    code, out = quickstart(fail=step)
    assert code == 1, out
    assert "Launch the app" not in out


def test_not_ready_without_node(quickstart):
    code, out = quickstart(node=None)
    assert code == 1, out
    assert "Node.js/npm not found" in out and "Launch the app" not in out


@needs_node
@pytest.mark.parametrize("version, enough", [
    ("v18.20.8", False), ("v20.18.3", False), ("v20.19.0", True), ("v21.7.3", False),
    ("v22.11.0", False), ("v22.12.0", True), ("v24.0.0", True),
])
def test_node_version_is_checked_before_the_build(quickstart, version, enough):
    code, out = quickstart(node=version)
    assert (code == 0) is enough, out
    assert ("ran npm ci" in out) is enough
    if not enough:
        assert version in out and "Node.js 20.19+ or 22.12+" in out
