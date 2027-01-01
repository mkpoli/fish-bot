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
    assert sent_texts(matrix) == ["且聽下回分解。字頭是「龍」。 🐳", "字頭是「龍」。 🐳"]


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


def test_a_manner_never_appends_meta_disclaimer_note(tmp_path):
    bot, matrix, store, _ = issue_room(tmp_path, desk=None, act_value=act("是日，得「龍」字，錄之。"))
    store.set_identity("渚", mxids=[A])
    store.wish_answers(A, {"manner": "用《元史》的筆法"}, said_by=A)
    talk_to(bot, "大肥魚，這是什麼字", "$1", sender=A)
    assert sent_texts(matrix) == ["是日，得「龍」字，錄之。 🐳"]
    assert not hasattr(fish_bot, "manner_note")
    assert not hasattr(fish_bot, "MANNER_NOTES")


@pytest.mark.parametrize("bad_line", [
    "且聽下回分解。（應Misura之請，換了口吻） 🐳",
    "是日，得「龍」字，錄之。\n（應渚之請，用《元史》體） 🐳",
    "（应Misura之请，换了口吻） 🐳",
    "（應殿下之請，換了口吻）",
    "按Misura老師的要求換了語氣來回您。",
    "按「老師」要求換了語氣。",
    "照您吩咐，改了口吻說這句。",
    "依殿下指示用了這個風格回答。",
    "遵老師交代換了說法。",
    "因為你要求我這樣說，所以才換了口吻。",
    "這句是按您的要求這麼說的。",
    "I spoke like this because Misura asked me to.",
    "I changed my tone as you requested.",
    "Written in this tone at Misura's request.",
    "Here you go (in the manner Alice asked for).",
    "Here you go in the style of 元史, as Misura asked.",
    "（Misuraのリクエストの口調）",
    "（Misuraのリクエストで元史風）",
    "Misuraの要望に合わせて口調を変えました。",
    "(Misura 님의 청으로 원사체)",
    "(Misura 님이 청한 말투)",
    "Misura 님의 요청에 따라 말투를 바꿨어요.",
    "(giọng này là theo lời Misura)",
    "Theo lời Misura, tôi đổi giọng.",
])
def test_request_meta_disclaimers_are_rejected(bad_line):
    faults = fish_bot.reply_faults(act(bad_line), None)
    assert any("meta-disclaimer" in f for f in faults), f"Expected meta-disclaimer fault for: {bad_line}"


@pytest.mark.parametrize("good_line", [
    "且聽下回分解。字頭是「龍」。 🐳",
    "是日，得「龍」字，錄之。 🐳",
    "《說文》：「龍，鱗蟲之長。」",
    "這條記錄由 Misura 老師提交，出處為《太平廣記》。",
    "已按 Roysama 老師的要求把 R+222D 的 IDS 改為 ⿱宀⿱丆皿。",
    "已按老師要求修改資料庫的字體欄位。",
    "應殿下之請，已把這個版本加入 Roadmap。",
    "已照殿下吩咐在 Roadmap 補上這個版本。",
    "這個字按《康熙字典》的說法讀作某切。",
    "I filed the bug as requested by Misura.",
    "I updated the database because Misura asked me to.",
    "Reported by Misura in #zh; filed as #201.",
    "Roysama asked about the difference between IRG and Unicode Consortium.",
    "因《廣韻》要求平仄相對，所以這句換了字。",
    "> （應Misura之請，換了口吻）\n好的，以後不加這種話。",
])
def test_legitimate_citations_and_attributions_are_not_flagged(good_line):
    faults = fish_bot.reply_faults(act(good_line), None)
    assert not any("meta-disclaimer" in f for f in faults), f"Unexpected meta-disclaimer fault for: {good_line}"


def test_perform_strips_leaked_meta_disclaimer_even_without_correction(tmp_path):
    """Defense-in-depth: even if a provider bypasses reply_faults or returns a leaked disclaimer,
    perform() strips it before posting to the room."""
    bot, matrix, store, _ = issue_room(tmp_path, desk=None, act_value=act("且聽下回分解。字頭是「龍」。（應Misura之請，換了口吻） 🐳"))
    store.wish_answers(A, {"manner": "說書人口吻"}, said_by=A)
    talk_to(bot, "大肥魚，字頭是什麼", "$1", sender=A)
    assert sent_texts(matrix) == ["且聽下回分解。字頭是「龍」。 🐳"]


