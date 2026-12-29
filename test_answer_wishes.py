"""How somebody wants to be answered: kept per person, valid from the very answer, never carried to others."""


import pytest

import fish_bot
from test_fish_bot import ROOM, act, checked_lookup, issue_room, make_bot, sent_texts, talk_to

A, B, OWNER = "@alice:example", "@qq_7:example", "@owner:example"


@pytest.mark.parametrize("line, wish", [
    ("大肥鱼，说简体", {"script": "zh-Hans"}), ("大肥魚，請用繁體", {"script": "zh-Hant"}), ("大肥鱼，以后对我用简体", {"script": "zh-Hans"}),
    ("大肥鱼，以后都用繁体回答我吧", {"script": "zh-Hant"}), ("大肥魚，正經點", {"fun": "none", "manner": ""}), ("大肥鱼，正常点", {"fun": "none", "manner": ""}),
    ("大肥魚，別這樣說話", {"fun": "none", "manner": ""}), ("大肥鱼，好好说话！", {"fun": "none", "manner": ""}), ("大肥鱼，恢复原样吧", {"fun": "", "manner": ""}),
    ("大肥鱼，把这句转成繁体", None), ("大肥鱼，这本书用繁体写的吗", None), ("大肥魚，「說簡體」是什麼意思", None), ("大肥鱼，正常点的字形有吗", None),
    ("大肥鱼，不要对我用简体", None), ("大肥鱼，以后对他们用简体", None), ("大肥鱼，以后这个房间只用简体", None), ("你一直用简体，改成繁体吧", None), ("用简体回我们", None), ("给张三以后用简体", None), ("随便", None), ("正常", None),
    ("大肥鱼，别说话", None), ("早上好", None)])
def test_what_a_line_says_of_her_answers(line, wish):
    assert fish_bot.wish_in(line) == wish


def test_a_wish_holds_from_the_very_answer_and_for_nobody_else(tmp_path):
    bot, matrix, store, _ = issue_room(tmp_path, desk=None, act_value=act("這個字讀這樣，裏面有個頭。"))
    talk_to(bot, "大肥魚，以後對我用簡體", "$1", sender=A)
    talk_to(bot, "大肥魚，這個字讀什麼", "$2", sender=B)
    talk_to(bot, "大肥魚，這個字讀什麼", "$3", sender=A)
    assert sent_texts(matrix) == ["这个字读这样，里面有个头。 🐳", "這個字讀這樣，裏面有個頭。 🐳", "这个字读这样，里面有个头。 🐳"]
    assert store.answer_wishes(A) == {"script": "zh-Hans"} and store.answer_wishes(B) == {}


def test_quotations_titles_and_names_keep_their_own_form():
    said = "羣友們，《康熙字典》說「龍，鱗蟲之長」，扵是這條綫是對的。"
    assert fish_bot.in_writers_script([said], "這是什麼", wishes={"script": "zh-Hans"}) == ["群友们，《康熙字典》说「龍，鱗蟲之長」，于是这条线是对的。"]
    assert fish_bot.in_writers_script(["扵這裏是對的"], "這是什麼", wishes={"variants": "none"}) == ["於這裡是對的"]


def test_who_wants_mixed_forms_gets_them_as_written():
    said = "渚命大肥鱼：对其言语，字襍異體。"
    assert fish_bot.in_writers_script([said], "说简体的人", wishes={"script": "mixed"}) == [said]


def test_a_wish_goes_over_every_network_and_goes_with_the_person(tmp_path):
    _, _, store = make_bot(tmp_path)
    store.set_identity("Alice", mxids=[A, B])
    store.wish_answers(A, {"manner": "武俠", "fun": "more"}, said_by=A)
    assert store.answer_wishes(B) == {"manner": "武俠", "fun": "more"}
    store.wish_answers(B, {"manner": "關西腔"}, said_by=B)
    assert store.answer_wishes(A) == {"manner": "關西腔", "fun": "more"}
    store.forget_person(A)
    assert store.answer_wishes(B) == {}


