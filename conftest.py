import pytest

import fish_bot


@pytest.fixture(autouse=True)
def nobody_chose_a_name(tmp_path_factory):
    """A readable list of preferred names with nobody on it, so that issues name their participants."""
    file = tmp_path_factory.mktemp("names") / "names.json"
    file.write_text('{"members": []}')
    fish_bot.PREFERRED_NAMES.use(file)


@pytest.fixture(autouse=True)
def plain_lines(request, monkeypatch):
    """Lines go out as written, so that a test can compare them; test_lively_forms.py has the real forms."""
    if request.module.__name__ != "test_lively_forms":
        monkeypatch.setattr(fish_bot, "lively_forms", dict)
