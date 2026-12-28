"""Her own name stays in what she files; the names of members do not."""
import pytest

import fish_bot


@pytest.mark.parametrize("own", ["大肥魚", "大肥鱼", "Big Fat Fish", "bigfatfish", "大肥魚 (bot)", "@大肥魚 🐳", "大肥魚_bot", "big-fat-fish"])
def test_her_own_name_is_no_name_of_a_member(own):
    text = f"The writer asks that the {own} chat bot be removed, and quotes Some Reader."
    assert fish_bot.nameless(text, [own, "Some Reader"]) == text.replace("Some Reader", "a member")
