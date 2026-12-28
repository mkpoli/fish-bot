"""A character enters 珍字集覽 only with evidence that it has been published, one's own invention too."""

import pytest

import fish_bot
from fish_bot import lacks_publication

CHAT = "https://matrix.to/#/!r:x/$1"


@pytest.mark.parametrize("args", [
    {"ids": ["⿰氵太"]}, {"sightings": [{}]}, {"sightings": [{"place": "https://zi.tools/zi/⿰氵太"}]}, {"sightings": [{"place": "字统网"}]},
    {"sightings": [{"place": CHAT, "note": "群友提供"}]}, {"sightings": [{"place": "QQ群"}]}, {"sightings": [{"url": "https://ids.mkpo.li/⿰氵太"}]},
])
def test_what_shows_no_use_is_no_evidence(args):
    assert lacks_publication(args)


@pytest.mark.parametrize("sighting", [
    {"place": "《西南夷族考察記》", "page": "4"}, {"from_sighting": 10375}, {"pictures": ["mxc://x/1"]}, {"place": "https://example.org/paper.pdf"},
    {"container": "Tạp chí Hán Nôm 2007"}, {"place": "大阪難波的招牌"},
])
def test_a_place_or_a_picture_is_evidence(sighting):
    assert not lacks_publication({"sightings": [sighting]})


def test_for_an_own_invention_a_picture_alone_is_not_enough():
    assert lacks_publication({"sightings": [{"pictures": ["mxc://x/1"]}]}, own=True)
    assert not lacks_publication({"sightings": [{"pictures": ["mxc://x/1"], "place": "https://example.org/my-article"}]}, own=True)


@pytest.mark.parametrize("line, own", [
    ("把我自造的字加進珍字", True), ("我剛才造了一個字，收錄一下", True), ("这个字是我自己创的，加珍", True), ("自創字⿰氵太 入珍", True), ("add the character I made up", True),
    ("私が作った漢字を追加して", True), ("武則天造的字加珍", False), ("自造字典裡的字加進去", False), ("我造访了大阪，看到这个字，加珍", False), ("加珍 ⿰氵太", False),
    ("這是太平天國自創的字，入珍", False),
])
def test_an_own_invention_is_known_by_the_words_of_the_caller(line, own):
    assert bool(fish_bot._OWN_INVENTION_RE.search(line)) is own
