"""A volume, a rhyme and a 反切 of the 《廣韻》 come from its entry, also in an example. 29 December: a sample line had 真韻 in 卷四."""

import pytest

import fish_bot
from test_fish_bot import act


def test_every_rhyme_has_its_volume():
    rhymes = [rhyme for _, rhymes in fish_bot.GUANGYUN_VOLUMES for rhyme in rhymes]
    assert [len(rhymes) for _, rhymes in fish_bot.GUANGYUN_VOLUMES] == [28, 29, 55, 60, 34] and len(set(rhymes)) == 206
    assert {entry[0] for entries in fish_bot.guangyun().values() for entry in entries} == set(rhymes)


def test_what_the_book_has():
    (entry,) = fish_bot.rhyme_book_entries("代")
    assert (entry["volume"], entry["rhyme"], entry["攝"], entry["反切"], entry["sound"]) == ("卷四（去聲）", "代韻（第19）", "蟹攝", "徒耐切", "定開一咍去")
    assert [one["反切"] for one in fish_bot.rhyme_book_entries("重")] == ["直容切", "直隴切", "柱用切"]
    assert fish_bot.rhyme_book_entries("真") == fish_bot.rhyme_book_entries("眞") != [] and fish_bot.rhyme_book_entries("东") and not fish_bot.rhyme_book_entries("鿔")
    # 辨 and 端 both belong to 山攝 (桓 is a 韻 in 山攝, not a 攝).
    assert all(e["攝"] == "山攝" for e in fish_bot.rhyme_book_entries("辨"))
    assert all(e["攝"] == "山攝" for e in fish_bot.rhyme_book_entries("端"))


def test_sixteen_she_partition_and_invalid_she_detection():
    all_206 = {rhyme for _, rhymes in fish_bot.GUANGYUN_VOLUMES for rhyme in rhymes}
    assert len(fish_bot.GUANGYUN_SHE) == 16 and set(fish_bot._RHYME_TO_SHE) == all_206
    # Dec 31 12:46 regression: 桓摄 is invalid (桓 is a 韻 in 山攝).
    dec31 = "不是拼音，本鲸是照着《广韵》看的：辨读蒲苋切，端读多官切，山摄和桓摄两个字根本碰不上。"
    assert any("桓攝" in f and "山攝" in f for f in fish_bot.false_rhyme_places(dec31))
    assert any("rhyme_book" in f for f in fish_bot.reply_faults(act(dec31), None))
    # Other invalid 攝 names (including mixed-script) and wrong valid-攝 claims are caught.
    for bad in ("東攝的字", "寒摄平声", "《廣韻》裡說「桓摄」。", "《廣韻》桓韻屬通摄。", "《廣韻》端字多官切，屬通攝。", "《廣韻》桓韻屬通攝。"):
        assert fish_bot.false_rhyme_places(bad), bad
    # Valid 16-攝 references, ordinary 攝 words, and explicit corrections pass cleanly.
    for ok in (
        "《廣韻》端字多官切，屬桓韻（山攝）。",
        "《廣韻》沒有「桓攝」，桓韻屬於山攝。",
        "「桓攝」不存在。",
        "桓攝是錯誤名稱。",
        "沒有 ‘桓攝’。",
        "這張書影拍攝得很清楚。",
        "請先攝取營養。",
        "《廣韻》桓韻，通攝影集。",
        "通攝、山攝、宕攝皆屬十六攝。",
    ):
        assert fish_bot.false_rhyme_places(ok) == [], ok


@pytest.mark.parametrize("line", [
    "《廣韻》卷四真韻：「真，職鄰切。」", "「代」字《廣韻》在去聲真韻。", "《廣韻》代韻，職鄰切。", "《廣韻》去聲真第十九。", "《廣韻》「真」，徒真切。", "「車」，《廣韻》有九魚切和昌遮切兩讀。", "《广韵》卷一代韵，徒耐切。"])
def test_what_does_not_fit_is_a_fault(line):
    assert fish_bot.false_rhyme_places(line)
    assert any("rhyme_book" in fault for fault in fish_bot.reply_faults(act(line), None))


@pytest.mark.parametrize("line", [
    "《廣韻》卷一真韻：「真，職鄰切。」", "《广韵》卷四代韵，徒耐切，定母。", "《廣韻》「重」有直容切、直隴切、柱用切三讀，分屬鍾韻、腫韻、用韻。", "《集韻》卷四真韻，之人切。",
    "《廣韻》沒有「徒真切」這個音。", "這部《廣韻》的卷四掃描還在排隊。", "《廣韻》去聲代韻。", "《廣韻》開發頁上完整切字增至5,993字。", "《廣韻》先暫緩全本重切。", "《廣韻》好幾個版本都有漏切。", "《廣韻》各本全量補切。", "《廣韻》第一小韻德紅切。", "《廣韻》卷一「東」「冬」兩部合韻。", "《廣韻》卷一有第一條「東，德紅切」。", "《廣韻》中「好」讀上聲晧韻，今粵語讀去聲。", "《廣韻》是宋代韻書，公字古紅切。", "《廣韻》「好」讀晧韻，今粵語讀平聲。", "《廣韻》是宋代韻書，卷一屬上平聲。",
    "《廣韻》「中」字平聲東韻，去聲陟仲切。", "《廣韻》「東」字為古紅切，先第2步查反切上字。", "這本書裡真韻的字很多。", "《廣韻》一共兩百零六韻，平聲分上下兩卷。"])
def test_what_fits_or_is_no_claim_passes(line):
    assert fish_bot.false_rhyme_places(line) == []


def test_every_entry_of_the_book_passes():
    for char, entries in list(fish_bot.guangyun().items())[::40]:
        for rhyme, fanqie, *_ in entries:
            if fanqie:
                volume = "一二三四五"[fish_bot._RHYME_PLACES[rhyme][0] - 1]
                line = f"《廣韻》卷{volume}{rhyme}韻「{char}」，{fanqie}切。"
                assert fish_bot.false_rhyme_places(line) == [], line
