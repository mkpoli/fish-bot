#!/usr/bin/env python3
"""How Tang verse uses the characters that verse.py asks about.

    python3 make_verse_usage.py <han-variants>/data/blocks <folder with poet.tang.*.json>

Writes verse-usage.json.gz. "forms" gives, for a character of Tang verse that the 《廣韻》 does not have, the form it has, from han-variants
(https://github.com/mkpoli/han-variants). "shares" gives, for a character with a 平 and a 仄 reading, how often it stands where 平 is
due, counted at the second, fourth, sixth and last places of the regulated poems of 《全唐詩》 that keep the pattern
(https://github.com/chinese-poetry/chinese-poetry, MIT). "rhymes" gives the characters that rhyme most often there, by the number of the
同用 group. verse-lines.bin is the set of all lines of 《全唐詩》 as a Bloom filter.
"""
import collections
import gzip
import json
import sys
from pathlib import Path

import verse
from make_lively_forms import PARTIAL

SEEN = 20


def forms(blocks: Path, wanted: set[str]) -> dict[str, str]:
    """The nearest character of the book: the one that most sources pair with it."""
    weights: dict[str, collections.Counter] = collections.defaultdict(collections.Counter)
    for path in sorted(blocks.glob("*.tsv")):
        for line in path.read_text(encoding="utf-8").splitlines():
            columns = line.split("\t")
            if len(columns) < 5 or not set(columns[:2]) & wanted:
                continue
            relations = {one[2:] for one in columns[3].split(",")}
            if relations <= PARTIAL:
                continue
            for here, there in (columns[:2], columns[1::-1]):
                if here in wanted and there in verse.book():
                    weights[here][there] += len(columns[4].split(",")) - 2 * len(relations & PARTIAL)
    return {char: found.most_common(1)[0][0] for char, found in sorted(weights.items()) if found.most_common(1)[0][1] > 0}


def shares(poems: list[list[str]]) -> dict[str, float]:
    due: dict[str, collections.Counter] = collections.defaultdict(collections.Counter)
    for lines in poems:
        faults, _, kinds = verse.pattern(lines, strict=False)
        if faults:
            continue
        for line, kind in zip(lines, kinds):
            tail = verse.TAILS[kind]
            for at in (1, 3, 4):
                due[line[len(line) - 5 + at]][tail[at]] += 1
            if len(line) == 7:
                due[line[1]]["z" if tail[1] == "p" else "p"] += 1
    return {char: round(counts["p"] / sum(counts.values()), 3) for char, counts in sorted(due.items())
            if sum(counts.values()) >= SEEN and len(verse.sounds(char)) == 2 and char in verse.book()}


def rhymes(poems: list[list[str]]) -> dict[str, str]:
    found: dict[int, collections.Counter] = collections.defaultdict(collections.Counter)
    for lines in poems:
        verdict = verse.regulated("，".join(lines), strict=False)
        if verdict.good:
            for char, rhyme, _ in verdict.rhymes:
                for number in verse.NARROW_OF[rhyme]:
                    found[number][char] += 1
    return {str(number): "".join(char for char, _ in counts.most_common(60)) for number, counts in sorted(found.items())}


def keep_lines(texts: list[str]) -> int:
    lines = {line for text in texts for line in verse.lines_of(text) if len(line) >= 5}
    kept = bytearray(verse.LINE_BITS >> 3)
    for line in lines:
        for place in verse._places(line):
            kept[place >> 3] |= 1 << (place & 7)
    verse.LINES_FILE.write_bytes(kept)
    return len(lines)


def main(blocks: Path, folder: Path) -> None:
    texts = ["".join(poem["paragraphs"]) for path in sorted(folder.glob("poet.tang.*.json")) for poem in json.loads(path.read_text(encoding="utf-8"))]
    unknown = {char for text in texts for line in verse.lines_of(text) for char in line} - set(verse.book())
    usage = {"forms": forms(blocks, unknown), "shares": {}, "rhymes": {}}

    def write() -> None:
        with gzip.GzipFile(verse.USAGE_FILE, "wb", mtime=0) as file:
            file.write(json.dumps(usage, ensure_ascii=False, separators=(",", ":")).encode())
        verse._usage.cache_clear()

    write()
    poems = [lines for text in texts if len(lines := verse.lines_of(text)) in (4, 8) and {len(line) for line in lines} in ({5}, {7})]
    usage["shares"] = shares(poems)
    usage["rhymes"] = rhymes(poems)
    write()
    print(keep_lines(texts), "lines")
    print(len(unknown), "characters are not in the book,", len(usage["forms"]), "of them have a form there;", len(usage["shares"]), "characters with two sounds")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
