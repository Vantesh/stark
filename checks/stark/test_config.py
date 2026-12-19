import pytest

from modules.apps.stark import stark


def test_config_list_only_offers_installed_files(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    monkeypatch.setenv("NOCTALIA_STATE_HOME", str(tmp_path / "state"))
    stark.inspect_config(None, True)
    assert capsys.readouterr().out == ""
    (tmp_path / "fish").mkdir()
    (tmp_path / "fish/config.fish").write_text("set fish_greeting")
    stark.inspect_config(None, True)
    assert capsys.readouterr().out.splitlines() == ["fish"]
    with pytest.raises(SystemExit, match="No installed configuration"):
        stark.inspect_config("kitty", False)


def test_noctalia_config_shows_overrides_after_generated_settings(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    monkeypatch.setenv("NOCTALIA_STATE_HOME", str(tmp_path / "state"))
    for path, value in [
        ("noctalia/config.toml", "false"),
        ("state/noctalia/settings.toml", "true"),
    ]:
        file = tmp_path / path
        file.parent.mkdir(parents=True)
        file.write_text(f"enabled = {value}")
    stark.inspect_config("noctalia", False)
    output = capsys.readouterr().out
    assert output.index("enabled = false") < output.index("enabled = true")
