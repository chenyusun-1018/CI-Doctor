import json
import subprocess
from pathlib import Path

import pytest
from typer.testing import CliRunner

from ci_doctor.entrypoints.cli import app

runner = CliRunner()


@pytest.fixture
def registry_dir(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Path:  # tmp_path 会为测试提供一个独立的临时目录
    config = tmp_path / "profiles.toml"  # 这里的 / 是 pathlib.Path 提供的路径拼接方式。
    config.write_text(
        '[profiles.demo]\nimage = "ci-doctor-runner:demo"\n', encoding="utf-8"
    )  # 写入image= xxx,docker镜像的名字
    data_dir = tmp_path / "state"
    monkeypatch.setenv("CI_DOCTOR_CONFIG", str(config))
    monkeypatch.setenv("CI_DOCTOR_DATA_DIR", str(data_dir))
    return data_dir / "projects"  # 将临时项目注册目录的路径返回给需要使用这个 Fixture 的测试函数。


@pytest.fixture
def repository(tmp_path: Path) -> Path:  # 初始化git仓库
    path = tmp_path / "target repo"
    subprocess.run(
        ["git", "init", "-q", str(path)], check=True
    )  # subprocess 是 Python 中用于启动和管理外部进程的标准库。
    return path.resolve()


@pytest.mark.parametrize(
    "args", [["--help"], ["project", "--help"], ["report", "--help"]]
)  # 确保cli这个入口没有问题
def test_help(args: list[str]) -> None:
    result = runner.invoke(app, args)
    assert result.exit_code == 0, result.output


def test_registered_project_can_be_read_on_another_invocation(
    repository: Path, registry_dir: Path
) -> None:
    args = ["project", "add", str(repository), "--name", "sample-repo", "--profile", "demo"]
    result = runner.invoke(app, args)
    assert result.exit_code == 0, result.output
    assert json.loads((registry_dir / "sample-repo.json").read_text()) == {
        "name": "sample-repo",
        "root_path": str(repository),
        "profile": "demo",
    }
    repeated = runner.invoke(app, args)
    assert repeated.exit_code == 0, repeated.output

    result = runner.invoke(app, ["diagnose", "--project", "sample-repo", "--tests", "tests"])
    assert result.exit_code == 1
    assert "pytest runner is implemented" in result.output


# 这个是在测试已被register的文件不可以再次创建在新的git repository
def test_registration_does_not_replace_a_different_repository(
    repository: Path, registry_dir: Path
) -> None:
    args = ["--name", "sample-repo", "--profile", "demo"]
    original = runner.invoke(app, ["project", "add", str(repository), *args])
    assert original.exit_code == 0, original.output
    other = repository.with_name("another-repo")  # 新建一个another-repo的git路径仓库
    subprocess.run(["git", "init", "-q", str(other)], check=True)

    result = runner.invoke(app, ["project", "add", str(other), *args])
    assert result.exit_code == 2
    assert "already in use" in result.output
    saved = json.loads((registry_dir / "sample-repo.json").read_text())
    assert saved["root_path"] == str(repository)


@pytest.mark.parametrize(
    ("target", "name", "profile", "error"),
    [
        ("subdirectory", "sample-repo", "demo", "Choose the Git repository root"),
        ("root", "../escape", "demo", "Invalid project name"),
        ("root", "sample-repo", "unknown", "Unknown execution profile"),
    ],
)
def test_registration_rejects_invalid_input(
    repository: Path, registry_dir: Path, target: str, name: str, profile: str, error: str
) -> None:
    subdirectory = repository / "tests"
    subdirectory.mkdir()
    path = subdirectory if target == "subdirectory" else repository
    result = runner.invoke(app, ["project", "add", str(path), "--name", name, "--profile", profile])
    assert result.exit_code == 2
    assert error in result.output
    assert not registry_dir.exists()


def test_diagnose_rejects_an_unknown_project(registry_dir: Path) -> None:
    result = runner.invoke(app, ["diagnose", "--project", "missing", "--tests", "tests"])
    assert result.exit_code == 2
    assert "Project is not registered: missing" in result.output
    assert not registry_dir.exists()
