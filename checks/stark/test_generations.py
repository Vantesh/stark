import os
import shutil
import subprocess
from pathlib import Path
from unittest.mock import patch

import pytest

from modules.apps.stark import stark


@pytest.fixture
def generations(tmp_path, monkeypatch):
    profiles = tmp_path / "profiles"
    profiles.mkdir()
    for number in (1, 2, 3, 4, 31, 32, 33, 34, 35, 36):
        target = tmp_path / str(number)
        target.mkdir()
        (profiles / f"system-{number}-link").symlink_to(target)
    profile = profiles / "system"
    profile.symlink_to("system-31-link")
    monkeypatch.setattr(stark, "PROFILE", profile)
    monkeypatch.setattr(stark, "ACTIVE", tmp_path / "3")
    monkeypatch.setattr(stark, "BOOTED", tmp_path / "1")
    monkeypatch.setattr(stark, "EFIVARS", tmp_path / "efivars")


@pytest.fixture
def profile(generations, monkeypatch):
    profile = stark.PROFILE
    (profile / "bin").mkdir()
    boot = profile / "bin/switch-to-configuration"
    boot.write_text('#!/bin/sh\ntest "$1" = boot && : > "$0.refreshed"\n')
    boot.chmod(0o700)
    active_bin = stark.ACTIVE / "sw/bin"
    active_bin.mkdir(parents=True)
    nix_env = shutil.which("nix-env")
    assert nix_env
    (active_bin / "nix-env").symlink_to(nix_env)
    efivars = stark.EFIVARS
    efivars.mkdir()
    (efivars / "LoaderEntrySelected-4a67b082-0a4c-41cf-b6c7-440b29bb8c4f").touch()
    monkeypatch.setattr(Path, "is_mount", lambda path: path == efivars)
    monkeypatch.setenv("NIX_REMOTE", "dummy://")
    monkeypatch.setattr(os, "geteuid", lambda: 0)
    monkeypatch.setattr("builtins.input", lambda _: "y")
    return profile


def test_generation_sources_survive_checkout_changes(generations, tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    clean = tmp_path / "clean"
    dirty = tmp_path / "dirty"
    for source in (clean, dirty):
        source.mkdir()
    revision = "0123456789abcdef"
    for system in (stark.ACTIVE, stark.PROFILE):
        (system / "stark-source").write_text(f"{revision}-dirty:sha256-abcdefghijklmnop")
        (system / "src").symlink_to(dirty)
    (stark.BOOTED / "stark-source").write_text(revision)
    (stark.BOOTED / "src").symlink_to(clean)
    Path("flake.nix").write_text("changed since rebuild")

    stark.print_generations(stark.generation_roles(*stark.system_generations()))
    output = capsys.readouterr().out
    assert f"Source (active/profile): 0123456789ab-dirty:abcdefghijkl {dirty}" in output
    assert f"Source (booted): 0123456789ab {clean}" in output


def test_kernel_status(generations, monkeypatch):
    monkeypatch.setattr(stark, "failed_units", lambda _: "none")
    for system in (stark.BOOTED, stark.ACTIVE):
        (system / "kernel-params").write_text("quiet")
    assert stark.health()["Kernel changes since boot"] == "unavailable"
    for part in ("kernel", "initrd", "kernel-modules"):
        (stark.ACTIVE / part).touch()
        (stark.BOOTED / part).symlink_to(stark.ACTIVE / part)
    assert stark.health()["Kernel changes since boot"] == "no"
    (stark.ACTIVE / "kernel-params").write_text("debug")
    assert stark.health()["Kernel changes since boot"] == "yes"


@pytest.mark.parametrize(("args", "pair"), [([], (4, 31)), (["4"], (3, 4))])
def test_preview_compares_selected_generation_across_gaps(generations, tmp_path, args, pair):
    with patch("subprocess.check_output", return_value="") as run:
        stark.dispatch(["diff", *args])
        assert run.call_args.args[0][-2:] == [tmp_path / str(n) for n in pair]


def test_prune_preserves_keep_count_across_sudo(profile):
    with (
        patch("os.geteuid", return_value=1000),
        patch("os.execv", side_effect=SystemExit) as sudo,
        pytest.raises(SystemExit),
    ):
        stark.dispatch(["prune", "6"])
    assert sudo.call_args.args[0] == "/run/wrappers/bin/sudo"
    assert sudo.call_args.args[1][-2:] == ["prune", "6"]


def test_prune_protects_booted_active_profile_and_newest(profile, tmp_path, monkeypatch):
    monkeypatch.setenv("PATH", str(tmp_path))
    with pytest.raises(ValueError, match="at least 5"):
        stark.prune(4)
    stark.dispatch(["prune"])
    targets = {link.resolve(strict=True) for link in profile.parent.glob("system-*-link")}
    assert targets == {tmp_path / str(n) for n in (1, 3, 31, 32, 33, 34, 35, 36)}
    assert (profile / "bin/switch-to-configuration.refreshed").exists()
    assert not (profile.parent / ".stark-prune").exists()


def test_prune_reports_interruption_even_when_nothing_remains_to_prune(profile):
    backup = profile.parent / ".stark-prune"
    backup.mkdir()
    for number in (2, 4):
        link = profile.parent / f"system-{number}-link"
        link.rename(backup / link.name)
    with pytest.raises(
        ValueError, match=r"\.stark-prune.*follow docs/recovery\.md#recover-an-interrupted-prune"
    ):
        stark.prune(5)
    assert {link.name for link in backup.iterdir()} == {"system-2-link", "system-4-link"}


@pytest.mark.parametrize("override", ["Default", "OneShot", "Preferred", None])
def test_prune_requires_clear_efi_selection(profile, override, monkeypatch):
    if override:
        name = f"LoaderEntry{override}-4a67b082-0a4c-41cf-b6c7-440b29bb8c4f"
        (stark.EFIVARS / name).write_bytes(b"opaque")
    else:
        monkeypatch.setattr(Path, "is_mount", lambda path: False)
    with pytest.raises(ValueError, match="EFI"):
        stark.prune(5)
    assert len(list(profile.parent.glob("system-*-link"))) == 10
    assert not (profile / "bin/switch-to-configuration.refreshed").exists()


def test_prune_rechecks_targets_after_confirmation(profile, tmp_path, monkeypatch):
    link = profile.parent / "system-2-link"

    def confirm(prompt):
        link.unlink()
        link.symlink_to(tmp_path / "4")
        return "y"

    monkeypatch.setattr("builtins.input", confirm)
    with pytest.raises(ValueError, match="Generations changed"):
        stark.prune(5)
    assert link.samefile(tmp_path / "4")
    assert not (profile / "bin/switch-to-configuration.refreshed").exists()


def test_failed_boot_refresh_keeps_systems_rooted_and_restores_links(profile, monkeypatch):
    monkeypatch.chdir(profile.parent)
    before = {link: link.resolve(strict=True) for link in Path().glob("system-*-link")}
    (profile / "bin/switch-to-configuration").write_text(
        """#!/bin/sh
        test ! -L system-2-link || exit 1
        test .stark-prune/system-2-link -ef ../2 || exit 2
        exit 7
        """
    )
    with pytest.raises(subprocess.CalledProcessError) as error:
        stark.prune(5)
    assert error.value.returncode == 7
    assert {link: link.resolve(strict=True) for link in before} == before
