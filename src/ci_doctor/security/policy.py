# V0，项目、快照和工具授权
import subprocess
from pathlib import Path


# 传入的是不是根目录，意思是必须是完整的项目文件
def validate_project_root(path: Path) -> Path:
    root = path.resolve(strict=True)
    try:
        result = subprocess.run(
            ["git", "-C", str(root), "rev-parse", "--show-toplevel"],
            check=True,
            capture_output=True,
            text=True,
            timeout=5,
        )
    except subprocess.CalledProcessError as exc:
        raise ValueError(f"Not a Git working tree: {root}") from exc
    except FileNotFoundError as exc:
        raise ValueError("Git is required to register a project.") from exc
    except subprocess.TimeoutExpired as exc:
        raise ValueError(f"Git root check timed out: {root}") from exc

    git_root = Path(result.stdout.removesuffix("\n")).resolve()
    if root != git_root:
        raise ValueError(f"Choose the Git repository root: {git_root}")
    return root
