"""List subtype words that appear on only a few cards, to help spot misspellings.

Usage: python rareSubtypes.py [--max 2]

Many rare words are legitimate. Words that closely resemble a more common
subtype word are listed first, with the likely intended word.
"""
import argparse
import difflib
import glob
import os
import re
from collections import defaultdict

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
SETS_FOLDER = os.path.join(SCRIPT_DIR, "..", "starwars", "sets")
IGNORED_SETS = ["HELP.txt"]

NAME, SUBTYPE = 0, 5
# Reprints repeat the original's subtype, so count them as the same card
REPRINT = re.compile(r"\s*\((Promo|LEGO|Starter|Preview)[^)]*\)", re.IGNORECASE)


def load_words():
    """Map each subtype word to {base card name: [(location, full subtype), ...]}."""
    words = defaultdict(lambda: defaultdict(list))
    for path in sorted(glob.glob(os.path.join(SETS_FOLDER, "*.txt"))):
        filename = os.path.basename(path)
        if filename in IGNORED_SETS:
            continue
        with open(path, encoding="ISO-8859-1") as set_file:
            next(set_file, None)  # header
            for line_number, line in enumerate(set_file, 2):
                columns = line.rstrip("\n").split("\t")
                if len(columns) <= SUBTYPE:
                    continue
                base_name = REPRINT.sub("", columns[NAME]).strip()
                location = "%s:%d" % (filename, line_number)
                for word in set(re.split(r"[\s/]+", columns[SUBTYPE])) - {"", "-"}:
                    words[word][base_name].append((location, columns[SUBTYPE]))
    return words


def closest_common(word, common):
    """Return the most similar word that is used more often, or None."""
    by_lower = {c.lower(): c for c in common if c != word}
    if word.lower() in by_lower:
        return by_lower[word.lower()]
    matches = difflib.get_close_matches(word.lower(), by_lower, n=1, cutoff=0.75)
    return by_lower[matches[0]] if matches else None


def show(word, cards, suggestion=None):
    hint = "  -> %s?" % suggestion if suggestion else ""
    print(ascii(word)[1:-1] + hint)
    for name, uses in cards.items():
        for location, subtype in uses:
            print("    " + ascii("%s  %s  [%s]" % (location, name, subtype))[1:-1])


def main():
    parser = argparse.ArgumentParser(description="List rarely used subtype words.")
    parser.add_argument("--max", type=int, default=2,
                        help="show words used on at most this many cards (default 2)")
    args = parser.parse_args()

    words = load_words()
    rare = sorted(w for w in words if len(words[w]) <= args.max)
    common = [w for w in words if len(words[w]) > args.max]
    suggestions = {w: closest_common(w, common) for w in rare}

    print("=== Similar to a more common word ===")
    for word in rare:
        if suggestions[word]:
            show(word, words[word], suggestions[word])
    print("\n=== Other rare words ===")
    for word in rare:
        if not suggestions[word]:
            show(word, words[word])
    print("\n%d rare words out of %d" % (len(rare), len(words)))


if __name__ == "__main__":
    main()
