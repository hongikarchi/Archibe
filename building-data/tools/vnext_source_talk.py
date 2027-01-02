"""Take the talk about the source out of a building description ("the source gives no further detail on massing").

Only whole sentences, clauses and tails go; what is left keeps its own words. texts.jsonl stays as the model wrote it,
the load step (vnext_new_buildings_bundle.py) reads every description through usable_description().
"""
from __future__ import annotations

import re

MIN_WORDS = 5  # "Private residential house." says nothing that the program does not say

_SOURCE = (r"(?:the |this |no )?(?:available |provided |limited |supplied |original |promotional |brief )*"
           r"(?:source|text|descriptions?|information|article|excerpt)"
           r"(?: text| material| description| excerpt| information| page| content| tags)?(?: itself| here)?")
_ADVERB = r"(?:(?:mainly|only|largely|primarily|mostly|simply|also|otherwise|generally|explicitly) )?"
_SAYS = (_ADVERB + r"(?:gives?|provides?|offers?|contains?|lists?|describes?|does|do|is|are|was|has|lacks|identifies|"
         r"indicates?|emphasi[sz]es|focuses|presents?|suggests?|mentions?|names?|consists?|supplies|states?|notes?|"
         r"includes?|concerns?|refers?|relates|discusses|highlights|stresses|frames|outlines|shows|covers|records|"
         r"documents|says|explains|characteri[sz]es|reads|cent(?:er|re)s|advertises|promotes|specifies|credits|"
         r"confirms|details|combines|introduces|defines|places|links|concentrates|assumes|evokes|points|conveys)")
_GIVEN = (r"(?:described|documented|specified|detailed|stated|provided|given|mentioned|identified|defined|recorded|"
          r"available|indicated|explained|known|determined|established|noted)")
_NOT_GIVEN = rf"(?:not (?:\w+ )?{_GIVEN}|undocumented|unspecified|undetermined|undescribed|unclear)"
_DETAIL = (r"(?:details?|information|descriptions?|indications?|specifics|specification|narrative|documentation|"
           r"explanation|evidence|mention|account|data)")
_LITTLE = r"(?:no|little|few|only|limited|very|minimal|scant|nothing)"
_BUT = r",? (?:but|and|though|although|while|yet|however|whereas|as|because|since|so)"
_ASPECT = (r"(?:specific|further|exact|individual|precise|detailed|other|additional|building|architectural|physical|"
           r"visual|spatial|interior|exterior|massing|materials?|finish(?:es)?|fa[cç]ades?|setting|site|layout|colou?rs?|"
           r"structur\w+|its|the|surround\w+|furnish\w+|construction|landscap\w+|context|character|form|details?)")


def _all(*patterns: str) -> list[re.Pattern]:
    return [re.compile(p, re.IGNORECASE) for p in patterns]


# "Promotional description of 3D design services ..." -> "3D design services ..."
_LEADS = _all(
    r"^(?:it is )?(?:an? )?(?:generic|promotional|general|marketing)[\w ,-]{0,30}? (?:description|text|overview) "
    r"(?:of|for|about) (?=\w)",
    # "The source identifies it as a shopping destination" -> "A shopping destination"
    rf"^{_SOURCE} (?:describes|identifies|presents|indicates|suggests|frames|characteri[sz]es|outlines|mentions|notes|points? to)"
    r"(?: (?:it|them|this|the (?:project|building|design|work|space|interior))(?: only| generally| simply)? as)? "
    r"(?=(?:an?|the|its|their) )",
    rf"^{_SOURCE} (?:emphasi[sz]es|evokes|highlights|stresses) (?!{_LITTLE}\b|that\b|how\b)(?=\w)")
