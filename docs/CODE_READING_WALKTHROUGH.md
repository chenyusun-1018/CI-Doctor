# CI Doctor 代码陪读：第一次项目注册

这份文档带你完整读一遍目前已经实现的功能。建议边读边在编辑器中打开对应文件。主线只追踪下面这条命令。

```bash
uv run --locked ci-doctor project add /path/to/a/git-repo --name sample-repo --profile demo
```

读完后，你应该能独立回答四件事。

1. `ci-doctor` 命令为什么会进入 `add_project()`。
2. `path`、`name` 和 `profile` 各在哪里校验。
3. 注册记录怎样写入 JSON，重复注册怎样处理。
4. 测试怎样证明一次成功注册和几种失败注册。

目前代码实现了项目注册。`diagnose` 和 `report` 是命令入口，真实 pytest 执行和报告存储还没有接入。其他很多 Python 文件只有第一行职责注释，阅读这一轮时可以先跳过。

## 0. 先打开哪些文件

按下面的顺序读。每读完一个文件，先回答该节的“停下来想一想”，再看紧随其后的解释。

| 顺序 | 文件 | 本次关注点 |
|---|---|---|
| 1 | [pyproject.toml](../pyproject.toml) | 命令入口和依赖 |
| 2 | [cli.py](../src/ci_doctor/entrypoints/cli.py) | 命令参数与调用顺序 |
| 3 | [contracts.py](../src/ci_doctor/domain/contracts.py) | 项目名规则与 `Project` 记录 |
| 4 | [config.py](../src/ci_doctor/config.py) 和 [demo.toml](../configs/demo.toml) | `demo` 配置怎样被找到 |
| 5 | [policy.py](../src/ci_doctor/security/policy.py) | 为什么要求 Git 仓库根目录 |
| 6 | [local_store.py](../src/ci_doctor/persistence/local_store.py) | JSON 怎样保存和读取 |
| 7 | [test_cli.py](../tests/unit/test_cli.py) | 用真实调用验证上述行为 |

你可以把下面这张图放在旁边，读到某个函数时找到它所在的位置。

```mermaid
flowchart TD
    A[ci-doctor project add] --> B[cli.py 的 add_project]
    B --> C[contracts.py 校验项目名]
    B --> D[config.py 读取 demo.toml]
    B --> E[policy.py 验证 Git 根目录]
    C --> F[Project 模型]
    D --> F
    E --> F
    F --> G[local_store.py 的 register]
    G --> H[.ci-doctor/projects/sample-repo.json]
```

## 1. 从命令找到 Python 函数

先看 `pyproject.toml` 的 `[project.scripts]`。

```toml
[project.scripts]
ci-doctor = "ci_doctor.entrypoints.cli:app"
```

左边的 `ci-doctor` 是终端里的命令名。右边表示加载 `src/ci_doctor/entrypoints/cli.py` 中的 `app`。`[tool.hatch.build.targets.wheel]` 把 `src/ci_doctor` 作为要安装的包。`uv sync` 安装项目后，虚拟环境里就有可调用的 `ci-doctor` 命令。

同一文件里还可以看到 Python 最低版本为 3.12，运行依赖是 Pydantic 和 Typer，开发依赖是 pytest 和 Ruff。`.python-version` 写着 `3.12`，`uv.lock` 固定了本次解析到的具体依赖版本。`uv.lock` 是工具生成的内容，理解它的用途即可。

接着看 `cli.py` 第 13–15 行。`app` 是顶层 Typer 应用，`project_app` 是它的子命令组。`app.add_typer(project_app, name="project")` 把 `project` 挂到顶层应用。第 23 行的 `@project_app.command("add")` 再把 `add_project()` 挂到 `project` 下。

命令路径因此是：

```text
ci-doctor → app → project_app → add_project()
```

**停下来想一想**：如果要看项目注册命令的帮助，为什么输入 `ci-doctor project add --help`？

