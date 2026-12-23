import os
from pathlib import Path
from unittest.mock import patch

import pytest

from modules.apps.stark import data, stark, tui


@pytest.fixture
def browser(monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path))
    entries = [
        data.Entry("disposable", Path(".config/one")),
        data.Entry("disposable", Path(".data/two")),
        data.Entry("disposable", Path("note"), blocked="Outside app data"),
        data.Entry("durable", Path("Projects")),
        data.Entry("generated", Path(".config/managed")),
        data.Entry("unverified", Path("Downloads")),
    ]
    monkeypatch.setattr(data, "inventory", lambda _: entries)
    return tui.Browser()


def test_unverified_warning_follows_inventory(browser, monkeypatch):
    assert browser.unverified == 1
    browser.key("\t")
    assert browser.unverified == 1
    entries = [data.Entry("unreadable", Path("private")), data.Entry("link", Path("alias"))]
    monkeypatch.setattr(data, "inventory", lambda _: entries)
    browser.key("r")
    assert browser.unverified == 2
    entries.clear()
    browser.key("r")
    assert browser.unverified == 0


def test_filter_and_review(browser):
    with patch.object(tui, "terminal", return_value="Cancelled") as run:
        assert [r.name for r in browser.rows] == [".config/one", ".data/two", "note"]
        for key in " /TWO\n ":
            browser.key(key)
        assert [r.name for r in browser.rows] == [".data/two"]
        run.assert_not_called()
        browser.key("KEY_ENTER")
        run.assert_called_once_with(["keep", "--", ".config/one", ".data/two"])
        assert len(browser.selected) == 2
        browser.key("\x1b")
        browser.key("\x1b")
        assert not browser.selected
        for key in ("KEY_DOWN", "j", " ", "\n"):
            browser.key(key)
        assert "Outside" in browser.rows[browser.cursor].info
        browser.key("\t")
        assert [r.name for r in browser.rows] == ["Projects"]
        assert "Enter Expand" not in browser.hints(False)
        browser.key("KEY_RIGHT")
        browser.key("\n")
        assert not browser.detail
        assert run.call_count == 1


def test_contents(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    folder = tmp_path / "demo"
    (folder / "logs/local").mkdir(parents=True)
    (folder / "logs/local/report").touch()
    (folder / "logs/link").symlink_to(tmp_path)
    (folder / "config").write_text("enabled=true\n")
    assert tui.contents("demo").splitlines() == [
        "├─ config",
        "└─ logs/",
        "   ├─ link",
        "   └─ local/",
        "      └─ report",
    ]
    for i in range(110):
        (folder / "logs/local" / str(i)).touch()
    listing = tui.contents("demo").splitlines()
    assert len(listing) == 101
    assert listing[-1] == "…"
    assert tui.contents("demo/config") == "enabled=true\n"
    (folder / "config").write_bytes(b"x\0y")
    assert "Binary" in tui.contents("demo/config")
    (folder / "config").write_text("x" * 5000)
    assert tui.contents("demo/config").endswith("…")
    (tmp_path / "alias").symlink_to(folder)
    assert "unavailable" in tui.contents("alias/config")
    os.mkfifo(folder / "pipe")
    assert "Special file" in tui.contents("demo/pipe")


def test_system_stays_in_browser(browser, monkeypatch, tmp_path):
    build = tmp_path / "build"
    build.mkdir()
    monkeypatch.setattr(stark, "system_generations", lambda: ({42: build}, 42))
    monkeypatch.setattr(stark, "ACTIVE", tmp_path)
    monkeypatch.setattr(stark, "BOOTED", build)
    monkeypatch.setattr(stark, "PROFILE", build)
    monkeypatch.setattr(stark, "health", lambda: {"Failed system units": "example.service"})
    with patch.object(tui, "terminal") as run:
        browser.key("2")
        assert browser.summary["Health"]["Failed system units"] == "example.service"
        assert "Active   Unlisted" in browser.summary
        assert "Booted · Profile   #42" in browser.summary
        assert "↑↓ Move" not in browser.hints(False)
        for key in ("j", "KEY_RIGHT", "\n", "/"):
            browser.key(key)
        assert not browser.detail
        assert not browser.searching
        assert browser.offset == 1
        run.assert_not_called()


def test_generation_previews_follow_focus(browser, monkeypatch):
    monkeypatch.setattr(
        stark,
        "generation_rows",
        lambda: [(40, "yesterday", [], None), (42, "today", ["active"], 40)],
    )
    with (
        patch.object(tui, "terminal", return_value="Finished") as run,
        patch.object(stark, "diff_output", return_value="<<< old\n>>> new\nADDED (1)\ngit") as diff,
    ):
        browser.key("3")
        assert browser.rows[0].tag == "today"
        diff.assert_called_once_with([40, 42])
        assert browser.previews[42] == "ADDED (1)\ngit"
        browser.key("j")
        assert "Oldest generation" in browser.previews[40]
        browser.key("k")
        browser.key("\n")
        assert browser.detail
        browser.key("P")
        run.assert_not_called()
        browser.key("\x1b")
        assert browser.rows[browser.cursor].name == "42"
        diff.return_value = "No changes."
        browser.key("P")
        run.assert_called_once_with(["prune"])
        assert browser.previews[42] == "No changes."
        browser.key("\n")
        monkeypatch.setattr(stark, "generation_rows", list)
        browser.key("r")
        assert not browser.detail


def test_resume_pending(browser, tmp_path, monkeypatch):
    monkeypatch.delenv("XDG_STATE_HOME", raising=False)
    (tmp_path / ".local/state/stark/keep/pending").mkdir(parents=True)
    browser.key("r")
    with patch.object(tui, "terminal", return_value="Finished") as run:
        browser.key("R")
        run.assert_called_once_with(["keep", "--resume"])


def test_profile_only_labels_exact_generation(monkeypatch, tmp_path):
    for name in ("ACTIVE", "PROFILE", "BOOTED"):
        monkeypatch.setattr(stark, name, tmp_path)
    monkeypatch.setattr(stark, "system_generations", lambda: ({1: tmp_path, 3: tmp_path}, 3))
    monkeypatch.setattr(stark, "health", dict)
    assert list(tui.system_summary()) == ["Health", "Active · Booted   #1, #3", "Profile   #3"]


def test_non_interactive_help(monkeypatch, capsys):
    monkeypatch.setattr("sys.argv", ["stark"])
    monkeypatch.setattr("sys.stdin.isatty", lambda: False)
    monkeypatch.setattr("sys.stdout.isatty", lambda: True)
    with pytest.raises(SystemExit) as error:
        stark.main()
    assert error.value.code == 2
    assert "usage:" in capsys.readouterr().err
