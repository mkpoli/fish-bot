"""The evening of 28 December: a comment had to wait, and each 「你还没有写上」 asked for one more. The words are the members'."""

import time

import pytest

import fish_bot
from test_fish_bot import ROOM, act, sent_texts
from test_one_issue import MISURA, Night

BOT = "mkpoli/fish-bot"
REPORT = "你还用的繁体回答，继续把这个添加评论作为error report"
AGAIN = "你还用的繁体回答，继续把这个添加评论作为error report放到issue 116上面"
URL = f"https://github.com/{BOT}/issues/116#issuecomment-8149167794"
COMPLAINT = "大肥鱼，加issue到fish-bot，简中-繁中-文言 乱切换，出现了简中问繁中答甚至文言答的情况"


@pytest.fixture
def night(tmp_path, monkeypatch):
    night = Night(tmp_path, monkeypatch)
    night.line(REPORT, "$first")
    night.store.keep_elsewhere("$first", f"{BOT}#116", ROOM, "Comment on #116", "x", "zh-Hans")
    night.store.set_elsewhere("$first", f"{BOT}#116", state="failed", told="later")
    monkeypatch.setattr(night.bot, "turn", lambda *_, **__: pytest.fail("the model was asked"))
    return night


def again(night, body, event_id="$again", sender=MISURA):
    night.line(body, event_id, sender=sender)
    return night.bot._asked_again(ROOM, event_id)


@pytest.mark.parametrize("body", ["你还没有写上", "> 这条要写到 mkpoli/fish-bot#116，还没写上\n\n你还没有写上", AGAIN, "写好了吗？", "怎么还没写", "链接呢"])
def test_a_repeated_request_is_told_how_it_stands(night, body):
    night.line(body, "$again")
    night.bot._chat(ROOM, "$again", fish_bot.Call("chat", body), MISURA)
    said = sent_texts(night.matrix)
    assert len(said) == 1 and "还在排队" in said[0] and f"https://github.com/{BOT}/issues/116" in said[0]
    assert not night.places


def test_the_time_is_told_once(night, monkeypatch):
    def hear(event_id, **more):
        night.line("记到这个issue上", event_id)
        night.store.keep_elsewhere(event_id, f"{BOT}#116", ROOM, "Comment on #116", "x", "zh-Hans")
        night.bot.elsewhere.hear(ROOM, {"type": fish_bot.ISSUE_STATE_TYPE, "sender": night.bot.user_id, "event_id": f"$s{event_id}",
                                        "content": {"event_id": event_id, "repo": f"{BOT}#116", "state": "failed", "why": "many", **more}})
        return fish_bot.Elsewhere.later(night.store.elsewhere(event_id, f"{BOT}#116"), "zh-Hans")

    until = fish_bot.now_ms() + 25 * 60_000
    assert "大约 25 分钟后" in hear("$a", waits=True, until=until, first=True)
    assert hear("$b", waits=True, until=until, first=False) == "这条也排上了～ 🐳"
    assert hear("$c") == fish_bot.NOTE_LINES["zh-Hans"]["later"].format(repo=f"{BOT}#116")
    assert hear("$d", waits=True, until="soon", first=True) == fish_bot.NOTE_LINES["zh-Hans"]["later"].format(repo=f"{BOT}#116")
    assert again(night, "你还没有写上") and "还在排队" in sent_texts(night.matrix)[-1]


def test_once_it_is_written_the_link_is_the_answer(night):
    night.line(AGAIN, "$second")
    night.store.keep_elsewhere("$second", f"{BOT}#116", ROOM, "Comment on #116", "x", "zh-Hans")
    night.store.set_elsewhere("$first", f"{BOT}#116", state="opened", number=116, url=URL, told="number")
    assert again(night, "你还没有写上")
    assert URL in sent_texts(night.matrix)[-1]


@pytest.mark.parametrize("more", [
    {"body": "你还没有写上", "sender": "@other:example"}, {"body": "把这个始终写不上issue评论的问题作为issue放在fish-bot上面"},
    {"body": "这个字的出处你还没有写上，应该是《集韵》"}, {"body": "大肥鱼成古风小生了？？"}, {"body": "为什么没有异体字"}, {"body": "没有"}])
def test_anything_new_is_a_new_matter(night, more):
    assert not again(night, **more)


@pytest.mark.parametrize("said, before, same", [
    (AGAIN, REPORT, True), (REPORT, AGAIN, True), (AGAIN + "、", AGAIN, True), ("帮我把这个加到fish-bot的issue #116上面", "帮我把这个加到fish-bot的issue #117上面", False),
    ("帮我记一下这个bug：页面打开是空白的", "帮我记一下这个bug：页面打开是乱码的", False), ("帮我记一下这个bug：页面打开是乱码的", "帮我记一下这个bug", False), ("记一下", "记一下", False)])
def test_the_same_request_has_the_same_words(said, before, same):
    assert fish_bot.asks_the_same(said, before) is same


