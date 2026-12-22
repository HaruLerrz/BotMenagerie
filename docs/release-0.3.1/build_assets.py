"""Reproduce the release review files from the pinned, unmodified program ZIP."""
import argparse
from base64 import urlsafe_b64encode
import csv
from email.parser import BytesParser
import gzip
from hashlib import sha256
import io
import os
from pathlib import Path
import re
import subprocess
import sys
import tarfile
import tempfile
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

WHEEL = "botmenagerie-0.3.1-py3-none-any.whl"
SDIST = "botmenagerie-0.3.1.tar.gz"
WINDOWS = "BotMenagerie-0.3.1-Windows.zip"
HERE = Path(__file__).resolve().parent
EPOCH = 1797897600


def digest(data):
    return sha256(data).hexdigest()


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read_source(path, commit, archive_hash, manifest_hash):
    data = path.read_bytes()
    require(digest(data) == archive_hash, "Unexpected GitHub source archive")
    prefix = f"BotMenagerie-{commit}/"
    with ZipFile(io.BytesIO(data)) as archive:
        require(archive.comment == commit.encode("ascii"), "Source commit mismatch")
        files = {}
        seen = set()
        for member in archive.infolist():
            require(member.filename.startswith(prefix), "Wrong archive root")
            name = member.filename[len(prefix):]
            if member.is_dir():
                continue
            require(name.casefold() not in seen and "\\" not in name and ":" not in name
                    and not set(name.split("/")) & {"", ".", ".."}, "Invalid source entry")
            seen.add(name.casefold())
            files[name] = archive.read(member)
    require(digest(files["MANIFEST.sha256"]) == manifest_hash, "Manifest hash mismatch")
    listed = "".join(f"{digest(files[k])}  {k}\n" for k in sorted(files) if k != "MANIFEST.sha256")
    require(files["MANIFEST.sha256"] == listed.encode("utf-8"), "Source mismatch")
    for filename in ("build_assets.py", "install.py", "START-HERE.txt", "NOTICE.txt"):
        require(local(filename) == files["docs/release-0.3.1/" + filename],
                f"Local template or builder differs from source: {filename}")
    return files


def zipped(files):
    out = io.BytesIO()
    with ZipFile(out, "w") as z:
        for name, data in sorted(files.items()):
            item = ZipInfo(name, (2026, 12, 22, 0, 0, 0))
            item.create_system = 3
            item.external_attr = 0o100644 << 16
            z.writestr(item, data, compress_type=ZIP_DEFLATED, compresslevel=9)
    return out.getvalue()


def verify_meta(data):
    meta = BytesParser().parsebytes(data, headersonly=True)
    require(meta["Name"] == "botmenagerie" and meta["Version"] == "0.3.1"
            and meta["License-Expression"] == "MIT" and "LICENSE" in meta.get_all("License-File", []),
            "Unexpected package metadata")


def source_dist(path, sources):
    # Normalize tar ownership and both gzip and tar timestamps. Keep file bytes.
    parts = {}
    with tarfile.open(path, "r:gz") as tar:
        for item in tar:
            if item.isdir():
                continue
            require(item.isfile() and item.name.startswith("botmenagerie-0.3.1/")
                    and ".." not in item.name.split("/") and item.name not in parts, "Invalid sdist")
            parts[item.name] = tar.extractfile(item).read()
    prefix = "botmenagerie-0.3.1/"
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


def verify_record(items, record):
    entries = list(csv.reader(io.StringIO(items[record].decode("utf-8"))))
    require(len(entries) == len(items) and {r[0] for r in entries} == set(items),
            "Unexpected RECORD inventory")
    for name, signature, size in entries:
        if name == record:
            require(signature == size == "", "Invalid RECORD self-entry")
            continue
        content = items[name]
        encoded = urlsafe_b64encode(sha256(content).digest()).rstrip(b"=").decode("ascii")
        require(signature == "sha256=" + encoded and size == str(len(content)),
                f"RECORD mismatch: {name}")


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
    meta = "botmenagerie-0.3.1.dist-info/"
    verify_record(items, meta + "RECORD")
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
    parser.add_argument("--commit", required=True, help="full Git commit from the release page")
    parser.add_argument("--source-sha256", required=True, help="SHA-256 of the commit ZIP")
    parser.add_argument("--manifest-sha256", required=True, help="SHA-256 of MANIFEST.sha256")
    args = parser.parse_args()
    if not re.fullmatch("[0-9a-f]{40}", args.commit) or not all(
            re.fullmatch("[0-9a-f]{64}", value)
            for value in (args.source_sha256, args.manifest_sha256)):
        parser.error("Expected a full lowercase commit and two lowercase SHA-256 values")
    if args.output.exists():
        parser.error("Choose a new output directory")
    sources = read_source(args.source, args.commit, args.source_sha256, args.manifest_sha256)

    def template(name):
        return sources["docs/release-0.3.1/" + name]

    with tempfile.TemporaryDirectory() as work:
        wheel, sdist = build(sources, Path(work))
    install = template("install.py")
    require(install.count(b"@WHEEL_SHA256@") == 1, "Bad installer template")
    install = install.replace(b"@WHEEL_SHA256@", digest(wheel).encode("ascii"))
    files = {WHEEL: wheel, SDIST: sdist, "LICENSE": sources["LICENSE"], "NOTICE.txt": template("NOTICE.txt")}
    windows = {k: v for k, v in files.items() if k != SDIST}
    windows.update({"install.py": install, "START-HERE.txt": template("START-HERE.txt"),
                    "SOURCE.txt": (f"{args.commit}\n{args.source_sha256}  {args.commit}.zip\n"
                                   f"{args.manifest_sha256}  MANIFEST.sha256\n"
                                   f"{digest(wheel)}  {WHEEL}\n").encode("ascii")})
    files[WINDOWS] = zipped(windows)
    files["SHA256SUMS"] = "".join(f"{digest(files[n])}  {n}\n" for n in sorted(files)).encode("ascii")
    args.output.mkdir()
    for name, data in sorted(files.items()):
        with (args.output / name).open("xb") as file:
            file.write(data)
        print(name, len(data), digest(data))


if __name__ == "__main__":
    main()
