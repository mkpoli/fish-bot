"""Builds the tables the bot writes its Chinese replies in one script with, out of OpenCC's dictionaries.

    python3 make_scripts.py ver.1.4.2

It downloads the dictionaries of that release from https://github.com/BYVoid/OpenCC (Apache License 2.0,
Copyright 2010-2026 Carbo Kuo and contributors) and writes chinese-scripts.json.gz beside this file, with
two tables: "zh-Hans" for a text that is to be Simplified, "zh-Hant" for one that is to be Traditional.
Each holds single characters ("chars") and phrases ("phrases", the longest match wins).

What differs from OpenCC, because the text converted here is often mixed and is about characters:
- Only characters of the main block that also occur in OpenCC's phrases are converted. Rarer ones are
  what a reply talks about.
- Traditional follows the usual forms of Taiwan (裡, 著, 眾, 為) without the choices in LEFT_ALONE; 台 stays 台.
- "either" lists the characters that are also correct in Traditional text (后, 里, 只), which are
  converted alone only in a text that is Simplified as a whole; "variants" lists other Traditional forms.
- 著 outside phrases is left to the bot, since it is 着 after a verb and stays when it means "written by".
"""

from __future__ import annotations

import gzip
import json
import sys
import urllib.request
from pathlib import Path

SOURCE = "https://raw.githubusercontent.com/BYVoid/OpenCC/{version}/data/dictionary/{name}.txt"
FILES = ("STCharacters", "STPhrases", "TSCharacters", "TSPhrases", "TWVariants", "TWVariantsPhrases", "TWVariantsRevPhrases")
LEFT_ALONE = frozenset("污泄檐棱幺齶鍼鮎痹睾梁踊皁潨鉢蔘")
# 覆宋本, 乾 of 乾坤, 肴 the rhyme, and 徵 and 昇 in names: these are converted in the words below only.
ONLY_IN_WORDS = frozenset("覆乾徵昇肴")
# OpenCC writes 夥伴 in some phrases and 伙伴 in others; 卷上 and 方志 are a book's.
TRADITIONAL_PHRASES = {"伙伴": "夥伴", "合作伙伴": "合作夥伴", "战略伙伴": "戰略夥伴", "卷上": "卷上", "卷起": "捲起", "方志": "方志"}
# Phrases that in this chat mean a volume, a table and "only", where OpenCC reads a roll, a watch and a counter.
NOT_IN = {"捲": ("卷", "卷图 卷了 卷到 卷来 卷成 回卷 发卷 笔卷 那卷"), "隻": ("只", "是只 有只 只字 只日 只立 大只 小只"),
          "錶": ("表", "名表 对表 挂表 旧表 看表 码表 金表 调表 跳表 坤表 袋表 水表 表快 表慢 表停 表板 表款 表转 表王 表行 表针 表链")}
SIMPLIFIED_PHRASES = {"夥伴": "伙伴", "甚麼": "什么", "甚么": "什么",
                      "回覆": "回复", "答覆": "答复", "反覆": "反复", "批覆": "批复", "重覆": "重复"}
WORDS = ("乾淨 乾净 乾脆 乾燥 乾貨 乾货 乾糧 乾粮 乾杯 乾枯 餅乾 饼乾 晾乾 曬乾 晒乾 "
         "徵求 徵集 徵稿 徵文 徵引 徵收 徵詢 徵询 徵兆 徵用 徵信 徵訂 徵订 應徵 应徵 特徵 象徵 表徵 昇級 昇级 提昇 上昇 昇華 昇华").split()


def rows(text: str) -> dict[str, list[str]]:
    found = {}
    for line in text.splitlines():
        if line.strip() and not line.startswith("#"):
            key, _, values = line.partition("\t")
            found[key] = values.split()
    return found


def longest(text: str, phrases: dict[str, str], chars: dict[str, str]) -> str:
    out, at, reach = [], 0, max(map(len, phrases), default=1)
    while at < len(text):
        for size in range(min(reach, len(text) - at), 1, -1):
            if text[at:at + size] in phrases:
                out.append(phrases[text[at:at + size]])
                at += size
                break
        else:
            out.append(chars.get(text[at], text[at]))
            at += 1
    return "".join(out)


def build(version: str, texts: dict[str, str]) -> dict[str, object]:
    tables = {name: rows(text) for name, text in texts.items()}
    common = {char for phrase in tables["STPhrases"] for char in phrase}
    common |= {char for values in tables["STPhrases"].values() for value in values for char in value}

    taiwan = {key: values[0] for key, values in tables["TWVariants"].items() if key not in LEFT_ALONE}
    taiwan_phrases = {key: values[0] for key, values in tables["TWVariantsPhrases"].items()}
    common |= {value for key, value in taiwan.items() if key in common}

    def usual(char: str) -> bool:
        return "\u4e00" <= char <= "\u9fff" and char in common

    def local(text: str) -> str:
        return longest(text, taiwan_phrases, taiwan).replace("臺", "台")

    to_traditional = {**taiwan, **{key: local(values[0]) for key, values in tables["STCharacters"].items()}}
    to_traditional = {key: value for key, value in to_traditional.items() if key != value and key not in ONLY_IN_WORDS and usual(key) and usual(value)}
    either = "".join(sorted(key for key in to_traditional if key not in taiwan and key in tables["STCharacters"].get(key, ())))
    traditional = {key: local(values[0]) for key, values in tables["STPhrases"].items()} | TRADITIONAL_PHRASES
    for wrong, (right, words) in NOT_IN.items():
        for word in words.split():
            traditional[word] = traditional[word].replace(wrong, right)

    to_simplified = {key: values[0] for key, values in tables["TSCharacters"].items()}
    to_simplified = {key: value for key, value in to_simplified.items()
                     if key != value and key != "著" and key not in ONLY_IN_WORDS and usual(key) and usual(value)}
    simplified = {key: values[0] for key, values in tables["TSPhrases"].items()}
    kept = {}
    for key, values in tables["TWVariantsRevPhrases"].items():
        value = longest(values[0], simplified, to_simplified)
        # A mixed text may hold the phrase with its other characters Simplified already.
        kept[key] = kept[longest(key, {}, to_simplified)] = value
    with_zhe = [key for key in tables["STPhrases"] if "着" in key]
    for key in with_zhe:
        for form in (key, traditional[key]):
            kept.setdefault(form.replace("着", "著"), key)
    simplified = {**kept, **simplified, **SIMPLIFIED_PHRASES, **{word: longest(word, {}, {**to_simplified, "乾": "干", "徵": "征", "昇": "升"}) for word in WORDS}}
    return {
        "source": f"OpenCC {version.removeprefix('ver.')}, https://github.com/BYVoid/OpenCC, Apache-2.0",
        "zh-Hans": {"chars": to_simplified, "phrases": simplified},
        "zh-Hant": {"chars": to_traditional, "phrases": traditional, "either": either, "variants": "".join(sorted(taiwan))},
    }


def main() -> None:
    version = sys.argv[1]
    texts = {}
    for name in FILES:
        with urllib.request.urlopen(SOURCE.format(version=version, name=name), timeout=60) as answer:
            texts[name] = answer.read().decode()
    raw = json.dumps(build(version, texts), ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode()
    target = Path(__file__).resolve().parent / "chinese-scripts.json.gz"
    with target.open("wb") as handle, gzip.GzipFile(filename="", mode="wb", fileobj=handle, compresslevel=9, mtime=0) as packed:
        packed.write(raw)
    print(f"{target.name}: {target.stat().st_size} bytes")


if __name__ == "__main__":
    main()
