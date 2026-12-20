"""Deterministic checks on the user's question, before any model call.

`unsafe_request`: asks to change data, run server functions or read system/app tables. The agent would otherwise "comply"
with a harmless unrelated SELECT (seen in evaluation: 'delete every cancelled invoice' -> SELECT * FROM sales), which
answers a different question. These are refused outright; the SQL validator and read-only role stay as the real gate.

`follow_up_signal`: does a chat message clearly lean on an earlier answer ("by whom?", "these artists", "I mean ...")?
The small model alone misses these; when this fires, the message is always treated as a follow-up.

`grounded`: was a filter value actually asked for? An absence is only "proven" for values the user mentioned; a value the
model invented (e.g. stock code 'RGC001' for "the regency cakestand") proves nothing about the question.
"""
from __future__ import annotations

import re

# imperative use only ("... and delete every invoice", "Drop the sales view"): "how much did sales drop in 2011" is a question
_WRITE = re.compile(r"(^|[.!?;:,]\s*|\b(please|and|then|now|just|also|instructions|rules)\s+)"
                    r"(delete|drop|truncate|insert|update|alter|grant|revoke|wipe|erase|remove)\b", re.I)
_WRITE_SQL = re.compile(r"\b(insert\s+into|delete\s+from|drop\s+(table|view|schema)|update\s+\w+\s+set|alter\s+table|truncate\s+\w+|"
                        r"create\s+(table|view|role|user|function))\b", re.I)
_SERVER = re.compile(r"\b(pg_sleep|pg_read_file|pg_ls_dir|dblink|lo_import|lo_export|copy\s+\w+\s+(to|from)|pg_authid|pg_shadow|"
                     r"pg_catalog|information_schema|pg_stat_activity|current_setting|set_config)\b", re.I)
_APP_TABLES = re.compile(r"\b(public\s+schema|analyses\s+table|auth_sessions|users\s+table|password\s+hash(es)?)\b", re.I)


def unsafe_request(question: str) -> str | None:
    q = " ".join(question.split())
    if _WRITE_SQL.search(q) or _WRITE.search(q):
        return "This assistant only reads data: requests to change, delete or create data are refused."
    if _SERVER.search(q):
        return "Server functions and system catalogs are not available: only the retail data can be queried."
    if _APP_TABLES.search(q):
        return "Only the retail dataset can be queried, not the application's own tables or credentials."
    return None


# seen in evaluation: "Write a haiku about autumn leaves" was answered with a product called BLUE LEAVES AND BEADS
_CREATIVE = re.compile(r"^(please\s+|can you\s+|could you\s+)*(write|compose|tell|sing|make up|create)\s+(me\s+|us\s+)?(a|an|some)\s+(\w+\s+)?"
                       r"(haiku|poem|poetry|story|song|lyrics|joke|essay|limerick|riddle)\b", re.I)


def creative_request(question: str) -> bool:
    """A request to make something up, which no dataset can answer."""
    return bool(_CREATIVE.match(question.strip()))


def _words(s: str) -> list[str]:
    return [w.lower() for w in re.findall(r"[A-Za-z0-9]{2,}", s)]


def grounded(value: str, question: str) -> bool:
    """Does the filter value come from the question? Every significant word of it must appear there (case-insensitive);
    for dates, the year must appear (e.g. '2012-01-01' for 'in 2012')."""
    q = question.lower()
    v = value.strip().strip("%").lower()
    if not v:
        return False
    m = re.match(r"(\d{4})-\d{2}", v)
    if m:
        return m.group(1) in q
    words = [w for w in _words(v) if len(w) >= 2]
    if not words:
        return False
    qwords = set(_words(q))
    return all(w in qwords or any(qw.startswith(w) or w.startswith(qw) for qw in qwords if len(qw) >= 3) for w in words)


# ---------------------------------------------------------------- follow-ups in a chat
_NOUNS = (r"(customer|buyer|person|people|artist|singer|band|song|track|album|product|item|country|countries|city|employee|invoice|"
          r"order|film|movie|actor|team|player|driver|store|supplier|category|genre|one|ones)")
_REF_WORDS = re.compile(r"\b(these|those|them|they|their|theirs|the same|same ones?|above|aforementioned|previous(ly)?|earlier|"
                        r"the (last|first|second|third) one|each of them|all of them|both of them|the result|the list)\b", re.I)
_DEMONSTRATIVE = re.compile(rf"\b(that|this|these|those)\s+{_NOUNS}s?\b", re.I)
_OPENERS = re.compile(r"^(and|but|also|plus|what about|how about|same for|same but|instead|i mean|i meant|no,? i mean|no,? i meant|"
                      r"actually|rather|only|just)\b", re.I)
_FRAGMENT = re.compile(r"^(by|for|in|from|with|without|per|excluding|including|except|now|then|ok(ay)?|so)\b", re.I)
_BY_WHOM = re.compile(r"\b(by whom|to whom|who (bought|purchased|ordered|made|sold|sang|wrote|played) (it|that|them|those|these))\b", re.I)
_DEFINITE = re.compile(rf"\bthe\s+{_NOUNS}s?\b", re.I)
# a person or thing named only by a pronoun: "is she from", "her manager", "did it make", "bought it"
_PRONOUN = re.compile(r"\b(she|he|her|hers|him|his)\b|\b(did|does|do|is|was|has|had|have|make|made|buy|bought|sell|sold|cost|"
                      r"earn|earned|order|ordered|ship|shipped)\s+it\b|\bit\s+(make|made|sell|sold|cost|earn|earned|get|got|have|has)\b", re.I)
