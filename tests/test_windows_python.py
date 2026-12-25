from inkscape_mcp import platform_support


def test_windows_bundled_python_is_diagnostic_only(monkeypatch, tmp_path):
    monkeypatch.setattr(platform_support, "is_windows", lambda: True)
    binary = str(tmp_path / "inkscape.exe")
    monkeypatch.setattr(platform_support, "resolve_inkscape_binary", lambda: binary)
    runtime = platform_support.extension_interpreter("python")
    assert platform_support.bundled_python(binary) is None
    python = tmp_path / "python.exe"
    python.touch()
    assert platform_support.bundled_python(binary) == str(python)
    assert platform_support.bundled_python() == str(python)
    assert platform_support.extension_interpreter("python") == runtime
