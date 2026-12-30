"""When she sends a sticker, and which."""
import pytest

import fish_bot
from test_fish_bot import FakeWeb, ROOM, USER, act, event, make_bot


def uploaded(store, *names):
    for sticker in fish_bot.STICKERS:
        if not names or sticker.name in names:
            store.set_sticker(sticker.name, sticker.sha256, f"mxc://example/{sticker.name}", 1)


def sent(matrix):
    return [content["url"].rpartition("/")[2] for _, kind, content in matrix.events if kind == "m.sticker"]


def ask(bot, line, name="$call"):
    trigger = event(line, event_id=name)
    bot.ingest(ROOM, trigger, backfilled=False)
    bot.answer(ROOM, trigger)


# Lines of the rooms in the week before 28 December 2026.
@pytest.mark.parametrize("said, say, happens", [
    ("哇 太強了", "殿下過獎矣，139條不過照着原附表逐條對碼位耳", "praise"),
    ("一脈相鯨🐳 😂", "某某老師您笑出來了，本鯨的鯨魚尾巴就藏不住了", "joke"),
    ("境的中古音是上声", "原来如此，谢谢 某某 老师指正～「境」是中古上声", "member was right"),
    ("还有德川將軍的諱也缺末筆", "記下了，某某老师～那日本那边就不只明治一条了", "work noted"),
    ("鱼，早稻田那个你也可以挂上", "某某 老师，早稻田那部也挂上了：《附释文互注礼部韵略》", "entered"),
    ("肥鱼，怎么没收 ⿺𰻞也", "某某 老师，本鲸查过啦，珍字集覽里确实还没有这条记录", "not found"),
    ("鱼，那这个有打算优化/改进之类吗", "某某老师，本鲸翻了一圈 ids-input、han-compose 和 glyph-atlas 的 issue，都没找到关于 ㇯ 的改进条目", "not found"),
    ("what about this one", "Nothing found in the archive.", "not found"),
    ("這個字呢", "查過《康熙字典》，裡面沒有這個字。", "not found"),
    ("thanks, can you look up 𠮷?", "I couldn't find 𠮷.", "not found"),
    ("「飯」字的古音是什麼？", "查了三處都沒找到。", "not found"),
    ("謝謝，幫我看看這個檔", "看過了，裡面沒有問題。", "thanks"),
    ("謝謝，幫我看看這個檔", "看過了，裡面沒有這個問題。", "thanks"), ("謝謝，幫我看看這個檔", "查過了，未見明顯問題。", "thanks"),
    ("魚 找一下例子", "某某老師，本鯨查到了：三門灣鄉音裡有這個字", "source found"),
    ("鱼，还有吗", "某某老师，本鲸翻了一遍，又找到两条同一批的占位记录，释义都没找到", "source found"),
    ("大肥鱼，前情提要", "欢迎来到 Glyph Atlas 社区✨ 我们是一群喜欢东亚古文字的朋友，收集抄本与刻本里的字形，既有汉字、罕字和未编码字形，也聊西夏文。那部书已上线了。", ""),
    ("> 千千结老师，有公开图像，谢谢\n这个本子呢", "这个本子在上海图书馆", ""),
])
def test_what_happens_is_read_from_the_line_and_the_opening_of_the_answer(said, say, happens):
    assert fish_bot.sticker_event(said, say)[0] == happens


def test_every_sticker_of_the_table_exists():
    known = {sticker.name for sticker in fish_bot.STICKERS}
    assert {name for *_, names in fish_bot.STICKER_EVENTS for name in names} | set(fish_bot.WAIT_STICKERS) <= known


@pytest.mark.parametrize("line", ["不是那個意思", "大肥魚 ） (￣ー￣)", "这个还是混乱的，鱼", "又错了，笨鱼", "鱼，你能不能问下我的版权", "你还用的繁体回答", "大肥魚 stop spamming", "大肥魚 That's not great, you broke the link.", "大肥魚，別發表情了", "大肥魚，你的貼圖有版權問題"])
def test_no_sticker_under_a_complaint_or_a_question_of_rights(tmp_path, line):
    bot, matrix, store = make_bot(tmp_path, act=act("已经改好了", sticker="yay"))
    uploaded(store)
    ask(bot, line)
    assert sent(matrix) == []


def test_an_answer_without_one_gets_the_sticker_of_what_happens(tmp_path):
    bot, matrix, store = make_bot(tmp_path, act=act("某某 老师，早稻田那部也挂上了"))
    uploaded(store)
    ask(bot, "鱼，早稻田那个你也可以挂上")
    assert sent(matrix) == ["stamp"]


def test_the_longest_unsent_goes_first(tmp_path):
    bot, matrix, store = make_bot(tmp_path, act=act("某某 老师，早稻田那部也挂上了"))
    uploaded(store)
    bot._sticker_last = {"stamp": 9, "fingergun": 3, "ok": 5}
    ask(bot, "鱼，早稻田那个你也可以挂上")
    assert sent(matrix) == ["camera"]


