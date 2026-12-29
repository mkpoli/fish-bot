"""The night of 28 December: a member said twice 「不要新開，就在一個項目裡做」 and three issues were opened all the same. A
further wish goes on the issue that is there, and doubles are handed over once."""

import dataclasses

import pytest

import fish_bot
from test_fish_bot import ROOM, act, decision, sent_texts
from test_issue_comment import Notes

HAN = "mkpoli/han-input"
KEPT = f"{HAN}#598"
MISURA, ALLEN = "@telegram_b:example", "@qq_9:example"
TITLES = {
    597: "Add Hồ dynasty (胡朝) taboo entries to the taboo table",
    598: "Add taboo entries for the periods before Jin (秦, 漢, 三國) to the taboo table",
    599: "Add pre-Qin (兩周、春秋、戰國) entries to the 避諱表",
    600: "Add Yuan dynasty entries to the taboo character table",
    601: "Add Yuan and Western Xia entries to the taboo table",
}


class Night(Notes):
    def __init__(self, tmp_path, monkeypatch):
        super().__init__(tmp_path, monkeypatch)
        self.bot.github.others = {HAN: []}
        # The computer that writes on other repositories is on.
        self.answers = [{} for _ in range(20)]

    def line(self, body, event_id, reply_to="", sender=MISURA):
        self.now += 20_000
        self.store.add_event(event_id, ROOM, sender, self.now, body, "m.text", backfilled=False, reply_to=reply_to)

    def opened(self, number, event_id, title=""):
        """She opened an issue for a line and posted its link."""
        self.now += 5_000
        url = f"https://github.com/{HAN}/issues/{number}"
        self.store.add_issue(HAN, number, title or TITLES[number], url, ROOM, event_id)
        self.store.add_event(f"$link{number}", ROOM, "@bigfatfish:example", self.now, f"#{number}: {url}", "m.text", backfilled=False)
        self.bot.github.others[HAN].insert(0, (number, title or TITLES[number]))

    def desk(self, event_id, found, *, mode="auto", quiet=False):
        self.bot.gemini.decision = found
        body = self.store.db.execute("SELECT body FROM events WHERE event_id=?", (event_id,)).fetchone()["body"]
        self.bot._answer(ROOM, event_id, fish_bot.Call(mode, body, MISURA), quiet=quiet)

    @property
    def places(self):
        return [asked["repo"] for asked in self.asked]


@pytest.fixture
def night(tmp_path, monkeypatch):
    night = Night(tmp_path, monkeypatch)
    night.line("胡朝避諱怎麼沒有", "$hu")
    night.opened(597, "$hu")
    night.line("晉朝之前的避諱怎麼沒有", "$jin")
    night.opened(598, "$jin")
    night.line("兩周春秋戰國呢", "$zhou")
    night.opened(599, "$zhou")
    return night


def wish(title, body="Members asked for it.", **more):
    return dataclasses.replace(decision(title=title, body=body), repo=HAN, **more)


def settle(night, event_id, *say):
    return night.bot._settle_question(ROOM, event_id, "", MISURA, act(*(say or ("收到，併到一起記吧 🐳",))))


def test_the_night_of_28_december(night):
    night.line("和598合併", "$merge", "$link599")
    assert settle(night, "$merge")
    (asked,) = night.asked
    assert asked["repo"] == KEPT and "#599" in asked["body"] and "#597" not in asked["body"]
    assert sent_texts(night.matrix)[-1].startswith("寫上去了：\n#598: ")
    night.line("就不能在一個項目裡做麼", "$one")
    assert settle(night, "$one") and len(night.asked) == 1
    # What follows goes there too, whatever the desk makes of it.
    for number, (line, title) in enumerate((("元朝怎麼也沒", TITLES[600]), ("西夏", TITLES[601]))):
        night.line(line, f"$more{number}", "$link599")
        night.desk(f"$more{number}", wish(title))
    assert night.places == [KEPT] * 3 and "Yuan dynasty" in night.asked[1]["body"] and "Western Xia" in night.asked[2]["body"]
    assert night.bot.github.created == []


