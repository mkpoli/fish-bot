import pytest

import fish_bot


@pytest.fixture(autouse=True)
def plain_forms(request, monkeypatch):
    """The other tests are about what she says: her lines go out in the forms they were written in."""
    if request.module.__name__ != "test_written_forms":
        monkeypatch.setattr(fish_bot.WrittenForms, "vary", lambda self, text, key, **kwargs: text)


@pytest.fixture(autouse=True)
def nobody_chose_a_name(tmp_path_factory):
    """A readable list of preferred names with nobody on it, so that issues name their participants."""
    file = tmp_path_factory.mktemp("names") / "names.json"
    file.write_text('{"members": []}')
    fish_bot.PREFERRED_NAMES.use(file)