def test_a_question_under_something_else_is_about_that(night):
    night.line("PR #64 已经合并", "$other", sender=night.bot.user_id)
    night.line("写好了吗？", "$q", "$other")
    assert not night.bot._asked_again(ROOM, "$q")
    night.line("这条要写到 mkpoli/fish-bot#116，还没写上", "$wait", sender=night.bot.user_id)
    night.line("写好了吗？", "$q2", "$wait")
    assert night.bot._asked_again(ROOM, "$q2")


def test_the_link_of_another_comment_is_not_the_answer(night):
    night.store.set_elsewhere("$first", f"{BOT}#116", state="opened", number=116, url=URL, told="number")
    night.line("把「云」的事也记到116上", "$b")
    night.store.keep_elsewhere("$b", f"{BOT}#116", ROOM, "Comment on #116", "y", "zh-Hans")
    night.store.set_elsewhere("$b", f"{BOT}#116", state="failed", until=fish_bot.now_ms() + 600_000, told="later")
    assert again(night, "你还没有写上")
    assert URL not in sent_texts(night.matrix)[-1] and "10 分钟" in sent_texts(night.matrix)[-1]


def test_nothing_was_asked_before(night):
    night.store.db.execute("DELETE FROM elsewhere")
    assert not again(night, "你还没有写上")


@pytest.mark.parametrize("text, first", [
    ("浪已渐平，伏惟珍重。🐳", True), ("笔搁三回墨未干，催声又到耳边传。", True), ("风向东北，浪高两尺，海面还算平。Roysama老师，已经写上去了", True),
    ("十二月廿八，晴。这次改用简体", True), ("Misura老師，東邊日出，西邊雨；維基有字", False), ("已经写上了，在 #116。风平浪静。", False),
    ("这个字是对的，不用再改了。", False), ("已经改好了，您再看看吧。", False), ("查无此字，尚待核实。", False), ("字形相近，异体共存。", False), ("一月三日，晴，见于《集韵》。", False), ("风向标这个词怎么写", False), ("Roysama老师，波浪何来，细查即明。表上写的是巛", True)])
def test_the_answer_comes_before_the_play(text, first):
    assert fish_bot.plays_first(text) is first
    assert any("begins with verse" in fault for fault in fish_bot.reply_faults(act(text), None, request="写好了吗")) is first


def test_verse_is_not_what_is_left_of_a_promise(night):
    night.line("记一下这个", "$more")
    night.bot._awaiting[ROOM] = "$more"
    night.bot._outbox[ROOM] = [{"due": 0, "content": {"msgtype": "m.text", "body": "这条记到 #116 了。浪已渐平，伏惟珍重。🐳"}, "key": "k",
                                "type": "m.room.message", "task": "chat", "held": True, "answers": "$more"}]
    night.bot._settle_held(ROOM, "这条要写到 mkpoli/fish-bot#116，还没写上")
    assert sent_texts(night.matrix) == ["这条要写到 mkpoli/fish-bot#116，还没写上"]


@pytest.mark.parametrize("body", [COMPLAINT, REPORT, AGAIN, "大肥魚要用規範字", "你怎么又用文言回答"])
def test_the_mixture_is_no_fault_to_file(night, body):
    night.line(body, "$script")
    night.bot._answer(ROOM, "$script", fish_bot.Call("auto", body))
    said = sent_texts(night.matrix)
    assert len(said) == 1 and "故意" in said[0] and "白话" in said[0].replace("話", "话") and not night.places


@pytest.mark.parametrize("body", ["网页的简体繁体切换有问题，加issue", "搜索框输简体搜不到繁体，回答说没有", "这个字简体和繁体不一样", "繁体的「鯨」怎么写", "文言里这个字怎么读", "你查一下这个字在繁体里的写法，回答我", "大肥鱼，你觉得这个字简体和繁体是不是混了？",
                                  "你刚发的图片里简体和繁体混了，加issue", "你怎么把《说文》和文言搞混了"])
def test_a_page_or_a_character_may_be_the_matter(body):
    assert not fish_bot.complains_of_script(body)


def test_no_promise_of_one_script():
    said = "Roysama老师，是我这边的问题：您用简体问，答案就该跟着用简体，不应当漂成繁体甚至文言。这条记下了，issue。"
    assert any("on purpose" in fault for fault in fish_bot.reply_faults(act(said), None, request=COMPLAINT))
    assert not any("on purpose" in fault for fault in fish_bot.reply_faults(act("混着写是故意的，文言难懂就说一声～"), None, request=COMPLAINT))


def test_the_checks_are_quick():
    began = time.perf_counter()
    for text in ("你还" * 4000, "回复繁" * 3000, "简体问" * 3000, "月" * 9000, "怎么都" * 3000, "这条" * 3000):
        fish_bot.complains_of_script(text), fish_bot.plays_first(text), fish_bot._NOT_THERE_RE.fullmatch(text)
    assert time.perf_counter() - began < 1
