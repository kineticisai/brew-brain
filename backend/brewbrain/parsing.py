"""Read Targets out of a Brew Request. No language model is involved."""

import re

from .matching import KINDS, matches
from .text import normalize, words_and_breaks

_NUMBER = r"(\d+(?:\.\d+)?)"
# One number, or a range such as "5-6" or "5 to 6".
_VALUE = rf"(?<![\d.]){_NUMBER}(?:\s*(?:-|–|to)\s*{_NUMBER})?"
_LINK = r"\s*(?:(?:of|is|at|around|about|near|:|=)\s*)*"
_PERCENT = r"\s*(?:%|percent\b)"


def _after(label):
    """The label, then the value: "IBU of 40"."""
    return rf"\b(?:{label}){_LINK}{_VALUE}"


# Efficiency comes first so that its percentage is not read as strength.
_PATTERNS = {
    "efficiency": [_after("efficiency"), rf"{_VALUE}{_PERCENT}\s*(?:brew ?house\s*)?efficiency"],
    "abv": [rf"{_VALUE}(?:{_PERCENT})?\s*(?:abv|alcohol)\b", _after("abv|alcohol")],
    "ibu": [rf"{_VALUE}\s*ibus?\b", _after("ibus?")],
    "batch_gal": [rf"(?<!per ){_VALUE}[\s-]*gal(?:lons?)?\b"],
}

_SENSIBLE = {"efficiency": (30, 100), "batch_gal": (0.5, 100)}
_NEGATIONS = {
    "no", "not", "without", "exclude", "excluding", "except", "avoid", "skip", "minus", "never",
    "nothing", "hate", "dislike", "dont", "cannot", "cant",
}
_BEFORE_NT = {"don", "doesn", "can", "won", "isn"}
_ARTICLES = {"a", "an", "any", "the", "of"}
# Words that may sit between a negation and the thing it rules out.
_FILLER = _ARTICLES | {
    "use", "using", "add", "include", "including", "want", "wanted", "like", "need", "have", "got",
    "put", "in", "with", "for", "to", "being", "more",
}
_DEGREE = {"too", "very", "so", "overly"}  # "not too bitter" rules out no ingredient
# After a negation, these mean nothing is being ruled out: "not just", "no preference".
_HARMLESS = {
    "just", "only", "sure", "than", "necessarily", "preference", "idea", "problem", "matter",
    "care", "mind", "ibu", "ibus", "abv", "srm",
}
# Words that end the name of the thing ruled out.
_END = {
    "and", "or", "nor", "but", "with", "in", "for", "please", "thanks", "use", "using", "add",
    "include", "i", "it", "at", "is", "just",
} | _NEGATIONS
_KIND_WORDS = {"malt": "malt", "malts": "malt", "grain": "malt", "hop": "hops", "hops": "hops", "yeast": "yeast", "yeasts": "yeast"}
_REQUIRE = {"use", "using", "include", "including", "require", "requires", "add", "need"}
# Longer ways of saying an ingredient must be used, as "I have some Maris Otter".
_REQUIRE_PHRASES = (["must", "have"], ["i", "have"], ["ve", "got"], ["i", "got"])
_SKIP_AFTER_REQUIRE = {"some", "the", "my", "a", "an", "lots", "plenty", "of"}
_SUFFIXES = set(_KIND_WORDS)
_JOINERS = {"and", "or", "nor"}
# Hop names that are also everyday words, so naming one does not by itself require it.
_EVERYDAY_HOPS = {"challenger", "comet", "glacier", "horizon", "liberty", "pride", "progress", "summit", "target"}


def _forms(word):
    """The word, then what it may be a plural or "-y" form of."""
    forms = [word]
    if word.endswith("s"):
        forms.append(word[:-1])
    if word.endswith("es"):
        forms.append(word[:-2])
    if word.endswith("y"):
        forms += [word[:-1], word[:-1] + "ed", word[:-1] + "e"]
    if word.endswith("ey"):
        forms.append(word[:-2])
    return forms


class Lexicon:
    """The names the request is matched against."""

    def __init__(self, style_names, ingredients, families, flavors):
        ingredients = list(ingredients)
        self.ingredients, self.families = ingredients, families
        self.styles = style_names
        self.flavors = {normalize(flavor): flavor for flavor in flavors}
        self.terms = {}
        for ingredient in ingredients:
            key = normalize(ingredient["name"])
            term = self.terms.setdefault(key, {"name": ingredient["name"], "hop": False, "family": False})
            term["hop"] |= ingredient["kind"] == "hop"
        for family in families:
            self.terms[family] = {"name": family, "hop": False, "family": True}
        self.longest = max(
            (len(name.split()) for names in (self.styles, self.terms, self.flavors) for name in names),
            default=0,
        )

    def find(self, words, breaks):
        """Non-overlapping names in the words, preferring the longest."""
        found, start = [], 0
        while start < len(words):
            for end in range(min(len(words), start + self.longest), start, -1):
                phrase = " ".join(words[start:end])
                head = " ".join(words[start : end - 1])
                # "crystal malt" means the whole family, even if one product is called that,
                # so leave "malt" to be read as a suffix of the family name.
                if words[end - 1] in ("malt", "malts") and self.terms.get(head, {}).get("family"):
                    continue
                flavor = next(
                    (self.flavors[f] for f in (f"{head} {form}".strip() for form in _forms(words[end - 1]))
                     if f in self.flavors),
                    None,
                )
                style, term = self.styles.get(phrase), self.terms.get(phrase)
                # "Citra, Mosaic" is a list, not the blend called Citra/Mosaic.
                if "," in breaks[start + 1 : end]:
                    term = None
                if style is None and term is None and flavor is None:
                    continue
                # "pale ale" is a style; "pale ale malt" is an ingredient.
                if term and words[end : end + 1] and words[end] in _SUFFIXES:
                    style = None
                found.append({"start": start, "end": end, "style": style, "term": term, "flavor": flavor})
                start = end
                break
            else:
                start += 1
        return found


