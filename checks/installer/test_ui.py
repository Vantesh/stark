import subprocess
import sys

import pytest

from installer import ui
from installer.tui import Installer


@pytest.mark.asyncio
async def test_logs_after_burst_keep_prompt_usable(monkeypatch):
    def workflow():
        for i in range(5000):
            ui.note(f"package-{i}")
        ui.run(sys.executable, "-c", "print(input())", stdin="private-value\n")
        app.ask("Continue", choices=["Next"])
        app.call_from_thread(app.finish, "Done", "", 0)

    app = Installer(workflow)
    monkeypatch.setattr(ui, "screen", app)
    async with app.run_test(size=(80, 24)) as pilot:
        await pilot.pause()
        await pilot.press("f2")
        screen = app.export_screenshot()
        assert "package-4999" in screen
        assert "private-value" not in screen
        await pilot.press("escape", "enter", "escape")
    assert app.return_value == 0


@pytest.mark.asyncio
@pytest.mark.parametrize("confirmation", ["ERASE", "erase"])
async def test_review_requires_exact_confirmation(installer, monkeypatch, tmp_path, confirmation):
    disk = tmp_path / "drive"
    plan = {
        "target": str(disk),
        "user": "alice",
        "labels": {},
        "hibernate": False,
        "desktop": True,
        "manifest": {"mounts": {"/persist": "@persist"}},
        "sizesGiB": {"esp": 5, "swap": 8, "minimum": 60},
    }

    def output(*args):
        if args[0] == "git":
            assert args == ("git", "-C", tmp_path, "rev-parse", "--short", "HEAD")
            return "cloned-main"
        return "layout"

    monkeypatch.setattr(installer.seed, "output", output)
    installer.prompt_password = lambda _: "hash"
    result = []

    def workflow():
        result.append(
            installer.confirm_target(
                "lab",
                {"size": 100 * installer.GIB, "model": "SSD", "serial": "123", "devices": []},
                plan,
                tmp_path,
            )
        )
        app.call_from_thread(app.finish, "Finished", "", 0)

    app = Installer(workflow)
    monkeypatch.setattr(ui, "screen", app)
    async with app.run_test(size=(80, 24)) as pilot:
        await pilot.pause()
        await pilot.press("enter", "x", "enter", "y", "enter")
        assert not result
        await pilot.press("x", "f2", "escape", "y", "home", "shift+end", "ctrl+x")
        assert app.entry.value == "xy"
        assert not app.clipboard
        await pilot.press("enter", "x", "y", "enter")
        assert "ERASE" in str(app.title_line.content)
        assert "123" in str(app.details.content)
        assert "main cloned-main" in str(app.details.content)
        await pilot.press(*confirmation, "enter")
        assert result == ([("hash", "xy")] if confirmation == "ERASE" else [])


@pytest.mark.asyncio
async def test_back_from_drive_and_exit(installer, monkeypatch):
    installer.block_devices = lambda *_: []
    installer.disk_aliases = dict
    app = Installer(lambda: installer.interactive(app, "atlas"))
    monkeypatch.setattr(ui, "screen", app)
    async with app.run_test(size=(80, 24)) as pilot:
        await pilot.pause()
        await pilot.press("enter", "escape", "escape")
        await app.workers.wait_for_complete()
    assert app.return_value == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("plain", [False, True])
async def test_failure_after_formatting_blocks_retry(installer, monkeypatch, capsys, plain):
    installer.choose_disk = lambda: (
        installer.Path("/dev/example"),
        {"model": "SSD", "serial": "123", "size": 100 * installer.GIB},
    )
    monkeypatch.setattr(subprocess, "run", lambda *args, **kwargs: None)

    def fail(*args):
        with installer.interrupted_install():
            ui.heading("Installing system")
            raise ValueError("No space left")

    installer.install = fail
    if plain:
        installer.main = fail
        with pytest.raises(SystemExit) as error:
            installer.cli()
        assert error.value.code == 1
        output = capsys.readouterr().err
        assert "No space left" in output
        assert "Do not retry" in output
        assert "docs/recovery.md" in output
        return
    app = Installer(lambda: installer.interactive(app, "atlas"))
    monkeypatch.setattr(ui, "screen", app)
    async with app.run_test(size=(80, 24)) as pilot:
        await pilot.pause()
        await pilot.press("enter", "enter", "enter")
        assert "No space left" in str(app.details.content)
        assert "Do not retry" in str(app.details.content)
        await pilot.press("enter", "escape")
    assert app.return_value == 1


def test_command_output_is_live_and_failures_hide_arguments(installer, capfd):
    with pytest.raises(subprocess.CalledProcessError) as failure:
        installer.ui.run(
            sys.executable,
            "-c",
            "import sys; print('building'); sys.exit('no space left')",
            "private-value",
        )
    out, err = capfd.readouterr()
    assert "building" in out
    assert "no space left" in err
    installer.ui.finish("Failed", installer.ui.explain(failure.value), 1)
    ui.run(
        sys.executable,
        "-c",
        "import sys; print(input()); print(input(), file=sys.stderr)",
        stdin="private-value\n" * 2,
    )
    output, error = capfd.readouterr()
    assert "exit 1" in error
    assert "private-value" not in out + err + output + error


def test_drive_summary_escapes_control_characters(installer):
    summary = installer.describe_disk(
        "/dev/a", {"size": 1, "model": "SSD\nSerial  fake", "serial": "demo\x1b[2J"}
    )
    assert r"SSD\nSerial  fake" in summary
    assert r"demo\x1b[2J" in summary
