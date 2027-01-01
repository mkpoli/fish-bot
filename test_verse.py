"""Verse of hers goes out only when it keeps its form by the sounds of the 《廣韻》."""
import collections
import dataclasses
import json
import unicodedata
from pathlib import Path

import pytest

import fish_bot
import verse
from test_fish_bot import ROOM, act as plain_act, event, make_bot

# 200 regulated and 100 old poems of 《唐詩三百首》, drawn once by lot, in the text of 《全唐詩》 (chinese-poetry, MIT).
TANG = json.loads((Path(__file__).parent / "tang-poems-test.json").read_text(encoding="utf-8"))
MEMBER = "@reader:example"
GOOD = "殘頁青燈照舊文\n千年墨色尚如雲\n今宵共辨蟲痕字\n一筆初明已夜分"
MEANT = "尚 時亮切，分 府文切"


def test_tang_poems_pass_and_the_rest_name_their_rule():
    broken: collections.Counter = collections.Counter()
    passed = {"regulated": 0, "old": 0}
    for form, _, _, text in TANG["regulated"]:
        verdict = verse.regulated(text, strict=False)
        # Some of the short poems of the book are 古絕, which has no pattern of tones.
        good = verdict.good or "絕" in form and verse.old(text, strict=False).good
        passed["regulated"] += good
        if not good:
            broken.update({fault.rule for fault in verdict.faults})
    for _, _, _, text in TANG["old"]:
        verdict = verse.old(text, strict=False)
        passed["old"] += verdict.good
        if not verdict.good:
            broken.update({fault.rule for fault in verdict.faults})
    assert passed["regulated"] >= 180 and passed["old"] >= 90, (passed, broken)
    assert set(broken) <= {"平仄", "出韻", "失粘", "失對", "三平尾", "體式", "孤平", "重韻"}


@pytest.mark.parametrize("line, rule", [
    ("厦中一諾落筆遲\n今宵共辨蟲痕字\n千年墨色尚如雲\n一筆初明已夜分", "平仄"),
    ("殘頁青燈照舊文\n千年墨色尚如雲\n今宵共辨蟲痕字\n一筆初明已夜深", "出韻"),
    ("殘頁青燈照舊文\n千年墨色尚如雲\n今宵共辨蟲痕字\n一筆初明又見雲", "重韻"),
])
def test_what_breaks_the_form_is_named(line, rule):
    assert rule in {fault.rule for fault in verse.check("絕句", line).faults}


def test_the_line_of_the_first_complaint_is_no_regulated_line():
    assert all(verse._line_faults("厦中一諾落筆遲", kind, True, True)[0] for kind in verse.TAILS)


def test_a_line_of_the_tang_is_not_hers():
    faults = verse.check("絕句", "白日依山盡\n黃河入海流\n欲窮千里目\n更上一層樓").faults
    assert [fault.rule for fault in faults] == ["成句"]


def test_a_poem_knows_its_rhymes():
    assert verse.check("絕句", GOOD, meant=MEANT).rhymes == (("雲", "文", "王分"), ("分", "文", "府文"))


