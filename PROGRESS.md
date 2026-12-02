# CI-Doctor 开发进度

最近核对日期为 2026-12-02。开发顺序见 [实施指南](docs/IMPLEMENTATION_GUIDE.md)，协作约定见 [AGENTS.md](AGENTS.md)。

## 当前状态

已验收 Implementation §3「第一步 · 初始化项目与 CLI」。下一步是 §4.1「做最小样例和授权快照」，先交付最小 `missing_definition` 样例和样例仓库生成脚本。本次建立协作与进度文档，业务代码基线为 `370f57e`。

## §3 初始化项目与 CLI · 已验收

- CLI 提供 `project add`、`diagnose` 和 `report` 的入口与帮助页。
- `project add` 校验项目名、profile 和实际 Git 仓库根目录，将项目名、真实根目录和 profile 写入本地 JSON。相同记录可重复注册，同名但内容不同的记录会被拒绝。
- `diagnose` 校验 `--tests` 和 `--log` 二选一并读取项目记录，随后返回 runner 尚未接入的提示。`report` 提示报告存储仍待接入。

| 核心文件 | 当前职责 |
| --- | --- |
| [`pyproject.toml`](pyproject.toml)、[`uv.lock`](uv.lock) | Python 版本、命令入口、工具配置和依赖锁定 |
| [`entrypoints/cli.py`](src/ci_doctor/entrypoints/cli.py) | Typer 命令、输入检查和调用注册流程 |
| [`config.py`](src/ci_doctor/config.py)、[`configs/demo.toml`](configs/demo.toml) | 读取并校验执行 profile |
| [`domain/contracts.py`](src/ci_doctor/domain/contracts.py)、[`security/policy.py`](src/ci_doctor/security/policy.py) | 项目模型、名称规则和 Git 根目录校验 |
| [`persistence/local_store.py`](src/ci_doctor/persistence/local_store.py) | 本地 JSON 保存、读取和同名冲突处理 |
| [`tests/unit/test_cli.py`](tests/unit/test_cli.py) | 覆盖帮助页、注册、重复注册、同名冲突、非法输入及未知项目 |

代码陪读见 [第一次项目注册](docs/CODE_READING_WALKTHROUGH.md)。

### 实际验收

本次通过 `UV_NO_CACHE=1 UV_MANAGED_PYTHON=1` 运行下列 `uv` 命令。默认缓存目录曾触发沙箱权限错误，禁用缓存后复跑成功。

| 命令 | 实际结果 |
| --- | --- |
| `uv run --locked ci-doctor --help` | 退出码 0 |
| `uv run --locked ci-doctor project --help` | 退出码 0 |
| `uv run --locked ruff check .` | 通过 |
| `uv run --locked ruff format --check .` | 30 个文件符合格式 |
| `uv run --locked pytest -q` | 9 通过，0 失败 |
| `docker info --format '{{.ServerVersion}}'` | 当前沙箱无法访问 daemon socket，Docker 服务状态未核实 |

## §4 及后续 · 待实现

- `benchmarks/fixtures/` 尚无实际故障样例。`scripts/materialize_case.py`、快照模块、容器 runner 和容器内 pytest 入口仍是占位文件。
- 授权快照、真实 pytest 执行、证据和报告、模型调查、复测和日志导入、API、Worker、评测及 GitHub Actions 工作流均待实现。现有测试仅验证已实现的 CLI 和项目注册。Docker 集成与端到端验收尚未运行。

## 下一开发子阶段

获得维护者确认后，按 [实施指南 §4.1](docs/IMPLEMENTATION_GUIDE.md#41-做最小样例和授权快照) 实现 `missing_definition` 最小样例及 `scripts/materialize_case.py`。验收时从模板生成独立 Git 仓库和本地提交，单独运行样例 pytest，核对失败位置和预期 traceback，并确认常规测试仍通过。随后等待确认，再实现基于 Commit SHA 的授权快照与清单。
