# CI Doctor 开发实施指南

适用需求为 [CI Doctor PRD v4.1](</Users/chenyusun/Downloads/CI_Doctor_PRD_v4_Fresh_Architecture.md>)。在当前已经初始化的 `CI-Doctor` 仓库开发。本文是实施指南，命令按所属阶段执行，尚未实现的 CLI 命令和文件都标在对应步骤中。

## 1. 从哪里开始

第一份可提交成果是一个同步 CLI。它把样例仓库固定为源码快照，在 Docker 里运行真实 pytest，读取失败位置，生成并保存可以重查的 JSON 报告。先用脚本化的模型替身贯通整个调用链，然后接入一个真实模型，验证它能自行提出问题、选择工具和引用证据。

先后做三个样例。

| 样例 | 起点 | 可以验收的结果 |
|---|---|---|
| 缺失定义 | 两个服务模块都涉及 `create_order`，路由实际导入的模块没有这个方法 | 真实 pytest 失败，报告引用 traceback、路由 Import 和真实目标模块 |
| 顺序污染 | 单独执行测试 B 能通过，同进程先执行 A 再执行 B 时失败 | Agent 分别发起两种复测，引用真实顺序，并通过 fixture 或状态写入位置解释污染来源 |
| 证据不足 | 导入旧日志，提供一个当前无法取得的快照版本 | 报告保存已知事实，输出 `unconfirmed`，请求匹配的 Commit SHA 或测试产物 |

工程顺序为 **CLI 骨架 → 快照和 pytest → 证据与报告 → 模型循环 → 复测和日志导入 → FastAPI 与 Worker → 评测和发布**。PRD 的两种入口、API、多轮会话和安全验收都属于完整 V1。

## 2. 工程目录与依赖

### 2.1 目录

阶段标记表示首次需要相应文件的时间。每次提交只建立当前步骤用到的模块。

```text
CI/
├── pyproject.toml                       # 包、CLI 入口、pytest 和 Ruff 配置
├── uv.lock                              # 主程序与测试工具依赖锁
├── .python-version                      # CI Doctor 开发解释器
├── .gitignore
├── configs/demo.toml                    # V0，开发样例的预算和执行配置
├── README.md                            # 用法、支持环境和 demo
├── docs/
│   └── IMPLEMENTATION_GUIDE.md
├── docker/
│   ├── runner.Dockerfile                # V0，预装测试运行器与样例依赖
│   ├── sandbox-requirements.txt          # V0，由 runner 依赖组导出
│   └── pytest_entry.py                  # V0，镜像内入口与 pytest 事件插件
├── src/ci_doctor/
│   ├── __init__.py
│   ├── config.py                        # V0，项目配置、预算和执行配置
│   ├── entrypoints/
│   │   ├── cli.py                       # V0，project / diagnose / report
│   │   └── api.py                       # V1，FastAPI 工厂和路由
│   ├── domain/
│   │   ├── contracts.py                 # V0，快照、执行、证据和报告模型
│   │   └── enums.py                     # V0，测试、调查、结论状态
│   ├── application/
│   │   └── diagnosis_service.py         # V0，提交、执行、读取，V1 增加续接与取消
│   ├── investigation/
│   │   ├── orchestrator.py              # V0，结构化动作循环和停止条件
│   │   └── report_builder.py            # V0，校验证据引用并生成报告
│   ├── llm/
│   │   ├── gateway.py                   # V0，模型输入、动作返回和错误类型
│   │   └── provider.py                  # V0，首个实际模型适配器
│   ├── sandbox/
│   │   ├── snapshot.py                  # V0，构建并读取冻结清单
│   │   └── runner.py                    # V0，创建、观察、停止和清理容器
│   ├── security/
│   │   ├── policy.py                    # V0，项目、快照和工具授权
│   │   └── redaction.py                 # V0，脱敏和输出裁剪
│   ├── tools/
│   │   ├── files.py                     # V0，列目录、读文件、查文本
│   │   ├── failure_log.py               # V0，结构化 pytest 结果和导入日志
│   │   ├── pytest_execution.py          # V0，初次运行和受控复测参数
│   │   └── project_evidence.py          # V1，Diff、环境和运行日志；按需拆分
│   ├── persistence/
│   │   ├── local_store.py               # V0，原子保存报告与事件
│   │   └── postgres_store.py            # V1，任务、会话、事件和报告仓储
│   ├── workers/
│   │   └── diagnosis_worker.py          # V1，任务领取、租约和取消
│   └── evaluation/
│       ├── runner.py                    # V1，固定案例与对照开关
│       └── grading.py                   # V1，独立真值、证据评分和汇总
├── scripts/
│   └── materialize_case.py              # V0，从模板生成独立样例 Git 仓库
├── benchmarks/
│   ├── cases.yaml                       # 样例入口、测试目标、环境引用
│   └── fixtures/                        # 三个 V0 样例模板，后续扩到 V1 套件
├── tests/
│   ├── unit/                            # 确定性规则、状态、报告和工具校验
│   ├── integration/                     # 真实 runner、项目快照、数据库与 API
│   └── e2e/                             # 按用户入口执行的三个 demo 与安全用例
├── migrations/                          # V1，Alembic
├── alembic.ini                          # V1，迁移配置
└── .github/workflows/ci.yml              # V0，项目自身的测试 CI
```

