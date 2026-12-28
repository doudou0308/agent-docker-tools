"""Assemble the portable Windows client for the local model API."""

import argparse
import json
import os
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory
from zipfile import BadZipFile, ZipFile

if __package__:
    from .verify_windows_bundle import CLIENT_FILES, EXPECTED, MANIFEST, PYTHON_FILES, sha256_file
else:
    from verify_windows_bundle import CLIENT_FILES, EXPECTED, MANIFEST, PYTHON_FILES, sha256_file


ROOT = Path(__file__).resolve().parents[1]
PYTHON_ARCHIVE = "python-3.14.11-embed-amd64.zip"
PYTHON_SHA256 = "52b9775fe08eb7344068fb2ea161482cd78fdccbbe921603271cd60aaaec5964"
PYTHON_URL = "https://www.python.org/ftp/python/3.14.11/" + PYTHON_ARCHIVE


def build(source, output):
    if os.path.lexists(output):
        raise FileExistsError(f"Output directory already exists: {output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".adt-windows-", dir=output.parent) as temporary:
        # Work from one verified copy even if the downloaded source is replaced.
        python_archive = Path(temporary) / PYTHON_ARCHIVE
        copyfile(source / PYTHON_ARCHIVE, python_archive)
        if sha256_file(python_archive) != PYTHON_SHA256:
            raise ValueError(f"Source SHA-256 mismatch: {PYTHON_ARCHIVE}")
        stage = Path(temporary) / "bundle"
        stage.mkdir()
        with ZipFile(python_archive) as archive:
            archive.extractall(stage / "python", members=PYTHON_FILES)
        sources = [{"file": PYTHON_ARCHIVE, "bytes": python_archive.stat().st_size,
                    "sha256": PYTHON_SHA256, "url": PYTHON_URL}]
        (stage / "SOURCES.json").write_text(json.dumps(sources, indent=2) + "\n", encoding="utf-8")
        for name in CLIENT_FILES:
            target = stage / name
            target.parent.mkdir(parents=True, exist_ok=True)
            copyfile(ROOT / name, target)
        copyfile(ROOT / "docs" / "windows-offline-bundle.md", stage / "README.md")
        python_config = stage / "python" / "python314._pth"
        python_config.write_text(python_config.read_text(encoding="utf-8").rstrip() + "\n..\\scripts\n",
                                 encoding="utf-8")
        write_launchers(stage)
        write_example(stage)
        lines = (f"{sha256_file(stage / name)}  {name}\n" for name in sorted(EXPECTED))
        (stage / MANIFEST).write_bytes("".join(lines).encode("ascii"))
        stage.rename(output)
    return len(EXPECTED)


def write_launchers(stage):
    for name, script, arguments in (
        ("analyze.cmd", "analyze_offline.py", "%*"),
        ("benchmark.cmd", "benchmark_offline.py", "%*"),
        ("sample-info.cmd", "sample_info.py", "%*"),
        ("compare-manifests.cmd", "compare_manifests.py", "%*"),
        ("manifest-history.cmd", "manifest_history.py", "%*"),
        ("open-ui.cmd", "offline_ui.py", '--workspace "%~dp0examples" %*'),
        ("verify.cmd", "verify_windows_bundle.py", '"%~dp0."'),
    ):
        (stage / name).write_bytes((
            "@echo off\r\nsetlocal DisableDelayedExpansion\r\n"
            f'"%~dp0python\\python.exe" -B "%~dp0scripts\\{script}" {arguments}\r\n'
            "exit /b %errorlevel%\r\n"
        ).encode("ascii"))


def write_example(stage):
    examples = stage / "examples"
    examples.mkdir(exist_ok=True)
    (examples / "problem.txt").write_text(
        "给定附件 transfer.log，请判断哪条记录显示预期校验值与观察值不同，并列出可核查的依据。\n",
        encoding="utf-8",
    )
    (examples / "transfer.log").write_text(
        "12:04 intro.txt expected=5f9a observed=5f9a\n"
        "12:05 notes.txt expected=71ab observed=29ff\n"
        "所列校验值是前四位，原始文件未提供。\n",
        encoding="utf-8",
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="new output directory")
    parser.add_argument("--source", type=Path, default=ROOT / "dist" / "windows-client-deps")
    args = parser.parse_args()
    try:
        print(f"Packaged {build(args.source, args.output)} files.")
    except (BadZipFile, KeyError, OSError, ValueError) as error:
        parser.exit(1, f"Bundle build failed: {error}\n")


if __name__ == "__main__":
    main()
