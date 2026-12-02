"""从命令行验证样例生成、提交和故障复现。"""

import os
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "materialize_case.py"
MATERIALIZE = [sys.executable, str(SCRIPT)]


@pytest.fixture
def sample_workspace(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """让样例仓库出现在测试专用的临时目录，路径中包含空格。"""
    workspace = tmp_path / "sample work"
    workspace.mkdir()
    monkeypatch.setenv("TMPDIR", str(workspace))
    return workspace


def test_materialized_case_has_a_commit_and_reproduces_failure(sample_workspace: Path) -> None:
    """检查新仓库及提交身份，再在子进程验证样例的实际调用失败。"""
    unrelated_git_dir = sample_workspace / "unrelated-git-dir"
    result = subprocess.run(
        [*MATERIALIZE, "missing_definition"],
        cwd=sample_workspace,
        env=os.environ | {"GIT_DIR": str(unrelated_git_dir), "GIT_AUTHOR_NAME": "Unrelated Author"},
        check=True,
        capture_output=True,
        text=True,
        timeout=35,
    )
    repository = Path(result.stdout.strip())
    assert repository.parent == sample_workspace.resolve()
    assert (repository / ".git").is_dir()
    assert not unrelated_git_dir.exists()

    git = ["git", "-C", str(repository)]
    tracked = subprocess.check_output([*git, "ls-tree", "-r", "--name-only", "HEAD"], text=True)
    assert set(tracked.splitlines()) == {
        "order_demo/__init__.py",
        "order_demo/routes.py",
        "order_demo/order_service.py",
        "order_demo/legacy_order_service.py",
        "tests/test_orders.py",
    }
    identity = subprocess.check_output([*git, "log", "-1", "--format=%an <%ae>"], text=True)
    assert identity.strip() == "CI Doctor Benchmark <benchmark@ci-doctor.invalid>"
    assert subprocess.check_output([*git, "remote"], text=True) == ""

    # 真实运行会返回 1。还要核对 nodeid 和 traceback，避免把收集失败误判成目标故障。
    run = subprocess.run(
        [
            sys.executable,
            "-B",
            "-m",
            "pytest",
            "-q",
            "-p",
            "no:cacheprovider",
            "tests/test_orders.py",
        ],
        cwd=repository,
        env=os.environ | {"PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1", "PYTEST_ADDOPTS": ""},
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert run.returncode == pytest.ExitCode.TESTS_FAILED, run.stdout + run.stderr
    assert "FAILED tests/test_orders.py::test_post_order_creates_order" in run.stdout
    assert "order_demo/routes.py:" in run.stdout
    assert "AttributeError: module 'order_demo.order_service' has no attribute 'create_order'" in (
        run.stdout
    )
    assert "1 failed" in run.stdout
    assert subprocess.check_output([*git, "status", "--porcelain"], text=True) == ""


@pytest.mark.parametrize("case_name", ["unknown", "../missing_definition"])
def test_rejects_unregistered_case(sample_workspace: Path, case_name: str) -> None:
    """未知名称和路径片段均无法创建临时仓库。"""
    result = subprocess.run([*MATERIALIZE, case_name], capture_output=True, text=True, timeout=10)
    assert result.returncode == 2
    assert "invalid choice" in result.stderr
    assert not list(sample_workspace.iterdir())


def test_cleans_up_if_git_is_unavailable(
    sample_workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Git 启动失败后报告错误并清理已复制的文件。"""
    monkeypatch.setenv("PATH", str(sample_workspace))
    result = subprocess.run(
        [*MATERIALIZE, "missing_definition"], capture_output=True, text=True, timeout=10
    )
    assert result.returncode == 2
    assert "Could not materialize missing_definition" in result.stderr
    assert "git" in result.stderr
    assert not list(sample_workspace.iterdir())


def test_rejects_a_template_symlink(sample_workspace: Path, tmp_path: Path) -> None:
    """在独立模板中模拟链接，确认脚本不会把模板外文件复制进仓库。"""
    script_copy = tmp_path / "scripts" / SCRIPT.name
    script_copy.parent.mkdir()
    script_copy.write_bytes(SCRIPT.read_bytes())
    package = tmp_path / "benchmarks" / "fixtures" / "missing_definition" / "order_demo"
    package.mkdir(parents=True)
    external_file = tmp_path / "external.py"
    external_file.write_text("# File outside the fixture\n", encoding="utf-8")
    (package / "__init__.py").symlink_to(external_file)

    result = subprocess.run(
        [sys.executable, str(script_copy), "missing_definition"],
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert result.returncode == 2
    assert "Expected a regular template file without symlinks" in result.stderr
    assert not list(sample_workspace.iterdir())
