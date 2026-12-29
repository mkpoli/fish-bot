"""The night of 28 December: asked to fill the taboo table, the bot took six periods as jobs of its own. The agent that
keeps the table enters them from the books, and every change of an entry names a work and the place in it."""

import pytest

import fish_bot
from test_fish_bot import ROOM
from test_han_input import han  # noqa: F401
from test_one_issue import HAN, night, wish  # noqa: F401
from test_request_jobs import Room, failing, listed, said

QIN = {"char": "政", "tabooForm": "端", "dynasty": "qin", "ruler": "秦始皇嬴政", "kind": "substitution", "citation": "張惟驤《歷代諱字譜》卷下葉3上"}
LIST = "https://github.com/mkpoli/han-input/issues/598"


def new(han, **more):  # noqa: F811
    han.pages_read = ["秦始皇嬴政，諱政，改正月為端月。清聖祖玄燁，諱政"]
    return han.run("edit_han_taboo", {"id": "taboo-new", "new": True, "patch": {**QIN, **more}})


@pytest.mark.parametrize("period", ["qin", "han", "western-han", "jin", "vietnam-ho", "yuan", "xixia", "秦"])
def test_rows_of_the_missing_periods_are_left_to_the_list(han, period):  # noqa: F811
    assert "han-input#598" in new(han, dynasty=period)["error"]
    assert han.posted == [] and han.left_to_list == "mkpoli/han-input#598"


def test_a_row_of_another_period_is_still_entered(han):  # noqa: F811
    assert new(han, dynasty="qing", ruler="清聖祖玄燁（康熙）")["ok"] is True and han.left_to_list == ""


def test_a_row_is_not_moved_into_a_missing_period(han):  # noqa: F811
    for period in ("yuan", "jin"):
        assert "han-input#598" in han.run("edit_han_taboo", {"id": "qing-xuan-old", "rev": 0, "patch": {"dynasty": period}})["error"]


@pytest.mark.parametrize("citation, taken", [
    ("張惟驤《歷代諱字譜》（自序1928）卷上葉24下", True), ("王建《史諱辭典》（2011）p. 173", True), ("笹原宏之《日本的漢字》第36頁", True),
    ("唐玄度《新加九經字樣》水部（早大本 22a）", True), ("《大宋重修廣韻》卷一，書影第116幅", True), ("Chen Yuan, Shihui juli, p. 12", True),
    ("陳垣，史諱舉例，第12頁", True), ("笹原宏之『日本の漢字』36ページ", True), ("《史諱舉例》12쪽", True), ("Trần Viên, Sử húy cử lệ, tr. 12", True),
    ("Chen Yuan, Shihui juli, page 12", True), ("IRG N3010R p. 3", True), ("Chen Yuan, p. 12", False), ("陳垣，第12頁", False), ("教育部《異體字字典》A01847-008（2024）", True), ("《大越史記全書・本紀卷之五》建中八年（1232）夏六月", True),
    ("《韓國民族文化大百科事典》「避諱（피휘）」條（E0060499）", True), ("洪邁《容齋三筆》卷十一〈帝王諱名〉", True), ("唐玄度《新加九經字樣》水部", True),
    ("IRG N3010R #5（2026）", True), ("《大南實錄》明命三年正月", True),
    ("維基百科〈避諱〉", False), ("《歷代諱字譜》", False), ("張惟驤《歷代諱字譜》（自序1928）", False), ("《越南歷代避諱之研究及字例》（1997）", False), ("第12頁", False), ("IRG N3010R", False), ("L2/26-001", False), ("《史諱舉例》編號待查", False), ("《史諱舉例》§", False),
    ("《史諱舉例》全部", False), ("《史諱舉例・增訂本》", False), ("《避諱字表》2026年12月", False), ("《集韻・上聲・蕩韻》", True), ("《史諱舉例》卷之一", True),
    ("『日本の漢字』第3章", True), ("『한국의 피휘』제3절", True), ("《大南實錄》mục 12", True), ("《朝鮮王朝實錄》태조 1년 7월 17일", True),
    ("《大南實錄》ngày 1 tháng 2 năm 1830", True), ("據群友所說", False),
])
def test_an_entry_names_the_work_and_the_place(han, citation, taken):  # noqa: F811
    answer = new(han, dynasty="qing", ruler="清聖祖玄燁（康熙）", citation=citation)
    assert (answer.get("ok") is True) is taken and ("error" not in answer or "work and the exact place" in answer["error"] and "han-input#540" in answer["error"])


