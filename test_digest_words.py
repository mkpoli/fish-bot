"""The digests of 2 January 2027 gave bare numbers of pull requests and words that make no sense in their language."""
import json

import pytest

import fish_bot
from test_fish_bot import ROOM, make_bot

CHANGES = [{"repo": "mkpoli/glyph-atlas", "released": [], "merged": [
    {"number": number, "title": f"{title} (#{number})", "about": about, "url": f"https://github.com/mkpoli/glyph-atlas/pull/{number}"} for number, title, about in (
        (3607, "feat(cutter): cut a book in the browser", "Cut a book in the browser, see #3600."), (3655, "feat(cutter): keep books", ""),
        (3549, "feat(changelog): ledger for every public project", "A list of all past changes."))]}]
SAID = "こんにちは、大肥魚です✨\n字譜：ブラウザで本を切る機能が入りました（3607、3655）。過去の変更をまとめて見られる蝶番もできました（3549）。\n今日もよい字を🌊"
PLAIN = SAID.replace("（3607、3655）", "").replace("（3549）", "")
RIGHT = PLAIN.replace("蝶番", "一覧")


def test_the_model_gets_no_number_and_no_address():
    sent = fish_bot.format_digest("日本語", CHANGES, {})
    assert "ledger for every public project" in sent and not any(part in sent for part in ("3607", "3600", "3549", "github.com"))


@pytest.mark.parametrize("text, left", [
    (SAID, PLAIN), ("Cut a book (PR #3607, #3655).", "Cut a book."), ("切圖（PR 3655、3607）好了", "切圖好了"), ("기능(#3607)과", "기능과"),
    # Years, counts and numbers of something else stay.
    ("《鉅宋廣韻》（1169）補了 3607 條", "《鉅宋廣韻》（1169）補了 3607 條"), ("see (3607, 12)", "see (3607, 12)"), ("&#3607;", "&#3607;"),
])
def test_numbers_of_pull_requests_are_cut(text, left):
    assert fish_bot.without_pull_numbers(text, CHANGES) == left


@pytest.mark.parametrize("read, used", [
    (RIGHT, True), ("", False), (RIGHT.replace("\n", " "), False), (RIGHT + "\n新しい行", False), (RIGHT.replace("一覧もできました", "一覧が3件できました"), False),
    (RIGHT.replace("こんにちは", "おはよう"), False), ("こんにちは\n字\n🌊", False),
])
def test_a_correction_may_change_words_and_nothing_else(read, used):
    assert fish_bot.digest_read_over(PLAIN, read, CHANGES, "Japanese") == (RIGHT if used else PLAIN)


def test_characters_and_books_that_are_talked_about_have_to_stay():
    text = "字：⻌と𢪮を《鉅宋廣韻》から"
    for read in (text.replace("𢪮", "扌"), text.replace("⻌", "辶"), text.replace("《鉅宋廣韻》", "《広韻》")):
        assert fish_bot.digest_read_over(text, read, [], "Japanese") == text


@pytest.mark.parametrize("answer, posted", [(RIGHT, RIGHT), (SAID.replace("蝶番", "一覧"), RIGHT), (fish_bot.ModelError("busy", status=503), PLAIN), (fish_bot.SpendError("empty"), PLAIN)])
def test_a_digest_is_read_over_before_it_is_posted(tmp_path, monkeypatch, answer, posted):
    bot, matrix, _ = make_bot(tmp_path)
    asked = []

    class Model:
        purse = None

        def digest(self, *_):
            return SAID

        def read_digest(self, language, given):
            asked.append((language, json.loads(given)))
            if isinstance(answer, Exception):
                raise answer
            return answer

    class Hub:
        def changes(self, *_):
            return CHANGES[0]

    bot.github = Hub()
    bot.config = fish_bot.dataclasses.replace(bot.config, digest_repos=("mkpoli/glyph-atlas",))
    monkeypatch.setattr(bot.brain, "candidates", lambda *_, **__: [("deepseek", Model())])
    bot.post_digest("2027-01-02", ROOM, "Japanese")
    assert matrix.sent[-1][1]["body"].removesuffix(" 🐳") == posted
    (language, given), = asked
    assert language == "Japanese" and given["post"] == PLAIN and "A list of all past changes." in json.dumps(given)


@pytest.mark.parametrize("maker, method", [(fish_bot.DeepSeek, "_ask"), (fish_bot.Gemini, "_post")])
def test_both_models_read_over(maker, method):
    model, text = maker("k"), json.dumps({"text": RIGHT}, ensure_ascii=False)
    setattr(model, method, lambda *_, **__: text if method == "_ask" else {"steps": [{"type": "model_output", "content": [{"type": "text", "text": text}]}]})
    assert model.read_digest("Japanese", "{}") == RIGHT
