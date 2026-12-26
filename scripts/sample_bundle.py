"""Pack, verify and restore offline sample directories using a trusted SHA-256."""

import argparse
import hashlib
import os
from pathlib import Path, PureWindowsPath
import re
import shutil
import stat
import tempfile
import unicodedata
from zipfile import BadZipFile, ZIP_STORED, ZipFile, ZipInfo

if __package__:
    from .sample_info import open_sample
else:
    from sample_info import open_sample


BLOCK = 1024 * 1024


def transfer(source, target=None):
    digest = hashlib.sha256()
    for block in iter(lambda: source.read(BLOCK), b""):
        digest.update(block)
        if target is not None:
            target.write(block)
    return digest.hexdigest()


def validate_path(name, seen):
    parts = name.split("/")
    for part in parts:
        if (not part or part.endswith((".", " ")) or PureWindowsPath(part).is_reserved()
                or re.search(r'[<>:"\\|?*\x00-\x1f]', part)):
            raise ValueError(f"unsupported member name: {name!r}")
    key = unicodedata.normalize("NFC", name).casefold()
    if key in seen:
        raise ValueError(f"duplicate or ambiguous name: {name!r}")
    seen.add(key)


def bundle_entry(name, *, directory=False):
    # Pin the ZIP timestamp and creator platform so repacking preserves the digest.
    entry = ZipInfo(name + "/" if directory else name, (1980, 1, 1, 0, 0, 0))
    entry.create_system = 3
    entry.external_attr = (0o40775 << 16) | 0x10 if directory else 0o600 << 16
    return entry


def add_directory(archive, directory, prefix, seen):
    # Sort raw names because Windows paths compare case-insensitively.
    for path in sorted(directory.iterdir(), key=lambda child: child.name):
        name = prefix + path.name
        validate_path(name, seen)
        info = path.lstat()
        if getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError(f"unsupported link: {name!r}")
        if stat.S_ISDIR(info.st_mode):
            archive.writestr(bundle_entry(name, directory=True), b"")
            add_directory(archive, path, name + "/", seen)
        elif stat.S_ISREG(info.st_mode):
            with open_sample(path) as source, archive.open(bundle_entry(name), "w", force_zip64=True) as target:
                initial = os.fstat(source.fileno())
                if not os.path.samestat(info, initial):
                    raise ValueError(f"sample replaced: {name!r}")
                # Windows can report creation time via lstat and change time via
                # fstat. Compare ctime only between readings of the same handle.
                if (info.st_size, info.st_mtime_ns) != (initial.st_size, initial.st_mtime_ns):
                    raise ValueError(f"sample changed: {name!r}")
                shutil.copyfileobj(source, target, BLOCK)
                final = os.fstat(source.fileno())
                if (initial.st_size, initial.st_mtime_ns, initial.st_ctime_ns) != (
                    final.st_size, final.st_mtime_ns, final.st_ctime_ns
                ):
                    raise ValueError(f"sample changed: {name!r}")
        else:
            raise ValueError(f"expected a regular file or directory: {name!r}")


def pack(source, output):
    source = source.resolve(strict=True)
    if source == output.resolve() or source in output.resolve().parents:
        raise ValueError("bundle output must be outside the source directory")
    with tempfile.TemporaryDirectory(dir=output.parent) as staging:
        staged = Path(staging) / "bundle.zip"
        with ZipFile(staged, "w", compression=ZIP_STORED) as archive:
            add_directory(archive, source, "", set())
        # Exclusive creation also works on filesystems without hard links.
        with staged.open("rb") as stream, output.open("xb") as target:
            try:
                digest = transfer(stream, target)
                target.flush()
            except BaseException:
                target.close()
                output.unlink()
                raise
    return digest


def verify(source, expected, target=None):
    if not re.fullmatch(r"[0-9a-fA-F]{64}", expected):
        raise ValueError("expected a 64-digit SHA-256")
    with open_sample(source) as stream:
        actual = transfer(stream, target)
    if actual != expected.lower():
        raise ValueError(f"SHA-256 mismatch: expected {expected}, got {actual}")
    return actual


def unpack(archive, stage):
    seen = set()
    directories = {""}
    for info in archive.infolist():
        name = info.orig_filename
        directory = name.endswith("/")
        if directory:
            name = name[:-1]
        validate_path(name, seen)
        if name.rpartition("/")[0] not in directories:
            raise ValueError(f"missing parent directory: {name!r}")
        kind = stat.S_IFMT(info.external_attr >> 16)
        if kind not in (0, stat.S_IFDIR if directory else stat.S_IFREG):
            raise ValueError(f"unsupported entry type: {name!r}")
        if (info.compress_type != ZIP_STORED or info.compress_size != info.file_size
                or info.flag_bits & 1 or (directory and info.file_size)):
            raise ValueError(f"unsupported bundle entry: {name!r}")
        path = stage / name
        if directory:
            path.mkdir()
            directories.add(name)
        else:
            with archive.open(info) as source, path.open("xb") as target:
                shutil.copyfileobj(source, target, BLOCK)


def restore(source, destination, expected):
    if os.path.lexists(destination):
        raise FileExistsError(f"destination already exists: {destination}")
    with tempfile.TemporaryDirectory(dir=destination.parent) as staging:
        stage = Path(staging) / "files"
        stage.mkdir()
        with tempfile.TemporaryFile(dir=staging) as snapshot:
            verify(source, expected, snapshot)
            snapshot.seek(0)
            with ZipFile(snapshot) as archive:
                unpack(archive, stage)
        if os.name == "nt":
            stage.rename(destination)  # Windows rename refuses existing paths.
        else:
            destination.mkdir()
            try:
                stage.replace(destination)
            except OSError:
                destination.rmdir()
                raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("pack", help="write a new ZIP and print its SHA-256")
    create.add_argument("directory", type=Path)
    create.add_argument("bundle", type=Path)
    for command in ("verify", "restore"):
        action = commands.add_parser(command)
        action.add_argument("bundle", type=Path)
        if command == "restore":
            action.add_argument("destination", type=Path, help="new directory to create")
        action.add_argument("--sha256", required=True, help="trusted digest from pack")
    args = parser.parse_args()
    try:
        if args.command == "pack":
            print(pack(args.directory, args.bundle))
        elif args.command == "verify":
            print(verify(args.bundle, args.sha256))
        else:
            restore(args.bundle, args.destination, args.sha256)
    except (OSError, ValueError, BadZipFile) as error:
        parser.exit(1, f"{error}\n")
