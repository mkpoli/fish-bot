"""Whether a Chinese verse keeps its form, by the sounds of the 《廣韻》.

Regulated verse (絕句, 律詩, 對句) is held against the tone pattern, the two halves of a couplet, the joints between couplets and the
同用 groups of rhymes. Old verse (古詩, 古絕) is held against wider groups of rhymes alone. Haiku and 시조 are counted, 六八 and
English verse are held against their rhymes. Every fault names its rule."""

from __future__ import annotations

import collections.abc
import contextlib
import contextvars
import dataclasses
import functools
import gzip
import hashlib
import itertools
import json
import random
import re
import unicodedata
from collections.abc import Iterable, Iterator, Mapping, Sequence
from pathlib import Path

GUANGYUN_FILE = Path(__file__).resolve().parent / "guangyun.json.gz"
# "forms": what the book writes for a character it does not have. "shares": for a character with a 平 and a 仄 reading, how often Tang
# regulated verse has it where 平 is due, from 0 to 1.
USAGE_FILE = Path(__file__).resolve().parent / "verse-usage.json.gz"
LINES_FILE = Path(__file__).resolve().parent / "verse-lines.bin"
HAN = "㐀-鿿豈-龎\U00020000-\U0003ffff"
# 同用: the rhymes that a regulated poem may mix, following the Jingde 《廣韻》 (1008) / Dai Zhen & Duan Yucai four-tone
# alignment (文|欣, 吻|隱, 問|焮, 物|迄 all separate; 琰忝/豏檻/儼范 and 豔㮇/陷鑑/釅梵 aligned with 平/入), by 平, 上, 去, 入.
TOGETHER = (
    "東|冬鍾|江|支脂之|微|魚|虞模|齊|佳皆|灰咍|真諄臻|文|欣|元魂痕|寒桓|刪山|先仙|蕭宵|肴|豪|歌戈|麻|陽唐|庚耕清|青|蒸登|尤侯幽|侵|覃談|鹽添|咸銜|嚴凡",
    "董|腫|講|紙旨止|尾|語|麌姥|薺|蟹駭|賄海|軫準|吻|隱|阮混很|旱緩|潸產|銑獮|篠小|巧|晧|哿果|馬|養蕩|梗耿靜|迥|拯等|有厚黝|寑|感敢|琰忝|豏檻|儼范",
    "送|宋用|絳|寘至志|未|御|遇暮|霽祭|泰|卦怪夬|隊代|廢|震稕|問|焮|願慁恨|翰換|諫襇|霰線|嘯笑|效|号|箇過|禡|漾宕|映諍勁|徑|證嶝|宥候幼|沁|勘闞|豔㮇|陷鑑|釅梵",
    "屋|沃燭|覺|質術櫛|物|迄|月沒|曷末|黠鎋|屑薛|藥鐸|陌麥昔|錫|職德|緝|合盍|葉怗|洽狎|業乏")
# Same-tone star-neighborhood edges (近鄰圖) for old verse and regulated first-line borrowing: each rhyme is adjacent to
# its own 同用 group plus these direct phonetic neighbors (no transitive chaining across two hops).
_NEIGHBOR_EDGES: tuple[tuple[str, str], ...] = (
    # 平聲
    ("東", "冬鍾"), ("冬鍾", "江"), ("江", "陽唐"),
    ("支脂之", "微"), ("支脂之", "齊"), ("微", "齊"), ("佳皆", "灰咍"), ("佳皆", "齊"), ("齊", "灰咍"), ("佳皆", "麻"),
    ("魚", "虞模"),
    ("真諄臻", "文"), ("真諄臻", "欣"), ("文", "欣"), ("真諄臻", "魂痕"), ("文", "魂痕"),
    ("元", "魂痕"), ("元", "先仙"), ("元", "寒桓"), ("寒桓", "刪山"), ("寒桓", "先仙"), ("刪山", "先仙"),
    ("蕭宵", "豪"), ("蕭宵", "肴"), ("肴", "豪"),
    ("歌戈", "麻"),
    ("庚耕清", "青"),
    ("覃談", "咸銜"), ("鹽添", "咸銜"), ("鹽添", "嚴凡"), ("咸銜", "嚴凡"),
    # 上聲
    ("董", "腫"), ("腫", "講"), ("講", "養蕩"),
    ("紙旨止", "尾"), ("紙旨止", "薺"), ("尾", "薺"), ("蟹駭", "賄海"), ("蟹駭", "薺"), ("薺", "賄海"), ("蟹駭", "馬"),
    ("語", "麌姥"),
    ("軫準", "吻"), ("軫準", "隱"), ("吻", "隱"), ("軫準", "混很"), ("吻", "混很"),
    ("阮", "混很"), ("阮", "銑獮"), ("阮", "旱緩"), ("旱緩", "潸產"), ("旱緩", "銑獮"), ("潸產", "銑獮"),
    ("篠小", "晧"), ("篠小", "巧"), ("巧", "晧"),
    ("哿果", "馬"),
    ("梗耿靜", "迥"),
    ("感敢", "豏檻"), ("琰忝", "豏檻"), ("琰忝", "儼范"), ("豏檻", "儼范"),
    # 去聲 (泰/廢 bridge 隊代, 卦怪夬, 霽祭; 廢 also bridges 未)
    ("送", "宋用"), ("宋用", "絳"), ("絳", "漾宕"),
    ("寘至志", "未"), ("寘至志", "霽祭"), ("未", "霽祭"), ("卦怪夬", "隊代"), ("卦怪夬", "霽祭"), ("霽祭", "隊代"), ("卦怪夬", "禡"),
    ("泰", "隊代"), ("泰", "卦怪夬"), ("泰", "霽祭"), ("廢", "隊代"), ("廢", "卦怪夬"), ("廢", "霽祭"), ("廢", "未"),
    ("御", "遇暮"),
    ("震稕", "問"), ("震稕", "焮"), ("問", "焮"), ("震稕", "慁恨"), ("問", "慁恨"),
    ("願", "慁恨"), ("願", "霰線"), ("願", "翰換"), ("翰換", "諫襇"), ("翰換", "霰線"), ("諫襇", "霰線"),
    ("嘯笑", "号"), ("嘯笑", "效"), ("效", "号"),
    ("箇過", "禡"),
    ("映諍勁", "徑"),
    ("勘闞", "陷鑑"), ("豔㮇", "陷鑑"), ("豔㮇", "釅梵"), ("陷鑑", "釅梵"),
    # 入聲 (adds 陌麥昔↔職德, 錫↔職德, 月↔物)
    ("屋", "沃燭"), ("沃燭", "覺"), ("覺", "藥鐸"),
    ("質術櫛", "物"), ("質術櫛", "迄"), ("物", "迄"), ("質術櫛", "沒"), ("物", "沒"),
    ("月", "沒"), ("月", "物"), ("月", "屑薛"), ("月", "曷末"), ("曷末", "黠鎋"), ("曷末", "屑薛"), ("黠鎋", "屑薛"),
    ("陌麥昔", "錫"), ("陌麥昔", "職德"), ("錫", "職德"),
    ("合盍", "洽狎"), ("葉怗", "洽狎"), ("葉怗", "業乏"), ("洽狎", "業乏"),
)
# Limited same-rhyme-series 上去通押 pairs for old verse (never mixing 平 or 入).
_SHANG_QU_PAIRS: tuple[tuple[str, str], ...] = (
    ("董", "送"), ("腫", "宋用"), ("講", "絳"),
    ("紙旨止", "寘至志"), ("尾", "未"), ("語", "御"), ("麌姥", "遇暮"), ("語麌姥", "御遇暮"),
    ("薺", "霽祭"), ("蟹駭", "卦怪夬"), ("賄海", "隊代"),
    ("軫準", "震稕"), ("吻", "問"), ("隱", "焮"), ("阮混很", "願慁恨"),
    ("旱緩", "翰換"), ("潸產", "諫襇"), ("銑獮", "霰線"),
    ("篠小", "嘯笑"), ("巧", "效"), ("晧", "号"), ("哿果", "箇過"), ("馬", "禡"),
    ("養蕩", "漾宕"), ("梗耿靜", "映諍勁"), ("迥", "徑"), ("拯等", "證嶝"),
    ("有厚黝", "宥候幼"), ("寑", "沁"), ("感敢", "勘闞"), ("琰忝", "豔㮇"), ("豏檻", "陷鑑"), ("儼范", "釅梵"),
)


