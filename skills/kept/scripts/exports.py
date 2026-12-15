"""Read explicitly selected, private chat exports. No discovery or persistence."""
from contextlib import ExitStack
import json
import os
from pathlib import Path
import stat


_LIMIT = 32 * 1024 * 1024
_SCOPES = {
    "shared", "isshared", "shareid", "shareurl", "sharedlink", "sharedwith", "ispublic",
    "project", "projectid", "projectuuid", "isproject", "team", "teamid", "teamname",
    "isteam", "group", "groupid", "isgroup", "groupchatid", "isgroupchat", "work",
    "iswork", "workspaceid", "workspaceuuid", "isenterprise", "isorganization", "organizationid",
    "isworkchat", "isprojectchat", "issharedconversation", "isgroupconversation", "sharedid",
}
_HIDDEN = {
    "ishidden", "hidden", "isvisuallyhiddenfromconversation", "isusersystemmessage",
    "ismeta", "issidechain", "isreplay", "isreplayed", "issynthetic", "iscompactsummary",
    "isapierrormessage", "sourcetoolassistantuuid", "tooluseresult", "tooluseid",
    "istool", "toolcalls", "isdeleted", "isredacted", "agentid", "agentname", "agentslug",
    "subagent", "issubagent", "agentrole", "agentnickname", "replayed", "iscontext",
    "redacted", "deleted", "attachments", "attachment", "files", "images", "localimages",
    "fileids", "hasattachments", "attachedfiles", "imageurls", "audio", "video",
}
_INJECTED = (
    "# agents.md instructions", "# context from my ide", "<environment_context>",
    "<instructions>", "<system-reminder>", "<developer_instructions>", "<user_instructions>",
    "<user_shell_command>", "<app-context>", "<system>", "<developer>", "<context>",
    "<permissions instructions>", "<collaboration_mode>", "<subagent_notification>",
    "<teammate-message", "<turn_aborted>", "<local-command", "<command-", "<task-notification>",
    "[request interrupted", "this session is being continued from a previous conversation",
)


def _fields(row):
    for obj in (row, row.get("metadata") or {}):
        if not isinstance(obj, dict):
            raise ValueError
        for key, value in obj.items():
            yield key.lower().replace("_", "").replace("-", ""), value


def _exclude(row):
    for key, value in _fields(row):
        if value and (key in _SCOPES or key in _HIDDEN):
            return True
        if key == "recipient" and value not in (None, "all"):
            return True
        if key == "channel" and value in ("analysis", "commentary", "tool"):
            return True
        if key in ("visible", "isvisible") and value is not True:
            return True
        if key in ("type", "chattype", "conversationtype", "source", "scope") and isinstance(value, str):
            if value.strip().casefold() in (
                    "shared", "work", "project", "team", "group", "group_chat", "subagent", "public"):
                return True
        if key in ("workspace", "workspacetype", "visibility", "sharing") and value:
            if value not in ("personal", "private", "unshared"):
                return True
    return False


def _gap(turns):
    # Never let a hidden draft make "this one" appear to select the draft before it.
    if turns and turns[-1][0] != "gap":
        turns.append(("gap", ""))


def _turn(turns, role, content):
    if isinstance(content, list):
        # Never descend into tool results, images, reasoning or embedded messages.
        if any(b.get("type") in ("image", "document", "audio", "file", "video")
               or b.get("role", role) != role for b in content):
            return _gap(turns)
        if role == "user" and any(b.get("type") in ("tool_result", "tool_use") for b in content):
            return _gap(turns)
        content = "\n".join(b["text"] for b in content if isinstance(b, dict)
                            and b.get("type") == "text" and not _exclude(b))
    if isinstance(content, str) and content.strip():
        folded = content.lower()
        if any(tag in folded for tag in _INJECTED):
            return _gap(turns)
        content.encode("utf-8")  # Reject escaped lone surrogates.
        turns.append((role, content))
    else:
        _gap(turns)


