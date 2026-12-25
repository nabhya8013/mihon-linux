from pathlib import Path

from mihon.core.platform_paths import find_java, user_data_dir


def test_linux_data_path_preserves_existing_location():
    assert user_data_dir("linux", {}, "/home/user") == Path("/home/user/.local/share/mihon-linux")
    assert user_data_dir("linux", {"XDG_DATA_HOME": "/data"}, "/home/user") == Path("/data/mihon-linux")


def test_windows_data_path_uses_local_appdata():
    assert user_data_dir("win32", {"LOCALAPPDATA": "/local"}, "/home/user") == Path("/local/mihon-linux")
    assert user_data_dir("win32", {}, "/home/user") == Path("/home/user/AppData/Local/mihon-linux")


def test_java_home_precedence(tmp_path):
    home = tmp_path / "jdk"
    (home / "bin").mkdir(parents=True)
    java = home / "bin" / "java.exe"
    java.touch()
    assert find_java({"MIHON_JAVA_HOME": str(home)}, "win32") == str(java)


def test_java_falls_back_to_path(monkeypatch):
    monkeypatch.setattr("mihon.core.platform_paths.shutil.which", lambda name, path: f"{path}/{name}")
    assert find_java({"PATH": "/custom"}, "linux") == "/custom/java"
