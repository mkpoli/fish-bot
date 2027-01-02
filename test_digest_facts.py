"""The digests of 29 to 31 December 2026 told the year of a book as a count, named books by wrong readings and said good morning at 21:00."""

import datetime
import json

import pytest

import fish_bot
from test_fish_bot import ROOM, make_bot

BODY = "**TL;DR:** Add 10 new and 6 witness-upgraded **1169 Jusong Guangyun** (*鉅宋廣韻*) Song emperor taboo headword forms.\n\n**ELI5:** More.\n"
TITLE = "feat(taboo): add 1169 Jusong Guangyun Song taboo witness forms"
CHANGES = [{"repo": "mkpoli/han-input", "merged": [{"number": 779, "title": TITLE, "about": fish_bot.pull_summary(BODY), "url": "u"}], "released": []}]


def test_the_line_that_explains_a_pull_request_is_read():
    assert fish_bot.pull_summary(BODY) == "Add 10 new and 6 witness-upgraded 1169 Jusong Guangyun (鉅宋廣韻) Song emperor taboo headword forms."
    assert fish_bot.pull_summary("No such line.") == ""
    hub = fish_bot.GitHub("t", "a/b")
    hub._call = lambda method, path, *a, **k: [{"number": 779, "title": TITLE, "body": BODY, "merged_at": "2026-12-30T08:24:40Z", "html_url": "u"}] if "/pulls" in path else []
    (one,) = hub.changes("mkpoli/han-input", datetime.datetime(2026, 12, 30, tzinfo=datetime.UTC))["merged"]
    assert "鉅宋廣韻" in one["about"]


def test_each_change_stands_under_the_name_of_its_project():
    sent = json.loads(fish_bot.format_digest("한국어", [*CHANGES, {**CHANGES[0], "repo": "mkpoli/jurchen-input"}, {**CHANGES[0], "repo": "mkpoli/moji"}], {}))
    assert [one["project"] for one in sent["changes"]] == ["漢字苑 (Han Input)", "女真文輸入法 (Jurchen Input)", "mkpoli/moji"]


@pytest.mark.parametrize("language, text, word", [
    ("Korean", "안녕하세요!\n『주송광운』 송대 피휘 형태 1169개(779)", "1169"),
    ("Korean", "안녕하세요!\n『주송광운』 송대 피휘 형태(779)", "주송광운"),
    ("Korean", "안녕하세요!\n『태일대사전』에서 확인한 101개 훈용자 독음(789)", "태일대사전"),
    ("Chinese in traditional characters", "各位好～\n還有清代避諱字形 1169 條", "1169"),
    ("English", "Hello!\nWe added 1,169 new taboo forms.", "1169"),
    ("English", "Hello!\nAdded 1169 characters from the 1169 Jusong Guangyun.", "1169"),
    ("Vietnamese", "Chào cả nhà!\nThêm 1169 hình chữ kỵ húy.", "1169"),
    ("Chinese in traditional characters", "大家早呀，鯨魚浮上來吐個今日摘要～\n避諱頁補了字", "time of day"),
    ("Japanese", "こんばんは、大肥魚です。\n避諱", "time of day"),
    ("English", "Good morning everyone!\nNews", "time of day"),
])
def test_faults_of_a_digest(language, text, word):
    assert any(word in fault for fault in fish_bot.digest_faults(text, CHANGES, language))


@pytest.mark.parametrize("language, text", [
    ("Korean", "안녕하세요!\n《鉅宋廣韻》(1169년)의 피휘 자형 10개를 더했어요."),
    ("Korean", "안녕하세요!\n「검색」 버튼을 고쳤어요."),
    ("Korean", "안녕하세요!\n『거송광운』(鉅宋廣韻)의 피휘 자형 10개."),
    ("English", "Hello everyone!\nHan Input: 1169 Jusong Guangyun taboo witness forms were added."),
    ("Japanese", "みなさん、こんにちは！\n1169年刊の《鉅宋廣韻》から避諱字形を10件追加。"),
    ("Chinese in traditional characters", "各位老師好，來報一下早前的新鮮事～\n《鉅宋廣韻》（1169）補了 10 條。"),
])
def test_a_right_digest_has_none(language, text):
    assert fish_bot.digest_faults(text, CHANGES, language) == []


