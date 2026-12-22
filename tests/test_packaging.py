"""Packaging tests verifying src layout, subpackages, CLI flags, and wheel install."""

from __future__ import annotations

import os
import subprocess
import sys
import venv
from pathlib import Path

from typer.testing import CliRunner

from loupe import __version__
from loupe.cli import app

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_all_subpackages_have_init_and_version_is_1_1_0() -> None:
    assert __version__ == "1.2.0"
    for pkg in (
        "ears",
        "mouth",
        "brain",
        "tools",
        "tools/office",
        "eyes",
        "eyes/video",
        "memory",
        "server",
    ):
        init_file = REPO_ROOT / "src" / "loupe" / pkg / "__init__.py"
        assert init_file.is_file(), f"Missing {init_file}"


def test_root_flags_and_subcommands_coexist(tmp_path: Path) -> None:
    from unittest.mock import patch

    runner = CliRunner()

    ver = runner.invoke(app, ["--version"])
    assert ver.exit_code == 0
    assert "1.2.0" in ver.stdout

    with patch("loupe.cli.repl.run_repl") as mock_repl:
        default = runner.invoke(app, [])
        assert default.exit_code == 0
        mock_repl.assert_called_once()
        assert mock_repl.call_args.kwargs["mode"] == "typing"
        assert mock_repl.call_args.kwargs["web"] is False

    with patch("loupe.cli.repl.run_repl") as mock_repl:
        flagged = runner.invoke(app, ["--voice", "--web", "--cwd", str(tmp_path)])
        assert flagged.exit_code == 0
        mock_repl.assert_called_once()
        assert mock_repl.call_args.kwargs["mode"] == "voice"
        assert mock_repl.call_args.kwargs["web"] is True
        assert mock_repl.call_args.kwargs["cwd"] == tmp_path.resolve()

    conflict = runner.invoke(app, ["--voice", "--type"])
    assert conflict.exit_code == 2

    for sub in ("doctor", "setup", "hear", "listen-test"):
        res = runner.invoke(app, [sub, "--help"])
        assert res.exit_code == 0, f"Subcommand {sub} failed: {res.stdout}"


def test_build_wheel_install_in_temp_venv_and_run_version(tmp_path: Path) -> None:
    wheel_dir = tmp_path / "wheels"
    wheel_dir.mkdir()
    build_proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "pip",
            "wheel",
            str(REPO_ROOT),
            "--no-build-isolation",
            "--no-deps",
            "-w",
            str(wheel_dir),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert build_proc.returncode == 0, build_proc.stderr + build_proc.stdout
    wheels = list(wheel_dir.glob("loupe_agent-1.2.0-*.whl"))
    assert len(wheels) == 1, f"Expected 1 wheel, got {wheels}"

    env_dir = tmp_path / "venv"
    venv.create(env_dir, system_site_packages=True, with_pip=False)
    venv_python = env_dir / "bin" / "python"
    venv_loupe = env_dir / "bin" / "loupe"

    install_proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "pip",
            "--python",
            str(venv_python),
            "install",
            "--no-deps",
            "--no-index",
            "--force-reinstall",
            str(wheels[0]),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert install_proc.returncode == 0, install_proc.stderr + install_proc.stdout
    assert venv_loupe.is_file()

    # Run outside the repo root without src/ on PYTHONPATH; expose outer venv's
    # third-party deps (excluding src/ and editable loupe) so the test stays offline.
    import site

    env_site = next(env_dir.glob("lib/python*/site-packages"))
    outer_site = next(p for p in site.getsitepackages() if ".venv" in p)
    clean_env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
    clean_env["PYTHONPATH"] = f"{env_site}:{outer_site}"

    ver_proc = subprocess.run(
        [str(venv_loupe), "--version"],
        cwd=str(tmp_path),
        env=clean_env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert ver_proc.returncode == 0, ver_proc.stderr + ver_proc.stdout
    assert "1.2.0" in ver_proc.stdout

    origin_proc = subprocess.run(
        [str(venv_python), "-c", "import loupe; print(loupe.__file__)"],
        cwd=str(tmp_path),
        env=clean_env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert origin_proc.returncode == 0, origin_proc.stderr + origin_proc.stdout
    assert str(env_site) in origin_proc.stdout