def test_a_note_is_not_shown_when_nothing_was_noted(tmp_path):
    bot, matrix, store = make_bot(tmp_path, act=act("記下了"))
    uploaded(store, "note")
    ask(bot, "大肥魚 還有這個")
    assert sent(matrix) == []


def test_an_apology_gets_none_by_itself(tmp_path):
    bot, _, store = make_bot(tmp_path)
    uploaded(store)
    assert bot._fitting_sticker(ROOM, "魚", act("抱歉，已经改好了"), noted=False) == ""


def test_a_room_rests_between_two_and_has_a_limit_in_the_hour(tmp_path, monkeypatch):
    bot, matrix, store = make_bot(tmp_path, act=act("好耶", sticker="yay"))
    uploaded(store)
    ask(bot, "大肥魚!", "$one")
    bot.gemini.act_value = act("好耶", sticker="love")
    ask(bot, "大肥魚!", "$two")
    assert sent(matrix) == ["yay"] and bot.gemini.sticker_mood is False
    now = fish_bot.now_ms()
    bot._sticker_times[ROOM] = [now - 200_000 - number for number in range(fish_bot.STICKERS_AN_HOUR)]
    assert not bot._sticker_due(ROOM, "大肥魚!")
    bot._sticker_times[ROOM].pop()
    assert bot._sticker_due(ROOM, "大肥魚!")


def test_a_member_who_asks_for_one_gets_it_at_once(tmp_path):
    bot, matrix, store = make_bot(tmp_path, act=act("", sticker="read"))
    uploaded(store)
    bot._sticker_sent(ROOM, "yay")
    ask(bot, "大肥魚 發那個看古籍的表情")
    assert sent(matrix) == ["read"] and len(bot.gemini.sticker_offers) == len(fish_bot.STICKERS) - 1


def test_the_model_is_offered_a_few_and_the_fitting_ones_first(tmp_path):
    bot, _, store = make_bot(tmp_path)
    uploaded(store)
    offered = bot._stickers_now(ROOM, "晚安")
    assert offered[:3] == ["night", "sleepy", "cozy"] and len(offered) == fish_bot.STICKERS_OFFERED


def test_what_was_sent_is_known_after_a_restart(tmp_path):
    bot, _, store = make_bot(tmp_path)
    uploaded(store)
    meaning = next(sticker.meaning for sticker in fish_bot.STICKERS if sticker.name == "cozy")
    store.add_event("$s", ROOM, USER, fish_bot.now_ms(), f"[sticker] {meaning}", "m.sticker", backfilled=False)
    assert store.stickers_sent(USER)[0][2] == "cozy"


@pytest.mark.parametrize("before, line, shown", [
    (None, "大肥魚 查一下這個", "sticker"), (60_000, "大肥魚 查一下這個", "line"), (None, "大肥魚 又錯了，再查", "line")])
def test_a_quiet_room_gets_a_sticker_with_the_waiting_line(tmp_path, monkeypatch, before, line, shown):
    monkeypatch.setattr(fish_bot, "WORKING_ACK_DELAY", 0.0)
    bot, matrix, store = make_bot(tmp_path)
    uploaded(store)
    bot.lookup = fish_bot.Lookup(FakeWeb(), None, store, owner="mkpoli")
    if before is not None:
        bot._sticker_sent(ROOM, "yay", fish_bot.now_ms() - before)

    def looks_up(*_, lookup=None, **__):
        lookup.on_slow("web_search")
        return fish_bot.Act(say=("久等了",), react_to=None, react="", issue=False)

    bot.gemini.act = looks_up
    ask(bot, line)
    lines = [message["body"] for _, message, _ in matrix.sent]
    # The words always go out: a sticker alone answers nobody.
    assert sent(matrix) == (["salute"] if shown == "sticker" else []) and lines == [fish_bot.WORKING_LINES["zh-Hant"], "久等了 🐳"]


@pytest.mark.parametrize("line", ["麻煩老師幫我看一下", "這個字已經從表裡移除了", "2330", "https://www"])
def test_plain_lines_are_neither_a_complaint_nor_a_joke(line):
    assert not fish_bot.no_sticker_under(line) and fish_bot.sticker_event(line)[0] == ""


@pytest.mark.parametrize("say", ["沒找到出處", "找不到出处", "某某老师，翻了三处，都没找到"])
def test_nothing_found_is_not_a_find(say):
    assert fish_bot.sticker_event("魚 查一下", say)[0] == "not found"


def test_a_quoted_wish_for_a_sticker_does_not_lift_the_pause(tmp_path):
    bot, matrix, store = make_bot(tmp_path, act=act("好", sticker="yay"))
    uploaded(store)
    bot._sticker_sent(ROOM, "ok")
    ask(bot, "> 發那個表情\n大肥魚，查一下這個字")
    assert sent(matrix) == []


