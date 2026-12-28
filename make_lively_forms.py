#!/usr/bin/env python3
"""Collect the 異體字 that 大肥魚 may write for a character, with the entry that attests each.

    python3 make_lively_forms.py <han-variants>/data/blocks ids-corpus.tsv.gz

han-variants (https://github.com/mkpoli/han-variants) gives the pairs with their relations and sources. A pair is taken when a
dictionary, a rhyme book, a stone or manuscript corpus or 珍字集覽 has the form under the character. Left out are pairs that share
only one meaning, simplified and Japanese forms, forms that are a common character of their own or belong to several characters,
and characters that stand for two words. The result is lively-forms.json.gz beside this file:
{character: [[form, number of sources, [entry, ...], 1 when it shares a part with the character and so reads at first sight], ...]}.
"""
import collections
import gzip
import json
import re
import sys
from pathlib import Path

PARTIAL = {"semantic", "specialized-semantic", "overlap", "borrowed", "non-cognate", "spoofing", "substitute"}
MODERN = {"simplified", "shinjitai", "regional", "cursive", "pua", "compatibility"}
MODERN_SOURCES = {"joyokanjihyo", "mj-kanji", "doon", "han-simplified", "xinhua12"}
ATTESTING = {"moedict-variants", "classical-dicts", "koryo-tripitaka", "hng-basic-data", "rcc", "hdic", "cbeta", "cjkvi-variants", "chd", "yitizi", "unihan"}
# Marks that a pair with this many attesting sources may carry: Unihan's "semantic" is the same meaning, and lists of old forms call 朙 and 旹 so.
WELL_ATTESTED, HARMLESS = 4, {"semantic", "overlap", "shinjitai"}
# One entry of these is enough.
DICTIONARIES = {"moedict-variants", "classical-dicts", "koryo-tripitaka", "hng-basic-data", "rcc", "hdic"}
# Those whose subject is the forms of a character.
VARIANT_DICTIONARIES = {"moedict-variants", "koryo-tripitaka", "hng-basic-data", "rcc", "cbeta"}
NAMED = {"hng-basic-data": "HNG", "cbeta": "CBETA"}
# Characters of two words, where a form may belong to the other one: 后/後, 乾/幹, 只/隻, 著 as a particle.
TWO_WORDS = set("只著着且否乾幹干里后後發髮复復台臺云雲几幾余餘征徵制製系係繫卜蔔丑醜斗鬥谷穀面麵沈瀋御禦松鬆表錶范範須鬚致緻向嚮郁鬱沖衝并並")
# Forms that are a rude or a modern word somewhere, whatever a dictionary has them for.
NEVER = set("囸吥𠇂冇乜嘅仔咁囧槑")
# Forms with a word of their own: 瞾 is the name of 武則天, 斆 is to teach, 偁 to raise, 譍 to answer, 垷 to plaster, 覀 a part of characters, 姏 an old woman.
OWN_WORD = set("瞾曌斆偁譍垷覀姏")


# Strokes that nearly every character has tell a reader nothing.
TOO_SMALL = set("一丨丶丿乙亅二亠八十冂冖凵口丷丆乚𠃌𠄌㇏")


def encodes(char: str, codec: str) -> bytes:
    try:
        return char.encode(codec)
    except UnicodeEncodeError:
        return b""


def common(char: str) -> bool:
    """Whether readers know a character as one of its own: in GB 2312, the first level of Big5 or of JIS X 0208."""
    big5, japanese = encodes(char, "big5"), encodes(char, "euc_jp")
    return bool(encodes(char, "gb2312")) or (len(big5) == 2 and 0xA440 <= int.from_bytes(big5, "big") <= 0xC67E) or (len(japanese) == 2 and japanese[0] < 0xD0)


