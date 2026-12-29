"""A member's wish about how their own work or name is used becomes no public issue."""
import pytest

import fish_bot
from test_fish_bot import MEMBER, ROOM, FakeGitHub, act, decision, issue_room, no_network, sent_texts, talk_to  # noqa: F401

CLAIM = "鱼，你能不能问下我的版权，冷知识L2/26-216和IRG N3010R是我写的，我也要有版权主张"
TITLE = "Record copyright claim for L2/26-216 and IRG N3010R"


@pytest.mark.parametrize("line", [
    "我的那件作品有版权，请撤下", "我的问题是这批图版权归我，请撤下", "我的情況是這批圖版權屬於我",
    CLAIM, "这篇文档是我写的，请注明版权", "請把我的名字從頁面上刪掉", "不要公开我的真名", "the copyright of that document is mine",
    "please remove my name from the page", "この画像の著作権は私のものです",
    "请注明我的名字", "Please show my name as the author", "私の名前を削除してください", "제 이름을 삭제해 주세요", "请不要再使用我的照片", "请给我署名", "Xin xóa tên của tôi",
])
def test_wishes_about_ones_own_work_or_name(line):
    assert fish_bot.private_wish(line)


@pytest.mark.parametrize("line", [
    "上一次你伙伴claude用版权拦我的情况还历历在目", "我的問題是版權期滿怎麼算", "這本書的版權歸我國的出版社", "当时用版权拒绝我的理由是什么",
    "鱼，把表里的 Eisoch 改成 Eiso Chan", "来源写错了，应该是《康熙字典》同文书局本", "這本書的版權頁寫著1936年", "我的意思是这本书没有版权了，可以用",
    "这个字的出处不对，我查的是另一版", "我发的图是公版，没有版权", "把我的名單加進路線圖", "《我的版权》这本书加进路线图", "署名少了一个人，应补上原书编者",
    "the credit of this form is wrong, it is from another book", "鱼，我写错了版权信息，作者应当是Alice", "In my opinion the copyright credit should name Alice, not Bob",
])
def test_corrections_of_sources_and_credits_stay_requests(line):
    assert not fish_bot.private_wish(line)


def test_the_wish_is_answered_and_nothing_is_offered(tmp_path):
    bot, matrix, store, github = issue_room(tmp_path, desk=decision(title=TITLE, confidence=0.4), act_value=act("好，这就记给殿下～", issue=True))
    talk_to(bot, CLAIM, "$claim")
    assert not github.created and not github.commented and store.question(ROOM, "@alice:example") is None
    assert sent_texts(matrix)[-1] == fish_bot.PRIVATE_LINES["zh-Hans"]
    assert not any("issue" in text or "记给" in text for text in sent_texts(matrix))
    assert matrix.sent[-1][1]["m.relates_to"]["m.in_reply_to"]["event_id"] == "$claim"


def test_a_sure_desk_opens_nothing_either(tmp_path):
    bot, matrix, _, github = issue_room(tmp_path, desk=decision(title=TITLE), act_value=act("好，这就记给殿下～", issue=True))
    talk_to(bot, CLAIM, "$claim")
    assert not github.created and sent_texts(matrix)[-1] == fish_bot.PRIVATE_LINES["zh-Hans"]


def test_a_yes_to_an_offer_from_before_files_nothing(tmp_path):
    bot, matrix, store, github = issue_room(tmp_path, desk=decision(title=TITLE), act_value=act("", proposal="file"))
    store.add_event("$claim", ROOM, "@alice:example", fish_bot.now_ms() - 60_000, CLAIM, "m.text", backfilled=False)
    store.keep_question(ROOM, fish_bot.IssueQuestion(decision(title=TITLE, reply="这条要帮您开成 issue 吗？"), "$claim", fish_bot.now_ms(), "@alice:example"))
    talk_to(bot, "大肥魚，好", "$yes")
    assert not github.created and store.question(ROOM, "@alice:example") is None
    assert sent_texts(matrix)[-1] == fish_bot.PRIVATE_LINES["zh-Hans"]
    assert matrix.sent[-1][1]["m.relates_to"]["m.in_reply_to"]["event_id"] == "$claim"


