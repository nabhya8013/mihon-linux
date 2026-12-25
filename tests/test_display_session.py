from mihon.app import _has_display_session


def test_windows_native_desktop_does_not_require_x11():
    assert _has_display_session("win32", {})


def test_linux_requires_a_display_session():
    assert not _has_display_session("linux", {})
    assert _has_display_session("linux", {"WAYLAND_DISPLAY": "wayland-0"})
    assert _has_display_session("linux", {"DISPLAY": ":0"})
