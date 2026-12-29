"""The evening of 27 December: she told a member five times that a matter had no issue yet, under messages that linked
the open issue, and said twice that she had added a note to it."""

import pytest

import fish_bot
from test_fish_bot import ROOM, act, decision, issue_room, sent_texts, talk_to

LINK = "https://github.com/mkpoli/han-input/issues/526"
QUESTION = fish_bot.ISSUE_QUESTIONS["detail"].values()


@pytest.mark.parametrize("line, say, desk", [
    (f"大肥魚，尝试解决issue 526 {LINK}, 并把你的建议放在issue上", "本鲸把建议记进 issue 了。", ""),
    (f"大肥魚，我们应该要尝试解决这个问题，而不是继续推迟 {LINK}", "Roysama老师，这回只按 #526 那条说：合设一期。这份改动排成 PR，记给殿下了。", ""),
    (f"大肥魚，这已经成为了issue 526 {LINK},", "Roysama老师，是我看漏了，526 早就开着。已经记给殿下了。", "建议已经补到 #526 里，请殿下看看这样定行不行～"),
    (f"大肥魚，继续放错误报道到issue 526 {LINK}", "抱歉，又犯了同一个错。记进 issue 了。", "收到！这次重复问的那句已经补到 526 里了，没有另开新的。"),
])
def test_a_linked_issue_is_never_called_missing(tmp_path, line, say, desk):
    bot, matrix, _, github = issue_room(tmp_path, desk=decision(open=False, reply=desk), act_value=act(say, issue=True))
    talk_to(bot, line, "$l")
    said = "\n".join(sent_texts(matrix))
    assert said and not any(question in said for question in QUESTION) and "补到" not in said and "记进" not in said
    assert not github.created


def test_the_link_is_given_when_nothing_else_is_left(tmp_path):
    bot, matrix, _, _ = issue_room(tmp_path, desk=decision(open=False, reply=""), act_value=act("本鯨轉給殿下了。", issue=True))
    talk_to(bot, f"大肥魚，看看這個 {LINK}", "$l")
    assert sent_texts(matrix) == [f"#526: {LINK} 🐳"]


def test_an_issue_in_the_line_that_is_answered_counts(tmp_path):
    bot, matrix, store, _ = issue_room(tmp_path, desk=decision(open=False, reply=""), act_value=None)
    store.add_event("$above", "!r", "@a:example", 1, f"記好了 {LINK}", "m.text", backfilled=False)
    store.add_event("$below", "!r", "@b:example", 2, "這個呢", "m.text", backfilled=False, reply_to="$above")
    assert bot._linked_issue("$below") == f"#526: {LINK}" and bot._linked_issue("$none") == ""


@pytest.mark.parametrize("line, claim", [("建议已经补到 556 里了", True), ("加到 20 條了", False), ("資料寫在2026裡面的資料夾。", False), ("把航程加到100里。", False), ("把這條補進字表了", False)])
def test_a_number_without_a_mark_is_an_issue_too(line, claim):
    assert fish_bot.promises_handover((line,)) is claim


def test_a_claim_that_was_all_she_had_becomes_the_question(tmp_path):
    bot, matrix, _, _ = issue_room(tmp_path, desk=decision(open=False, reply="本鯨轉給殿下了。"), act_value=act("", proposal="file"))
    talk_to(bot, "大肥魚，幫我記這個錯誤", "$l")
    assert sent_texts(matrix) == [f"{fish_bot.ISSUE_QUESTIONS['detail']['zh-Hant']} 🐳"]


def test_the_desk_still_answers_after_the_chat(tmp_path):
    bot, matrix, store, _ = issue_room(tmp_path, desk=None, act_value=None)
    store.add_event("$l", "!r", "@a:example", 1, f"看看 {LINK}", "m.text", backfilled=False)
    bot._decide("!r", "$l", fish_bot.Call("auto", "x"), decision(open=False, reply="需要檢查候選順序。"), [], {}, [], after_chat=True)
    assert sent_texts(matrix) == ["需要檢查候選順序。 🐳"]


