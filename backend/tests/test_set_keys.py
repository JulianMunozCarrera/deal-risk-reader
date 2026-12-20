import importlib.util
import pathlib

PATH = pathlib.Path(__file__).resolve().parents[2] / "scripts" / "set_keys.py"
spec = importlib.util.spec_from_file_location("set_keys", PATH)
set_keys = importlib.util.module_from_spec(spec)
spec.loader.exec_module(set_keys)


def test_only_the_right_line_changes_and_nothing_is_printed(tmp_path, monkeypatch, capsys):
    env = tmp_path / ".env"
    env.write_text("# note\nAZURE_OPENAI_KEY=\nAZURE_SEARCH_KEY=old\nDAILY_LIMIT=100\n")
    monkeypatch.setattr(set_keys, "ENV", env)
    typed = iter([" SECRET1 ", "", "SECRET3"])
    monkeypatch.setattr(set_keys.getpass, "getpass", lambda label: next(typed))
    set_keys.main()
    lines = env.read_text().splitlines()
    assert lines[:4] == ["# note", "AZURE_OPENAI_KEY=SECRET1", "AZURE_SEARCH_KEY=old", "DAILY_LIMIT=100"]
    assert lines[4] == "AZURE_DOCINTEL_KEY=SECRET3"
    assert "SECRET" not in capsys.readouterr().out
