"""Private local memory for confirmed rules and optional, revisable examples."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import unicodedata
from datetime import datetime, timezone


def slug(text):
    if not isinstance(text, str) or not re.fullmatch(r"[a-z][a-z0-9-]{0,47}", text):
        raise ValueError("use a short lowercase slug, e.g. board-updates")
    return text


def decision_key(text):
    aliases = {"lead": "opening", "first-line": "opening", "checks": "verification"}
    return aliases.get(slug(text), text)


def phrase(text):
    if not isinstance(text, str) or not 1 <= len(text) <= 200 or not text.isprintable() or not text.strip():
        raise ValueError("use one short, non-sensitive line per field (1–200 characters)")
    return text.strip()


def normalize(s):
    return " ".join(unicodedata.normalize("NFKC", s).casefold().split())


def definition(payload):
    """Definitions describe an outcome, never an executable callback."""
    required = {"phrases", "value", "stop", "question", "evidence"}
    if not isinstance(payload, dict) or set(payload) not in (required, required | {"minimum", "unit"}):
        raise ValueError("provide phrases, value, stop, question, evidence and optionally minimum with unit")
    names = payload["phrases"]
    if not isinstance(names, list) or not 1 <= len(names) <= 6:
        raise ValueError("provide one to six confirmed wordings")
    names = [normalize(phrase(n)) for n in names]
    if (len(set(names)) != len(names)
            or any(len(n) > 72 or not any(c.isalnum() for c in n) for n in names)):
        raise ValueError("use distinct short phrases with letters or digits")
    result = {k: phrase(payload[k]) for k in ("value", "stop", "question", "evidence")}
    if "minimum" in payload:
        amount = payload["minimum"]
        if type(amount) is not int or not 1 <= amount <= 1_000_000:
            raise ValueError("minimum must be a positive whole number up to 1000000")
        unit = phrase(payload["unit"])
        if "=" in unit or len(unit)>40:
            raise ValueError("use a short unit name")
        result.update(minimum=amount, unit=unit)
    return dict(phrases=names, **result)


def mentioned_only(text, start, end):
    # Only a warning. A string match never authorizes a change.
    before, after = text[:start].rstrip(), text[end:].lstrip(" .,;:!?。、")
    quotes = (('"','"'), ("'", "'"), ('“','”'), ('‘','’'), ('«','»'), ('⟨','⟩'),
              ('「','」'), ('『','』'), ('„','“'), (chr(96),chr(96)))
    return (any(before.endswith(left) and after.startswith(right) for left, right in quotes)
            or bool(re.search(r"\b(?:no|not|never|without|avoid|sin|don['’]t|do not|instead of)"
                              r"(?:\s+\w+){0,3}$", before)))


def boundary(c):
    # For scripts without spaces, return candidate substrings for human-context checks.
    return not unicodedata.name(c, "").startswith(("CJK", "KATAKANA", "HIRAGANA", "THAI", "LAO", "KHMER"))


def capacities(specs):
    out = {}
    for entry in specs or ():
        unit, sep, n = entry.rpartition("=")
        unit = normalize(unit)
        if not sep or not unit or not re.fullmatch("[0-9]{1,9}",n) or unit in out:
            raise ValueError("give each capacity once, e.g. --available readers=3")
        out[unit] = int(n)
    return out


def current_count(text, unit, ends=()):
    """Flag possible live quantities for the host to read. Never extract an order."""
    forms = {unit}
    if re.fullmatch("[a-z ]{3,}", unit):
        if unit.endswith(("ss", "sh", "ch", "x", "zz")):
            forms.add(unit + "es")
        elif unit.endswith("s"):
            forms.add(unit[:-1])
            if unit.endswith(("sses", "shes", "ches", "xes", "zzes")):
                forms.add(unit[:-2])
            elif unit.endswith("ies"):
                forms.add(unit[:-3] + "y")
        elif re.search("[^aeiou]y$", unit):
            forms.add(unit[:-1] + "ies")
        else:
            forms.add(unit + "s")
    name = "(?:" + "|".join(map(re.escape, sorted(forms))) + ")"
    words = r"(?:zero|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|single|dozen)"
    count = r"(?:\d+|" + words + r"\b)"
    # In “a review panel of six”, the phrase itself supplies the unit. Stop
    # at a clause boundary so “a review panel of six chapters” stays separate.
    if ends:
        suffix = re.compile(r"\s*(?:of |[x×=:→–—-]\s*)?" + count
                            + r"(?: today| this time)?(?=$|\s*[.,!?;])")
        if any(suffix.match(text, end) for end in ends):
            return True
    return re.search(r"(?<!\w)(?:" + count + r"(?:\s*[-‐‑–]\s*|\s*)" + name
                     + r"|" + name + r"\s*[:=]\s*" + count + r")(?!\w)", text)


def match_terms(rows, scope, text, available=None):
    """Resolve overlaps, then inspect *all* uses. Never execute matches."""
    if not isinstance(text, str) or not 1 <= len(text.strip()) <= 4000:
        raise ValueError("provide a short text to match")
    text = normalize(text)
    hits = []
    for (s, k), row in rows.items():
        if s != scope or row["mode"] != "defines":
            continue
        for name in row["phrases"]:
            # Escaped expressions require this literal. Sort only actual hits below.
            if name not in text:
                continue
            left = r"(?<!\w)" if boundary(name[0]) else ""
            right = r"(?!\w)" if boundary(name[-1]) else ""
            for m in re.finditer(left + re.escape(name) + right, text):
                hits.append((-len(name), m.start(), m.end(), k, name))
    found, covered = {}, set()
    for _, i, j, key, name in sorted(hits):
        if covered.isdisjoint(range(i,j)):
            covered.update(range(i,j))
            found.setdefault(key,[]).append((name, mentioned_only(text, i, j), j))
    results = []
    for key, uses in found.items():
        row = rows[scope,key]
        info = dict(scope=scope, key=key, phrase=uses[0][0], status="check-context")
        unit = normalize(row.get("unit",""))
        if any(mention for _, mention, _ in uses):
            info.update(status="inspect", reason="possible mention or negation")
        elif unit and current_count(text, unit, [end for _, _, end in uses]):
            info.update(status="inspect", reason="use the current count before any past minimum")
        elif row.get("suspended"):
            info.update(status="ask", question=row["question"])
        else:
            info.update(value=row["value"], stop=row["stop"])
            if unit:
                limit = (available or {}).get(unit)
                info.update(minimum=row["minimum"],unit=row["unit"])
                if limit is None:
                    info.update(status="check-capacity")
                elif limit < row["minimum"]:
                    info.update(status="limited",available=limit,question=row["question"])
        results.append(info)
    return results


def graph(rows, learning, methods):
    """Derive the whole graph from active decisions. Retain no superseded text."""
    nodes, links = {}, []

    def node(uid, label, kind, **attrs):
        source = {"example": "observed-choice", "method": "local-check"}.get(kind, "user-confirmed")
        nodes[uid] = dict(id=uid, label=label, kind=kind, source_file=source,
                          file_type="concept", **attrs)

    def link(start, end, relation, confidence="EXTRACTED"):
        source = "observed-choice" if end.startswith("example:") else "user-confirmed"
        if end.startswith("method:"):
            source = "local-check"
        links.append(dict(source=start, target=end, relation=relation,
                          confidence=confidence, source_file=source))

    for (scope, key), row in sorted(rows.items()):
        ctx, uid = f"context:{scope}", f"choice:{scope}:{key}"
        node(ctx, scope, "context")
        if row["mode"] == "defines":
            attrs = {k:v for k,v in row.items() if k not in ("mode","value","stop","evidence")}
            node(uid, row["phrases"][0], "term", scope=scope, key=key, **attrs)
            node(f"action:{scope}:{key}", row["value"], "action")
            node(f"stop:{scope}:{key}", row["stop"], "criterion")
            link(uid, f"action:{scope}:{key}", "suspended" if row.get("suspended") else "means")
            link(f"action:{scope}:{key}", f"stop:{scope}:{key}", "stop_when")
        else:
            node(uid, row["value"], "choice", scope=scope, key=key, saved=row["saved"])
        node(f"support:{scope}:{key}", row["evidence"], "evidence")
        link(ctx, uid, row["mode"])
        link(uid, f"support:{scope}:{key}", "supported_by")
        if scope != "general" and ("general", key) in rows:
            link(uid, f"choice:general:{key}", "overrides", "INFERRED")
    for scope, decisions in sorted(learning.items()):
        ctx = f"context:{scope}"
        node(ctx, scope, "context", learning=True)
        for key, examples in sorted(decisions.items()):
            for i, example in enumerate(examples):
                uid = f"example:{scope}:{key}:{i}"
                node(uid, example["value"], "example", scope=scope, key=key,
                     case=example["case"], saved=example["saved"], evidence=example["evidence"])
                if example.get("stale"):
                    nodes[uid]["stale"] = True
                link(ctx, uid, "chose")
            if len(examples) == 2:
                same = examples[0]["value"] == examples[1]["value"]
                link(uid, f"example:{scope}:{key}:0", "repeats" if same else "differs_from", "INFERRED")
    for scope, checks in sorted(methods.items()):
        ctx = f"context:{scope}"
        if ctx not in nodes:
            node(ctx, scope, "context")
        nodes[ctx]["improving"] = True
        for slot, check in sorted(checks.items()):
            uid = f"method:{scope}:{slot}"
            node(uid, check["value"], "method", scope=scope, slot=slot, **{
                k: v for k, v in check.items() if k != "value"})
            link(ctx, uid, {"pending": "try_after_draft", "active": "check_early",
                            "previous": "can_restore"}[slot], "INFERRED")
        if "previous" in checks:
            link(f"method:{scope}:active", f"method:{scope}:previous", "replaces", "INFERRED")
    version = 2 if learning else 1
    if methods or any(n.get("stale") for n in nodes.values()):
        version = 3
    if any(r["mode"] == "defines" for r in rows.values()):
        version = 4
    return dict(directed=True, multigraph=False, graph={"preferences": version},
                nodes=list(nodes.values()), links=links)


def read(path):
    if not path.exists():
        return {}, {}, {}
    info = path.stat()
    if not path.is_file() or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise ValueError("expected a private file owned by you (0600)")
    data = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique)
    labels = {n["id"]: n["label"] for n in data["nodes"]}
    incoming = {e["target"]: e["relation"] for e in data["links"] if e["relation"] in ("prefers", "avoids")}
    rows = {}
    learning, methods = {}, {}
    for n in data["nodes"]:
        if n["kind"] == "context" and n.get("improving") is True:
            scope = slug(n["label"])
            if scope == "general":
                raise ValueError("method changes need a specific context")
            methods[scope] = {}
        if n["kind"] == "method":
            slot = n["slot"]
            if slot not in ("previous", "active", "pending"):
                raise ValueError("unknown method state")
            item = dict(value=phrase(n["label"]), evidence=phrase(n["evidence"]),
                        key=slug(n["key"]), case=slug(n["case"]), saved=phrase(n["saved"]))
            if slot != "pending":
                item.update(trial=slug(n["trial"]), control=slug(n["control"]))
                if len({item["case"], item["trial"], item["control"]}) != 3:
                    raise ValueError("duplicate check cases")
            existing = {item.get(k) for k in ("case", "trial", "control")}
            if slot == "pending" and "recent" in n:
                raise ValueError("bad trial history")
            for field in ("inconclusive", "recent"):
                if field in n:
                    prior = n[field]
                    if (not isinstance(prior, list) or len(prior) != 2 or len(set(prior)) != 2
                            or existing.intersection(prior)):
                        raise ValueError("bad trial history")
                    item[field] = [slug(v) for v in prior]
                    existing.update(prior)
            methods[slug(n["scope"])][slot] = item
        if n["kind"] == "context" and n.get("learning") is True:
            scope = slug(n["label"])
            if scope == "general":
                raise ValueError("learning needs a specific context")
            learning[scope] = {}
        if n["kind"] == "example":
            items = learning[slug(n["scope"])].setdefault(decision_key(n["key"]), [])
            if len(items) >= 2 or any(e["case"] == n["case"] for e in items):
                raise ValueError("invalid example history")
            items.append(dict(case=slug(n["case"]), value=phrase(n["label"]),
                              evidence=phrase(n["evidence"]), saved=phrase(n["saved"])))
            if n.get("stale") is True:
                items[-1]["stale"] = True
        if n["kind"] == "term":
            scope, key = slug(n["scope"]), decision_key(n["key"])
            if scope == "general":
                raise ValueError("use a specific scope for a phrase")
            fields = {k:n[k] for k in ("phrases","question","minimum","unit") if k in n}
            fields.update(value=labels[f"action:{scope}:{key}"], stop=labels[f"stop:{scope}:{key}"],
                          evidence=labels[f"support:{scope}:{key}"])
            rows[scope,key] = dict(**definition(fields), mode="defines", saved=phrase(n["saved"]))
            if n.get("suspended") is True:
                rows[scope,key]["suspended"] = True
        if n["kind"] == "choice":
            scope, key = slug(n["scope"]), decision_key(n["key"])
            rows[scope, key] = dict(value=phrase(n["label"]), mode=incoming[n["id"]],
                                    saved=phrase(n["saved"]), evidence=phrase(labels[f"support:{scope}:{key}"]))
    for checks in methods.values():
        if ("previous" in checks and "active" not in checks
                or len({v["key"] for v in checks.values()}) != len(checks)):
            raise ValueError("inconsistent method history")
    if any(k in learning.get(s, {}) for s, k in rows) or graph(rows, learning, methods) != data:
        raise ValueError("unexpected graph format, refusing to overwrite")
    return rows, learning, methods


def write(path, rows, learning, methods):
    if not rows and not learning and not methods:
        path.unlink(missing_ok=True)
        return
    # A user's home can itself be a Git checkout. Reserve only a dedicated store.
    ignore = path.parent / ".gitignore"
    if not any(path.parent.iterdir()):
        with ignore.open("x", encoding="utf-8") as out:
            out.write("*\n")
    if (ignore.is_symlink() or not ignore.is_file() or ignore.read_bytes() != b"*\n"
            or (path.parent / ".git").exists()):
        raise ValueError("expected a dedicated private store, use an empty private directory")
    with tempfile.NamedTemporaryFile("w", dir=path.parent, encoding="utf-8", delete=False) as out:
        tmp = Path(out.name)
        try:
            json.dump(graph(rows, learning, methods), out, ensure_ascii=False, indent=2)
            out.flush()
            os.fsync(out.fileno())
            os.replace(tmp, path)
        finally:
            tmp.unlink(missing_ok=True)


def status(items):
    if any(entry.get("stale") for entry in items):
        return "recheck"
    if len(items) < 2:
        return "candidate"
    return "suggestion" if items[0]["value"] == items[1]["value"] else "mixed"


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def unique(pairs):
    if len(pairs) != len(dict(pairs)):
        raise ValueError("duplicate field")
    return dict(pairs)


def read_payload():
    raw = sys.stdin.read(4097)
    if len(raw) > 4096:
        raise ValueError("expected at most 4096 characters")
    return json.loads(raw, object_pairs_hook=unique)


def fields(*names):
    payload = read_payload()
    if not isinstance(payload, dict) or set(payload) != set(names):
        raise ValueError("provide only " + ", ".join(names) + " as JSON on stdin")
    return payload


def instruction():
    return {k: phrase(v) for k, v in fields("value", "evidence").items()}


def change_check(a, checks):
    """A caller reports outcomes. Never execute stored text or grade an answer here."""
    retained = {v.get(k) for v in checks.values() for k in ("case", "trial", "control")}
    for field in ("inconclusive", "recent"):
        retained.update(label for v in checks.values() for label in v.get(field, []))
    if a.command == "propose":
        if "pending" in checks or any(v["key"] == a.key for v in checks.values()):
            raise ValueError("resolve the pending check first and use a new key per revision")
        proposal = instruction()
        text = proposal["value"].casefold().split()
        if a.case in retained or any(v["value"].casefold().split() == text for v in checks.values()):
            raise ValueError("use a new check from a fresh case")
        checks["pending"] = dict(**proposal, key=a.key, case=a.case, saved=now())
        return "pending"
    slot = next((k for k in ("active", "pending") if checks.get(k, {}).get("key") == a.key), None)
    if not slot:
        raise ValueError("select an active or pending check in this scope")
    check = checks[slot]
    if a.command == "trial":
        report = fields("baseline_passed", "caught_miss", "fixed", "control_passed")
        if not all(type(v) is bool for v in report.values()):
            raise ValueError("use only true or false for each test outcome")
        if a.case == a.control or retained.intersection((a.case, a.control)):
            raise ValueError("use a separate new occasion and a distinct control")
        if report["control_passed"]:
            if slot == "active":
                check["recent"] = [a.case, a.control]
                return "retained"
            if not all(report.values()):
                if "inconclusive" in check:
                    del checks["pending"]
                    return "expired"
                check["inconclusive"] = [a.case, a.control]
                return "inconclusive"
            if "active" in checks:
                checks["previous"] = checks["active"]
            checks["active"] = dict(checks.pop("pending"), trial=a.case, control=a.control, saved=now())
            return "promoted"
    # A failed control or an explicit reversal removes the offending version.
    del checks[slot]
    if slot == "pending":
        return "discarded"
    if "previous" in checks:
        checks["active"] = checks.pop("previous")
    return "rolled-back"


def recall_envelope(scope, include_keys, keys, result, learning, methods):
    info = dict(scope=scope, learning=scope in learning, improving=scope in methods)
    if include_keys:
        info["keys"] = keys
    return dict(info, recall=result)


def run(a):
    root = Path(os.environ.get("KEPT_HOME",
                               Path.home() / ".local/state/kept"))
    if not root.is_absolute() or root.is_symlink():
        raise ValueError("select a private absolute storage directory")
    path = root / (a.profile + ".json")
    if a.command in {"forget","miss","define"} or (a.command == "save" and a.replace):
        if decision_key(a.key)!=a.key:
            raise ValueError("use the exact stored key " + decision_key(a.key))
    if a.command == "save":
        a.key = decision_key(a.key)
    if a.command in {"recall","match"}:
        a.available = capacities(a.available)
        if a.command == "recall" and a.available and not a.match:
            raise ValueError("available requires --match")
    brief = a.command == "recall" and a.brief
    context = a.command == "recall" and a.context
    if a.command in {"learn", "improve"} and a.scope == "general":
        raise ValueError("learning needs a specific context")
    if a.command in {"define", "miss", "match"} and a.scope == "general":
        raise ValueError("use a specific scope for a phrase")
    query = fields("text")["text"] if (a.command == "match" or
            (a.command == "recall" and a.match)) else None
    if (a.command == "match" or (a.command == "recall" and a.match)) and (
            not isinstance(query, str) or not 1 <= len(query.strip()) <= 4000):
        raise ValueError("provide a short text to match")
    if a.command in {"save", "define"} or (a.command in {"learn", "improve"} and a.state == "on"):
        root.mkdir(mode=0o700, parents=True, exist_ok=True)
    elif not root.exists():
        if a.command == "miss":
            raise ValueError("no matching definition")
        if a.command == "match":
            return match_terms({}, a.scope, query, a.available)
        if context or brief:
            return recall_envelope(a.scope, brief, [], [], {}, {})
        if a.command in ("observe", "propose", "trial", "undo"):
            raise ValueError("learning is off for this context")
        return [] if a.command in {"recall", "pending", "keys", "list", "learning", "improving"} else {"removed": 0}
    fd = os.open(root, os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        info = os.fstat(fd)
        if info.st_uid != os.getuid() or info.st_mode & 0o077 or path.is_symlink():
            raise ValueError("expected a private directory (0700) and a regular profile")
        fcntl.flock(fd, fcntl.LOCK_EX)
        rows, learning, methods = read(path)
        if a.command == "match":
            return match_terms(rows, a.scope, query, a.available)
        if a.command == "miss":
            row = rows.get((a.scope, a.key))
            if not row or row["mode"] != "defines":
                raise ValueError("no matching definition")
            row["suspended"] = True
            write(path, rows, learning, methods)
            return dict(status="ask", question=row["question"], scope=a.scope, key=a.key)
        if a.command == "improving":
            return sorted(s for s in methods if not a.scope or a.scope == s)
        if a.command == "pending":
            item = methods.get(a.scope, {}).get("pending")
            return [dict(item, mode="method-pending", scope=a.scope)] if item else []
        if a.command == "improve":
            if a.state == "on":
                methods.setdefault(a.scope, {})
            else:
                methods.pop(a.scope, None)
            write(path, rows, learning, methods)
            return {"improving": a.state, "scope": a.scope}
        if a.command in ("propose", "trial", "undo"):
            if a.scope not in methods:
                raise ValueError("method changes are off for this context")
            result = change_check(a, methods[a.scope])
            write(path, rows, learning, methods)
            return {"status": result, "scope": a.scope, "key": a.key}
        if a.command == "learning":
            return sorted(s for s in learning if not a.scope or a.scope == s)
        if a.command == "learn":
            if a.state == "on":
                learning.setdefault(a.scope, {})
            else:
                learning.pop(a.scope, None)
            write(path, rows, learning, methods)
            return {"learning": a.state, "scope": a.scope}
        observed = {(s, k): v for s, d in learning.items() for k, v in d.items()}
        keys = []
        if a.command == "keys" or brief:
            keys = sorted(f"{s}/{k}" for s, k in rows.keys() | observed.keys()
                          if not a.scope or a.scope == s)
            if not brief:
                return keys
        if a.command in ("list", "recall"):
            result = []
            for (s, k), row in sorted(rows.items()):
                if a.command == "list" and a.scope and s != a.scope:
                    continue
                if a.command == "recall" and s != a.scope and (s != "general" or (a.scope, k) in rows):
                    continue
                if row["mode"] == "defines":
                    if a.command == "list":
                        result.append(dict(scope=s,key=k,**row))
                    continue
                item = dict(scope=s, key=k, mode=row["mode"], value=row["value"])
                if a.command == "list" or a.why:
                    item.update(evidence=row["evidence"], saved=row["saved"])
                result.append(item)
            for (s, k), items in sorted(observed.items()):
                state = "shadowed" if ("general", k) in rows else status(items)
                if a.command == "list":
                    if not a.scope or a.scope == s:
                        result.append(dict(scope=s, key=k, status=state, examples=items))
                elif s == a.scope and state == "suggestion":
                    item = dict(scope=s, key=k, mode="suggests", value=items[1]["value"])
                    if a.why:
                        item["examples"] = items
                    result.append(item)
            if a.command == "recall" and a.match:
                result.extend(dict(mode="phrase", **r) for r in match_terms(rows,a.scope,query,a.available))
            if a.command == "list" and a.choices_only:
                return result
            for scope, checks in sorted(methods.items()):
                if a.scope and a.scope != scope:
                    continue
                for slot, check in sorted(checks.items()):
                    if a.command == "recall" and slot != "active":
                        continue
                    item = dict(scope=scope, key=check["key"], mode="method-" + slot, value=check["value"])
                    if a.command == "list" or a.why:
                        item.update(check)
                    result.append(item)
            if context or brief:
                return recall_envelope(a.scope, brief, keys, result, learning, methods)
            return result
        if a.command == "clear":
            count = len(rows) + len(observed) + sum(map(len, methods.values()))
            write(path, {}, {}, {})
            return {"removed": count}
        pair = a.scope, a.key
        if a.command == "forget":
            if a.case is not None:
                items = observed.get(pair, [])
                kept = [item for item in items if item["case"] != a.case]
                if len(kept) == len(items):
                    return {"removed": 0}
                if kept:
                    learning[a.scope][a.key] = kept
                else:
                    del learning[a.scope][a.key]
                write(path, rows, learning, methods)
                return {"removed": 1, "remaining": len(kept)}
            removed = rows.pop(pair, None)
            if removed and a.scope == "general":
                # Shadowed choices could not absorb contrary evidence. Require fresh ones.
                for decisions in learning.values():
                    for item in decisions.get(a.key, []):
                        item["stale"] = True
            removed = learning.get(a.scope, {}).pop(a.key, None) or removed
            if removed:
                write(path, rows, learning, methods)
            answer = {"removed": int(bool(removed))}
            if removed and a.scope!="general" and ("general",a.key) in rows:
                answer["resumed"] = "general/" + a.key
            return answer
        if a.command == "define":
            rule = dict(**definition(read_payload()), mode="defines")
            for (s,k), item in rows.items():
                if s == a.scope and k != a.key and set(item.get("phrases",[])).intersection(rule["phrases"]):
                    raise ValueError("wording already has a meaning in this scope")
        else:
            rule = instruction()
        if a.command == "observe":
            if a.scope not in learning:
                raise ValueError("learning is off for this context")
            if pair in rows or ("general", a.key) in rows:
                raise ValueError("an explicit rule exists, use a confirmed correction instead")
            items = learning[a.scope].setdefault(a.key, [])
            same = next((it for it in items if it["case"] == a.case), None)
            if same and same["value"] == rule["value"]:
                # Correct the source in place. A clarification is not another vote.
                same["evidence"] = rule["evidence"]
            else:
                items[:] = [it for it in items if it["case"] != a.case][-1:]
                items.append(dict(**rule, saved=now(), case=a.case))
            write(path, rows, learning, methods)
            return {"status": status(items), "scope": a.scope, "key": a.key}
        if a.command == "save":
            rule["mode"] = "avoids" if a.avoid else "prefers"
        if a.scope == "general" and any(k==a.key and r["mode"]=="defines" for (_,k),r in rows.items()):
            raise ValueError("reserve a distinct key for definitions")
        if rule["mode"]=="defines" and ("general",a.key) in rows:
            raise ValueError("reserve a distinct key for definitions")
        if pair in rows:
            if (rule["mode"] == "defines") != (rows[pair]["mode"] == "defines"):
                raise ValueError("use separate keys for definitions and preferences")
            if {k:v for k,v in rows[pair].items() if k!="saved"} == rule:
                return {"status": "unchanged"}
            if not a.replace:
                raise ValueError("key exists, use --replace only for a confirmed change")
        rows[pair] = dict(**rule, saved=now())
        learning.get(a.scope, {}).pop(a.key, None)
        write(path, rows, learning, methods)
        return {"status": "saved", "scope": a.scope, "key": a.key}
    finally:
        os.close(fd)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profile", type=slug)
    commands = parser.add_subparsers(dest="command", required=True)
    methods = {"propose", "trial", "undo"}
    language = {"define","match","miss"}
    for name in ("recall", "save", "keys", "list", "forget", "clear", "learn", "learning", "observe",
                 "improve", "improving", "pending", "propose", "trial", "undo", "define", "match", "miss"):
        cmd = commands.add_parser(name, allow_abbrev=False)
        if name in language or name in methods or name in ("recall", "pending", "save", "forget", "learn", "observe", "improve"):
            cmd.add_argument("scope", type=slug)
        if name in ("list", "keys", "learning", "improving"):
            cmd.add_argument("scope", nargs="?", type=slug)
        if name in ("save", "forget", "observe", "define", "miss"):
            cmd.add_argument("key", type=decision_key if name == "observe" else slug)
        if name in methods:
            cmd.add_argument("key", type=slug)
        if name in ("propose", "trial"):
            cmd.add_argument("case", type=slug)
            cmd.add_argument("--verified", action="store_true", required=True)
        if name == "trial":
            cmd.add_argument("control", type=slug)
        if name in ("learn", "improve"):
            cmd.add_argument("state", choices=("on", "off"))
        if name == "observe":
            cmd.add_argument("case", type=slug)
            cmd.add_argument("--chosen", action="store_true", required=True)
        if name == "forget":
            cmd.add_argument("--case", type=slug, help="remove only this observed choice")
        if name in ("save", "clear", "learn", "improve", "undo", "define"):
            cmd.add_argument("--confirmed", action="store_true", required=True)
        if name == "miss":
            cmd.add_argument("--reported", action="store_true", required=True)
        if name in {"match","recall"}:
            cmd.add_argument("--available", action="append",metavar="UNIT=COUNT")
        if name == "save":
            cmd.add_argument("--avoid", action="store_true")
        if name in ("save","define"):
            cmd.add_argument("--replace", action="store_true")
        if name == "recall":
            cmd.add_argument("--match", action="store_true",help="include scoped phrase candidates found in stdin text")
            cmd.add_argument("--why", action="store_true")
            view = cmd.add_mutually_exclusive_group()
            view.add_argument("--brief", action="store_true", help="include scope keys and both learning switches")
            view.add_argument("--context", action="store_true", help="include switches without listing every key")
        if name == "list":
            cmd.add_argument("--choices-only", action="store_true", help="omit method checks before drafting")
    try:
        result = run(parser.parse_args())
    except (json.JSONDecodeError, KeyError, TypeError, UnicodeError, RecursionError):
        parser.error("invalid preference JSON or graph, no change made")
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
