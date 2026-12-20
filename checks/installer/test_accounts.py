import subprocess
from unittest.mock import Mock

import pytest


def test_login_name_rejects_root_and_overlong_names(installer):
    assert installer.seed.login_name("a" * 31) == "a" * 31
    with pytest.raises(ValueError, match="Invalid login name"):
        installer.seed.login_name("a" * 32)
    with pytest.raises(ValueError, match="Invalid login name"):
        installer.seed.login_name("root")


@pytest.fixture
def shadow(tmp_path):
    (tmp_path / "etc").mkdir()
    shadow = tmp_path / "etc/shadow"
    shadow.write_text("root:!:::::::\nalice:!:::::::\nservice:!:::::::\n")
    shadow.chmod(0o600)
    return shadow


def test_root_and_login_receive_separate_passwords(
    installer, tmp_path, shadow, monkeypatch, capsys
):
    prompts = []
    hashes = iter(["$6$salt$first", "$6$salt$second"])

    def passwd(args, **kwargs):
        prompts.append(capsys.readouterr().out)
        account = args[-1].split()[1]
        shadow.write_text(shadow.read_text().replace(f"{account}:!", f"{account}:{next(hashes)}"))

    monkeypatch.setattr(subprocess, "run", passwd)
    installer.seed.credentials(tmp_path, "alice")
    admin, login = prompts
    assert "Administrator password (root)" in admin
    assert "Login password (alice)" in login
    assert shadow.read_text().splitlines() == [
        "root:$6$salt$first:::::::",
        "alice:$6$salt$second:::::::",
        "service:!:::::::",
    ]


@pytest.mark.parametrize(
    "result,message", [("!", "Missing password"), ("$broken", "Invalid password hash")]
)
def test_passwd_success_requires_a_hash(installer, tmp_path, shadow, monkeypatch, result, message):
    def passwd(*args, **kwargs):
        shadow.write_text(shadow.read_text().replace("root:!", f"root:{result}"))

    monkeypatch.setattr(subprocess, "run", passwd)
    with pytest.raises(SystemExit, match=message):
        installer.seed.credentials(tmp_path, "alice")


def test_shadow_rejects_insecure_permissions(installer, tmp_path, shadow, monkeypatch):
    shadow.chmod(0o644)
    monkeypatch.setattr(subprocess, "run", Mock(side_effect=AssertionError("Unsafe passwd")))
    with pytest.raises(SystemExit, match="permissions"):
        installer.seed.credentials(tmp_path, "alice")


def test_persisted_identity_must_pass_boot_checks(installer, tmp_path):
    seed = installer.seed
    names = seed.STATE["requiredMutable"] + seed.STATE["requiredPersistent"]
    for name in names:
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("data")
    required = tmp_path / ".required"
    required.write_text("\n".join(names))
    with pytest.raises(SystemExit, match="Truncated"):
        seed.validate_identity(tmp_path)
    required.write_text("\n".join(names) + "\n")
    with pytest.raises(SystemExit, match="machine ID"):
        seed.validate_identity(tmp_path)
    (tmp_path / "etc/machine-id").write_text("a" * 32 + "\n")
    seed.validate_identity(tmp_path)
    required.write_text(required.read_text().replace("etc/shadow\n", ""))
    with pytest.raises(SystemExit, match=r"Invalid \.required"):
        seed.validate_identity(tmp_path)
    required.write_text("\n".join(names) + "\n")
    shadow = tmp_path / "etc/shadow"
    shadow.unlink()
    shadow.symlink_to("passwd")
    with pytest.raises(SystemExit, match="unsafe etc/shadow"):
        seed.validate_identity(tmp_path)
