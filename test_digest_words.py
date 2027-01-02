"""The digests of 2 January 2027 gave bare numbers of pull requests and words that make no sense in their language."""
import json

import pytest

import fish_bot
from test_fish_bot import ROOM, make_bot

CHANGES = [{"repo": "mkpoli/glyph-atlas", "released": [], "merged": [
    {"number": number, "title": f"{title} (#{number})", "about": about, "url": f"https://github.com/mkpoli/glyph-atlas/pull/{number}"} for number, title, about in (
        (3607, "feat(cutter): cut a book in the browser", "Cut a book in the browser, see #3600."), (3655, "feat(cutter): keep books", ""),
        (3549, "feat(changelog): ledger for every public project", "A list of all past changes."))]}]
SAID = "こんにちは、大肥魚です✨\n字譜：ブラウザで本を切る機能が入りました（#3607、#3655）。過去の変更をまとめて見られる蝶番もできました（PR 3549）。\n今日もよい字を🌊"
PLAIN = SAID.replace("（#3607、#3655）", "").replace("（PR 3549）", "")
RIGHT = PLAIN.replace("蝶番", "一覧")
FIX = [{"from": "見られる蝶番", "to": "見られる一覧"}]


def test_the_model_gets_no_number_and_no_address():
    changes = [{**CHANGES[0], "released": [{"name": "v1.2 fixes #3607", "url": "u"}]}]
    changes[0]["merged"] = [*changes[0]["merged"], {"number": 9, "title": "x", "about": "See https://github.com/o/p/pull/3607 for 12 more"}]
    sent = fish_bot.format_digest("日本語", changes, {"Atlas": [{"body": "done in PR #3600, 12 rows"}]})
    assert "ledger for every public project" in sent and "v1.2 fixes" in sent and "for 12 more" in sent and "12 rows" in sent
    assert not any(part in sent for part in ("3607", "3600", "3549", "github.com"))


@pytest.mark.parametrize("text, left", [
    (SAID, PLAIN), ("Cut a book (PR #3607, #3600).", "Cut a book."), ("切圖（PR 3655、3607）好了", "切圖好了"), ("기능(#3607)과", "기능과"),
    # Years, counts and numbers of something else stay.
    ("《鉅宋廣韻》（1169）補了 3607 條", "《鉅宋廣韻》（1169）補了 3607 條"), ("The entry count (3607) is unchanged.", "The entry count (3607) is unchanged."),
    ("Fix owner/project#3607.", "Fix."), ("修好了#3607。", "修好了。"), ("Color #4E00FF and #123456", "Color #4E00FF and #123456"), ("issue 12 months", "issue 12 months"), ("&#3607;", "&#3607;"), ("U+4E00、R+2028", "U+4E00、R+2028"),
])
def test_references_are_cut_and_other_numbers_stay(text, left):
    assert fish_bot.without_references(text) == left


@pytest.mark.parametrize("old, new", [
    ("added 10 forms; Jurchen Input added 6", "added 6 forms; Jurchen Input added 10"), ("U+4E00 (一)", "U+4F00 (一)"), ("(一)", "(伀)"), ("𢪮", "扌"), ("⻌", "辶"),
    ("《鉅宋廣韻》", "《広韻》"), ("Hello", "Good morning"), ("not there", "x"), ("o", "0"), ("Hello", "Hello\nmore"), ("Hello", ""), ("Hello", "Hello " * 20), ("reach -10", "reach 10"), ("support for 一", "support for 伀"),
])
def test_a_correction_of_anything_but_words_is_not_used(old, new):
    text = "Hello everyone!\nHan Input added 10 forms; Jurchen Input added 6. U+4E00 (一), 𢪮, ⻌, 《鉅宋廣韻》. Offsets reach -10, support for 一."
    assert fish_bot.with_digest_fixes(text, [{"from": old, "to": new}], [], "English", text) == text


def test_one_bad_correction_does_not_take_the_good_one_along():
    fixes = [{"from": "こんにちは", "to": "おはよう"}, "x", {"from": 1}, *FIX]
    assert fish_bot.with_digest_fixes(PLAIN, fixes, CHANGES, "Japanese") == RIGHT
    assert fish_bot.with_digest_fixes(PLAIN, None, CHANGES, "Japanese") == PLAIN


def test_a_new_fault_is_refused_also_when_another_one_goes():
    changes = [{"merged": [{"title": "add 1169 Jusong Guangyun forms", "about": "10 forms"}], "released": []}]
    text = "Good morning!\nThe edition supplied forms, 1169 and 10."
    assert fish_bot.with_digest_fixes(text, [{"from": "forms, 1169 and 10", "to": "1169 forms and 10"}], changes, "English") == text


def test_a_book_gets_its_real_name():
    text = "안녕하세요!\n《주송광운》의 자형을 추가했어요."
    fix = [{"from": "《주송광운》", "to": "《鉅宋廣韻》"}]
    assert "《鉅宋廣韻》" in fish_bot.with_digest_fixes(text, fix, [], "Korean", "about: 鉅宋廣韻")
    assert fish_bot.with_digest_fixes(text, fix, [], "Korean", "about: nothing") == text
    two = text.replace("의", "과 《태일대사전》의")
    assert fish_bot.with_digest_fixes(two, fix, [], "Korean", "about: 鉅宋廣韻") == two.replace("주송광운", "鉅宋廣韻")
    assert fish_bot.with_digest_fixes("《鉅宋廣運》", [{"from": "鉅宋廣運", "to": "鉅宋廣韻"}], [], "Japanese", "鉅宋廣韻") == "《鉅宋廣韻》"


def test_what_stands_beside_an_address_stays():
    change = [{"repo": "a/b", "released": [], "merged": [{"title": "x", "about": "詳見https://example.org。新增10個字。"}]}]
    sent = fish_bot.format_digest("中文", change, {"Atlas": [{"body": "See https://github.com/o/p/pull/3607 now"}]})
    assert "新增10個字" in sent and "See now" in sent and "github" not in sent and "example.org" not in sent


@pytest.mark.parametrize("answer, posted", [(FIX, RIGHT), ([], PLAIN), (None, PLAIN), (fish_bot.ModelError("busy", status=503), PLAIN), (fish_bot.SpendError("empty"), PLAIN)])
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
    model, text = maker("k"), json.dumps({"fixes": FIX}, ensure_ascii=False)
    setattr(model, method, lambda *_, **__: text if method == "_ask" else {"steps": [{"type": "model_output", "content": [{"type": "text", "text": text}]}]})
    assert model.read_digest("Japanese", "{}") == FIX
