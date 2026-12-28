"""A character enters 珍字集覽 only with evidence that it has been published, one's own invention too."""

import pytest

import fish_bot
from fish_bot import lacks_publication
from test_fish_bot import COMPENDIUM_TOOLS, compendium_lookup

CHAT = "https://matrix.to/#/!r:x/$1"


@pytest.mark.parametrize("args", [
    {"ids": ["⿰氵太"]}, {"sightings": [{}]}, {"sightings": [{"place": "https://zi.tools/zi/⿰氵太"}]}, {"sightings": [{"place": "字统网"}]},
    {"sightings": [{"place": "群友提供"}]}, {"sightings": [{"place": "QQ群聊天記錄"}]}, {"sightings": [{"place": "字統網 IDS 頁"}]}, {"sightings": [{"place": f"見 {CHAT}"}]},
    {"sightings": [{"place": "zi.tools/zi/⿰氵太"}]}, {"sightings": [{"url": "ids.mkpo.li/⿰氵太"}]}, {"sightings": [{"place": "微信群"}]}, {"sightings": [{"place": "未知", "page": "1"}]},
    {"sightings": [{"author": "本人", "place": "自造"}]}, {"sightings": [{"place": CHAT, "note": "群友提供"}]}, {"sightings": [{"place": "QQ群"}]}, {"sightings": [{"place": "珍字集覽"}]}, {"sightings": [{"place": "本人日記"}]}, {"sightings": [{"place": "珍字集覽 R+2092"}]}, {"sightings": [{"place": "我的草稿"}]}, {"sightings": [{"url": "https://ids.mkpo.li/⿰氵太"}]},
])
def test_what_shows_no_use_is_no_evidence(args):
    assert lacks_publication(args)


@pytest.mark.parametrize("sighting", [
    {"place": "《西南夷族考察記》", "page": "4"}, {"from_sighting": 10375}, {"pictures": ["mxc://x/1"]}, {"place": "https://example.org/paper.pdf"},
    {"container": "Tạp chí Hán Nôm 2007"}, {"place": "大阪難波的招牌"}, {"place": "《越縵堂日記》"},
])
def test_a_place_or_a_picture_is_evidence(sighting):
    assert not lacks_publication({"sightings": [sighting]})


def test_for_an_own_invention_a_picture_alone_is_not_enough():
    assert lacks_publication({"sightings": [{"pictures": ["mxc://x/1"]}]}, own=True)
    assert not lacks_publication({"sightings": [{"pictures": ["mxc://x/1"], "place": "https://example.org/my-article"}]}, own=True)


@pytest.mark.parametrize("line, own", [
    ("把我自造的字加進珍字", True), ("我剛才造了一個字，收錄一下", True), ("这个字是我自己创的，加珍", True), ("自創字⿰氵太 入珍", True), ("add the character I made up", True),
    ("私が作った漢字を追加して", True), ("武則天造的字加珍", False), ("自造字典裡的字加進去", False), ("我造访了大阪，看到这个字，加珍", False), ("加珍 ⿰氵太", False),
    ("這是太平天國自創的字，入珍", False), ("這不是我造的字", False), ("我編的字典裡的字", False), ("我造訪時拍的字", False), ("我造句用的字", False), ("私が作った字じゃない", False),
    ("私が作った辞書の字", False), ("add the glyph from the album I just created", False), ("this is not my own invention, here is a photo of the sign", False),
    ("這是自造字，入珍", True), ("把這個自創字加進去", True), ("一個自造的字，幫我收錄", True), ("我隨便造的字", True), ("我設計的字", True), ("這是我剛造的", True), ("自作の漢字", True),
    ("I designed this character", True), ("a character I made", True), ("我拍的字，加珍", False), ("我畫的圖裡有這個字", False),
])
def test_an_own_invention_is_known_by_the_words_of_the_caller(line, own):
    assert bool(fish_bot._OWN_INVENTION_RE.search(line)) is own


@pytest.fixture
def lookup(tmp_path, monkeypatch):
    monkeypatch.setattr("test_fish_bot.COMPENDIUM_TOOLS", [*COMPENDIUM_TOOLS, {
        "name": "add_record", "description": "Add a record", "annotations": {"readOnlyHint": False},
        "inputSchema": {"type": "object", "properties": {"ids": {"type": "array", "items": {"type": "string"}}, "sightings": {"type": "array"}}}}])
    return compendium_lookup(tmp_path, monkeypatch)[0]


def test_nothing_is_written_without_a_place(lookup):
    lookup.asked = "把 ⿰氵太 入珍"
    assert lookup.run("rare_add_record", {"ids": ["⿰氵太"], "sightings": [{"place": "群友提供"}]})["error"] == fish_bot.NO_EVIDENCE_NOTE


def test_an_own_invention_needs_a_place_and_a_reaction(lookup):
    lookup.asked = "把我自造的字 ⿰氵太 入珍"
    published = {"ids": ["⿰氵太"], "sightings": [{"place": "https://example.org/submission/5"}]}
    assert lookup.run("rare_add_record", {"ids": ["⿰氵太"], "sightings": [{"pictures": ["https://example.org/a.png"]}]})["error"] == fish_bot.OWN_INVENTION_NOTE
    assert [lookup.run("rare_add_record", published)["error"] for _ in range(2)] == [fish_bot.REACTION_NOTE] * 2
    published["sightings"][0]["note"] = "刊出後有讀者撰文回應。"
    assert "error" not in lookup.run("rare_add_record", published)
    other = {"ids": ["⿰氵二"], "sightings": [{"place": "https://example.org/submission/6", "note": "投稿"}]}
    assert lookup.run("rare_add_record", other)["error"] == fish_bot.REACTION_NOTE