`project` 来自 `add_typer(..., name="project")`，`add` 来自装饰器 `@project_app.command("add")`。Typer 从 `add_project()` 的函数签名生成其参数和帮助文字。

## 2. 读 `add_project()` 的参数和执行顺序

打开 `cli.py` 第 23–43 行，先只看函数签名。`path` 使用 `typer.Argument`，所以它是位置参数。`name` 和 `profile` 使用 `typer.Option`，所以命令中写成 `--name` 和 `--profile`。类型 `Annotated[...]` 把 Python 类型和 Typer 的 CLI 选项说明放在一起。

Typer 对 `path` 先执行基础检查。它要求路径存在，而且必须是目录。进入函数后，代码按照下列顺序执行。

1. `validate_project_name(name)` 检查名字的字符和长度。
2. `load_app_config().profiles` 读取执行配置，并确认 `profile` 存在。
3. `validate_project_root(path)` 确认路径是 Git 仓库根目录。
4. `Project(...)` 组装三个已校验的字段。
5. `project_store().register(project)` 保存 JSON。
6. 成功后在终端打印注册信息。

这些调用位于 `try` 中。若抛出 `OSError` 或 `ValueError`，CLI 会向错误输出打印信息，并用退出码 `2` 结束。成功时函数正常返回，退出码是 `0`。

**停下来想一想**：命令执行到第 35 行发现 `unknown` 不是有效 profile 时，后面的 Git 检查和 JSON 写入会发生吗？

不会。`ValueError` 会直接进入第 38–40 行的错误处理，终端看到 `Unknown execution profile`，运行以退出码 `2` 结束。

留意 `project_store()`，它读取 `CI_DOCTOR_DATA_DIR`。未设置时使用相对于当前工作目录的 `.ci-doctor`。项目配置文件的默认路径也相对于当前工作目录，所以运行示例时请先 `cd` 到仓库根目录。`.gitignore` 已忽略 `.ci-doctor/`。

## 3. 项目名为什么要先校验

打开 `contracts.py`，先读第 8–14 行。

```python
re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,62}", name)
```

`fullmatch` 要求整个字符串符合规则。首字符只能是小写英文字母或数字。后面最多 62 个字符，可以是小写英文字母、数字、`_` 或 `-`。因此总长度是 1–63。`sample-repo` 合法，`../escape`、`Sample` 和空字符串不合法。

再读第 17–25 行的 `Project`。它是 Pydantic 的 `BaseModel`，保存 `name`、`root_path`、`profile` 三个字段。`@field_validator("name")` 让创建 `Project` 和从 JSON 恢复 `Project` 时都再次应用名字规则。CLI 里的先行校验用于在读取配置和调用 Git 前及时返回清楚的错误，模型校验保护所有通过 `Project` 构造对象的入口。

**停下来想一想**：为什么文件名用项目名生成时，需要限制 `/` 和 `..`？

后面会把项目名拼成 `projects/<name>.json`。这种限制使名字保持为单个文件名，不会被当成目录路径。

## 4. `demo` 配置从哪里来

打开 `configs/demo.toml`。文件中的 `[profiles.demo]` 定义了一个名为 `demo` 的执行配置，包含镜像名、`network = "none"` 和 `allow_external_model = false`。

`config.py` 第 10–17 行用 Pydantic 表达配置结构。`ExecutionProfile` 描述单个 profile，`AppConfig.profiles` 是名字到 profile 的映射。`Literal["none"]` 限制目前接受的网络值。

`load_app_config()` 在第 20–28 行完成三步。

1. 读取环境变量 `CI_DOCTOR_CONFIG`。未设置时使用 `configs/demo.toml`。
2. 用标准库 `tomllib` 解析 TOML。
3. 用 `AppConfig.model_validate(...)` 校验解析结果。

找不到配置文件时，函数把 `FileNotFoundError` 转成带文件路径的 `ValueError`，由 CLI 统一显示。

