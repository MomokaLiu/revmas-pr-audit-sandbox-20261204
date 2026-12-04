"""Lint tracked Python and TypeScript sources with the same rules locally and in CI."""
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path, PurePosixPath

RUFF = "0.11.13"
BIOME = "2.3.8"
PYTHON = {".py", ".pyi"}
TYPESCRIPT = {".ts", ".tsx", ".mts", ".cts"}


def executable(name, version):
    path = shutil.which(name)
    if not path:
        raise RuntimeError(f"Install {name} {version} on the trusted runner")
    output = subprocess.check_output([path, "--version"], text=True).split()
    if version not in output:
        raise RuntimeError(f"Expected {name} {version}, found {' '.join(output)}")
    return os.path.abspath(path)


def check(command, directory, names):
    for start in range(0, len(names), 32):
        subprocess.run(command + names[start:start+32], cwd=directory, check=True)


def lint(entries):
    with tempfile.TemporaryDirectory(prefix="revmas-lint-") as tmp:
        root = Path(tmp)
        groups = {"python": [], "typescript": []}
        for name, content in entries:
            path = PurePosixPath(name)
            if path.is_absolute() or ".." in path.parts:
                raise ValueError(f"Invalid source path {name!r}")
            if path.suffix not in PYTHON | TYPESCRIPT:
                continue
            language = "python" if path.suffix in PYTHON else "typescript"
            target = root / language / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content)
            groups[language].append("./" + name)
        if groups["python"]:
            tool = executable("ruff", RUFF)
            check([tool, "check", "--isolated", "--no-cache", "--"], root / "python", groups["python"])
        if groups["typescript"]:
            tool = executable("biome", BIOME)
            config = root / "biome.json"
            config.write_text(json.dumps({"linter": {"enabled": True, "rules": {"recommended": True}}}))
            check([tool, "lint", "--error-on-warnings", "--config-path=" + str(config)], root / "typescript", groups["typescript"])
        print(f"Checked {len(groups['python'])} Python and {len(groups['typescript'])} TypeScript files", flush=True)


def checkout_files():
    paths = subprocess.check_output(["git", "ls-files", "-z"])
    for raw in paths.split(b"\0"):
        if raw:
            path = Path(os.fsdecode(raw))
            if path.suffix in PYTHON | TYPESCRIPT:
                if path.is_symlink():
                    raise ValueError(f"Unsupported source symlink {path}")
                yield path.as_posix(), path.read_bytes()


if __name__ == "__main__":
    lint(checkout_files())