def test_a_line_that_only_asks_for_the_issue_after_the_wish(tmp_path):
    bot, matrix, store, github = issue_room(tmp_path, desk=decision(title=TITLE), act_value=act("好～", issue=True))
    store.add_event("$claim", ROOM, "@alice:example", fish_bot.now_ms() - 60_000, CLAIM, "m.text", backfilled=False)
    talk_to(bot, "大肥魚，开个 issue", "$ask")
    assert not github.created and sent_texts(matrix)[-1] == fish_bot.PRIVATE_LINES["zh-Hans"]


def test_another_wish_of_the_same_member_is_filed(tmp_path):
    bot, _, store, github = issue_room(tmp_path, desk=decision(title="Correct the credit of a form"), act_value=act("好～", issue=True))
    talk_to(bot, "大肥魚，把表里的 Eisoch 改成 Eiso Chan，开个 issue", "$ask")
    assert len(github.created) == 1


@pytest.mark.parametrize("line", fish_bot.PRIVATE_LINES.values())
def test_the_line_goes_out_word_for_word(line):
    """fish-say knows the wish by these words, so nothing may rewrite them on the way."""
    assert fish_bot._replace_idc_table_headers(line) == line
    assert len(fish_bot.split_message(line)) == 1


def test_a_wish_in_answer_to_the_link_of_an_issue_is_no_comment(tmp_path):
    bot, matrix, store, github = issue_room(tmp_path, desk=decision(open=False, title="", reply="收到，本鲸记下了。"), act_value=act("收到，本鲸记下了。", issue=True))
    talk_to(bot, "鱼，请不要公开我的真名", "$name")
    assert not github.created and not github.commented and not bot.gemini.calls
    assert sent_texts(matrix)[-1] == fish_bot.PRIVATE_LINES["zh-Hans"]


def test_a_yes_to_an_offer_made_in_chat_files_nothing(tmp_path):
    bot, matrix, store, github = issue_room(tmp_path, desk=decision(title="Remove personal information"), act_value=act("", proposal="file"))
    store.add_event("$name", ROOM, "@alice:example", fish_bot.now_ms() - 60_000, "请不要公开我的真名", "m.text", backfilled=False)
    store.keep_question(ROOM, fish_bot.IssueQuestion(decision(open=False, title="", reply="要开个 issue 吗？"), "$name", fish_bot.now_ms(), "@alice:example"))
    talk_to(bot, "大肥魚，好", "$yes")
    assert not github.created and sent_texts(matrix)[-1] == fish_bot.PRIVATE_LINES["zh-Hans"]


def test_a_correction_soon_after_the_wish_is_filed(tmp_path):
    bot, _, store, github = issue_room(tmp_path, desk=decision(title="Correct the credit of a form"), act_value=act("好～", issue=True))
    store.add_event("$claim", ROOM, "@alice:example", fish_bot.now_ms() - 60_000, CLAIM, "m.text", backfilled=False)
    talk_to(bot, "大肥魚，把表里的 Eisoch 改成 Eiso Chan，开个 issue", "$ask")
    assert len(github.created) == 1


def test_a_quiet_reading_does_not_file_the_wish_of_somebody_else(tmp_path):
    bot, matrix, store, github = issue_room(tmp_path, desk=decision(title=TITLE), act_value=act(""))
    now = fish_bot.now_ms()
    store.add_event("$first", ROOM, "@bob:example", now - 60_000, "这个页面打开很慢，图都出不来", "m.text", backfilled=False)
    store.add_event("$claim", ROOM, "@alice:example", now - 30_000, CLAIM, "m.text", backfilled=False)
    for _ in range(2):
        bot._answer(ROOM, "$first", fish_bot.Call(mode="noticed", prompt=""), quiet=True)
    assert not github.created and sent_texts(matrix) == [fish_bot.PRIVATE_LINES["zh-Hans"]]