评测真值保存在工具范围之外。可由评测进程通过独立目录加载，或在评测环境中从私有产物注入。目标项目的挂载仅包含发布给该案例的快照。生成的工作树、快照、报告、数据库、模型凭据和本地配置均放入忽略目录或工作区外的专用数据目录。

### 2.2 技术选择

| 阶段 | 实现建议 | 用途 |
|---|---|---|
| V0 | Python 3.12、uv、Typer、Pydantic、pytest、Ruff | 包管理、CLI、输入和报告类型、测试与检查 |
| V0 | Docker、标准库 `subprocess` 与 JSON | 真实 pytest 沙箱、运行记录和报告 |
| V0 | 一个可配置的模型适配器 | 发出结构化动作，服务统一做授权和校验 |
| V1 | FastAPI、Uvicorn、PostgreSQL、SQLAlchemy、Alembic | 本地 API、持久化任务和数据库迁移 |

主程序使用的 Python 与沙箱测试项目的 Python 分别选定。第一批样例统一 3.12。V1 项目通过执行配置选择准备好的镜像及依赖版本。以镜像 ID 和锁文件哈希记录环境，方便复现。

使用标准库 `tomllib` 加载 `configs/demo.toml`，再由 Pydantic 校验配置。建议先支持以下字段。实际执行前把镜像标签解析成已存在的镜像 ID。

```toml
[profiles.demo]
image = "ci-doctor-runner:demo"
network = "none"
allow_external_model = false

[investigation]
timeout_seconds = 600
pytest_timeout_seconds = 120
max_reruns = 3
max_model_calls = 12
max_tool_calls = 30
```

## 3. 第一步 · 初始化项目与 CLI

当前仓库已有 Git。已确认本机能找到 uv、Python 3.12 和 Docker CLI。开始时先检查 Docker 服务可用性。

```bash
cd /Users/chenyusun/Documents/ChatGPT/CI
git status --short --branch
uv --version
uv --no-cache python list --only-installed
docker info --format '{{.ServerVersion}}'
```

