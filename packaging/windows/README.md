# Windows developer preview

The Windows build uses MSYS2 UCRT64 to supply Python, GTK 4 and libadwaita.
It is a source/runtime bundle and requires MSYS2 and Java 21 on the target
machine. It is not a standalone installer.

1. Install MSYS2 and open its UCRT64 terminal.
2. Update MSYS2 with `pacman -Syu` (restart the terminal if requested).
3. Install the runtime with `pacman -S --needed mingw-w64-ucrt-x86_64-python mingw-w64-ucrt-x86_64-python-gobject mingw-w64-ucrt-x86_64-gtk4 mingw-w64-ucrt-x86_64-libadwaita mingw-w64-ucrt-x86_64-python-pip mingw-w64-ucrt-x86_64-python-requests mingw-w64-ucrt-x86_64-python-protobuf mingw-w64-ucrt-x86_64-python-cryptography mingw-w64-ucrt-x86_64-python-lxml mingw-w64-ucrt-x86_64-python-cffi mingw-w64-ucrt-x86_64-python-yaml mingw-w64-ucrt-x86_64-python-psutil mingw-w64-ucrt-x86_64-gcc`.
4. Install Java 21 and make `java` available on PATH for extensions.
5. Extract the release ZIP. From the UCRT64 terminal, run
   `bash packaging/windows/setup.sh`, then `bash packaging/windows/run.sh`
   from the extracted directory.

The bridge JAR is included in release bundles. For a source checkout, build it
with JDK 21 using `bridge/gradlew.bat jar` from Windows. WebKitGTK challenge
solving is unavailable without a compatible WebKitGTK runtime. Network sources
may require it. GTK, Python dependency wheels and extension conversion require
additional platform testing. The HTTP client falls back to requests when
curl_cffi is unavailable. A manual browser cookie dialog is available for
Windows challenges. Treat cookies as credentials and copy only from the
requested site. Windows Credential Manager is used when available.
