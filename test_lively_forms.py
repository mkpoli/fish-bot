"""異體字 in her lines: picked anew for every line from the dictionaries, never in names, quotations or what is talked about."""
import collections

import pytest

import fish_bot
from fish_bot import LivelyForm, lively, lively_forms, tells_of_form
from test_fish_bot import ROOM, act, arrive, event, issue_room, sent_texts, talk_to

A, B = "@alice:example", "@bob:example"
LINE = "查到啦，那張圖就在前面三頁的地方，春天的時候有人已經把它整理好了，您慢慢看就是。"


def plain(text, chosen):
    for one in chosen:
        text = text.replace(one.form, one.base, 1)
    return text


def test_every_form_has_its_entry_and_only_the_form_changes():
    text, chosen = lively(LINE, seed="1")
    assert chosen and text != LINE and plain(text, chosen) == LINE
    for one in chosen:
        assert any(form == one.form and one.entry in entries for form, _, entries, _ in lively_forms()[one.base])


def test_the_same_line_is_sent_the_same_again_and_another_line_differs():
    assert lively(LINE, seed="1") == lively(LINE, seed="1")
    assert len({lively(LINE, seed=str(number))[0] for number in range(20)}) > 8


def test_what_was_used_lately_comes_seldom():
    used, seen = collections.Counter(), []
    for number in range(60):
        _, chosen = lively(LINE, seed=str(number), used=used)
        for one in chosen:
            seen.append(one.base + one.form)
            used.update((one.base, one.base + one.form))
    assert len(seen) == len(set(seen)) > 5


@pytest.mark.parametrize("kept", [
    "《前春集》", "「前面的圖」", "https://han.mkpo.li/taboo?q=春天", "春、前、圖", "⿱止舟", "（前春）", "前面 U+524D", "康熙年間", "春字", "李自成", "寧波"])
def test_what_keeps_its_characters(kept):
    for number in range(30):
        assert kept in lively(f"{LINE}{kept}也在那裡，您慢慢看。", seed=str(number))[0]


def test_what_the_member_talks_about_and_names_stay():
    for number in range(30):
        assert "春" in lively("春天這個寫法在那張圖裡也有，您慢慢看就是了。", seed=str(number), about="「春」怎麼寫")[0]
        assert "前春老師" in lively("前春老師說得對，那張圖就在那個地方，您慢慢看。", seed=str(number), names=["前春"])[0]


def test_a_word_that_both_said_stays():
    for number in range(30):
        assert "地方" in lively(LINE, seed=str(number), about="那個地方在哪裡")[0]


def test_only_chinese_and_not_too_many():
    assert lively("これは前の図です、ゆっくり見てください。", seed="1")[1] == [] and lively("好的。", seed="1")[1] == []
    for number in range(40):
        text, chosen = lively(LINE * 4, seed=str(number))
        assert len(chosen) <= fish_bot.FORMS_AT_MOST and all(fish_bot.on_every_phone(one.form) for one in chosen)


@pytest.mark.parametrize("own, posts", [({}, 0), ({"script": "mixed"}, 1)])
def test_somebody_who_wants_it_plain_reads_along(tmp_path, own, posts):
    """29 December 2026, 05:19: an answer to one member, read by another who had asked for plain writing."""
    bot, _, store = lively_room(tmp_path)
    store.wish_answers(B, {"variants": "none"}, said_by=B)
    store.wish_answers(A, own, said_by=A)
    arrive(bot, event("今天好冷", sender=B, event_id="$b"))
    talk_to(bot, "大肥魚，那張圖在哪裡", "$1", sender=A)
    assert len(store.lively_posts(ROOM)) == posts


def test_one_answer_has_its_forms_in_one_bubble(tmp_path):
    bot, _, store = lively_room(tmp_path, line=f"{LINE}\n{LINE}那本書也一起收在那個地方了。")
    talk_to(bot, "大肥魚，那張圖在哪裡", "$1", sender=A)
    assert len(store.lively_posts(ROOM)) <= 1 and all(len(chosen) <= 2 for _, chosen in store.lively_posts(ROOM))


@pytest.mark.parametrize("base, form", [("而", "髵"), ("洗", "侁"), ("含", "琀"), ("照", "瞾"), ("日", "囸"), ("後", "后"), ("學", "学")])
def test_other_words_and_modern_forms_are_no_variants(base, form):
    assert form not in [one for one, *_ in lively_forms().get(base, [])]


def test_a_story_says_only_what_the_entry_has():
    assert tells_of_form([LivelyForm("風", "𠙊", "《說文解字》古文")], lambda form: "") == "「𠙊」就是「風」，《說文解字》的古文。"
    assert tells_of_form([LivelyForm("前", "歬", "《集韻》古作")], lambda form: "⿱止舟") == "「歬」就是「前」，《集韻》裡的「古作」，止在舟上。"
    assert tells_of_form([LivelyForm("前", "歬", "《異體字字典》A00355-003")], lambda form: "⿱止舟") == ""


def lively_room(tmp_path, line=LINE, **content):
    bot, matrix, store, _ = issue_room(tmp_path, desk=None, act_value=act(line, **content))
    return bot, matrix, store


