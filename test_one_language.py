"""29 December 2026 to 1 January 2027: receipts in Korean and Japanese under Chinese answers, a Persian word and a Wu particle in
Chinese sentences, and a name cut short."""

import types

import pytest

import fish_bot
from test_fish_bot import ROOM, USER, act, decision, make_bot, sent_texts, talk_to
from test_known_issue import issue_room

WELCOME = "歡迎 · Welcome"


@pytest.mark.parametrize("line, language", [
    ("실呢", "zh"), ("琉球語不是都三元音了麼 哪來こころ", "zh"), ("這個「こころ」是什麼意思", "zh"),
    ("この漢字の読み方を教えて", "ja"), ("釋文反切の表", "ja"), ("漢字의 音을 알려 주세요", "ko"), ("你好吗", "zh"), ("經典釋文のページ", "ja"), ("還暦の祝い", "ja"), ("「你好嗎」의 뜻은?", "ko")])
def test_a_foreign_word_in_a_chinese_line_does_not_choose_the_language(line, language):
    assert fish_bot._reply_language(line, room_name=WELCOME).split("-")[0] == language


def test_the_receipt_is_in_the_language_of_the_reply(tmp_path):
    bot, matrix, store, _ = issue_room(tmp_path, desk=decision(title="Check 실"), act_value=act(
        "「洞」讀 실 這個講法本鯨沒有找到，別的郡是否還有，要等地名全部整理完再核。這個問題本鯨記下來，請夥伴照來源逐條查。", issue=True))
    store.set_room(ROOM, WELCOME, "")
    talk_to(bot, "大肥魚 실", "$l")
    (said,) = sent_texts(matrix)
    assert "/issues/" in said and "已交給" in said and "뒀" not in said


def test_a_japanese_member_still_gets_japanese(tmp_path):
    bot, _, store = make_bot(tmp_path)
    store.set_room(ROOM, WELCOME, "")
    store.add_event("$j", ROOM, "@a:example", fish_bot.now_ms(), "この字の読み方を教えてください", "m.text", backfilled=False)
    store.add_event("$r", ROOM, USER, fish_bot.now_ms(), "「心」は「こころ」と読むよ。", "m.text", backfilled=False, reply_to="$j")
    assert bot._language(ROOM, "$j") == "ja"


def faults(line, request="魚，這段講什麼", evidence=()):
    return " ".join(fish_bot.reply_faults(act(line), types.SimpleNamespace(ran=["x"], evidence=list(evidence), allow_roadmap_submit=False), request=request))


@pytest.mark.parametrize("line, evidence, back", [
    ("《韻集》以成、仍、宏、登合成兩韻，為、奇、益、石分作四章， یعنی 為、奇分作兩韻，益、石也分作兩韻。", (), True),
    ("菊兒汗（گورخان）是西遼君主的稱號，見於波斯文的史書。", (), False),
    ("城名有十條，包括 قوریلتای 這一個詞條，都在表裡。", ("قوریلتای",), False),
    ("俄國人寫作「Тизинхэ」，在現在的哈桑區，離圖們江不遠。", (), False),
    ("意思是 یعنی 分成兩組。", (), True), ("這裡的詞是 ‘слово’，原文如此。", (), False), ("這段原文是：\n> Слово это русское.", (), False),
    ("Слово это русское.", (), False)])
def test_a_word_of_another_script_in_a_sentence(line, evidence, back):
    assert ("letters of another language" in faults(line, evidence=evidence)) is back


@pytest.mark.parametrize("line, request_, back", [
    ("Roysama老师，这份 PDF 收到爻：记下了，请负责的伙伴照原文核页后再补条目。", "大肥鱼继续加", True),
    ("Misura老師，本鯨查爻：搿條個出處弗清楚。", "魚 查一下", False),
    ("這一爻的意思是陽爻在下，說的是潛龍。", "乾卦初九", False),
    ("這裡說的是初爻，已經標好了的。", "魚，解釋易經", False), ("這個字的古文字寫法是爻，請看字形。", "魚，這是什麼字", False),
    ("好的，記住爻，這個字改好了的。", "句尾只用爻", False)])
def test_a_wu_particle_in_mandarin(line, request_, back):
    assert ("particle of a dialect" in faults(line, request=request_)) is back


@pytest.mark.parametrize("text, names, left", [
    ("Ro老师，今天没动。", ["Roysama"], "Roysama老师，今天没动。"), ("Roy老师好", ["Roysama", "Roy"], "Roy老师好"), ("allen老师好", ["玄晖allen"], "allen老师好"),
    ("Dr老师好", ["Roysama"], "Dr老师好"), ("Roysama老师", ["Roysama"], "Roysama老师")])
def test_a_name_is_written_whole(text, names, left):
    assert fish_bot.with_whole_name(text, names) == left


def test_names_of_others_and_quotations_stay():
    assert fish_bot.with_whole_name("Ro老师", ["Roysama"], ["Robert"]) == "Ro老师"
    assert fish_bot.with_whole_name("Rob老師的解釋可以問Robert老師。", ["Robert"], ["Rob"]) == "Rob老師的解釋可以問Robert老師。"
    assert fish_bot.with_whole_name("「Ro老师」是对方的原话。", ["Roysama"]) == "「Ro老师」是对方的原话。"


def test_a_short_reply_chooses_the_receipt_too(tmp_path):
    bot, _, store = make_bot(tmp_path)
    store.set_room(ROOM, WELCOME, "")
    store.add_event("$k", ROOM, "@a:example", fish_bot.now_ms(), "大肥魚 실", "m.text", backfilled=False)
    store.add_event("$r", ROOM, USER, fish_bot.now_ms(), "這個問題記下來了。", "m.text", backfilled=False, reply_to="$k")
    assert bot._language(ROOM, "$k") == "zh-Hant"
