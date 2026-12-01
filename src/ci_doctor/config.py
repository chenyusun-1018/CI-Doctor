# V0，项目配置、预算和执行配置
import os
import tomllib
from pathlib import Path
from typing import Literal

from pydantic import BaseModel


class ExecutionProfile(BaseModel):
    image: str
    network: Literal["none"] = "none"
    allow_external_model: bool = False


class AppConfig(BaseModel):
    profiles: dict[str, ExecutionProfile]


def load_app_config() -> AppConfig:
    path = Path(os.environ.get("CI_DOCTOR_CONFIG", "configs/demo.toml")).expanduser()
    try:
        with path.open("rb") as config_file:
            return AppConfig.model_validate(tomllib.load(config_file))
    except FileNotFoundError as exc:
        raise ValueError(
            f"Config file not found: {path}. Set CI_DOCTOR_CONFIG to its path."
        ) from exc
