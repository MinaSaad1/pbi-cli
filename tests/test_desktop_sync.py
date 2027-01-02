"""Tests for pbi_cli.utils.desktop_sync process discovery."""

from __future__ import annotations

import json
import os
import subprocess
import time
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

from pbi_cli.utils.desktop_sync import (
    _accept_save_dialog,
    _get_process_info,
    _hint_matches,
    _hint_tokens,
    _restore_snapshots,
    _select_desktop_window,
    _snapshot_recent_changes,
    _title_file_stem,
    sync_desktop,
)

EXE = r"C:\Program Files\WindowsApps\Microsoft.MicrosoftPowerBIDesktop\bin\pbidesktop.exe"
PBIP = r"C:\repo\models\THSAchievement\THSAchievement.pbip"


def _out(exe: str | None, cmd: str | None) -> str:
    return json.dumps({"exe": exe, "cmd": cmd})


def test_returns_exe_and_pbip_from_quoted_command_line() -> None:
    """The .pbip is extracted from a quoted command line."""
    with patch.object(subprocess, "check_output", return_value=_out(EXE, f'"{EXE}" "{PBIP}"')):
        assert _get_process_info(1234) == {"exe": EXE, "pbip": PBIP}


def test_returns_exe_and_pbip_from_unquoted_command_line() -> None:
    """A space-free .pbip path is still found when the command line is unquoted."""
    unquoted = r"C:\repo\THS.pbip"
    with patch.object(subprocess, "check_output", return_value=_out(EXE, unquoted)):
        assert _get_process_info(1234) == {"exe": EXE, "pbip": unquoted}


def test_omits_pbip_when_command_line_has_none() -> None:
    """A Desktop launched without a file yields an exe but no pbip key."""
    with patch.object(subprocess, "check_output", return_value=_out(EXE, f'"{EXE}"')):
        assert _get_process_info(1234) == {"exe": EXE}


def test_returns_none_when_process_absent() -> None:
    """PowerShell prints nothing when the pid does not exist."""
    with patch.object(subprocess, "check_output", return_value="   \n"):
        assert _get_process_info(4321) is None


def test_returns_none_without_executable_path() -> None:
    """A process we cannot read the exe path for is unusable."""
    with patch.object(subprocess, "check_output", return_value=_out(None, "whatever")):
        assert _get_process_info(1234) is None


def test_returns_none_on_malformed_output() -> None:
    """Non-JSON output must not raise."""
    with patch.object(subprocess, "check_output", return_value="not json at all"):
        assert _get_process_info(1234) is None


def test_returns_none_when_helper_missing() -> None:
    """A missing interpreter is reported as no info, not an exception.

    This is the failure mode the wmic implementation hit on Windows 11 24H2+,
    where wmic no longer exists.
    """
    with patch.object(subprocess, "check_output", side_effect=FileNotFoundError):
        assert _get_process_info(1234) is None


def test_does_not_invoke_wmic() -> None:
    """Guard against regressing to wmic, which is absent on current Windows."""
    with patch.object(subprocess, "check_output", return_value=_out(EXE, "")) as mock:
        _get_process_info(1234)
    argv = mock.call_args.args[0]
    assert argv[0] == "powershell"
    assert "wmic" not in " ".join(argv).lower()


# --- hint matching ---------------------------------------------------------

THIN_REPORT = r"semantic-models/THSAchievement/reports/ACA_THS/ACA_THS .Report"
SIDE_BY_SIDE = r"C:\work\MyModel\MyModel.Report"


def test_hint_matches_project_via_ancestor_directory() -> None:
    """A .Report folder named unlike the .pbip still resolves via its project folder.

    The report layer passes a .Report path, whose stem is the REPORT name. Matching
    on that stem alone discarded the correct process.
    """
    assert _hint_matches(_hint_tokens(THIN_REPORT), r"C:\x\THSAchievement.pbip")


def test_hint_matches_side_by_side_layout() -> None:
    """The conventional <Project>/<Project>.Report layout still matches."""
    assert _hint_matches(_hint_tokens(SIDE_BY_SIDE), r"C:\work\MyModel\MyModel.pbip")


def test_hint_matches_direct_pbip_hint() -> None:
    """A genuine .pbip hint keeps working."""
    assert _hint_matches(_hint_tokens(r"C:\x\THSAchievement.pbip"), r"C:\x\THSAchievement.pbip")


