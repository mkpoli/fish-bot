"""27 December, 22:18: 「魚過載了？」 was answered with 「這件事還沒開成 issue。要記的話…」."""

import pytest

import fish_bot
from test_fish_bot import ROOM, act, decision, issue_room, sent_texts, talk_to

OFFERS = [line for lines in (fish_bot.ISSUE_QUESTIONS["detail"], fish_bot.UNRECORDED_LINES) for line in lines.values()]


def offered(matrix):
    return any(line in text for text in sent_texts(matrix) for line in OFFERS)


@pytest.mark.parametrize("line", ["魚過載了？", "大肥魚你在嗎", "鱼是不是坏了？", "大肥鱼，还好吗？", "大肥魚，這是什麼字？", "大肥魚，早安"])
@pytest.mark.parametrize("desk", ["", "要記成 issue 嗎？", "本鯨轉給殿下了。"])
def test_a_question_or_a_greeting_is_no_report(tmp_path, line, desk):
    bot, matrix, _, github = issue_room(tmp_path, desk=decision(open=False, reply=desk), act_value=act("沒過載，只是剛才一時沒跟上～已經記給殿下了。", issue=True))
    talk_to(bot, line, "$l")
    assert not offered(matrix) and "issue" not in "".join(sent_texts(matrix)) and not github.created
    assert sent_texts(matrix) and all(text.strip() for text in sent_texts(matrix))


def test_when_nothing_is_left_she_says_that_she_saw_it(tmp_path):
    bot, matrix, _, _ = issue_room(tmp_path, desk=decision(open=False, reply=""), act_value=act("已經記給殿下了。", issue=True))
    talk_to(bot, "魚過載了？", "$l")
    assert sent_texts(matrix) == [fish_bot.SEEN_LINES["zh-Hant"]]


@pytest.mark.parametrize("line", ["大肥魚，字圖太小了", "大肥魚，這個字的部首不對", "大肥魚，幫我記這個錯誤", "大肥魚，希望有夜間模式", "大肥鱼，这页打不开", "big fat fish, the map is broken",
                                  "大肥魚，ボタンが見えない", "大肥魚能不能把這頁改寬一點？", "大肥魚，這頁打不開？",
                                  "大肥魚，字圖太小了？", "大肥魚，頁面一直轉圈", "大肥魚，検索が動かない", "大肥魚，검색이 작동하지 않아요", "big fat fish, the page crashes on startup",
                                  "big fat fish, trang web không hoạt động"])
def test_a_fault_or_a_wish_still_gets_the_question(tmp_path, line):
    bot, matrix, _, _ = issue_room(tmp_path, desk=decision(open=False, reply=""), act_value=act("本鯨轉給殿下了。", issue=True))
    talk_to(bot, line, "$l")
    assert offered(matrix)


def test_an_offer_that_is_not_made_leaves_no_question_behind(tmp_path):
    bot, matrix, store, _ = issue_room(tmp_path, desk=decision(open=True, confidence=0.3, reply="要記給殿下嗎？"), act_value=act("還好。已經記給殿下了。", issue=True))
    talk_to(bot, "魚過載了？", "$l")
    assert sent_texts(matrix) == ["還好。 🐳"] and store.question(ROOM, "@alice:example") is None


def test_a_matter_an_agent_has_is_not_offered(tmp_path):
    bot, matrix, store, _ = issue_room(tmp_path, desk=None, act_value=None)
    store.add_event("$l", ROOM, "@a:example", fish_bot.now_ms(), "大肥魚，字圖太小了", "m.text", backfilled=False)
    assert bot._may_offer(ROOM, "$l", "detail")
    store.mark_handled("$l", "handed")
    assert not bot._may_offer(ROOM, "$l", "detail") and not bot._may_offer(ROOM, "$l", "confirm")
    bot._ask_back(ROOM, "$l", decision(open=False, reply=""), "detail")
    assert sent_texts(matrix) == []
