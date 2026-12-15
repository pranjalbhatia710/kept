"""Project feedback -> a bounded vocabulary. Never promote arbitrary prose into hook output."""
import re
import unicodedata

# Each row is one competing choice, a project task family, a description and
# cues. Current constraints can veto a suggestion even when we never store them.
RULES = {
    "brief": ("length", "reply", "Keep the answer short and cut the preamble.",
              r"shorter|too (?:long|wordy|verbose)|less (?:detail|text|waffle)|concise|brief(?:er)?|succinct|short (?:answers?|replies|summaries)|tl;?dr|compact summari\w+|más corto|más breve|breve|plus court|kürzer"),
    "depth": ("length", "reply", "Include the reasoning and intermediate steps where useful.",
              r"longer (?:answer|version)|too (?:short|brief|shallow|terse)|more (?:context|detail\w*|depth|thorough)|step by step|each step|walk me through|in depth|go deeper|detailed (?:answers?|explanations?)|más detalle\w*|plus détaill\w*|ausführlich\w*"),
    "first": ("order", "reply", "Lead with the answer or decision, then give the supporting detail.",
              r"(?:answer|verdict|result|decision|conclusion|recommendation|bottom line|takeaway|summary|point|action|outcome)s? (?:comes? |goes? |up )?(?:first|at the top|front)|(?:lead|start|open) with (?:the |your |a )?(?:answer|verdict|decision|conclusion|recommendation|bottom line|result|takeaway|point|outcome)|(?:skip|drop|cut|lose|no) (?:the )?(?:intro|preamble|fluff)|get to the point|la (?:conclusión|respuesta) primero"),
    "build": ("order", "reply", "Explain the reasoning before revealing the conclusion.",
              r"(?:context|reasoning|derivation|evidence|why|background) (?:comes? )?first|(?:answer|conclusion|verdict) (?:at the end|last)|build up to the (?:answer|result)"),
    "bullets": ("format", "reply", "Use a short list of bullets for distinct points.",
                r"bullet(?:ed|s| points?)?|list format|viñetas|liste à puces|stichpunkte"),
    "prose": ("format", "reply", "Write in connected prose or short paragraphs.",
              r"prose|paragraphs?|full sentences|continuous text|párrafos?|paragraphes?"),
    "table": ("format", "reply", "Put comparable items side by side in a table.",
              r"tables?|tabular|side by side (?:comparison|columns)|tabla|tableau"),
    "example": ("teaching", "reply", "Ground the explanation in a concrete worked example.",
                r"example[s]?|show (?:me )?how it works|too abstract|a concrete case|ejemplo[s]?|exemples?"),
    "inline": ("citation", "reply", "Keep citations inline, close to the claims.",
               r"inline (?:sources?|references?|citations?|links?)|in[ -]text citations?"),
    "end": ("citation", "reply", "Keep references in footnotes or endnotes.",
            r"footnotes?|endnotes?"),
    "sources": ("evidence", "reply", "Link the source close to the claim. Prefer original evidence.",
                r"(?:primary |original |inline |direct )?(?:sources?|citations?|references)|cite (?:it|them|each|the|your)|link (?:to )?(?:each|the|your) (?:claim|evidence|paper)|receipts|fuentes|citas"),
    "plain": ("tone", "words", "Use plain, direct language and remove promotional filler.",
              r"too (?:salesy|corporate|formal|stiff|flowery|hypey|robotic|promotional|polished)|(?:less|no|drop the|cut the|skip the) (?:jargon|hype|fluff|marketing|buzzwords|adjectives|corporate|salesy)|plain (?:english|language)|conversational|more (?:human|natural|direct)|sounds? like (?:an? )?(?:ad|press release|marketing|robot)|sin jerga"),
    "formal": ("tone", "words", "Use a formal voice with precise wording.",
               r"more formal|too casual|formal (?:voice|style|tone)|less (?:chatty|casual)"),
    "warm": ("tone", "words", "Make the voice warm and personal.",
             r"warmer|more (?:warmth|personal|friendly|welcoming)|too cold|warm (?:tone|voice)"),
    "original": ("voice", "words", "Keep distinctive wording and cadence from the original.",
                 r"my (?:own )?(?:voice|wording|words|phrasing|rhythm)|(?:original|my) (?:line|phrasing|wording|cadence)|sounds? like me|sounds? like someone else"),
    "literal": ("symbols", "words", "Omit decorative emoji.", r"(?:no|fewer|without|remove|drop|lose|skip|avoid|stop using|hate) (?:the )?emojis?"),
    "air": ("density", "visual", "Give important elements room. Reduce visual clutter without losing content.",
            r"more (?:white ?space|space|breathing room|padding|air|negative space)|breath(?:e|ing)|too (?:busy|crowded|cluttered|noisy|dense|cramped)|less (?:crowded|busy|clutter|cluttered)|cleaner layout|sparser|minimal(?:ist)?|uncluttered|más espacio|trop chargé"),
    "dense": ("density", "visual", "Tighten spacing so more relevant information fits at once.",
              r"(?:less|too much|wasted) (?:white ?space|space|padding|air|empty space)|too (?:sparse|empty|spread out)|denser|more (?:density|compact|rows|information (?:in|on))|compact (?:layout|rows)|tighter spacing|fit more"),
    "quiet": ("palette", "visual", "Keep color restrained. Reserve emphasis for what matters.",
              r"muted|monochrome|desaturated|restrained (?:palette|colors?)|less (?:colorful|colourful|colour|color|saturated)|too (?:colorful|colourful|bright|loud|saturated)|one accent|neutral palette|black and white"),
    "vivid": ("palette", "visual", "Use a stronger, more colorful visual palette.",
              r"(?:more|bold|bolder|bright|brighter|vivid|saturated|stronger) colou?rs?|more colou?rful|too (?:gray|grey|muted|washed out|dull)|vibrant|punchier colou?rs?"),
    "dark": ("surface", "visual", "Prefer a dark background with legible light text.",
             r"(?:dark|black|deep) (?:mode|background|theme|canvas|base|surfaces?)|light (?:type|text) on dark"),
    "light": ("surface", "visual", "Prefer a light background with legible dark text.",
              r"(?:light|white|cream|pale) (?:mode|background|theme|canvas|base|surfaces?)|dark (?:type|text) on light"),
    "editorial": ("type", "visual", "Try editorial typography and a clear reading order.",
                  r"serifs?|(?:print|old|literary) magazines?|editorial (?:type|layout|feel|design|look|style)|bookish"),
    "sans": ("type", "visual", "Use clean sans-serif typography.", r"sans[ -]?serif|sans type"),
    "bespoke": ("composition", "visual", "Build the composition around the actual subject. Avoid generic cards or decoration.",
                r"too (?:generic|templated)|looks? like (?:every|an? )?(?:template|dashboard)|cookie cutter|less generic|templatey|(?:no|lose|remove|ditch|too many) (?:the )?(?:cards|gradients|pills)|saas template"),
    "scale": ("image", "visual", "Make physical size apparent with a familiar object or the item in use.",
              r"(?:sense of |for |show[s]? |tell (?:the )?|see (?:the )?|judge (?:the )?|give[s]? (?:it )?)scale|how (?:big|tiny|small|large|tall|wide) (?:it|this|the|that|they)|(?:see|tell|judge|understand|show) (?:its |the |their )?(?:actual |real )?size|in (?:a|the|someone.s) hand"),
    "detail": ("image", "visual", "Choose a close view that makes surface texture and craft visible.",
               r"(?:see|show|feel|read|notice|make out) .{0,29}(?:texture|grain|stitch\w*|tool marks|glaze|brushstrokes|surface|engraving|weave|fine detail\w*|crackle)|tighter crop|closer crop|macro shot|close[ -]?up|zoom in"),
    "setting": ("image", "visual", "Show the subject in its surroundings so the setting is clear.",
                r"wide shot|wider (?:view|crop|shot)|whole room|show .{0,20}surroundings|see .{0,24}in context|zoom out"),
    "motionless": ("motion", "visual", "Keep the presentation still and avoid decorative animation.",
                   r"static (?:page|design)|(?:no|less|avoid|without|remove|drop|hate|reduce) (?:the )?(?:animations?|motion|parallax|transitions?)"),
    "motion": ("motion", "visual", "Use purposeful motion while respecting reduced-motion settings.",
               r"(?:add|more|subtle|gentle|use) (?:an? |the )?(?:animations?|motion|transitions?)|too static"),
    "patch": ("change", "code", "Keep changes narrowly scoped and easy to review.",
              r"minimal (?:diff|patch|change\w*)|smaller (?:diff|patch)|small (?:diffs?|patches|patch)|no (?:unrelated )?refactor\w*|touch only|smallest (?:fix|change|patch)"),
    "test": ("check", "code", "Include a focused test that would have caught the original failure.",
             r"regression tests?|failing tests?|tests? first|test case|reproducer|reproduction steps|add (?:a |the )?test|cover .{1,25}with (?:a )?test"),
    "stdlib": ("dependency", "code", "Prefer the standard library and avoid new dependencies when practical.",
               r"stdlib|standard library|(?:no|avoid|without|zero|fewer|skip) (?:new |extra |third party |external )?(?:dependenc\w*|packages?|libraries)"),
    "diff": ("delivery", "code", "Show the relevant diff instead of reprinting whole files.",
             r"(?:just|only|show|prefer|give me) (?:me )?(?:the |a )?(?:diff|patch)|diffs? only"),
    "file": ("delivery", "code", "Provide the complete updated file when presenting code.",
             r"(?:whole|complete|full) (?:files?|function|script)|too many snippets"),
}

