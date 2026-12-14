import re
import unicodedata

# Letters that Unicode does not split into a plain letter plus an accent.
_PLAIN = str.maketrans({"ø": "o", "ß": "ss", "æ": "ae", "ł": "l"})


def _plain(text):
    text = unicodedata.normalize("NFKD", text.lower().translate(_PLAIN))
    return text.encode("ascii", "ignore").decode()


def normalize(text):
    """Lower-case words without accents or punctuation, separated by single spaces."""
    return " ".join(re.findall(r"[a-z0-9]+", _plain(text)))


def words_and_breaks(text):
    """The words of a request, and the punctuation (if any) in front of each one."""
    words, breaks, pending = [], [], ""
    for token in re.findall(r"[a-z0-9]+|[,;:.!?]", _plain(text.replace("’", "'"))):
        if token.isalnum():
            words.append(token)
            breaks.append(pending)
            pending = ""
        elif pending != ".":
            pending = "," if token == "," else "."
    return words, breaks
