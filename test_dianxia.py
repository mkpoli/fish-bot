"""The one who runs the sites has one name in every language."""

import time

import pytest

import fish_bot
from test_fish_bot import ROOM, act, compendium_lookup, issue_room, make_bot, sent_texts


@pytest.mark.parametrize("before, after", [
    ("等站主決定後才會上線。", "等殿下決定後才會上線。"), ("要等站长点头才发。", "要等殿下点头才发。"), ("已开 han-input #563 等站长（殿下）决定", "已开 han-input #563 等殿下决定"),
    ("問群主有沒有公開過", "問殿下有沒有公開過"), ("这要网站管理员决定", "这要殿下决定"), ("已经转给管理网站的人了", "已经转给殿下了"), ("由站主們看", "由殿下她們看"),
    ("サイトのオーナーが決めるよ。", "殿下が決めるよ。"), ("サイト管理人さんに伝えました", "殿下に伝えました"), ("サイトを運営している人に伝えました", "殿下に伝えました"),
    ("사이트 주인이 정해요.", "전하(殿下)가 정해요."), ("사이트를 운영하는 사람에게 전했어요", "전하(殿下)에게 전했어요"), ("운영자님은 바빠요", "전하(殿下)는 바빠요"),
    ("là do chủ trang quyết định", "là do 殿下 (Điện hạ) quyết định"), ("It is for the site's owner to decide.", "It is for 殿下 to decide."),
    ("I need the site owner's go-ahead", "I need 殿下's go-ahead"), ("the owner decides", "殿下 decides"), ("站主要求改", "殿下要求改"), ("本站長會回覆您。", "殿下會回覆您。"), ("站長期望明天上線。", "殿下期望明天上線。"),
    ("ウェブマスターに伝えました。", "殿下に伝えました。"), ("管理人さんに伝えました", "殿下に伝えました"), ("관리자가 정해요", "전하(殿下)가 정해요"), ("Your site-owner will decide.", "殿下 will decide."), ("你家胡妹老师说的", "殿下说的"), ("thanks to mkpoli!", "thanks to 殿下!"), ("榜首还是♪ まくぽり ☆彡 8407", "榜首还是殿下 8407"), ("群主殿下 想问下", "殿下 想问下"), ("我们网站的站长定", "殿下定"),
    ("這個站主已經確認了", "殿下已經確認了"), ("版主还没回", "殿下还没回"), ("故須站主審看後才能發布", "故須殿下審看後才能發布"), ("应站长要求", "应殿下要求"), ("问mkpoli老师", "问殿下"), ("これはmkpoliのサイト", "これは殿下のサイト"), ("mkpoli님께", "殿下께"), ("GlyphAtlas 站长决定了。", "GlyphAtlas 殿下决定了。"),
    ("Ask the site owner PR #12 is open.", "Ask 殿下 PR #12 is open."), ("Ask site owner to check.", "Ask 殿下 to check."), ("It is up to the site owner of course.", "It is up to 殿下 of course."), ("要等運營者決定", "要等殿下決定"), ("由管理者決定", "由殿下決定"), ("運営者が決めます", "殿下が決めます"), ("管理者さんに伝えました", "殿下に伝えました"), ("网站负责人说", "殿下说"), ("殿下（mkpoli / 你家胡妹）", "殿下"), ("thanks mkpoli.", "thanks 殿下."), ("サイト主が言った", "殿下が言った"),
    ("the admin of the site", "殿下"), ("The owner of the repo mkpoli/han-input decided.", "殿下 decided."), ("chủ web", "殿下 (Điện hạ)")])
def test_every_other_name_becomes_dianxia(before, after):
    assert fish_bot.as_dianxia(before) == after
    assert fish_bot.as_dianxia(after) == after


