"""Checks, and writes, the Lackey scripts that put Subordinates into play.

Compares the Script column of each card with the Subordinates its game text creates: that a button
exists, spawns a card that exists, spawns the right number, and charges the right Force, build
points and tap.

Usage (from scripts/):
  python3 subordinateScripts.py              Report problems in every set. Changes nothing.
  python3 subordinateScripts.py YV LOTA      Report on these sets only.
  python3 subordinateScripts.py YV --fill    Also write scripts for cards whose Script column is blank.

--fill never changes a script that already exists: those are reported, to be fixed by hand.
Only Subordinates the text describes with stats ("take 1 50/2/2 Clone Trooper Subordinate") are
handled. Text that lets the player pick one ("take 1 Mercenary Subordinate") is ignored.
"""
import argparse
import glob
import os
import re
import sys

SETS_FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "starwars", "sets")
SKIPPED_SETS = {"TMR"}  # Not merged yet. Still checked when named on the command line.
NAME, TYPE, TEXT, SCRIPT = 0, 4, 13, 14
COLUMNS = 17

CREATED = re.compile(
    r'(?:\b(?P<count>\d+|X) )?(?P<stats>\d+/[\d*]+/[\d*]+)/? ?'
    r'(?P<name>(?!Subordinate)[A-Z][^|"]*?)(?P<word> Subordinates?\b| with ")')
COST = re.compile(r'\bpay ((?:(?:, | and )?(?:\d+|X) (?:more )?(?:Force|build points?))+)', re.I)
YODA_COST = re.compile(r'\b(\d+ Force) (?:you )?pay\b', re.I)  # Yoda's word order: "3 Force pay ->"
RESOURCE = re.compile(r'\bremove (\d+) counters? from your Resource', re.I)
BUTTON = re.compile(r'<s>(.*?)</s>')
VALID_COMMAND = re.compile(
    r'/(spawn |spawnx\d+ |s |cr90$|player2? stat[12] [+-]\d+$|cc[a-z]+[+-]\d+$|d\d+$|draw \d+$)')


class SetCard:
    def __init__(self, setCode, lineNumber, columns):
        self.setCode = setCode
        self.lineNumber = lineNumber
        self.name = columns[NAME]
        self.isSubordinate = "Subordinate" in columns[TYPE]
        self.stats = "/".join(columns[7:10])
        self.text = columns[TEXT]
        self.script = columns[SCRIPT]


class Creation:
    """One Subordinate that a card's text puts into play, and what it costs."""
    def __init__(self, count, stats, name, force, build, tap, counters, deploy, variable, trigger):
        self.count = count          # None when the text says X
        self.stats = stats
        self.name = name
        self.force = force
        self.build = build
        self.tap = tap
        self.counters = counters    # Resource counters: Lackey can't remove these, so players are told to
        self.deploy = deploy
        self.variable = variable    # The cost has an X, so it can't be checked or written
        self.trigger = trigger

    def cost(self):
        return (self.force, self.build, self.tap)


class Button:
    def __init__(self, body):
        function = re.search(r'<f>(.*?)</f>', body)
        label = re.search(r'<l>(.*?)</l>', body)
        self.label = label.group(1) if label else ""
        self.commands = [c.lstrip() for c in function.group(1).split(";")] if function else []
        self.spawns = []
        self.force = self.build = 0
        self.tap = "/cr90" in [c.strip() for c in self.commands]
        for command in self.commands:
            spawn = re.match(r'/spawn(?:x(\d+))? (.*)', command)
            stat = re.match(r'/player stat([12]) ([+-]\d+) *$', command)
            if spawn:
                self.spawns += [spawn.group(2)] * int(spawn.group(1) or 1)
            elif stat and stat.group(1) == "1":
                self.force -= int(stat.group(2))
            elif stat:
                self.build -= int(stat.group(2))

    def cost(self):
        return (self.force, self.build, self.tap)


def baseName(name):
    """The name without a version, such as (A), (Sub) or {AGD}, and without a plural s."""
    return re.sub(r' [({][^)}]*[)}]$', '', name.strip()).lower().rstrip("s")


