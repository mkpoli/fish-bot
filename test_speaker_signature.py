"""Every outbound text message from 大肥魚 carries her trailing speaker signature (mkpoli/fish-bot#172)."""
import dataclasses

import pytest

import fish_bot
from test_fish_bot import FakeGitHub, ROOM, act, decision, event, make_bot, sent_texts


@pytest.mark.parametrize("body, expected", [
    ("这件事要本鲸记下来吗？", "这件事要本鲸记下来吗？ 🐳"),
    ("收到，大肥魚去查一下～ 🐳", "收到，大肥魚去查一下～ 🐳"),
    ("收到，大肥魚去查一下～ 🐳\n", "收到，大肥魚去查一下～ 🐳"),
    ("查到啦 ✨", "查到啦 ✨"),
    ("查到啦 ✨\ufe0f", "查到啦 ✨\ufe0f"),
    ("收到 🐳\ufe0f", "收到 🐳\ufe0f"),
    ("剛才是趴著睡過去了 🐳 您說的兩處我都看了。", "剛才是趴著睡過去了 🐳 您說的兩處我都看了。 🐳"),
    ("这个记号是 ✴️", "这个记号是 ✴️ 🐳"),
    ("#701: https://github.com/mkpoli/unencoded-db/issues/701", "#701: https://github.com/mkpoli/unencoded-db/issues/701 🐳"),
    ("", ""),
    ("   ", "   "),
])
def test_with_own_sign(body, expected):
    assert fish_bot.with_own_sign(body) == expected


def test_every_reply_and_poem_bubble_ends_with_whale(tmp_path):
    poem = "殘頁青燈照舊文\n千年墨色尚如雲\n今宵共辨蟲痕字\n一筆初明已夜分"
    bot, matrix, store = make_bot(tmp_path, act=dataclasses.replace(act("第一句", "第二句"), poem=poem, poem_form="絕句", poem_meant="尚 時亮切，分 府文切"))
    trigger = event("魚，寫首詩吧", event_id="$sign-poem")
    bot.ingest(ROOM, trigger, backfilled=False)
    bot.answer(ROOM, trigger)
    texts = sent_texts(matrix)
    assert len(texts) == 3
    assert all(text.endswith(" 🐳") for text in texts)
    # Stored poem text stays clean without the trailing whale.
    assert store.poems(ROOM)[0]["text"] == poem


def test_multipart_post_signs_every_chunk_within_limit(tmp_path):
    bot, matrix, _ = make_bot(tmp_path)
    long_text = "字" * (fish_bot.MAX_MESSAGE * 2 + 50)
    bot._post(ROOM, long_text, "test-split")
    texts = sent_texts(matrix)
    assert len(texts) >= 3
    assert all(text.endswith(" 🐳") and len(text) <= fish_bot.MAX_MESSAGE for text in texts)


def test_signed_text_at_max_length_does_not_emit_lone_sign_bubble(tmp_path):
    for mark in ("🐳", "✨"):
        bot, matrix, _ = make_bot(tmp_path)
        at_limit = "字" * (fish_bot.MAX_MESSAGE - 2) + f" {mark}"
        bot._post(ROOM, at_limit, f"at-limit-{mark}")
        assert sent_texts(matrix) == [at_limit]


def test_held_reply_with_issue_link_ends_with_whale_after_url(tmp_path):
    github = FakeGitHub()
    bot, matrix, _ = make_bot(
        tmp_path,
        github=github,
        decision_value=decision(open=True, title="笔画栏装不下一千万笔", body="R+2092 笔画数上限"),
        act=act("Roysama老师，这一点记下了。", issue=True),
    )
    trigger = event("大肥鱼，开个issue，笔画栏装不下一千万笔", event_id="$sign-issue")
    bot.ingest(ROOM, trigger, backfilled=False)
    bot.answer(ROOM, trigger)
    texts = sent_texts(matrix)
    assert texts and all(text.endswith(" 🐳") for text in texts)
    assert any("https://github.com/" in text and text.endswith(" 🐳") for text in texts)


def test_lively_form_note_keeps_trailing_whale(tmp_path, monkeypatch):
    monkeypatch.setattr(fish_bot, "TELL_OF_FORM", 1)
    bot, matrix, _ = make_bot(tmp_path, act=act("查到啦，那張圖就在前面三頁的地方，春天的時候有人已經把它整理好了，您慢慢看就是。 🐳"))
    trigger = event("大肥魚，那張圖在哪裡", event_id="$sign-lively")
    bot.ingest(ROOM, trigger, backfilled=False)
    bot.answer(ROOM, trigger)
    texts = sent_texts(matrix)
    assert texts and all(text.endswith(" 🐳") for text in texts)


def test_non_text_events_are_not_modified(tmp_path):
    bot, matrix, _ = make_bot(tmp_path, act=act("好的", react_to=0, react="👍"))
    trigger = event("大肥魚，早安", event_id="$sign-react")
    bot.ingest(ROOM, trigger, backfilled=False)
    bot.answer(ROOM, trigger)
    assert matrix.events == [(ROOM, "m.reaction", {"m.relates_to": {"rel_type": "m.annotation", "event_id": "$sign-react", "key": "👍"}})]
    assert sent_texts(matrix) == ["好的 🐳"]