class _Transcript:
    """Check identities only within this read. Never return names or IDs with the turns."""

    def __init__(self, source, thread=None):
        self.source = source
        self.turns = []
        self.threads, self.people, self.names = set(), set(), set()
        if thread is not None:
            self.threads.add(thread)

    def add(self, role, content, *sources):
        if role not in ("user", "assistant"):
            return _gap(self.turns)
        for row in sources:
            author = row.get("author")
            for obj in (row, author) if isinstance(author, dict) else (row,):
                if _exclude(obj):
                    return _gap(self.turns)
                for key, value in _fields(obj):
                    if value is None:
                        continue
                    if key in ("conversationid", "threadid", "sessionid", "conversationuuid"):
                        self.threads.add(value)
                    if key in ("role", "sender", "authorrole") and value != role and not (
                            role == "user" and value == "human"):
                        return _gap(self.turns)
                    if key == "phase" and (role != "assistant" or value != "final_answer"):
                        return _gap(self.turns)
                    if role != "user":
                        continue
                    if key in ("userid", "authorid", "senderid", "useruuid") or (key == "id" and obj is author):
                        self.people.add(value)
                    if key in ("name", "username", "authorname", "sendername", "author") and isinstance(value, str):
                        if value.strip().casefold() in ("assistant", "system", "bot", "developer", "tool", "agent"):
                            return _gap(self.turns)
                        self.names.add(value)
        _turn(self.turns, role, content)


def _branch(nodes, current, parent):
    """If no active leaf was exported, accept only a single connected chain."""
    active = current is not None
    if not active:
        leaves = nodes.keys() - {n.get(parent) for n in nodes.values()}
        if len(leaves) != 1 or any(len(n.get("children") or []) > 1 for n in nodes.values()):
            return []
        current = leaves.pop()
    chain, seen = [], set()
    while current is not None:
        if current in seen or current not in nodes:
            return []
        seen.add(current)
        node = nodes[current]
        chain.append(node)
        current = node.get(parent)
        if parent == "parent_message_uuid" and current == "00000000-0000-0000-0000-000000000000":
            break
    return reversed(chain) if active or len(chain) == len(nodes) else []


def _chatgpt(chat):
    record = _Transcript("chatgpt", chat.get("conversation_id") or chat.get("id"))
    for node in _branch(chat["mapping"], chat.get("current_node"), "parent"):
        msg = node.get("message")
        if not msg:
            _gap(record.turns)
            continue
        author, body = msg.get("author", {}), msg.get("content", {})
        parts = body.get("parts")
        if (body.get("content_type") == "text" and isinstance(parts, list)
                and all(isinstance(p, str) for p in parts)):
            record.add(author.get("role"), "\n".join(parts), node, msg, body)
        else:
            _gap(record.turns)
    return record


def _claude(chat):
    record = _Transcript("claude", chat.get("uuid") or chat.get("id"))
    rows = chat["chat_messages"]
    if not isinstance(rows, list):
        raise ValueError
    leaf = chat.get("current_leaf_message_uuid")
    if any("parent_message_uuid" in row for row in rows):
        nodes = {row["uuid"]: row for row in rows}
        if len(nodes) != len(rows):
            return record
        rows = _branch(nodes, leaf, "parent_message_uuid")
    elif (leaf is not None and (not rows or leaf != rows[-1].get("uuid"))
          or any(len(r.get("children") or []) > 1 for r in rows)):
        return record
    for row in rows:
        role = {"human": "user", "assistant": "assistant"}.get(row.get("sender"))
        record.add(role, row.get("content") or row.get("text"), row)
    return record


def _json(rows):
    if not isinstance(rows, list) or not rows or not all(isinstance(r, dict) for r in rows):
        raise ValueError
    if all("role" in r and isinstance(r.get("content"), str) for r in rows):
        record = _Transcript("plain")
        for row in rows:
            record.add(row["role"], row["content"], row)
        return [record]
    conversations = []
    for chat in rows:
        if ("mapping" in chat) == ("chat_messages" in chat):
            raise ValueError
        if not _exclude(chat):
            conversations.append(_chatgpt(chat) if "mapping" in chat else _claude(chat))
    return conversations