@pytest.mark.parametrize("form, text, reading, good", [
    ("對句", "蟲痕字裡尋秋水\n墨色燈前見古人", "", True), ("對句", "三千墨色尋秋水\n寂寞燈前見古人", "", False),
    ("俳句", "古池や蛙飛び込む水の音", "ふるいけや かわずとびこむ みずのおと", True), ("俳句", "古池や蛙飛び込む水の音", "ふるいけ かわずとびこむ みずのおと", False),
    ("俳句", "一ヶ月待ちたる春の桜かな", "いっかげつ まちたるはるの さくらかな", True),
    ("시조", "동짓달 기나긴 밤을 한 허리를 버혀 내어\n춘풍 이불 아래 서리서리 넣었다가\n어론님 오신 날 밤이어든 굽이굽이 펴리라", "", True),
    ("lục bát", "Trăm năm trong cõi người ta\nChữ tài chữ mệnh khéo là ghét nhau\nTrải qua một cuộc bể dâu\nNhững điều trông thấy mà đau đớn lòng", "", True),
    ("lục bát", "Trăm năm trong cõi người ta\nChữ tài chữ mệnh khéo là ghét em", "", True),
    ("lục bát", "Trăm năm trong cõi người ta\nChữ tài chữ mệnh khéo cùng ghét nhau", "", False),
    ("古詩", "春風吹入中\n滿院開新花\n秋雨落窗中\n歸去尋人家", "", True), ("古詩", "春風滿院天\n秋雨落窗天\n歸去尋人天\n燈下看殘天", "", False),
    ("對句", "幾處殘燈尋墨色\n誰家古卷見秋山", "", True),
    ("lục bát", "Đầu xuân vừa mới tháng giêng\nHoa đào trước ngõ nghiêng nghiêng cười chào", "", True),
    ("lục bát", "Đường xa vạn dặm lưu ly\nHẹn ngày trở lại còn ghi trong lòng", "", True),
    ("lục bát", unicodedata.normalize("NFD", "Trăm năm trong cõi người ta\nChữ tài chữ mệnh khéo là ghét nhau"), "", True),
    ("English", "The page is old, the ink is dry,\na whale has watched the night go by.", "", True),
    ("English", "The page is old, the ink is dry,\na whale has read it half the night.", "", False),
    ("English", "The page is old, the ink is bright,\na whale has read it half the night.", "", True),
])
def test_other_forms(form, text, reading, good):
    meant = "重 直容切，中 陟弓切" if form == "古詩" else ""
    assert verse.check(form, text, reading, meant=meant).good is good


@pytest.mark.parametrize("text, meant, rules", [
    (GOOD, "", ["讀音", "讀音"]), (GOOD, MEANT, []), (GOOD, "尚：時亮，分＝府文", []), (GOOD, "尚 時亮切，分 扶問切", ["平仄", "出韻"]), (GOOD, "尚 市羊切，分 府文切", ["三平尾"]),
    (GOOD, "尚 德紅切", ["讀音"]), (GOOD.replace("夜分", "夜深"), "", ["出韻"]),
])
def test_a_character_counts_with_the_reading_that_the_sense_asks_for(text, meant, rules):
    assert [fault.rule for fault in verse.check("絕句", text, meant=meant).faults] == rules


def test_an_open_reading_shows_what_the_book_says():
    fault = verse.check("對句", "飯飽便從燈下睡\n詩成偏有米香催").faults[0]
    assert "「從」" in fault.where and "疾容切，平，鍾韻：就也" in fault.where and "疾用切，仄" in fault.where
    assert verse.check("對句", "飯飽便從燈下睡\n詩成偏有米香催", meant="從 疾容切").good
    assert not verse.readings("從")[0].fanqie == "" and len(verse.readings("從")) > 1  # Nothing stays chosen.


def test_known_tang_poems_pass_with_their_readings_and_spoiled_ones_do_not(monkeypatch):
    """New verse must be as good as this; what is known of these poems is left out of the check."""
    monkeypatch.setattr(verse, "known_line", lambda line: False)
    spring = "國破山河在\n城春草木深\n感時花濺淚\n恨別鳥驚心\n烽火連三月\n家書抵萬金\n白頭搔更短\n渾欲不勝簪"
    meant = "勝 識蒸切，更 古孟切，濺 子賤切，簪 側吟切，三 蘇甘切，不 分勿切"
    assert verse.check("律詩", spring, meant=meant).good
    assert "平仄" in {fault.rule for fault in verse.check("律詩", spring, meant=meant.replace("識蒸", "詩證")).faults}
    for old, new, rule in (("深", "青", "出韻"), ("烽火", "烽煙", "平仄")):
        assert rule in {fault.rule for fault in verse.check("律詩", spring.replace(old, new, 1), meant=meant).faults}