def entries(sources: set[str], references: str) -> list[str]:
    """The entries that attest a pair, in words for the chat."""
    found = []
    for one in (part.strip() for part in references.split(";")):
        if re.fullmatch(r"[ABC]\d{5}-\d{3}(?:-\d+)*", one):
            found.append(f"《異體字字典》{one}")
        elif match := re.fullmatch(r"(\w+):(\w+)", one):
            # 今作 and 正作 tell what the character became, often another word.
            if match[1] != "moe" and match[2] not in ("今作", "正作"):
                found.append(f"《{match[1]}》{match[2]}")
        elif one.startswith("#") and "koryo-tripitaka" in sources:
            found.append(f"《高麗大藏經異體字典》{one}")
        elif re.fullmatch(r"R\+[0-9A-F]{4,}", one):
            found.append(f"珍字集覽 {one}")
    return list(dict.fromkeys([*found, *(name for source, name in NAMED.items() if source in sources)]))


def parts_of(corpus: dict[str, str], char: str, depth: int = 3) -> set[str]:
    """The parts of a character down to a depth, itself left out when it is made of others."""
    ids = corpus.get(char, char)
    if depth == 0 or ids == char:
        return {char}
    return {part for one in ids if "\u3400" <= one <= "\U0003ffff" or "\u2e80" <= one <= "\u2fdf" for part in {one, *parts_of(corpus, one, depth - 1)}}


def read_ids(path: Path) -> dict[str, str]:
    """One description of each character, from the corpus as tab-separated lines."""
    found = {}
    with gzip.open(path, "rt", encoding="utf-8") as file:
        for line in file:
            char, _, rest = line.rstrip("\n").partition("\t")
            if len(char) == 1 and rest:
                found[char] = re.sub(r"\([^)]*\)|\[[^\]]*\]", "", rest.split()[0])
    return found


def main(blocks: Path, ids: Path) -> None:
    corpus = read_ids(ids)
    pairs, bases, headwords = [], collections.defaultdict(set), set()
    for path in sorted(blocks.glob("*.tsv")):
        for line in path.read_text().splitlines():
            base, form, _, relations, sources, *rest = [*line.split("\t"), "", ""][:6]
            if len(base) != 1 or len(form) != 1 or not re.search(r"(?:>|=):(?:variant|z)\b", relations):
                continue
            if len(base) == 1 and ">:variant" in relations and re.search(r"\b[ABC]\d{5}-\d{3}", rest[0] if rest else ""):
                # The 異體字字典 has forms under it, so it is a character of its own.
                headwords.add(base)
            kinds, named = {one[2:] for one in relations.split(",")}, set(sources.split(","))
            if named & ATTESTING:
                bases[form].add(base)
            pairs.append((base, form, kinds, named, rest[0] if rest else ""))
    out = collections.defaultdict(list)
    for base, form, kinds, named, references in pairs:
        code = ord(form)
        if (not encodes(base, "big5") or base in TWO_WORDS or form in NEVER | OWN_WORD or named & MODERN_SOURCES or not named & DICTIONARIES
                or 0xF900 <= code <= 0xFAFF or 0x2F800 <= code <= 0x2FA1F or 0xE000 <= code <= 0xF8FF or common(form)):
            continue
        # The form is written for this character alone, so far as readers would know the other.
        if {one for one in bases[form] if common(one)} - {base}:
            continue
        found = entries(named, references)
        count = len(named & ATTESTING)
        # 亦作 and 或作 in a rhyme book often hold for one sense only (琀 for 含, 鉌 for 和). Alone they do not suffice; 古文, 古作 and 俗作 do.
        if form in headwords or (not named & VARIANT_DICTIONARIES and not re.search(r"古文|籀文|古作|俗作|字同", references)):
            continue
        doubtful = (PARTIAL | MODERN) - (HARMLESS if count >= WELL_ATTESTED else set())
        if kinds & doubtful or not found or (count < 2 and bases[form] != {base}):
            continue
        near = parts_of(corpus, base) & parts_of(corpus, form) - TOO_SMALL
        out[base].append([form, count, found, int(bool(near))])
    data = json.dumps(dict(sorted(out.items())), ensure_ascii=False, separators=(",", ":")).encode()
    Path(__file__).with_name("lively-forms.json.gz").write_bytes(gzip.compress(data, 9, mtime=0))
    print(f"{sum(map(len, out.values()))} forms of {len(out)} characters")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
