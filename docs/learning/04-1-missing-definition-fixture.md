# 4.1 代码陪读 · 最小缺失定义样例

本次完成 [Implementation §4.1](../IMPLEMENTATION_GUIDE.md#41-做最小样例和授权快照) 的第一部分。目标是从固定模板生成一个独立 Git 仓库，让 pytest 真实触发一次可定位的失败。样例提交的 `HEAD` 提供后续授权快照的输入版本。

## 1. 按这个顺序读

| 顺序 | 新增或修改的文件 | 阅读目标 |
| --- | --- | --- |
| 1 | [`tests/test_orders.py`](../../benchmarks/fixtures/missing_definition/tests/test_orders.py#L6) | `test_post_order_creates_order()` 表达订单创建的预期结果 |
| 2 | [`order_demo/routes.py`](../../benchmarks/fixtures/missing_definition/order_demo/routes.py#L3) | `post_order(product_id)` 的实参和服务调用去向 |
| 3 | [`order_service.py`](../../benchmarks/fixtures/missing_definition/order_demo/order_service.py)、[`legacy_order_service.py`](../../benchmarks/fixtures/missing_definition/order_demo/legacy_order_service.py#L4)、[`__init__.py`](../../benchmarks/fixtures/missing_definition/order_demo/__init__.py) | 区分当前服务、同名函数所在的旧服务，以及声明包的入口文件 |
| 4 | [`scripts/materialize_case.py`](../../scripts/materialize_case.py#L22) | `materialize_case(case_name)` 如何复制文件、创建 Git 提交并返回仓库路径 |
| 5 | [`tests/integration/test_materialize_case.py`](../../tests/integration/test_materialize_case.py#L23) | 如何验证提交、真实故障和错误边界 |
| 6 | [`PROGRESS.md`](../../PROGRESS.md) | 核对已验收范围和下一阶段 |

## 2. 从断言追到真正的调用目标

`test_post_order_creates_order()` 给路由传入字符串 `SKU-123`，期望得到包含 `product_id` 和 `status` 的字典。实际运行时，Python 必须先求出断言左侧 `post_order(...)` 的结果。看路由里的两处代码。 [样例断言](../../benchmarks/fixtures/missing_definition/tests/test_orders.py#L6) · [路由实现](../../benchmarks/fixtures/missing_definition/order_demo/routes.py#L3)

```python
from order_demo import order_service


def post_order(product_id: str) -> dict[str, str]:
    """调用订单服务，返回包含商品标识和订单状态的结果。"""
    return order_service.create_order(product_id)
```

1. `from order_demo import order_service` 把当前服务模块绑定到 `order_service`。模块文件存在，因此导入和 pytest 收集成功。
2. 测试开始执行后，`order_service.create_order` 会在这个模块对象上查找属性。当前服务模块缺少它，Python 在调用发生前抛出 `AttributeError`。
3. `legacy_order_service.create_order(product_id)` 能返回预期形状的字典，但它属于另一个模块对象。搜索 `create_order` 找到旧版定义后，还要回到路由的导入语句核对文件归属。 [旧版定义](../../benchmarks/fixtures/missing_definition/order_demo/legacy_order_service.py#L4)

用普通函数模拟路由，可以保留“测试 → 路由 → 实际服务”的诊断路径，只需要 Python 和 pytest。使用真实 FastAPI 路由可以检验请求分发和序列化，但会引入服务框架依赖。这里要观测的是模块属性查找失败。

## 3. 为什么先生成独立仓库

`main()` 用 `argparse` 把输入限制为已登记的样例名。`materialize_case(case_name: str) -> Path` 接收一个名称，返回新仓库的绝对路径。CLI 成功时只在 stdout 输出路径，便于 shell 捕获。未知名称、文件错误和 Git 错误等会产生非零退出码，诊断信息写到 stderr。 [命令入口](../../scripts/materialize_case.py#L82)

生成过程可以拆成四步。 [生成实现](../../scripts/materialize_case.py#L22)

1. 从 `__file__` 定位模板。这个值指向脚本文件，所以从其他目录调用脚本也能找到模板。`tempfile.mkdtemp()` 为每次运行分配新目录，允许多次生成互相独立的样例。
2. 遍历 `CASE_FILES`，逐个校验并复制已登记的常规文件。`Path.resolve(strict=True)` 会解析链接并要求源路径存在。解析结果改变时拒绝复制，防止模板链接指向其他文件。整目录复制更省登记工作，但容易带入缓存或其他未登记文件。
3. 在新目录依次执行 `git init`、`git add` 和 `git commit`。每个命令用独立参数传给 `subprocess.run()`，`cwd` 指定子进程的工作目录，含空格的路径也无需手工拼接 shell 字符串。脚本清除继承的 `GIT_*` 变量并隔离全局及系统配置，避免外层工作区、索引或用户身份影响样例。提交用本条命令的 `git -c user.name=… -c user.email=…` 设置身份，无需改动开发机的身份配置。
4. `check=True` 使 Git 非零退出时抛出异常，`timeout=10` 限制单条命令耗时。失败时尝试清理本次创建的目录，然后保留原始异常供 CLI 报告。成功时目录留下供调用者运行 pytest。

## 4. 完整调用链

```mermaid
flowchart TD
    A[materialize_case.py missing_definition] --> B[校验样例名并复制登记的文件]
    B --> C[初始化独立 Git 仓库并提交]
    C --> D[返回样例仓库路径]
    D --> E[在样例目录显式运行 pytest]
    E --> F[test_post_order_creates_order]
    F --> G[post_order]
    G --> H[当前服务模块查找 create_order]
    H --> I[AttributeError 与失败 nodeid]
```

## 5. 测试如何证明当前行为

| 测试 | 验证内容 |
| --- | --- |
| [`test_materialized_case_has_a_commit_and_reproduces_failure`](../../tests/integration/test_materialize_case.py#L23) | 在带空格的临时路径下调用脚本，核对外部 `GIT_DIR` 未被使用、`HEAD` 文件清单、命令级作者和远程配置。随后检查 pytest 返回码、nodeid、文件位置、异常和样例工作区状态。 |
| [`test_rejects_unregistered_case`](../../tests/integration/test_materialize_case.py#L82) | 参数化检查未知名称与 `../` 路径片段都被拒绝，且未生成目录。 |
| [`test_cleans_up_if_git_is_unavailable`](../../tests/integration/test_materialize_case.py#L90) | 用测试专用 `PATH` 模拟缺少 Git，检查错误状态和半成品清理。 |
| [`test_rejects_a_template_symlink`](../../tests/integration/test_materialize_case.py#L104) | 用独立模板放置指向模板外文件的链接，检查拒绝与清理。 |

项目的 `pyproject.toml` 将常规 pytest 收集范围设为 `tests/`。集成测试通过另一个 pytest 进程显式运行复制后的样例，并将其预期失败作为断言输入。 [pytest 配置](../../pyproject.toml#L29)

## 6. 自己验证一遍

在 CI-Doctor 仓库根目录执行。项目的 `.venv` 应已按 §3 同步。

```bash
uv run --locked pytest -q
project_root="$PWD"
sample_repo="$(uv run --locked python scripts/materialize_case.py missing_definition)"
git -C "$sample_repo" rev-parse HEAD
(cd "$sample_repo" && PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 "$project_root/.venv/bin/python" \
  -B -m pytest -q -p no:cacheprovider tests/test_orders.py)
```

第一条命令预期报告 `14 passed`。`git rev-parse HEAD` 应打印样例提交的完整 SHA。最后一条命令预期退出码 `1`，摘要包含 `FAILED tests/test_orders.py::test_post_order_creates_order` 和 `1 failed`。traceback 应指向 `order_demo/routes.py:8`，异常为 `AttributeError: module 'order_demo.order_service' has no attribute 'create_order'`。`-B` 和 `-p no:cacheprovider` 分别关闭字节码与 pytest 缓存写入，可用 `git -C "$sample_repo" status --short` 检查工作区仍为空。

## 7. 自测与面试

先合上文档试着回答。

1. 为什么样例能完成 pytest 收集，却在执行测试时失败？
2. 如果只搜索 `create_order`，会看到哪个定义？再看哪行代码能确认实际导入的模块？
3. `materialize_case()` 读取哪些文件，成功时返回什么，失败时会清理哪里？
4. 为什么脚本从其他目录启动也能找到模板？
5. 外层 `GIT_DIR` 如果被原样传给子进程，可能影响哪一部分？
6. 为什么集成测试同时断言退出码、nodeid 和 traceback？
7. 样例提交的 SHA 记录了什么？下一阶段还需要做什么才能得到授权快照？

| 面试问题 | 回答思路 |
| --- | --- |
| 如何设计可重复的故障样例？ | 从最小业务契约出发，固定模板文件和调用链，每次构建独立仓库，再校验真实运行的失败位置和异常。 |
| Python 的 `AttributeError` 和 `ImportError` 怎样区分？ | 先判断模块导入是否完成，再看对哪个对象查找了什么属性。结合 traceback 中的执行位置说明当前样例。 |
| 怎样安全地用 Python 调用 Git？ | 说明参数列表、`cwd`、隔离 Git 配置和环境、单次超时、错误传播及失败清理的作用。 |

重点掌握路由的导入与属性查找、模板到 Git 提交的边界、以及为何测试必须核对具体失败证据。`argparse` 帮助页格式、临时目录名的随机后缀和 Git 提交文案了解用途即可。
