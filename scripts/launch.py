"""PyInstaller launcher: keeps the entry point importable from ``src/``."""

from diora.__main__ import main

if __name__ == "__main__":
    raise SystemExit(main())
