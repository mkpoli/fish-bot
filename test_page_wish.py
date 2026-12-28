"""26 December, 22:08: a wish for a page of set characters was answered with what the bot cannot do."""

import pytest

import fish_bot
from test_fish_bot import act, decision, issue_room, sent_texts, talk_to

WISH = "意思是全部注音形声字，按原文排版排出来"
REFUSAL = "组字器一次只能画一个字，本鲸这边也没法把好几个字排成一页出图。眼睛对细笔画不行，也得等老师们报了排法才好拼。"


def test_the_wish_is_noted_and_not_refused(tmp_path):
    bot, matrix, _, github = issue_room(
        tmp_path, desk=decision(title="Render multiple composed glyphs together in a page layout", reply=""), act_value=act(REFUSAL))
    talk_to(bot, "大肥鱼，" + WISH, "$w")
    said = "\n".join(sent_texts(matrix))
    assert len(github.created) == 1 and "记下了" in said and "https://github.com/" in said
    assert "一次只能" not in said and "没法" not in said


def test_the_refusal_goes_back_to_the_model():
    assert "set as a picture" in " ".join(fish_bot.reply_faults(act(REFUSAL), None, request=WISH))
    assert "set as a picture" not in " ".join(fish_bot.reply_faults(act("记下啦～"), None, request=WISH))
    assert "set as a picture" not in " ".join(fish_bot.reply_faults(act(REFUSAL), None, request="组字器能画几个字？"))


@pytest.mark.parametrize("line", [WISH, "把之前拼好的注音形声字按原文的排版做成图看看", "把这首诗排成一张图", "整首做成图", "全文竖着排一页", "please typeset this poem"])
def test_wishes_for_a_page(line):
    assert fish_bot.wants_page(line)


@pytest.mark.parametrize("line", ["这个字怎么写", "这页打不开", "这张图里是什么字", "按笔画排序", "左下角的小窗里，不就是按原书字序排的吗", "有没有按原书字序的排序方式？", "这首诗是谁写的", "> 按原文排版排出来\n这句什么意思", "排在前面的是哪个", "Please set the text color to blue.",
                                  "不要把這首詩排成一張圖，告訴我作者就好。", "把這首詩排成一張圖，不要開issue。"])
def test_other_lines_are_no_wish_for_a_page(line):
    assert not fish_bot.wants_page(line)


def test_what_is_no_refusal_stays():
    line = "不能把圖片中的姓名公開，請先遮住姓名。"
    assert fish_bot.without_page_refusal((line,)) == (line,)
    assert fish_bot.without_page_refusal((REFUSAL,)) == ()