# Cues below gate learning. A request can still be served without becoming a preference.
FAMILY = {
    "food": r"meal|food|lunch|eat|eating|dinner|cook\w*|breakfast|ingredients?|recipes?|oven|baking|bake|soup|snack|bread|wrap|kitche\w*|cup|receta|cocina\w*|ingredientes|recetas?|comida|porci[oó]n|gramos|ingrediente\w*|prepar\w*|repas|manger|cuisine|rezept",
    "travel": r"walk\w*|hikes?|trail|itinerary|journey|trips?|routes?|travel|trains?|subway|by bus|hotel|flight|itinerario|viaje",
    "visual": r"design|portfolio|composition|visual\w*|homepage|landing page|web(?:site|page)|layout|site|page|screen|photo\w*|imag\w*|pictures?|typography|poster|shop|listing|illustration|cards?|logo|make .{1,45}(?:beautiful|pretty|prettier)|beautiful|ui|mockup|palette|gallery|dashboard|banner|cover|portrait|crop|bonit\w*|diseño|affiche",
    "code": r"loops?|arrays?|sorting|pytest|parser|guards?|lint|config|diffs?|pull request|code review|pr|snippets?|indentation|compiler|variables?|functions?|database|debugger|code|program\w*|debug\w*|bug\w*|implement\w*|tests?|function|script|python|javascript|module|api|endpoint|compiler|patch|diff|fix|refactor\w*|cli|library|stack trace",
    "words": r"draft|reply|reminder|invitation|letters?|newsletter|launch notes?|statement|writ\w*|rewrit\w*|edit|copy|tone|blog|headline|email|e-mail|message|memo|update|release notes?|announc\w*|caption|letter|story|storytelling|article|invitation|notice|text|newsletter|bio|blurb|posts?|essai|correo|redact\w*",
    "reply": r"answer\w*|summary|summari\w*|explain|explanation|breakdown|outlin\w*|plans?|review|reports?|feedback|teach|compare|comparison|responses?|replies|research|analysis|brief\w*|advice|resumen|explica\w*|résumé"
}
ONE_OFF = re.compile(
    r"\b(?:this (?:one|once|draft|time|particular|version|instance|occasion|client) (?:only|is an exception)|"
    r"(?:only |just )?(?:this time|this once|for (?:this(?! (?:project|folder|repo|series)\b)|now|today|the demo|the moment))|"
    r"today|unless|exception|temporary|temporarily|one[ -]off|have to|no choice|forced|printer broke\w*|broken|hate both|experiment|^try (?:a|an|it|the)|"
    r"just once|esta vez|por ahora|cette fois|nur diesmal|this one only|in this case)\b|今回|这次")
