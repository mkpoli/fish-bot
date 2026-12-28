"""Whoever is new gets one welcome: one post, whatever number of bubbles the model writes."""
import dataclasses

import pytest

import fish_bot
from test_fish_bot import ROOM, arrive, door, joins, welcomes

NAME = "楊文錦"
# The welcome of 28 December, which came as three posts.
SAID = ("歡迎楊文錦老師來到字形大圖譜！這裡大家聊歷史漢字與各式古文字、罕見字、古書影印本，還有社群一起做的字形工具，像 IDS 工坊、珍字集覽和文獻學書庫。 "
        "환영합니다, 楊文錦 님! 이곳에서는 역사 한자와 희귀 글자, 옛 책, 그리고 커뮤니티가 만드는 도구 이야기를 나눕니다. "
        "ようこそ、楊文錦さん！ここでは歴史的な漢字や珍しい字、古書、コミュニティのツールについて話しています。",
        "Chào mừng 楊文錦 đến với cộng đồng Glyph Atlas — nơi mọi người trò chuyện về chữ Hán cổ, chữ hiếm, sách xưa và các công cụ của cộng đồng.",
        "Welcome, 楊文錦! Here we talk about historical Han and CJK glyphs, rare characters, old books and the tools we build together — "
        "ask anything, and call me 大肥魚 (「大肥魚，前情提要」 gets a catch-up) 🐳")


def test_bubbles_become_one_post_with_a_line_for_each_language():
    text, chinese = fish_bot.one_welcome(SAID, [NAME])
    assert [lang for line in text.split("\n") for lang, _ in fish_bot.by_language(line, [NAME])] == ["zh", "ko", "ja", "vi", "en"]
    assert chinese == SAID[0].split(" 환영")[0]


@pytest.mark.parametrize(("said", "names", "chinese"), [
    (("Welcome, 楊文錦! Ask anything.",), [NAME], "歡迎楊文錦老師！有什麼想問的，隨時叫大肥魚 🐳"),
    (("Chào mừng bạn!",), [], "歡迎新朋友！有什麼想問的，隨時叫大肥魚 🐳"),
    (("歡迎！說明在 https://a.example/?x=1",), [], "歡迎！說明在 https://a.example/?x=1"),
    (("歡迎歡迎～", "有事叫本鯨 🐳"), ["Ann"], "歡迎歡迎～\n有事叫本鯨 🐳"),
])
def test_a_chinese_text_is_always_there(said, names, chinese):
    assert fish_bot.one_welcome(said, names)[1] == chinese


def test_a_welcome_is_sent_once_with_its_mark(tmp_path, monkeypatch):
    bot, matrix, _, clock = door(tmp_path, monkeypatch)
    act = bot.gemini.act
    monkeypatch.setattr(bot.gemini, "act", lambda *a, **k: dataclasses.replace(act(*a, **k), say=SAID))
    arrive(bot, joins("@new:example", name=NAME), room="!welcome:example")
    clock["now"] += 100
    bot.tick()
    for _ in range(5):
        clock["now"] += 60
        bot.deliver("!welcome:example", everything=True)
    texts = [content for room, content, *_ in matrix.sent if content.get("msgtype") == "m.text"]
    assert len(texts) == 1 and "Chào mừng" in texts[0]["body"] and "Welcome" in texts[0]["body"]
    assert texts[0][fish_bot.WELCOME_KEY]["zh"].startswith("歡迎楊文錦老師") and "환영" not in texts[0][fish_bot.WELCOME_KEY]["zh"]
