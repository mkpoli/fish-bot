"""A member's wish about how their own work or name is used becomes no public issue."""
import pytest

import fish_bot
from test_fish_bot import MEMBER, ROOM, FakeGitHub, act, decision, issue_room, no_network, sent_texts, talk_to  # noqa: F401

CLAIM = "鱼，你能不能问下我的版权，冷知识L2/26-216和IRG N3010R是我写的，我也要有版权主张"
TITLE = "Record copyright claim for L2/26-216 and IRG N3010R"


@pytest.mark.parametrize("line", [
    CLAIM, "这篇文档是我写的，请注明版权", "請把我的名字從頁面上刪掉", "不要公开我的真名", "the copyright of that document is mine",
    "please remove my name from the page", "この画像の著作権は私のものです",
])
def test_wishes_about_ones_own_work_or_name(line):
    assert fish_bot.private_wish(line)


@pytest.mark.parametrize("line", [
    "鱼，把表里的 Eisoch 改成 Eiso Chan", "来源写错了，应该是《康熙字典》同文书局本", "這本書的版權頁寫著1936年", "我的意思是这本书没有版权了，可以用",
    "这个字的出处不对，我查的是另一版", "我发的图是公版，没有版权", "把我的名單加進路線圖", "《我的版权》这本书加进路线图", "署名少了一个人，应补上原书编者",
    "the credit of this form is wrong, it is from another book",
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
    assert fish_bot._apply_whale_puns(fish_bot._replace_idc_table_headers(line)) == line
    assert len(fish_bot.split_message(line)) == 1
