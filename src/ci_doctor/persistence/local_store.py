# V0，原子保存报告与事件
from pathlib import Path
from tempfile import TemporaryDirectory

from pydantic import ValidationError

from ci_doctor.domain.contracts import Project, validate_project_name


class LocalProjectStore:
    def __init__(self, data_dir: Path) -> None:
        self.directory = data_dir / "projects"

    def get(self, name: str) -> Project:
        path = self.directory / f"{validate_project_name(name)}.json"
        try:
            project = Project.model_validate_json(path.read_text(encoding="utf-8"))
        except FileNotFoundError as exc:
            raise ValueError(f"Project is not registered: {name}") from exc
        except ValidationError as exc:
            raise ValueError(f"Invalid registered project record: {path}") from exc
        if project.name != name:
            raise ValueError(f"Project record does not match its name: {path}")
        return project

    def register(self, project: Project) -> None:
        path = self.directory / f"{validate_project_name(project.name)}.json"
        self.directory.mkdir(parents=True, exist_ok=True)
        with (
            TemporaryDirectory(prefix=".registration-", dir=self.directory) as temp_dir
        ):  # 这边先创建临时文件再进行hardlink，with结束后就会删除临时文件，为了确保文件能安全的完整的写入磁盘
            draft = Path(temp_dir) / path.name
            draft.write_text(project.model_dump_json(indent=2) + "\n", encoding="utf-8")
            try:
                path.hardlink_to(draft)
            except FileExistsError as exc:
                if self.get(project.name) != project:
                    raise ValueError(f"Project name is already in use: {project.name}") from exc