def test_a_reply_that_fails_is_sent_later_once(tmp_path, monkeypatch):
    bot, matrix, store, github = issue_room(tmp_path, desk=decision(title=TITLE), act_value=act("", issue=True))
    store.add_event("$claim", ROOM, "@alice:example", fish_bot.now_ms(), CLAIM, "m.text", backfilled=False)
    send = matrix.send

    def down(*_, **__):
        raise fish_bot.MatrixError("503")
    monkeypatch.setattr(matrix, "send", down)
    bot._answer(ROOM, "$claim", fish_bot.Call(mode="auto", prompt=CLAIM))
    assert not matrix.sent and bot._private_lines()
    monkeypatch.setattr(matrix, "send", send)
    later = fish_bot.now_ms() + 61_000
    monkeypatch.setattr(fish_bot, "now_ms", lambda: later)
    bot.pay_owed()
    bot.pay_owed()
    assert sent_texts(matrix) == [fish_bot.PRIVATE_LINES["zh-Hans"]] and not bot._private_lines()


def test_no_chat_tool_opens_an_issue_for_the_wish(tmp_path):
    _, _, store, _ = issue_room(tmp_path, desk=None, act_value=None)
    store.add_event("$claim", ROOM, "@alice:example", fish_bot.now_ms(), "这张图是我拍的，版权归我，请放到页面上", "m.text", backfilled=False)
    lookup = fish_bot.Lookup(None, None, store, owner="mkpoli", memory=False)
    lookup.elsewhere, lookup.here = object(), ROOM
    with pytest.raises(ValueError, match="privately"):
        lookup._open_elsewhere("$claim", "mkpoli/han-input", "Taboo picture", "x")


def test_a_picture_sent_before_the_wish_opens_no_issue(tmp_path):
    _, _, store, _ = issue_room(tmp_path, desk=None, act_value=None)
    now = fish_bot.now_ms()
    store.add_event("$picture", ROOM, "@alice:example", now - 5000, "[image] a.png", "m.image", backfilled=False)
    store.add_event("$claim", ROOM, "@alice:example", now, "这张图是我拍的，版权归我，请放到页面上", "m.text", backfilled=False)
    lookup = fish_bot.Lookup(None, None, store, owner="mkpoli", memory=False)
    lookup.elsewhere, lookup.here, lookup.asked_in = object(), ROOM, "$claim"
    with pytest.raises(ValueError, match="privately"):
        lookup._open_elsewhere("$picture", "mkpoli/han-input", "Taboo picture", "x")


def test_a_short_correction_after_the_wish_is_filed(tmp_path):
    bot, _, store, github = issue_room(tmp_path, desk=decision(title="Correct credit to Alice"), act_value=act("好～", issue=True))
    store.add_event("$claim", ROOM, "@alice:example", fish_bot.now_ms() - 60_000, CLAIM, "m.text", backfilled=False)
    talk_to(bot, "鱼，作者改成Alice", "$ask")
    assert len(github.created) == 1


def test_the_wish_is_passed_on_when_the_chat_only_nods(tmp_path):
    bot, matrix, _, github = issue_room(tmp_path, desk=None, act_value=act("嗯嗯，明白～"))
    talk_to(bot, "鱼，请不要公开我的真名", "$name")
    assert not github.created and sent_texts(matrix)[-1] == fish_bot.PRIVATE_LINES["zh-Hans"]


def test_an_owed_yes_keeps_the_line_it_came_from(tmp_path):
    bot, matrix, store, github = issue_room(tmp_path, desk=decision(title="Remove personal information"), act_value=act(""))
    now = fish_bot.now_ms()
    store.add_event("$name", ROOM, "@alice:example", now - 3_600_000, "请不要公开我的真名", "m.text", backfilled=False)
    store.add_event("$yes", ROOM, "@alice:example", now, "大肥魚，好", "m.text", backfilled=False)
    bot._owe(ROOM, "$yes", decision(open=False, title=""), "$name")
    owed = bot._owed()
    store.set_setting("owed-issues", fish_bot.json.dumps([{**owed[0], "due": 0}]))
    bot.pay_owed()
    assert not github.created and not bot._owed()
    assert sent_texts(matrix)[-1] == fish_bot.PRIVATE_LINES["zh-Hans"]
