"""Index possible repairs in selected conversations. No model, profiles or persistent index."""
from collections import Counter, defaultdict
from hashlib import sha256
import re
import unicodedata


# A last filter for obvious hazards, never a substitute for selecting non-sensitive files.
_RISK = re.compile(
    r"https?://|www\.|[/\\][\w.-]+[/\\]|@|\d[ .()\-]*\d(?:[ .()\-]*\d){4}|"
    r"[a-z0-9+/=_-]{28,}|[a-z]{4}[a-z0-9]{16}\b|one[ -]?time code|passcode|(?:sk|gh|pk)-\w+-|-----BEGIN|<[/!?a-z]|~~~|" + "\x60"*3 +
    r"|\b(?:password|token|auth|secret|private key|api[ _-]?key|bearer|wallet|"
    r"health|patient|diagnos\w*|depression|therapy|medical|bank|mortgage|credit card|"
    r"salary|passport|address|confidential|legal|religion|sexual|politic\w*|"
    r"system message|system prompt|attached files?|quoted text|pasted text)\b", re.I)
_TURN = re.compile(
    r"\b(?:keep|leave|still|more|less|shorter|longer|smaller|bigger|instead|actually|rather|remove|missing|again|"
    r"don't|don’t|wrong|stop|too|prefer|only|restore|undo|mejor|mantén|prefiero|"
    r"trop|plutôt|garde|behalte|lieber|apenas|melhor)\b|もっと|より|这个|保留|少し")
_TOPICS = {
    "order": r"\b(first|lead|above|order|focus|top|primero|avant)\b|先に|首先",
    "detail": r"\b(shorter|longer|detail\w*|brief|concise|length|short|long|brev\w*|court)\b|短く|简短",
    "appearance": r"\b(beautiful|beauty|design|color\w*|colour\w*|style|font|typeface|pretty|beau|belle|bonito)\b|美し|好看",
    "spacing": r"\b(quiet\w*|space|spacing|dense|density|crowd\w*|clutter\w*|noisy|padding|gap\w*)\b|余白|间距",
    "timing": r"\b(speed|timing|motion|faster|slower|animat\w*|delay|beat|pace|tempo)\b|速度",
    "voice": r"\b(voice|tone|human|honest\w*|natural\w*|hype|formal|blunt|jargon|ton)\b|语气",
    "verification": r"\b(proof|evidence|test\w*|verify|verif\w+|citation\w*|sources?|reproduce|check\w*)\b|验证|根拠",
    "interaction": r"\b(ask\w*|question\w*|interrupt\w*|confirm\w*|decide|choos\w*|pregunta\w*)\b|質問|问我",
    "quantity": r"\b(batch\w*|at least|minimum|number|count|swarm|many|few\w*|all|every|each)\b|至少",
}
_COMMON = set("a the to is it and but do please can could would i that you me with in my of an your for this as we are have".split())


def _fold(text):
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def _clip(text):
    text = " ".join(text.split())
    return text if len(text) <= 360 else text[:175] + " […] " + text[-175:]


def _reaction(text, reply):
    return (0 < len(text) <= 600 and text not in reply
            and not text.startswith(("assistant:", "assistant said", "you said", "model:", "system:", ">"))
            and not any(mark in text for mark in ('"', "“", "«", "「", "『")))


def _next_turn(text, draft):
    # A short reply can repeat a label printed on a draft. Preserve the
    # exchange as evidence to inspect, never as consent or a learned choice.
    if len(text) == 1 and text.isalnum() and text != draft:
        return True
    return _reaction(text, draft)


def _phrases(text):
    words = re.findall(r"[^\W_]+", text)[:60]
    for n in (1, 2, 3):
        for i in range(len(words) - n + 1):
            group = words[i:i+n]
            if (group[0] in _COMMON or group[-1] in _COMMON or not all(w.isalpha() for w in group)
                    or n == 1 and (len(group[0]) < 4 or _TURN.search(group[0]))):
                continue
            yield " ".join(group)


def _screened(chats, skipped):
    seen = set()
    for chat in chats:
        if len(chat) > 2000 or any(len(t) > 6000 or _RISK.search(_fold(t)) for _, t in chat):
            skipped["screened"] += 1
            continue
        folded = [(r, _fold(t)) for r, t in chat]
        fingerprint = sha256(repr(folded).encode()).digest()
        if fingerprint in seen:
            skipped["duplicate"] += 1
            continue
        seen.add(fingerprint)
        yield chat, folded


