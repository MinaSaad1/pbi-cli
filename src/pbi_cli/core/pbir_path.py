"""PBIR report folder resolution and path utilities."""

from __future__ import annotations

import json
from pathlib import Path

from pbi_cli.core.errors import ReportNotFoundError

# Maximum parent directories to walk up when auto-detecting
_MAX_WALK_UP = 5

_PBIX_HINT = (
    "pbi report commands edit the PBIR files of a Power BI project (.pbip); "
    "a .pbix file cannot be edited this way. In Power BI Desktop use "
    "File > Save as and pick 'Power BI project files (*.pbip)', then run the "
    "command inside the new project folder or pass --path to its .Report folder."
)

_LEGACY_HINT = (
    "uses the PBIR-Legacy format (a single report.json, no definition/ folder), "
    "which pbi-cli cannot edit. Open the .pbip in a current Power BI Desktop and "
    "save it: Desktop converts the report to PBIR and creates the definition/ folder. "
    "On older Desktop releases, enable the PBIR preview feature under "
    "File > Options and settings > Options > Preview features first."
)


def resolve_report_path(explicit_path: str | None = None) -> Path:
    """Resolve the PBIR definition folder path.

    Resolution order:
    1. Explicit ``--path`` provided by user (definition folder, ``.Report``
       folder, ``.pbip`` file, or a folder holding exactly one report).
    2. CWD is a ``.Report`` folder or inside one: use that report.
    3. Walk up from CWD looking for ``*.Report/definition/report.json``. When a
       folder holds several reports, the one a ``.pbip`` in that folder points
       to wins; otherwise the choice is ambiguous and an error lists them.
    4. Raise ``ReportNotFoundError`` with a hint for ``.pbix`` files and
       PBIR-Legacy reports.
    """
    if explicit_path is not None:
        return _resolve_explicit(Path(explicit_path))

    cwd = Path.cwd().resolve()

    found = _find_enclosing_report(cwd)
    if found is not None:
        return found

    found = _find_definition_walkup(cwd)
    if found is not None:
        return found

    raise ReportNotFoundError(_not_found_message(cwd))


def _is_report_folder(path: Path) -> bool:
    return path.name.lower().endswith(".report")


def _definition_of(report_folder: Path) -> Path | None:
    """Return the PBIR ``definition/`` folder of *report_folder*, if any."""
    defn = report_folder / "definition"
    if defn.is_dir() and (defn / "report.json").exists():
        return defn
    return None


def _is_legacy_report(report_folder: Path) -> bool:
    """True for a PBIR-Legacy report: report.json at the root, no definition/."""
    return (report_folder / "report.json").is_file() and _definition_of(report_folder) is None


def _safe_children(folder: Path) -> list[Path]:
    try:
        return sorted(folder.iterdir()) if folder.is_dir() else []
    except OSError:
        return []


def _resolve_explicit(path: Path) -> Path:
    """Normalise an explicit path to the definition folder."""
    path = path.resolve()

    if path.is_file():
        suffix = path.suffix.lower()
        if suffix == ".pbip":
            found = _report_from_pbip(path)
            if found is not None:
                return found
            raise ReportNotFoundError(
                f"No PBIR report found for '{path.name}'. Expected a "
                f"'{path.stem}.Report/definition/report.json' next to it."
            )
        if suffix == ".pbix":
            raise ReportNotFoundError(f"'{path.name}' is a .pbix file. {_PBIX_HINT}")

    # User pointed directly at the definition folder
    if path.name == "definition" and (path / "report.json").exists():
        return path

    # User pointed at the .Report folder
    defn = _definition_of(path)
    if defn is not None:
        return defn
    if _is_legacy_report(path):
        raise ReportNotFoundError(f"'{path.name}' {_LEGACY_HINT}")

    # User pointed at something that contains .Report children
    found = _pick_report_in(path)
    if found is not None:
        return found

    raise ReportNotFoundError(
        f"No PBIR definition found at '{path}'. "
        "Expected a folder containing definition/report.json."
    )


def _find_enclosing_report(start: Path) -> Path | None:
    """Return the definition folder when *start* is a .Report folder or inside one."""
    current = start
    for _ in range(_MAX_WALK_UP + 1):
        if _is_report_folder(current):
            defn = _definition_of(current)
            if defn is not None:
                return defn
            if _is_legacy_report(current):
                raise ReportNotFoundError(f"'{current.name}' {_LEGACY_HINT}")
        parent = current.parent
        if parent == current:
            break
        current = parent
    return None


def _find_definition_walkup(start: Path) -> Path | None:
    """Walk up from *start* looking for a .Report/definition/ folder."""
    current = start.resolve()
    for _ in range(_MAX_WALK_UP):
        found = _pick_report_in(current)
        if found is not None:
            return found
        parent = current.parent
        if parent == current:
            break
        current = parent
    return None


