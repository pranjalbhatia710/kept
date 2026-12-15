"""Find files worth checking. Only the optional Graphify index is read."""
from contextlib import ExitStack, contextmanager
from itertools import islice
import json
import os
from pathlib import Path
import re
import stat
from unicodedata import normalize


_LIMIT = 2 * 1024 * 1024
_DIRECTORY = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
_DOCS = {"md", "mdx", "rst", "txt", "adoc", "tex"}
_TYPES = _DOCS | set(("c cc cpp cs css dart ex exs go h hpp html java js jsx kt kts less lua "
                     "m mjs cjs php py rb rs sass scala scss sh sql svelte swift ts tsx vue").split())
_SKIP = re.compile(
    r"secret|credential|passwd|password|passphrase|private|token|service[._-]?account|"
    r"(?:api|access|signing)[._-]?key|id_(?:rsa|dsa|ecdsa|ed25519)|"
    r"(?:^|[^a-z0-9])(?:keys?|pem|env|auth|vault|node_modules|venv|vendor|dist|graphify-out)"
    r"(?:[^a-z0-9]|$)"
)


def _name(value):
    if not isinstance(value, str) or len(value) > 320:
        return None
    value = value.removeprefix("./")
    parts = normalize("NFC", value).split("/")
    if (len(parts) <= 12 and ".." not in value and not _SKIP.search(normalize("NFKC", value).lower())
            and all(re.fullmatch(r"\w[\w.-]{0,95}", p) for p in parts)
            and Path(value).suffix[1:].lower() in _TYPES):
        return value
    return None


@contextmanager
def _directory(base, path):
    with ExitStack() as stack:
        for part in path.parts:
            base = os.open(part, _DIRECTORY, dir_fd=base)
            stack.callback(os.close, base)
        yield base


def _regular(base, path):
    with _directory(base, path.parent) as parent:
        info = os.stat(path.name, dir_fd=parent, follow_symlinks=False)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise ValueError("Expected a regular file without links")
        return info


def _unique(pairs):
    obj = dict(pairs)
    if len(pairs) != len(obj):
        raise ValueError
    return obj


def _id(key):
    if isinstance(key, str) or (type(key) is int and key.bit_length() <= 60):
        return key
    raise ValueError


def _graph(base, target):
    with _directory(base, Path("graphify-out")) as folder:
        info = _regular(folder, Path("graph.json"))
        if info.st_size > _LIMIT:
            raise ValueError
        fd = os.open("graph.json", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=folder)
        with os.fdopen(fd, "rb") as stream:
            if not os.path.samestat(info, os.fstat(fd)):
                raise ValueError
            data = stream.read(info.st_size + 1)
    if len(data) != info.st_size or data.count(b"{") + data.count(b"[") > 50_000:
        raise ValueError
    graph = json.loads(data.decode("utf-8"), object_pairs_hook=_unique)
    nodes, links = graph["nodes"], graph.get("links", graph.get("edges"))
    if not isinstance(nodes, list) or not isinstance(links, list):
        raise ValueError
    names = _unique([(_id(n["id"]), _name(n.get("source_file"))) for n in nodes])
    found = {}
    for link in links:
        src, dst = names.get(_id(link["source"])), names.get(_id(link["target"]))
        other = src if dst == target else dst if src == target else None
        if other and other != target:
            if dst == target and link.get("relation") == "calls" and graph.get("directed") is True:
                found[other] = (1, "graph caller")
            else:
                found.setdefault(other, (2, "graph neighbor"))
    return dict(sorted(found.items(), key=lambda item: (item[1], item[0]))[:64])


def _local(base, path):
    stem = path.stem.lower()
    tests = {f"test_{stem}", f"{stem}_test", f"{stem}.test", f"{stem}.spec", f"{stem}tests"}
    for folder in dict.fromkeys((path.parent, path.parent / "tests", path.parent / "__tests__",
                                 Path("tests"), Path("docs"))):
        try:
            with _directory(base, folder) as parent, os.scandir(parent) as entries:
                for entry in islice(entries, 192):
                    name = _name(str(folder / entry.name))
                    if not name or name == str(path):
                        continue
                    file = Path(name)
                    if file.stem.lower() in tests:
                        yield name, (0, "matching test name")
                    elif file.stem.lower() == stem:
                        yield name, (3, "same stem")
                    elif file.suffix[1:].lower() in _DOCS and file.stem.lower() in {
                            "readme", "design", "style", "guidelines"}:
                        yield name, (4, "local reference")
                    elif folder == path.parent and file.suffix == path.suffix:
                        yield name, (5, "sibling")
        except OSError:
            continue


def nearby(root: Path, target: str | None = None) -> dict:
    """Return at most six untrusted, checkout-relative names, never preference evidence."""
    if target is None:
        return dict(target=None, neighbors=[], graph="idle")
    target = _name(target)
    if not target:
        raise ValueError("Expected a visible relative source or document path")
    with ExitStack() as stack:
        base = os.open(root, _DIRECTORY)
        stack.callback(os.close, base)
        _regular(base, Path(target))
        candidates = dict(_local(base, Path(target)))
        links, status = {}, "ignored"
        try:
            links = _graph(base, target)
            for name, rank in links.items():
                candidates[name] = min(rank, candidates.get(name, rank))
        except FileNotFoundError:
            status = "missing"
        except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError):
            pass
        neighbors = []
        for name, (_, reason) in sorted(candidates.items(), key=lambda item: (item[1], item[0])):
            try:
                _regular(base, Path(name))
            except (OSError, ValueError):
                continue
            if name in links:
                status = "used"
            neighbors.append(dict(path=name, reason=reason))
            if len(neighbors) == 6:
                break
    return dict(target=target, neighbors=neighbors, graph=status)