def test_her_own_words_about_a_missing_issue_go_too(tmp_path):
    bot, matrix, _, _ = issue_room(tmp_path, desk=decision(open=False, reply=""),
                                   act_value=act("這條我看過了。這件事還沒開成issue，您想改哪裡？本鯨轉給殿下了。", issue=True))
    talk_to(bot, f"大肥魚，看看這個 {LINK}", "$l")
    assert sent_texts(matrix) == ["這條我看過了。 🐳"]


def test_a_known_issue_without_a_comment_claims_none():
    assert fish_bot.without_notes("看過了。本鯨把建議補到526裡了。") == "看過了。"
    assert fish_bot.without_notes("表裡補到第三卷了。") == "表裡補到第三卷了。"


@pytest.mark.parametrize("line", ["大肥魚，這個就是 issue 526 呀", "大肥魚，#526 的事", "大肥魚，issue526 怎麼辦"])
def test_a_number_is_enough(tmp_path, line):
    bot, matrix, _, _ = issue_room(tmp_path, desk=decision(open=False, reply=""), act_value=act("本鯨轉給殿下了。", issue=True))
    talk_to(bot, line, "$l")
    assert sent_texts(matrix) == ["#526 🐳"]


def test_an_issue_far_up_the_thread_counts(tmp_path):
    bot, _, store, _ = issue_room(tmp_path, desk=None, act_value=None)
    for number in range(5):
        store.add_event(f"$t{number}", "!r", "@a:example", number, f"看 {LINK}" if number == 0 else "這個", "m.text", backfilled=False,
                        reply_to=f"$t{number - 1}" if number else "")
    assert bot._linked_issue("$t4") == f"#526: {LINK}"


def test_the_question_is_asked_once(tmp_path):
    bot, matrix, store, _ = issue_room(tmp_path, desk=decision(open=False, reply=""), act_value=act("本鯨轉給殿下了。", issue=True))
    talk_to(bot, "大肥魚，字圖太小了", "$one")
    asked = sent_texts(matrix)[-1]
    assert asked == f"{fish_bot.ISSUE_QUESTIONS['detail']['zh-Hant']} 🐳"
    store.add_event("$asked", ROOM, bot.user_id, fish_bot.now_ms(), asked, "m.text", backfilled=False)
    talk_to(bot, "大肥魚，頁面太慢了", "$two")
    assert sent_texts(matrix)[-1] == f"{fish_bot.UNRECORDED_LINES['zh-Hant']} 🐳"


@pytest.mark.parametrize("claim", ["记上了。", "已经记上了。", "已加进 issue 了。", "issue 开好了。", "本鲸已经加到 #556 了。"])
def test_nothing_is_claimed_before_it_is_written(tmp_path, claim):
    bot, matrix, _, _ = issue_room(tmp_path, desk=decision(open=False, reply=claim), act_value=act(f"看过了。{claim}", issue=True))
    talk_to(bot, f"大肥魚，看看 {LINK}", "$l")
    assert sent_texts(matrix) == ["看過了。 🐳"]


def test_the_desk_does_not_repeat_what_is_left_of_the_reply(tmp_path):
    """27 December, 20:16: 「收到。🐳」, a sticker, and 「收到。🐳」 again."""
    bot, matrix, _, _ = issue_room(tmp_path, desk=decision(open=False, reply="收到。🐳"), act_value=act("收到。已經轉給殿下了。", issue=True))
    bot._awaiting[ROOM], bot._outbox[ROOM] = "$l", [{"due": 0, "content": {"msgtype": "m.text", "body": "收到。已經轉給殿下了。"}, "key": "k", "type": "m.room.message", "task": "chat", "held": True, "answers": "$l"}]
    bot._settle_held(ROOM, "收到。🐳")
    assert sent_texts(matrix) == ["收到。 🐳"]


@pytest.mark.parametrize("line, claim", [
    ("本鲸在 #565 里把这条也注明了：是拿旧字代替。", True), ("本鯨在 #526 下面補充上去了。", True),
    ("I noted that in #565.", True), ("#565 裡已經寫著這一點。", False), ("作者在 #565 裡注明了出處。", False), ("要本鯨在 #565 補充嗎？", False)])
def test_a_note_on_an_issue_is_a_claim(line, claim):
    """27 December, 20:42: said in a turn that wrote nothing."""
    assert fish_bot.says_noted(line) is claim