def test_her_own_log_shows_the_plain_text_and_the_forms_beside_it(tmp_path):
    bot, matrix, store = lively_room(tmp_path)
    talk_to(bot, "大肥魚，那張圖在哪裡", "$1", sender=A)
    sent = sent_texts(matrix)[-1]
    (event_id, chosen), = store.lively_posts(ROOM)
    assert sent != LINE and plain(sent.split("\n「")[0], chosen) == f"{LINE} 🐳"
    arrive(bot, event(sent, sender=bot.user_id, event_id=event_id))
    assert [row["body"] for row in store.context(ROOM, fish_bot.now_ms() + 1000, 5)][-1] == f"{LINE} 🐳"
    arrive(bot, event(f"「{chosen[0].form}」是什麼字", sender=A, event_id="$2"))
    row = store.context(ROOM, fish_bot.now_ms() + 1000, 5)[-1]
    assert {"form": chosen[0].form, "stands_for": chosen[0].base, "entry": chosen[0].entry} in bot._forms_told(ROOM, row)


def test_who_wants_it_plain_gets_it_plain_at_once(tmp_path):
    bot, matrix, store = lively_room(tmp_path)
    talk_to(bot, "大肥魚，別用異體字", "$1", sender=A)
    assert sent_texts(matrix) == [f"{LINE} 🐳"] and store.answer_wishes(A) == {"variants": "none"}


@pytest.mark.parametrize("content", [{"issue": True}, {"feedback": True}])
def test_what_notes_a_fault_stays_plain(tmp_path, content):
    bot, matrix, store = lively_room(tmp_path, **content)
    talk_to(bot, "大肥魚，那張圖壞了，打不開", "$1", sender=A)
    assert store.lively_posts(ROOM) == []


def test_an_apology_and_a_complaint_stay_plain(tmp_path):
    bot, _, store = lively_room(tmp_path, line="對不起，是本鯨看錯了，那張圖就在前面三頁的地方，您慢慢看就是。")
    talk_to(bot, "大肥魚，那張圖在哪裡", "$1", sender=A)
    assert store.lively_posts(ROOM) == []


def test_a_line_in_simplified_has_one_at_the_most(tmp_path):
    bot, matrix, store = lively_room(tmp_path)
    talk_to(bot, "大肥鱼，那张图在哪里，我找了很久", "$1", sender=A)
    assert all(len(chosen) <= 1 for _, chosen in store.lively_posts(ROOM)) and "张" in sent_texts(matrix)[-1]


def test_a_line_sent_again_is_the_same_and_a_wish_said_meanwhile_counts(tmp_path):
    bot, _, store = lively_room(tmp_path)
    arrive(bot, event("那張圖在哪裡", sender=A, event_id="$1"))
    item = {"content": {"msgtype": "m.text", "body": LINE}, "key": "k", "forms": 4, "answering": "$1"}
    first = bot._with_forms(ROOM, item)
    store.add_lively_post(ROOM, "$x", LINE, first[2])
    assert first[2] and bot._with_forms(ROOM, item) == first
    store.wish_answers(A, {"variants": "none"}, said_by=A)
    assert bot._with_forms(ROOM, {**item, "picked": None})[0]["body"] == LINE


def test_a_story_stays_in_what_she_remembers(tmp_path, monkeypatch):
    bot, _, _ = lively_room(tmp_path)
    monkeypatch.setattr(fish_bot, "TELL_OF_FORM", 1)
    monkeypatch.setattr(fish_bot, "lively_forms", lambda: {"前": [("歬", 6, ("《集韻》古作",), True)]})
    arrive(bot, event("那張圖在哪裡", sender=A, event_id="$1"))
    content, plain, _ = bot._with_forms(ROOM, {"content": {"msgtype": "m.text", "body": LINE}, "key": "k", "forms": 4, "answering": "$1"})
    assert content["body"].splitlines()[1].startswith("「歬」就是「前」，《集韻》裡的「古作」") and plain == f"{LINE}\n{content['body'].splitlines()[1]}"


def test_a_long_line_of_brackets_is_quick():
    import time
    start = time.monotonic()
    lively("（" * 5000 + LINE * 50, seed="1")
    assert time.monotonic() - start < 5


@pytest.mark.parametrize("line, kept", [
    ("本鯨想請教您：歌豪同韻在吳語您指的是哪一片、哪一點？給個地名或字音表就好。", "歌豪同韻"), ("這個字是徒耐切，定母代韻，那本書裡也收了，您慢慢看就是。", "徒耐切，定母代韻"),
    ("這拆出來明明是貓端著盤子等吃，怎麼魚還被擱進灶裡，底下燒著三把火！", "盤子等吃，怎麼魚"), ("天明兄說得對，那張圖就在那個地方，您慢慢看就是。", "天明兄"),
    ("1王小明寫了這篇關於漢字演變的文章，您慢慢看就是。", "王小明"), ("您問歐陽明遠這篇文章在談什麼，那就看這裡好了。", "歐陽明遠"),
    ("您要找張明陳華這兩個人，那就看這裡好了，慢慢看。", "張明陳華"), ("您看（參見（一）這段原本應該保持不動的說明文字）就好了，不要急著改。", "（參見（一）這段原本應該保持不動的說明文字）"),
    ("那本書裡也有百里奚的故事，您慢慢看就是，不用急著找。", "百里奚"), ("那本書是王國維寫的，您慢慢看就是，不用急著找。", "王國維"),
    ("這條是萬小明找到的，那張圖就在那個地方，您慢慢看就是。", "萬小明"), ("您看（見附錄甲] 這段文字應保留）就好了，不要急著改。", "（見附錄甲] 這段文字應保留）"),
    ("這條是春來找到的，那張圖就在那個地方，您慢慢看就是。", "春來")])
def test_terms_parts_and_given_names_stay(line, kept):
    for number in range(40):
        assert kept in lively(line, seed=str(number), names=["春來"])[0]
