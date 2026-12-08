"""Whether an ingredient name falls under a term such as "Citra" or "wheat"."""

from .text import normalize

# The last word of a term such as "belgian yeast", and the kind of ingredient it means.
KINDS = {"malt": "fermentable", "hops": "hop", "yeast": "yeast"}


def matches(ingredient, term, families):
    """`families` maps a family name to the (word, kind) pairs that mark its members."""
    key, term = normalize(ingredient["name"]), normalize(term)
    if term in families:
        words = key.split()
        return any(
            word in words and kind in ("", ingredient["kind"]) for word, kind in families[term]
        )
    qualifier, _, last = term.rpartition(" ")
    if qualifier and KINDS.get(last) == ingredient["kind"] and f" {qualifier} " in f" {key} ":
        return True
    return f" {term} " in f" {key} "


def matches_any(ingredient, terms, families):
    return any(matches(ingredient, term, families) for term in terms)
