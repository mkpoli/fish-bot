"""The evening of 27 December: a question about the taboo table was answered by her and by the agent that keeps it, an
entry was changed by both, and the complaint about it was filed with the site the example came from."""

import pytest

import fish_bot
from test_fish_bot import ROOM, checked_lookup, faults
from test_handover import Talk
from test_relay_replies import called

ROY = "@qq_a:example"
LI = "鱼，书影和避讳字形码位以及IDS不匹配"
SHUN = "鱼，避讳字对应码位  未编码 改为   U+2944E"
COMPLAINT = ("鱼，添加issue，当前的大肥鱼鱼子代理似乎存在部分冲突，例如两者对同一个问题进行重复回答。\n比如\nQ鱼，书影和避讳字形码位以及IDS不匹配\n"
             "A1 本鲸看了避讳字表里「曆」的那一条\nA2 「曆」这条也在查")
REPOS = ("mkpoli/glyph-atlas", "mkpoli/han-input", "mkpoli/unencoded-db", "mkpoli/ids-input", "mkpoli/fish-bot")


@pytest.fixture
def table(tmp_path, monkeypatch):
    room = Talk(tmp_path, monkeypatch)
    room.now = 1_798_160_400_000  # 10:00 in Japan.
    room.member("避讳字表加了哪些字", "$old", sender=ROY)
    room.agent("@Roysama老师，避讳字表今晚更新了，现在共564条", "$keeper", "$old")
    room.wait(3 * 3600)
    called(room.bot).clear()
    return room


@pytest.mark.parametrize("line", [
    LI, SHUN, "魚，避諱字表可以改為 U+2944E 嗎？", "魚，避諱字表の字形を修正してもらえますか？", "魚，避諱字表的碼位有誤，請修改",
    "鱼，再一次，撤销避讳字形对应的码位25A5A，25A5A已根据IRG N2787正形", "鱼，避讳字形码位    未编码 改为 U+20C09  𠰉",
])
def test_a_fault_in_the_table_is_the_agents_from_the_first_word(table, line):
    table.member(line, "$fault", sender=ROY)
    assert table.passed == [("$fault", "$keeper")] and called(table.bot) == []
    table.take("$fault")
    table.agent("@Roysama老师，查清了", "$checked", "$fault", after=300)
    table.wait(7200)
    assert called(table.bot) == [] and len(table.said) == 1 and table.said[0] in fish_bot.RELAY_LINES.values()


def test_each_request_is_acknowledged_at_once(table):
    """The line for 「順」 was left out because the same member had heard it for 「昭」 a few minutes before."""
    for event_id, line in (("$zhao", "鱼，避讳字形码位    未编码 改为 U+20C09  𠰉"), ("$shun", SHUN)):
        table.member(line, event_id, sender=ROY, after=400)
        table.take(event_id)
        assert table.matrix.sent[-1][1]["m.relates_to"]["m.in_reply_to"]["event_id"] == event_id
    assert table.said == [fish_bot.RELAY_LINES["zh-Hans"]] * 2


def test_the_picture_goes_with_it(table):
    table.member(LI, "$fault", sender=ROY)
    table.picture("$scan", after=1, sender=ROY)
    assert table.passed == [("$fault", "$keeper"), ("$scan", "$keeper")]
    table.take("$fault")
    table.agent("@Roysama老师，查清了", "$checked", "$fault", after=300)
    table.wait(7200)
    assert called(table.bot) == [] and len(table.said) == 1


def test_a_picture_much_later_is_no_part_of_it(table):
    table.member(LI, "$fault", sender=ROY)
    table.take("$fault")
    table.picture("$other", after=120, sender="@qq_c:example")
    assert [event for event, _ in table.passed] == ["$fault"]


def test_an_agent_that_needs_longer_keeps_the_table(table):
    """「順」: passed on at 19:02, answered and changed by her at 19:12, answered by the agent at 19:17."""
    table.member(SHUN, "$shun", sender=ROY)
    table.take("$shun")
    table.wait(650)
    assert called(table.bot) == [] and table.said[-1] == fish_bot.WAIT_LINES["zh-Hans"]
    assert table.matrix.sent[-1][1][fish_bot.RELAY_KEY] is True
    table.agent("@Roysama老师，收到，正在对U+2944E", "$later", "$shun", after=290)
    table.wait(7200)
    assert called(table.bot) == [] and len(table.said) == 2
    assert table.store.outcome("$shun")[0] == "relayed"