def readCards(path):
    setCode = os.path.basename(path)[:-4]
    with open(path, encoding="latin-1", newline="") as setFile:
        for number, line in enumerate(setFile, 1):
            columns = line.rstrip("\r\n").split("\t")
            if number > 1 and len(columns) >= COLUMNS:
                yield SetCard(setCode, number, columns)


def readCost(words):
    force = build = 0
    variable = False
    for amount, kind in re.findall(r'(\d+|X) (?:more )?(Force|build)', words, re.I):
        if amount.upper() == "X":
            variable = True
        elif kind.lower() == "force":
            force += int(amount)
        else:
            build += int(amount)
    return force, build, variable


def findCreations(card):
    creations = []
    shortName = re.split(r" [({]|,", card.name)[0]
    firstWord = shortName.split(" ")[0]
    tapsItself = re.compile(
        r'\btap (?:it\b|this unit|%s|%s\b)' % (re.escape(shortName), re.escape(firstWord)), re.I)
    for ability in card.text.split("|"):
        previous = None
        for match in CREATED.finditer(ability):
            before = ability[:match.start()]
            if not re.search(r'\b(?:takes?|puts?|choose)\b', before, re.I):
                continue
            # A Subordinate created by the quoted text of another Subordinate belongs to that one
            if previous is not None and ability[previous:match.start()].count('"') % 2:
                continue
            previous = match.start()
            header, arrow, rest = before.rpartition("->")
            if arrow:
                # An ability granted to another unit is in quotes: its cost starts at the quote
                costWords = header[header.rfind('"') + 1:]
                tap = bool(re.search(r'\[Tap\]', costWords, re.I))
                trigger = ""
            else:
                costWords = before
                # "If the roll is 5, tap this unit. If it is 1, take ...": the tap is a different outcome
                last = before.rsplit(". ", 1)[-1]
                separate = re.match(r'If (?!you do|they do)', last)
                tap = bool(tapsItself.search(last if separate else before))
                trigger = before
            payments = COST.findall(costWords) or YODA_COST.findall(costWords)
            force, build, variable = readCost(payments[-1]) if payments else (0, 0, False)
            variable = variable or bool(re.search(r'\bup to \d+ (?:Force|build)', costWords))
            counters = RESOURCE.search(costWords)
            count = match.group("count") or "1"
            creations.append(Creation(
                None if count == "X" else int(count), match.group("stats"), match.group("name"),
                force, build, tap, int(counters.group(1)) if counters else 0,
                bool(re.match(r'\s*(?:Deploy:|When you deploy)', ability)), variable, trigger))
    return creations


def findSubordinate(creation, setCode, subordinates):
    """The card to spawn: same name, then the same stats, then the same set. None if unclear."""
    found = [c for c in subordinates if baseName(c.name) == baseName(creation.name)]
    for test in (lambda c: c.stats == creation.stats, lambda c: c.setCode == setCode):
        found = [c for c in found if test(c)] or found
    return found[0] if len(found) == 1 else None


def describeCost(force, build, tap):
    parts = (["tap"] if tap else []) + (["%d BP" % build] if build else []) + (
        ["%d Force" % force] if force else [])
    return " + ".join(parts) or "free"


def checkCard(card, creations, subordinates, allNames):
    problems = []
    buttons = [Button(body) for body in BUTTON.findall(card.script)]
    if card.script.strip() and not buttons:
        problems.append("Script column isn't a script: " + card.script.strip()[:40])
    for button in buttons:
        for command in button.commands:
            if command and not VALID_COMMAND.match(command.rstrip()):
                problems.append("Lackey won't understand: " + command[:60])
        for name in sorted(set(button.spawns)):
            if name not in allNames:
                close = [n for n in allNames if n.lower() == name.strip().lower()]
                problems.append("spawns '%s', %s" % (
                    name, "but the card is '%s'" % close[0] if close else "which doesn't exist"))
    for creation in creations:
        matching = [b for b in buttons if baseName(creation.name) in map(baseName, b.spawns)]
        if not matching:
            problems.append("no button for " + creation.name)
            continue
        if creation.variable or creation.count is None:
            continue
        paid = [b for b in matching if b.cost() == creation.cost()]
        if not paid:
            problems.append("%s costs %s, but the script charges %s" % (
                creation.name, describeCost(*creation.cost()),
                " or ".join(describeCost(*b.cost()) for b in matching)))
        elif not any(len(b.spawns) == creation.count for b in paid):
            problems.append("%s: text makes %d, script makes %d" % (
                creation.name, creation.count, len(paid[0].spawns)))
    return problems