def _groups(kinds: Iterable[str]) -> dict[str, frozenset[int]]:
    found: dict[str, set[int]] = {}
    for number, group in enumerate(group for kind in kinds for group in kind.split("|")):
        for rhyme in group:
            found.setdefault(rhyme, set()).add(number)
    return {rhyme: frozenset(numbers) for rhyme, numbers in found.items()}


def _build_neighbors(base_groups: Iterable[str], edges: Iterable[tuple[str, str]]) -> dict[str, frozenset[str]]:
    adj: dict[str, set[str]] = {}
    for kind in base_groups:
        for group in kind.split("|"):
            for rhyme in group:
                adj.setdefault(rhyme, set()).update(group)
    for left, right in edges:
        for a in left:
            adj.setdefault(a, set()).update(right)
        for b in right:
            adj.setdefault(b, set()).update(left)
    return {rhyme: frozenset(peers) for rhyme, peers in adj.items()}


NARROW_OF = _groups(TOGETHER)
NEIGHBORS = _build_neighbors(TOGETHER, _NEIGHBOR_EDGES)
SHANG_QU_NEIGHBORS = _build_neighbors((), _SHANG_QU_PAIRS)
# The two characters of a line that count (二四六分明), and how the last five sound, for each kind of line: 平 is "p", 仄 is "z".
TAILS = {"zp": "zzppz", "pp": "ppzzp", "pz": "pppzz", "zz": "zzzpp"}
# A line begins (second character) with one sound and ends with one: what each kind is called.
KINDS = {("z", "z"): "zp", ("p", "p"): "pp", ("p", "z"): "pz", ("z", "p"): "zz"}


# Readings that Tang verse uses and the 《廣韻》 lacks (from 《集韻》 / 《廣韻》 cross-references).
JIYUN: dict[str, tuple[str, str, str]] = {
    "忘": ("p", "陽", "武方"),
    "涯": ("p", "麻", "牛加"),
    "漫": ("p", "桓", "謨官"),
    "歎": ("p", "寒", "他干"),
}
# Polyphonic characters whose minority tone is a common distinct sense (中 陟仲切, 難 奴案切, 望 武方切) and must stay under strict=True.
KEEP_BOTH_TONES: frozenset[str] = frozenset({"中", "難", "望"})


@dataclasses.dataclass(frozen=True)
class Reading:
    sound: str  # "p" for 平, "z" for 上去入
    rhyme: str
    fanqie: str


class Entries(collections.abc.Mapping):
    """The entries of the 《廣韻》 by character: rhyme, 反切, place in the sound system, number of the 小韻, gloss. They are kept as
    text and read when they are asked for, which takes a tenth of the memory."""

    def __init__(self, path: Path = GUANGYUN_FILE) -> None:
        with gzip.open(path, "rb") as handle:
            lines = (line.rstrip(b",\n").partition(b":") for line in handle if line.startswith(b'"'))
            self._lines = {json.loads(char): entries for char, _, entries in lines}

    def __getitem__(self, char: str) -> list[tuple[str, str, str, str, str]]:
        return [tuple(entry) for entry in json.loads(self._lines[char])]

    def __contains__(self, char: object) -> bool:
        return char in self._lines

    def __iter__(self) -> Iterator[str]:
        return iter(self._lines)

    def __len__(self) -> int:
        return len(self._lines)


