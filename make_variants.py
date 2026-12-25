"""Builds the list of component shapes the bot looks up before it writes an IDS to 珍字集覽.

    python3 make_variants.py ~/projects/ids-input

It reads data/ucv.json and data/ucv-spellings.json of ids-input (the IRG's Unifiable Component Variations, IRG N2978,
with the way each shape is written in an IDS) and writes component-variants.json beside this file. SHAPES holds the
descriptions, one for each shape in the order of the entry, written from the shapes as ids-input draws them; an entry
without one is listed with its number and its spellings, and the bot leaves the choice to the member. Run it when the
data of ids-input changes; a test compares the number of descriptions with the number of shapes.
"""

from __future__ import annotations

import json
import re
import sys
import unicodedata
from pathlib import Path

SHAPES: dict[str, tuple[str, ...]] = {
    "7": ("首筆是撇（戶）", "首筆是點（户）", "首筆是橫（戸）"),
    "21": ("直立的月，裏面兩橫", "斜置，形如「夕」而裏面兩點"),
    "24": ("上面兩點向內（丷）", "上面兩筆向外撇開（八）"),
    "33": ("每邊裏面一點一提", "每邊裏面兩撇", "壓扁在上方，每邊一點一提，豎不帶鈎", "壓扁在上方，每邊兩撇，豎不帶鈎"),
    "36": ("長撇與左邊的撇相連，下面另有兩點，向右斜下", "平撇下面三點分開（點、點、撇）", "斜撇下面兩點，再一撇托住"),
    "38": ("在左旁，上面兩點向內，豎直下不撇", "在左旁，上面兩筆向外撇開，豎向左撇出", "在左旁，上面兩點向內，豎向左撇出", "在左旁，上面兩筆向外撇開，豎直下不撇"),
    "46": ("糸，下面作「小」，豎不帶鈎", "糹，下面作三點", "糸，下面作「小」，豎帶鈎"),
    "53": ("裏面兩橫，左右都相連", "裏面兩橫，只連左邊，右邊不相連", "裏面作兩點", "裏面上一點、下一提（肉月）"),
    "65": ("右下三橫", "右下兩橫，末筆作撇"),
    "70": ("上面作「牛」，豎穿過下橫（吿）", "豎到下橫為止，不穿過（告）", "下面作「龴」形"),
    "73": ("裏面上部作「土」，豎到下橫為止", "裏面上部的豎穿過下橫"),
    "80": ("中橫不出頭，末橫向右穿出", "中橫和末橫都不出頭，豎向下穿出", "中橫向右出頭"),
    "91": ("中間的豎到下橫為止，不穿到底", "中間的豎穿過下橫到底"),
    "100": ("豎穿過下橫，向下出頭（羊）", "豎到下橫為止，不出頭（𦍌）"),
    "103": ("中橫不穿出右邊的筆畫", "中橫穿出右邊的筆畫"),
    "105": ("末筆是提，穿出右豎", "末筆是橫，穿出右豎", "末筆是提，不穿出右豎"),
    "142": ("左豎上下出頭，與兩橫的左端相接", "上下兩橫向左穿出左豎，形如「工」中有「コ」"),
    "152": ("橫連成一筆（三畫，草字頭相連）", "草字頭，橫在中間斷開，兩段各只向外伸，不穿過豎（四畫）", "草字頭，橫在中間斷開，兩段各穿過豎，成兩個「十」並排（四畫）"),
    "163": ("臣", "左豎內彎出頭的「𦣞」形，中間的框較小"),
    "182": ("裏面一筆貫穿的撇（毋）", "裏面一豎到底（毌）", "裏面兩點（母）"),
    "183": ("下面作「毋」，一筆貫穿（毎）", "下面作「母」，裏面兩點（每）"),
    "184": ("上部裏面兩點（黑）", "上部作「里」，沒有兩點（黒）"),
    "186": ("裏面一橫（東）", "裏面兩點（柬）"),
    "188a": ("雨字頭，裏面四個短橫，左右分開", "雨字頭，裏面兩橫穿過中間的豎"),
    "189": ("長撇從框內直貫而下，一筆寫成", "框內的豎與下面的撇分成兩筆"),
    "191": ("豎與撇連成一筆", "豎到下橫為止，撇另起一筆"),
    "205": ("捺從上橫起筆，折筆較短（三畫）", "捺從中間的橫起筆，折筆與左撇相連（四畫）"),
    "211": ("左上是一豎，與上橫的左端相接", "左上是短撇，不出上橫的左端，與中橫相接"),
    "230": ("裏面作「林」", "裏面作「𣏟」"),
    "232": ("上部作一撇一橫（尓）", "上部作一撇一橫鈎（尔）", "上部作「人」（尒）"),
    "241": ("沒有點", "「日」上有一點"),
    "243": ("沒有點（免）", "有一點（兔）"),
    "245": ("兩點", "一點，下面一折", "一點，下面兩折"),
    "319": ("下面作「円」（靑）", "下面作「月」（青）", "上面作「生」，下面作「円」", "上面作「生」，下面作「月」"),
    "339": ("上部裏面的小框在左", "上部裏面的小框在右"),
    "354": ("上面一短橫、一特長橫", "四橫長短相近（訁）"),
    "354d": ("裏面只有一豎（爪）", "裏面有折筆和一點（瓜）", "裏面有折筆、沒有點（𤓰）"),
    "358": ("下部作豎提加點（飠）", "下部作兩橫（𩙿）"),
    "362": ("示字旁作「示」", "示字旁作「礻」，首筆是點"),
}
SELECTOR = re.compile("[\ufe00-\ufe0f\U000e0100-\U000e01ef]")
GRASS = str.maketrans("⺾⺿⻀", "艹艹艹")