# the end of a clause, from the first word that speaks about the source
_TAILS = _all(
    rf",? with {_SOURCE} (?:giving|providing|offering|describing|containing|listing)\b.*$",
    rf"{_BUT} {_SOURCE} {_SAYS}\b.*$",
    # no subject: only when it is about details, "a counter that floats and has no front or back" stays
    rf"{_BUT}(?: it)? (?:gives?|provides?|offers?|contains?|includes?|describes?|specif(?:y|ies)) {_LITTLE} [^;]*\b(?:{_DETAIL}|{_ASPECT})\b.*$",
    rf"{_BUT}(?: it)? does not (?:describe|specify|detail|identify|state|mention|give|provide|document)\b.*$",
    rf",? (?:but )?with(?: only)?(?: very)? (?:no|little|limited|few|minimal|scant)(?: [\w-]+,?){{0,4}}? {_DETAIL}\b.*$",
    r",? (?:but )?with no (?:further|specific|stated|explicit|confirmed) .*$",
    rf",? (?:but )?with (?:no|little|few) [^;]*\b{_GIVEN}(?: in [^;]*)?$",
    rf",? with (?:specific |further |exact )?[^;,]*(?:,[^;]*)? (?:not {_GIVEN}|undocumented)$",
    rf",? without (?:further |specific |any |giving |providing |more |additional )*"
    rf"(?:specifying|detailing|describing|identifying|naming|stating|defining|{_DETAIL})\b.*$",
    rf"{_BUT} [^;]*\b(?:(?:is|are|remains?) (?:largely |mostly |otherwise )?{_NOT_GIVEN}|cannot be)\b.*$",
    rf"{_BUT} (?:no|few|little) [^;]*\b(?:is|are) {_GIVEN}$",
    rf" (?:in|from|by|to|according to|beyond) (?:the|this) (?:available |provided |supplied )?{_SOURCE}$")
# clauses that go as a whole
_WHOLE = _all(
    rf"^(?:no|little|few|limited)\b.*\b(?:is|are|was|were) (?:\w+ )?{_GIVEN}\b.*$",
    rf"^no [^;]*\b{_GIVEN}$",
    r"^(?:it|they) (?:describes?|gives?|provides?|offers?|contains?|lists?) (?:no|little|few)\b.*$",
    rf"^{_ASPECT}\b.*\b(?:is|are|remains?) (?:\w+ )?{_NOT_GIVEN}\b.*$",
    r"^.*\b(?:low[- ]confidence|(?:generic|as) placeholders?|cannot be (?:\w+ )?(?:described|determined|identified|"
    r"assessed|inferred|established|characteri[sz]ed))\b.*$",
    r"^.*\b(?:is|are) (?:\w+ )?(?:assumed|inferred)\b.*$",
    r"^(?:the |this )?(?:assigned |visual )*(?:classification|attributes|entry|listing)s?\b.*"
    r"\b(?:tentative|default|generic|limited|rests?|reflects?|provisional|typed)\b.*$",
    r"^promotional text\b.*$",
    rf"^(?:(?:but|though|although|while|however|and|so|as),? )?{_SOURCE},? {_SAYS}\b.*$",
    rf"^{_SOURCE}$")


def _clause(text: str, first: bool) -> str:
    text = _LEADS[0].sub("", text)
    if any(p.match(text) for p in _WHOLE[:-2]):
        return ""
    before = None
    while before != text:
        before = text
        for p in _TAILS:
            text = p.sub("", text).strip(" ,")
    for p in _LEADS[1:] if first else _LEADS[1:2]:
        text = p.sub("", text)
    return "" if any(p.match(text) for p in _WHOLE) else text


def without_source_talk(text: str) -> str:
    out = []
    for sentence in re.split(r"(?<=[.!?])\s+(?=[A-Z\"'“0-9])", text.strip()):
        clauses = re.sub(r"[.!?]$", "", sentence).split("; ")
        kept = [_clause(c, not i) for i, c in enumerate(clauses)]
        if kept == clauses:
            out.append(sentence)
        elif kept := "; ".join(filter(None, kept)):
            out.append(kept[0].upper() + kept[1:] + ".")
    return " ".join(out)


def usable_description(text: str) -> str | None:
    """The description as the app shows it, or None when nothing worth showing is left."""
    text = without_source_talk(text.replace("ㄷ-shaped", "U-shaped"))  # a plan shape copied from a Korean source
    return text if len(text.split()) >= MIN_WORDS else None
