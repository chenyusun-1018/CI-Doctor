# V0，快照、执行、证据和报告模型 这个是对cli里输入的数据检验 先行校验
import re
from pathlib import Path

from pydantic import BaseModel, field_validator


def validate_project_name(name: str) -> str:
    if re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,62}", name) is None:
        raise ValueError(
            "Invalid project name. Use 1–63 lowercase letters, digits, hyphens or underscores "
            "and start with a letter or digit."
        )
    return name


class Project(BaseModel):
    name: str
    root_path: Path
    profile: str

    # 这是 Pydantic 提供的字段校验装饰器。专门用来限制名字里含有/ and ..防止名字被当作目录路径
    @field_validator("name")
    @classmethod
    def check_name(cls, name: str) -> str:
        return validate_project_name(name)