def test_the_doubles_are_handed_over_once(night):
    night.line("元朝怎麼也沒", "$yuan")
    night.opened(600, "$yuan")
    night.line("跟你說了不要新開 就在一個項目裡做", "$told", "$link600")
    assert settle(night, "$told")
    (asked,) = night.asked
    assert "#600" in asked["body"] and "Misura" not in asked["body"]
    said = len(sent_texts(night.matrix))
    night.line("不要新開", "$again")
    assert settle(night, "$again") and len(night.asked) == 1 and len(sent_texts(night.matrix)) == said


def test_without_a_number_the_oldest_on_the_subject_is_kept(night):
    night.line("不要新開，就在一個項目裡做", "$told", "$link599")
    assert night.bot._one_issue(ROOM, "$told") == (f"{HAN}#597", ["#598", "#599"])


def test_a_reply_waiting_for_its_issue_gets_the_link(night):
    night.line("和598合併", "$merge", "$link599")
    settle(night, "$merge")
    night.line("就不能在一個項目裡做麼", "$one")
    night.bot._awaiting[ROOM] = "$one"
    assert settle(night, "$one")
    assert sent_texts(night.matrix)[-1].endswith(f"#598: https://github.com/{HAN}/issues/598 🐳")
    assert not any("還沒開成" in said for said in sent_texts(night.matrix))


def test_the_desk_sees_the_open_issues_of_the_other_repository(night):
    night.bot.github.others[HAN].append((526, "Phases"))
    night.line("元朝怎麼也沒", "$yuan")
    night.desk("$yuan", dataclasses.replace(decision(open=False, reply=""), extends=f"{HAN}#598", comment="Yuan is missing too."))
    call = night.bot.gemini.calls[-1][4]
    assert (f"{HAN}#598", TITLES[598]) in call.elsewhere and (f"{HAN}#526", "Phases") in call.elsewhere and call.one_issue == ""
    assert night.places == [KEPT] and "Yuan is missing too." in night.asked[0]["body"]
    shown = fish_bot.format_context("中文", "", [], {}, call, [])
    assert KEPT in shown


@pytest.mark.parametrize("place", ["mkpoli/han-input#12", "stranger/repo#1", "598"])
def test_an_issue_that_was_not_offered_is_not_written_on(night, place):
    night.line("元朝怎麼也沒", "$yuan")
    night.desk("$yuan", dataclasses.replace(decision(open=False, reply="好的"), extends=place, comment="Yuan is missing too."))
    assert night.places == []


def test_the_same_title_goes_on_the_issue_of_the_other_repository(night):
    night.line("兩周呢", "$zhou2", sender=ALLEN)
    night.desk("$zhou2", wish("Add pre-Qin (兩周、春秋、戰國) entries to 避諱表"), quiet=True, mode="noticed")
    assert night.places == [f"{HAN}#599"]


def test_another_subject_gets_its_own_issue(night):
    night.line("和598合併", "$merge", "$link599")
    settle(night, "$merge")
    night.line("樂譜頁的琴譜播放沒有聲音", "$sound")
    night.desk("$sound", wish("Fix silent playback of qin scores", separate=True))
    assert night.places == [KEPT, HAN]


def test_the_wish_of_one_member_binds_nobody_else(night):
    night.line("和598合併", "$merge", "$link599")
    night.line("樂譜頁的琴譜播放沒有聲音", "$sound", sender=ALLEN)
    night.desk("$sound", wish("Fix silent playback of qin scores"))
    assert night.places == [HAN]


def test_a_closed_issue_is_not_written_on(night):
    night.line("和598合併", "$merge", "$link599")
    night.now += 600_000
    night.bot.github.others[HAN] = [(599, TITLES[599]), (610, "Other")]
    assert not night.bot._keeps_together(ROOM, "$merge") and night.asked == []