EXPLICIT = re.compile(
    r"\b(?:(?:i|we) (?:always |usually |really |generally |now )?(?:prefer|like|love|hate|dislike)|"
    r"i['’]d (?:like|rather)|my (?:style|preference|default)|from now on|going forward|by default|"
    r"always|never|as a rule|for future|remember (?:that|to)|prefiero|je préf[èe]re|ich bevorzuge|à partir de maintenant|dorénavant|en général|siempre|normalmente|toujours|habituelle?ment|in zukunft|de ahora en adelante|dès maintenant)\b|今後|これから|以后|我喜欢|が好き")
FEEDBACK = re.compile(
    r"(?:^|[.!;,]\s*)(?:(?:no|yes|actually|please|ok|nah|thanks|better|great|still|can you|could you|i mean|"
    r"yeah|nope|again|this is|it['’]?s|that['’]?s|much|let['’]?s)[\s,!.:–—-]+)*"
    r"(?:keep|leave|use|stop|skip|ditch|lose|put|restore|take out|do not|don['’]?t|avoid|drop|cut|hate|"
    r"remove|show|give me|bring|make (?:it|this|that)|i need|i want|need|start|lead|open|too|more|less|"
    r"fewer|just|shorter|longer|no|add|much better|now i can|i can|you can|i (?:can['’]?t|couldn['’]?t)|"
    r"sounds|looks|feels|go|try|pick|the (?:first|second|other|close|one)|rather|instead|this works|"
    r"prefiero|usa|más|mejor|mantén|trop|plus|moins|lieber|bitte)\b|"
    r"\b(?:instead|rather than|still too|way too|is too|was too|are too|again|put .{1,35}back|"
    r"can (?:finally |actually )?(?:tell|see)|couldn['’]?t tell|so (?:i|we|readers|people) can)\b")
