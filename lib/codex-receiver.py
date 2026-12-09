"""Admit a complete receiver kit to the upstream standalone release layout."""

import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import platform
import re
import shutil
import stat
import sys
import tarfile
import tempfile


TARGETS = {("Darwin", "arm64"): "aarch64-apple-darwin",
           ("Linux", "x86_64"): "x86_64-unknown-linux-musl"}
DIRS = {"bin", "codex-path", "codex-resources"}
RECEIPT = ".dev-server-files.json"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(stream):
    checksum = hashlib.sha256()
    for chunk in iter(lambda: stream.read(1024 * 1024), b""):
        checksum.update(chunk)
    return checksum.hexdigest()


def pin(home):
    data = Path(os.environ.get("XDG_DATA_HOME") or home / ".local/share")
    require(data.is_absolute(), "XDG_DATA_HOME must be absolute")
    skid = data / "skidbladnir"
    current = skid / "current"
    require(current.is_symlink() and current.resolve().parent == (skid / "releases").resolve(),
            "install the signed skid release with a receiver pin first")
    path = current / "providers/codex-receiver.sha256"
    require(stat.S_ISREG(path.lstat().st_mode), "invalid installed skid receiver pin")
    value = path.read_bytes()
    require(re.fullmatch(b"[0-9a-f]{64}\n", value), "invalid installed skid receiver digest")
    return value[:-1].decode()


def valid_member(name):
    path = PurePosixPath(name)
    return (name == "codex-package.json" or
            bool(path.parts) and path.parts[0] in DIRS and ".." not in path.parts
            and path.as_posix() == name and "\\" not in name and name.isprintable())


def check_tree(tree, target, files, expected_pin):
    require(tree.is_dir() and not tree.is_symlink(), "invalid receiver generation")
    inventory = {}
    for path in sorted(tree.rglob("*")):
        name = path.relative_to(tree).as_posix()
        if name == RECEIPT:
            continue
        require(valid_member(name), "unexpected kit member " + name)
        mode = path.lstat().st_mode
        if stat.S_ISDIR(mode):
            inventory[name] = "dir"
            continue
        require(stat.S_ISREG(mode), "invalid kit file " + name)
        with path.open("rb") as stream:
            inventory[name] = [bool(mode & stat.S_IXUSR), digest(stream)]
    require(all(inventory.get(name) == "dir" for name in DIRS)
            and all(isinstance(inventory.get(name), list) and inventory[name][0] for name in files),
            "incomplete codex package")
    require(inventory["bin/codex"][1] == expected_pin, "codex executable differs from the signed skid pin")
    metadata = json.loads((tree / "codex-package.json").read_bytes())
    require(isinstance(metadata, dict) and all(metadata.get(key) == value for key, value in {
        "layoutVersion": 1, "target": target, "variant": "codex", "entrypoint": "bin/codex",
        "execServer": "bin/codex-exec-server", "resourcesDir": "codex-resources", "pathDir": "codex-path",
    }.items()), "incompatible codex package metadata")
    version = metadata.get("version")
    require(isinstance(version, str) and re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version),
            "expected stable receiver package version")
    return version, inventory


def check_receipt(tree, target, files, expected_pin):
    path = tree / RECEIPT
    require(stat.S_ISREG(path.lstat().st_mode), "invalid kit receipt")
    version, inventory = check_tree(tree, target, files, expected_pin)
    require(inventory == json.loads(path.read_bytes()), "installed kit differs from its admitted files")
    return version


def stage(archive, kit_sha, release, target, files, expected_pin):
    require(archive.is_absolute() and stat.S_ISREG(archive.lstat().st_mode),
            "supply an absolute local receiver archive")
    with archive.open("rb") as source, tempfile.TemporaryFile(dir=release.parent) as stream:
        shutil.copyfileobj(source, stream, length=1024 * 1024)
        stream.seek(0)
        require(digest(stream) == kit_sha, "receiver archive differs from the supplied digest")
        if release.exists() or release.is_symlink():
            return check_receipt(release, target, files, expected_pin)
        stream.seek(0)
        with tempfile.TemporaryDirectory(dir=release.parent, prefix=".receiver-") as tmp:
            tree = Path(tmp) / "package"
            tree.mkdir()
            seen = set()
            with tarfile.open(fileobj=stream, mode="r|gz") as kit:
                for member in kit:
                    name = member.name
                    require(name not in seen and valid_member(name),
                            "unexpected or duplicate kit member " + name)
                    seen.add(name)
                    path = tree / name
                    if member.isdir():
                        path.mkdir(parents=True, exist_ok=True)
                        continue
                    require(member.type in (tarfile.REGTYPE, tarfile.AREGTYPE)
                            and not member.mode & 0o7000,
                            "invalid kit file " + name)
                    path.parent.mkdir(parents=True, exist_ok=True)
                    with path.open("xb") as output:
                        shutil.copyfileobj(kit.extractfile(member), output, length=1024 * 1024)
                    path.chmod(0o755 if member.mode & 0o100 else 0o644)
            version, inventory = check_tree(tree, target, files, expected_pin)
            (tree / RECEIPT).write_text(json.dumps(inventory, sort_keys=True) + "\n")
            tree.rename(release)
            return version


def main(args):
    operation, home_arg, *params = args
    home = Path(home_arg)
    target = TARGETS.get((platform.system(), platform.machine()))
    require(target, "unsupported receiver target")
    expected_pin = pin(home)
    files = {"bin/codex", "bin/codex-exec-server",
             "bin/codex-code-mode-host", "codex-path/rg"}
    if platform.system() == "Linux":
        files.add("codex-resources/bwrap")
    standalone = home / ".codex/packages/standalone"
    releases = standalone / "releases"
    current = standalone / "current"
    for directory in (standalone.parent, standalone, releases):
        require(not directory.is_symlink(), "preserve redirected codex package directory " + str(directory))
    if current.exists() or current.is_symlink():
        require(current.is_symlink() and current.resolve(strict=True).parent == releases.resolve(),
                "preserve conflicting codex standalone selection")
    for command in (["codex", "codex-code-mode-host"] if platform.system() == "Darwin" else ["codex"]):
        link = home / ".local/bin" / command
        if operation == "check" or link.exists() or link.is_symlink():
            require(link.is_symlink() and os.readlink(link) == str(current / "bin" / command),
                    "expected upstream canonical command at " + str(link))
    if operation == "check":
        release = current.resolve(strict=True)
        require(re.fullmatch(r"receiver-[0-9a-f]{64}", release.name), "qualified receiver kit required")
        print(check_receipt(release, target, files, expected_pin))
    elif operation == "stage" and len(params) == 2:
        archive, kit_sha = params
        require(re.fullmatch("[0-9a-f]{64}", kit_sha), "invalid kit digest")
        print(stage(Path(archive), kit_sha, releases / ("receiver-" + kit_sha), target, files, expected_pin))
    elif operation == "preflight" and not params:
        print(expected_pin)
    else:
        raise ValueError("invalid receiver operation")


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except (OSError, ValueError, tarfile.TarError, EOFError) as error:
        sys.exit(str(error))