def buildButton(card, creation, target):
    """A button in the style of the existing scripts, such as ALTA's."""
    force, build, tap = creation.cost()
    name = creation.name
    many = creation.count > 1
    labelCost = ("%dBP" % build if build else "") + (" and " if build and force else "") + (
        "%d Force" % force if force else "")
    label = " and ".join((["Tap"] if tap else []) + (["Pay " + labelCost] if labelCost else []))
    label = (label + " to spawn " if label else "Spawn ") + ("%d " % creation.count if many else "") + name
    article = "%d" % creation.count if many else ("an" if name[0] in "AEIOU" else "a")
    message = "spawns %s %s subordinate%s using %s" % (article, name, "s" if many else "", card.name)
    if labelCost:
        message = "pays %s to %s" % (labelCost, message.replace("spawns", "spawn", 1))
    if tap:
        message = "taps %s and %s" % (card.name, message.replace(" using " + card.name, ""))
    if creation.counters:
        message += " and MUST now remove %d counter%s from their Resource" % (
            creation.counters, "s" if creation.counters > 1 else "")
    commands = ["/spawn " + target.name.strip()] * creation.count
    if tap:
        commands.append("/cr90")
    if build:
        commands.append("/player stat2 -%d" % build)
    if force:
        commands.append("/player stat1 -%d" % force)
    commands.append("/s " + message.replace(";", ","))
    # <a>y</a> runs the button by itself on deployment, so only for what is free and not optional
    automatic = creation.deploy and not (force or build or tap or creation.counters
                                         or re.search(r'\bmay\b', creation.trigger))
    return "<s>%s<l>%s</l><f>%s</f></s>" % ("<a>y</a>" if automatic else "", label, ";".join(commands))


def fillScript(path, card, script):
    with open(path, encoding="latin-1", newline="") as setFile:
        lines = setFile.readlines()
    columns = lines[card.lineNumber - 1].split("\t")
    assert columns[NAME] == card.name and not columns[SCRIPT].strip()
    columns[SCRIPT] = script
    lines[card.lineNumber - 1] = "\t".join(columns)
    with open(path, "w", encoding="latin-1", newline="") as setFile:
        setFile.writelines(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("sets", nargs="*", help="set codes to check (default: all)")
    parser.add_argument("--fill", action="store_true", help="write scripts for cards that have none")
    args = parser.parse_args()

    paths = {os.path.basename(p)[:-4]: p for p in sorted(glob.glob(os.path.join(SETS_FOLDER, "*.txt")))}
    wanted = [s.upper() for s in args.sets] or [s for s in paths if s not in SKIPPED_SETS]
    unknown = [s for s in wanted if s not in paths]
    if unknown:
        sys.exit("No set file for: " + ", ".join(unknown))

    cards = [card for s in paths if s in wanted or s not in SKIPPED_SETS for card in readCards(paths[s])]
    subordinates = [c for c in cards if c.isSubordinate]
    # Lackey ignores a stray space at either end of a card's name, but not one in a /spawn command
    allNames = {c.name.strip() for c in cards}

    problemCount = filled = 0
    for card in cards:
        if card.setCode not in wanted:
            continue
        creations = findCreations(card)
        problems = checkCard(card, creations, subordinates, allNames)
        if args.fill and creations and not card.script.strip():
            targets = [findSubordinate(c, card.setCode, subordinates) for c in creations]
            if all(targets) and not any(c.variable or c.count is None for c in creations):
                script = "".join(buildButton(card, c, t) for c, t in zip(creations, targets))
                fillScript(paths[card.setCode], card, script)
                print("%s:%d %s\n    WROTE %s" % (card.setCode, card.lineNumber, card.name, script))
                filled += 1
                continue
            problems.append("can't be written automatically (unclear Subordinate, or a cost of X)")
        if problems:
            problemCount += 1
            print("%s:%d %s" % (card.setCode, card.lineNumber, card.name))
            for problem in problems:
                print("    " + problem)
    print("\n%d cards with problems%s" % (problemCount, ", %d scripts written" % filled if args.fill else ""))


if __name__ == "__main__":
    main()