def test_hint_rejects_unrelated_project() -> None:
    """The hint is still a filter - an unrelated project must not match."""
    assert not _hint_matches(_hint_tokens(THIN_REPORT), r"C:\x\BMAT_Bromcom_Data_Model.pbip")


# --- save-dialog race ------------------------------------------------------


def test_accept_save_dialog_waits_for_a_late_dialog() -> None:
    """The prompt is polled, not checked once.

    Desktop does not raise the dialog promptly when busy (e.g. straight after a
    table refresh). A single check meant the prompt could appear after we looked,
    so no key was ever sent and the close stranded silently.
    """
    calls = {"n": 0}

    def present() -> bool:
        calls["n"] += 1
        return calls["n"] >= 3  # appears only on the third look

    shell = MagicMock()
    shell.AppActivate.return_value = True
    with (
        patch("pbi_cli.utils.desktop_sync._save_dialog_present", side_effect=present),
        patch("pbi_cli.utils.desktop_sync._get_wscript_shell", return_value=shell),
        patch("pbi_cli.utils.desktop_sync.time.sleep"),
    ):
        _accept_save_dialog(timeout=10)

    shell.SendKeys.assert_called_once_with("{ENTER}")


def test_accept_save_dialog_gives_up_at_the_deadline() -> None:
    """A dialog that never appears must not hang forever, and must send nothing."""
    shell = MagicMock()
    with (
        patch("pbi_cli.utils.desktop_sync._save_dialog_present", return_value=False),
        patch("pbi_cli.utils.desktop_sync._get_wscript_shell", return_value=shell),
        patch("pbi_cli.utils.desktop_sync.time.sleep"),
    ):
        _accept_save_dialog(timeout=0)

    shell.SendKeys.assert_not_called()


# --- hint matching must not select an unrelated project --------------------

USER_DIR_HINT = r"C:\Users\mina\OneDrive\Power BI\Sales\Sales.Report"


def test_hint_tokens_parse_windows_paths_on_any_platform() -> None:
    """Backslash paths tokenise into components even on a POSIX CI runner.

    Parsed with PurePosixPath these collapse to a single token, so tests using
    Windows literals passed by whole-string equality rather than by exercising
    the tokeniser they document.
    """
    assert _hint_tokens(SIDE_BY_SIDE) == {"work", "mymodel", "mymodel.report"}


def test_hint_rejects_sibling_project_under_a_shared_user_directory() -> None:
    """An ancestor directory must not vouch for a project that merely contains it.

    Every path under a user profile carries that username as a token. Matching
    on containment made it a wildcard for any project whose name embeds it.
    """
    assert not _hint_matches(_hint_tokens(USER_DIR_HINT), r"C:\Users\mina\Docs\Mina_Test.pbip")


def test_hint_rejects_project_sharing_a_prefix_with_the_hint() -> None:
    """A project name that starts with the hinted one is a different project."""
    assert not _hint_matches(_hint_tokens(USER_DIR_HINT), r"C:\Projects\Salesforce_Extract.pbip")


def test_hint_still_matches_its_own_project_from_a_user_directory() -> None:
    """Tightening the predicate must not cost the true positive."""
    assert _hint_matches(_hint_tokens(USER_DIR_HINT), r"C:\Users\mina\OneDrive\Sales.pbip")


# --- the close path must not wait out a prompt that will never appear ------


def test_accept_save_dialog_returns_when_the_process_exits_unprompted() -> None:
    """Desktop with nothing to save closes without prompting; don't wait for it.

    Without the pid the loop cannot distinguish this from a late dialog and
    burns the full DIALOG_TIMEOUT on every sync that had nothing to save.
    """
    shell = MagicMock()
    with (
        patch("pbi_cli.utils.desktop_sync._save_dialog_present", return_value=False),
        patch("pbi_cli.utils.desktop_sync._process_alive", return_value=False),
        patch("pbi_cli.utils.desktop_sync._get_wscript_shell", return_value=shell),
        patch("pbi_cli.utils.desktop_sync.time.sleep") as sleep,
    ):
        _accept_save_dialog(pid=4321, timeout=600)

    sleep.assert_not_called()
    shell.SendKeys.assert_not_called()