def _pick_report_in(folder: Path) -> Path | None:
    """Pick the single PBIR report held directly in *folder*.

    One candidate is returned as is. Several candidates are narrowed to the
    ones a ``.pbip`` file in *folder* points to; if that does not leave exactly
    one, a ``ReportNotFoundError`` lists the candidates instead of guessing.
    """
    children = _safe_children(folder)
    candidates: dict[Path, Path] = {}
    for child in children:
        if child.is_dir() and _is_report_folder(child):
            defn = _definition_of(child)
            if defn is not None:
                candidates[child.resolve()] = defn
    if not candidates:
        return None
    if len(candidates) == 1:
        return next(iter(candidates.values()))

    preferred: set[Path] = set()
    for child in children:
        if child.is_file() and child.suffix.lower() == ".pbip":
            preferred.update(_pbip_report_folders(child))
    matches = [defn for folder_path, defn in candidates.items() if folder_path in preferred]
    if len(matches) == 1:
        return matches[0]

    names = ", ".join(sorted(p.name for p in candidates))
    raise ReportNotFoundError(
        f"Found {len(candidates)} PBIR reports in '{folder}': {names}. "
        "Pass --path to the .Report folder you want, or run the command "
        "inside that .Report folder."
    )


def _pbip_report_folders(pbip: Path) -> list[Path]:
    """Return the .Report folders a .pbip file points to.

    Reads ``artifacts[].report.path`` and falls back to ``<stem>.Report``.
    """
    folders: list[Path] = []
    try:
        data = json.loads(pbip.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        data = None
    artifacts = data.get("artifacts") if isinstance(data, dict) else None
    if isinstance(artifacts, list):
        for artifact in artifacts:
            report = artifact.get("report") if isinstance(artifact, dict) else None
            rel = report.get("path") if isinstance(report, dict) else None
            if isinstance(rel, str) and rel:
                folders.append((pbip.parent / rel).resolve())
    if not folders:
        folders.append((pbip.parent / f"{pbip.stem}.Report").resolve())
    return folders


def _find_from_pbip(start: Path) -> Path | None:
    """Look for a .pbip file in *start* and derive its .Report folder."""
    if not start.is_dir():
        return None
    for item in _safe_children(start):
        if item.is_file() and item.suffix.lower() == ".pbip":
            found = _report_from_pbip(item)
            if found is not None:
                return found
    return None


def _report_from_pbip(pbip: Path) -> Path | None:
    for folder in _pbip_report_folders(pbip):
        defn = _definition_of(folder)
        if defn is not None:
            return defn
        if _is_legacy_report(folder):
            raise ReportNotFoundError(f"'{folder.name}' {_LEGACY_HINT}")
    return None


def _not_found_message(start: Path) -> str:
    """Build the most helpful 'not found' message for *start*."""
    current = start
    for _ in range(_MAX_WALK_UP):
        for child in _safe_children(current):
            if child.is_dir() and _is_report_folder(child) and _is_legacy_report(child):
                return f"'{child.name}' {_LEGACY_HINT}"
        parent = current.parent
        if parent == current:
            break
        current = parent

    pbix = [c.name for c in _safe_children(start) if c.suffix.lower() == ".pbix"]
    if pbix:
        return f"Found {', '.join(pbix)} but no Power BI project (.pbip). {_PBIX_HINT}"

    return (
        "No PBIR report found. Run this command inside a .pbip project "
        "or pass --path to the .Report folder. If you have a .pbix open, "
        "save it as a Power BI project (.pbip) first: File > Save as > "
        "'Power BI project files (*.pbip)'."
    )


def get_pages_dir(definition_path: Path) -> Path:
    """Return the pages directory, creating it if needed."""
    pages = definition_path / "pages"
    pages.mkdir(exist_ok=True)
    return pages


def get_page_dir(definition_path: Path, page_name: str) -> Path:
    """Return the directory for a specific page."""
    return definition_path / "pages" / page_name


def get_visuals_dir(definition_path: Path, page_name: str) -> Path:
    """Return the visuals directory for a specific page."""
    visuals = definition_path / "pages" / page_name / "visuals"
    visuals.mkdir(parents=True, exist_ok=True)
    return visuals


def get_visual_dir(definition_path: Path, page_name: str, visual_name: str) -> Path:
    """Return the directory for a specific visual."""
    return definition_path / "pages" / page_name / "visuals" / visual_name


def validate_report_structure(definition_path: Path) -> list[str]:
    """Check that the PBIR folder structure is valid.

    Returns a list of error messages (empty if valid).
    """
    errors: list[str] = []

    if not definition_path.is_dir():
        errors.append(f"Definition folder does not exist: {definition_path}")
        return errors

    report_json = definition_path / "report.json"
    if not report_json.exists():
        errors.append("Missing required file: report.json")

    version_json = definition_path / "version.json"
    if not version_json.exists():
        errors.append("Missing required file: version.json")

    pages_dir = definition_path / "pages"
    if pages_dir.is_dir():
        for page_dir in sorted(pages_dir.iterdir()):
            if not page_dir.is_dir():
                continue
            page_json = page_dir / "page.json"
            if not page_json.exists():
                errors.append(f"Page folder '{page_dir.name}' missing page.json")
            visuals_dir = page_dir / "visuals"
            if visuals_dir.is_dir():
                for visual_dir in sorted(visuals_dir.iterdir()):
                    if not visual_dir.is_dir():
                        continue
                    visual_json = visual_dir / "visual.json"
                    if not visual_json.exists():
                        errors.append(
                            f"Visual folder '{page_dir.name}/visuals/{visual_dir.name}' "
                            "missing visual.json"
                        )

    return errors