@functools.lru_cache(maxsize=1)
def book() -> Entries:
    return Entries()


@functools.lru_cache(maxsize=2048)
def _book_readings(char: str) -> tuple[Reading, ...]:
    found = tuple(Reading("p" if place.endswith("平") else "z", rhyme, fanqie) for rhyme, fanqie, place, *_ in book().get(char, ()))
    return (*found, Reading(*JIYUN[char])) if char in JIYUN else found


@functools.lru_cache(maxsize=1)
def _usage() -> dict[str, dict]:
    try:
        with gzip.open(USAGE_FILE, "rt", encoding="utf-8") as handle:
            return json.load(handle)
    except OSError:
        return {"forms": {}, "shares": {}}


# The reading that a character has in the verse at hand, by its 反切.
_MEANT: contextvars.ContextVar[Mapping[str, str]] = contextvars.ContextVar("meant", default={})


@contextlib.contextmanager
def meaning(chosen: Mapping[str, str]) -> Iterator[None]:
    """Inside, a character has only the reading that is chosen for it."""
    token = _MEANT.set({**_MEANT.get(), **chosen})
    try:
        yield
    finally:
        _MEANT.reset(token)


def readings(char: str, *, strict: bool = False) -> tuple[Reading, ...]:
    """The readings of a character, also of one that the book writes otherwise. A strict look leaves out what Tang verse hardly uses."""
    meant = _MEANT.get().get(char)
    char = char if char in book() else _usage()["forms"].get(char, "")
    known = _book_readings(char)
    if meant:
        return tuple(one for one in known if one.fanqie == meant)
    share = _usage()["shares"].get(char)
    if strict and char not in KEEP_BOTH_TONES and share is not None and not 0.1 < share < 0.9:
        return tuple(one for one in known if one.sound == ("p" if share >= 0.9 else "z"))
    return known


def sounds(char: str, *, strict: bool = False) -> set[str]:
    return {one.sound for one in readings(char, strict=strict)}


@dataclasses.dataclass(frozen=True)
class Fault:
    rule: str
    where: str

    def __str__(self) -> str:
        return f"{self.rule}：{self.where}"


@dataclasses.dataclass(frozen=True)
class Verdict:
    form: str
    faults: tuple[Fault, ...]
    notes: tuple[str, ...] = ()
    rhymes: tuple[tuple[str, str, str], ...] = ()  # character, rhyme, 反切

    @property
    def good(self) -> bool:
        return not self.faults


def lines_of(text: str) -> list[str]:
    text = re.sub(r"[（(\[［【〔][^）)\]］】〕]*[）)\]］】〕]", "", text)  # Notes of an edition.
    return [line for line in re.split(rf"[^{HAN}]+", text) if line]


def _line_faults(line: str, kind: str, partner_saves: bool, strict: bool) -> tuple[list[Fault], list[str]]:
    """What is wrong in one line of a kind, and what is unusual and allowed. `partner_saves` is whether the line after it has 平 at the third
    place of its last five."""
    tones = [sounds(char, strict=strict) for char in line]
    tail, want = tones[-5:], TAILS[kind]
    faults, notes = [], []
    for char, heard in zip(line, tones):
        if not heard:
            faults.append(Fault("無音", f"「{char}」不見於《廣韻》"))

    def only(at: int, sound: str) -> bool:
        return tail[at] == {sound}

    if len(line) == 7 and tones[1] and (due := "z" if want[1] == "p" else "p") not in tones[1]:
        faults.append(Fault("平仄", f"「{line}」第二字「{line[1]}」當{'平' if due == 'p' else '仄'}"))
    shift = len(line) - 5
    # 平平仄平仄 stands for 平平平仄仄. Tang poets have a 仄 before it at times (昔聞洞庭水), new verse does not.
    turned = kind == "pz" and ("p" in tail[0] or not strict) and "p" in tail[1] and "z" in tail[2] and "p" in tail[3] and "z" not in tail[3] and "z" in tail[4]
    if turned:
        return faults, [f"「{line}」平平仄平仄"]
    for at in (1, 3, 4):
        if tail[at] and want[at] not in tail[at]:
            if kind == "zp" and at == 3 and partner_saves:
                notes.append(f"「{line}」拗，下句第{shift + 3}字救")
                continue
            faults.append(Fault("平仄", f"「{line}」第{'一二三四五六七'[shift + at]}字「{line[shift + at]}」當{'平' if want[at] == 'p' else '仄'}"))
    if kind == "pp" and only(0, "z") and only(2, "z"):
        faults.append(Fault("孤平", f"「{line}」"))
    elif kind == "pp" and only(0, "z") and "p" in tail[2]:
        notes.append(f"「{line}」本句自救")
    if kind == "zz" and only(2, "p") and only(3, "p") and only(4, "p"):
        faults.append(Fault("三平尾", f"「{line}」"))
    if kind == "pz" and only(2, "z") and only(3, "z") and only(4, "z"):
        # Tang poets have it in one regulated poem of six, so it counts for new verse alone.
        (faults if strict else notes).append(Fault("三仄尾", f"「{line}」") if strict else f"「{line}」三仄尾")
    return faults, notes


def _rhymes(chars: Sequence[str], sound: str | None, groups: Mapping[str, frozenset[int]], strict: bool) -> list[tuple[Reading, ...]]:
    """Every way in which the characters rhyme."""
    each = [[one for one in readings(char, strict=strict) if sound is None or one.sound == sound] for char in chars]
    common = set.intersection(*({number for one in options for number in groups.get(one.rhyme, ())} for options in each)) if each and all(each) else set()
    return [tuple(next(one for one in options if number in groups.get(one.rhyme, ())) for options in each) for number in sorted(common)]


