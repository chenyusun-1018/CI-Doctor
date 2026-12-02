"""从仓库内登记的模板生成带初始提交的独立样例仓库。"""

import argparse
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

FIXTURES_DIR = Path(__file__).resolve().parents[1] / "benchmarks" / "fixtures"
CASE_FILES = {
    "missing_definition": (
        "order_demo/__init__.py",
        "order_demo/routes.py",
        "order_demo/order_service.py",
        "order_demo/legacy_order_service.py",
        "tests/test_orders.py",
    ),
}


def materialize_case(case_name: str) -> Path:
    """复制指定样例并提交，返回新建 Git 仓库的绝对路径。

    `case_name` 必须是 `CASE_FILES` 登记的名称。未知名称或非法模板文件
    会触发 `ValueError`。文件操作或 Git 执行失败时清理新目录，并向上传递异常。
    成功后保留仓库，供调用者运行测试和读取提交。
    """
    if case_name not in CASE_FILES:
        raise ValueError(f"Unknown benchmark case: {case_name}")

    fixture = FIXTURES_DIR / case_name
    files = CASE_FILES[case_name]
    repository = Path(tempfile.mkdtemp(prefix=f"ci-doctor-{case_name}-")).resolve()
    try:
        # 登记文件清单让临时缓存、未登记的本地文件和评测真值留在样例仓库之外。
        for relative_path in files:
            source = fixture / relative_path
            if source.resolve(strict=True) != source or not source.is_file():
                raise ValueError(
                    f"Expected a regular template file without symlinks: {relative_path}"
                )
            destination = repository / relative_path
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, destination)

        # 外层 Git hook 等调用者可能带入 GIT_DIR 和 GIT_INDEX_FILE，先隔离 Git 环境。
        git_env = {name: value for name, value in os.environ.items() if not name.startswith("GIT_")}
        git_env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
        commands = (
            ("init", "--quiet", "--template=", "--initial-branch=main"),
            ("add", "--", *files),
            (
                "-c",
                "user.name=CI Doctor Benchmark",
                "-c",
                "user.email=benchmark@ci-doctor.invalid",
                "commit",
                "--quiet",
                "-m",
                f"Materialize benchmark: {case_name}",
            ),
        )
        for command in commands:
            subprocess.run(
                ["git", *command],
                cwd=repository,
                env=git_env,
                check=True,
                capture_output=True,
                text=True,
                timeout=10,
            )
    except BaseException:
        # 中断时也尝试清理本次创建的目录，同时保留原始异常。
        shutil.rmtree(repository, ignore_errors=True)
        raise

    return repository


def main() -> None:
    """从命令行读取样例名，向 stdout 输出仓库路径，失败时以状态码 2 退出。"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", choices=CASE_FILES, help="Benchmark case to materialize.")
    args = parser.parse_args()
    try:
        repository = materialize_case(args.case)
    except subprocess.CalledProcessError as exc:
        parser.exit(2, f"Could not materialize {args.case}: {exc.stderr.strip() or exc}\n")
    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
        parser.exit(2, f"Could not materialize {args.case}: {exc}\n")
    print(repository)


if __name__ == "__main__":
    main()