@pytest.mark.parametrize("text", [
    "兩版因避諱字改動而稱改版主要有安永本與文久本", "他写的是「等站主决定」", "> 站主什么时候来\n快了", "字統网的站长回信了", "其他网站的站长也这么写", "上海火车站站长的手稿",
    "https://github.com/mkpoli/fish-bot/issues/116", "mkpoli/fish-bot#116", "file.mkpo.li", "漢字人群主要用這個形", "Discord 的管理员把他請進來了", "the owner of the book pressed a seal here",
    "The owner's seal is on the first leaf.", "a site owner in Japan", "GlyphWiki's site owner answered", "GlyphWiki的站长", "之前青雀古籍的站長說大學有這種", "探測改成204不再洗版主控台404", "chủ trang trại", "この本のオーナーシップ", "殿下慢走", "車站長椅", "網站主頁改好了", "본인이 관리하는 자료", "本站長期開放",
    "這個站長達三公里", "出版主編", "網站主動推送通知。", "管理人才培訓已完成。", "サイトの主要機能を更新しました。", "サイトの主な機能", "這一站主要收喃字", "网站管理者手册", "网站主题改了",
    "He wrote 'the site owner' in his message.", "mkpoli@example.com", "下一站主要看碑刻", "地铁站站长室", "加油站站长", "系统管理员", "數據庫管理者", "他当站长三年了", "此管理员非彼管理员", "您管理员已批准", "本站长久维护", "這個站長條圖", "管理員密碼", "和群主播", "土地オーナーが売却した", "オーナー権限が必要", "このサイトの主目的は記録です", "管理人がいるマンション", "카페 운영자가 말했어요", "관리자모드", "quản trị viên diễn đàn", "chủ trang sức",
    "The group owner of the book club", "店の管理者が言った", "数据库管理员", "图书管理员", "这群主意不错", "另一个网站的站长说", "他們網站的管理員", "お店のオーナーが言った",
    "アパートの管理人さんが言った", "他サイトの管理人が回答", "아파트 관리자가 말했어요", "관리자 권한", "chủ trang sách", "quản trị viên hệ thống", "example.com's site owner", "the site owner for GlyphWiki", "the owner decides whether to sell the book"])
def test_other_people_and_quotations_stay(text):
    assert fish_bot.as_dianxia(text) == text


def strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, (dict, list, tuple)):
        for one in value.values() if isinstance(value, dict) else value:
            yield from strings(one)


def test_no_fixed_line_has_another_name():
    lines = [line for name, value in vars(fish_bot).items() if name.isupper() and isinstance(value, (dict, tuple, list)) for line in strings(value)]
    assert len(lines) > 100
    assert [line for line in lines if any(not match["name"] for match in fish_bot._DIANXIA_RE.finditer(line)) and fish_bot.as_dianxia(line) != line] == []


def test_what_is_sent_kept_and_filed_has_the_name(tmp_path):
    bot, matrix, store, _ = issue_room(tmp_path, desk=None, act_value=act("好"))
    bot._post(ROOM, "已經做好，等站主決定。", "k")
    assert sent_texts(matrix)[-1] == "已經做好，等殿下決定。 🐳"
    store.save_lesson("白文", "文件等站主決定")
    assert store.db.execute("SELECT content FROM lessons").fetchone()[0] == "文件等殿下決定"
    store.keep_elsewhere("$a", "mkpoli/han-input", ROOM, "Wait for the site owner", "The site owner decides.", "en")
    assert store.db.execute("SELECT title, body FROM elsewhere").fetchone()[:] == ("Wait for 殿下", "殿下 decides.")


def test_a_reply_and_a_held_reply_have_the_name(tmp_path):
    bot, matrix, store, _ = issue_room(tmp_path, desk=None, act_value=act("好"))
    for event_id in ("$a", "$b"):
        store.add_event(event_id, ROOM, "@alice:example", 1, "这个呢，还没发吗", "m.text", backfilled=False)
    bot.perform(ROOM, "$a", act("等站主决定后再发。"), [], task="answer")
    bot.deliver_all(everything=True)
    assert sent_texts(matrix)[-1] == "等殿下决定后再发。 🐳"
    bot._awaiting[ROOM] = "$b"
    bot.perform(ROOM, "$b", act("好，等站长看。"), [], task="answer")
    bot._settle_held(ROOM, "已开 https://github.com/mkpoli/han-input/issues/1，等站长决定。")
    assert not any("站长" in line for line in sent_texts(matrix)) and "mkpoli/han-input" in sent_texts(matrix)[-1]