def _near_rhymes(chars: Sequence[str], sound: str | None, strict: bool, *, allow_shang_qu: bool = False) -> tuple[tuple[Reading, ...], bool] | None:
    """Match characters within a same-tone star-neighborhood (center must be present among the characters' own rhymes).
    Returns (readings, used_shang_qu) or None."""
    exact = _rhymes(chars, sound, NARROW_OF, strict)
    if exact:
        return exact[0], False
    each = [[one for one in readings(char, strict=strict) if sound is None or one.sound == sound] for char in chars]
    if not each or not all(each):
        return None
    centers = sorted({one.rhyme for options in each for one in options})
    for center in centers:
        allowed = NEIGHBORS.get(center, frozenset((center,)))
        if all(any(one.rhyme in allowed for one in options) for options in each):
            picked = tuple(
                next((one for one in options if one.rhyme == center), None)
                or next(one for one in options if one.rhyme in allowed)
                for options in each
            )
            return picked, False
    if allow_shang_qu:
        for center in centers:
            allowed = NEIGHBORS.get(center, frozenset((center,))) | SHANG_QU_NEIGHBORS.get(center, frozenset())
            if allowed and all(any(one.rhyme in allowed for one in options) for options in each):
                picked = tuple(
                    next((one for one in options if one.rhyme == center), None)
                    or next(one for one in options if one.rhyme in allowed)
                    for options in each
                )
                return picked, True
    return None


def _jiyun_notes(chars: Sequence[str], picked: Sequence[Reading]) -> list[str]:
    used = [char for char, one in zip(chars, picked) if char in JIYUN and (one.sound, one.rhyme, one.fanqie) == JIYUN[char]]
    return [f"據《集韻》補讀（{'、'.join(dict.fromkeys(used))}）"] if used else []


def pattern(lines: Sequence[str], *, strict: bool = True) -> tuple[list[Fault], list[str], list[str]]:
    """The tone pattern that a poem is nearest to: what breaks it, what is unusual and allowed, and the kind of every line."""
    best: tuple[list[Fault], list[str], list[str]] | None = None
    for start, first_rhymes in itertools.product("pz", (False, True)):
        faults, notes, kinds = [], [], []
        # In a line of seven the second character of the last five is the fourth, which sounds other than the second.
        opening = start
        for at in range(0, len(lines), 2):
            # The lower line of a couplet begins with the other sound, and the next couplet with that one again.
            closing = "z" if opening == "p" else "p"
            pair = KINDS[opening, "p" if at == 0 and first_rhymes else "z"], KINDS[closing, "p"]
            saves = "p" in sounds(lines[at + 1][-3], strict=strict)
            for line, kind, saved in zip(lines[at:at + 2], pair, (saves, False)):
                found, said = _line_faults(line, kind, saved, strict)
                faults += found
                notes += said
            kinds += pair
            opening = closing
        if best is None or len(faults) < len(best[0]):
            best = faults, notes, kinds
    assert best is not None
    return best


def regulated(text: str, *, strict: bool = True) -> Verdict:
    """A 絕句 or 律詩. Strict is for new verse: a character counts with the sound that Tang verse gives it."""
    lines = lines_of(text)
    sizes = {len(line) for line in lines}
    if len(lines) not in (4, 8) or sizes not in ({5}, {7}):
        return Verdict("", (Fault("體式", "絕句四句、律詩八句，每句五字或七字"),))
    form = {(4, 5): "五言絕句", (4, 7): "七言絕句", (8, 5): "五言律詩", (8, 7): "七言律詩"}[len(lines), sizes.pop()]
    faults, notes, kinds = pattern(lines, strict=strict)
    first_rhymes = kinds[0] in ("pp", "zz")
    if len(faults) > 2 and not any(fault.rule == "無音" for fault in faults) and (joint := _joints(lines, strict)):
        faults = joint
    ends = [line[-1] for line in lines[1::2]]
    ways = _rhymes(ends, "p", NARROW_OF, strict)
    first_picked: Reading | None = None
    if not ways:
        faults.append(Fault("出韻", f"「{'、'.join(ends)}」不在同用之韻" if all(readings(end, strict=strict) for end in ends) else f"「{'、'.join(ends)}」"))
    elif first_rhymes:
        with_first = _rhymes([lines[0][-1], *ends], "p", NARROW_OF, strict)
        if with_first:
            first_picked = with_first[0][0]
        else:
            even_rhymes = {one.rhyme for way in ways for one in way}
            first_opts = [one for one in readings(lines[0][-1], strict=strict) if one.sound == "p"]
            borrowed = next((one for one in first_opts if any(one.rhyme in NEIGHBORS.get(r, frozenset()) for r in even_rhymes)), None)
            if borrowed is not None:
                first_picked = borrowed
                notes.append("首句借鄰韻")
            else:
                faults.append(Fault("出韻", f"首句「{lines[0][-1]}」"))
    if ways:
        noted_chars = [*([lines[0][-1]] if first_picked is not None else []), *ends]
        noted_readings = [*([first_picked] if first_picked is not None else []), *ways[0]]
        notes.extend(_jiyun_notes(noted_chars, noted_readings))
    used = [*([lines[0][-1]] if first_rhymes else []), *ends]
    if len(set(used)) < len(used):
        faults.append(Fault("重韻", f"「{'、'.join(used)}」"))
    rhymes = tuple((char, one.rhyme, one.fanqie) for char, one in zip(ends, ways[0])) if ways else ()
    return Verdict(form, tuple(faults), tuple(notes), rhymes)


