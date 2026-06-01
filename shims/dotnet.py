"""RTK shim for the `dotnet` CLI.

Invoked via dotnet.cmd from VS Code's integrated terminal when the
workspace's terminal.integrated.env.windows.PATH prepends ./shims.

Behavior:
- `dotnet test ...`  -> `rtk test dotnet test ...`   (heavy compression)
- otherwise          -> `rtk dotnet ...`             (passthrough/light)

If rtk is not on PATH (e.g. someone forgot Phase 2), fall back to the
real dotnet so the developer experience does not break — but emit a
stderr warning so we notice in the experiment logs.

Exit code is propagated so build/test failures still register correctly.
"""

from __future__ import annotations

import shutil
import subprocess
import sys


def _find_real_dotnet() -> str | None:
    """Locate the real dotnet.exe, skipping our own shim directory."""
    shim_dir = sys.path[0].lower() if sys.path else ""
    for candidate in (
        r"C:\Program Files\dotnet\dotnet.exe",
        r"C:\Program Files (x86)\dotnet\dotnet.exe",
    ):
        try:
            with open(candidate, "rb"):
                return candidate
        except OSError:
            continue
    # PATH fallback (filter out anything under our shim folder)
    which = shutil.which("dotnet.exe")
    if which and shim_dir not in which.lower():
        return which
    return None


def main(argv: list[str]) -> int:
    args = argv[1:]

    if shutil.which("rtk") is None:
        real = _find_real_dotnet()
        if real is None:
            print("[shim] rtk not found and real dotnet not located", file=sys.stderr)
            return 127
        print("[shim] WARNING: rtk not on PATH; falling back to real dotnet", file=sys.stderr)
        return subprocess.run([real, *args], shell=False).returncode

    is_test = bool(args) and args[0] == "test"
    if is_test:
        cmd = ["rtk", "test", "dotnet", *args]
    else:
        cmd = ["rtk", "dotnet", *args]

    return subprocess.run(cmd, shell=False).returncode


if __name__ == "__main__":
    sys.exit(main(sys.argv))