def test_a_double_that_is_closed_already_is_not_listed(night):
    night.now += 600_000
    night.bot.github.others[HAN] = [(598, TITLES[598]), (610, "Other")]
    night.line("和598合併", "$merge", "$link599")
    assert settle(night, "$merge") and night.asked == []


def test_after_the_talk_the_wish_is_over(night):
    night.line("和598合併", "$merge", "$link599")
    night.now += 4 * 3_600_000
    night.line("元朝怎麼也沒", "$yuan")
    assert night.bot._one_issue(ROOM, "$yuan") == ("", [])


def test_an_issue_she_was_told_to_open_after_a_question_goes_there_too(night):
    night.line("和598合併", "$merge", "$link599")
    night.line("好", "$yes")
    night.bot._file_pending(ROOM, "$yes", fish_bot.IssueQuestion(wish(TITLES[600]), "$yes", night.now, MISURA))
    assert night.places == [KEPT]


@pytest.mark.parametrize("line", ["不要新開 就在一個項目裡做", "就不能在一個項目裡做麼", "跟你说了不要新开", "別再開新的了", "都放在同一個issue裡", "为什么开这么多issue",
                                  "Please keep it in one issue", "don't open a new issue", "#599和#598合併", "把這幾個issue合併", "不要再開issue了", "不用另開了"])
def test_the_wish_in_other_words(line):
    assert fish_bot.wants_one_issue(line)


@pytest.mark.parametrize("line", ["元朝怎麼也沒", "這兩個字合併成一個字", "要不要新開一個？", "不要新開一個頁面", "開個issue吧", "在一個字裡", "一起做", "新開了一家店", "不要開新會", "不要新開一個話題", "不要再建新分頁", "不要再建新表", "不用重新開伺服器", "不要再開玩笑了", "今天在一個項目裡看到", "在一個項目裡看到一個錯字", "新開一個issue吧", "不要放在同一個issue裡", "Don't keep it in one issue", "同じissueにまとめないで", "不要合併#598和#599", "不要再開新頁面", "「不要新開」是什麼意思"])
def test_other_lines_are_no_such_wish(line):
    assert not fish_bot.wants_one_issue(line)


@pytest.mark.parametrize("line, only", [("跟你說了不要新開 就在一個項目裡做", True), ("和598合併", True), ("大肥魚，不要新開", True), ("西夏也沒有，不要新開", False), ("不要新開，把元朝加進去", False), ("不要新開，元朝", False), ("「元朝」不要新開", False), ("把元朝也併到598", False), ("西夏也併到598", False), ("不要新開把西夏也加進去", False), ("西夏", False), ("不要新開，放這個 https://han.mkpo.li/taboo?q=玄", False), ("和 https://github.com/mkpoli/han-input/issues/598 合併", True), ("Please keep it in one issue", True)])
def test_whether_the_line_says_more(line, only):
    assert fish_bot.only_wants_one_issue(line, about_issue=True) is only


def test_a_line_with_both_adds_the_wish_and_the_doubles_together(night):
    night.line("西夏也沒有，不要新開，放到598", "$xia", "$link599")
    assert not night.bot._keeps_together(ROOM, "$xia")
    night.desk("$xia", wish(TITLES[601]))
    (asked,) = night.asked
    assert asked["repo"] == KEPT and "Western Xia" in asked["body"] and "#599" in asked["body"]


def test_the_answer_of_the_desk_is_read(night):
    raw = ('{"open": false, "confidence": 0.9, "title": "", "body": "", "labels": [], "reply": "", "reason": "", "duplicate_of": null, '
           f'"comment": "More.", "extends": "{KEPT}", "separate": false}}')
    found = fish_bot.parse_decision(raw, [])
    assert (found.extends, found.comment, found.separate) == (KEPT, "More.", False)