def _word_before(words, breaks, start, skip):
    """Index of the word leading into `start`, passing over `skip`, within its clause."""
    index = start
    while index > 0 and not breaks[index]:
        index -= 1
        if words[index] not in skip:
            return index
    return None


def _joined(words, breaks, previous, match):
    """The word or comma that links two matches into one list, if only that lies between."""
    between = [w for w in words[previous["end"] : match["start"]] if w not in _SUFFIXES]
    punctuation = {breaks[i] for i in range(previous["end"], match["start"] + 1)} - {""}
    if "." in punctuation:
        return None
    if len(between) == 1 and between[0] in _JOINERS:
        return between[0]
    return "," if not between and punctuation == {","} else None


def _negates(words, index):
    word, before = words[index], words[index - 1] if index else ""
    if (before, word) == ("why", "not"):
        return False
    return word in _NEGATIONS or (word == "t" and before in _BEFORE_NT) or (word, before) == ("than", "other")


def _item(words, breaks, at, matches, skip):
    """The thing named at `at`, passing over the words in `skip`; None if nothing is."""
    first, degree = at, False
    while at < len(words) and (at == first or not breaks[at]) and words[at] in skip | _DEGREE:
        degree |= words[at] in _DEGREE
        at += 1
    start = at
    while at < len(words) and (at == first or not breaks[at]):
        word, match = words[at], matches.get(at)
        if match:
            end = match["end"]
            suffixed = words[end : end + 1] and words[end] in _SUFFIXES and not breaks[end]
            # "saison yeast" and "roasted malts" are kinds, not a style or a flavor.
            if suffixed and not match["term"]:
                return {"start": start, "end": end + 1, "match": None, "kind": True, "degree": degree}
            return {"start": start, "end": end + bool(suffixed), "match": match, "kind": False, "degree": degree}
        if word in _KIND_WORDS:
            return {"start": start, "end": at + 1, "match": None, "kind": True, "degree": degree}
        if word in _HARMLESS or word.isdigit():
            return None
        if word in _END or at - start == 3:
            break
        at += 1
    if at == start:
        return None
    return {"start": start, "end": at, "match": None, "kind": False, "degree": degree}


def _list_closes(words, breaks, at, matches):
    """Whether the comma list continuing at `at` ends in "or"."""
    while at < len(words) and breaks[at] == ",":
        item = _item(words, breaks, at, matches, _ARTICLES)
        if item is None:
            return False
        at = item["end"]
    return words[at : at + 1] in (["or"], ["nor"])


def _negated(words, breaks, matches):
    """Everything the request rules out, as (negating word, item)."""
    for index in range(len(words)):
        if words[index] == "free" and index and words[index - 1] != "feel":
            # "wheat-free" and "gluten free": the thing comes first.
            before = index - 1 - (words[index - 1] in _SUFFIXES and index > 1)
            match = next((m for m in matches.values() if m["end"] == before + 1), None)
            start = match["start"] if match else before
            yield "free", {"start": start, "end": index, "match": match, "kind": False, "degree": False}
            continue
        if not _negates(words, index) or breaks[index + 1 : index + 2] not in ([""],):
            continue
        item = _item(words, breaks, index + 1, matches, _FILLER)
        while item:
            yield words[index], item
            at = item["end"]
            if at >= len(words) or breaks[at] == ".":
                break
            if words[at] in ("or", "nor"):
                item = _item(words, breaks, at + 1, matches, _ARTICLES)
            elif words[at] == "and":
                # "and" carries on only straight to another name: not "and a stout".
                item = _item(words, breaks, at + 1, matches, set())
                if item and words[at + 1] not in _ARTICLES and (item["match"] or item["kind"]):
                    yield words[index], item
                break
            elif breaks[at] == "," and _list_closes(words, breaks, at, matches):
                item = _item(words, breaks, at, matches, _ARTICLES)
            else:
                break


def _styles_called(words, lexicon):
    """Every style whose name has these words: "IPA" covers "Double IPA" too."""
    phrase = f" {' '.join(words)} "
    return [i for name, ids in lexicon.styles.items() if phrase in f" {name} " for i in ids]


