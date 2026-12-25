# Repository collaboration

## Platform scope

Maintain Linux and Windows in one repository. Keep shared behavior in
`mihon/core` and `mihon/extensions`; isolate OS integration behind platform
helpers. Preserve existing Linux data locations and backup compatibility.

## Parallel work

For multi-agent work, assign separate ownership before editing.

- Runtime and UI owns `mihon/app.py` and `mihon/ui`.
- Core owns `mihon/core` and `mihon/extensions`.
- Delivery owns `.github/workflows` and `packaging`.
- The coordinating agent owns integration, documentation and final verification.

Coordinate changes to shared interfaces before editing another owner's files.
Report tests run, remaining risks and files changed to the coordinator.
Avoid resetting, cleaning or overwriting existing work.

## Verification

Run Python tests with isolated data directories and run the bridge tests with
JDK 21. Run Ruff using the CI selectors. Verify Windows changes on a native
Windows runner and Linux changes on Linux. Report unavailable checks explicitly.
Never use the user's library for tests. Keep release publication separate from
local verification.

Gradle compiles `bridge/src`. Existing `bridge/bin` changes must be preserved
and reviewed against the source tree before changing either location.
