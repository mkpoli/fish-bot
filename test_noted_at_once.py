"""26 December, 22:09: a wish was answered with an offer to open an issue under an English title, and the member had to
ask what an issue is for."""

import ast
import pathlib
import time

import pytest

import fish_bot
from test_fish_bot import ROOM, act, decision, issue_room, sent_texts, talk_to

TITLE = "Render multiple composed glyphs together in a page layout"
FIXED = [line for table in (*fish_bot.ISSUE_QUESTIONS.values(), fish_bot.UNRECORDED_LINES, fish_bot.OWED_LINES) for line in table.values()]


def test_no_fixed_line_speaks_of_an_issue():
    assert not [line for line in FIXED if any(word in line.casefold() for word in ("issue", "イシュー", "이슈", "{title}"))]


@pytest.mark.parametrize("line", ["大肥鱼，希望能把整首诗排成一张图", "大肥鱼，这页打不开", "big fat fish, please add a dark mode"])
def test_a_clear_wish_or_fault_is_noted_without_a_question(tmp_path, line):
    bot, matrix, _, github = issue_room(tmp_path, desk=decision(title=TITLE, confidence=0.55, reply=""), act_value=act("", issue=True))
    talk_to(bot, line, "$w")
    said = "\n".join(sent_texts(matrix))
    assert len(github.created) == 1 and "https://github.com/" in said and "Glyph Atlas" in said
    assert "?" not in said and "？" not in said and TITLE not in said


def test_a_doubtful_remark_is_asked_about_once_in_plain_words(tmp_path):
    bot, matrix, _, github = issue_room(tmp_path, desk=decision(title=TITLE, confidence=0.4, reply=""), act_value=act("嗯～", issue=True))
    talk_to(bot, "大肥鱼，这个排法挺特别的", "$1")
    assert sent_texts(matrix)[-1] == "↳ 补充：" + fish_bot.ISSUE_QUESTIONS["confirm"]["zh-Hans"]
    talk_to(bot, "大肥鱼，那个排法也挺特别", "$2")
    assert sum(fish_bot.ISSUE_QUESTIONS["confirm"]["zh-Hans"] in text for text in sent_texts(matrix)) == 1
    assert not github.created


@pytest.mark.parametrize(("repo", "lang", "part"), [
    ("mkpoli/han-compose", "zh-Hans", "已交给负责组字器的伙伴"), ("mkpoli/unencoded-db", "zh-Hant", "已交給負責珍字集覽的夥伴"),
    ("mkpoli/han-input", "en", "look after han.mkpo.li"), ("mkpoli/fish-bot", "ja", "わたし自身"), ("mkpoli/moji", "ko", "moji"),
])
def test_the_answer_says_that_it_is_noted_and_who_has_it(repo, lang, part):
    issue = fish_bot.IssueRef(7, "T", (), f"https://github.com/{repo}/issues/7")
    line = fish_bot.noted_line(repo, issue, lang)
    assert part in line and line.endswith(f"\n#7: https://github.com/{repo}/issues/7") and line.startswith(fish_bot.NOTED_LINES[lang][0])
    assert not fish_bot.noted_line(repo, issue, lang, said="這就記下來～").startswith(fish_bot.NOTED_LINES[lang][0])


def test_a_long_reply_keeps_the_whole_link(tmp_path):
    bot, matrix, _, _ = issue_room(tmp_path, desk=decision(title=TITLE, reply="长" * 9000), act_value=act("", issue=True))
    talk_to(bot, "大肥鱼，这页打不开", "$w")
    assert sent_texts(matrix)[-1].endswith("/issues/42") and len(sent_texts(matrix)[-1]) <= fish_bot.MAX_REPLY


def faults(reply, request):
    return " ".join(fish_bot.reply_faults(act(reply), None, request=request))


def test_an_offer_with_the_word_issue_goes_back():
    offer = "这条要帮您开成 issue 吗？本鲸拟的标题是「Render multiple composed glyphs together in a page layout」～"
    assert "without the word issue" in faults(offer, "意思是全部注音形声字，按原文排版排出来")
    assert "without the word issue" not in faults("记下啦，交给负责的伙伴～", "意思是全部注音形声字，按原文排版排出来")
    assert "without the word issue" not in faults("要开 issue 吗？", "能不能开个 issue")


