"""Single source of truth for the public DPort Release attachment names."""
from __future__ import annotations

import json
import re
import sys


def release_asset_names(version: str) -> list[str]:
    value = version.removeprefix("v")
    if not re.fullmatch(r"\d+\.\d+\.\d+", value):
        raise ValueError(f"Invalid DPort version: {version}")
    exe = f"DPort-{value}.exe"
    names = [exe, f"{exe}.sha256"]
    # 7.0.3 is the bridge for all earlier clients that download the helper.
    if tuple(map(int, value.split("."))) < (7, 0, 4):
        names.extend(["DPort-Updater.exe", "DPort-Updater.exe.sha256"])
    return names


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Usage: release_assets.py <version>")
    print(json.dumps(release_asset_names(sys.argv[1])))