def test_a_note_about_the_accounts_keeps_them():
    line = "mkpoli 在 QQ 叫你家胡妹，由站主決定"
    assert fish_bot.as_dianxia(line, note=True) == "mkpoli 在 QQ 叫你家胡妹，由殿下決定"


def test_many_quotations_take_no_time():
    begun = time.monotonic()
    fish_bot.as_dianxia("「甲」" * 8000 + "站长 " * 8000)
    assert time.monotonic() - begun < 1.5


HERS = "@qq_9:example"


@pytest.fixture
def hers(tmp_path):
    bot, matrix, store = make_bot(tmp_path)
    store.dianxia = frozenset({HERS})
    for account, name in ((HERS, "小胡"), ("@qq_8:example", "殿下"), ("@qq_7:example", "千千结")):
        store.set_display_name(ROOM, account, name)
    return bot, store


def test_every_account_of_hers_is_known_by_the_account_alone(hers):
    bot, store = hers
    assert bot._names(ROOM, [HERS, "@qq_8:example", "@qq_7:example"]) == {HERS: "殿下", "@qq_8:example": "一位成員", "@qq_7:example": "千千结"}
    assert store.canonical_name("殿下") == "殿下"


def test_her_decision_is_no_policy_of_a_member(hers):
    bot, store = hers
    store.add_event("$rule", ROOM, HERS, 1_000, "自造字要有證據", "m.text", backfilled=False)
    bot.elsewhere.send = lambda *_: False
    row = bot.elsewhere.open(ROOM, "$rule", "mkpoli/unencoded-db", "Policy of 小胡", "小胡 set the rule, 千千结老师 asked. See https://example.org/小胡", "zh-Hant", names=["殿下", "千千结"])
    assert row["title"] == "Policy of 殿下" and row["body"].startswith("殿下 set the rule, a member asked.") and row["body"].endswith("/小胡")


def test_the_accounts_come_from_the_settings_and_must_be_accounts(tmp_path):
    path = tmp_path / "config.toml"
    path.write_text('[matrix]\nhomeserver = "https://example.org"\n[bot]\nuser_id = "@fish:example.org"\ndianxia = ["mkpoli"]\n', encoding="utf-8")
    with pytest.raises(ValueError, match="bot.dianxia"):
        fish_bot.Config.load(path)


def test_no_account_of_hers_reaches_an_issue(tmp_path):
    _, _, store = make_bot(tmp_path)
    account = "@owner.of-it:example"
    store.dianxia = frozenset({account})
    written = fish_bot.Elsewhere(store, None, "@fish:example")._as_dianxia(f"By {account}, see https://matrix.to/#/{account} and @owner.of-it. None of it, @owner.of-items said.")
    assert written == "By 殿下, see 殿下 and 殿下. None of it, @owner.of-items said."


@pytest.mark.parametrize("name", ["merge_records", "remove_record"])
def test_records_are_merged_and_retired_on_the_site(tmp_path, monkeypatch, name):
    lookup, server, store = compendium_lookup(tmp_path, monkeypatch)
    monkeypatch.setattr(lookup.compendium, "writes", lambda _: True)
    assert "more than 100 edits" in lookup.run(f"rare_{name}", {"record": "R+06C2"})["error"]
    assert name not in [params.get("name") for method, params, _ in server.requests if method == "tools/call"]
    store.dianxia = frozenset({lookup.caller})
    assert "more than 100 edits" not in str(lookup.run(f"rare_{name}", {"record": "R+06C2"}))