def test_what_is_offered_before_writing_fits_the_check():
    offered = [verse.offer(str(seed)) for seed in range(40)]
    assert len({tuple(one["rhymes"]) for one in offered}) > 30
    for one in offered:
        for words in one["rhymes"].values():
            assert verse._rhymes(words[:9], "p", verse.NARROW_OF, True), words
        assert one["lines"][1][-1] == one["lines"][3][-1] == "平"


def act(*say, **more):
    return dataclasses.replace(plain_act(*say), **more)


def sent(matrix):
    return [content["body"] for _, content, _ in matrix.sent if "body" in content]


def answer(tmp_path, line, poem, wishes=None, say="某某老師，那部書掛上了", name="$call"):
    bot, matrix, store = make_bot(tmp_path, act=act(say, poem=poem, poem_form="絕句" if poem else "", poem_meant=MEANT))
    for whom, kept in (wishes or {}).items():
        store.wish_answers(whom, kept, said_by=whom)
    trigger = event(line, event_id=name)
    bot.ingest(ROOM, trigger, backfilled=False)
    bot.answer(ROOM, trigger)
    return bot, matrix, store


def test_a_poem_that_was_asked_for_goes_out_by_itself_and_is_known(tmp_path):
    _, matrix, store = answer(tmp_path, "魚，寫首詩吧", GOOD)
    assert sent(matrix)[-1] == f"{GOOD} 🐳"
    kept = store.poems(ROOM)[0]
    assert kept["form"] == "七言絕句" and json.loads(kept["rhymes"])[0] == ["雲", "文", "王分"]


def test_a_poem_without_its_form_is_not_sent(tmp_path):
    _, matrix, store = answer(tmp_path, "魚，寫首詩吧", GOOD.replace("夜分", "夜深"), say="")
    assert sent(matrix) == [f"{fish_bot.POEM_FAILED_LINES['zh-Hant']} 🐳"] and not store.poems(ROOM)


def test_how_often_she_tried_is_not_said(tmp_path):
    """29 December 2026, 05:20: 「詩寫了三回都沒合上律，本鯨不拿不合律的湊數，換個題目再試～」 under an answer that was whole."""
    whole = "四句都出自《昭明文選》卷二十二「遊覽」類。"
    _, matrix, _ = answer(tmp_path, "魚，寫首詩吧", GOOD.replace("夜分", "夜深"), say=f"{whole}詩寫了三回都沒合上律，換個題目再試～")
    assert sent(matrix) == [f"{whole} 🐳"]
    others = ("改了兩個字，頁面上了。", "這首詩不合律，第三句失粘。", "我试了两次没成功，现在终于查到了。", "你可以再试试这个题目。", "这首诗写了三回都不成问题。", "杜甫改了三稿还是不押韵。")
    assert fish_bot.without_tries(others) == others


def test_what_stands_before_the_lead_stays(tmp_path):
    _, matrix, _ = answer(tmp_path, "魚，寫首詩吧", GOOD.replace("夜分", "夜深"), say="查到了，是東韻。順便寫了一首：")
    assert sent(matrix) == ["查到了，是東韻。 🐳"]


def test_a_line_that_leads_up_to_a_poem_falls_with_it(tmp_path):
    _, matrix, _ = answer(tmp_path, "魚，寫首詩吧", GOOD.replace("夜分", "夜深"), say="這首七絕獻給你：", name="$other")
    assert sent(matrix) == [f"{fish_bot.POEM_FAILED_LINES['zh-Hant']} 🐳"]


@pytest.mark.parametrize("line, wishes, say", [
    ("魚，那部書的頁面打不開了", {}, "某某老師，那部書掛上了"), ("魚，不要寫詩，那部書掛上了嗎", {}, "某某老師，那部書掛上了"), ("又錯了，笨魚", {}, "某某老師，那部書掛上了"),
    ("魚，那部書呢", {ROOM: {"poems": "none"}}, "某某老師，那部書掛上了"), ("魚，那部書呢", {MEMBER: {"poems": "none"}}, "某某老師，那部書掛上了"),
    ("魚，那部書呢", {MEMBER: {"manner": "正常说话，不念顺口溜"}}, "某某老師，那部書掛上了"), ("魚，那部書呢", {}, "某某老師，查了三處都沒找到"),
])
def test_no_poem_where_none_is_wanted(tmp_path, monkeypatch, line, wishes, say):
    monkeypatch.setattr(fish_bot, "POEM_SHARE", dict.fromkeys(fish_bot.POEM_SHARE, 100))
    _, matrix, _ = answer(tmp_path, line, GOOD, wishes=wishes, say=say)
    assert GOOD not in sent(matrix)