def _joints(lines: Sequence[str], strict: bool) -> list[Fault]:
    """失對 and 失粘, when each line is right by itself and only their order is not."""
    opening = []
    for line in lines:
        fits = [kind for kind in TAILS if not _line_faults(line, kind, True, strict)[0]]
        if len({TAILS[kind][1] for kind in fits}) != 1:
            return []
        opening.append(TAILS[fits[0]][1])
    faults = [Fault("失對", f"「{lines[at]}」與「{lines[at + 1]}」") for at in range(0, len(lines), 2) if opening[at] == opening[at + 1]]
    return faults + [Fault("失粘", f"「{lines[at]}」與「{lines[at + 1]}」") for at in range(1, len(lines) - 1, 2) if opening[at] != opening[at + 1]]


def _turns(units: Sequence[Sequence[str]], strict: bool) -> tuple[int, int, tuple[tuple[str, Reading], ...], tuple[str, ...]] | None:
    """The fewest rhymes that carry the whole poem. A unit is the ends of the lines of one sentence: two units or more rhyme by their
    last, and one unit stands alone when its last two lines rhyme with each other."""
    reach: list[tuple[int, int, tuple[tuple[str, Reading], ...], tuple[str, ...]] | None] = [(0, 0, (), ()), *[None] * len(units)]
    for end in range(1, len(units) + 1):
        for begin in range(end):
            before, now = reach[begin], reach[end]
            chars = [unit[-1] for unit in units[begin:end]] if end - begin > 1 else list(units[begin][-2:])
            if before is None or len(chars) <= 1:
                continue
            matched = _near_rhymes(chars, None, strict, allow_shang_qu=True)
            if not matched:
                continue
            picked, used_sq = matched
            cand_key = (before[0] + 1, before[1] + int(used_sq))
            if now is None or cand_key < (now[0], now[1]):
                sq_note = (f"上去通押（{'／'.join(dict.fromkeys(one.rhyme for one in picked))}）",) if used_sq else ()
                reach[end] = (*cand_key, before[2] + tuple(zip(chars, picked)), before[3] + sq_note)
    return reach[-1]


def old(text: str, *, strict: bool = True) -> Verdict:
    """A 古詩 or 古絕, which has rhymes and no pattern of tones. The rhyme may turn."""
    lines = lines_of(text)
    sentences = [[line[-1] for line in found] for part in re.split(r"[。！？!?；;\n]+", text) if (found := lines_of(part))]
    pairs = [[line[-1] for line in lines[at:at + 2]] for at in range(0, len(lines), 2)]
    # The marks of an old poem are its editor's, so its couplets count as well.
    ways = [units for units in (sentences, pairs) if len(units) > 1]
    if len(lines) < 4 or not ways:
        return Verdict("", (Fault("體式", "四句以上，兩韻以上"),))
    form = "古絕" if len(lines) == 4 and {len(line) for line in lines} in ({5}, {7}) else "古詩"
    # 柏梁體 (句句韻): every line ends in the same star-neighborhood rhyme (without duplicate rhyme words in short poems).
    all_ends = [line[-1] for line in lines]
    if len(lines) >= 4 and (bairiang := _near_rhymes(all_ends, None, strict, allow_shang_qu=False)):
        picked, _ = bairiang
        again = {c for c in all_ends if all_ends.count(c) > 1} if len(lines) <= 8 else {a for a, b in itertools.pairwise(all_ends) if a == b}
        if not again:
            notes = ["句句韻", *_jiyun_notes(all_ends, picked)]
            return Verdict(form, (), tuple(notes), tuple((c, one.rhyme, one.fanqie) for c, one in zip(all_ends, picked)))
    ends = [unit[-1] for unit in ways[-1]]
    found = [whole for units in ways if (whole := _turns(units, strict))]
    if not found:
        if missing := [end for end in ends if not readings(end, strict=strict)]:
            return Verdict(form, (Fault("無音", f"「{'、'.join(missing)}」不見於《廣韻》"),))
        return Verdict(form, (Fault("出韻", f"「{'、'.join(ends)}」"),))
    turns, _, rhymes, sq_notes = min(found, key=lambda whole: (whole[0], whole[1]))
    # A long poem may come back to a rhyme word, a short one or two neighbours may not.
    words = [char for char, _ in rhymes]
    again = {char for char in words if words.count(char) > 1} if len(lines) <= 8 else {one for one, other in itertools.pairwise(words) if one == other}
    faults = [Fault("重韻", f"「{char}」") for char in sorted(again)]
    notes: list[str] = []
    if turns > 1:
        notes.append(f"換韻{turns - 1}次")
    notes.extend(dict.fromkeys(sq_notes))
    notes.extend(_jiyun_notes(words, [one for _, one in rhymes]))
    return Verdict(form, tuple(faults), tuple(notes), tuple((char, one.rhyme, one.fanqie) for char, one in rhymes))


NUMBERS = set("二三四五六七八九十百千萬兩")
# Words of number that stand against a figure as well: 一 and 孤, 雙 and 兩, 幾 and 三.
OF_NUMBER = NUMBERS | set("一雙半幾數孤獨全諸群羣眾衆多少無重層疊滿億兆")


def couplet(text: str, *, strict: bool = True) -> Verdict:
    """A 對句: two lines of one length whose sounds are opposite where they count, the first ending 仄 and the second 平."""
    lines = lines_of(text)
    if len(lines) != 2 or len(lines[0]) != len(lines[1]) or len(lines[0]) not in (5, 7):
        return Verdict("", (Fault("體式", "兩句，同為五字或七字"),))
    ways = []
    for opening in "pz":
        closing = "z" if opening == "p" else "p"
        upper, upper_notes = _line_faults(lines[0], KINDS[opening, "z"], "p" in sounds(lines[1][-3], strict=strict), strict)
        lower, lower_notes = _line_faults(lines[1], KINDS[closing, "p"], False, strict)
        ways.append((upper + lower, upper_notes + lower_notes))
    faults, notes = min(ways, key=lambda way: len(way[0]))
    for one, other in zip(*lines):
        if one == other:
            faults.append(Fault("對仗", f"「{one}」同字相對"))
        elif {one, other} & NUMBERS and not {one, other} <= OF_NUMBER:
            faults.append(Fault("對仗", f"「{one}」對「{other}」，數目須對數目"))
    return Verdict("對句", tuple(faults), tuple(notes))