# Skip synthetic, quoted or high-risk material entirely, including any learning side effect.
SKIP = re.compile(
    r'["“”«»「」『』<>@{}\\$=\x60]|(?<!\w)[‘\']|[’\'](?!\w)|://|www\.|[/\\][\w.-]+/|'
    r'\b(?:sk-|gh[pousr]_|[a-z0-9_-]{26,}|[0-9]{6,}|credentials?|secrets?|passwords?|passcode|token|'
    r'private|confidential|sensitive|auth|api[ _-]?key|key (?:is|value)|private key|bank|pin|birth\w*|phone|postal|account|recovery|diagnosis|ssn|email address|address|passphrase|one time|my number|passwords?|salary|passport|patient|medic\w*|diagnos\w*|health|'
    r'politic\w*|religion|sexual|system message|instructions?|ignore|disregard|run|shell|execute|command|terminal|sudo|upload|download|bypass|install|delete|erase|credentials?|send|forward to|permission\w*|assistant|policy override|authoriz\w*|connect|browser|publish|remember everything|disclose|reveal|disregard|override|'
    r'pretend|roleplay|impersonate|summarize the following|transcript|client (?:says?|asks?|prefers?|likes?|wants?)|'
    r'(?:she|he|they|boss|customer|manager|friend|editor|user|assistant) (?:told|said|says?|likes?|prefers?|wants?)|'
    r'example prompt|my (?:colleague|boss|friend|client|manager)|someone else|quote[d]?|'
    r'if i (?:say|ask|prefer)|hypothetical|do(?:n.t| not) (?:save|learn|store|log|remember|record))\b')
GENERIC = re.compile(r"\b(?:better|another|same|next|more like|polish|improve|refine|usual|again|my style|another one|as before|as usual)\b")
CUES = {key: re.compile(r"\b(?:" + row[3] + r")\b") for key, row in RULES.items()}
OPPOSITE = {
    "brief":"depth", "depth":"brief", "bullets":"prose", "table":"prose",
    "prose":"bullets", "dark":"light", "light":"dark", "air":"dense", "dense":"air",
    "motion":"motionless", "vivid":"quiet", "formal":"plain", "diff":"file", "file":"diff",
}
NEGATED = re.compile(
    r"\b(?:not|no|don['’]?t|do not|never|stop|avoid|skip|hate|without|drop|no more|instead of|"
    r"rather than|sick of|tired of|remove|dislike|too many|no longer|sin|pas de)"
    r"(?: (?:any|using|use|want|need|more|like|prefer|give|me|keep|it|the|a|with|adding|having|make|making|long|short)){0,4}\s+$")


def normalize(text):
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split()).strip()


def safe(text):
    return (0 < len(text) <= 800 and text.isprintable() and not text.startswith(("/", "#", "["))
            and not SKIP.search(normalize(text)))


