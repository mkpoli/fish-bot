"""27 December: a WeChat article showed a check for humans, and the member was asked to paste it. A Zhihu article
answered 403."""

import pytest

import fish_bot


class SpentWeb:
    def fetch(self, url):
        raise fish_bot.SpendError("no budget")


def read(tmp_path, monkeypatch, answer, rendered=None):
    def fetch(url, **_):
        if isinstance(answer, Exception):
            raise answer
        return answer

    def render(url, **_):
        if rendered is None:
            raise fish_bot.ModelError("no render")
        return rendered
    monkeypatch.setattr(fish_bot, "_fetch_page_text", fetch)
    monkeypatch.setattr(fish_bot, "_fetch_rendered_page", render)
    return fish_bot.Lookup(SpentWeb(), None, fish_bot.Store(tmp_path / "s.sqlite3"), owner="mkpoli").run("read_page", '{"url": "https://zhuanlan.example.org/p/1"}')


@pytest.mark.parametrize("answer, rendered", [
    (fish_bot.ModelError("https://zhuanlan.example.org/p/1 answered 403"), None),
    ({"title": "", "content": "环境异常\n当前环境异常，完成验证后即可继续访问。\n去验证"}, None),
    (fish_bot.ModelError("https://zhuanlan.example.org/p/1 answered 403"), {"title": "安全验证", "content": "请完成安全验证", "rendered": True}),
])
def test_a_page_that_refuses_programs_is_passed_on(tmp_path, monkeypatch, answer, rendered):
    found = read(tmp_path, monkeypatch, answer, rendered)
    assert found["note"] == fish_bot.REFUSED_PAGE_NOTE and found["error"] and "text" not in found


def test_other_faults_and_pages_stay_as_they_are(tmp_path, monkeypatch):
    assert "note" not in read(tmp_path, monkeypatch, fish_bot.ModelError("https://zhuanlan.example.org/p/1 answered 404"))
    page = {"title": "網站的安全驗證", "content": "安全驗證的歷史。" * 200}
    assert read(tmp_path, monkeypatch, page)["title"] == "網站的安全驗證"


@pytest.mark.parametrize("title, content", [("[Twitter] a", "Just a moment: 当前环境异常 is what it says"), ("Notes", "Attention required: this reading was corrected."), ("公告", "某站提示環境異常，已修好。")])
def test_a_short_text_about_such_a_check_is_read(title, content):
    assert not fish_bot.shows_human_check({"title": title, "content": content})


def test_a_check_behind_a_script_page_is_seen(tmp_path, monkeypatch):
    shell = {"title": "", "content": "Please enable JavaScript"}
    found = read(tmp_path, monkeypatch, shell, {"title": "Just a moment...", "content": "Performing security verification. " * 4, "rendered": True})
    assert found["note"] == fish_bot.REFUSED_PAGE_NOTE