def test_a_room_rests_after_a_poem(tmp_path, monkeypatch):
    monkeypatch.setattr(fish_bot, "POEM_SHARE", dict.fromkeys(fish_bot.POEM_SHARE, 100))
    bot, matrix, _ = answer(tmp_path, "魚，那部書呢", GOOD)
    assert sent(matrix).count(f"{GOOD} 🐳") == 1
    second = event("魚，另一部呢", event_id="$second")
    bot.ingest(ROOM, second, backfilled=False)
    bot.answer(ROOM, second)
    assert sent(matrix).count(f"{GOOD} 🐳") == 1


def test_a_broken_poem_goes_back_three_times_with_what_to_change():
    class Lookup:
        poem_state, poem_tries = "asked", 0
    lookup, broken = Lookup(), act("好", poem=GOOD.replace("夜分", "夜深"), poem_form="絕句")
    notes = [fish_bot.reply_correction(broken, lookup, request="魚，寫首詩吧") for _ in range(4)]
    assert all("出韻" in note and "wanted" in note for note in notes[:3]) and "出韻" not in notes[3]


def test_verse_in_the_line_goes_back_to_its_field():
    class Lookup:
        poem_state, poem_tries = "asked", 0
    assert "check_verse first" in fish_bot.reply_correction(act("今宵共辨蟲痕字，一筆初明已夜分。"), Lookup(), request="魚，寫首詩吧")


@pytest.mark.parametrize("line, good", [("魚，寫首自由詩", True), ("不要寫自由詩，寫首絕句", False), ("> 自由詩\n魚，寫首詩", False), ("write me free verse", True), ("写一首不押韵的自由诗", True), ("không viết thơ tự do", False), ("not a sonnet; write free verse", True), ("don't write 자유시", False)])
def test_free_verse_only_when_asked_for(line, good):
    assert fish_bot.poem_verdict(act("好", poem="風來\n書自己翻頁", poem_form="free"), line).good is good


def test_a_reader_of_simplified_gets_the_same_poem_in_simplified_without_rhyme_footer(tmp_path):
    _, matrix, store = answer(tmp_path, "鱼，写首诗吧", GOOD, wishes={MEMBER: {"script": "zh-Hans"}}, say="好的")
    assert sent(matrix)[-1] == "残页青灯照旧文\n千年墨色尚如云\n今宵共辨虫痕字\n一笔初明已夜分 🐳"
    kept = store.poems(ROOM)[0]
    assert kept["form"] == "七言絕句" and json.loads(kept["rhymes"])[0] == ["雲", "文", "王分"]


