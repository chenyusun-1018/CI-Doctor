<!-- 用法、支持环境和 demo -->
# CI Doctor

CI Doctor 面向 Python 开发者，目标是调查 pytest 故障并给出可追溯的诊断报告。当前里程碑提供 CLI 与本地项目注册。

## 本地运行

在仓库根目录执行。需要 uv、Python 3.12 和 Git。

```bash
uv sync --locked
uv run --locked ci-doctor --help
uv run --locked ci-doctor project add /absolute/path/to/target-repo --name sample-repo --profile demo
```

`demo` 定义在 `configs/demo.toml`。本地注册记录保存在 `.ci-doctor/projects/`。使用 `CI_DOCTOR_CONFIG` 和 `CI_DOCTOR_DATA_DIR` 可指定其他配置文件和数据目录。

```bash
uv run --locked ruff check .
uv run --locked pytest -q
```

下一阶段是固定源码快照和运行真实 pytest。实现步骤见[开发实施指南](docs/IMPLEMENTATION_GUIDE.md)。
