# Platform work plan

## Ownership

| Track | Scope | Status |
|---|---|---|
| Runtime | GTK startup, UI and OS integration | Linux window smoke passed |
| Core | Shared data, extensions and JVM communication | UTF-8 handling audited |
| Delivery | Packaging, CI and release artifacts | Native runner checks configured |
| Integration | Review, regression tests and release readiness | Linux checks passed |

## Release gates

1. Run Python tests, Ruff and Gradle tests with isolated data.
2. Launch the GTK window on Linux and on the extracted Windows preview.
3. Require successful native Windows CI before publishing Windows artifacts.
4. Manually verify source search, reading, downloads, backups and tracking on
   both platforms. Test a clean Windows machine before declaring a standalone
   release ready.

The Windows preview requires MSYS2 and Java. A standalone installer and
automated browser challenge integration remain future work. CI configuration
alone does not establish Windows compatibility.