def test_internal_poem_metadata_notes_are_never_sent_unprompted(tmp_path):
    # Even if the model echoes a parenthetical form/rhyme/反切 footer in say, strip it when unasked.
    _, matrix, _ = answer(
        tmp_path,
        "魚，寫首詩吧",
        GOOD,
        say="好的。\n（五言絕句，魚韻：居 九魚切、書 傷魚切）",
    )
    assert sent(matrix) == ["好的。 🐳", f"{GOOD} 🐳"]

    # Standalone footer bubble is dropped completely while the poem still goes out.
    _, matrix2, _ = answer(
        tmp_path,
        "魚，寫首詩吧",
        GOOD,
        say="（五言絕句，魚韻：居 九魚切、書 傷魚切）",
        name="$call-footer-only",
    )
    assert sent(matrix2) == [f"{GOOD} 🐳"]

    # When a member explicitly asks for the rhyme/反切, keep the explanation intact.
    _, matrix3, _ = answer(
        tmp_path,
        "魚，剛才那首詩押什麼韻、反切是什麼？",
        "",
        say="這首詩押魚韻（五言絕句，魚韻：居 九魚切、書 傷魚切）。",
        name="$ask-rhyme",
    )
    assert sent(matrix3) == ["這首詩押魚韻（五言絕句，魚韻：居 九魚切、書 傷魚切）。 🐳"]

    # Edge cases: refusal of notes / unrelated English 'form' still strip, while '用什麼韻' / '押的是什麼韻' keep.
    assert not fish_bot.asks_for_rhyme_info("不要再附反切或格律說明，寫首詩就好")
    assert not fish_bot.asks_for_rhyme_info("Please fix the login form")
    assert fish_bot.asks_for_rhyme_info("這首詩用什麼韻？")
    assert fish_bot.asks_for_rhyme_info("這首詩押的是什麼韻？")
    for footer in ("（五言絕句）", "（魚韻）", "（反切：居 九魚切、書 傷魚切）", "（五言絕句，押魚韻。）"):
        assert fish_bot.without_poem_meta_notes([footer]) == ()
    assert fish_bot.without_poem_meta_notes(["請保留原文（這首絕句不押韻）。"]) == ("請保留原文（這首絕句不押韻）。",)


def test_persona_forbids_unprompted_poem_metadata_notes():
    assert "Never append internal form, rhyme, or 反切 notes" in fish_bot.PERSONA_PROMPT
    assert "room.poems_you_wrote" in fish_bot.PERSONA_PROMPT


def test_the_tries_stand_in_the_log(tmp_path, caplog):
    caplog.set_level("INFO")
    answer(tmp_path, "魚，寫首詩吧", GOOD)
    assert "keeps its form: 七言絕句, asked" in caplog.text


@pytest.mark.parametrize("line", ["頁面崩潰了", "按钮坏掉了", "검색이 안 됩니다", "The search page is not working", "アプリが落ちた", "本が開けない"])
def test_words_of_a_fault(line):
    assert fish_bot._TELLS_FAULT_RE.search(line)


@pytest.mark.parametrize("line", ["書掛上了嗎", "早安", "這個字真好看", "find the new book"])
def test_words_of_no_fault(line):
    assert not fish_bot._TELLS_FAULT_RE.search(line)


SOURCES = ["甲〈一〉，《某書》卷一", "乙〈二〉，《某書》卷二", "丙〈三〉，《某書》卷三", "丁〈四〉，《某書》卷四"]


@pytest.mark.parametrize("sources, rules", [
    (SOURCES, []), (SOURCES[:3], ["出處"]), ([SOURCES[0], SOURCES[0], *SOURCES[2:]], ["出處"]), (["甲", *SOURCES[1:]], ["出處"])])
def test_in_a_poem_of_old_lines_each_line_has_its_own_source(sources, rules):
    """29 December 2026, 05:31, a member on a 集句 with two lines of one poem: 「一句一出處，一花一世界」."""
    found = verse.check("集句", "非必絲與竹\n山水有清音\n池塘生春草\n園柳變鳴禽", "\n".join(sources))
    assert found.form == "集句" and [fault.rule for fault in found.faults] == rules


def test_the_sources_go_out_under_the_poem(tmp_path):
    bot, matrix, _ = make_bot(tmp_path, act=act("", poem="非必絲與竹\n山水有清音\n池塘生春草\n園柳變鳴禽", poem_form="集句", poem_reading="\n".join(SOURCES)))
    trigger = event("魚，用集句寫首詩吧", event_id="$gathered")
    bot.ingest(ROOM, trigger, backfilled=False)
    bot.answer(ROOM, trigger)
    assert sent(matrix)[-1].endswith("丁〈四〉，《某書》卷四） 🐳")
    assert fish_bot.asks_for_poem("魚，集句一首") and not fish_bot.asks_for_poem("魚，集句是什麼")
    assert all(map(fish_bot.asks_for_poem, ("魚，寫一首集句", "魚，來一首集句"))) and not fish_bot.asks_for_poem("魚，不要寫集句")