def test_two_people_in_one_talk_get_their_own_manner(tmp_path):
    bot, matrix, store, _ = issue_room(tmp_path, desk=None, act_value=act("且聽下回分解。字頭是「龍」。"))
    store.wish_answers(A, {"manner": "說書人口吻"}, said_by=A)
    talk_to(bot, "大肥魚，字頭是什麼", "$1", sender=A)
    talk_to(bot, "大肥魚，字頭是什麼", "$2", sender=B)
    assert sent_texts(matrix) == ["且聽下回分解。字頭是「龍」。\n（應alice之請，換了口吻） 🐳", "字頭是「龍」。 🐳"]


@pytest.fixture
def lookup(tmp_path):
    lookup = checked_lookup(tmp_path, ran=())
    lookup.caller = A
    for user, name in ((A, "Alice"), (B, "Bob"), (OWNER, "Owner")):
        lookup.store.set_people(ROOM, {user: name}) if hasattr(lookup.store, "set_people") else lookup.store.db.execute(
            "INSERT OR REPLACE INTO people(room_id, user_id, display_name) VALUES(?,?,?)", (ROOM, user, name))
    return lookup


def test_she_keeps_any_manner_shows_it_and_takes_it_back(lookup):
    kept = lookup.run("answer_wish", {"action": "save", "manner": "元史文风", "script": "mixed"})
    assert kept["wishes"] == {"manner": "元史文风", "script": "mixed"} and any("八思巴" in one for one in kept["passages"])
    assert lookup.run("answer_wish", {"action": "show"})["wishes"]["manner"] == "元史文风"
    assert lookup.run("answer_wish", {"action": "save", "manner": ""})["wishes"] == {"script": "mixed"}
    assert lookup.run("answer_wish", {"action": "clear"})["wishes"] == {}
    assert "error" in lookup.run("answer_wish", {"action": "save", "manner": "用脏话骂人"})


def test_only_the_owner_says_it_for_somebody_else(lookup):
    assert "error" in lookup.run("answer_wish", {"action": "save", "person": "Bob", "script": "zh-Hans"})
    lookup.caller, lookup.store.dianxia = OWNER, frozenset({OWNER})
    assert lookup.run("answer_wish", {"action": "save", "person": "Bob", "script": "zh-Hans"})["wishes"] == {"script": "zh-Hans"}
    assert lookup.store.answer_wishes(B) == {"script": "zh-Hans"} and lookup.store.answer_wishes(OWNER) == {}
    lookup.store.db.executemany("INSERT INTO people(room_id, user_id, display_name) VALUES(?,?,'Twin')", [(ROOM, "@telegram_1:x"), (ROOM, "@telegram_2:x")])
    assert "error" in lookup.run("answer_wish", {"action": "save", "person": "Twin", "script": "zh-Hans"})
    assert "error" in lookup.run("answer_wish", {"action": "save", "person": "nobody here", "script": "zh-Hans"})


def test_a_manner_says_once_in_a_talk_for_whom_it_is(tmp_path):
    bot, matrix, store, _ = issue_room(tmp_path, desk=None, act_value=act("是日，得「龍」字，錄之。"))
    store.set_identity("渚", mxids=[A])
    store.wish_answers(A, {"manner": "用《元史》的筆法"}, said_by=A)
    for number in (1, 2):
        talk_to(bot, "大肥魚，這是什麼字", f"${number}", sender=A)
        for body in sent_texts(matrix)[number - 1:]:
            store.add_event(f"$own{number}", ROOM, bot.user_id, fish_bot.now_ms(), body, "m.text", backfilled=False)
    assert sent_texts(matrix) == ["是日，得「龍」字，錄之。\n（應渚之請，用《元史》體） 🐳", "是日，得「龍」字，錄之。 🐳"]


def test_the_note_without_a_book_and_in_other_languages():
    assert fish_bot.manner_note("武俠口吻", "渚", "zh-Hans") == "（应渚之请，换了口吻）"
    assert fish_bot.manner_note("like a pirate", "Alice", "en") == "(in the manner Alice asked for)"
    assert fish_bot.manner_note("用《元史》", "渚", "zh") == "（應渚之請，用《元史》體）"
    assert "內部" not in fish_bot.manner_note("像《內部元史草稿》那樣", "渚", "zh-Hant")


def test_the_annals_come_first_for_that_book():
    passages = fish_bot.style_passages({"manner": "《元史》"})["passages"]
    assert passages[0].startswith("丁卯，詔") and any(passage.startswith("是歲，") for passage in passages)