当前仓库已有包配置、CLI 入口和锁文件。在仓库根目录同步依赖。使用 uv 管理的 Python 3.12，避免从当前 shell 选中 Miniconda 的解释器。本机核对样例时，Miniconda 的 Python 在加载 pytest 默认捕获所用的 `readline` 时异常退出。新开开发终端时可重新设置 `UV_MANAGED_PYTHON=1`。`uv.lock` 随项目提交。[uv 管理 Python](https://docs.astral.sh/uv/guides/install-python/) · [uv 锁定与同步](https://docs.astral.sh/uv/concepts/projects/sync/)

```bash
uv python install 3.12
export UV_MANAGED_PYTHON=1
uv sync --locked
```

1. `pyproject.toml` 定义 `ci-doctor = "ci_doctor.entrypoints.cli:app"`。`entrypoints/cli.py` 声明 Typer 应用和 `project` 子命令。
2. `project add <path> --name <name> --profile <profile>` 校验真实目录、Git 根目录和项目名，保存本地授权记录。`diagnose` 与 `report` 提供帮助页，实际执行与报告读写在后续步骤实现。
3. `.gitignore` 覆盖 `.venv/`、`.ci-doctor/`、`.env`、Python 缓存、测试缓存和编译产物。开发机的默认数据目录为 `.ci-doctor/`。令牌通过模型或 API 进程的环境配置注入。
4. `tests/unit/test_cli.py` 用 Typer 的测试调用检查帮助页、未知项目以及项目注册。

这一提交的验收命令如下。

```bash
uv run --locked ci-doctor --help
uv run --locked ci-doctor project --help
uv run --locked ruff check .
uv run --locked pytest -q
```

## 4. 第二步 · 先跑真实 pytest

### 4.1 做最小样例和授权快照

在 `benchmarks/fixtures/missing_definition/` 中准备测试、路由和两份容易混淆的服务模块。先用普通 Python 函数模拟路由调用，首批样例无需依赖数据库或开启监听端口。`scripts/materialize_case.py` 将模板复制到独立临时目录并建立本地样例提交。用命令级 Git 身份创建样例提交，方便本机和 CI 复用。

按以下顺序实现快照。

1. `Project` 保存经授权的真实 Git 根目录、测试范围、执行配置和模型数据策略。模型动作只能在已有项目授权内工作。
2. 先支持已提交版本。由服务将用户请求解析成明确 Commit SHA，枚举该提交的 Git 对象，用固定参数读取允许的文件。快照目录由 CI Doctor 创建，排除 `.git`、秘密文件、越界链接、设备节点和超出大小限制的文件。首版可拒绝符号链接与子模块，记录被跳过的原因。
3. 对文件排序并生成清单，包含规范相对路径、基准 SHA、内容哈希和必要的文件模式。以规范序列化后的清单哈希作为快照标识。所有证据位置和沙箱运行绑定这个标识。
4. V1 再做当前工作树快照。显式纳入获授权的未跟踪文件，排除忽略路径。检测采集前后文件变化，发现不一致则要求重试。冻结后工具只读快照目录。
5. 记录项目已授权的测试路径和执行配置。首次运行接受用户给出的获授权路径。模型复测通过服务生成的 `target_id` 选择，服务将它解析成可信的路径或 pytest nodeid。

快照测试至少包含合法读取、同名前缀目录越界、`../`、绝对路径、符号链接、敏感文件以及原工作树变化后快照内容保持一致。

### 4.2 建立预配置镜像

先将样例实际需要的 pytest 依赖加入独立 `runner` 组。镜像构建阶段可以从受控软件源安装，之后诊断容器默认断网。

```bash
mkdir -p docker
uv add --group runner pytest
uv export --locked --only-group runner --no-emit-project --format requirements-txt --output-file docker/sandbox-requirements.txt
```

`docker/runner.Dockerfile` 起点如下。先实现下一小节的 `pytest_entry.py`，再执行镜像构建。验证样例后，记录基础镜像 digest 和构建产物 ID，锁定可复现的配置。

```dockerfile
FROM python:3.12-slim
COPY docker/sandbox-requirements.txt /opt/runner/requirements.txt
RUN python -m pip install --no-cache-dir -r /opt/runner/requirements.txt
COPY docker/pytest_entry.py /opt/runner/pytest_entry.py
ENV PYTHONDONTWRITEBYTECODE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 HOME=/tmp PYTHONPATH=/snapshot
USER 10001:10001
WORKDIR /snapshot
ENTRYPOINT ["python", "/opt/runner/pytest_entry.py"]
```

```bash
docker build -f docker/runner.Dockerfile -t ci-doctor-runner:demo .
docker image inspect ci-doctor-runner:demo --format '{{.Id}}'
```

### 4.3 实现容器运行器与 pytest 事件

`sandbox/runner.py` 应固定构造 argv，使用 `shell=False`。为每次执行生成容器名、执行 ID 和容器记录。运行器的初始边界可以设为以下值，项目配置可收紧资源或调整合法的测试环境。

| 项目 | 建议起点 |
|---|---|
| 镜像 | 由执行配置选择已存在的镜像 ID，运行使用 `--pull=never` |
| 输入与输出 | 将服务生成的快照挂载到 `/snapshot`，只读。使用有大小限制的 `/tmp`，主机从受限的 stdout/stderr 收集输出 |
| 身份与权限 | 使用镜像中的非 root 用户，配合 `--read-only`、`--cap-drop=ALL` 和 `--security-opt=no-new-privileges` |
| 网络与环境 | 使用 `--network=none`，只传执行配置声明的非敏感变量。镜像和挂载均排除宿主凭据、运行时套接字和生产连接配置 |
| 资源 | 起点为 1 CPU、512 MiB 内存、128 PID、64 MiB 临时区，按 PRD 执行 120 秒单次时限和全局预算 |
| 清理 | 保留服务生成的容器标识，取消或超时后明确停止并删除对应容器。在 `finally` 验证清理，Worker 重启时按运行记录回收孤儿容器 |

Docker CLI 进程退出后应根据容器 ID 确认容器状态。并发排空 stdout/stderr，超过输出上限时标记截断或停止执行，防止无限输出占满内存。以宿主观察到的容器退出和时限为记录依据；容器产生的日志和结构化测试事件遵循不可信输入规则。先在已授权的本地样例上操作。[Docker 运行参数](https://docs.docker.com/reference/cli/docker/container/run/) · [只读挂载](https://docs.docker.com/engine/storage/bind-mounts/) · [无网络模式](https://docs.docker.com/engine/network/drivers/none/)

`docker/pytest_entry.py` 使用固定的 pytest 参数与白名单目标，调用 `pytest.main(args, plugins=[event_plugin])`。用 `--basetemp=/tmp/pytest` 和 `-p no:cacheprovider`，避免向只读快照写缓存。V0 使用受控的样例配置，显式加载 CI Doctor 的事件插件，记录项目配置是否改变了预期收集或执行计划。V1 如需支持写工作目录的项目，可在容器临时区从只读快照派生工作副本。

| pytest 事件 | 保存的内容 |
|---|---|
| `pytest_collectreport` | 收集失败文件、异常摘要及来源 |
| `pytest_collection_finish` | 实际选中 nodeid 顺序、目标数量 |
| `pytest_runtest_logstart` | 每个 nodeid 实际开始的次序 |
| `pytest_runtest_logreport` | nodeid、setup/call/teardown 阶段、通过/失败/跳过、耗时及必要的异常片段 |
| `pytest_sessionfinish` | 终止状态和测试计数 |

把事件编码为逐行 JSON，采用固定的事件类型和大小限制。宿主端严格解析、校验证据归属，对事件和原始日志脱敏后再保存。没有事件或相互矛盾时保留失败产物并报告采集缺口。综合 runner 状态、收集事件和测试计数来区分故障；退出码是其中一项输入。[pytest Hook 参考](https://docs.pytest.org/en/stable/reference/reference.html#hooks) · [pytest 退出码](https://docs.pytest.org/en/stable/reference/exit-codes.html)

本步完成后，从 CLI 对样例运行测试，能够输出失败 nodeid、阶段、traceback、快照 ID 和执行 ID。分别验证缺失定义、零收集、测试导入报错、全部跳过和超时。再次执行同一快照应产生新的执行 ID，原仓库的文件状态保持一致。

## 5. 第三步 · 接通证据、报告和本地存储

### 5.1 先定义服务接口

CLI 调用同一个 `DiagnosisService`。V0 同步提交和运行，V1 只改变任务调度和存储实现。

| 接口 | 责任 |
|---|---|
| `submit(request) → diagnosis_id` | 校验项目、来源、目标与版本，保存任务初始状态 |
| `execute(diagnosis_id) → report` | 创建执行或调查运行，在快照上收集证据、运行调查并最终保存报告 |
| `get_report(diagnosis_id) → report` | 校验项目范围、读取最新可见报告 |
| `continue_investigation(diagnosis_id, message) → run_id` | V1，追加会话及调查运行，恢复旧快照或要求选择新快照 |

请求使用按 `source_mode` 区分的两种 Pydantic 模型。主动运行接受已授权测试目标；导入日志接受日志内容或服务创建的日志引用，以及可选版本线索。拒绝两个入口同时填写，以及超出项目范围的请求。HTTP 版接收有大小上限的上传或文本。

### 5.2 实现四类核心记录

| 记录 | 最小字段 |
|---|---|
| `TestExecution` | 执行 ID、快照、环境、目标、状态、结果计数、实际顺序、日志引用 |
| `Evidence` | 证据 ID、类型、项目、快照/执行、相对路径和行号或日志偏移、脱敏片段、截断标记 |
| `Hypothesis` | 假设 ID、命题、支持和反证引用、待验证条件 |
| `DiagnosisReport` | 诊断与调查运行 ID、版本、三类状态、失败、根因或假设、证据、复测、建议与结束原因 |

实现 `list_files`、`read_file`、`search_code` 和 `get_failure_log`。V0 的代码搜索先做快照内的字面文本搜索，限制文件大小、匹配数与返回行数。每个工具先校验相对路径和项目范围，结果由程序分配证据 ID。模型提交报告时引用已有 ID。

报告构建器按 PRD 核验：

1. 每条引用属于当前项目、允许使用的快照和对应运行。路径和位置在采集时已验证。
2. `confirmed` 需要现象、预期和因果依据。存在可信替代解释时，还需指出排除它的证据。截断导致关键内容不可见时，要求补取或保留判断。
3. `unconfirmed` 保存缺少的证据和下一步检查。测试通过、部分通过、环境失败等分别按测试状态处理。复测结果独立于初次现象展示。
4. 程序检查引用与前提；评测检查引用内容是否真的支持因果说明。报告同时记录 `execution_status`、`test_outcome`、`conclusion_status` 和 `stop_reason`。

V0 可按诊断 ID 写 JSON，过程事件用逐行 JSON 保存。报告先写同目录临时文件，再原子替换，避免中断后读到半份报告。用相对路径或受控的产物 ID 做用户可见引用。格式化文本由同一份结构化报告渲染。

## 6. 第四步 · 做最小 Agent 循环并接入模型

### 6.1 动作契约

在 `llm/gateway.py` 定义 `decide(context) → Action`。用区分字段 `kind` 和强类型参数描述四个动作。

| 动作 | 参数 |
|---|---|
| `call_tool` | 工具名，及该工具对应的参数模型 |
| `update_hypothesis` | 假设 ID、状态、现有证据 ID 和待验证条件 |
| `request_input` | 缺项的类型和用户可读说明 |
| `finish` | 结论候选、因果说明、已存在证据 ID 和建议 |

一个读文件动作的形状如下。控制字段由服务注入，模型无需提供工作区、项目 ID、访问令牌或宿主路径。

```json
{
  "kind": "call_tool",
  "tool": "read_file",
  "arguments": {
    "path": "app/routes/orders.py",
    "start_line": 1,
    "end_line": 45
  }
}
```

### 6.2 调查循环

1. 服务解析失败目标，写入初始结果与快照证据。实际测试全通过时，直接保存适当的报告。
2. 拼接目标、已有证据摘要、候选假设、可用工具 Schema 和剩余预算。证据片段按工具返回内容明确标记来源。
3. 调用模型并按动作 Schema 校验。无效动作用简短校验信息反馈一次，仍无效时按模型错误或证据不足收尾。重试计入预算。
4. 执行前校验工具是否启用、范围是否授权、预算是否足够。工具产物落库并脱敏后，才把引用和摘要交还模型。
5. 收到 `finish` 时校验报告。缺必要证据时允许在剩余预算内补查，否则输出 `unconfirmed`。收到 `request_input` 时持久化进展并释放执行资源。
6. 检查取消信号、单步预算和全局截止时间，持久化最终状态。每个事件记录时间、动作类型、归属运行、证据引用和错误类别。

在 `tests/` 中使用 `ScriptedGateway` 顺序返回已知动作，用真实快照和 pytest 验证完整链路。至少覆盖误读同名路径、报告引用不存在的证据、工具拒绝、模型动作不合法和预算耗尽。脚本化路径通过后，再在 `provider.py` 接入一个实际供应商。将结构化输出转换成相同的 `Action`，区分超时、限流、模型拒绝和 Schema 错误。

实际模型调用前先检查项目模型数据策略。最初只对自己创建的样例开启外发，发送有大小限制的脱敏片段。模型凭据留在 CI Doctor 进程侧，测试容器与模型上下文均不可访问。每个样例至少留一份可人工核对的实际模型轨迹。

## 7. 第五步 · 做主动复测和日志导入

### 7.1 让复测能区分假设

用共同的快照、环境配置和独立沙箱状态做一次对照实验。复测参数包括 `mode`、`target_ids`、`hypothesis_id`、`comparison_execution_id` 和预期观测。检查比较的快照及环境，服务查表解码每个测试目标。

- `isolated_target` 只执行失败目标。在测试收集故障时可以重新收集对应文件。
- `ordered_targets` 在同一容器进程中执行至少两个已获授权的目标。服务将请求顺序传给受控 runner，记录实际开始顺序。实际顺序偏离、目标缺失或运行提前终止时，报告该对照未完成。
- 每次复测有独立的执行 ID，默认最多三次。初次运行和复测共享调查总时限。
- 用首次运行发现的目标以及其获授权的同范围候选构成复测目录。为顺序样例授权整个测试文件，确保 A 与 B 都可选。

顺序污染样例可用下面这两个测试起步。仓库中再添加一个经由 fixture 或服务模块负责状态清理的实现，让报告能定位真实写入或清理位置。

```python
# tests/test_cache.py
CACHE: list[str] = []


def test_seed_cache() -> None:
    CACHE.append("order-1")


def test_new_order_starts_empty() -> None:
    assert CACHE == []
```

预期轨迹为初次运行失败 → 单跑 B 通过 → A、B 同进程按顺序失败 → 读代码定位共享状态与清理缺口。验收时同时检查报告中的实际执行顺序和证据 ID。

### 7.2 接入已有日志

实现 `diagnose --project ... --log ... [--revision ...]`。允许有限大小的文本，保存脱敏摘要与来源；从 traceback 和 pytest 摘要提取候选目标。用户指定的版本、日志中观察到的版本和系统匹配到的版本分别记录。

- 匹配成功时，使用对应快照和允许的执行配置。
- 找不到相应快照时，产出 `unconfirmed` 与缺项。当前快照内容可显示为参考。
- 用户希望复查当前代码时，创建关联诊断，使两次运行有各自的快照和报告。

### 7.3 V0 验收方式

实现 `materialize_case.py <case> --output <dir>`、项目注册命令、两种诊断入口和 `report` 后，用以下命令在临时仓库验证第一条主链。下面的 CLI 选项是目标契约。

```bash
demo_dir="$(mktemp -d)"
uv run --locked python scripts/materialize_case.py missing_definition --output "$demo_dir/repo"
uv run --locked ci-doctor project add "$demo_dir/repo" --name missing-definition --profile demo
uv run --locked ci-doctor diagnose --project missing-definition --tests tests/test_orders.py
```

用刚才返回的诊断 ID 替换下面的示例值，再查询持久化报告。已有同名项目时使用新的 `--name`，保留不同样例运行的来源。

```bash
diagnosis_id='diag_replace_with_actual_id'
uv run --locked ci-doctor report "$diagnosis_id"
uv run --locked pytest -q tests/e2e
```

V0 交付物包括三个可重建的样例、可运行 CLI、三个可查询的报告和处置轨迹。自动化测试使用模型替身检验流程，真实模型运行用于验证主动取证与复测能力。

## 8. 第六步 · 完成 V1 服务化

### 8.1 把应用服务接到 FastAPI 与 Worker

1. 增加 FastAPI 工厂和本地配置。项目注册、上传、查询、会话和取消都验证调用方授权。服务默认绑定 `127.0.0.1`，以本机配置的访问令牌或等价机制验证调用方。
2. `POST /v1/diagnoses` 校验后在一个事务内创建诊断和排队任务，返回 HTTP 202 与诊断 ID。CLI 可继续调用应用服务或同一 API，报告结构一致。
3. 使用 SQLAlchemy 与 Alembic 落地项目、快照、诊断、作业、调查运行、证据、事件和报告。任务表保留状态、尝试 ID、租约截至时间、取消标记和执行时间。给状态与入队时间加索引。
4. Worker 在短事务中领取任务。并发领取用 `FOR UPDATE SKIP LOCKED`，在同一事务写入尝试 ID 与租约；测试和模型调用在事务外执行。报告提交和状态更新检查尝试 ID 与租约，避免旧 Worker 覆盖重跑结果。[PostgreSQL 锁定子句](https://www.postgresql.org/docs/current/sql-select.html#SQL-FOR-UPDATE-SHARE)
5. Worker 定期续租，在模型或工具边界检查取消信号，容器执行时也监听取消。租约失效后清理旧执行资源，标记中断，保留可复用证据供新运行使用。
6. `GET .../events` 按事件序号分页，`GET .../report` 返回报告及版本。`POST .../messages` 追加用户输入，需要取证时创建新运行。要更换快照时由应用服务建立关联诊断。
7. 持久化任务有独立 Worker。可以先在开发机开两个进程练习 API 与运行进程分离，再放入部署配置。[FastAPI 后台任务说明](https://fastapi.tiangolo.com/tutorial/background-tasks/)

验收需要覆盖两次尝试对同一任务的排他领取、排队与运行中的取消、Worker 中断后的任务可查、同一诊断多报告版本，以及未经授权时无法访问项目和证据。

V1 开始时安装服务和 PostgreSQL 驱动。实现 ORM 模型和 `create_app()` 后，用同一个 `CI_DOCTOR_DATABASE_URL` 配置 Alembic、API 与 Worker。首次建立迁移时生成 `migrations/`，审查迁移脚本后再升级本地开发库。

```bash
uv add fastapi uvicorn sqlalchemy alembic 'psycopg[binary]'
uv run --locked alembic init migrations
uv run --locked alembic revision --autogenerate -m 'create diagnosis tables'
uv run --locked alembic upgrade head
```

分别在两个终端启动 API 和 Worker。Worker 模块需要实现可通过 `python -m` 调用的入口。

```bash
uv run --locked uvicorn ci_doctor.entrypoints.api:create_app --factory --host 127.0.0.1 --port 8000
```

```bash
uv run --locked python -m ci_doctor.workers.diagnosis_worker
```

### 8.2 补齐 V1 动态证据

| 能力 | 首版实现与验收 |
|---|---|
| Git Diff | 从同一快照的基准与冻结内容生成文本差异，返回两端标识和截断状态 |
| 环境摘要 | 从 `test_execution_id` 查询锁定的镜像、Python、pytest、声明的服务和非敏感配置 |
| 运行日志 | 按已授权服务、执行 ID 或关联 ID 过滤。无法建立关联时标明归属未核验 |
| 测试库查询 | 可选能力。预先注册参数化查询模板，用独立只读账号查询授权测试库。复测可写库使用隔离服务和独立连接 |
| 数据策略 | 对路径、日志、报告、持久化事件和模型请求分别验证授权与脱敏效果，用模拟值做回归 |

对于需要本地测试服务的项目，在独立测试网络提供声明的服务和数据。验证服务不可连外网，取消时按运行 ID 清理资源。无测试库、缺依赖或无法获得关联日志时，产出明确的证据缺口。

## 9. 第七步 · 做评测、CI 和交付检查

1. 扩展到 PRD 的 10–15 个案例，保存固定版本、环境、测试命令、输入日志与独立真值。固定开发集和保留集，后者用于验证改动。
2. 统一评测入口，按同一输入和模型配置跑三组：仅日志、读授权证据但关闭复测、开放完整调查。记录模型配置、Prompt 版本、输入和环境标识、证据引用与每轮消耗。
3. 先程序化核对结果、位置和引用，再按案例规则判断因果证据是否充分。人工复核有歧义的判定。分别输出严格根因成功率、错误确认率、正确保留判断率、耗时和成本；同时保留每个指标的分子和分母。按 PRD 的建议目标跑一次，再冻结该套件的发布阈值。
4. 项目自身的 GitHub Actions 用锁文件运行 Ruff、单元测试与可重现集成测试。用具有 Docker 能力的任务执行容器测试；默认测试使用模型替身。真实模型评测单独运行，凭据只在已授权的评测环境注入。
5. 发布前对照端到端验收，确认三种 V0 样例、两个入口、报告续接与版本差异、空测试与超时、有凭据的模型调用以及安全隔离均已覆盖。

| 提交顺序 | 主要交付 | 进入下一步的条件 |
|---|---|---|
| 1 | 包、CLI、项目注册、初始测试 | 能执行 CLI 帮助与单元测试 |
| 2 | 冻结快照、Docker runner、pytest 事件 | 真实失败能定位，对应环境与快照可查 |
| 3 | 工具、证据、报告、本地存储 | 用执行 ID 和证据 ID 重查报告 |
| 4 | 动作循环、模型替身、真实模型适配 | 缺失定义样例能从实际日志查到真实模块 |
| 5 | 对照复测、日志导入 | 顺序污染与版本缺失两个 demo 通过 |
| 6 | FastAPI、Worker、迁移、会话、动态证据 | 取消、并发、会话恢复和环境差异通过集成测试 |
| 7 | 故障集、独立评分、CI | 三组评测有记录，V1 验收结果可复核 |