def test_accept_save_dialog_still_waits_for_a_late_dialog_while_alive() -> None:
    """A live process with a slow prompt is still waited for, and answered."""
    calls = {"n": 0}

    def present() -> bool:
        calls["n"] += 1
        return calls["n"] >= 3

    shell = MagicMock()
    shell.AppActivate.return_value = True
    with (
        patch("pbi_cli.utils.desktop_sync._save_dialog_present", side_effect=present),
        patch("pbi_cli.utils.desktop_sync._process_alive", return_value=True),
        patch("pbi_cli.utils.desktop_sync._get_wscript_shell", return_value=shell),
        patch("pbi_cli.utils.desktop_sync.time.sleep"),
    ):
        _accept_save_dialog(pid=4321, timeout=10)

    shell.SendKeys.assert_called_once_with("{ENTER}")


# --- #24: reload must not let Desktop's save overwrite older disk edits -----


def _write(path: Path, text: str, mtime: float) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    os.utime(path, (mtime, mtime))
    return path


def test_snapshot_includes_edits_older_than_five_seconds(tmp_path: Path) -> None:
    """An edit made a minute before reload, while Desktop was open, is kept.

    The snapshot used to cover only files touched in the last 5 seconds, so an
    explicit ``pbi report reload`` after Claude edited files (directly, or with
    ``--no-sync``) snapshotted nothing and Desktop's save overwrote the edits.
    """
    now = time.time()
    defn = tmp_path / "Sales.Report" / "definition"
    edited = _write(defn / "pages" / "p1" / "page.json", '{"edited": true}', now - 60)
    _write(defn / "report.json", "{}", now - 3600)  # untouched since before Desktop opened

    snaps = _snapshot_recent_changes(defn, since=now - 600)

    assert snaps == {edited: b'{"edited": true}'}


def test_snapshot_without_a_cutoff_keeps_the_legacy_window(tmp_path: Path) -> None:
    now = time.time()
    defn = tmp_path / "definition"
    fresh = _write(defn / "a.json", "1", now)
    _write(defn / "b.json", "2", now - 60)

    assert set(_snapshot_recent_changes(defn)) == {fresh}


def test_restore_recreates_files_whose_folder_desktop_removed(tmp_path: Path) -> None:
    """Desktop's save can drop a visual folder it does not know about."""
    target = tmp_path / "definition" / "pages" / "p1" / "visuals" / "v1" / "visual.json"

    restored = _restore_snapshots({target: b"{}"})

    assert target.read_bytes() == b"{}"
    assert restored == ["visual.json"]


def test_sync_restores_every_file_changed_since_desktop_started(tmp_path: Path) -> None:
    now = time.time()
    defn = tmp_path / "Sales.Report" / "definition"
    edited = _write(defn / "page.json", "ours", now - 120)
    info = {
        "hwnd": 1,
        "pid": 2,
        "pbip_path": str(tmp_path / "Sales.pbip"),
        "start_time": now - 600,
    }

    def desktop_save(hwnd: int, pid: int) -> None:
        edited.write_text("desktop", encoding="utf-8")  # Desktop's in-memory state

    with (
        patch.dict("sys.modules", {"win32con": MagicMock(), "win32gui": MagicMock()}),
        patch("pbi_cli.utils.desktop_sync._list_desktop_windows", return_value=[{}]),
        patch("pbi_cli.utils.desktop_sync._select_desktop_window", return_value=info),
        patch("pbi_cli.utils.desktop_sync._close_with_save", side_effect=desktop_save),
        patch("pbi_cli.utils.desktop_sync._reopen_pbip", return_value={"status": "success"}),
    ):
        result = sync_desktop(str(defn.parent), definition_path=str(defn))

    assert edited.read_text(encoding="utf-8") == "ours"
    assert result["restored_files"] == ["page.json"]


def test_process_info_reports_start_time() -> None:
    out = json.dumps({"exe": EXE, "cmd": f'"{EXE}"', "start": 1700000000})
    with patch.object(subprocess, "check_output", return_value=out):
        assert _get_process_info(1234) == {"exe": EXE, "start": "1700000000"}


# --- #25: a .pbip opened via File > Open has no command-line path ----------


def _project(tmp_path: Path, name: str = "Sales") -> Path:
    """<tmp>/<name>.pbip next to <tmp>/<name>.Report/definition; returns definition."""
    pbip = {"version": "1.0", "artifacts": [{"report": {"path": f"{name}.Report"}}]}
    (tmp_path / f"{name}.pbip").write_text(json.dumps(pbip), encoding="utf-8")
    defn = tmp_path / f"{name}.Report" / "definition"
    defn.mkdir(parents=True)
    return defn