def plain(write: str, glyph: str) -> str:
    """The component a shape belongs to, as search finds it."""
    if write.startswith("&"):
        code = re.match(r"u([0-9a-f]{4,5})(?:-|$)", glyph)
        char = unicodedata.normalize("NFC", chr(int(code[1], 16))) if code else ""
        # A glyph composed of several parts is named after its operator.
        return "" if "⿰" <= char <= "⿿" or char == "\u31ef" else char
    return SELECTOR.sub("", write).translate(GRASS)


def build(ucv: dict, spellings: dict[str, str]) -> list[dict]:
    entries = []
    for entry in ucv["entries"]:
        if entry["kind"] != "unifiable":
            continue
        shapes, forms = SHAPES.get(entry["id"]), []
        for number, form in enumerate(entry["forms"], 1):
            text = form.get("text") or ""
            write = text or spellings.get(form["glyph"]) or f"&GW-{form['glyph']};"
            # A compatibility ideograph is replaced by another character when text is normalised, and an open slot
            # or a bare operator belongs to a frame, so none of them can stand as a component.
            if "⬚" in write or "⿰" <= write <= "⿿" or unicodedata.normalize("NFC", write) != write:
                continue
            forms.append({"n": number, "write": write, "plain": plain(write, form["glyph"]),
                          **({"shape": shapes[number - 1]} if shapes else {})})
        if forms:
            entries.append({"ucv": entry["id"], "parts": entry.get("components") or "", "count": len(entry["forms"]), "forms": forms})
    return entries


def main() -> None:
    data = Path(sys.argv[1]).expanduser() / "data"
    ucv = json.loads((data / "ucv.json").read_text(encoding="utf-8"))
    entries = build(ucv, json.loads((data / "ucv-spellings.json").read_text(encoding="utf-8")))
    source = {key: ucv["source"][key] for key in ("name", "document", "documentUrl", "revision")}
    lines = ",\n".join(json.dumps(entry, ensure_ascii=True, separators=(",", ":")) for entry in entries)
    Path(__file__).with_name("component-variants.json").write_text(
        f'{{"source":{json.dumps(source)},\n"entries":[\n{lines}\n]}}\n', encoding="utf-8")
    print(f"{len(entries)} entries, {sum('shape' in entry['forms'][0] for entry in entries)} described")


if __name__ == "__main__":
    main()