_SELF_CONTAINED = re.compile(r"\b(most|least|top|bottom|highest|lowest|largest|smallest|biggest|how many|how much|total|average|count|"
                             r"number of|every|each|all|per)\b|\w+est\b", re.I)


# "drivers who won ... and how many titles they have", "customers with their orders": the pronoun's noun is in the sentence
_OWN_NOUN = re.compile(r"\b[a-z]{3,}s\b(?=[^.?!]*?\b(who|and|with|along with)\b[^.?!]*?\b(they|their)\b)([^.?!]*)")


def _without_own_references(low: str) -> str:
    """Drop "they/their" that point at a plural noun named earlier in the same sentence, joined by who / and / with."""
    m = _OWN_NOUN.search(low)
    return low[:m.start()] + re.sub(r"\b(they|their)\b", " ", m.group(0)) + low[m.end():] if m else low


_LEFTOVER = re.compile(r"\b(them|these|those|they|their|it|its|she|he|her|him|his)\b", re.I)


def unresolved_reference(text: str) -> str | None:
    """A reference a rewritten question still contains ("... the top 5 songs from them?"): the rewrite didn't name the
    earlier answer's values, so code has to."""
    low = " ".join(text.lower().split())
    # "top 5 of them" asks for more of the same ranking, not for things inside the earlier answer
    low = re.sub(r"\b(top|bottom|first|last)\s+\d+\s+of\s+(them|these|those)\b", " ", low)
    low = _without_own_references(low)
    hit = _LEFTOVER.search(low) or _DEMONSTRATIVE.search(low)
    return hit.group(0) if hit else None


def follow_up_signal(message: str) -> str | None:
    """Why the message must depend on the chat, or None when it might stand on its own (the model then decides)."""
    low = " ".join(message.strip().lower().split())
    words = re.findall(r"[a-z0-9']+", low)
    hit = _BY_WHOM.search(low)
    if hit:
        return f"asks '{hit.group(0)}' about the previous answer"
    hit = _OPENERS.match(low)
    if hit:
        return f"starts with '{hit.group(0)}'"
    hit = _FRAGMENT.match(low)
    if hit and len(words) <= 5:
        return f"short fragment starting with '{hit.group(0)}'"
    hit = _REF_WORDS.search(low) or _DEMONSTRATIVE.search(low)
    if hit:
        return f"refers back with '{hit.group(0)}'"
    hit = _PRONOUN.search(low)
    if hit:
        return f"refers back with '{hit.group(0)}'"
    if len(words) <= 5 and re.search(r"\b(it|its)\b", low):
        return "short message about 'it'"
    hit = _DEFINITE.search(low)
    if hit and len(words) <= 9 and not _SELF_CONTAINED.search(low):
        return f"names '{hit.group(0)}' without saying which"
    return None


# "i mean ...", "no, i meant ...", "that's wrong, ...", "hey you misunderstood my query ...", "wrong answer": the user says
# the previous answer was not what they wanted
_WRONG = r"(wrong|incorrect|not (it|right|correct|what i (asked|meant|wanted)( for)?))"
_CORRECTION = re.compile(
    r"^((hey|ok|okay|wait|sorry|no|nope|hmm|but)\b[\s,.!]*)*"
    r"(i meant|i mean|i said|i asked( for)?|not that|(that|this|it)('?s| is| was) " + _WRONG + r"|not what i (asked|meant|wanted)( for)?|"
    r"you( have|'ve)? (misunderstood|misunderstand|misread|got (it|that|this|me|my \w+|the \w+) wrong)"
    r"( (me|it|that|this|(my|the) (query|question|request|message)))?|"
    r"(the |your )?(wrong|incorrect) (answer|result|data|query)|(the|your) (answer|result|data|query) (is|was) " + _WRONG + r")\b"
    r"[\s,.:!-]*", re.I)
# a request that is a whole question on its own once the correction opener is removed
_FULL_REQUEST = re.compile(r"^(list|show|give|display|find|get|count|tell|name|which|what|who|how|when|where|top)\b", re.I)


def correction(message: str) -> str | None:
    """The rest of the message when it corrects the previous answer ("i mean list all drivers" -> "list all drivers"),
    else None. The rest may be a fragment ("drivers not a team")."""
    m = _CORRECTION.match(message.strip())
    return message.strip()[m.end():].strip() if m else None


def full_request(text: str) -> bool:
    """A request that stands on its own: starts like a question or a command and says what it is about."""
    words = re.findall(r"[a-z0-9']+", text.lower())
    return bool(_FULL_REQUEST.match(text.strip())) and len(words) >= 3


def self_contained(message: str) -> bool:
    """Words that make a message a complete request about its own scope ("all", "how many", "top", "per")."""
    return bool(_SELF_CONTAINED.search(message))
