"""Create ``Diora.lnk`` in the project root, pointing at the built exe.

The shortcut's working directory is the project root, so the packaged app finds
the shared ``data/`` folder (same files as the development run).
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

PS_TEMPLATE = """
$shell = New-Object -ComObject WScript.Shell
$shortcut = $shell.CreateShortcut('{link}')
$shortcut.TargetPath = '{target}'
$shortcut.WorkingDirectory = '{workdir}'
$shortcut.IconLocation = '{icon}'
$shortcut.Description = 'Diora - lecteur YouTube sans publicite'
$shortcut.Save()
"""


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    target = root / "dist" / "Diora" / "Diora.exe"
    if not target.is_file():
        print(f"[shortcut] missing {target}; build first", file=sys.stderr)
        return 1

    icon = root / "assets" / "icon.ico"
    link = root / "Diora.lnk"
    script = PS_TEMPLATE.format(
        link=str(link).replace("'", "''"),
        target=str(target).replace("'", "''"),
        workdir=str(root).replace("'", "''"),
        icon=str(icon).replace("'", "''"),
    )
    completed = subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", script],
        capture_output=True,
        text=True,
    )
    if completed.returncode != 0:
        print(completed.stderr or completed.stdout, file=sys.stderr)
        return 1
    print(f"[shortcut] created {link}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
