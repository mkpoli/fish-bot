"""26 to 28 December: a message was answered twice within seconds, and the second answer said the first one again. What
comes after a first answer is only what is new, as a reply to it, and opens with a mark."""

import pytest

import fish_bot
from test_fish_bot import ROOM, act, decision, issue_room, sent_texts, talk_to

KEY = fish_bot.FOLLOWS_KEY


@pytest.mark.parametrize(("first", "second"), [
    ("老师，是本鲸的错：原书第36页特意把「吉」缺末笔列为日本固有习惯。后来说到德川吉宗，本鲸没再核对原文就把它补进了避讳字表，这是我加的，不是书里写的。我现在把这条撤掉。 🐳",
     "这次是本鲸没再核对原文就把「吉」补进避讳字表，确实是我说错了，已经在把那条撤掉了。以后这类出处本鲸先查原书再动手，抱歉啦！"),
    ("老师。这会儿还写不进 GitHub，等注释真出现在 #70 下面、说清两件是同一个问题，并指明 #71 这次重开也是错误之后，本鲸再跟您说一声。",
     "老师，已经在 #70 下面加了注释：#71 和 #70 是同一个问题，这次重开也算一条错误。🐳"),
    ("老师，还没发呢，本鲸自己贴不了文件，刚才说「这就送来」是话说早了。文件已在 unencoded-db #682 上，本鲸再催一下，让负责的伙伴把白文的 xlsx 和 PDF 直接发到这里。 🐳",
     "还没发出来呢，本鲸自己贴不了文件呀，白文的 xlsx 和 PDF 已经在 unencoded-db #682 上，本鲸再催一下负责的伙伴直接发到这里 🐳"),
    ("這條已經記在 #12 了。", "这条已经记在 #12 了。"),
])
def test_a_repetition_leaves_nothing(first, second):
    assert fish_bot.what_is_new(second, [first]) == ""


@pytest.mark.parametrize(("first", "second", "new"), [
    ("老师，这条要写到 mkpoli/fish-bot#70，还没写上。", "老师，写到 #70 了：https://github.com/mkpoli/fish-bot/issues/70#issuecomment-1",
     "写到 #70 了：https://github.com/mkpoli/fish-bot/issues/70#issuecomment-1"),
    ("這裡的數值是5。", "這裡的數值是-5。", "這裡的數值是-5。"),
    ("老师，标签加好了。", "老师，标签加好了。作者栏改成了空白，来源页还要再查。", "作者栏改成了空白，来源页还要再查。"),
    ("这组您看可以吗？", "第二组六对合并成一条。您看可以吗？", "第二组六对合并成一条。您看可以吗？"),
    ("It is not recorded.", "It is not recorded. Reply `!fish issue` with what to record.", "Reply `!fish issue` with what to record."),
    ("这个字已经收录在珍字集览里了。", "这个字还没有收录在珍字集览里。", "这个字还没有收录在珍字集览里。"),
    ("這個字是 𗀀。", "這個字是 𗁜。", "這個字是 𗁜。"), ("結構是 ⿰木林。", "結構是 ⿱木林。", "結構是 ⿱木林。"),
    ("已經記在 R+1A4B 了。", "已經記在 R+1A4C 了。", "已經記在 R+1A4C 了。"), ("讀音是 a。", "讀音是 b。", "讀音是 b。"),
    ("抱歉，看錯成 5。", "抱歉，是 9。", "抱歉，是 9。"), ("标签加好了。", "作者栏改成了：\n空白。", "作者栏改成了：\n空白。"),
    ("标签加好了。", "收到。", ""),
    ("The scan is up.", "The scan is up. It is dated ca. 1850 by the library.", "It is dated ca. 1850 by the library."),
])
def test_only_what_is_new_is_left(first, second, new):
    assert fish_bot.what_is_new(second, [first]) == new


def test_two_answers_together_can_hold_all_of_a_third():
    assert not fish_bot.what_is_new("标签加好了。来源页查过了。", ["标签加好了。", "来源页查过了。"])


@pytest.mark.parametrize(("lang", "text", "whole", "kind"), [
    ("zh-Hant", "之前說的那條寫到 #7 了", "↳ 補充：寫到 #7 了", "adds"), ("zh-Hans", "刚才说错了，是第 9 页", "↳ 更正：刚才说错了，是第 9 页", "corrects"),
    ("ja", "書いておいたよ", "↳ 補足：書いておいたよ", "adds"), ("ko", "적어 뒀어요", "↳ 보충: 적어 뒀어요", "adds"),
    ("vi", "Mình ghi lên rồi", "↳ Bổ sung: Mình ghi lên rồi", "adds"), ("en", "↳ Addition: It is there", "↳ Addition: It is there", "adds"),
    ("zh-Hant", "剛才本鯨沒說錯，確實是第9頁", "↳ 補充：剛才本鯨沒說錯，確實是第9頁", "adds"),
    ("zh-Hant", "原書抄本這裡寫錯了偏旁", "↳ 補充：原書抄本這裡寫錯了偏旁", "adds"),
])
def test_the_mark_stands_first_and_once(lang, text, whole, kind):
    assert fish_bot.follow_opening(text, lang) == (whole, kind)