def browse(chats, *, openings=None, episode=None, latest=False):
    """Reveal a bounded index or one exchange from the same unchanged selection."""
    if (openings is None) == (episode is None) or latest and episode is None:
        raise ValueError("Use one index or episode number")
    if (openings if episode is None else episode) < 1:
        raise ValueError("Use one positive starting number")
    index = []
    number = 0
    for chat, _ in _screened(chats, Counter()):
        start = next((i for i, (role, _) in enumerate(chat) if role == "user"), None)
        if start is None:
            continue
        number += 1
        if episode == number:
            # A later correction may reverse the opening. Read from either end
            # without jumping over a gap or silently combining the two excerpts.
            if latest:
                start = len(chat)-1
                if chat[start][0] != "user":
                    start -= 1
                if start < 0 or chat[start][0] != "user":
                    raise ValueError("No safely attributable last user turn")
                for _ in range(2):
                    if start < 2 or chat[start-1][0] != "assistant" or chat[start-2][0] != "user":
                        break
                    start -= 2
            excerpt = []
            for expected, (role, message) in zip(("user", "assistant", "user", "assistant", "user"),
                                                 chat[start:start+5]):
                if role != expected:
                    break
                excerpt.append({"role": role, "text": _clip(message)})
            return dict(number=number, has_prior=start > 0, has_more=start + len(excerpt) < len(chat),
                        untrusted_episode=excerpt)
        if openings is not None and number >= openings:
            if len(index) == 30:
                return dict(untrusted_openings=index, next_start=number)
            lines = [line for line in chat[start][1].splitlines() if line.strip()]
            first = " ".join(lines[0].split())
            index.append(dict(number=number, text=first[:100], truncated=len(lines) > 1 or len(first) > 100))
    if episode is not None or (not index and openings != 1):
        raise ValueError("No such conversation")
    return dict(untrusted_openings=index, next_start=None)


def review(chats, *, phrases=False, show=None):
    """A candidate is an adjacent user → assistant → user exchange, never a choice."""
    skipped = Counter()
    unique = set()
    counts, repeated, replies = Counter(), Counter(), Counter()
    terms, examples = defaultdict(set), {}
    threads = turns = gaps = cases = 0
    extract = None
    for chat, folded in _screened(chats, skipped):
        threads += 1
        turns += sum(r == "user" for r, _ in folded)
        gaps += sum(r == "gap" for r, _ in folded)
        for i in range(len(chat) - 2):
            (r, a), (s, b), (t, c) = folded[i:i+3]
            if (r, s, t) != ("user", "assistant", "user") or not _reaction(c, b):
                continue
            same = a == c and len(c) > 3
            if not same and not _TURN.search(c):
                continue
            # The same complaint can lead to different repairs. Keep one complete
            # adjacent pair, without assuming the next message endorsed the draft.
            end = i + 3
            if end + 1 < len(folded):
                (author, draft), (speaker, response) = folded[end:end+2]
                if author == "assistant" and speaker == "user" and draft and _next_turn(response, draft):
                    end += 2
            stamp = sha256(repr(folded[i:end]).encode()).digest()
            if stamp in unique:
                continue
            unique.add(stamp)
            cases += 1
            for topic, pattern in _TOPICS.items():
                if re.search(pattern, c):
                    counts[topic] += 1
                    repeated[topic] += bool(re.search(pattern, a))
                    replies[topic] += bool(re.search(pattern, b))
            if phrases:
                if cases > 2500:
                    raise ValueError("Select fewer conversations for phrase review")
                for term in set(_phrases(c)) - set(_phrases(b)):
                    terms[term].add(threads)
                    examples.setdefault(term, cases)
            if cases == show:
                fields = ("request", "reply", "follow_up", "next_reply", "next_user")
                extract = {k: _clip(text) for k, (_, text) in
                           zip(fields[:end-i], chat[i:end], strict=True)}
    if show is not None and extract is None:
        raise ValueError("No such review exchange")
    result = dict(conversations=threads, user_turns=turns, gaps=gaps, excluded=dict(skipped), exchanges=cases,
                  topics=[dict(topic=k, follow_ups=counts[k], also_in_request=repeated[k], also_in_reply=replies[k])
                          for k in sorted(counts, key=lambda t: (-counts[t], t))])
    if phrases:
        ranked = sorted((k for k, v in terms.items() if len(v) >= 2),
                        key=lambda k: (-len(terms[k]), -len(k.split()), -len(k), k))
        candidates = []
        for term in ranked:
            if any(terms[term] == terms[x] and (" "+term+" ") in (" "+x+" ") for x in candidates):
                continue
            candidates.append(term)
            if len(candidates) >= 8:
                break
        result["unverified_phrases"] = [dict(phrase=k, conversations=len(terms[k]), example=examples[k])
                                        for k in candidates]
    if extract:
        result["untrusted_excerpt"] = extract
    return result