def test_the_annals_come_first_for_that_book():
    passages = fish_bot.style_passages({"manner": "《元史》"})["passages"]
    assert passages[0].startswith("丁卯，詔") and any(passage.startswith("是歲，") for passage in passages)


def test_extensions_wish_allows_ext_b_only_for_that_person(tmp_path, monkeypatch):
    # Fake lively_forms table containing ONLY an Extension B form (U+20000+) for a common character.
    ext_b = "\U0002008A"  # CJK Extension B ideograph
    assert not fish_bot.on_every_phone(ext_b)
    monkeypatch.setattr(
        fish_bot,
        "lively_forms",
        lambda: {"看": [(ext_b, 3, ("《康熙字典》古文",), True)]},
    )
    sample = "今天我們來看看這個詞在古書裡的寫法，一共收了十幾條記錄。"

    # Default (allow_extensions=False): Extension B form is strictly filtered out.
    plain_text, plain_chosen = fish_bot.lively(sample, seed="s1")
    assert plain_text == sample and plain_chosen == []

    # With allow_extensions=True: Extension B form is allowed.
    ext_text, ext_chosen = fish_bot.lively(sample, seed="s1", allow_extensions=True)
    assert ext_b in ext_text and len(ext_chosen) == 1 and ext_chosen[0].form == ext_b

    # End-to-end isolation across A (渚: mixed + many + extensions=yes), B (Roysama: zh-Hans + none), C (default).
    C = "@charlie:example"
    plain_reply = "今天我們來看看這條古書記錄，繁简異體都有記載，一共收了十幾條。"
    bot, matrix, store, _ = issue_room(tmp_path, desk=None, act_value=act(plain_reply))
    store.wish_answers(A, {"script": "mixed", "variants": "many", "extensions": "yes", "manner": "《元史》"}, said_by=A)
    store.wish_answers(B, {"script": "zh-Hans", "variants": "none"}, said_by=B)

    talk_to(bot, "大肥魚，這條怎麼讀", "$a1", sender=A)
    talk_to(bot, "大肥鱼，这条怎么读", "$b1", sender=B)
    talk_to(bot, "大肥魚，這條怎麼讀", "$c1", sender=C)

    # Check _forms_allowed caps: A gets FORMS_WHEN_MANY (5), B gets 0, C gets 0 (B is a plain reader near), chime gets 0.
    assert bot._forms_allowed("$a1", act(plain_reply), "called") == fish_bot.FORMS_WHEN_MANY
    assert bot._forms_allowed("$b1", act(plain_reply), "called") == 0
    assert bot._forms_allowed("$c1", act(plain_reply), "called") == 0
    assert bot._forms_allowed("$a1", act(plain_reply), "chime") == 0

    sent = sent_texts(matrix)
    # A keeps mixed script AND receives injected Extension B+ form.
    assert "繁简異體" in sent[0] and ext_b in sent[0]
    # B gets Simplified Chinese with ZERO Extension B+ forms.
    assert "繁简异体" in sent[1] and ext_b not in sent[1]
    # C gets Traditional Chinese with ZERO Extension B+ forms and never gets A's manner note.
    assert "繁簡異體" in sent[2] and ext_b not in sent[2] and "應" not in sent[2]

    # General room visit / welcome / multi-caller catchup on A's message must NOT inherit A's personal wishes.
    row_a = store.db.execute("SELECT * FROM events WHERE event_id=?", ("$a1",)).fetchone()
    assert bot._wishes(row_a, "visit") == {}
    assert bot._wishes(row_a, "welcome") == {}
    assert bot._in_writers_script(ROOM, "$a1", ["繁简異體"], task="visit") == ["繁簡異體"]

    # Revoking extensions/variants invalidates cached _with_forms picks on retry.
    store.db.execute("DELETE FROM lively_posts")
    item = {"content": {"msgtype": "m.text", "body": sample}, "forms": 5, "answering": "$a1", "key": "retry1", "task": "called"}
    first_content, _, _ = bot._with_forms(ROOM, item)
    assert ext_b in first_content["body"]
    store.wish_answers(A, {"extensions": "no", "variants": "none"}, said_by=A)
    second_content, _, _ = bot._with_forms(ROOM, item)
    assert ext_b not in second_content["body"]


