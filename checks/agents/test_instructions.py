import os
from stat import S_IMODE, ST_GID

import pytest

from modules.system.agents.instructions import update


def test_storage_policy_preserves_local_instructions(tmp_path):
    policy = tmp_path / "policy"
    instructions = tmp_path / "AGENTS.md"
    instructions.write_text("Local instructions")
    groups = set(os.getgroups()) - {instructions.stat().st_gid}
    if groups:
        os.chown(instructions, -1, groups.pop())
    gid = instructions.stat().st_gid
    instructions.chmod(0o640)
    for text in ("first", "updated"):
        policy.write_text(text)
        update(instructions, policy, True, "mv")
        assert instructions.stat().st_gid == gid
        assert S_IMODE(instructions.stat().st_mode) == 0o640
    assert "updated" in instructions.read_text()
    update(instructions, policy, False, "mv")
    assert instructions.stat().st_gid == gid
    assert S_IMODE(instructions.stat().st_mode) == 0o640
    assert instructions.read_text() == "Local instructions"
    instructions.write_text("Local instructions\n<!-- stark:storage -->")
    with pytest.raises(SystemExit, match="malformed"):
        update(instructions, policy, True, "mv")


def test_group_change_denied_leaves_only_original_files(tmp_path, monkeypatch):
    policy = tmp_path / "policy"
    policy.write_text("policy")
    instructions = tmp_path / "AGENTS.md"
    instructions.write_text("Local instructions")
    instructions.chmod(0o640)

    def different_group(fd):
        fields = list(os.fstat(fd))
        fields[ST_GID] += 1
        return os.stat_result(fields)

    def deny(fd, uid, gid):
        assert (uid, gid) == (-1, instructions.stat().st_gid)
        assert os.fstat(fd).st_mode & 0o077 == 0
        raise PermissionError

    monkeypatch.setattr("modules.system.agents.instructions.fstat", different_group)
    monkeypatch.setattr("modules.system.agents.instructions.fchown", deny)
    with pytest.raises(PermissionError):
        update(instructions, policy, True, "mv")
    assert instructions.read_text() == "Local instructions"
    assert set(tmp_path.iterdir()) == {policy, instructions}