def test_words_that_are_no_number_of_an_issue(night):
    night.opened(12, "$hu", "Something")
    for number, line in enumerate(("第12頁這兩個字合併一下", "12個字合併")):
        night.line(line, f"$n{number}")
        assert night.bot._one_issue(ROOM, f"$n{number}") == ("", [])
    night.line(f"和 https://github.com/{HAN}/issues/598#issuecomment-12 合併", "$link")
    assert night.bot._one_issue(ROOM, "$link")[0] == KEPT


def test_the_number_of_another_repository_is_not_taken(night):
    night.store.add_issue("mkpoli/glyph-atlas", 598, "Other", "https://github.com/mkpoli/glyph-atlas/issues/598", ROOM, "$x")
    night.line(f"和 https://github.com/{HAN}/issues/598 合併", "$link")
    assert night.bot._one_issue(ROOM, "$link")[0] == KEPT


def test_an_older_issue_can_be_named(night):
    night.bot.github.others[HAN].append((526, "Phases"))
    night.line("和526合併", "$merge", "$link599")
    assert night.bot._one_issue(ROOM, "$merge") == (f"{HAN}#526", ["#599"])


def test_named_doubles_are_listed_whatever_their_titles(night):
    night.opened(610, "$hu", "Fix incorrect rendering")
    night.opened(611, "$hu", "Improve keyboard navigation")
    night.line("#611和#610合併", "$merge")
    assert night.bot._one_issue(ROOM, "$merge") == (f"{HAN}#610", ["#611"])


def test_an_older_wish_brings_no_double_of_another_subject(night):
    night.line("和598合併", "$merge", "$link599")
    night.line("琴譜沒有聲音", "$qin")
    night.opened(610, "$qin", "Fix silent qin scores")
    night.line("琴譜太快", "$qin2")
    night.opened(611, "$qin2", "Slow down qin playback")
    night.line("和610合併", "$merge2", "$link611")
    assert night.bot._one_issue(ROOM, "$merge2") == (f"{HAN}#610", ["#611"])


def test_an_unsure_wish_is_asked_about_first(night):
    night.line("和598合併", "$merge", "$link599")
    night.line("元朝怎麼沒有", "$unsure")
    night.desk("$unsure", wish(TITLES[600], confidence=0.3, reply="您是說要加元朝的避諱嗎？"))
    assert night.asked == [] and night.store.question(ROOM, MISURA) is not None


def test_a_double_is_no_place_for_a_further_wish(night):
    night.line("西夏也沒有，不要新開，放到598", "$xia", "$link599")
    night.desk("$xia", dataclasses.replace(decision(open=False, reply=""), extends=f"{HAN}#599", comment="Western Xia too."))
    (asked,) = night.asked
    assert asked["repo"] == KEPT and "Western Xia too." in asked["body"] and "#599 came" in asked["body"]


def test_a_note_that_was_asked_for_carries_the_doubles_too(night):
    night.line("把西夏也補充到#598，不要新開", "$xia", "$link599")
    night.desk("$xia", dataclasses.replace(decision(open=False, reply=""), note="Western Xia too."))
    (asked,) = night.asked
    assert asked["repo"] == KEPT and "Western Xia too." in asked["body"] and "#599 came" in asked["body"]


def test_her_own_repository_keeps_the_comment_and_the_doubles(night):
    home = "mkpoli/glyph-atlas"
    for number, title in ((12, "Add 廣韻 crops"), (13, "Add 廣韻 crop boxes")):
        night.store.add_issue(home, number, title, f"https://github.com/{home}/issues/{number}", ROOM, "$hu")
        night.now += 1000
    night.bot.github.issues = [fish_bot.IssueRef(number, title, (), "") for number, title in ((12, "Add 廣韻 crops"), (13, "Add 廣韻 crop boxes"))]
    night.line("還有集韻，不要新開，放到 #12", "$jiyun")
    night.desk("$jiyun", decision(open=False, reply="", duplicate_of=12, comment="Jiyun too."))
    (asked,) = night.asked
    assert asked["repo"] == f"{home}#12" and "Jiyun too." in asked["body"] and "#13" in asked["body"]


