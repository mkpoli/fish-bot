import pytest

import fish_bot


@pytest.fixture(autouse=True)
def nobody_chose_a_name(tmp_path_factory):
    """A readable list of preferred names with nobody on it, so that issues name their participants."""
    file = tmp_path_factory.mktemp("names") / "names.json"
    file.write_text('{"members": []}')
    fish_bot.PREFERRED_NAMES.use(file)
