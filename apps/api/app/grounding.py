"""Conservative English evidence checks. Never create or rewrite citations."""
import re

# Keep skill punctuation (.NET, C++, C#, Node.js) and numeric units intact.
_WORD = re.compile(r"\.?\w+(?:\.\w+)*[+#]*")
_FILLER = set("a an the and or to in of for with using required preferred experience knowledge "
              "skills ability must have".split())
_UNCERTAIN = re.compile(
    r"\b(?:no|not|never|none|without|neither|nor|zero|cannot|unable|unfamiliar|"
    r"inexperienced|lack(?:s|ed|ing)?|missing|limited|unverified|uncertified|"
    r"learning|studying|aspiring|pursuing|preparing|pending|planned|planning|"
    r"expected|expired|revoked|failed|incomplete|in progress|working toward[s]?|interested in|"
    r"want to|hope to|plan to|less than|fewer than|almost|under|only|"
    r"would|could|might|seeking|wish|target|desired|require[ds]?|preferred|"
    r"aiming|hoping|beginning to|yet to|unearned|unlicensed|rather than)\b"
    r"|n['’]t\b|[?<]", re.I,
)
_STRONG = re.compile(
    r"\b(?:proficien(?:t|cy)|advanced|expert(?:ise)?|fluent|fluency|mastery|"
    r"intermediate|senior|strong|certif\w*|licen[cs]\w*|credential\w*|"
    r"degree|bachelor\w*|master\w*|phd|years?|months?|yrs?|weeks?|hours?)\b|\d", re.I,
)
_BOUNDARY = re.compile(r"(?<=[.!?])\s+|\n+")
_TRAINING = re.compile(r"\b(?:training|course\w*|exam\w*|prep\w*|candidate|tutorial|workshop|bootcamp)\b", re.I)


def terms(text: str) -> set[str]:
    return set(_WORD.findall(text.casefold())) - _FILLER


def shares_evidence(phrase: str, quote: str, source: str | None = None) -> bool:
    """Require one affirmative context and all material terms in the actual quote."""
    required = terms(phrase)
    if not required or not required.issubset(terms(quote)):
        return False
    if _UNCERTAIN.search(quote) or _BOUNDARY.search(quote.strip()):
        return False
    # Check every possible occurrence. A model may omit "no" from "no SQL experience".
    contexts = [quote] if source is None else [s for s in _BOUNDARY.split(source) if quote in s]
    if not contexts or any(_UNCERTAIN.search(s) or not required.issubset(terms(s)) for s in contexts):
        return False
    # A literal substring can cut off a prefix such as "No" in "NoSQL".
    if source is not None and any(
        (m.start() and source[m.start()-1].isalnum() and quote[0].isalnum())
        or (m.end() < len(source) and source[m.end()].isalnum() and quote[-1].isalnum())
        for m in re.finditer(re.escape(quote), source)
    ):
        return False
    if _STRONG.search(phrase):
        if any(_TRAINING.search(s) for s in contexts):
            return False
        # Do not combine a number, a level or a credential with an unrelated skill.
        def normalized(text: str) -> str:
            return " ".join(_WORD.findall(text.casefold()))

        claim = re.sub(r"\b(required|preferred|must have)\b", "", phrase, flags=re.I)
        if f" {normalized(claim)} " not in f" {normalized(quote)} ":
            return False
    return True
