"""Copy Kept into Codex, Claude Code, or both. Existing files are never replaced."""
import argparse
import os
from pathlib import Path
import stat
import tempfile


SOURCE = Path(__file__).absolute().parent / "skills" / "kept"
TARGETS = {"codex": ".agents", "claude": ".claude"}
FILES = (
    "agents/openai.yaml",
    "references/choices.md", "references/context.md", "references/memory.md",
    "references/methods.md", "references/questions.md", "references/terms.md",
    "scripts/exports.py", "scripts/history.py", "scripts/memory.py",
    "scripts/nearby.py", "scripts/start.py",
    "SKILL.md",  # Publish the entry point only after its support files exist.
)


def check_directory(path):
    for folder in (*reversed(path.parents), path):
        if not stat.S_ISDIR(folder.lstat().st_mode):
            raise ValueError(f"Expected a directory without links at {folder}")


def read_file(path, size=None):
    check_directory(path.parent)
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode):
        raise ValueError(f"Expected a regular file without links at {path}")
    if size is None or size == info.st_size:
        return path.read_bytes()
    return None


def installed(dest, files):
    try:
        check_directory(dest)
    except FileNotFoundError as missing:
        parent = Path(missing.filename).parent
        if not os.access(parent, os.W_OK | os.X_OK):
            raise ValueError(f"Cannot create a directory in {parent}") from None
        return False
    for name, data in files.items():
        try:
            if read_file(dest / name, len(data)) == data:
                continue
        except FileNotFoundError:
            pass
        raise ValueError(f"Existing copy differs at {dest / name}. Compare the copies before updating.")
    return True


def install(dest, files):
    dest.parent.mkdir(parents=True, exist_ok=True)
    check_directory(dest.parent)
    # Build beside the destination. A failed copy never leaves a partial skill.
    with tempfile.TemporaryDirectory(dir=dest.parent, prefix=".kept-") as temp:
        staging = Path(temp) / "kept"
        staging.mkdir()
        for name, data in files.items():
            path = staging / name
            path.parent.mkdir(exist_ok=True)
            with path.open("xb") as output:
                output.write(data)
        if os.path.lexists(dest):
            raise ValueError(f"Another copy appeared at {dest}. Run setup again.")
        staging.rename(dest)


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("target", choices=(*TARGETS, "both"))
    parser.add_argument("--project", metavar="PATH", help="install in an existing project instead of your home")
    parser.add_argument("--dry-run", action="store_true", help="check destinations without writing files")
    args = parser.parse_args()
    try:
        if args.project == "":
            raise ValueError("Provide an existing project path.")
        root = Path(args.project).expanduser().absolute() if args.project else Path.home()
        if not root.is_dir():
            where = "Project folder" if args.project else "Home folder"
            raise ValueError(f"{where} not found at {root}.")
        check_directory(root)
        files = {name: read_file(SOURCE / name) for name in FILES}
        targets = TARGETS if args.target == "both" else [args.target]
        paths = [root / TARGETS[key] / "skills" / "kept" for key in targets]
        # Check both destinations before writing either copy.
        plan = [(dest, installed(dest, files)) for dest in paths]
        for dest, present in plan:
            if present:
                print("Already installed at", dest)
            elif args.dry_run:
                print("Would install at", dest)
            else:
                install(dest, files)
                print("Installed at", dest)
        if not args.dry_run:
            print("No history was imported. Select or paste a draft in a new session, then try")
            if "codex" in targets:
                print("Codex       $kept Make this clearer.")
            if "claude" in targets:
                print("Claude Code /kept Make this clearer.")
    except (OSError, ValueError, RuntimeError) as error:
        parser.exit(1, f"Cannot install Kept. {error}\n")


if __name__ == "__main__":
    main()
