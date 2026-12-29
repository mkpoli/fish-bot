"""27 December, 22:32 to 22:46: eight replies to teasing, each with another apology."""

import pytest

import fish_bot
from test_fish_bot import ROOM, act, issue_room, sent_texts, talk_to

FIRST = "本鲸今天确实让两位老师都急了，两件都是本鲸的不是，抱歉 🐳"


def room(tmp_path, reply, before=FIRST, **more):
    bot, matrix, store, _ = issue_room(tmp_path, desk=None, act_value=act(reply, **more))
    if before:
        store.add_event("$before", ROOM, bot.user_id, fish_bot.now_ms() - 60_000, before, "m.text", backfilled=False)
    return bot, matrix, store


@pytest.mark.parametrize("reply, left", [
    ("Roysama老师，是本鲸不对：先前拿授权一层层追问，把您都逼得跑了两趟，对不起。那个邮箱地址本鲸也不往群里贴。", "那个邮箱地址本鲸也不往群里贴。"),
    ("让您为难，对不起。文件现在在 unencoded-db #682 上。", "文件现在在 unencoded-db #682 上。"),
    ("抱歉，字頭應該是「厯」，已經改好了。", "字頭應該是「厯」，已經改好了。"),
    ("抱歉，刚才查到这个字读lí。", "刚才查到这个字读lí。"), ("抱歉，請先重新登入再下載。", "請先重新登入再下載。"), ("抱歉這個字應該讀lik6。", "這個字應該讀lik6。"),
    ("不用不好意思，直接貼圖就行。", "不用不好意思，直接貼圖就行。"), ("Sorry, the page is back. Reload it.", "the page is back. Reload it.")])
def test_the_second_apology_is_left_out(tmp_path, reply, left):
    bot, matrix, _ = room(tmp_path, reply)
    # Called in the script of the reply, which is then not turned into the other one.
    name = "大肥魚" if any(char in reply for char in "請這貼") or "字頭" in reply else "大肥鱼"
    talk_to(bot, f"{name}，您好意思啊", "$l")
    assert sent_texts(matrix)[-1] == f"{left} 🐳"


def test_nothing_but_an_apology_becomes_a_reaction(tmp_path):
    bot, matrix, _ = room(tmp_path, "Roysama老师，是本鲸不对，对不起。")
    talk_to(bot, "大肥鱼，知识肥鱼", "$l")
    assert sent_texts(matrix) == []
    assert [content["m.relates_to"]["key"] for _, kind, content in matrix.events if kind == "m.reaction"] == ["🐳"]


def test_a_second_sorry_sticker_alone_becomes_a_reaction(tmp_path):
    bot, matrix, store, _ = issue_room(tmp_path, desk=None, act_value=act(sticker="sorry"))
    store.add_event("$before", ROOM, bot.user_id, fish_bot.now_ms() - 60_000, FIRST, "m.text", backfilled=False)
    bot._stickers_now = lambda _room, _said="": ("sorry",)
    talk_to(bot, "大肥鱼，知识肥鱼", "$l")
    assert sent_texts(matrix) == []
    assert [content["m.relates_to"]["key"] for _, kind, content in matrix.events if kind == "m.reaction"] == ["🐳"]


def test_the_first_apology_goes_out(tmp_path):
    bot, matrix, _ = room(tmp_path, "是本鲸看错了，对不起。", before="")
    talk_to(bot, "大肥鱼，你看错了", "$l")
    assert sent_texts(matrix) == ["是本鲸看错了，对不起。 🐳"]


def test_an_agents_apology_or_an_old_one_is_not_hers(tmp_path):
    bot, _, store = room(tmp_path, "", before="")
    store.add_event("$old", ROOM, bot.user_id, fish_bot.now_ms() - fish_bot.SORRY_MS - 1000, FIRST, "m.text", backfilled=False)
    assert not bot._sorry_lately(ROOM)
    store.add_event("$new", ROOM, bot.user_id, fish_bot.now_ms(), FIRST, "m.text", backfilled=False)
    assert bot._sorry_lately(ROOM)


@pytest.mark.parametrize("given", ["copyright confirm.", "Eiso Chan 说大家都可以用", "他同意了", "不用署名"])
def test_a_permission_that_was_given_is_not_asked_for_again(tmp_path, given):
    bot, matrix, store = room(tmp_path, "表收到了。方便时请问一下做表的老师，参考文献里要不要署名、写什么名字？", before="")
    assert not bot._leave_given(ROOM, "@alice:example")
    store.add_event("$given", ROOM, "@alice:example", fish_bot.now_ms() - 1000, given, "m.text", backfilled=False)
    talk_to(bot, "大肥鱼，表在这里", "$l")
    assert sent_texts(matrix) == ["表收到了。 🐳"]


@pytest.mark.parametrize("line", ["可以用吗？", "还没授权", "这个字不用改", "避諱字表可以看了"])
def test_other_lines_give_no_permission(line):
    assert not fish_bot.gives_leave(line)


def test_a_permission_counts_only_for_the_person_who_gave_it(tmp_path):
    bot, _, store = room(tmp_path, "", before="")
    store.add_event("$a", ROOM, "@a:example", fish_bot.now_ms(), "我的照片可以用。", "m.text", backfilled=False)
    assert bot._leave_given(ROOM, "@a:example") and not bot._leave_given(ROOM, "@b:example")
    store.add_event("$b", ROOM, "@b:example", fish_bot.now_ms(), "這是掃描", "m.text", backfilled=False)
    store.add_event("$q", ROOM, bot.user_id, fish_bot.now_ms(), "許可をいただけますか。", "m.text", backfilled=False, reply_to="$b")
    assert bot._leave_given(ROOM, "@b:example") and not bot._leave_given(ROOM, "@c:example")


@pytest.mark.parametrize("line, left", [
    ("The download is at https://example.org/file.pdf. May I credit you?", "The download is at https://example.org/file.pdf."),
    ("方便的话请从https://example.org/a.pdf下载，是否需要署名？", "方便的话请从https://example.org/a.pdf下载。"),
    ("署名已經改好了，還有其他問題嗎？", "署名已經改好了，還有其他問題嗎？"), ("許可をいただけますか。", "")])
def test_only_the_question_is_cut(line, left):
    assert fish_bot.without_leave_question(line) == left
