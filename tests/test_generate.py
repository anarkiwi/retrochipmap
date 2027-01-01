"""The generated modules are what the machine files say."""

from tools import generate


def test_generated_modules_are_current(capsys):
    assert generate.main(["--check"]) == 0, capsys.readouterr().out


def test_stale_module(tmp_path, monkeypatch, capsys):
    path = tmp_path / "x.py"
    monkeypatch.setattr(generate, "ROOT", tmp_path)
    monkeypatch.setattr(generate, "outputs", lambda: {path: "X = 1\n"})
    assert generate.main(["--check"]) == 1 and not path.exists()
    assert generate.main([]) == 0 and path.read_text() == "X = 1\n"
    assert "stale x.py" in capsys.readouterr().out
