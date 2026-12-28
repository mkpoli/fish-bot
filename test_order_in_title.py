"""An order not to write to 珍字集覽 is read from what a member says, and not from the title of a book."""

import pytest

import fish_bot
from test_fish_bot import MEMBER, asked_bot, open_to_write

SPLIT = ("鱼，把R+0E06按证据拆分，当前记录只保留《第三种是併字合写》，现在以《不要寫怪字》为证据创造记录“⿱旡及”，"
         "两者记录的释义、标签等应一致")


@pytest.mark.parametrize("line, writes", [
    (SPLIT, True),
    ("大肥鱼，给R+2137加上〈不要写怪字〉这条出处", True),
    ("大肥鱼，不要把《不要寫怪字》加进R+0E06", False),
    ("大肥鱼，不要改《第三种是併字合写》那条", False),
    ("大肥鱼，《不要寫怪字》那条不要改", False),
    ("大肥鱼，R+0E06不要改", False),
    ("大肥鱼，把这首送别《送杜少府之任蜀州》加进R+0E06的出处", True),
    ("Fish, don't add《語文學習》to R+06C2", False),
    ("Fish, add《不要寫怪字》to R+06C2", True),
    ("大肥鱼，《不要改R+0E06", False),
])
def test_the_title_of_a_book_shuts_no_tools(tmp_path, monkeypatch, line, writes):
    bot, _ = asked_bot(tmp_path, monkeypatch, [(MEMBER, line, "")])
    assert open_to_write(bot.lookup) is writes
    assert not writes or bot.lookup.nothing_asked == ""


@pytest.mark.parametrize("title", ["《不要寫怪字》", "《語文學習》"])
def test_a_request_with_such_a_title_stays_open_for_the_next_line(tmp_path, monkeypatch, title):
    request = SPLIT.replace("《不要寫怪字》", title)
    bot, _ = asked_bot(tmp_path, monkeypatch, [(MEMBER, request, ""), (MEMBER, "鱼", "")])
    assert bot.lookup.may_write and bot.lookup.nothing_asked == ""


def test_a_line_sent_meanwhile_with_such_a_title_leaves_the_tools_open(tmp_path, monkeypatch):
    bot, _ = asked_bot(tmp_path, monkeypatch, [(MEMBER, SPLIT, "")])
    check = fish_bot._reply_check(bot.lookup, [], None, "Room", "{}")
    for line, writes in (("出处写《不要寫怪字》", True), ("算了，不要加了", False)):
        bot.lookup.newer = lambda line=line: [line]
        check(fish_bot.Act(say=("好",), react_to=None, react="", issue=False))
        assert open_to_write(bot.lookup) is writes, line
