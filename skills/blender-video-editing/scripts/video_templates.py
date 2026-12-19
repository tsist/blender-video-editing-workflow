"""Run the companion template CLI from an identified, pinned checkout (no Blender launch)."""
import hashlib
import os
from pathlib import Path
import runpy
import sys
import uuid

def main():
    chosen = os.environ.get("BLENDERCTL_ROOT")
    root = (Path(chosen).expanduser().resolve() if chosen
            else Path(__file__).resolve().parents[3])
    folder = root / "templates" / "video"
    pins = {"template_library.py":"e7f99628536bc46af0a9af85cf3cd5e0999326f45ddbff38a8614642bb3f6a1a",
            "cli.py":"d9d5311d9ba35dedd70ffbab9806e8ead7850ef5db2aae4005cbc4fd2344df80",
            "catalog.json":"474e8f0679f6bc8fb8ca2d6a7fe0a77f26c650caf111e5067e927f52110a467a"}
    for name, expected in pins.items():
        path = folder / name
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            raise SystemExit("Missing or mismatched template source: " + str(path) +
                             ". Set BLENDERCTL_ROOT to the matching public checkout.")
    if "template_library" in sys.modules:
        raise SystemExit("Template module was preloaded")
    prefix = folder / ("_absent_helper_pycache_" + uuid.uuid4().hex)
    if prefix.exists():
        raise SystemExit("Fresh bytecode namespace required")
    sys.dont_write_bytecode = True
    sys.pycache_prefix = str(prefix)
    sys.path.insert(0, str(folder))
    runpy.run_path(str(folder / "cli.py"), run_name="__main__")

if __name__ == "__main__":
    main()