def test_a_second_post_replies_to_the_first_and_calls_the_member(tmp_path):
    bot, matrix, _, _ = issue_room(tmp_path, desk=decision(reply=""), act_value=act("标签加好了。"))
    talk_to(bot, "大肥鱼，加个标签", "$1")
    first = len(matrix.sent)
    bot._tell(ROOM, "$1", "标签加好了。")
    assert len(matrix.sent) == first
    bot._tell(ROOM, "$1", "标签加好了。来源页在 https://glyphatlas.org/sources")
    _, content, _ = matrix.sent[-1]
    assert content["body"] == "↳ 补充：来源页在 https://glyphatlas.org/sources"
    assert content[KEY] == {"event": "$sent", "kind": "adds"}
    assert content["m.relates_to"] == {"m.in_reply_to": {"event_id": "$sent"}}
    assert content["m.mentions"]["user_ids"]


def test_a_line_that_says_she_is_at_work_is_no_first_answer(tmp_path):
    bot, matrix, _, _ = issue_room(tmp_path, desk=decision(reply=""), act_value=act(""))
    bot._tell(ROOM, "$1", fish_bot.WORKING_LINES["zh-Hans"], tag="working")
    assert matrix.sent[-1][1][fish_bot.PLACEHOLDER_KEY] is True
    bot._tell(ROOM, "$1", "标签加好了。")
    assert matrix.sent[-1][1]["body"] == "标签加好了。" and KEY not in matrix.sent[-1][1]


def test_an_answer_from_before_a_restart_counts(tmp_path):
    bot, matrix, _, _ = issue_room(tmp_path, desk=decision(reply=""), act_value=act(""))
    bot.store.db.execute("INSERT INTO events(event_id, room_id, sender, ts, body, reply_to) VALUES('$old', ?, ?, 1, '标签加好了。', '$1')", (ROOM, bot.user_id))
    bot._tell(ROOM, "$1", "标签加好了。")
    assert not matrix.sent
    bot._tell(ROOM, "$1", "作者栏也清空了。")
    assert matrix.sent[-1][1][KEY]["event"] == "$old"


def test_what_is_ready_together_is_one_post(tmp_path):
    bot, matrix, _, github = issue_room(tmp_path, desk=decision(title="Add a dark mode", reply=""), act_value=act("好主意，這就記下來～", issue=True))
    talk_to(bot, "大肥魚，希望加上深色模式", "$w")
    assert github.created and len(sent_texts(matrix)) == 1 and "↳" not in sent_texts(matrix)[0]


@pytest.mark.parametrize("line", [fish_bot.RELAY_LINES["zh-Hans"], fish_bot.FAILED_LINES["retry"]["zh-Hans"], fish_bot.BROKE_LINES["zh-Hans"][0]])
def test_a_line_about_herself_is_no_first_answer(tmp_path, line):
    bot, matrix, _, _ = issue_room(tmp_path, desk=decision(reply=""), act_value=act(""))
    bot.store.db.execute("INSERT INTO events(event_id, room_id, sender, ts, body, reply_to) VALUES('$old', ?, ?, 1, ?, '$1')", (ROOM, bot.user_id, line))
    bot._tell(ROOM, "$1", "标签加好了。")
    assert matrix.sent[-1][1]["body"] == "标签加好了。"


def test_what_she_is_still_typing_goes_out_first(tmp_path):
    bot, matrix, _, _ = issue_room(tmp_path, desk=decision(reply=""), act_value=act(""))
    bot._outbox[ROOM] = [{"due": 9e12, "content": {"msgtype": "m.text", "body": "标签加好了。"}, "key": "k", "type": "m.room.message", "task": "called", "voice": "$1"}]
    bot._tell(ROOM, "$1", "作者栏也清空了。")
    assert sent_texts(matrix) == ["标签加好了。", "↳ 補充：作者栏也清空了。"]


def test_only_the_first_part_calls_the_member(tmp_path):
    bot, matrix, _, _ = issue_room(tmp_path, desk=decision(reply=""), act_value=act("标签加好了。"))
    talk_to(bot, "大肥鱼，加个标签", "$1")
    before = len(matrix.sent)
    bot._post(ROOM, "长" * 4000, "k", extra_content={KEY: {}, "m.mentions": {"user_ids": ["@a:example"]}})
    parts = [content for _, content, _ in matrix.sent[before:]]
    assert len(parts) > 1 and "m.mentions" in parts[0] and not any("m.mentions" in part or KEY in part for part in parts[1:])
