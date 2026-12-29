import asyncio
import os
from pathlib import Path
from threading import Event
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from modules.cli.stark import stark, storage, tui


@pytest.fixture
def browser(monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("XDG_STATE_HOME", raising=False)
    monkeypatch.setattr(stark, "checked_checkout", Path.cwd)
    state = SimpleNamespace(home=tmp_path, state_home=tmp_path / ".local/state", durable={})
    monkeypatch.setattr(storage, "read_policy", lambda _: SimpleNamespace(state=state))
    monkeypatch.setattr(tui.keep, "check_location", lambda _: None)
    entries = [
        storage.Entry("disposable", Path(".config/one"), folder=True),
        storage.Entry("disposable", Path(".data/two")),
        storage.Entry("disposable", Path("note"), blocked="Outside app data"),
        storage.Entry("durable", Path("Projects")),
        storage.Entry("generated", Path(".config/managed")),
        storage.Entry("unverified", Path("Downloads")),
    ]
    monkeypatch.setattr(storage, "inventory", lambda *_: entries)
    app = tui.Browser()
    app.animation_level = "none"
    return app


@pytest.mark.asyncio
async def test_filter_and_review(browser, monkeypatch):
    saved = []

    def save(paths, *args, review, baseline, checkout):
        review(tui.keep.Edit(paths, []))
        saved.extend(paths)

    with (
        patch.object(browser, "suspend", side_effect=AssertionError),
        patch.object(tui.keep, "run", side_effect=save) as run,
    ):
        async with browser.run_test() as pilot:
            await pilot.pause()
            await pilot.press("space", "/", "T", "W", "O", "enter", "space")
            assert [r.name for r in browser.rows] == [".data/two"]
            run.assert_not_called()
            await pilot.press("enter")
            assert browser.screen.names.content == "+ Keep  .config/one\n+ Keep  .data/two"
            assert browser.screen.content_region.width == browser.size.width
            await pilot.press("escape")
            assert not saved
            await pilot.press("enter", "enter")
            assert saved == [".config/one", ".data/two"]
            assert not browser.files.selected
            assert "stark boot" in browser.message
            await pilot.press("escape")
            assert browser.current.name == ".data/two"
            await pilot.press("j", "space", "enter")
            assert browser.info.content == "Outside app data"
            assert browser.badge.region.width >= len("View only")
            assert not browser.files.selected
            await pilot.press("tab")
            assert browser.mode == "pending"
            await pilot.press("tab")
            assert [r.name for r in browser.rows] == ["Projects"]
            assert not browser.badge.display
            await pilot.press("tab")
            assert browser.current.name == "Downloads"
            await pilot.press("tab")
            assert browser.current.name == ".config/managed"
            await pilot.press("space")
            assert not browser.files.selected
            await pilot.press("tab")
            assert browser.current.name == "note"
            await pilot.press("right", "enter")
            assert not browser.detail
            assert saved == [".config/one", ".data/two"]
            monkeypatch.setattr(
                storage,
                "inventory",
                lambda _: [
                    storage.Entry("unreadable", Path("private")),
                    storage.Entry("link", Path("alias")),
                ],
            )
            await pilot.press("r")
            await browser.workers.wait_for_complete()
            await pilot.press("tab", "tab", "tab")
            assert {row.name for row in browser.rows} == {"private", "alias"}
            monkeypatch.setattr(storage, "inventory", lambda _: [])
            await pilot.press("r")
            await browser.workers.wait_for_complete()
            assert not browser.rows


@pytest.mark.asyncio
@pytest.mark.parametrize("width", [55, 80])
async def test_search_keeps_panels_in_place(browser, width):
    async with browser.run_test(size=(width, 15)) as pilot:
        await pilot.pause()
        region = browser.listing.region
        assert region.height > 2
        assert browser.search.region.right <= width
        await pilot.click(browser.search)
        await pilot.press("o", "n", "e")
        assert browser.listing.region == region
        assert len(browser.rows) == 1
        await pilot.press("enter", "escape")
        assert len(browser.rows) == 3


@pytest.mark.asyncio
async def test_mouse_and_preview(browser, tmp_path, monkeypatch):
    (tmp_path / ".config/one/sub").mkdir(parents=True)
    monkeypatch.setattr(stark, "generation_rows", list)
    async with browser.run_test() as pilot:
        await pilot.pause()
        await browser.workers.wait_for_complete()
        assert browser.body.content.plain == "└─ sub/"
        await pilot.click(browser.listing, offset=(3, 1))
        assert browser.files.selected == {".config/one"}
        await pilot.click(browser.listing, offset=(3, 3))
        assert browser.current.name == "note"
        assert browser.files.selected == {".config/one"}
        await pilot.click(browser.listing, offset=(10, 2), times=2)
        assert browser.detail
        assert browser.current.name == ".data/two"
        await pilot.press("enter")
        await pilot.click("#persistent")
        assert browser.mode == "persistent"
        await pilot.click("#tab1")
        assert browser.tab == 1


@pytest.mark.asyncio
async def test_slow_preview_cannot_replace_new_selection(browser, monkeypatch):
    started = Event()
    release = Event()

    def preview(name, *, reveal):
        if name == ".config/one":
            started.set()
            release.wait(5)
        return name, ""

    monkeypatch.setattr(tui, "contents", preview)
    async with browser.run_test() as pilot:
        try:
            assert await asyncio.to_thread(started.wait, 3)
            await pilot.press("down")
            assert "Press →" in browser.body.content
        finally:
            release.set()
        await browser.workers.wait_for_complete()
        assert "Press →" in browser.body.content


@pytest.mark.asyncio
async def test_preview_requires_expansion_each_time(browser, monkeypatch):
    started = Event()
    release = Event()
    reads = []

    def preview(name, *, reveal):
        if reveal:
            reads.append(name)
            started.set()
            release.wait(5)
        return "secret" if reveal else "folder", ""

    monkeypatch.setattr(tui, "contents", preview)
    async with browser.run_test() as pilot:
        await pilot.press("G")
        await browser.workers.wait_for_complete()
        assert not reads
        try:
            await pilot.press("right")
            assert await asyncio.to_thread(started.wait, 3)
            await pilot.press("escape")
        finally:
            release.set()
        await browser.workers.wait_for_complete()
        assert "Press →" in browser.body.content
        await pilot.press("right")
        await browser.workers.wait_for_complete()
        assert browser.body.content == "secret"
        await pilot.press("enter", "r")
        await browser.workers.wait_for_complete()
        assert "Press →" in browser.body.content
        assert reads == ["note", "note"]


@pytest.mark.asyncio
async def test_generation_previews_follow_focus(browser, monkeypatch):
    changes = {(40, 42): "\x1b[1mADDED\x1b[0m (1)\ngit", (42, 40): "REMOVED (1)\ngit"}

    async def diff(pair, color):
        return "<<< old\n>>> new\n" + changes[tuple(pair)]

    monkeypatch.setattr(stark, "diff_output", diff)
    monkeypatch.setattr(
        stark,
        "generation_rows",
        lambda: [
            stark.Generation(40, "yesterday", [], None, True),
            stark.Generation(42, "today", ["active", "profile"], 40, True),
        ],
    )
    with (
        patch.object(browser, "suspend"),
        patch.object(tui, "prune", return_value="Finished") as run,
    ):
        async with browser.run_test() as pilot:
            await pilot.pause()
            await pilot.press("2")
            await browser.workers.wait_for_complete()
            assert browser.current.tag == "today"
            assert browser.body.content.plain == "ADDED (1)\ngit"
            assert browser.body.content.spans
            assert "Protected" in browser.info.content
            assert browser.current.label == "Active · Profile"
            await pilot.press("c", "G")
            await browser.workers.wait_for_complete()
            assert browser.body.content.plain == "REMOVED (1)\ngit"
            await pilot.press("escape", "g")
            await pilot.press("j")
            await browser.workers.wait_for_complete()
            assert "No earlier generation" in browser.body.content.plain
            await pilot.press("k")
            await browser.workers.wait_for_complete()
            assert browser.body.content.plain == "ADDED (1)\ngit"
            await pilot.press("enter", "P")
            assert browser.detail
            run.assert_not_called()
            await pilot.press("escape")
            assert browser.current.name == "42"
            changes[40, 42] = ""
            await pilot.press("P")
            await browser.workers.wait_for_complete()
            run.assert_called_once_with()
            assert browser.body.content.plain == "No changes."
            await pilot.press("enter")
            monkeypatch.setattr(stark, "generation_rows", list)
            await pilot.press("r")
            assert not browser.detail


@pytest.mark.asyncio
async def test_edit_pending(browser, monkeypatch):
    tui.keep.pending().mkdir(parents=True)
    monkeypatch.setattr(tui.keep, "pending_paths", lambda: {".config/one": "digest"})
    changes = []

    def save(paths, *args, review, baseline, checkout):
        review(tui.keep.Edit(paths, [".config/one"]))
        changes.append(paths)
        tui.keep.pending().rmdir()

    monkeypatch.setattr(tui.keep, "run", save)
    async with browser.run_test() as pilot:
        await pilot.pause()
        assert browser.files.selected == {".config/one"}
        assert browser.badge.content == "App settings · Folder"
        assert "Pending" in browser.info.content
        await pilot.press("tab")
        assert [row.name for row in browser.rows] == [".config/one"]
        await pilot.press("tab", "tab", "tab", "tab")
        await pilot.press("space", "down", "space", "enter")
        assert browser.screen.names.content == "+ Keep  .data/two\n− Drop  .config/one"
        await pilot.press("escape", "escape")
        assert browser.files.selected == {".config/one"}
        await pilot.press("x", "enter")
        assert browser.screen.names.content == "− Drop  .config/one"
        await pilot.press("enter")
        assert changes == [[]]
        assert not browser.files.saved


@pytest.mark.asyncio
async def test_missing_pending_cannot_restore(browser, monkeypatch):
    tui.keep.pending().mkdir(parents=True)
    monkeypatch.setattr(tui.keep, "pending_paths", lambda: {"missing": "digest"})
    async with browser.run_test() as pilot:
        await browser.workers.wait_for_complete()
        assert browser.rows
        assert not any(row.selectable for row in browser.rows)
        await pilot.press("space", "tab", "R")
        assert browser.current.name == "missing"
        assert "missing" in browser.info.content
        assert browser.files.phase == "unverified"
        assert not browser.files.selected


@pytest.mark.asyncio
async def test_floating_help(browser):
    async with browser.run_test(size=(55, 15)) as pilot:
        await pilot.pause()
        screen = browser.screen
        region = browser.preview.region
        await pilot.press("question_mark", "2", "space")
        assert browser.screen.content_region.width == browser.size.width
        assert "Space" in str(browser.screen.query_one(tui.Static).content)
        assert browser.tab == 0
        assert not browser.files.selected
        assert browser.preview.region == region
        await pilot.press("escape")
        assert browser.screen is screen
        await pilot.press("question_mark", "question_mark")
        assert browser.screen is screen


@pytest.mark.asyncio
async def test_group_only_matching_app_names(browser, monkeypatch):
    monkeypatch.setattr(
        storage,
        "inventory",
        lambda *_: [
            storage.Entry("disposable", Path(path))
            for path in (
                ".config/editor",
                ".config/other",
                ".local/state/editor",
                ".local/share/editor/sub",
            )
        ],
    )
    async with browser.run_test():
        await browser.workers.wait_for_complete()
        assert [r.label for r in browser.rows] == ["editor · Settings", "editor · State", "", ""]


@pytest.mark.asyncio
async def test_resume_pending(browser, monkeypatch):
    tui.keep.pending().mkdir(parents=True)
    monkeypatch.setattr(tui.keep, "pending_paths", lambda: {".config/one": "digest"})
    monkeypatch.setattr(
        storage, "inventory", lambda *_: [storage.Entry("durable", Path(".config/one"))]
    )

    def resume(paths, *args, review, baseline, checkout):
        assert not paths
        assert baseline is None
        review(tui.keep.Restore([".config/one"]))
        tui.keep.pending().rmdir()

    monkeypatch.setattr(tui.keep, "run", resume)
    async with browser.run_test() as pilot:
        await pilot.press("R")
        assert browser.screen.names.content == ".config/one"
        await pilot.press("enter")
        assert "Restored" in browser.message
        assert not browser.rows
        await pilot.press("tab", "tab")
        assert browser.current.name == ".config/one"
        assert not browser.current.selectable


def test_contents(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    folder = tmp_path / "demo"
    (folder / "logs/local").mkdir(parents=True)
    (folder / "logs/local/report").touch()
    (folder / "link").symlink_to(tmp_path)
    (folder / "config").write_text("enabled=true\n")
    listing, size = tui.contents("demo")
    assert size == "13 bytes"
    assert isinstance(listing, tui.Text)
    assert listing.plain.splitlines() == [
        "├─ logs/",
        "│  └─ local/",
        "│     └─ report",
        "├─ config",
        "└─ link@",
    ]
    assert listing.spans
    for i in range(110):
        (folder / str(i)).touch()
    listing, size = tui.contents("demo")
    assert size.startswith("≥")
    assert isinstance(listing, tui.Text)
    assert len(listing.plain.splitlines()) == 101
    assert listing.plain.endswith("…")
    assert "unavailable" in str(tui.contents("demo/config"))
    preview, size = tui.contents("demo/config", reveal=True)
    assert size == "13 bytes"
    assert isinstance(preview, tui.Syntax)
    assert preview.code == "enabled=true\n"
    (folder / "config").write_text("\x1b[2J\x07")
    preview, _ = tui.contents("demo/config", reveal=True)
    assert isinstance(preview, tui.Syntax)
    assert preview.code == r"\x1b[2J\x07"
    (folder / "config").write_bytes(b"x\0y")
    assert "Binary" in str(tui.contents("demo/config", reveal=True))
    (folder / "config").write_text("x" * 5000)
    preview, _ = tui.contents("demo/config", reveal=True)
    assert isinstance(preview, tui.Syntax)
    assert preview.code.endswith("…")
    (tmp_path / "alias").symlink_to(folder)
    assert "unavailable" in str(tui.contents("alias/config", reveal=True))
    os.mkfifo(folder / "pipe")
    assert "Special file" in str(tui.contents("demo/pipe", reveal=True))


def test_non_interactive_help(monkeypatch, capsys):
    monkeypatch.setattr("sys.argv", ["stark"])
    monkeypatch.setattr("sys.stdin.isatty", lambda: False)
    monkeypatch.setattr("sys.stdout.isatty", lambda: True)
    with pytest.raises(SystemExit) as error:
        stark.main()
    assert error.value.code == 2
    assert "usage:" in capsys.readouterr().err