**停下来想一想**：`--profile demo` 在当前阶段会启动 Docker 吗？

不会。注册阶段只检查配置名称是否存在，并在 `Project` 里保存字符串 `demo`。`image`、`network` 等值将由后续的 pytest 执行模块使用。

## 5. 路径怎样被确认是 Git 仓库根目录

打开 `policy.py` 的 `validate_project_root()`。

第 7 行的 `path.resolve(strict=True)` 把路径转成真实绝对路径。接下来代码用 `subprocess.run()` 执行：

```text
git -C <传入目录> rev-parse --show-toplevel
```

`git -C` 让 Git 在指定目录工作。`rev-parse --show-toplevel` 返回仓库的最顶层目录。程序把输出转回 `Path`，再与用户传入目录的真实路径比较。两者相同才注册。因此传入仓库内部的 `tests/` 目录会得到“请选择 Git 仓库根目录”的错误。

`subprocess.run()` 直接传参数列表，并设置 5 秒超时。Git 失败、缺少 Git 程序和检查超时都有各自的错误信息。这里没有提交、修改目标仓库或运行它的测试。

**停下来想一想**：一个目录位于 Git 仓库内部，为什么仍可能被拒绝？

Git 会返回它所属仓库的根目录；当这个根目录与传入目录不同，函数就拒绝注册。这样 `Project.root_path` 始终指向统一的仓库边界。

## 6. `Project` 怎样落到磁盘

打开 `local_store.py`。先看构造函数第 10–12 行。传入数据目录后，`self.directory` 指向其下的 `projects` 目录。默认数据目录来自 `cli.py` 的 `.ci-doctor`，因此实际路径是 `.ci-doctor/projects/`。

接着读 `register()` 第 26–36 行。它的运行顺序如下。

1. 把项目名拼成 `<name>.json`，先经过 `validate_project_name()`。
2. 创建 `projects` 目录。
3. 在同一个目录里建立临时目录，写入 `Project.model_dump_json(indent=2)` 的结果。
4. 用 `path.hardlink_to(draft)` 创建最终文件名。若最终文件名已经存在，文件系统会报 `FileExistsError`。
5. 名字已存在时，用 `get()` 读取原记录。内容完全一样则认为是重复注册，内容不同则返回“项目名已被使用”。
6. 退出 `TemporaryDirectory` 后，临时文件被清理。最终 JSON 文件保留。

这里使用硬链接，让“检查名字还空着”与“创建最终文件”成为一次文件系统操作。同名请求同时到达时，只有一个请求能先创建最终文件，另一个读取并比较已有记录。最终 JSON 是写完临时文件之后才出现的。

再回头看 `get()` 第 14–24 行。它先从 `<name>.json` 读文本，再调用 `Project.model_validate_json(...)` 恢复对象。文件不存在时返回“项目未注册”，数据结构损坏时返回“注册记录无效”，记录内部名字与文件名不一致时也会报错。

**停下来想一想**：先注册目录 A，再用同一个 `--name` 注册目录 B，磁盘上会留下什么？

目录 A 的 JSON 仍在。第二次 `hardlink_to()` 会遇到已有文件，`get()` 发现内容不同，CLI 返回退出码 `2`。

### 实际看到的 JSON

项目名为 `sample-repo`，仓库根路径为 `/path/to/a/git-repo` 时，保存的内容形状如下。

```json
{
  "name": "sample-repo",
  "root_path": "/path/to/a/git-repo",
  "profile": "demo"
}
```

`root_path` 会是本机真实的绝对路径。数据目录可通过 `CI_DOCTOR_DATA_DIR` 调整。

## 7. 用测试倒着核对整个流程

最后打开 `tests/unit/test_cli.py`。它通过 Typer 的 `CliRunner` 调用同一个 `app`，模拟终端输入。建议按下面的顺序读测试。