@pytest.mark.parametrize("first, second, good", [
    ("1. 甲〈一〉，《某書》卷一", "2. 甲〈一〉，《某書》卷一", False), ("唐·甲〈一〉", "甲〈一〉", False), ("甲〈一〉其五", "甲〈一〉其七", True),
    ("甲（唐）〈一〉", "乙（宋）〈一〉", True), ("甲〈一〉", "甲（唐）〈一〉", False), ("唐甲〈一〉", "甲〈一〉", False),
    ("甲〈一〉（其一）", "甲〈一〉（其二）", True), ("甲〈一〉之一", "甲〈一〉之二", True), ("甲〈一〉其1", "甲〈一〉其1", False)])
def test_one_poem_is_one_however_it_is_written(first, second, good):
    assert verse.check("集句", "非必絲與竹\n山水有清音\n池塘生春草\n園柳變鳴禽", "\n".join([first, second, *SOURCES[2:]])).good is good


def test_semicolon_separated_sources_in_gathered_verse(tmp_path):
    poem = "大江流日夜\n山水有清音\n景昃鳴禽集\n猴猿臨岸吟"
    joined = "；".join(SOURCES)
    wrapped = f"{SOURCES[0]}；{SOURCES[1]}\n{SOURCES[2]}；{SOURCES[3]}"
    assert verse.check("集句", poem, joined).good and verse.check("集句", poem, wrapped).good
    bot, matrix, _ = make_bot(tmp_path, act=act("", poem=poem, poem_form="集句", poem_reading=wrapped))
    trigger = event("魚，從昭明文選裡集一首山水詩", event_id="$gathered-semi")
    bot.ingest(ROOM, trigger, backfilled=False)
    bot.answer(ROOM, trigger)
    assert sent(matrix)[-1] == f"{poem}\n（{joined}） 🐳"


@pytest.mark.parametrize("line, asked", [
    ("從昭明文選裡集一首山水詩", True), ("幫我集一首詩", True), ("再集一首", True), ("重集一首山水詩", True),
    ("點一首集句", True), ("再點一首", True), ("用集句方式，從昭明文選裡集一首", True),
    ("不要再集一首", False), ("再點一首歌", False), ("集句是什麼", False),
    ("這個頁面收集詩人的資料。", False), ("請收集一首歌的歌詞", False),
])
def test_asks_for_gathered_verse_phrasings(line, asked):
    assert fish_bot.asks_for_poem(line) is asked


def test_orphan_sources_without_poem_lines_are_sent_back_and_dropped(tmp_path):
    """29 December 2026, 05:33: only the four sources went out when the poem itself was dropped."""
    say = "黃老師指正得是，集句該一句一出處。重集一首，四句各分屬一篇、同押侵韻，出處依序是：甲〈一〉，卷一；乙〈二〉，卷二；丙〈三〉，卷三；丁〈四〉，卷四。"

    class Lookup:
        poem_state, poem_tries = "asked", 0

    assert "poem.text" in fish_bot.reply_correction(act(say), Lookup(), request="魚，從文選集一首山水詩")
    assert "poem.text" in fish_bot.reply_correction(act("甲〈一〉，卷一\n乙〈二〉，卷二"), Lookup(), request="魚，從文選集一首山水詩")
    assert "poem.text" not in fish_bot.reply_correction(act("這次沒有重集一首，先核對原句。"), Lookup(), request="魚，從文選集一首山水詩")
    # When the poem is dropped or absent, the orphan source list falls with it while the plain reply stays.
    bot, matrix, _ = make_bot(tmp_path, act=act(say))
    trigger = event("魚，從文選集一首山水詩", event_id="$orphan-1")
    bot.ingest(ROOM, trigger, backfilled=False)
    bot.answer(ROOM, trigger)
    assert sent(matrix) == ["黃老師指正得是，集句該一句一出處。 🐳"]

    # Multiline orphan sources and bare source announcements fall back to POEM_FAILED_LINES.
    for idx, orphan in enumerate([
        ("重集一首，出處依序是：甲〈一〉；乙〈二〉；丙〈三〉；丁〈四〉。",),
        ("重集一首。出處如下：", "甲〈一〉；乙〈二〉\n丙〈三〉；丁〈四〉"),
    ]):
        bot2, matrix2, _ = make_bot(tmp_path, act=act(*orphan))
        trigger2 = event("魚，再集一首", event_id=f"$orphan-{idx + 2}")
        bot2.ingest(ROOM, trigger2, backfilled=False)
        bot2.answer(ROOM, trigger2)
        assert sent(matrix2) == [f"{fish_bot.POEM_FAILED_LINES['zh-Hant']} 🐳"]

    # A negated remark about not composing a poem stays intact.
    for idx, negated in enumerate(["這次沒有重集一首，先核對原句。", "這次不會集一首。", "這次並未重新集一首，先核對原句。"]):
        bot3, matrix3, _ = make_bot(tmp_path, act=act(negated))
        trigger3 = event("魚，再集一首", event_id=f"$negated-{idx}")
        bot3.ingest(ROOM, trigger3, backfilled=False)
        bot3.answer(ROOM, trigger3)
        assert sent(matrix3) == [f"{negated} 🐳"]


