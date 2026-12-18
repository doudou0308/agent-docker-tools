"""Build the public Windows bootstrap ZIP from explicitly selected files."""
import hashlib
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

HERE = Path(__file__).resolve().parent
DIST = HERE.parent / "dist"
PYTHON = DIST / "windows-client-deps/python-3.14.11-embed-amd64.zip"
EXPECTED = "52b9775fe08eb7344068fb2ea161482cd78fdccbbe921603271cd60aaaec5964"
FILES = ("README.md", "sources.json", "model.py", "model.cmd", "LICENSE-Six-Modes.txt",
         "LICENSE-2.0.txt")


def build():
    if hashlib.sha256(PYTHON.read_bytes()).hexdigest() != EXPECTED:
        raise ValueError("Unexpected Python archive")
    target = DIST / "qwen4-windows-setup-v1.0.0.zip"
    with ZipFile(PYTHON) as source, ZipFile(target, "x", ZIP_DEFLATED) as out:
        for item in source.namelist():
            out.writestr("python/" + item, source.read(item))
        for name in FILES:
            out.write(HERE / name, name)
        out.write(HERE.parent / "LICENSE", "LICENSE")
    sha = hashlib.sha256(target.read_bytes()).hexdigest()
    target.with_suffix(".zip.sha256").write_text(f"{sha}  {target.name}\n", encoding="ascii")
    print(sha, target)


if __name__ == "__main__":
    build()