def test_extensions_wish_via_tool_and_reply_faults_respects_manner(lookup):
    kept = lookup.run("answer_wish", {"action": "save", "script": "mixed", "variants": "many", "extensions": "yes", "manner": "《元史》"})
    assert kept["wishes"]["extensions"] == "yes"
    assert lookup.caller_wishes["manner"] == "《元史》"
    assert "error" not in kept
    bad = lookup.run("answer_wish", {"action": "save", "extensions": "maybe"})
    assert "error" in bad and "extensions must be one of" in bad["error"]

    # reply_faults must not scold a reply in the caller's requested manner, while still flagging unrequested acts.
    act_manner = act("且聽下回分解，此事甚妙。")
    assert not any("storyteller" in f for f in fish_bot.reply_faults(act_manner, lookup, request="這個字怎麼讀"))
    lookup.caller_wishes = {}
    assert any("storyteller" in f for f in fish_bot.reply_faults(act_manner, lookup, request="這個字怎麼讀"))


@pytest.mark.parametrize("refusal", [
    "真㗎……不过系半桶水喳。本鲸嘅广州话系借嚟顶一两句，讲多两句就露馅，都系返去宁波话稳阵啲。",
    "這句「今日拝なびら」（ちゅーうがなびら）本鯨認得是琉球話的招呼，可認得歸認得，回不出下一句呀，只能乾著眼替您翻資料。",
    "本鯨不會講荊州話，只會一點普通話。",
    "本鯨不會講。",
    "本鯨唔識講廣東話。",
    "本鯨不會講「滿語」。",
    "I cannot speak French.",
    "I can only speak a little Cantonese.",
])
def test_language_or_dialect_refusal_is_flagged_by_reply_faults(refusal):
    faults = fish_bot.reply_faults(act(refusal), None, request="今日拝なびら！")
    assert any("Do not refuse, hedge, or disclaim" in f for f in faults)


@pytest.mark.parametrize("confident, req", [
    ("ちゅーうがなびら！本鯨や元気やいびーん！", "請用沖繩語回我，「今日拝なびら！」"),
    ("梗係識講啦！本鯨講廣州話冇難度，老師想傾啲乜嘢？", "你会讲广州话吗"),
    ("莫得问题！本鲸讲荆州话稳得很，老师尽管问！", "你会讲荆州话吗"),
    ("餃子煮破就露餡了。", "餃子怎麼煮"),
    ("他不會講粵語。", "他會粵語嗎"),
    ("我不會講假話。", "你會說謊嗎"),
    ("好的，改回普通話。", "改回普通話吧"),
])
def test_confident_language_or_dialect_reply_passes(confident, req):
    faults = fish_bot.reply_faults(act(confident), None, request=req)
    assert not any("Do not refuse, hedge, or disclaim" in f for f in faults)
    assert not any("only quoted Japanese" in f for f in faults)


@pytest.mark.parametrize("line, expected", [
    ("大肥魚，用粵語回我", {"manner": "用粵語"}),
    ("大肥鱼，以后对我用荆州话", {"manner": "用荆州话"}),
    ("大肥魚，請用琉球語跟我說", {"manner": "用琉球語"}),
    ("大肥鱼，这本书是用粤语写的吗", None),
    ("大肥鱼，以后对他们用粤语", None),
    ("大肥鱼，他以后用粤语回我", None),
    ("大肥鱼，以后用客家话回我们", None),
    ("大肥鱼，说笑话", None),
    ("大肥鱼，说实话", None),
    ("大肥鱼，用电话回我", None),
])
def test_language_or_dialect_request_saved_as_personal_manner_wish(line, expected):
    assert fish_bot.wish_in(line) == expected


def test_dialect_wish_isolated_per_user(tmp_path):
    bot, matrix, store, _ = issue_room(tmp_path, desk=None, act_value=act("梗係識講啦！"))
    talk_to(bot, "大肥魚，以後對我用粵語", "$d1", sender=A)
    talk_to(bot, "大肥魚，你好", "$d2", sender=B)
    assert store.answer_wishes(A) == {"manner": "用粵語"}
    assert store.answer_wishes(B) == {}
    row_a = store.db.execute("SELECT * FROM events WHERE event_id=?", ("$d1",)).fetchone()
    row_b = store.db.execute("SELECT * FROM events WHERE event_id=?", ("$d2",)).fetchone()
    assert bot._wishes(row_a, "called") == {"manner": "用粵語"}
    assert bot._wishes(row_b, "called") == {}