def test_what_a_thing_is_for_takes_one_sentence():
    long = "「issue」就是 GitHub 上的一条公开记录：殿下能看到，会排队跟进。不过本鲸只能开在别处，再请 agent 转过去；您不用记也没关系。那就先不开了～"
    assert "one short sentence" in faults(long, "开成issue有何作用")
    assert "one short sentence" not in faults("就是一条公开的待办记录，负责的伙伴会照着做～", "开成issue有何作用")
    assert "one short sentence" not in faults(long, "这个字有什么讲究？《说文》怎么说")


def test_a_wish_about_ones_own_rights_stays_private(tmp_path):
    bot, matrix, _, github = issue_room(tmp_path, desk=decision(title="Record copyright claim", confidence=0.62), act_value=act("", issue=True))
    talk_to(bot, "鱼，你能不能问下我的版权，冷知识L2/26-216和IRG N3010R是我写的，我也要有版权主张", "$r")
    assert not github.created and sent_texts(matrix) == [fish_bot.PRIVATE_LINES["zh-Hans"]]


@pytest.mark.parametrize("reply", ["要开个 issue 给殿下吗？", f"要记下「{TITLE}」吗？"])
def test_the_desks_own_offer_is_put_in_plain_words(tmp_path, reply):
    bot, matrix, _, _ = issue_room(tmp_path, desk=decision(title=TITLE, confidence=0.4, reply=reply), act_value=act("嗯～", issue=True))
    talk_to(bot, "大肥鱼，这个排法挺特别的", "$1")
    assert sent_texts(matrix)[-1] == "↳ 补充：" + fish_bot.ISSUE_QUESTIONS["confirm"]["zh-Hans"]


def test_a_noted_matter_is_not_asked_about_any_more(tmp_path):
    bot, matrix, _, github = issue_room(tmp_path, desk=decision(title=TITLE, confidence=0.55, reply="这页确实打不开。要开个issue吗？"), act_value=act("", issue=True))
    talk_to(bot, "大肥鱼，这页打不开", "$w")
    said = "\n".join(sent_texts(matrix))
    assert len(github.created) == 1 and "这页确实打不开" in said and "吗" not in said


def test_an_offer_to_explain_an_issue_is_no_offer_to_open_one():
    assert "without the word issue" not in faults("Do you want me to explain the issue with the open menu?", "What does HTTP 404 mean?")
    assert "without the word issue" not in faults("Do you want me to explain the issue?", "What does HTTP 404 mean?")
    assert "without the word issue" in faults("Shall I open an issue for this?", "the page is broken")
    assert "without the word issue" in faults("Do you want an issue opened for this?", "the page is broken")
    assert fish_bot.without_issue_offer("The page does not load. Shall I open an issue?") == "The page does not load."


def test_english_sentences_count_too():
    assert "one short sentence" in faults("It saves your draft. You can reload later. Shall I note this down?", "What is this button for?")
    assert "one short sentence" in faults("It saves your draft. You can reload later.", "What is this button for?")
    assert "one short sentence" not in faults("好的～ 就是一条公开的待办记录 🐳", "开成issue有何作用")
    assert "one short sentence" not in faults("It saves your draft.", "What is this button for?")


@pytest.mark.parametrize("text", ["开issue " * 1000, "should we do " * 600, "开" * 6000, "要不要" * 2000 + "issue"])
def test_a_long_reply_is_read_at_once(text):
    start = time.perf_counter()
    fish_bot.proposes_issue(text)
    assert time.perf_counter() - start < 0.5


def test_no_name_is_defined_twice():
    names = []
    for node in ast.parse(pathlib.Path(fish_bot.__file__).read_text(encoding="utf-8")).body:
        targets = node.targets if isinstance(node, ast.Assign) else [node.target] if isinstance(node, ast.AnnAssign) else []
        names += [target.id for target in targets if isinstance(target, ast.Name)]
        if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
            names.append(node.name)
    assert sorted(name for name in set(names) if names.count(name) > 1) == []


def test_a_semicolon_ends_a_sentence_on_a_scheme():
    text = "「龙」是简化字总表的字；「龍」见《说文》。"
    assert [part for part in fish_bot._SENTENCE_RE.findall(text)] == ["「龙」是简化字总表的字；", "「龍」见《说文》。"]
