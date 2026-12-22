"""Installer source for the Windows ZIP. build_assets.py pins the wheel digest."""
import argparse
import hashlib
import os
from pathlib import Path
import subprocess
import sys

WHEEL = "botmenagerie-0.3.1-py3-none-any.whl"
SHA256 = "@WHEEL_SHA256@"
CHECK = """
from hashlib import sha256
from importlib.metadata import version
from pathlib import Path
import sys, zipfile
import botmenagerie as app
from botmenagerie import page_text, public_links, runtime, setup_wizard

root = Path(sys.prefix).resolve() / 'Lib' / 'site-packages'
package = root / 'botmenagerie'
if (Path(app.__file__).resolve().parent != package or
        Path(page_text.__file__).resolve() != package / 'page_text.py' or
        Path(public_links.__file__).resolve() != package / 'public_links.py' or
        Path(runtime.__file__).resolve() != package / 'runtime.py' or
        Path(setup_wizard.__file__).resolve() != package / 'setup_wizard.py' or
        version('botmenagerie') != '0.3.1' or app.__version__ != '0.3.1'):
    raise SystemExit('Unexpected installed path or version')
with zipfile.ZipFile(sys.argv[1]) as wheel:
    for name in wheel.namelist():
        if name.startswith('botmenagerie/') and not name.endswith('/'):
            if (root / name).read_bytes() != wheel.read(name):
                raise SystemExit('Installed content mismatch')
print('BotMenagerie', app.__version__, package)
for module in (page_text, setup_wizard):
    file = Path(module.__file__)
    print(file.name, sha256(file.read_bytes()).hexdigest())
"""


def main():
    parser = argparse.ArgumentParser(description="Install beside the previous environment. Stop the bot first.")
    parser.add_argument("mode", nargs="?", default="new", choices=("new", "upgrade", "reinstall"),
                        help="default: new (empty data folder only)")
    parser.add_argument("--wheelhouse", type=Path, help="use only trusted local dependency wheels")
    args = parser.parse_args()
    if os.name != "nt" or sys.version_info < (3, 11) or not sys.flags.isolated:
        parser.error("Use py -3.12 -I -B with a supported Python on Windows")
    source = Path(__file__).resolve().parent
    home = Path.cwd().resolve()
    wheel = source / WHEEL
    if home.is_relative_to(source) or source.is_relative_to(home):
        parser.error("Use separate, non-nested folders for the extracted ZIP and your data")
    if hashlib.sha256(wheel.read_bytes()).hexdigest() != SHA256:
        parser.error("Wheel SHA-256 mismatch. Stop and verify the original ZIP")
    if args.mode == "new":
        if any(home.iterdir()):
            parser.error("A new install requires an empty data folder")
    elif not (home / ".env").is_file():
        parser.error("Start in your existing data folder containing .env")
    target = home / (".venv-0.3.1-b" if args.mode == "reinstall" else ".venv-0.3.1")
    if os.path.lexists(target):
        parser.error("Target already exists. No files changed. Check the recovery guide")
    links = []
    if args.wheelhouse is not None:
        if not args.wheelhouse.is_dir():
            parser.error("Missing trusted dependency folder")
        links = ["--no-index", "--find-links", str(args.wheelhouse.resolve())]

    # Do not redirect installations through ambient pip target or prefix settings.
    env = dict(os.environ, PIP_CONFIG_FILE=os.devnull)
    target.mkdir()
    py = target / "Scripts" / "python.exe"
    cli = target / "Scripts" / "botmenagerie.exe"

    def run(*command):
        subprocess.run(command, check=True, env=env, stdin=subprocess.DEVNULL)

    run(sys.executable, "-I", "-B", "-m", "venv", target)
    pip = [py, "-I", "-B", "-m", "pip", "--isolated", "--require-virtualenv",
           "--disable-pip-version-check", "--no-cache-dir"]
    install = [*pip, "install", "--only-binary=:all:", "--no-user", *links]
    run(*install, "pip>=26.3.1")
    run(*install, wheel.as_uri() + "#sha256=" + SHA256)
    run(*pip, "check")
    run(py, "-I", "-B", "-c", CHECK, wheel)
    if args.mode == "new":
        run(cli, "init", "--apply")
    else:
        run(cli, "check")
    print("Ready. No bot started. Open settings from this folder with")
    print(r".\{}".format(target.name) + r"\Scripts\python.exe -m botmenagerie.setup_wizard gui")


if __name__ == "__main__":
    try:
        main()
    except (OSError, subprocess.CalledProcessError):
        raise SystemExit("Stopped. Do not start the new bot. Keep your previous environment and data.") from None