def test_wen_and_xin_are_separate_in_guangyun_narrow_groups():
    """Jingde 《廣韻》 keeps 文|欣, 吻|隱, 問|焮, 物|迄 distinct in regulated verse while adjacent in NEIGHBORS."""
    for a, b in (("文", "欣"), ("吻", "隱"), ("問", "焮"), ("物", "迄")):
        assert verse.NARROW_OF[a] != verse.NARROW_OF[b]
        assert b in verse.NEIGHBORS[a] and a in verse.NEIGHBORS[b]
    # Regulated verse mixing 雲(文) and 勤(欣) in even lines fails 出韻.
    mixed = "殘頁青燈照舊文\n千年墨色尚如雲\n今宵共辨蟲痕字\n一筆初明已夜勤"
    assert "出韻" in {f.rule for f in verse.regulated(mixed, strict=False).faults}


def test_star_neighborhood_rejects_two_hop_false_positives_and_keeps_real_poems():
    # Report #2 & #3: 真×先 and 支×咍 must NOT rhyme (no transitive two-hop chaining).
    assert not verse.old("春風吹野草，萬里見行人。明月照高樓，孤雲入遠天。", strict=False).good
    assert not verse.old("春風吹綠柳，細雨濕花枝。不見故人至，空聞歸雁來。", strict=False).good
    # Regulated first-line borrowing must also reject distant rhymes (真借先).
    bad_first = "殘頁青燈照遠天\n千年墨色尚如人\n今宵共辨蟲痕字\n一筆初明已夜新"
    assert any(f.rule == "出韻" and "首句" in f.where for f in verse.regulated(bad_first, strict=False).faults)
    # Report #4: 蘇軾〈題西林壁〉 首句借鄰韻 (鍾借東).
    xilin = verse.regulated("橫看成嶺側成峰，遠近高低各不同。不識廬山真面目，只緣身在此山中。", strict=False)
    assert xilin.good and "首句借鄰韻" in xilin.notes
    # Report #5: 曹丕〈燕歌行〉前六句 — 柏梁體 (句句韻) outputs all 6 rhyme words.
    yange = verse.old("秋風蕭瑟天氣涼，草木搖落露為霜。群燕辭歸雁南翔，念君客遊思斷腸。慊慊思歸戀故鄉，君何淹留寄他方。", strict=False)
    assert yange.good and "句句韻" in yange.notes and [c for c, _, _ in yange.rhymes] == ["涼", "霜", "翔", "腸", "鄉", "方"]
    # Report #6: 白居易〈長恨歌〉片段 — 換韻 + 上去通押 (宥/有).
    changhen = verse.old("歸來池苑皆依舊，太液芙蓉未央柳。芙蓉如面柳如眉，對此如何不淚垂。", strict=False)
    assert changhen.good and "換韻1次" in changhen.notes and any("上去通押" in n for n in changhen.notes)
    # Report #7: 文天祥〈集杜詩·社稷第一〉 (業×葉).
    jidu = verse.old("南極連銅柱，煌煌太宗業。始謀誰其間，風雨秋一葉。", strict=False)
    assert jidu.good
    # Report #8: 〈行行重行行〉 (漢魏換韻: 支脂之 → 阮).
    xingxing = verse.old("行行重行行，與君生別離。相去萬餘里，各在天一涯。思君令人老，歲月忽已晚。棄捐勿復道，努力加餐飯。", strict=False)
    assert xingxing.good and "換韻1次" in xingxing.notes
    # Selected-center consistency in star-neighborhood: returned readings must include the chosen center.
    star = verse._near_rhymes(["㑛", "㕰"], None, False)
    assert star is not None and any(r.rhyme == "燭" for r in star[0])
    # Cross-tone mixing (入×去: 木[屋]×字[志], unrelated 上×去: 紙[紙]×飯[願]) must fail.
    assert not verse.old("春風吹古樹，細雨打枯木。不見故人歸，空餘牆上字。", strict=False).good
    assert not verse.old("春風吹古樹，細雨濕新紙。不見故人歸，空餘桌上飯。", strict=False).good


