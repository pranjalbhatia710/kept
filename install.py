"""Copy Kept into Codex, Claude Code, or both. Optionally register learning hooks."""
import argparse
import json
import os
from pathlib import Path
import shlex
import stat
import subprocess
import sys
import tempfile


SOURCE = Path(__file__).absolute().parent / "skills" / "kept"
TARGETS = {"codex": ".agents", "claude": ".claude"}
FILES = (
    "agents/openai.yaml",
    "references/choices.md", "references/context.md", "references/memory.md",
    "references/learning.md", "references/methods.md", "references/questions.md", "references/terms.md",
    "scripts/exports.py", "scripts/history.py", "scripts/memory.py",
    "scripts/loop.py", "scripts/signals.py", "scripts/nearby.py", "scripts/start.py",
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
        raise ValueError(f"Existing copy differs at {dest / name}. Compare the copies before updating. Move the old kept folder outside skills as a backup, then rerun setup.")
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


def unique_keys(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Duplicate JSON keys")
    return result


def settings_bytes(path):
    try:
        return read_file(path)
    except FileNotFoundError:
        return None


def edit_event(events, event, command, remove):
    groups = events.get(event, [])
    if not isinstance(groups, list):
        raise ValueError
    found = False
    for group in groups[:]:
        handlers = group["hooks"]
        if not isinstance(handlers, list):
            raise ValueError
        for handler in handlers[:]:
            if not isinstance(handler["type"], str):
                raise ValueError
            if handler["type"] != "command":
                continue
            raw = handler["command"]
            if not isinstance(raw, str) or not raw.strip():
                raise ValueError
            if raw != command:
                # Recognize Kept after a Python upgrade without matching arbitrary commands.
                if not raw.endswith(command.removeprefix(shlex.quote(sys.executable))):
                    continue
                parts = shlex.split(raw)
                if (not parts or not os.path.isabs(parts[0]) or
                        not Path(parts[0]).name.lower().startswith("python") or
                        parts[1:] != shlex.split(command)[1:] or shlex.join(parts) != raw):
                    continue
                if not remove:
                    raise RuntimeError("Kept uses a different Python. Run --unhook first.")
            found = True
            if remove:
                handlers.remove(handler)
                if not handlers:
                    groups.remove(group)
    if remove and found and not groups:
        del events[event]
    if not remove and not found:
        groups.append({"hooks": [{"type": "command", "command": command, "timeout": 5}]})
        events[event] = groups
    return remove == found


def hook_change(path, runner, app, remove):
    """Return a checked edit, leaving unrelated events and commands intact."""
    old = settings_bytes(path)
    command = shlex.join([*runner, "hook", app])
    try:
        config = json.loads(old if old is not None else b"{}", object_pairs_hook=unique_keys)
        events = config.setdefault("hooks", {})
        changed = [edit_event(events, event, command, remove) for event in ("UserPromptSubmit", "Stop")]
        if not any(changed):
            return None
        if not events and app == "claude":
            del config["hooks"]
        new = (json.dumps(config, indent=2, allow_nan=False) + "\n").encode()
    except (AttributeError, KeyError, TypeError, ValueError, RecursionError):
        raise ValueError(f"Check JSON and hook settings in {path}.") from None
    parent = path.parent
    while not parent.exists():
        parent = parent.parent
    if not os.access(parent, os.W_OK | os.X_OK) or (old is not None and not os.access(path, os.W_OK)):
        raise ValueError(f"Cannot update {path}.")
    return path, old, new


def update_settings(path, old, new):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    check_directory(path.parent)
    with tempfile.TemporaryDirectory(dir=path.parent, prefix=".kept-") as temp:
        staged = Path(temp) / path.name
        staged.write_bytes(new)
        staged.chmod(0o600)
        if settings_bytes(path) != old:
            raise ValueError(f"Settings changed at {path}. Run setup again.")
        staged.replace(path)


def config_dir(app):
    key, default = ("CODEX_HOME", ".codex") if app == "codex" else ("CLAUDE_CONFIG_DIR", ".claude")
    path = Path(os.getenv(key) or Path.home() / default).expanduser()
    if not path.is_absolute() or ".." in path.parts:
        raise ValueError(f"Use an absolute directory for {key}.")
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("target", choices=(*TARGETS, "both"))
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--project", metavar="PATH", help="install in an existing project instead of your home")
    mode.add_argument("--learn", metavar="FOLDER", help="install and enable prompt learning for this folder")
    mode.add_argument("--unhook", action="store_true", help="remove Kept hooks, leaving skills and data")
    parser.add_argument("--dry-run", action="store_true", help="check destinations without writing files")
    args = parser.parse_args()
    try:
        if args.project == "" or args.learn == "":
            raise ValueError("Provide an existing project path.")
        root = Path(args.project).expanduser().absolute() if args.project else Path.home()
        if not root.is_dir():
            where = "Project folder" if args.project else "Home folder"
            raise ValueError(f"{where} not found at {root}.")
        check_directory(root)
        if args.learn:
            if sys.platform not in ("darwin","linux") or sys.version_info < (3,11):
                raise ValueError("Learning requires Python 3.11+ on macOS or Linux. Omit --learn for the skill.")
            folder = Path(args.learn).expanduser().absolute()
            check_directory(folder)
            folder = folder.resolve(strict=True)
            if folder in (Path.home().resolve(), Path("/")):
                raise ValueError("Choose one private project folder, not your home or the filesystem root.")
            print("Opt-in folder:", folder)
            print("Kept will keep short, filtered feedback excerpts and choices locally. "
                  "Relevant notes can enter a later session in the enabled apps. "
                  "Use only for private, non-sensitive work. Say Kept pause to stop.")
        files = {} if args.unhook else {name: read_file(SOURCE / name) for name in FILES}
        targets = TARGETS if args.target == "both" else [args.target]
        copies, changes, commands = [], [], []
        # Check every destination and settings file before writing either copy.
        for app in targets:
            base = config_dir(app) if app == "claude" and not args.project else root / TARGETS[app]
            dest = base / "skills" / "kept"
            if not args.unhook:
                copies.append((dest, installed(dest, files)))
            if args.learn or args.unhook:
                path = config_dir(app) / ("hooks.json" if app == "codex" else "settings.json")
                runner = [sys.executable, "-I", "-S", "-B", str(dest / "scripts/loop.py")]
                change = hook_change(path, runner, app, args.unhook)
                if change:
                    changes.append(change)
                else:
                    print("No hook change needed at", path)
                if args.learn:
                    commands.append([*runner, "enable", app, str(folder)])
        for dest, present in copies:
            if present:
                print("Already installed at", dest)
            elif args.dry_run:
                print("Would install at", dest)
            else:
                install(dest, files)
                print("Installed at", dest)
        changed = []
        try:
            for change in changes:
                if not args.dry_run:
                    update_settings(*change)
                    changed.append(change)
                print("Would update" if args.dry_run else "Updated", change[0])
            for command in commands:
                if args.dry_run:
                    print("Would run", shlex.join(command))
                else:
                    subprocess.run(command, check=True)
        except (OSError, ValueError, subprocess.CalledProcessError):
            for path, old, new in reversed(changed):
                # Preserve concurrent user edits. Never remove a user's prior file.
                if settings_bytes(path) == new:
                    if old is None:
                        path.unlink()
                    else:
                        update_settings(path, new, old)
            raise
        if args.unhook:
            print("Kept hooks only. Previous folder permissions and notes remain until erased.")
        if args.unhook or args.dry_run:
            return
        if args.learn:
            if "codex" in targets:
                print("Review and trust both Kept hooks in Codex Settings > Hooks or /hooks.")
            if "claude" in targets:
                print("In a trusted Claude Code session, check /hooks for both Kept hooks.")
        print("No history was imported. Select or paste a draft in a new session, then try")
        if "codex" in targets:
            print("Codex       $kept Make this clearer.")
        if "claude" in targets:
            print("Claude Code /kept Make this clearer.")
    except subprocess.CalledProcessError:
        parser.exit(1, "Could not enable learning. Run setup again or use --unhook to remove the hooks.\n")
    except (OSError, ValueError, RuntimeError) as error:
        parser.exit(1, f"Cannot install Kept. {error}\n")


if __name__ == "__main__":
    main()
