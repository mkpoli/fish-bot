"""30 December 2026 to 1 January 2027: under one question stood her own answer, the word of the agent, and sometimes both twice."""

import pytest

import fish_bot
from test_fish_bot import ROOM, USER, sent_texts
from test_job_progress import MEMBER, MINUTE, room  # noqa: F401

QUEUED = "《汉语方言大词典》全书PDF及后续补传的48份均已收妥登记在han-input#820排队中，目前尚未开始录入"


def asked(room, ref, *, line="鱼，怎么样了", said=""):
    """A question that is passed on, and what she said to it in the turn."""
    room.board(at=room.now)
    room.ask(line, about="x", ref=ref)
    event_id = f"$ask{room.count}"
    if said:
        room.store.add_event(f"$said{room.count}", ROOM, USER, room.now, said, "m.text", backfilled=False, reply_to=event_id)
    return event_id


def heard(room, event_id, line, state="waiting"):
    room.progress.hear(ROOM, room.event("answered", event_id=event_id, line=line, at=room.now, job_state=state))


def test_two_questions_about_one_job_get_its_line_once(room):
    first, second = asked(room, "mkpoli/han-input#820"), asked(room, "mkpoli/han-input#820")
    heard(room, first, QUEUED)
    heard(room, second, QUEUED)
    room.bot.tell_progress()
    room.bot.tell_progress()
    assert len(sent_texts(room.matrix)) == 1


def test_a_line_that_was_posted_before_is_not_posted_again(room):
    first = asked(room, "mkpoli/han-input#820")
    heard(room, first, QUEUED)
    room.bot.tell_progress()
    room.store.add_event("$posted", ROOM, USER, room.now, sent_texts(room.matrix)[0], "m.text", backfilled=False, reply_to=first)
    room.now += MINUTE
    second = asked(room, "mkpoli/han-input#820")
    heard(room, second, QUEUED)
    room.bot.tell_progress()
    assert len(sent_texts(room.matrix)) == 1


def test_she_has_said_it_already(room):
    event_id = asked(room, "mkpoli/ids-input#1410", said="USourceData-18.0.0.txt 的勘误清册记在 ids-input #1410，只会在本地汇总、不外寄，整档稽核和 PR 尚未启动、还在等排程开跑。🐳")
    heard(room, event_id, "已确认只会在本地汇整USourceData-18.0.0.txt的勘误清册供审核（不会外寄给Ken）；目前尚未开跑整档稽核或建立PR，正等待排程启动。")
    room.bot.tell_progress()
    assert sent_texts(room.matrix) == [] and room.store.progress_ask(event_id)["said"] == "answered"


def test_an_answer_that_says_otherwise_is_marked_as_the_one_that_holds(room):
    event_id = asked(room, "mkpoli/unencoded-db#706", said="它还开着，目前没有对应的 PR，也没有拒绝按钮。刚才本鲸问了负责的伙伴，对方还没回复。🐳")
    heard(room, event_id, "单条拒绝与恢复功能已通过 PR #707 合并上线；勾选批量审核仍在排队中。", "running")
    room.bot.tell_progress()
    (text,) = sent_texts(room.matrix)
    assert text.startswith("负责的伙伴回话了，以这条为准：") and "#707" in text and "（unencoded-db #706）" in text


def test_two_records_of_one_matter_are_told_apart(room):
    first, second = asked(room, "mkpoli/ids-input#1410"), asked(room, "mkpoli/han-input#800")
    heard(room, first, "目前尚未开跑整档稽核，正等待排程启动。")
    heard(room, second, "第一轮自动校对结果已生成，正排队待导出为Excel。")
    room.bot.tell_progress()
    one, two = sent_texts(room.matrix)
    assert "ids-input #1410" in one and "han-input #800" in two


def test_every_language_has_the_line():
    assert all("{line}" in lines["later"] and "{at}" in lines["later"] for lines in fish_bot.PROGRESS_LINES.values())


@pytest.mark.parametrize("said, line, told", [
    ("Implementation is pending.", "Implementation is complete; deployment is pending.", True),
    ("Waiting for review: 10 of 20 checks.", "Waiting for review: 20 of 20 checks.", True),
    ("還在等排程。", "已取消，不再等排程。", True),
    ("まだ作業の開始を待っています。", "作業は順番待ちです。", False),
    ("아직 작업 시작을 기다리고 있어요.", "작업은 대기 중입니다.", False),
    ("Công việc vẫn đang chờ bắt đầu.", "Vẫn đang chờ đến lượt.", False),
])
def test_only_a_wait_that_still_lasts_is_no_news(room, said, line, told):
    heard(room, asked(room, "a/b#12", said=said), line)
    room.bot.tell_progress()
    assert bool(sent_texts(room.matrix)) is told


def test_an_unrelated_post_with_the_same_word_silences_nothing(room):
    room.store.add_event("$old", ROOM, USER, room.now - MINUTE, "The download is not ready.", "m.text", backfilled=False)
    heard(room, asked(room, "a/b#12"), "ready")
    room.bot.tell_progress()
    assert len(sent_texts(room.matrix)) == 1


def test_another_member_gets_the_line_too(room):
    heard(room, asked(room, "a/b#12"), QUEUED)
    other = asked(room, "a/b#12")
    room.store.db.execute("UPDATE events SET sender='@other:example' WHERE event_id=?", (other,))
    heard(room, other, QUEUED)
    room.bot.tell_progress()
    assert len(sent_texts(room.matrix)) == 2


def test_the_number_of_another_repository_is_not_this_issue(room):
    heard(room, asked(room, "a/b#12"), "Completed dependency other/repo#12.")
    room.bot.tell_progress()
    assert "b #12" in sent_texts(room.matrix)[0]