def test_jiyun_tang_readings_and_strict_polyphones():
    # Report #1: 杜甫〈江畔獨步尋花〉其三 (花/涯 via 涯[麻]).
    dufu = verse.regulated("江深竹靜兩三家，多事紅花映白花。報答春光知有處，應須美酒送生涯。", strict=False)
    assert dufu.good and any("涯" in n for n in dufu.notes)
    # First-line 涯[麻] also gets JIYUN attribution.
    first_ya = verse.regulated("江深竹靜到天涯，多事紅花映白家。報答春光知有處，應須美酒送流霞。", strict=False)
    assert first_ya.good and any("涯" in n for n in first_ya.notes)
    # 漫[桓/寒桓] and 歎[寒] rhyme with 寒/桓平聲 in old verse.
    assert verse.old("秋風吹野水，萬里水漫漫。對酒歌長夜，臨風發一歎。", strict=False).good
    # 中, 難, 望 keep both 平 and 仄 readings under strict=True.
    for char in ("中", "難", "望"):
        assert verse.sounds(char, strict=True) == {"p", "z"}, char
    assert verse._rhymes(["鄉", "望"], "p", verse.NARROW_OF, True)
    # _usage_rhymes cache isolation under meaning() + label alignment in offer() and advice().
    verse._usage_rhymes.cache_clear()
    with verse.meaning({"中": "陟仲"}):
        pools = verse._usage_rhymes()
    assert "中" in pools[next(iter(verse.NARROW_OF["東"]))]
    adv = verse.advice("絕句", GOOD)
    assert "文韻" in adv["words_that_rhyme"] and "雲" in adv["words_that_rhyme"]["文韻"]
    assert "勤" not in adv["words_that_rhyme"]["文韻"]


@pytest.mark.parametrize("request_text, good", [
    ("魚，寫首詩吧", False),
    ("魚，那部書掛上了嗎", False),
    ("不要寫對聯，寫首詩", False),
    ("不要寫一副對聯，寫首詩", False),
    ("對句不要寫", False),
    ("對聯是什麼？", False),
    ("不要對聯，改寫對句", True),
    ("請寫「對聯」", True),
    ("魚，寫副對聯", True),
    ("魚，來一句對句", True),
    ("write a couplet", True),
    ("write two couplets", True),
])
def test_couplet_requires_explicit_request_to_prefer_rhyming_verse(request_text, good):
    couplet_text = "蟲痕字裡尋秋水\n墨色燈前見古人"
    verdict = fish_bot.poem_verdict(act("好", poem=couplet_text, poem_form="對句"), request_text)
    assert verdict.good is good
    assert "請儘可能合韻" in verse.offer("seed")["prefer"]