def _jsonl(lines):
    record, formats = _Transcript("codex"), set()
    progress = False
    previous, linked, seen = None, None, set()
    for line in lines:
        if not line.strip():
            continue
        row = _parse(line)
        kind = row["type"]
        if kind in ("session_meta", "event_msg", "response_item", "turn_context", "compacted"):
            formats.add("codex")
            payload = row["payload"]
            if kind == "session_meta":
                if record.turns:
                    return []
                record.threads.add(payload.get("id"))
                if (_exclude(row) or _exclude(payload) or payload.get("source") not in
                        (None, "cli", "vscode", "appServer", "app_server", "desktop")):
                    return []
            elif kind == "compacted":
                _gap(record.turns)
            elif kind == "event_msg":
                event = payload["type"]
                if event in ("rollback", "thread_rolled_back"):
                    # The visible event stream cannot reliably reconstruct the surviving branch.
                    record.turns.clear()
                    return [record]
                if event in ("turn_aborted", "context_compacted"):
                    _gap(record.turns)
                role = {"user_message": "user", "agent_message": "assistant"}.get(event)
                if role:
                    phase = payload.get("phase")
                    if role == "assistant" and phase == "commentary":
                        progress = True
                        if _exclude(row) or _exclude(payload):
                            _gap(record.turns)
                        continue
                    if progress and (role != "assistant" or phase != "final_answer"):
                        _gap(record.turns)
                    progress = False
                    record.add(role, payload.get("message"), row, payload)
        elif kind in ("user", "assistant"):
            formats.add("claude")
            record.source = "claude-code"
            # Claude Code has no selected leaf here. Require a single chain in file order.
            if linked is None:
                linked = "parentUuid" in row
            if linked != ("parentUuid" in row):
                return []
            if linked:
                uid = row.get("uuid")
                if not uid or uid in seen or row["parentUuid"] != previous:
                    return []
                seen.add(uid)
                previous = uid
            record.threads.add(row.get("sessionId"))
            msg = row.get("message") or {}
            record.add(kind, msg.get("content"), row, msg)
    if len(formats) != 1:
        raise ValueError
    return [record]


def _unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError
    return result


def _invalid_constant(_):
    raise ValueError


def _parse(text):
    return json.loads(text, object_pairs_hook=_unique, parse_constant=_invalid_constant)


def _contents(path):
    # Pin only the specified path components. No directory listings, links or device reads.
    with ExitStack() as stack:
        parent = None
        for part in path.parts[:-1]:
            parent = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent)
            stack.callback(os.close, parent)
        info = os.stat(path.name, dir_fd=parent, follow_symlinks=False)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > _LIMIT:
            raise ValueError
        fd = os.open(path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
        with os.fdopen(fd, "rb") as stream:
            if not os.path.samestat(info, os.fstat(fd)):
                raise ValueError
            data = stream.read(info.st_size + 1)
        if len(data) != info.st_size:
            raise ValueError
        return data.decode("utf-8-sig")


def read_many(paths) -> list[list[tuple[str, str]]]:
    """Keep one copy per explicit thread ID. Suppress conflicting versions, never guess which won."""
    try:
        chats, owners = {}, {}
        for path in paths:
            suffix = path.suffix.lower()
            if suffix not in (".json", ".jsonl"):
                raise ValueError
            text = _contents(path)
            records = _json(_parse(text)) if suffix == ".json" else _jsonl(text.split("\n"))
            for record in records:
                if any(len(group) > 1 for group in (record.threads, record.people, record.names)):
                    continue
                turns = record.turns
                if turns and turns[-1][0] == "gap":
                    turns.pop()
                thread = next(iter(record.threads), None)
                key = record.source, thread if thread is not None else object()
                if chats.setdefault(key, turns) != turns:
                    chats[key] = []
                # Account identifiers from unrelated export formats cannot be compared.
                people, names = owners.setdefault(record.source, (set(), set()))
                people.update(record.people)
                names.update(record.names)
        return [turns for (source, _), turns in chats.items()
                if all(len(group) <= 1 for group in owners[source]) and any(role == "user" for role, _ in turns)]
    except (OSError, ValueError, TypeError, KeyError, AttributeError, RecursionError):
        pass
    raise ValueError("Invalid or unsupported chat export")


def read(path: Path) -> list[list[tuple[str, str]]]:
    """Return visible turns and empty gap markers between disconnected excerpts."""
    return read_many([path])