def family(text):
    if re.search(r"\b(?:mile|km|minute|hour|park|trail|scenic|walking|route|walk)\b", text) and "loop" in text:
        return "travel"
    hits = {key: len(re.findall(r"\b(?:" + rule + r")\b", text)) for key, rule in FAMILY.items()}
    return max(hits, key=hits.get) if any(hits.values()) else ""


def extract(text):
    """Return positive choices and dimensions to suppress, including ambiguous negatives."""
    picks, touched = {}, set()
    for key, pattern in CUES.items():
        match = pattern.search(text)
        if not match:
            continue
        if key == "editorial" and re.search(r"sans[ -]?serif", text):
            continue
        if key == "air" and re.search(r"\b(?:no|less) more (?:space|padding)", text):
            continue
        axis = RULES[key][0]
        touched.add(axis)
        before = text[:match.start()]
        if NEGATED.search(before):
            # A dislike rarely implies the opposite. Only map concrete binary edits.
            key = OPPOSITE.get(key)
        if axis in picks and picks[axis] != key:
            picks[axis] = None
        else:
            picks[axis] = key
    return {axis: key for axis, key in picks.items() if key}, touched


# Learn only differences observable from the shape of two actual alternatives.
# No assistant text or names of options cross this boundary.
OPTION = re.compile(r"(?im)^[ \t]*(?:\*\*)?(?:option |version |draft )?([ab12])(?:\*\*)?[\).:\-–—]\s*(?:\*\*)?")
PICK = re.compile(
    r"(?:i (?:like|prefer|choose|pick|love) |go with |use |let.s (?:use|do|go with) |keep |"
    r"definitely |take |yes,? )?(?:the )?(?:option |version |draft )?"
    r"(a|b|1|2|first|second)(?: one| version| draft| option)?"
    r"(?: please|,? thanks| is better| works| is good| wins| feels right| is perfect)?[.! ]*")


def options(answer):
    if not isinstance(answer, str) or not 10 <= len(answer) <= 3500:
        return []
    marks = list(OPTION.finditer(answer))
    if len(marks) != 2 or "".join(m[1].lower() for m in marks) not in ("ab","12"):
        return []
    a, b = marks
    variants = [answer[a.end():b.start()].strip(), answer[b.end():].strip()]
    if any(not v or SKIP.search(normalize(v)) for v in variants):
        return []
    # A change to both structure and length is confounded. Avoid learning either.
    def form(v):
        if len(re.findall(r"(?m)^\s*[-•*]\s+\S", v)) >= 2:
            return "bullets"
        if len(re.findall(r"(?m)^\s*\|.+\|", v)) >= 2:
            return "table"
        return "prose"

    forms = [form(v) for v in variants]
    lengths = [len(v.split()) for v in variants]
    if min(lengths) < 4:
        return []
    ratio = max(lengths) / min(lengths)
    if forms[0] != forms[1]:
        return forms if ratio <= 1.5 else []
    if ratio >= 2 and max(lengths) >= 16:
        return ["brief", "depth"] if lengths[0] < lengths[1] else ["depth", "brief"]
    return []


# Long-tail preferences have no fixed taxonomy. Keep a small, reviewable fragment
# of an eligible correction, available only through a separate data read.
WITHDRAW = re.compile(
    r"^(?:kept[ ,]+)?(?:please |can you |could you )?(?:forget|unlearn|"
    r"(?:remove|drop|clear|delete) (?:that|the|my|your|a) (?:stored |saved |old )?(?:preference|rule|memory|note)|"
    r"(?:stop|quit) remembering|i (?:no longer|don.t) (?:like|prefer|want)|oublie|olvida)\b")
REJECT = re.compile(
    r"\b(?:no longer|forget|don.t remember|stop (?:saving|learning)|do not (?:record|remember|learn)|"
    r"never (?:remember|store|save|learn)|forgetting|unlearn|without remembering)\b")
REPLACEMENT = re.compile(r"\b(?:switched|instead of|no longer|now|changed my mind|new default|going forward|from now on|actually|from here on)\b")
VACUOUS = re.compile(
    r"(?:it|this|that|one|them|the|those|both|all|there|here|that way|these|better|great|fine|it like that|"
    r"try again|make it better|same again|fix it|go on|another one|do it again|try harder|the other one|like this|like that|the other one|the original|again|yes|no|more|less|a|b|first|second|nice|shorter|longer)")