@pytest.mark.parametrize("line", [SHUN, "魚，避諱字表的碼位有誤，請修改", "鱼，避讳字表的码位不对，改为 U+2944E"])
def test_nobody_is_left_without_an_answer(table, line):
    table.member(line, "$shun", sender=ROY)
    table.take("$shun")
    table.wait(650)
    assert called(table.bot) == []
    # Her own line comes back from the server with the mark of the agents' posts.
    table.agent(table.said[-1], "$echo", "$shun", after=2)
    assert table.store.outcome("$shun")[0] == "handed-waiting"
    table.wait(fish_bot.TABLE_HOLD + 60)
    assert called(table.bot) == ["called"] and sum(said in fish_bot.WAIT_LINES.values() for said in table.said) == 1


def test_without_a_receipt_she_answers_at_once(table):
    table.member(LI, "$fault", sender=ROY)
    table.wait(60)
    assert called(table.bot) == ["called"]
    assert not {fish_bot.RELAY_LINES["zh-Hans"], fish_bot.WAIT_LINES["zh-Hans"]} & set(table.said)


def test_at_night_she_answers_at_once(table):
    table.now += 10 * 3_600_000 + 3_300_000  # 23:55
    table.member(LI, "$fault", sender=ROY)
    assert table.passed == [] and called(table.bot) == ["called"]


def test_late_in_the_evening_the_long_wait_is_left_out(table):
    table.now += 10 * 3_600_000 + 600_000  # 23:10
    table.member(SHUN, "$shun", sender=ROY)
    table.take("$shun")
    table.wait(650)
    assert called(table.bot) == ["called"] and fish_bot.WAIT_LINES["zh-Hans"] not in table.said


def test_the_long_wait_outlives_a_restart(table, tmp_path):
    table.member(SHUN, "$shun", sender=ROY)
    table.take("$shun")
    table.wait(650)
    table.bot._handed.clear()
    table.now += 1_500_000
    table.bot._restore_handed({ROOM})
    (handed,) = table.bot._handed.values()
    assert handed.waited and handed.taken and handed.post == "$keeper" and 1100 < handed.due - fish_bot.time.monotonic() < 1300


def test_a_long_stop_during_the_long_wait_loses_nothing(table):
    table.member(SHUN, "$shun", sender=ROY)
    table.take("$shun")
    table.wait(650)
    table.bot._handed.clear()
    table.now += 3 * 3_600_000
    table.bot._restore_handed({ROOM})
    table.wait(5)
    assert called(table.bot) == ["called"]


@pytest.mark.parametrize("line", [
    "魚，避諱字表裏「玄」缺哪一筆？", "鱼，避讳字表有多少条", "魚，避諱是什麼意思", "鱼，U+2944E 改为 U+20C09", "鱼，避讳字表真好看", "魚，避諱字表是怎麼改的",
    "魚，避諱字表不用修改，謝謝", "魚，避諱字表の修正ありがとう", "魚，避諱字表は修正しないでください",
])
def test_questions_and_other_things_stay_hers(table, line):
    table.member(line, "$hers", sender=ROY)
    assert table.passed == [] and called(table.bot) == ["called"]


def test_a_wish_for_an_issue_is_hers_at_once(table):
    """The complaint waited ten minutes for an agent that was not meant."""
    table.member(LI, "$fault", sender=ROY)
    table.take("$fault")
    table.agent("@Roysama老师，收到，「曆」这条也在查", "$looking", "$fault", after=100)
    table.member(COMPLAINT, "$complaint", sender=ROY, after=200)
    assert [event for event, _ in table.passed] == ["$fault"] and called(table.bot) == ["called"]


def home(line, title, chosen="mkpoli/glyph-atlas", allowed=REPOS, **more):
    return fish_bot.issue_home(chosen, "mkpoli/glyph-atlas", allowed, line=line, title=title, **more)


