"""Create a Windows source/runtime bundle after building the bridge."""
from pathlib import Path
import sys
import zipfile

root = Path(__file__).resolve().parents[2]
output = Path(sys.argv[1]) if len(sys.argv) > 1 else root / "mihon-windows-preview.zip"
jar = root / "bridge/build/libs/mihon-bridge-1.0-SNAPSHOT.jar"
if not jar.is_file():
    raise SystemExit(f"Missing bridge JAR: {jar}")
files = [root / "run.py", root / "requirements.txt", root / "LICENSE", root / "NOTICE", jar]
for directory, pattern in [("mihon", "*.py"), ("packaging/windows", "*")]:
    files.extend(p for p in (root / directory).rglob(pattern) if p.is_file())
with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
    for path in sorted(set(files)):
        archive.write(path, path.relative_to(root))
print(output)
