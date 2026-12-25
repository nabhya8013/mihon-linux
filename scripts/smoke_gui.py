"""Launch the real GTK application with disposable data and check its window."""
import os
from pathlib import Path
import sys
import tempfile


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def main():
    with tempfile.TemporaryDirectory(prefix="mihon-gui-smoke-", ignore_cleanup_errors=True) as data:
        os.environ["XDG_DATA_HOME"] = data
        from mihon.app import MihonApp, _has_display_session
        from gi.repository import GLib, Gtk

        if not _has_display_session() or not Gtk.init_check():
            print("GTK display unavailable", file=sys.stderr)
            return 1

        app = MihonApp()
        result = {"visible": False}

        def check_window():
            result["visible"] = any(window.get_visible() for window in app.get_windows())
            app.quit()
            return False

        GLib.timeout_add(1500, check_window)
        status = app.run([sys.argv[0]])
        if not result["visible"]:
            print("Main window did not become visible", file=sys.stderr)
            return 1
        return status


if __name__ == "__main__":
    sys.exit(main())
