#!/usr/bin/env python3
"""Build a reproducible OpenDeck ZIP with a single .sdPlugin root."""

import argparse
import json
from pathlib import Path
import stat
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "src" / "com.sbgplayer.local.sdPlugin"
PACKAGE_FILES = ("manifest.json", "de.json", "launch", "main.py")


def package(output: Path) -> Path:
    manifest = json.loads((PLUGIN / "manifest.json").read_text(encoding="utf-8"))
    output.mkdir(parents=True, exist_ok=True)
    artifact = output / f"SBG-Player-{manifest['Version']}.streamDeckPlugin"
    files = [PLUGIN / name for name in PACKAGE_FILES]
    files.extend((PLUGIN / "sbg").glob("*.py"))
    files.extend((PLUGIN / "inspector").glob("*.html"))
    files.extend((PLUGIN / "inspector").glob("*.css"))
    files.extend((PLUGIN / "inspector").glob("*.js"))
    files.extend((PLUGIN / "assets").glob("*.png"))

    members = [(path.relative_to(PLUGIN), path) for path in files]
    members.append((Path("LICENSE"), ROOT / "LICENSE"))

    with ZipFile(artifact, "w", compression=ZIP_DEFLATED, compresslevel=9) as archive:
        for name, path in sorted(members, key=lambda member: member[0].as_posix()):
            member = ZipInfo((Path(PLUGIN.name) / name).as_posix(), date_time=(2026, 1, 1, 0, 0, 0))
            member.create_system = 3
            mode = 0o755 if path.name == manifest["CodePathLin"] else 0o644
            member.external_attr = (stat.S_IFREG | mode) << 16
            archive.writestr(member, path.read_bytes(), compress_type=ZIP_DEFLATED, compresslevel=9)
    return artifact


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, default=ROOT / "dist")
    print(package(parser.parse_args().out_dir))
