"""What she says of a record or of a deed needs a write or a look in that turn (lines of 29 December 2026 to 2 January 2027)."""

import types

import pytest

import fish_bot
from test_fish_bot import ROOM, act, decision, sent_texts
from test_known_issue import issue_room


def faults(line, *, request="魚，幫我看看", ran=(), **act_more):
    lookup = types.SimpleNamespace(ran=list(ran), evidence=[], allow_roadmap_submit=False, github_issue_writes=set())
    return " ".join(fish_bot.reply_faults(act(line, **act_more), lookup, request=request))


@pytest.mark.parametrize("line", [
    "搿條本鯨記勒 #805 裡向，交夥伴照該書來分吳漢。",
    "本鯨添到 #815 搿條浪去爻，交負責 han.mkpo.li 個夥伴改。",
    "本鯨添到 #838 許條裏向去爻。",
    "本鯨並到 #766 許條一並交畀夥伴補上去。",
    "您今朝交辦個事體本鯨統統記落爻、交撥 han-input 個夥伴。",
    "交做避諱字表個夥伴去核對補上。",
    "その意見、#764の担当さんに渡しておくね 🐳",
    "#764 に書いておいたよ。",
    "#764에 적어 뒀어요.",
    "Mình đã ghi vào #764 rồi nha.",
    "I've added that to #764.",
    "本鯨在 #742 裡補充了說明。",
])
def test_a_record_that_was_not_made_is_a_fault(line):
    assert "nothing is recorded" in faults(line)
    # With the issue asked for, the desk writes it and the link follows.
    assert "nothing is recorded" not in faults(line, issue=True)


@pytest.mark.parametrize("line", [
    "此事頭回已經記勒 #833 爻。",
    "吏讀記勒 #833。",
    "要勿要本鯨拿搿張表也添到 #775 許條裡向？",
    "本鯨還嘸添到 #775 裡向。",
    "弗曾記到 #775 裡向。",
    "要讀個話交夥伴一頁頁看就好爻。",
    "#764 はまだ書いていないよ。",
    "女真碑文記錄了五種寫法。",
    "只在 #1098 里记着。",
    "その字は担当さんに聞いてね。",
    "#764には書いていないよ。",
    "Mình chưa ghi vào #764.",
    "I read what you added to #764.",
    "担当さんに伝えてください。",
])
def test_a_report_a_question_and_a_denial_are_no_such_claim(line):
    assert "nothing is recorded" not in faults(line)


@pytest.mark.parametrize("line", [
    "上一步是照 Roysama 老師個吩咐改史山，改到一半，正想打個瞌睡爻。",
    "写那首时刚翻完这两部书，字里就带上了。",
    "本鲸刚把这张表核完。",
    "本鯨剛剛修好了這個問題。",
    "本鯨正在改這張表。",
    "I am working on the table now.",
])
def test_a_deed_of_her_own_needs_something_that_ran(line):
    assert "You tell of work" in faults(line)
    assert "You tell of work" in faults(line, ran=["random_draw"])
    assert "You tell of work" not in faults(line, ran=["read_page"])


@pytest.mark.parametrize("line", ["本鲸刚睡醒。", "這本書剛出完第三版。", "您剛改完的那條看到了。", "伙伴刚核完这张表。", "剛吃完飯，飽飽的。", "本鯨剛看完你貼的這段話。", "他改到一半就去吃飯了。"])
def test_a_joke_and_the_work_of_others_are_left_alone(line):
    assert "You tell of work" not in faults(line)


@pytest.mark.parametrize("line", ["那本鲸把表情换过来～", "本鲸这就去 #3615 上改正。", "书山这就去改！"])
def test_work_she_sets_out_to_do_needs_a_record(line):
    assert "nothing is recorded" in faults(line)
    assert "nothing is recorded" not in faults(line, issue=True)


def test_a_claim_about_another_issue_than_the_one_written_to_goes(tmp_path):
    """She said #742 and the comment went to #763."""
    bot, matrix, _, _ = issue_room(tmp_path, desk=decision(open=False, reply=""), act_value=None)
    bot._awaiting[ROOM], bot._outbox[ROOM] = "$l", [{"due": 0, "content": {"msgtype": "m.text", "body": "洞讀실個講法嘸尋著。搿問題本鯨記進 #742，讓夥伴照來源逐條查。"},
                                                    "key": "k", "type": "m.room.message", "task": "chat", "held": True, "answers": "$l"}]
    bot._settle_held(ROOM, "記下了:\n#763: https://github.com/mkpoli/han-input/issues/763#issuecomment-1")
    (said,) = sent_texts(matrix)
    assert "#742" not in said and "#763" in said and "嘸尋著" in said


def test_a_claim_about_the_issue_written_to_stays(tmp_path):
    bot, matrix, _, _ = issue_room(tmp_path, desk=decision(open=False, reply=""), act_value=None)
    bot._awaiting[ROOM], bot._outbox[ROOM] = "$l", [{"due": 0, "content": {"msgtype": "m.text", "body": "搿問題本鯨記進 #763，跟 #742 有關。"},
                                                    "key": "k", "type": "m.room.message", "task": "chat", "held": True, "answers": "$l"}]
    bot._settle_held(ROOM, "#763: https://github.com/mkpoli/han-input/issues/763#issuecomment-1")
    assert "記進 #763" in sent_texts(matrix)[0]


@pytest.mark.parametrize("text, left", [
    ("I added the example from #763 to #742.", ""),
    ("本鯨在 #742 裡補充了說明。", ""),
    ("本鯨記進 #742，正確答案是42。下一題呢？", "正確答案是42。下一題呢？"),
    ("正確答案是42，本鯨記進 #742。下一題呢？", "正確答案是42。下一題呢？"),
    ("本鯨記進 #763。\n詳見 https://github.com/mkpoli/han-input/issues/742 。", "本鯨記進 #763。\n詳見 https://github.com/mkpoli/han-input/issues/742 。"),
])
def test_only_the_wrong_claim_is_cut(text, left):
    assert fish_bot.without_other_issues(text, {"763"}) == left
