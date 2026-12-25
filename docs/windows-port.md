# Windows port

The Windows and Linux builds share the Python application, GTK UI, SQLite schema,
source implementations and Kotlin bridge. Keep both in this repository and
publish platform-specific artifacts under the same release tag.

## Runtime requirements

- Windows x64 and an MSYS2 UCRT64 environment with Python, PyGObject, GTK 4
  and libadwaita. Use matching UCRT64 packages for the interpreter and GI
  libraries. MSYS2 provides
  [PyGObject](https://packages.msys2.org/packages/mingw-w64-ucrt-x86_64-python-gobject)
  and [libadwaita](https://packages.msys2.org/packages/mingw-w64-ucrt-x86_64-libadwaita).
- Python dependencies from requirements.txt. Some native packages may need
  MSYS2 packages instead of PyPI wheels. Do not mix a standard Windows Python
  installation with MSYS2 GI DLLs.
- Java 21 for the extension bridge. Build with the Gradle wrapper in bridge
  using JDK 21, or distribute the resulting JAR with the app. Set
  MIHON_JAVA_HOME to override Java discovery.
- Optional archive extraction tools for RAR and APK conversion, as required
  by the selected source and archive format.

## Development and verification

The Windows preview bundle can be built by the Windows CI workflow. For local
setup, follow [the preview instructions](../packaging/windows/README.md).
The bundle requires MSYS2 and Java and is not a standalone installer.

Windows uses the system browser as a manual challenge fallback. Users can
provide the requested site's Cookie header and browser User-Agent in the
dialog. Cookies are credentials and should only be copied from the requested
site. Windows Credential Manager is used when the keyring backend is available;
the existing database fallback applies when it is unavailable.

From a UCRT64 shell, install the matching GTK, libadwaita and Python GI
packages, then install the remaining Python dependencies in an environment
that can import the system GI bindings. Check imports before launching:

```sh
python -c 'import gi; gi.require_version("Gtk", "4.0"); gi.require_version("Adw", "1"); from gi.repository import Gtk, Adw'
(cd bridge && ./gradlew.bat test jar)
python run.py
```

Run `python -m pytest tests/ -q` in the same environment. The Gradle wrapper
can also be run from PowerShell with `bridge\\gradlew.bat`. Test library
persistence, a local CBZ, a source search, chapter downloads, backup/restore,
tracking credentials and bridge startup on an actual Windows machine.

## Remaining release gates

- Validate GTK/libadwaita rendering and dependencies on clean Windows x64.
- WebKitGTK challenge solving is Linux-specific. The Windows browser fallback
  requires manual cookie transfer and needs native verification.
- Validate installer runtime DLLs, GTK typelibs, icons, schemas and Java
  discovery on a machine without MSYS2 or Java installed.
- Test Windows notifications, credential storage, filesystem permissions,
  antivirus behavior and paths containing spaces and non-ASCII characters.
- Publish Windows artifacts only after native smoke tests and packaging checks
  pass. Linux Flatpak remains independently built.
