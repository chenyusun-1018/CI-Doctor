# V0，project / diagnose / report
import os
from pathlib import Path
from typing import Annotated

import typer

from ci_doctor.config import load_app_config
from ci_doctor.domain.contracts import Project, validate_project_name
from ci_doctor.persistence.local_store import LocalProjectStore
from ci_doctor.security.policy import validate_project_root

app = typer.Typer(help="Investigate pytest failures with traceable evidence.", no_args_is_help=True)
project_app = typer.Typer(help="Manage local projects.", no_args_is_help=True)
app.add_typer(project_app, name="project")


def project_store() -> LocalProjectStore:
    data_dir = Path(os.environ.get("CI_DOCTOR_DATA_DIR", ".ci-doctor")).expanduser()
    return LocalProjectStore(data_dir)


@project_app.command("add")
def add_project(
    path: Annotated[
        Path, typer.Argument(exists=True, file_okay=False, help="Git repository root.")
    ],
    name: Annotated[str, typer.Option(help="Local project name.")],
    profile: Annotated[str, typer.Option(help="Configured execution profile.")],
) -> None:
    """Register a local repository for diagnosis."""
    try:
        validate_project_name(name)
        if profile not in load_app_config().profiles:
            raise ValueError(f"Unknown execution profile: {profile}")
        project = Project(name=name, root_path=validate_project_root(path), profile=profile)
        project_store().register(project)
    except (OSError, ValueError) as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(2) from exc
    typer.echo(
        f"Registered project {project.name} at {project.root_path} (profile {project.profile})"
    )


@app.command()
def diagnose(
    project: Annotated[str, typer.Option(help="Registered project name.")],
    tests: Annotated[str | None, typer.Option(help="Authorized pytest path or nodeid.")] = None,
    log: Annotated[Path | None, typer.Option(help="Existing failure log.")] = None,
    revision: Annotated[str | None, typer.Option(help="Git commit or snapshot reference.")] = None,
) -> None:
    """Validate a diagnosis request. Execution will be available with the pytest runner."""
    try:
        if (tests is None) == (log is None):
            raise ValueError("Specify exactly one of --tests or --log.")
        project_store().get(project)
    except (OSError, ValueError) as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(2) from exc
    typer.echo(
        "Diagnosis execution will be available after the pytest runner is implemented.", err=True
    )
    raise typer.Exit(1)


@app.command()
def report(diagnosis_id: Annotated[str, typer.Argument(help="Diagnosis ID.")]) -> None:
    """Show a saved diagnosis report once report storage is implemented."""
    typer.echo(
        f"Report storage is still pending. No report was loaded for {diagnosis_id}.", err=True
    )
    raise typer.Exit(1)