@pytest.mark.parametrize("maker, method", [(fish_bot.DeepSeek, "_ask"), (fish_bot.Gemini, "_post")])
def test_a_digest_with_a_fault_is_written_once_more(maker, method):
    bad, good, asked = "大家早呀～\n新字", "各位好～\n新字", []
    model = maker("k")

    def answer(*args, **more):
        asked.append(json.dumps(args, ensure_ascii=False))
        text = json.dumps({"text": bad if len(asked) == 1 else good}, ensure_ascii=False)
        return text if method == "_ask" else {"steps": [{"type": "model_output", "content": [{"type": "text", "text": text}]}]}

    setattr(model, method, answer)
    assert model.digest("Chinese", "中文", CHANGES, {}) == good
    assert len(asked) == 2 and "time of day" in asked[1] and "had these faults" not in asked[0]


@pytest.mark.parametrize("second", ["", json.dumps({"text": "大家早呀～\n補了 1169 條"}), fish_bot.SpendError("empty"), fish_bot.ModelError("busy", status=503)])
@pytest.mark.parametrize("maker", [fish_bot.DeepSeek, fish_bot.Gemini])
def test_a_second_answer_that_fails_or_is_worse_leaves_the_first_digest(maker, second):
    model, answers = maker("k"), [json.dumps({"text": "大家早呀～"}), second]

    def answer(*args, **more):
        now = answers.pop(0)
        if isinstance(now, Exception):
            raise now
        return now if maker is fish_bot.DeepSeek else {"steps": [{"type": "model_output", "content": [{"type": "text", "text": now}]}]}

    setattr(model, "_ask" if maker is fish_bot.DeepSeek else "_post", answer)
    assert model.digest("Chinese", "中文", CHANGES, {}) == "大家早呀～"


def test_a_count_before_a_capital_is_no_year():
    changes = [{"merged": [{"title": "feat: add 1200 Unicode characters", "about": "Adds exactly 1200 characters."}]}]
    assert fish_bot.digest_faults("Hello!\nAdded 1200 characters.", changes, "English") == []


@pytest.mark.parametrize("text, left", [("網站改名為漢字苑（汉字苑）。", "網站改名為漢字苑。"), ("漢字苑（字苑）", "漢字苑（字苑）")])
def test_a_name_is_not_explained_by_itself(tmp_path, text, left):
    bot, matrix, store, *_ = make_bot(tmp_path)
    store.add_event("$t", ROOM, "@a:example", fish_bot.now_ms(), "這個網站的繁體字為什麼會這樣寫呢", "m.text", backfilled=False)
    bot._post(ROOM, text, "k", reply_to="$t", extra_content={"org.glyphatlas.digest": True})
    assert matrix.sent[-1][1]["body"].startswith(left)
    bot._post(ROOM, "原文是「漢字苑（漢字苑）」。", "k2", reply_to="$t")
    assert "漢字苑（漢字苑）" in matrix.sent[-1][1]["body"]


def test_a_count_before_a_version_is_a_count():
    changes = [{"repo": "x/y", "merged": [{"title": "feat: add 1200 Unicode 16.0 characters", "about": ""}], "released": []}]
    assert fish_bot.digest_faults("Hello!\nAdded 1200 characters.", changes, "English") == []


def test_a_romanized_name_from_a_room_stays():
    text = "안녕하세요!\n《Jusong Guangyun》 이야기를 나눴어요."
    assert fish_bot.digest_faults(text, [], "Korean")
    assert fish_bot.digest_faults(text, [], "Korean", '{"messages": ["I read Jusong Guangyun"]}') == []
