import json
import os
import shlex
import subprocess
from pathlib import Path

import pytest

from installer.hosts import valid_host


def commit(installer, message):
    installer.run(
        "git",
        "-c",
        "user.email=test@example.org",
        "-c",
        "user.name=Test",
        "commit",
        "-qam",
        message,
    )


def write_host(host):
    host.mkdir(parents=True)
    for name in ("default.nix", "hardware.nix"):
        (host / name).write_text("{}\n")


def test_host_discovery_requires_a_complete_local_host(tmp_path):
    host = tmp_path / "atlas"
    write_host(host)
    assert valid_host(host)
    policy = host / "persist.json"
    policy.symlink_to("absent")
    assert not valid_host(host)
    policy.unlink()
    policy.mkdir()
    assert not valid_host(host)
    policy.rmdir()
    policy.write_text("{}")
    assert valid_host(host)
    (tmp_path / "link").symlink_to(host)
    assert not valid_host(tmp_path / "link")
    (host / "hardware.nix").unlink()
    assert not valid_host(host)
    (host / "hardware.nix").symlink_to("default.nix")
    assert not valid_host(host)


@pytest.fixture
def saved_host(installer, tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    repo.mkdir()
    monkeypatch.chdir(repo)
    for name in installer.seed.output("git", "rev-parse", "--local-env-vars").split():
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", "/dev/null")
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    installer.run("git", "init", "-qb", "main")
    saved = Path("hosts/orion")
    write_host(saved)
    Path("identity.nix").write_text("{}")
    Path(".gitignore").write_text("*.ignored\n")
    installer.run("git", "add", ".")
    commit(installer, "main")

    # Like a Git-backed flake, include tracked files with their working-tree contents.
    real_output = installer.seed.output

    def output(*args):
        if args[0] == "nix":
            archive = tmp_path / "archive"
            if args[-1] == ".":
                for name in real_output("git", "ls-files").splitlines():
                    target = archive / name
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(Path(name).read_bytes())
                return json.dumps({"path": str(archive)})
            return json.dumps({"path": str(args[-1])})
        return real_output(*args)

    monkeypatch.setattr(installer.seed, "output", output)
    return saved


@pytest.mark.parametrize("change", ["modified", "staged", "untracked", "advanced"])
def test_checkout_rejects_selected_host_changes(installer, saved_host, change, monkeypatch):
    name = "extra.nix" if change == "untracked" else "hardware.nix"
    if change == "advanced":
        run = installer.run

        def advance(*args):
            run(*args)
            if args[1] == "clone":
                (saved_host / name).write_text("changed")
                commit(installer, "advance")

        monkeypatch.setattr(installer, "run", advance)
    else:
        (saved_host / name).write_text("changed")
    if change == "staged":
        installer.run("git", "add", saved_host)
    with (
        pytest.raises(ValueError, match=r"hosts/orion (differs|has untracked files)"),
        installer.checkout_archive(saved_host),
    ):
        pytest.fail("Archived a different host")


def test_checkout_accepts_unrelated_and_ignored_changes(installer, saved_host):
    (saved_host / "local.ignored").touch()
    Path(".gitignore").write_text("*.ignored\n*.tmp\n")
    with installer.checkout_archive(saved_host) as (_, clone, added):
        assert not added
        assert valid_host(clone / saved_host)


def test_install_rejects_changed_identity(installer, saved_host, monkeypatch):
    monkeypatch.setattr(installer, "ROOT", Path.cwd())
    monkeypatch.setattr("sys.argv", ["install", "--host", saved_host.name])
    monkeypatch.setattr(installer, "check_install_prerequisites", lambda: None)
    Path("identity.nix").write_text('{ login = "sam"; }')
    with pytest.raises(ValueError, match=r"identity\.nix"):
        installer.main()


@pytest.fixture
def hardware(installer, saved_host, monkeypatch):
    output = installer.seed.output

    def generate(*args):
        if args[0] == "nixos-generate-config":
            return "{ boot.initrd.availableKernelModules = [ ]; }"
        if args[0] == "nix":
            return "26.11"
        return output(*args)

    monkeypatch.setattr(installer.seed, "output", generate)


def test_select_host(installer, hardware, monkeypatch):
    answers = iter(["1", "n", "friday", "2", "2", "0"])
    monkeypatch.setattr("builtins.input", lambda _: next(answers))
    hosts = installer.saved_hosts()
    assert installer.choose_host(hosts) == "orion"
    assert installer.choose_host(hosts) == "friday"
    config = Path("hosts/friday/default.nix").read_text()
    assert "../../modules/desktop" not in config
    assert "AllowHibernation = true;" in config
    with pytest.raises(ValueError, match="Invalid host"):
        installer.choose_host(hosts)


def test_generate_host_stops_before_installation(installer, hardware, monkeypatch, capsys):
    monkeypatch.setattr(installer, "ROOT", Path.cwd())
    monkeypatch.setattr("sys.argv", ["install", "--generate", "atlas"])
    monkeypatch.setattr(
        installer, "check_install_prerequisites", lambda: pytest.fail("Started installation")
    )
    installer.main()
    assert "nix run . -- --local . --host atlas" in capsys.readouterr().out
    assert installer.seed.output("git", "ls-files", "hosts/atlas").splitlines() == [
        "hosts/atlas/default.nix",
        "hosts/atlas/hardware.nix",
        "hosts/atlas/persist.json",
    ]
    assert valid_host(Path("hosts/atlas"))
    config = Path("hosts/atlas/default.nix").read_text()
    assert "../../modules/desktop" in config
    assert "AllowHibernation" not in config
    assert json.loads(Path("hosts/atlas/persist.json").read_text()) == {
        "directories": {},
        "files": {},
    }


def test_checkout_uses_main_plus_new_host_and_never_overwrites(
    installer, saved_host, tmp_path, monkeypatch
):
    (saved_host / "default.nix").write_text("uncommitted")
    Path("private").touch()
    with pytest.raises(ValueError, match="Host already exists"):
        installer.create_host("orion")

    new = Path("hosts/atlas")
    write_host(new)
    installer.run("git", "add", "-N", new)
    policy = new / "persist.json"
    policy.write_text('{"directories":{},"files":{".config/example":"0600"}}')
    with pytest.raises(ValueError, match="untracked"), installer.checkout_archive(new):
        pytest.fail("Accepted an incomplete host archive")
    Path(".git/info/exclude").write_text("persist.json\n")
    with pytest.raises(ValueError, match=r"persist\.json"), installer.checkout_archive(new):
        pytest.fail("Installed an ignored policy")
    installer.run("git", "add", "-f", "-N", policy)
    popen = subprocess.Popen

    def extract(args, **kwargs):
        shell = shlex.split(args[-1])
        return popen(
            shell[shell.index("bash") :], env=os.environ | {"HOME": str(tmp_path)}, **kwargs
        )

    with installer.checkout_archive(new) as (source, clone, added):
        assert added
        assert (source / policy).read_bytes() == policy.read_bytes()
        monkeypatch.setattr(subprocess, "Popen", extract)
        checkout = tmp_path / "Projects/stark"
        checkout.parent.mkdir()
        installer.deliver_checkout("/target", "alice", clone, checkout)
        assert (checkout / saved_host / "default.nix").read_text() == "{}\n"
        assert valid_host(checkout / new)
        assert (checkout / policy).read_bytes() == policy.read_bytes()
        assert not (checkout / "private").exists()
        (checkout / "keep").touch()
        with pytest.raises(subprocess.CalledProcessError):
            installer.deliver_checkout("/target", "alice", clone, checkout)
        assert (checkout / "keep").exists()
        checkout.parent.rename(tmp_path / "saved")
        outside = tmp_path / "elsewhere"
        outside.mkdir()
        checkout.parent.symlink_to(outside)
        # The receiver may reject the path before the archive finishes streaming.
        with pytest.raises((subprocess.CalledProcessError, BrokenPipeError)):
            installer.deliver_checkout("/target", "alice", clone, checkout)
        assert not (outside / "stark").exists()
