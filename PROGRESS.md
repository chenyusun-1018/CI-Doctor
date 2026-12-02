# CI-Doctor 开发进度

最近核对日期为 2026-12-02。开发顺序见 [实施指南](docs/IMPLEMENTATION_GUIDE.md)，协作约定见 [AGENTS.md](AGENTS.md)。

## 当前状态

Implementation §3「第一步 · 初始化项目与 CLI」已验收。§4.1 的 `missing_definition` 最小样例与仓库生成脚本已验收，授权快照待实现。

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

§3 基线验收通过 `UV_NO_CACHE=1 UV_MANAGED_PYTHON=1` 运行下列 `uv` 命令。默认缓存目录曾触发沙箱权限错误，禁用缓存后复跑成功。

| 命令 | 实际结果 |
| --- | --- |
| `uv run --locked ci-doctor --help` | 退出码 0 |
| `uv run --locked ci-doctor project --help` | 退出码 0 |
| `uv run --locked ruff check .` | 通过 |
| `uv run --locked ruff format --check .` | 30 个文件符合格式 |
| `uv run --locked pytest -q` | 9 通过，0 失败 |
| `docker info --format '{{.ServerVersion}}'` | 当前沙箱无法访问 daemon socket，Docker 服务状态未核实 |

## §4.1 最小缺失定义样例与样例仓库 · 已验收

- [`benchmarks/fixtures/missing_definition/`](benchmarks/fixtures/missing_definition) 提供订单路由、当前及旧版服务模块和一条故意失败的测试。
- [`scripts/materialize_case.py`](scripts/materialize_case.py) 将已登记的文件复制到独立临时目录，用命令级身份创建本地 Git 提交，并输出仓库路径。Git 或文件操作失败时尝试清理半成品。
- [`tests/integration/test_materialize_case.py`](tests/integration/test_materialize_case.py) 覆盖提交和故障复现、调用环境隔离、未知案例、路径片段、Git 缺失和模板链接。
- 学习记录见 [4.1 最小缺失定义样例陪读](docs/learning/04-1-missing-definition-fixture.md)。

| 验收 | 实际结果 |
| --- | --- |
| `uv run --locked ruff check .` | 通过 |
| `uv run --locked ruff format --check .` | 39 个文件符合格式 |
| `uv run --locked pytest -q` | 14 通过，0 失败 |
| `uv run --locked pytest -q --collect-only` | 收集 14 项项目测试，样例测试由集成测试显式启动的子进程运行 |
| `python scripts/materialize_case.py missing_definition` 和 `git -C "$sample_repo" rev-parse HEAD` | 生成独立仓库，能够读取完整 Commit SHA |
| 在样例目录运行 `python -B -m pytest -q -p no:cacheprovider tests/test_orders.py` | 预期的 1 项失败，退出码 1。失败 nodeid 为 `tests/test_orders.py::test_post_order_creates_order`，traceback 指向 `order_demo/routes.py:8` 的 `AttributeError`。样例工作区干净。 |

验收使用 uv 管理的 Python 3.12，`uv` 命令通过 `UV_NO_CACHE=1 UV_MANAGED_PYTHON=1` 运行。手动样例验收使用同一解释器。Docker 沙箱与 CI-Doctor 的诊断调用链仍待验证。

## §4.1 授权快照及后续 · 待实现

- 授权范围、测试目标、Commit SHA 文件读取、快照清单与快照 ID 待实现。
- 容器 runner、诊断入口执行 pytest、证据和报告、模型调查、复测和日志导入、API、Worker、评测及 GitHub Actions 工作流均待实现。

## 下一开发子阶段

获得维护者确认后，按 [实施指南 §4.1](docs/IMPLEMENTATION_GUIDE.md#41-做最小样例和授权快照) 实现基于已提交版本的授权快照。以本阶段生成的样例提交为输入，验证授权文件读取、越界与敏感文件排除、快照清单与 ID，以及样例原工作树变化后的快照一致性。