def haiku(text: str, reading: str) -> Verdict:
    """5, 7 and 5 sounds, counted in the kana reading."""
    parts = [part for part in re.split(r"[\s、。,/／|｜]+", reading) if part]
    counts = [len(re.sub(r"[^ぁ-ゖァ-ヺー]|[ぁぃぅぇぉゃゅょゎァィゥェォャュョヮ]", "", part)) for part in parts]
    if re.search(r"[^\sぁ-ゖァ-ヺー、。,/／|｜]", reading) or len(parts) != 3:
        return Verdict("俳句", (Fault("reading", "give the reading of the three parts in kana, with spaces between them"),))
    # The kana that stand in the text have to stand in the reading, in this order.
    heard = iter(_hiragana("".join(parts)))
    if not all(kana in heard for kana in _hiragana(re.sub(r"[^ぁ-ゔァ-ヴー]", "", text))):
        return Verdict("俳句", (Fault("reading", "the reading does not fit the text"),))
    return Verdict("俳句", () if counts == [5, 7, 5] else (Fault("五七五", "・".join(map(str, counts))),))


def _hiragana(text: str) -> str:
    return "".join(chr(ord(char) - 0x60) if "ァ" <= char <= "ヶ" else char for char in text)


def sijo(text: str) -> Verdict:
    """Three lines of four groups, 14 to 16 syllables each; the last line opens with three syllables and has five or more after them."""
    lines = [line.split() for line in text.strip().splitlines() if line.strip()]
    sizes = [[len(re.findall(r"[가-힣]", word)) for word in line] for line in lines]
    if len(lines) != 3:
        return Verdict("시조", (Fault("시조", "세 줄이어야 해요"),))
    faults = [Fault("시조", f"{at}번째 줄이 {sum(size)}자예요 (14–16자)") for at, size in enumerate(sizes, 1) if not 13 <= sum(size) <= 17]
    last = list(itertools.accumulate(sizes[2]))
    if 3 not in last:
        faults.append(Fault("시조", "마지막 줄은 석 자로 시작해요"))
    elif not any(5 <= size - 3 <= 8 for size in last):
        faults.append(Fault("시조", "마지막 줄의 둘째 마디는 5–8자예요"))
    return Verdict("시조", tuple(faults))


LEVEL = {"", "\u0300"}  # ngang and huyền


def _vietnamese(syllable: str) -> tuple[bool, str]:
    """Whether a syllable is bằng, and its rhyme without the tone."""
    plain = unicodedata.normalize("NFD", syllable.casefold())
    tone = "".join(char for char in plain if char in "\u0300\u0301\u0303\u0309\u0323")
    bare = unicodedata.normalize("NFC", "".join(char for char in plain if char not in "\u0300\u0301\u0303\u0309\u0323"))
    # giêng is gi with iêng, quy is qu with uy.
    bare = {"gi": "gii"}.get(bare, re.sub(r"^qu(?=y)", "quu", re.sub(r"^gi(?=ê)", "gii", bare)))
    rhyme = re.sub(r"^(?:ngh|ng|nh|ch|gh|gi(?=[aăâeêioôơuư])|kh|ph|qu|th|tr|[bcdđghklmnpqrstvx])", "", bare)
    return tone in LEVEL and not re.search(r"(?:c|ch|p|t)$", rhyme), "i" if rhyme == "y" else re.sub(r"^yê", "iê", rhyme)


# Rhymes that lục bát takes for one another.
_NEAR = [set(group.split()) for group in ("a ơ", "ai ay ây oai oay", "ong ông ung", "ang ương oang uông", "an ân ơn uân oan", "anh inh ênh", "iên uyên in ên yên", "ưa ơ ươ", "ương ưng", "i ê uê ia uy",
                                           "ao au âu", "ôi oi ơi ươi ui uôi", "ăn ân", "ăng âng ưng", "u ô o uô ua", "iêu êu iu yêu", "e ê oe", "am ơm âm ăm", "iêng ang", "ây ê")]