def test_a_refused_list_of_doubles_is_not_taken_as_told(night):
    night.answers = [{"state": "refused", "why": "bad"}, {"state": "refused", "why": "bad"}]
    night.line("和598合併", "$merge", "$link599")
    assert settle(night, "$merge") and night.bot._doubles_told() == {}


def test_a_yes_of_somebody_else_keeps_the_wish_of_the_one_who_asked(night):
    night.line("和598合併", "$merge", "$link599")
    night.line("元朝怎麼也沒", "$yuan")
    night.line("好", "$yes", sender=ALLEN)
    night.bot._file_pending(ROOM, "$yes", fish_bot.IssueQuestion(wish(TITLES[600]), "$yuan", night.now, ALLEN))
    assert night.places == [KEPT]


def test_a_yes_opens_no_double_in_the_other_repository(night):
    night.line("春秋呢", "$q", sender=ALLEN)
    night.line("好", "$yes", sender=ALLEN)
    night.bot._file_pending(ROOM, "$yes", fish_bot.IssueQuestion(wish(TITLES[599]), "$q", night.now, ALLEN))
    assert night.places == [f"{HAN}#599"]


def test_the_title_and_the_body_are_kept_when_there_is_a_short_note_too(night):
    night.line("西夏", "$xia")
    night.desk("$xia", wish(TITLES[601], body="All of Western Xia.", extends=KEPT, comment="Short."))
    assert "All of Western Xia." in night.asked[0]["body"] and TITLES[601] in night.asked[0]["body"]


@pytest.mark.parametrize("left, right, same", [
    ("Fix search table sorting", "Add dynasty taboo table", False), ("修正避諱表缺字", "避諱表新增元朝", True), (TITLES[598], TITLES[600], True),
    (TITLES[598], TITLES[599], True), ("Add dictionary entries", TITLES[599], False), ("Rare character search: 排序功能", "IDS workshop 導出功能 bug", False)])
def test_what_two_titles_share(left, right, same):
    assert fish_bot.same_subject(left, right) is same


@pytest.mark.parametrize("extends, comment", [("mkpoli/han-input#12", "More."), (KEPT, "")])
def test_a_place_that_was_not_offered_or_an_empty_note_is_asked_for_again(extends, comment):
    raw = f'{{"open": false, "reply": "", "comment": "{comment}", "extends": "{extends}"}}'
    with pytest.raises(ValueError):
        fish_bot.parse_decision(raw, [], places=[KEPT])


def test_a_list_that_cannot_be_read_is_not_asked_for_again_at_once(monkeypatch):
    github, tried = fish_bot.GitHub("token", "mkpoli/glyph-atlas"), []

    def fail(path):
        tried.append(path)
        raise fish_bot.GitHubError("down")

    monkeypatch.setattr(github, "_get", fail)
    for _ in range(3):
        with pytest.raises(fish_bot.GitHubError):
            github.open_in(HAN)
    assert len(tried) == 1


def test_a_wish_on_another_subject_in_the_same_line_gets_its_issue(night):
    night.line("和598合併，另外修一下樂譜播放沒有聲音", "$both", "$link599")
    night.desk("$both", wish("Fix silent score playback", separate=True))
    comment, issue = night.asked
    assert comment["repo"] == KEPT and "#599" in comment["body"] and "playback" not in comment["body"]
    assert issue["repo"] == HAN and issue["title"] == "Fix silent score playback"
    # Both links are said, each under its own transaction.
    assert len(set(night.matrix.transactions)) == len(night.matrix.transactions)


def test_a_closed_issue_is_not_offered_to_the_desk(night):
    night.line("和598合併", "$merge", "$link599")
    settle(night, "$merge")
    night.now += 600_000
    night.bot.github.others[HAN] = [(599, TITLES[599])]
    night.line("元朝也要", "$yuan")
    night.desk("$yuan", wish(TITLES[600]))
    assert KEPT not in night.places[1:]