def _beers_called(words, start, end, lexicon, plural=False):
    """The styles ruled out by words that name a sort of beer: "not a lager", "no IPAs"."""
    names = words[start:end]
    if plural and names[-1].endswith("s"):
        names = [*names[:-1], names[-1][:-1]]
    elif words[max(start - 1, 0) : start] not in (["a"], ["an"]):
        return []
    return _styles_called(names, lexicon)


def read_words(request, lexicon):
    """Styles, flavors, and required and excluded ingredients named in the request."""
    words, breaks = words_and_breaks(request)
    styles, flavors, require, exclude = {}, {}, {}, {}
    unknown, partial, avoid, ruled_out = {}, {}, {}, set()
    found = lexicon.find(words, breaks)
    by_start = {match["start"]: match for match in found}

    for negation, item in _negated(words, breaks, by_start):
        match = item["match"]
        if match:
            ruled_out.add(match["start"])
            if item["degree"]:
                continue
            beers = _beers_called(words, match["start"], match["end"], lexicon)
            if match["style"] is not None:
                # "no frills pale ale" has no frills; it is still a pale ale.
                if negation in ("no", "without") and item["start"] != match["start"]:
                    ruled_out.discard(match["start"])
                    unknown[" ".join(words[item["start"] : match["start"]])] = None
                # "not bitter" describes a flavor; it does not rule out every Bitter.
                elif not match["flavor"]:
                    named = words[match["start"] : match["end"]]
                    avoid.update(dict.fromkeys([*match["style"], *_styles_called(named, lexicon)]))
            elif beers and not item["kind"]:
                avoid.update(dict.fromkeys(beers))
            elif match["term"]:
                exclude[match["term"]["name"]] = None
            elif match["flavor"] and negation != "not":
                unknown[match["flavor"]] = None
            continue
        ruled_out.update(range(item["start"], item["end"]))
        if item["degree"]:
            continue
        phrase = words[item["start"] : item["end"]]
        if item["kind"]:
            phrase[-1] = _KIND_WORDS.get(phrase[-1], phrase[-1])
        name = " ".join(phrase)
        if item["kind"] and len(phrase) > 1 and any(
            matches(ingredient, name, lexicon.families) for ingredient in lexicon.ingredients
        ):
            exclude[name] = None
            if phrase[-1] in KINDS:
                partial[name] = None
        elif not item["kind"] and (beers := _beers_called(words, item["start"], item["end"], lexicon, True)):
            avoid.update(dict.fromkeys(beers))
        else:
            unknown[name] = None

    state, previous = None, None
    for match in found:
        term, flavor = match["term"], match["flavor"]
        join = _joined(words, breaks, previous, match) if previous else None
        previous = match

        if match["start"] in ruled_out:
            state = None
            continue
        if match["style"] is not None:
            styles.update(dict.fromkeys(match["style"]))
            state = None
            continue

        required = False
        if term:
            before = _word_before(words, breaks, match["start"], _SKIP_AFTER_REQUIRE)
            strong = before is not None and (
                words[before] in _REQUIRE or words[max(before - 1, 0) : before + 1] in _REQUIRE_PHRASES
            )
            suffix = bool(words[match["end"] : match["end"] + 1]) and words[match["end"]] in _SUFFIXES
            chained = state == "require" and join is not None
            weak = match["start"] > 0 and words[match["start"] - 1] == "with"
            named_hop = term["hop"] and not term["family"] and normalize(term["name"]) not in _EVERYDAY_HOPS
            required = strong or suffix or chained or (not flavor and (weak or named_hop))
        if required:
            require[term["name"]] = None
        elif flavor:
            flavors[flavor] = None
        state = "require" if required else None

    return {
        "styles": [i for i in styles if i not in avoid],
        "avoid_styles": list(avoid),
        "flavors": list(flavors),
        "require": [name for name in require if name not in exclude],
        "exclude": list(exclude),
        "unknown_exclusions": list(unknown),
        "partial_exclusions": list(partial),
    }


def find_numbers(request, style_names):
    """The ABV, IBU, Batch Size and efficiency stated in the request."""
    text = request.lower()
    numbers = {}
    for key, patterns in _PATTERNS.items():
        for pattern in patterns:
            match = re.search(pattern, text)
            if match:
                numbers[key] = _middle(match)
                text = text[: match.start()] + " | " + text[match.end() :]
                break
    # A figure no brewery could mean would break the calculations.
    for key, (low, high) in _SENSIBLE.items():
        if key in numbers and not low <= numbers[key] <= high:
            del numbers[key]
    if "abv" not in numbers:
        # A bare percentage is strength only when it describes a beer: "a 5% lager".
        for match in re.finditer(rf"{_VALUE}{_PERCENT}", text):
            following = normalize(text[match.end() :]).split()[:4]
            if following and (
                following[0] in ("beer", "ale", "lager")
                or any(" ".join(following[:n]) in style_names for n in range(1, 5))
            ):
                numbers["abv"] = _middle(match)
                break
    return numbers


def _middle(match):
    low, high = match.group(1), match.group(2)
    value = (float(low) + float(high or low)) / 2
    return int(value) if value.is_integer() else value


def parse(request, lexicon):
    return {**read_words(request, lexicon), "numbers": find_numbers(request, lexicon.styles)}
