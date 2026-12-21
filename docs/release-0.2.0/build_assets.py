"""Reproduce the release review files from the pinned, unmodified program ZIP."""
import argparse
from email.parser import BytesParser
import gzip
from hashlib import sha256
import io
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

COMMIT = "82532fe8f84bed8ec131d56ea619717edd8c1513"
SOURCE = "c3625e4a06582f4526fc8c4f2059df97fe79b57cf5345d05d8aa370b000443cd"
MANIFEST = "b1c309467c57dab159c311d73c09bbdec5795c4635273ab29c2160862eb45bbe"
WHEEL = "botmenagerie-0.2.0-py3-none-any.whl"
SDIST = "botmenagerie-0.2.0.tar.gz"
WINDOWS = "BotMenagerie-0.2.0-Windows.zip"
HERE = Path(__file__).resolve().parent
EPOCH = 1797724800


def digest(data):
    return sha256(data).hexdigest()


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read_source(path):
    data = path.read_bytes()
    require(digest(data) == SOURCE, "Unexpected GitHub source archive")
    prefix = f"BotMenagerie-{COMMIT}/"
    with ZipFile(io.BytesIO(data)) as archive:
        files = {}
        for member in archive.infolist():
            require(member.filename.startswith(prefix), "Wrong archive root")
            name = member.filename[len(prefix):]
            if member.is_dir():
                continue
            require(name not in files and "\\" not in name and ":" not in name
                    and not set(name.split("/")) & {"", ".", ".."}, "Invalid source entry")
            files[name] = archive.read(member)
    require(digest(files["MANIFEST.sha256"]) == MANIFEST, "Manifest hash mismatch")
    listed = "".join(f"{digest(files[k])}  {k}\n" for k in sorted(files) if k != "MANIFEST.sha256")
    require(files["MANIFEST.sha256"] == listed.encode("utf-8"), "Source mismatch")
    return files


def zipped(files):
    out = io.BytesIO()
    with ZipFile(out, "w") as z:
        for name, data in sorted(files.items()):
            item = ZipInfo(name, (2026, 12, 20, 0, 0, 0))
            item.create_system = 3
            item.external_attr = 0o100644 << 16
            z.writestr(item, data, compress_type=ZIP_DEFLATED, compresslevel=9)
    return out.getvalue()


def verify_meta(data):
    meta = BytesParser().parsebytes(data, headersonly=True)
    require(meta["Name"] == "botmenagerie" and meta["Version"] == "0.2.0"
            and meta["License-Expression"] == "MIT" and "LICENSE" in meta.get_all("License-File", []),
            "Unexpected package metadata")


def source_dist(path, sources):
    # Normalize tar ownership and both gzip and tar timestamps. Keep file bytes.
    parts = {}
    with tarfile.open(path, "r:gz") as tar:
        for item in tar:
            if item.isdir():
                continue
            require(item.isfile() and item.name.startswith("botmenagerie-0.2.0/")
                    and ".." not in item.name.split("/") and item.name not in parts, "Invalid sdist")
            parts[item.name] = tar.extractfile(item).read()
    prefix = "botmenagerie-0.2.0/"
    verify_meta(parts[prefix + "PKG-INFO"])
    for name, content in sources.items():
        if name.startswith("src/botmenagerie/") or name in {"LICENSE", "pyproject.toml", "README.md"}:
            require(parts[prefix + name] == content, "Unexpected sdist content")
    output = io.BytesIO()
    with gzip.GzipFile(fileobj=output, mode="wb", filename="", mtime=0, compresslevel=9) as stream:
        with tarfile.open(fileobj=stream, mode="w", format=tarfile.PAX_FORMAT) as tar:
            for name, content in sorted(parts.items()):
                entry = tarfile.TarInfo(name)
                entry.size = len(content)
                entry.mode = 0o644
                entry.mtime = EPOCH
                tar.addfile(entry, io.BytesIO(content))
    return output.getvalue()


def build(sources, folder):
    for name, content in sources.items():
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    env = dict(os.environ, SOURCE_DATE_EPOCH=str(EPOCH), PYTHONHASHSEED="0", PIP_NO_INDEX="1",
               PYTHONDONTWRITEBYTECODE="1", PIP_CONFIG_FILE=os.devnull)
    subprocess.run([sys.executable, "-I", "-B", "-X", "utf8", "-m", "build", "--no-isolation"],
                   cwd=folder, env=env, check=True)
    dist = folder / "dist"
    sdist = source_dist(dist / SDIST, sources)
    with ZipFile(dist / WHEEL) as wheel:
        items = {name: wheel.read(name) for name in wheel.namelist()}
        require(len(items) == len(wheel.namelist()), "Duplicate wheel entry")
    meta = "botmenagerie-0.2.0.dist-info/"
    verify_meta(items[meta + "METADATA"])
    require(items[meta + "licenses/LICENSE"] == sources["LICENSE"], "Missing license")
    require({n: b for n, b in items.items() if not n.startswith(meta)} ==
            {n[4:]: b for n, b in sources.items() if n.startswith("src/botmenagerie/")},
            "Wheel sources differ")
    return zipped(items), sdist


def local(name):
    return (HERE / name).read_text(encoding="utf-8").encode("utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Choose a new output directory")
    sources = read_source(args.source)
    with tempfile.TemporaryDirectory() as work:
        wheel, sdist = build(sources, Path(work))
    install = local("install.py")
    require(install.count(b"@WHEEL_SHA256@") == 1, "Bad installer template")
    install = install.replace(b"@WHEEL_SHA256@", digest(wheel).encode("ascii"))
    files = {WHEEL: wheel, SDIST: sdist, "LICENSE": sources["LICENSE"], "NOTICE.txt": local("NOTICE.txt")}
    windows = {k: v for k, v in files.items() if k != SDIST}
    windows.update({"install.py": install, "START-HERE.txt": local("START-HERE.txt"),
                    "SOURCE.txt": f"{COMMIT}\n{SOURCE}  {COMMIT}.zip\n{digest(wheel)}  {WHEEL}\n".encode("ascii")})
    files[WINDOWS] = zipped(windows)
    files["SHA256SUMS"] = "".join(f"{digest(files[n])}  {n}\n" for n in sorted(files)).encode("ascii")
    args.output.mkdir()
    for name, data in sorted(files.items()):
        with (args.output / name).open("xb") as file:
            file.write(data)
        print(name, len(data), digest(data))


if __name__ == "__main__":
    main()