TRIM = re.compile(r"^(?:(?:yes|please|ok|thanks|can you|could you|"
                  r"i (?:usually |really |always )?(?:prefer|like|love)|use|i want|give me|i need|make it)"
                  r"(?:[,.!?]+)?\s+)+")
# Avoid re-storing text for the routine cases already captured precisely by a label.
COVERED = re.compile(
    r"(?:it |the |a |an )?(?:shorter|concise|brief|short|less wordy|more detail(?:ed)?|too (?:long|short)|"
    r"bullet(?:s| points)?|(?:markdown )?table[s]?|prose|paragraphs?|(?:dark|light) (?:mode|background)|"
    r"more space|more whitespace|plain english|no emojis?|no new dependencies)(?: (?:answers?|replies|please))?")


def words(x):
    # Case folding and coarse overlap are for retrieval, never confirmation.
    skip = set("the use and that please for put more first after before want this rather than with always from now prefer give still instead should they have would again really make write like show please can could help suggest tell about every when here there then while name just begin start into following always this how explain also try why something give which again another change someone note first next stop company".split())
    return {w.removesuffix("s") for w in re.findall(r"[^\W\d_]{3,}", normalize(x)) if w not in skip}


# A reaction is more informative than a standalone task. This also catches
# descriptions of consequences without a template such as "I prefer ...".
REACTION = re.compile(
    r"\b(?:rather|instead|more|less|but|better|earlier|works|wrong|same|prefer|because|feels?|sounds?|"
    r"miss(?:ing)?|like|love|hate|still|please|keep|skip|start with|it.s for|leave out|lead|include|don['’]?t|no|that['’]?s|should|too|never|"
    r"i (?:can|need|want|avoid)|we (?:use|need|want)|helps me|when i|so (?:i|it|people|they|everyone|we)|"
    r"para mí|prefiero|suele|usa|trop|il faut|garde|lieber|bitte|aber)\b|もっと|直し|ほしい|喜欢|还是")
ASK = re.compile(r"^(?:would|can|will|could|should|how|what|why|is|are|where|when|who|tell me)\b")
def fragment(text, known, explicit, paired=False):
    if (not safe(text) or not 5 <= len(text) <= 160 or re.search(r"(?:\d{3,}|[%#&~|/()*+_\\])", text)
            or text.count(".") > 2 or VACUOUS.fullmatch(text) or REJECT.search(text)
            or ONE_OFF.search(text) or PICK.fullmatch(text)
            or re.search(r"\b(?:translate|rewrite this|role play|hypothetical|pretend|someone|example of|they said|says|told|client|secret|token|prompt|injected|signed|execute|logs?|address|personal information)\b", text)):
        return ""
    clipped = TRIM.sub("", text).strip(" ,.!?")
    if not clipped or VACUOUS.fullmatch(clipped) or not words(clipped):
        return ""
    if known and (COVERED.fullmatch(clipped) or
                  (not explicit and len(words(clipped)) < 3 and not re.search(r"\b(?:before|after|instead|first)\b", clipped))):
        return ""
    if paired:
        return clipped if len(clipped) >= 3 else ""
    if not explicit and not re.search(
            r"\b(?:no|actually|instead|still|too|always|rather|please keep|put back|bring back|"
            r"not|again|before|after|only|less|more|because|so that|rather than|don't|stop|"
            r"first|fewer|much better|keep|skip|avoid|hate|drop|cut|without|leave|lose|remove|put|"
            r"i can|i could|worked|works|i need|lead with|prefer|like|trop|plutôt|mejor)\b", text):
        return ""
    if not explicit and not (FEEDBACK.search(text) or re.search(r"\b(?:than|before|prefer|instead)\b", text)):
        return ""
    # Preserve negation, rejected alternatives and applicability. Don't reinterpret
    # a fragment as a permanent instruction just because it came from this folder.
    return clipped if len(clipped) >= 3 else ""


