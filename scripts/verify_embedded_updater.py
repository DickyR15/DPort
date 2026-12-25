"""Prepare the helper checksum and verify its exact bytes inside the frozen main EXE."""
from __future__ import annotations

import hashlib
import sys
from pathlib import Path


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def prepare(helper: Path) -> None:
    content = helper.read_bytes()
    if not content or content[:2] != b"MZ":
        raise RuntimeError("Standalone updater is not a Windows executable")
    helper.with_name(helper.name + ".sha256").write_text(
        digest(content) + "\n", encoding="ascii"
    )


def verify(main_exe: Path, helper: Path) -> None:
    from PyInstaller.archive.readers import CArchiveReader

    archive = CArchiveReader(str(main_exe))
    names = {name.replace("\\", "/"): name for name in archive.toc}
    exe_key = "dport_updater/DPort-Updater.exe"
    sha_key = exe_key + ".sha256"
    if exe_key not in names or sha_key not in names:
        raise RuntimeError("Embedded updater or checksum missing from executable")
    embedded = archive.extract(names[exe_key])
    expected = archive.extract(names[sha_key]).decode("ascii").strip()
    standalone = helper.read_bytes()
    standalone_sha = helper.with_name(helper.name + ".sha256").read_text(
        encoding="ascii"
    ).strip()
    if not embedded or embedded != standalone or digest(embedded) != expected or expected != standalone_sha:
        raise RuntimeError("Embedded updater bytes or SHA-256 do not match standalone updater")
    print("DPORT_EMBEDDED_UPDATER_SHA256_OK:", expected)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "prepare":
        prepare(Path(sys.argv[2]))
    elif len(sys.argv) == 4 and sys.argv[1] == "verify":
        verify(Path(sys.argv[2]), Path(sys.argv[3]))
    else:
        raise SystemExit("Usage: verify_embedded_updater.py prepare <helper> | verify <main> <helper>")