1. **先读 `test_registered_project_can_be_read_on_another_invocation`。** 它调用 `project add`，确认退出码为 `0`，从磁盘读 JSON，重复注册同一个项目，然后调用 `diagnose` 观察当前的占位行为。
2. **再读 `registry_dir` fixture。** `tmp_path` 为本次测试提供临时目录；`monkeypatch.setenv` 把配置和存储位置指向该目录。代码里已有你添加的行内注释，可借它们理解路径拼接和临时文件。
3. **接着读 `repository` fixture。** 它在临时目录执行 `git init`，让测试有一个真实的 Git 仓库根目录。
4. **读同名冲突测试。** `test_registration_does_not_replace_a_different_repository` 创建第二个 Git 仓库，验证同名注册失败、原 JSON 仍指向第一个仓库。
5. **读参数化拒绝测试和未知项目测试。** 它们分别覆盖子目录、非法名称、未知 profile，以及 `diagnose` 查找尚未注册的项目。

`@pytest.mark.parametrize` 会让一个测试函数带不同输入运行多次。因此文件里定义的测试函数数目少于 pytest 显示的测试用例数。

现在可以在仓库根目录运行一次，边看终端输出边对照测试。

```bash
uv run --locked pytest -q tests/unit/test_cli.py
uv run --locked ci-doctor --help
uv run --locked ci-doctor project add --help
```

### 自己动手走一遍注册

下面的练习会在系统临时目录创建一个空 Git 仓库和独立的数据目录。它不会把练习项目注册到你平时使用的 `.ci-doctor/` 中。

```bash
cd /Users/chenyusun/Documents/ChatGPT/CI
practice_dir="$(mktemp -d)"
git init -q "$practice_dir/target"
CI_DOCTOR_DATA_DIR="$practice_dir/state" uv run --locked ci-doctor project add "$practice_dir/target" --name reading-demo --profile demo
cat "$practice_dir/state/projects/reading-demo.json"
```

执行前先预测 `cat` 会显示哪些字段。执行后在 `cli.py` 的 `add_project()` 中，逐行指出每个字段在什么地方被校验、构造和保存。重新运行同一条注册命令时应成功。把项目名保持为 `reading-demo`，将路径换成另一个 Git 仓库时应得到同名冲突。

如果当前 shell 的 `uv` 选择了 Miniconda 的 Python，可以先运行 `uv python install 3.12`，再在当前终端设置 `export UV_MANAGED_PYTHON=1`。这个项目要求 Python 3.12。

## 8. 整条调用链回放

你输入注册命令后，代码实际依次执行以下动作。阅读完各文件后，可以不用看上文，试着自己复述一遍。

```text
pyproject.toml 定义 ci-doctor 入口
  → cli.py 创建 app 和 project add 子命令
  → Typer 解析 path、name、profile
  → contracts.py 校验项目名
  → config.py 加载 demo.toml 并检查 profile
  → policy.py 检查 Git 根目录
  → contracts.py 创建 Project
  → local_store.py 将 Project 保存成 JSON
  → cli.py 打印注册成功
```

当前 `diagnose` 第 55–57 行只校验是否恰好传入 `--tests` 或 `--log`，再读取已注册项目。随后它打印“pytest runner 尚未实现”的提示，并以退出码 `1` 结束。`report` 也以退出码 `1` 表示报告存储尚未接入。阅读这两个函数，可以看到下一阶段需要从哪里接入真正的诊断服务。

## 9. 读完后的自测

合上这份文档，尝试直接在代码中找到答案。

- 我在项目子目录执行 `project add`，哪一行发现它不是仓库根目录？
- 我传入 `--profile unknown`，程序会访问 Git 吗？
- 注册过 `reading-demo` 后，我从哪里读到它的路径？
- 两个进程同时用同一项目名注册，哪一步避免直接覆盖已有 JSON？
- `diagnose` 现在的退出码 `1` 与非法注册参数的退出码 `2` 分别从哪里来？

能指到具体函数并说出返回值或磁盘结果，就已经读懂了目前完成的第一条主线。