@pytest.mark.parametrize("line, title", [
    (COMPLAINT, "Fix duplicate and conflicting replies from bot sub-agents"),
    ("同样的问题再次出现 A1=避讳字形改了 https://han.mkpo.li/taboo?q=順", "Stop the bot and its agents from both answering"),
    ("魚說好開 issue 又沒開", "Fix fish-bot promising to file issues without registering them"),
    ("x", "大肥魚 answers twice about the taboo table"),
])
@pytest.mark.parametrize("chosen", ["mkpoli/glyph-atlas", "mkpoli/han-input", "mkpoli/fish-bot"])
def test_her_own_faults_go_to_her_own_repository(line, title, chosen):
    assert home(line, title, chosen) == "mkpoli/fish-bot"


def test_other_bots_and_sites_keep_theirs():
    assert home("x", "Fix Telegram bot dropping messages", "mkpoli/matrix-relay-hub", (*REPOS, "mkpoli/matrix-relay-hub")) == "mkpoli/matrix-relay-hub"
    assert home("x", "Fix IDS bot failing to compose") == "mkpoli/glyph-atlas"
    assert home("x", "Fix the IDS-bot cards") == "mkpoli/glyph-atlas"
    assert home("x", "Fix QQ @-mentions of the bot being dropped by the bridge") == "mkpoli/glyph-atlas"
    assert home("避讳字表", "Correct the taboo form of 曆") == "mkpoli/han-input"
    assert home("x", "Fix fish-bot promising", allowed=REPOS[:-1]) == "mkpoli/glyph-atlas"


def test_the_reply_names_no_repository_before_the_issue_has_one():
    said = "确实有重复冲突，已经记下开 issue 跟踪，开在 mkpoli/glyph-atlas。🐳"
    assert fish_bot._ISSUE_PLACE_RE.sub("", said) == "确实有重复冲突，已经记下开 issue 跟踪。🐳"
    link = "看 https://github.com/mkpoli/glyph-atlas/issues/1"
    assert fish_bot._ISSUE_PLACE_RE.sub("", link) == link


WISH = "大肥鱼，麻烦把收录的白文转成PDF档和xlsx档传送给我"
REFUSED = "渚老师，本鲸在聊天里没法自己生成和传文件，PDF 和 xlsx 都做不出来～ 要单独把白文这批排成 PDF 和 xlsx，本鲸这边做不到，已经记下，交给负责的伙伴来做。"


def test_a_wish_for_a_file_is_not_called_impossible(tmp_path):
    lookup = checked_lookup(tmp_path)
    assert any("PDF, xlsx, csv and txt" in fault for fault in faults(lookup, REFUSED, request=WISH, issue=True))
    assert any("PDF, xlsx" in fault for fault in faults(lookup, "抱歉，無法提供檔案。", request=WISH, issue=True))
    for line in ("PDF沒有問題，會傳給你。", "渚老师，记下了，已经转给负责的伙伴，做好的 PDF 和 xlsx 会发到这里～ 🐳", "渚老師，記下了，檔案做好會傳到這裡 🐳"):
        assert not any("PDF, xlsx" in fault for fault in faults(lookup, line, request=WISH, issue=True)), line
    assert not any("PDF, xlsx" in fault for fault in faults(lookup, "這份 PDF 打不開，讀不了", request="看看這個 PDF 寫了什麼", issue=True))


def test_a_joke_about_her_is_not_passed_on(table):
    """19:46: a joke right after a post of the agent was passed on as if it went on with it."""
    table.member(LI, "$fault", sender=ROY)
    table.take("$fault")
    table.agent("@Roysama老师，查清了", "$checked", "$fault", after=100)
    table.member("大笨鱼在给自己的错误记录刷分，证明自己最会造错误了", "$joke", sender=ROY, after=60)
    assert [event for event, _ in table.passed] == ["$fault"]


@pytest.mark.parametrize("line, joke", [
    ("大笨鱼在给自己的错误记录刷分，证明自己最会造错误了", True), ("魚又在胡說了", True), ("大肥鱼真可爱", True),
    ("魚 根據我剛發的更正錯字", False), ("大肥鱼，再看看《如西記》的地名", False), ("鱼在吗", False), ("魚又寫錯了，請改成 R+209F", False),
    ("大肥魚把這兩條改成缺筆", False), ("鱼是缺笔的那一条", False), ("這條魚字旁的字是哪裡來的？", False),
])
def test_what_is_a_joke_about_her(line, joke):
    assert fish_bot.jokes_about_her(line) is joke