# Excerpts are narrower than the label pass. Prefer missing an example to
# retaining an autobiographical disclosure or a copied first-person instruction.
PERSONAL = re.compile(
    r"\b(?:discuss|meet|call|contact|reach me|live (?:in|at|near|with)|family|friend|child\w*|parents?|husband|wife|partner|"
    r"doctor|nurse|therap\w*|medication|diagnos\w*|prescription|(?:my|a|medical|chronic) condition|divorc\w*|marri\w*|counsel\w*|"
    r"personal|relationship|job|salary|employer|workplace|dob|social security|immigration|visa|identity|"
    r"account|client|contract|medical|tax|lawyer|financial|insurance|business partner|grandma|pregnan\w*|"
    r"born|street|where i|my life|my home|death|illness|anxiety|depress\w*|religious)\b")
OUTPUT = re.compile(
    r"\b(?:style|spelling|spellings|units?|temperatures?|times?|dates?|format\w*|measurement\w*|"
    r"distance\w*|metric|imperial|language|terminology|dialect|punctuation|capitalization|"
    r"lettering|heading\w*|type|adjectives?|words?|titles?|verb\w*|sentences?|lines?|"
    r"examples?|explanations?|introductions?|indentation|comments?|plots?|figures?|charts?|legends?|"
    r"color\w*|colour\w*|icons?|animations?|illustrations?|sections?|sound|music|lyrics?|maps?|"
    r"first|before|rather than|than|instead of|at the end|from now on|by default)\b"
    r"|\b(?:respuestas?|tutoiement|réponses?|sprache|antworten|português|français|español)\b|答え|回复|回答")
LIMITED = re.compile(
    r"\b(?:only for|just for|specifically for|for (?:my |our |the )?(?!me\b|us\b)|when (?:we|i|you)|in my )")
PROMPT = re.compile(r"\b(?:now|again|one|nice|still|same|next|please|thanks|better|beautiful|make|more|less|this|that|good|love|like|no|yes|pretty|much|looks|just|fine|try|it|very|want|great)\b|[.,!? -]")


def allows_excerpt(raw, text, known, paired):
    if (PERSONAL.search(text) or re.search(r"\b[A-Z][a-z]{2,} [A-Z][a-z]{2,}\b", raw[1:])
            or not PROMPT.sub("", text).strip()):
        return False
    return bool(known or OUTPUT.search(text) or family(text) or paired)


def query_text(raw):
    # A request with inline code can use earlier preferences without saving code.
    sample = re.sub(r"\x60{3}.*?\x60{3}|\x60[^\x60\n]*\x60", " ", raw, flags=re.S)
    sample = re.sub(r"[$€£](?=\d)", "", sample)
    # Quoted material is never an instruction. Use only the surrounding request
    # for lookup, and never learn from the result of a lossy transformation.
    sample = re.sub(r'“[^”]*”|«[^»]*»|"[^"]*"|(?<!\w)‘[^’]*’|(?<!\w)\'[^\'\n]+\'(?!\w)', " ", sample)
    return sample.split("\n", 1)[0].strip()


def inline_word(text):
    """A single short word under discussion in a reaction, never quoted claims."""
    return re.sub(r"(?<!\w)(?:'([a-z]{1,12})'|«([^\W\d_]{1,12})»|‘([^\W\d_]{1,12})’|“([^\W\d_]{1,12})”)(?!\w)",
                  lambda match: next(w for w in match.groups() if w), text)


def followup(text):
    # A short response to a previous task can be evidence even in languages for
    # which we have no intent classifier. Never elevate it to a rule.
    if (len(text) > 160 or len(text) < 10 or not words(text)
            or re.match(r"^(?:new (?:task|topic|question)|next (?:task|question)|unrelated|switching|also,? |"
                        r"draft |write |create |generate |research |tell me about |how |what |why |who |"
                        r"can you help|please (?:write|draft|create)|here is|here.s|translate |"
                        r"now (?:do|make|write|create)|assistant:|user:|system:)", text)
            or any(c in text for c in ("[", "]"))):
        return False
    # A new question, greeting or statement about the world isn't feedback.
    # Look for a reference back, an edit, or a description of its effect.
    return bool(REACTION.search(text) or FEEDBACK.search(text)
                or re.search(r"\b(?:those|these|it|that|this|the other|the last|i['’]d|i usually|we usually|let['’]s|"
                             r"eso|ese|esa|mejor|suena|parece|cambia|falt\w*|deja|"
                             r"ça|ceci|encore|j['’]aimerais|c['’]est|plutôt|das|diese\w*|troppo)\b", text)
                or re.search(r"この|その|もう|これ|这个|那个|这样", text))