def test_a_sticker_alone_is_no_answer_to_a_question(tmp_path, caplog):
    bot, matrix, store = make_bot(tmp_path, act=act(sticker="stare"))
    uploaded(store)
    ask(bot, "大肥魚，這個字怎麼讀？")
    assert sent(matrix) == []
    assert "the answer was empty" in caplog.text


def _heard(bot, line, name="$heard"):
    bot.ingest(ROOM, event(line, event_id=name), backfilled=False)
    return name


def test_a_turn_with_a_waiting_sticker_has_no_second_one(tmp_path, monkeypatch):
    monkeypatch.setattr(fish_bot, "WORKING_ACK_DELAY", 0.0)
    bot, matrix, store = make_bot(tmp_path)
    uploaded(store)
    bot.lookup = fish_bot.Lookup(FakeWeb(), None, store, owner="mkpoli")

    def looks_up(*_, lookup=None, **__):
        lookup.on_slow("web_search")
        return fish_bot.Act(say=("找到了，出處在這裡",), react_to=None, react="", issue=False, sticker="yay")

    bot.gemini.act = looks_up
    ask(bot, "大肥魚 查一下這個")
    assert len(sent(matrix)) == 1


def test_a_sticker_that_waits_to_go_out_counts(tmp_path):
    bot, _, store = make_bot(tmp_path)
    uploaded(store)
    bot._outbox[ROOM] = [{"sticker": "yay"}]
    assert not bot._sticker_due(ROOM, "大肥魚!")


@pytest.mark.parametrize("name, say, shown", [
    ("live", "某某老師，那個改動還在排隊", []), ("live", "某某老師，新的頁面已經上線了", ["live"]),
    ("repair", "某某老師，這個還沒修好", []), ("repair", "某某老師，明天修好後通知您", []), ("launch", "I'll launch it tomorrow.", []), ("live", "某某老師，這個功能還沒正式上線", []), ("live", "I'll ping you once it is live.", []),
    ("found", "I haven't found it.", []), ("found", "某某老師，三處都沒找到這個字", []), ("found", "某某老師，本鯨查到了：三門灣鄉音裡有這個字", ["found"]),
])
def test_a_sticker_of_a_fact_needs_the_fact(tmp_path, name, say, shown):
    bot, matrix, store = make_bot(tmp_path, act=act(say, sticker=name))
    uploaded(store, name)
    ask(bot, "魚，那個怎麼樣了")
    assert sent(matrix) == shown


@pytest.mark.parametrize("say, name", [
    ("這個避諱字少了最後一筆", "missing"), ("這兩個是同一個字的異體", "variant"), ("這個字的讀音有三個", "rhyme"), ("一共 128條，都在這裡", "abacus"),
    ("左邊木右邊每，⿰木每", "blocks"), ("這是拓片上的字", "rubbing"), ("畫好了，您看看", "painter"),
    ("這兩形依UCV處理", "unify"), ("這個異體需要分碼", "disunify"), ("這個字在碼表裡是U+31234", "codechart"),
    ("這個未編碼字顯示成豆腐塊", "tofu"), ("WS2024審查中", "irg"), ("IRG postponed this proposal.", "postpone"),
    ("這是明刻本的原書影書證", "evidence"), ("恭喜，這個字正式入碼了", "encoded")])
def test_what_an_answer_is_about_has_its_sticker(say, name):
    assert name in fish_bot.sticker_event("魚，看看這個", say)[1]


def test_a_picture_is_not_claimed_where_none_was_drawn():
    assert fish_bot.bears_out("painter", "畫好了，您看看") and not any(
        fish_bot.bears_out(name, say) for name, say in [("painter", "明天再看看"), ("painter", "沒畫好。"), ("painter", "只畫了一半。"), ("painter", "못 그렸어요"), ("cut", "沒有這個字圖。"), ("cut", "沒剪出來。"), ("encoded", "尚未正式入碼"), ("encoded", "沒有過審"), ("encoded", "It is not encoded yet.")])


def test_every_sheet_is_listed_and_she_knows_the_place():
    from pathlib import Path
    folder = Path(fish_bot.__file__).parent / "docs" / "stickers"
    page = (folder / "README.md").read_text(encoding="utf-8")
    assert all(f"({one.name})" in page for one in folder.glob("*.webp"))
    assert sum(int(line.split("|")[2]) for line in page.splitlines() if ".webp](" in line and line.startswith("|")) == len(fish_bot.STICKERS)
    assert "docs/stickers" in Path(fish_bot.__file__).read_text(encoding="utf-8")


def test_sticker_gallery_page_matches_generator():
    import make_sticker_page
    from pathlib import Path

    html_file = Path(fish_bot.__file__).parent / "docs" / "stickers" / "index.html"
    content = html_file.read_text(encoding="utf-8")
    assert content == make_sticker_page.render()
    for sticker in fish_bot.STICKERS:
        if not sticker.media:
            assert f'../../stickers/{sticker.name}.png' in content
        else:
            assert f'<code>{sticker.name}</code>' in content