@pytest.mark.parametrize("second", [failing("沒有這個朝代"), (["別的書"], failing("沒有這個朝代")[1]), (["別的書"], said())])
def test_a_job_for_such_a_row_ends_with_the_link(tmp_path, monkeypatch, second):
    room = Room(tmp_path, monkeypatch, ([], listed("避諱條目甲", "避諱條目乙")), failing("沒有這個朝代"), second)
    turn = room.model.act

    def refused(*args, lookup=None, room_facts=None, **kwargs):
        if "this_job" in (room_facts or {}):
            lookup.left_to_list = fish_bot.HAN_TABOO_LIST
        return turn(*args, lookup=lookup, room_facts=room_facts, **kwargs)

    monkeypatch.setattr(room.model, "act", refused)
    room.call("沒有就加🐟")
    room.go_on(3)
    assert LIST in room.said[-1] and not room.model.prepared and room.states() == ["failed", "failed"]


@pytest.mark.parametrize("place", [fish_bot.HAN_TABOO_LIST, fish_bot.HAN_TABOO_RECHECK])
def test_what_was_refused_goes_on_its_own_issue(night, place):  # noqa: F811
    night.line("秦朝的例子也加上", "$qin")
    night.bot.lookup.left_to_list, night.bot._turn_for = place, "$qin"
    night.desk("$qin", wish("Add a Qin example to the taboo table"))
    assert night.places == [place] and night.bot.github.created == []
    call = night.bot.gemini.calls[-1] if hasattr(night.bot.gemini, "calls") else None
    assert call is None or place in str(call)


def test_a_refusal_of_another_message_sends_nothing_there(night):  # noqa: F811
    night.line("琴譜沒有聲音", "$qin")
    night.bot.lookup.left_to_list, night.bot._turn_for = fish_bot.HAN_TABOO_RECHECK, "$other"
    night.desk("$qin", wish("Fix silent qin scores"))
    assert fish_bot.HAN_TABOO_RECHECK not in night.places


def test_a_correction_that_was_made_after_all_leaves_nothing_over(han):  # noqa: F811
    assert "error" in new(han, dynasty="qing", citation="陳垣《史諱舉例》") and han.left_to_list == fish_bot.HAN_TABOO_RECHECK
    assert new(han, dynasty="qing", citation="陳垣《史諱舉例》第12頁")["ok"] is True and han.left_to_list == ""


def test_the_desk_works_without_the_tools(night):  # noqa: F811
    night.line("琴譜沒有聲音", "$qin")
    night.bot.lookup, night.bot._turn_for = None, "$qin"
    night.desk("$qin", wish("Fix silent qin scores"))
    assert len(night.bot.github.created) + len(night.asked) == 1


def test_jobs_for_missing_periods_end_without_a_try(tmp_path, monkeypatch):
    """28 December, 09:00: the page offers no 秦 to choose, so no tool was called and the rule was never reached."""
    names = ("秦朝避諱條目", "西漢避諱條目", "三國避諱條目", "兩晉避諱條目", "十六國避諱條目", "北朝避諱條目")
    room = Room(tmp_path, monkeypatch, ([], said("好", jobs=tuple(fish_bot.Job(name, f"避諱字表補{name[:-4]}條目，「正」改作「端」") for name in names))))
    room.call("沒有就加🐟")
    room.go_on(7)
    assert room.states() == ["failed"] * 6 
    assert room.said[-1] == f"{'、'.join(names)}：夥伴正照書逐條補，進度看 {LIST} 🐳"


@pytest.mark.parametrize("name, left", [
    ("清朝避諱條目", False), ("漢字避諱條目", False), ("明代避諱條目", False), ("東漢避諱條目更正", False), ("元朝避諱條目", True),
    ("胡朝避諱條目", True), ("兩周春秋戰國避諱條目", True), ("維基〈避諱〉條的具體例子", False), ("朝鮮避諱條目", False), ("晉避諱條目", True)])
def test_which_jobs_are_left(name, left):
    assert fish_bot.left_to_partner(name, "避諱字表補條目") is left and not fish_bot.left_to_partner("西漢帛書", "加進路線圖")


@pytest.mark.parametrize("name, task", [
    ("東漢避諱條目", "更正避諱字表補錄條目的頁碼"), ("秦朝避諱資料", "搜尋相關書影並加入路線圖"), ("清代漢籍避諱條目", "避諱字表補清代條目")])
def test_other_work_on_such_a_period_is_tried(name, task):
    assert not fish_bot.left_to_partner(name, task)


def test_other_jobs_of_the_list_are_reported_as_before(tmp_path, monkeypatch):
    room = Room(tmp_path, monkeypatch, ([], said("好", jobs=(fish_bot.Job("秦朝避諱條目", "避諱字表補秦朝條目"), fish_bot.Job("別的事", "找書")))), *[failing("找不到這本書")] * 3)
    room.call("沒有就加🐟")
    room.go_on(6)
    report = room.said[-1].splitlines()
    assert any("別的事" in line and "找不到這本書" in line for line in report) and report[-1].startswith("秦朝避諱條目") and LIST in report[-1]