def luc_bat(text: str) -> Verdict:
    """六八: lines of six and eight syllables in turn, bằng and trắc at 2, 4, 6 and 8, the sixth syllable of the eight under the end of
    the six, and the end of the eight passed on to the next six."""
    lines = [re.findall(r"[^\W\d_]+", line) for line in unicodedata.normalize("NFC", text).strip().splitlines() if line.strip()]
    if len(lines) < 2 or len(lines) % 2 or [len(line) for line in lines] != [6, 8] * (len(lines) // 2):
        return Verdict("lục bát", (Fault("lục bát", "các câu phải 6 và 8 chữ xen nhau"),))
    faults = []
    for line in lines:
        for at, level in ((2, True), (4, False), (6, True), (8, True)):
            if at <= len(line) and _vietnamese(line[at - 1])[0] != level:
                faults.append(Fault("bằng trắc", f"« {line[at - 1]} » (chữ {at}) phải là vần {'bằng' if level else 'trắc'}"))
    pairs = [(lines[at][5], lines[at + 1][5]) for at in range(0, len(lines), 2)] + [(lines[at][7], lines[at + 1][5]) for at in range(1, len(lines) - 1, 2)]
    for one, other in pairs:
        first, second = _vietnamese(one)[1], _vietnamese(other)[1]
        if one.casefold() == other.casefold() or first != second and not any({first, second} <= group for group in _NEAR):
            faults.append(Fault("vần", f"« {one} » / « {other} »"))
    return Verdict("lục bát", tuple(faults))


def english(text: str) -> Verdict:
    """Two or four short lines that rhyme by their spelling: in pairs, or the second with the fourth."""
    lines = [re.findall(r"[a-z']+", line.casefold()) for line in text.strip().splitlines() if line.strip()]
    if len(lines) not in (2, 4) or not all(2 <= len(line) <= 12 for line in lines):
        return Verdict("verse", (Fault("form", "two or four lines of 2 to 12 words"),))

    def tail(word: str) -> str:
        found = re.search(r"[aeiouy]+[^aeiouy]*(?:e|es|ed)?$", word)
        return found[0] if found else word

    def rhyme(one: int, other: int) -> bool:
        first, second = lines[one][-1], lines[other][-1]
        return first != second and tail(first) == tail(second)

    good = rhyme(0, 1) if len(lines) == 2 else rhyme(1, 3) or rhyme(0, 1) and rhyme(2, 3)
    return Verdict("verse", () if good else (Fault("rhyme", " / ".join(line[-1] for line in lines)),))


LINE_BITS, LINE_HASHES = 1 << 23, 8


def _places(line: str) -> Iterable[int]:
    digest = hashlib.sha256("".join(_usage()["forms"].get(char, char) if char not in book() else char for char in line).encode()).digest()
    return (int.from_bytes(digest[at * 4:at * 4 + 4], "big") % LINE_BITS for at in range(LINE_HASHES))


@functools.lru_cache(maxsize=1)
def _old_lines() -> bytes:
    return LINES_FILE.read_bytes() if LINES_FILE.exists() else b""


def known_line(line: str) -> bool:
    """Whether a line stands in 《全唐詩》. The set is kept as a Bloom filter, which takes a new line for an old one once in some thousand."""
    kept = _old_lines()
    return len(line) >= 5 and bool(kept) and all(kept[place >> 3] >> (place & 7) & 1 for place in _places(line))


FORMS = ("絕句", "律詩", "對句", "古詩", "集句", "俳句", "시조", "lục bát", "English")


def _poem_of(source: str) -> tuple[str, str, str]:
    """The poet, the title and the number in a series that a source names."""
    before, _, rest = source.partition("〈")
    title, _, after = rest.partition("〉")
    poet = re.findall(rf"[{HAN}]+", re.sub(r"[（(][^）)]*[）)]", "", before))
    number = re.match(r"[\s·（(]*[其之第]\s*([一二三四五六七八九十百\d]+)", after)
    return poet[-1] if poet else "", re.sub(r"\s", "", title), number[1] if number else ""


def _one_poem(one: tuple[str, str, str], other: tuple[str, str, str]) -> bool:
    """Whether two sources name one poem; the dynasty may stand before the poet in one of them."""
    return one[1:] == other[1:] and (one[0].endswith(other[0]) or other[0].endswith(one[0]))


def source_lines(sources: str) -> list[str]:
    """The per-line sources of a 集句, separated by newlines or semicolons."""
    return [one.strip() for one in re.split(r"[\n；;]+", sources) if one.strip()]


def gathered(text: str, sources: str, *, strict: bool = True) -> Verdict:
    """A 集句, made of old lines: it rhymes, and each line comes from another poem, which is named."""
    lines, named = lines_of(text), source_lines(sources)
    found = old(text, strict=strict)
    faults = [fault for fault in found.faults if fault.rule != "成句"]
    if len(named) != len(lines) or not all(re.search(r"〈[^〉]+〉", one) for one in named):
        faults.append(Fault("出處", f"{len(lines)}句要有{len(lines)}行出處，一句一行：作者〈篇名〉，書名卷數"))
    else:
        poems = [_poem_of(one) for one in named]
        twice = [named[at] for at, one in enumerate(poems) if any(_one_poem(one, other) for other in poems[:at])]
        faults += [Fault("出處", f"{one}：這一首用了不止一句，集句一句一出處") for one in twice]
    return dataclasses.replace(found, form="集句", faults=tuple(faults))


def _glosses(char: str) -> dict[str, tuple[str, str, str]]:
    """The readings of a character by 反切: sound, rhyme and gloss."""
    char = char if char in book() else _usage()["forms"].get(char, "")
    found = {fanqie: ("平" if place.endswith("平") else "仄", rhyme, gloss) for rhyme, fanqie, place, _, gloss in reversed(book().get(char, []))}
    if char in JIYUN:
        sound, rhyme, fanqie = JIYUN[char]
        found[fanqie] = SIGNS[sound], rhyme, "《集韻》"
    return found


def chosen_readings(text: str) -> dict[str, str]:
    """「重 直容切，看 苦寒切」 as {character: 反切}."""
    return dict(re.findall(rf"([{HAN}])\s*[:：=＝]?\s*([{HAN}]{{2}})(?:切|(?![{HAN}]))", text))


def _undecided(form: str, text: str, reading: str, strict: bool) -> list[Fault]:
    """The characters whose reading decides whether the verse passes, when nobody said which reading is meant."""
    faults = []
    for char in dict.fromkeys("".join(lines_of(text))):
        kinds: dict[tuple[str, str], str] = {}
        for one in readings(char, strict=strict):
            kinds.setdefault((one.sound, one.rhyme), one.fanqie)
        if len(kinds) < 2 or char in _MEANT.get():
            continue

        def passes(fanqie: str) -> bool:
            with meaning({char: fanqie}):
                return _check(form, text, reading, strict=strict).good

        if not all(map(passes, kinds.values())):
            shown = "；".join(f"{fanqie}切，{sound}，{rhyme}韻：{gloss or '（無釋義）'}" for fanqie, (sound, rhyme, gloss) in _glosses(char).items())
            faults.append(Fault("讀音", f"「{char}」要說明是哪一讀：{shown}"))
    return faults


def check(form: str, text: str, reading: str = "", *, strict: bool = True, meant: str = "") -> Verdict:
    """The verdict on new verse in one of FORMS. Chinese text has to be in traditional characters. `meant` names the readings that the
    sense asks for, 「重 直容切」; verse that hangs on the reading of a character passes only with it."""
    chosen = {char: fanqie for char, fanqie in chosen_readings(meant).items() if char in text}
    wrong = tuple(Fault("讀音", f"《廣韻》「{char}」沒有{fanqie}切，有{'、'.join(f'{one}切' for one in _glosses(char)) or '此字也沒有'}")
                  for char, fanqie in chosen.items() if fanqie not in _glosses(char))
    if wrong:
        return Verdict(form, wrong)
    with meaning(chosen):
        found = _check(form, text, reading, strict=strict)
        if found.good and re.sub(r"^[五七]言(?=[絕律古])", "", form) in ("絕句", "律詩", "對句", "古詩", "集句") and (open_ones := _undecided(form, text, reading, strict)):
            return dataclasses.replace(found, faults=tuple(open_ones))
    return found


def _check(form: str, text: str, reading: str, *, strict: bool) -> Verdict:
    form = re.sub(r"^[五七]言(?=[絕律古])", "", form)
    if form in ("絕句", "律詩"):
        found = regulated(text, strict=strict)
        if found.form and not found.form.endswith(form):
            found = dataclasses.replace(found, faults=(*found.faults, Fault("體式", f"這是{found.form}")))
    elif form == "對句":
        found = couplet(text, strict=strict)
    elif form == "古詩":
        found = old(text, strict=strict)
    elif form == "集句":
        return gathered(text, reading, strict=strict)
    elif form == "俳句":
        return haiku(text, reading)
    elif form == "시조":
        return sijo(text)
    elif form == "lục bát":
        return luc_bat(text)
    elif form == "English":
        return english(text)
    else:
        return Verdict("", (Fault("form", f"one of {', '.join(FORMS)}"),))
    if copied := [line for line in lines_of(text) if known_line(line)]:
        found = dataclasses.replace(found, faults=(*found.faults, Fault("成句", f"「{'、'.join(copied)}」是唐人的句子")))
    return found


SIGNS = {"p": "平", "z": "仄"}


def _wanted(kind: str, length: int) -> str:
    """How a line of a kind sounds; 中 is either sound."""
    tail = TAILS[kind]
    return ("" if length == 5 else "中" + ("仄" if tail[1] == "p" else "平")) + "".join(
        "中" if at == 0 and kind != "pp" or at == 2 and kind in ("zp", "pz") else SIGNS[sound] for at, sound in enumerate(tail))


@functools.lru_cache(maxsize=1)
def _usage_rhymes() -> dict[int, str]:
    """Map verse-usage.json.gz rhyme word pools to current TOGETHER[0] group indices by reading membership."""
    mapped: dict[int, list[str]] = {}
    token = _MEANT.set({})
    try:
        for pool in _usage().get("rhymes", {}).values():
            for char in pool:
                for one in readings(char, strict=True):
                    if one.sound == "p":
                        for group_id in NARROW_OF.get(one.rhyme, ()):
                            bucket = mapped.setdefault(group_id, [])
                            if char not in bucket:
                                bucket.append(char)
    finally:
        _MEANT.reset(token)
    return {group_id: "".join(chars) for group_id, chars in mapped.items()}


def offer(seed: str) -> dict[str, object]:
    """What helps before a 絕句 is written: words of three rhymes, and how the lines sound. Another seed gives other rhymes."""
    lot = random.Random(seed)
    fitting = {number: list(rhyme[:36]) for number, rhyme in _usage_rhymes().items()}
    words = {number: chars for number, chars in fitting.items() if len(chars) >= 24}
    length, order = lot.choice((5, 7)), lot.choice((("zp", "pp", "pz", "zz"), ("pz", "zz", "zp", "pp")))
    return {"rhymes": {TOGETHER[0].split("|")[number] + "韻": "".join(lot.sample(words[number], 18)) for number in lot.sample(sorted(words), min(3, len(words)))},
            "lines": [_wanted(kind, length) for kind in order], "中": "either sound",
            "prefer": "請儘可能合韻：write a rhyming 絕句 by 《廣韻》; use unrhymed 對句 only when explicitly asked for 對句/對聯"}


def advice(form: str, text: str) -> dict[str, object]:
    """What helps to mend a 絕句, 律詩 or 對句: how each line sounds, what it should sound like, and common words of the rhyme."""
    lines = lines_of(text)
    if form not in ("絕句", "律詩", "對句") or len(lines) not in (2, 4, 8) or {len(line) for line in lines} not in ({5}, {7}):
        return {}
    kinds = pattern(lines)[2]
    shown = []
    for line, kind in zip(lines, kinds):
        want = _wanted(kind, len(line))
        heard = "".join("／".join(sorted(SIGNS[sound] for sound in sounds(char, strict=True))) or "？" for char in line)
        shown.append({"line": line, "sounds": heard, "wanted": want})
    ends = [line[-1] for line in lines[1::2]]
    groups = sorted({number for end in ends for one in readings(end, strict=True) if one.sound == "p" for number in NARROW_OF.get(one.rhyme, ())})
    words = _usage_rhymes()
    return {"lines": shown, "中": "either sound", "words_that_rhyme": {end: words[number] for number in groups[:3] if number in words
                                                                        for end in [TOGETHER[0].split("|")[number] + "韻"]}}