def _window(title: str, pbip: str | None = None, pid: int = 10) -> dict[str, Any]:
    w: dict[str, Any] = {"hwnd": pid + 1, "pid": pid, "title": title, "exe_path": EXE}
    if pbip is not None:
        w["pbip"] = pbip
    return w


def test_title_file_stem_parses_the_open_file() -> None:
    assert _title_file_stem("Sales - Power BI Desktop") == "sales"
    assert _title_file_stem("*My - Report.pbip - Power BI Desktop") == "my - report"
    assert _title_file_stem("Microsoft Power BI Desktop") is None  # the save prompt
    assert _title_file_stem("Sales - Notepad") is None


def test_select_falls_back_to_the_window_title(tmp_path: Path) -> None:
    """Desktop started from the Start menu has only the exe on its command line."""
    defn = _project(tmp_path)

    match = _select_desktop_window(
        [_window("Sales - Power BI Desktop")], str(defn.parent), str(defn)
    )

    assert match is not None
    assert match["pbip_path"] == str(tmp_path / "Sales.pbip")
    assert match["matched_by"] == "window_title"


def test_select_prefers_the_title_over_a_stale_command_line(tmp_path: Path) -> None:
    """Launched with Old.pbip, then File > Open Sales.pbip: the title is current."""
    defn = _project(tmp_path)
    old = str(tmp_path / "Old.pbip")

    match = _select_desktop_window(
        [_window("Sales - Power BI Desktop", pbip=old)], str(defn.parent), str(defn)
    )

    assert match is not None
    assert match["pbip_path"] == str(tmp_path / "Sales.pbip")


def test_select_does_not_trust_a_stale_command_line(tmp_path: Path) -> None:
    """Command line says Sales, title says another file: do not close it as Sales."""
    defn = _project(tmp_path)

    match = _select_desktop_window(
        [_window("Other - Power BI Desktop", pbip=str(tmp_path / "Sales.pbip"))],
        str(defn.parent),
        str(defn),
    )

    assert match is None


def test_select_title_fallback_rejects_ambiguous_windows(tmp_path: Path) -> None:
    """Two windows titled like the project: matching wrong is not recoverable."""
    defn = _project(tmp_path)
    windows = [
        _window("Sales - Power BI Desktop", pid=1),
        _window("Sales - Power BI Desktop", pid=2),
    ]

    assert _select_desktop_window(windows, str(defn.parent), str(defn)) is None


def test_select_title_fallback_requires_a_pbip_for_this_report(tmp_path: Path) -> None:
    """A same-named .pbip that opens a different report is not ours."""
    defn = _project(tmp_path)
    other = {"version": "1.0", "artifacts": [{"report": {"path": "Elsewhere.Report"}}]}
    (tmp_path / "Sales.pbip").write_text(json.dumps(other), encoding="utf-8")

    assert (
        _select_desktop_window([_window("Sales - Power BI Desktop")], str(defn.parent), str(defn))
        is None
    )


def test_select_keeps_command_line_matches(tmp_path: Path) -> None:
    defn = _project(tmp_path)
    pbip = str(tmp_path / "Sales.pbip")

    match = _select_desktop_window(
        [_window("Sales - Power BI Desktop", pbip=pbip)], str(defn.parent), str(defn)
    )

    assert match is not None
    assert match["pbip_path"] == pbip
    assert match["matched_by"] == "command_line"


def test_sync_says_desktop_is_running_when_the_file_is_unidentified(tmp_path: Path) -> None:
    """Not "Desktop is not running": that reads as success while nothing synced."""
    defn = _project(tmp_path)
    with (
        patch.dict("sys.modules", {"win32con": MagicMock(), "win32gui": MagicMock()}),
        patch(
            "pbi_cli.utils.desktop_sync._list_desktop_windows",
            return_value=[_window("Power BI Desktop")],
        ),
    ):
        result = sync_desktop(str(defn.parent), definition_path=str(defn))

    assert result["status"] == "manual"
    assert "not running" not in result["message"]
    assert "could not be identified" in result["message"]


def test_sync_still_reports_not_running_without_windows(tmp_path: Path) -> None:
    with (
        patch.dict("sys.modules", {"win32con": MagicMock(), "win32gui": MagicMock()}),
        patch("pbi_cli.utils.desktop_sync._list_desktop_windows", return_value=[]),
    ):
        result = sync_desktop(None)

    assert result["status"] == "skipped"
