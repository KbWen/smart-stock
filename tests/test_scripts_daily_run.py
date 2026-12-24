"""scripts/daily_run.sh passes its arguments and the result of daily_run.sh on."""
import os
import shutil
import subprocess

import pytest

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@pytest.mark.skipif(os.name == "nt" or shutil.which("bash") is None, reason="needs bash")
def test_wrapper_runs_the_root_script_even_when_that_is_not_executable(tmp_path):
    (tmp_path / "scripts").mkdir()
    shutil.copy(os.path.join(_ROOT, "scripts", "daily_run.sh"), tmp_path / "scripts")
    root_script = tmp_path / "daily_run.sh"
    root_script.write_text('echo "args: $*"\nexit 7\n', encoding="utf-8")
    root_script.chmod(0o644)

    result = subprocess.run(
        ["bash", str(tmp_path / "scripts" / "daily_run.sh"), "--limit", "5"],
        capture_output=True, text=True,
    )
    assert (result.returncode, result.stdout.strip()) == (7, "args: --limit 5")