def test_a_name_with_its_repository_keeps_it(night):
    night.now += 1000
    night.store.add_issue("mkpoli/ids-input", 598, "Other", "https://github.com/mkpoli/ids-input/issues/598", ROOM, "$x")
    night.line(f"和 {HAN}#598 合併", "$merge")
    assert night.bot._one_issue(ROOM, "$merge")[0] == KEPT


def test_a_newer_wish_on_another_subject_leaves_the_older_name(night):
    night.line("和598合併", "$merge", "$link599")
    night.line("琴譜太快", "$qin")
    night.opened(611, "$qin", "Slow down zither playback")
    night.line("不要新開，就在一個項目裡做", "$told", "$link611")
    assert night.bot._one_issue(ROOM, "$told") == (f"{HAN}#611", [])


def test_a_double_of_her_own_repository_leads_to_the_one_kept(night):
    home = "mkpoli/glyph-atlas"
    refs = ((12, "Add 廣韻 crops"), (13, "Add 廣韻 crop boxes"))
    for number, title in refs:
        night.store.add_issue(home, number, title, f"https://github.com/{home}/issues/{number}", ROOM, "$hu")
        night.now += 1000
    night.bot.github.issues = [fish_bot.IssueRef(number, title, (), "") for number, title in refs]
    night.line("還有集韻，不要新開，放到 #12", "$jiyun")
    night.desk("$jiyun", decision(open=False, reply="", duplicate_of=13, comment="Jiyun too."))
    assert night.places == [f"{home}#12"] and "Jiyun too." in night.asked[0]["body"]


def test_one_closed_a_moment_ago_is_closed(night, monkeypatch):
    night.bot.github.others[HAN] = [(598, TITLES[598])]
    monkeypatch.setattr(night.bot.github, "list_age_ms", lambda repo: 0, raising=False)
    night.now += 20_000
    assert not night.bot._still_open(f"{HAN}#599") and night.bot._still_open(KEPT)


def test_what_was_said_before_the_yes_counts(night):
    night.line("西夏呢", "$xia")
    night.line("不要新開，和598合併", "$told")
    night.line("好", "$yes")
    night.bot._file_pending(ROOM, "$yes", fish_bot.IssueQuestion(wish("Record Western Xia rulers"), "$xia", night.now, MISURA))
    assert night.places == [KEPT]


@pytest.mark.parametrize("line", ["p. 12 的例子也和598合併", "12筆也和598合併", "12 例，和598合併", "這12也和598合併"])
def test_a_count_is_no_older_issue(night, line):
    night.bot.github.others[HAN].append((12, "Phases"))
    night.line(line, "$merge")
    assert night.bot._one_issue(ROOM, "$merge")[0] == KEPT


def test_doubles_that_could_not_be_written_are_named_again(night):
    night.answers = [{"state": "failed", "why": "down"}, {"state": "failed", "why": "down"}]
    night.line("和598合併", "$merge", "$link599")
    settle(night, "$merge")
    assert night.bot._doubles_told() == {}


def test_a_number_belongs_to_the_repository_of_the_answered_issue(night):
    night.now += 1000
    night.store.add_issue("mkpoli/ids-input", 598, "Other", "https://github.com/mkpoli/ids-input/issues/598", ROOM, "$x")
    night.line("和598合併", "$merge", "$link599")
    assert night.bot._one_issue(ROOM, "$merge")[0] == KEPT


def test_a_number_without_end_is_no_issue(night):
    night.line(f"和 {HAN}#{'9' * 5000} 合併 https://github.com/{HAN}/issues/{'9' * 5000}", "$merge")
    night.bot._one_issue(ROOM, "$merge")


def test_a_late_wish_counts_for_its_own_three_hours(night):
    night.now += fish_bot.ISSUE_TALK_MS - 600_000
    night.line("不要新開，和598合併", "$told")
    night.now += 1_800_000
    night.line("元朝也要", "$yuan")
    assert night.bot._one_issue(ROOM, "$yuan")[0] == KEPT
