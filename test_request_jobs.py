"""Requests for several things: one job per item, kept in the store, reported once."""
import contextlib
import json
import re

import pytest

import fish_bot
from test_fish_bot import ROOM, FakeGemini, OpenPurse, event, make_bot, message_row, paid_gemini

# 25 December 2026: seven books asked for at once, with the entries the Roadmap has for them now. Three requests
# to go on were needed then, because one turn looked all seven up before it saved any.
REQUEST = "大肥鱼，嗯，把这五本书连同喻世明言、醒世恒言一并加进 RM，自己分好类，挑好版本"
COMMONS = "https://commons.wikimedia.org/wiki/File:"
BOOKS = {
    "曹操集": ("魏武帝集", "國家圖書館（臺北）藏本", "NCL-13924-0021.pdf", "collections"),
    "阅微草堂笔记": ("閱微草堂筆記", "清嘉慶五年（1800）北平盛氏刊本（十二冊）", "CNTS-00109622718_1.pdf", "miscellanies"),
    "鹤林玉露": ("鶴林玉露", "明刊本（十六卷）", "NAJDA-307-0213.pdf", "miscellanies"),
    "五灯会元": ("五燈會元", "國家圖書館（臺北）藏本（二十卷）", "NCL-08960_1.pdf", "miscellanies"),
    "警世通言": ("警世通言", "國家圖書館（臺北）藏本", "NCL-08631.pdf", "miscellanies"),
    "喻世明言": ("喻世明言", "明刊本（六冊）", "NAJDA-005-0006.pdf", "miscellanies"),
    "醒世恒言": ("醒世恆言", "明葉敬池刊本（四十卷，十六冊）", "NAJDA-005-0005.pdf", "miscellanies"),
}
# The lookups that turn made before its time ran out, in the order of the log; none of them saved anything.
LOGGED = ["site_state", *["search_wikimedia"] * 8, *["search_rare_catalog"] * 3, *["read_page"] * 8, *["search_wikimedia"] * 5,
          "read_page", "search_rare_catalog", *["read_page"] * 3, "search_wikimedia", "read_page"]


def said(*say, **more):
    return fish_bot.Act(say=say, react_to=None, react="", issue=False, **more)


def listed(*names, **more):
    return said("好", jobs=tuple(fish_bot.Job(name, f"挂上《{name}》") for name in names), **more)


class Purse(OpenPurse):
    left = 100.0

    def remaining(self):
        return self.left

    def short(self):
        return False

    def unasked(self, kind):
        return contextlib.nullcontext()


class Turns(FakeGemini):
    """Takes one prepared turn after another: what it saves first, and its answer or its error."""

    def __init__(self, *turns):
        super().__init__()
        self.prepared, self.facts, self.lines = list(turns), [], []
        self.purse = Purse()

    def act(self, *args, lookup=None, room_facts=None, trigger=None, **kwargs):
        self.facts.append(room_facts)
        self.lines.append(args[2][trigger]["body"])
        books, answer = self.prepared.pop(0)
        for book in books:
            lookup.run("submit_roadmap_iiif", json.dumps({"title": book, "url": f"{COMMONS}{book}.pdf"}))
        if isinstance(answer, BaseException):
            raise answer
        return answer


SAVED = said(job_state="saved")


def failing(reason=""):
    return [], said(job_state="failed", job_reason=reason)


class Room:
    """A bot in one room, with a roadmap that takes anything not on it yet."""

    def __init__(self, tmp_path, monkeypatch, *turns, model=None):
        self.path, self.monkeypatch = tmp_path, monkeypatch
        self.clock = fish_bot.now_ms()
        monkeypatch.setattr(fish_bot, "now_ms", lambda: self.clock)
        self.shelf, self.looked_up = [], []
        self.model = model or Turns(*turns)
        self.start()

    def start(self):
        self.bot, self.matrix, self.store = make_bot(self.path)
        self.bot.gemini = self.model
        self.bot.lookup = fish_bot.Lookup(None, None, self.store, owner="mkpoli", memory=False)
        self.monkeypatch.setattr(self.bot.lookup, "_run", self.run_tool)
        self.bot.active_rooms = {ROOM}

    def run_tool(self, name, args):
        if name != "submit_roadmap_iiif":
            self.looked_up.append(name)
            return {"results": []}
        if args["title"] in [book["title"] for book in self.shelf]:
            return {"ok": False, "status": "duplicate", "roadmap_url": "https://glyphatlas.org/roadmap"}
        self.shelf.append(args)
        return {"ok": True, "item": {"id": len(self.shelf)}, "roadmap_url": "https://glyphatlas.org/roadmap"}

    @property
    def titles(self):
        return [book["title"] for book in self.shelf]

    @property
    def said(self):
        return [content["body"] for _, content, *_ in self.matrix.sent if "body" in content]

    def call(self, body=REQUEST, event_id="$ask", sender="@reader:example"):
        self.clock += 1000
        line = event(body, event_id=event_id, sender=sender, ts=self.clock)
        self.bot.ingest(ROOM, line, backfilled=False)
        self.bot._take(ROOM, line, fish_bot.Call(mode="chat", prompt=body), sender)

    def go_on(self, rounds=1):
        for _ in range(rounds):
            self.clock += 200_000
            self.bot.run_jobs()

    def states(self, event_id="$ask"):
        return [job["state"] for job in self.store.jobs(event_id)]


@pytest.fixture
def room(tmp_path, monkeypatch):
    return lambda *turns, **more: Room(tmp_path, monkeypatch, *turns, **more)


class Logged(fish_bot.DeepSeek):
    """DeepSeek with the answers of the seven-book request: the list, then for each book some of the logged
    lookups and its submission, which was cut off once on the way."""

    def __init__(self, cut_off):
        super().__init__("key")
        self.purse = Purse()
        self.steps, self.sent, self.cut_off = {}, [], cut_off
        self.lookups = {name: LOGGED[index::len(BOOKS)] for index, name in enumerate(BOOKS)}

    def _post(self, body, *, timeout=None, kind="chat"):
        self.sent.append(body)
        shown = str(body["messages"][1]["content"])
        found = re.search(r'"this_job": \{"number": \d+, "name": "([^"]+)"', shown)
        if found is None:
            return self.answer({"say": "好的，七本都收到了", "jobs": [
                {"name": f"《{name}》", "task": f"挂进路线图：{book[1]}"} for name, book in BOOKS.items()]})
        name = found[1].strip("《》")
        step = self.steps[name] = self.steps.get(name, -1) + 1
        tools = self.lookups[name]
        if step < len(tools):
            return self.calls(tools[step], "{}")
        title, edition, file, stage = BOOKS[name]
        arguments = json.dumps({"title": title, "edition": edition, "url": COMMONS + file, "stage": stage}, ensure_ascii=False)
        if name == self.cut_off and step == len(tools):
            return self.calls("submit_roadmap_iiif", arguments[:60], stop="length")
        if step <= len(tools) + (name == self.cut_off):
            return self.calls("submit_roadmap_iiif", arguments)
        return self.answer({"say": "", "job_result": {"state": "saved"}})

    @staticmethod
    def answer(value):
        return {"choices": [{"finish_reason": "stop", "message": {"role": "assistant", "content": json.dumps(value, ensure_ascii=False)}}]}

    @staticmethod
    def calls(name, arguments, stop="tool_calls"):
        return {"choices": [{"finish_reason": stop, "message": {"role": "assistant", "content": "", "tool_calls": [
            {"id": "c", "type": "function", "function": {"name": name, "arguments": arguments}}]}}]}


def test_the_seven_books_are_saved_one_by_one_from_a_single_request(room):
    model = Logged(cut_off="喻世明言")
    here = room(model=Turns(([], fish_bot.ModelError("credits are depleted"))))
    here.model.act = lambda *args, **kwargs: (_ for _ in ()).throw(fish_bot.ModelError("credits are depleted"))
    here.bot.deepseek = model
    here.bot.lookup.specs = lambda: [{"name": name, "description": "", "parameters": {"type": "object", "properties": {}}}
                                     for name in sorted({*LOGGED, "submit_roadmap_iiif"})]
    here.call()
    assert here.titles == [] and here.looked_up == []
    assert len(here.said) == 1 and all(f"{number}. 《{name}》" in here.said[0] for number, name in enumerate(BOOKS, 1))
    for number, book in enumerate(BOOKS.values(), 1):
        here.go_on()
        assert here.titles[-1] == book[0] and len(here.titles) == number
    assert len(here.said) == 1
    here.go_on()
    assert sorted(here.looked_up) == sorted(LOGGED)
    assert len(here.said) == 2
    report = here.said[1]
    assert report.startswith("7 件都做完了")
    assert all(COMMONS + book[2] in report for book in BOOKS.values())
    assert report.count("https://glyphatlas.org/roadmap") == 1
    assert not any(fish_bot._asks_to_be_called([line]) for line in here.said)
    assert here.store.job_lists() == []


def test_the_first_item_is_saved_before_the_second_is_looked_at(room):
    here = room(([], listed("甲", "乙")), (["甲"], SAVED), (["乙"], SAVED))
    here.call()
    here.go_on(2)
    assert [facts["this_job"]["name"] for facts in here.model.facts[1:]] == ["甲", "乙"]
    assert here.model.lines == [REQUEST] * 3
    assert here.states() == ["done", "done"]


def test_a_restart_loses_no_job(room):
    here = room(([], listed("甲", "乙")), (["甲"], SystemExit(0)), ([], SAVED), (["乙"], SAVED))
    here.call()
    with pytest.raises(SystemExit):
        here.go_on()
    assert here.store.jobs("$ask")[0]["tries"] == 0
    here.start()
    here.go_on(3)
    assert "甲" in here.model.facts[2]["this_job"]["saved_already"][0]["title"]
    assert here.titles == ["甲", "乙"] and here.said[-1].startswith("2 件都做完了")


def test_a_failed_job_is_tried_twice_more_then_reported_with_its_reason(room, caplog):
    here = room(([], listed("甲", "乙")), failing("找不到书影"), (["乙"], SAVED), ([], fish_bot.ModelError("down")),
                failing("只有收费的影印本"))
    here.call()
    here.go_on(5)
    assert here.states() == ["failed", "done"] and not here.model.prepared
    assert here.model.facts[3]["this_job"]["last_try_failed_because"] == "找不到书影"
    assert "job given up after 3 tries: 1 of $ask" in caplog.text
    assert here.said[-1].splitlines()[0].startswith("做完了 1 件，有 1 件没做成")
    assert "1. 甲：只有收费的影印本" in here.said[-1]
    assert len(here.said) == 2


def test_a_claimed_save_without_a_write_does_not_count(room):
    here = room(([], listed("甲")), ([], SAVED), ([], SAVED), ([], SAVED))
    here.call()
    here.go_on(4)
    assert here.states() == ["failed"] and "没做成：甲：试了 3 次都断在半路" in here.said[-1] and "1. " not in here.said[-1]


def test_an_item_that_was_there_already_is_reported_as_such(room):
    here = room(([], listed("甲")), (["甲"], said(job_state="exists")))
    here.shelf.append({"title": "甲"})
    here.call()
    here.go_on(2)
    assert here.states() == ["exists"] and "做好了：甲：本来就有" in here.said[-1] and "1. " not in here.said[-1]


def test_someone_elses_question_goes_first(room):
    here = room(([], listed("甲", "乙")), (["甲"], SAVED), ([], said("在的")), (["乙"], SAVED))
    here.bot._call_pause = 6.0
    here.call()
    here.go_on()
    question = event("大肥鱼，在吗", event_id="$other", sender="@other:example", ts=here.clock)
    here.bot.ingest(ROOM, question, backfilled=False)
    here.bot._hold(ROOM, question, fish_bot.Call(mode="chat", prompt="在吗"), "@other:example")
    here.go_on(2)
    assert here.titles == ["甲"]
    here.bot.release(ROOM)
    assert here.said[-1] == "在的 🐳"
    here.go_on()
    assert here.titles == ["甲", "乙"]


def test_the_person_who_asked_changes_and_drops_what_is_waiting(room):
    here = room(([], listed("曹操集", "鹤林玉露", "五灯会元")),
                ([], said("好，改用《魏武帝集》，《五灯会元》不挂了",
                          jobs=(fish_bot.Job("魏武帝集", "直接用这个书名", 1), 2, fish_bot.Job("警世通言", "加上")))),
                (["魏武帝集"], SAVED), (["鹤林玉露"], SAVED), (["警世通言"], SAVED))
    here.call()
    here.call("大肥鱼，曹操集这个书目名字下掉，直接用魏武帝集，五灯会元不要了，加上警世通言", "$change")
    assert [row["state"] for row in here.model.facts[1]["job_list"]] == ["waiting"] * 3
    assert here.said[-1] == "好，改用《魏武帝集》，《五灯会元》不挂了 🐳"
    here.go_on(4)
    assert here.titles == ["魏武帝集", "鹤林玉露", "警世通言"]
    assert here.states() == ["done", "done", "cancelled", "done"] and "五灯会元" not in here.said[-1]


def test_calling_the_rest_off_reports_only_what_was_done(room):
    here = room(([], listed("甲", "乙")), (["甲"], SAVED), ([], said("好，不挂了", jobs=())))
    here.call()
    here.go_on()
    here.call("大肥鱼，剩下的算了", "$stop")
    here.go_on(2)
    assert here.titles == ["甲"] and here.said[-1].startswith("做好了：甲") and "1. " not in here.said[-1] and here.store.job_lists() == []


def test_two_people_have_lists_that_take_turns(room):
    here = room(([], listed("甲", "乙")), ([], listed("丙")), (["甲"], SAVED), (["丙"], SAVED), (["乙"], SAVED))
    here.call()
    here.call("大肥鱼，把丙挂上，还有别的", "$other", sender="@other:example")
    here.go_on(2)
    assert here.titles == ["甲", "丙"]


def test_a_request_takes_no_more_than_the_limit(room):
    here = room(([], listed(*(f"书{number}" for number in range(1, fish_bot.JOBS_MAX + 4)))))
    here.call()
    assert len(here.store.jobs("$ask")) == fish_bot.JOBS_MAX
    assert "一次最多收 200 件，后面这些没有收进来：书201，书202，书203" in here.said[0]


def test_jobs_wait_when_the_week_has_no_money_left(room):
    here = room(([], listed("甲")), ([], fish_bot.SpendError("the weekly budget is spent")), (["甲"], SAVED))
    here.call()
    here.model.purse.left = 0.0
    here.go_on()
    assert len(here.model.facts) == 1
    here.model.purse.left = 100.0
    here.clock += 1_000_000
    here.go_on()
    assert here.store.jobs("$ask")[0]["tries"] == 0
    here.clock += 1_000_000
    here.go_on()
    assert here.states() == ["done"]


def test_a_turn_that_runs_out_after_saving_leaves_the_rest_as_a_job(room):
    here = room((["甲"], said("先挂了甲，时间用完了，等您再叫本鲸一声")), (["乙"], SAVED))
    here.call()
    assert not fish_bot._asks_to_be_called(here.said) and "2. 这条请求里还没存好的部分" in here.said[0]
    here.go_on(2)
    assert here.titles == ["甲", "乙"] and here.said[-1].startswith("2 件都做完了")


def test_a_finished_answer_that_offers_more_is_posted_and_makes_no_job(room):
    answer = "千千结老师，这几种都有公开图像：字辨证篆 Commons 有六册。链接本鲸发主页，要看哪一本的细节再叫本鲸 🐳"
    here = room((["甲"], said(answer)))
    here.call("鱼，查查古今文字通释、字辨证篆、仓颉篇辑本以及补本、钦定音韵述微有哪些公开图像")
    assert here.said == [answer] and here.store.job_lists() == []


def test_a_turn_that_breaks_after_saving_does_not_save_again(room):
    here = room((["甲"], fish_bot.ModelError("timed out")), (["乙"], SAVED))
    here.call()
    assert here.store.db.execute("SELECT COUNT(*) FROM deferred").fetchone()[0] == 0
    here.go_on(2)
    assert here.titles == ["甲", "乙"]


def test_a_report_that_cannot_be_posted_is_posted_later(room, monkeypatch):
    here = room(([], listed("甲")), (["甲"], SAVED))
    here.call()
    here.go_on()
    post = here.bot._post
    here.bot._post = lambda *args, **kwargs: (_ for _ in ()).throw(fish_bot.MatrixError(502, "down"))
    with pytest.raises(fish_bot.MatrixError):
        here.go_on()
    here.bot._post = post
    here.go_on()
    assert here.said[-1].startswith("做好了：甲") and "1. " not in here.said[-1]
    assert "一共 1 件" not in here.said[0] and "一件一件做" not in here.said[0] and "1. " not in here.said[0]


def test_the_issue_desk_gets_the_request_after_the_jobs(room):
    here = room(([], listed("甲", feedback=True)), (["甲"], SAVED))
    told = []
    here.bot._notice = lambda room_id, event_id, prompt, **more: told.append((event_id, prompt))
    here.call("大肥鱼，那就继续挂吧，挂完了关掉 issue")
    here.go_on()
    assert told == []
    here.go_on()
    assert told[0][0] == "$ask" and "关掉 issue" in told[0][1] and "做好了：甲" in told[0][1]


@pytest.mark.parametrize(("value", "jobs"), [
    (None, None), ("七本", None), ([], ()), ([{"task": "x"}], None), ([True], None),
    ([2, {"number": 1, "name": "《魏武帝集》", "task": "改名"}, "乙"],
     (2, fish_bot.Job("《魏武帝集》", "改名", 1), fish_bot.Job("乙", "乙"))),
])
def test_reads_the_jobs_of_an_answer(value, jobs):
    assert fish_bot.parse_act(json.dumps({"say": "", "jobs": value}), 1, ()).jobs == jobs


@pytest.mark.parametrize(("line", "asks"), [
    ("等您再叫本鲸一声，本鲸就立刻补上", True), ("麻烦再叫本鲸一次就帮你挂上", True), ("please ping me once more", True),
    ("他说「再叫我一次」是什么意思？", False), ("這個字叫一聲調", False),
    ("链接本鲸发主页，要看哪一本的细节再叫本鲸 🐳", False), ("有別的想查再叫我一聲", False),
    ("Ping me again if you want more. If you want details, call me again", False), ("If you want details, call me again", False),
    ("时间用完了。要看剩下的两本，再叫本鲸一声", True), ("还没查完，想看结果再叫我一次", True),
    ("甲已挂上，其他两本再叫本鲸一声，本鲸就帮你挂上", True), ("想看乙的细节再叫本鲸一声，乙还没查完", True),
    ("If you want details, see the link. To save the second book, call me again.", True), ("四本都查完了，要看细节再叫本鲸", False),
    ("要看细节再叫本鲸。第二条还没存，再叫本鲸一声", True),
])
def test_knows_a_request_to_be_called_again(line, asks):
    assert fish_bot._asks_to_be_called([line]) is asks


def test_private_library_addresses_stay_out_of_the_report():
    entry = fish_bot._saved_entry("lib_create_record", {"title": "x"}, {"ok": True, "url": "https://library.glyphatlas.org/r/1"})
    assert entry["link"] == ""


def test_a_forgotten_person_leaves_no_jobs(room):
    here = room(([], listed("甲")), (["甲"], SAVED))
    here.call()
    here.go_on(2)
    assert here.states() == ["done"]
    here.store.forget_person("@reader:example")
    assert here.states() == []


def test_old_jobs_are_pruned_with_their_list(room):
    here = room(([], listed("甲")), (["甲"], SAVED), ([], listed("乙")))
    here.call()
    here.go_on(2)
    here.call("大肥鱼，把乙也挂上", "$next")
    here.store.prune(here.clock + 1)
    assert here.states() == [] and here.states("$next") == ["waiting"]


def test_a_later_request_is_done_from_its_own_message(room):
    here = room(([], listed("甲")), ([], said("好", jobs=(1, fish_bot.Job("乙", "挂上乙")), feedback=True)), (["甲"], SAVED), (["乙"], SAVED))
    here.call()
    here.store.set_job_desk("$ask", "draft", "$ask")
    here.call("大肥鱼，乙也挂上，书影在 https://example.org/scan", "$second")
    here.go_on(2)
    assert here.model.lines == [REQUEST, "大肥鱼，乙也挂上，书影在 https://example.org/scan"] * 2
    # A smaller wish does not replace the pull request asked for first.
    assert here.store.job_list("@reader:example", ROOM)["desk"] == "draft"


def test_a_person_has_one_list_in_each_room(room):
    here = room(([], listed("甲")))
    here.call()
    assert here.store.job_list("@reader:example", ROOM)["event_id"] == "$ask"
    assert here.store.job_list("@reader:example", "!other:example") is None


@pytest.mark.parametrize("jobs", [(), (fish_bot.Job("乙", "挂上乙", 1),)])
def test_missed_calls_of_several_people_change_nobodys_list(room, jobs):
    here = room(([], listed("甲")), ([], said("好", jobs=jobs)))
    here.call()
    here.clock += 1000
    here.bot.ingest(ROOM, event("大肥鱼，早", event_id="$late", sender="@reader:example", ts=here.clock), backfilled=False)
    here.bot.turn(ROOM, "$late", task="catchup", asked=[("@other:example", "大肥鱼，单子不要了"), ("@reader:example", "大肥鱼，早")])
    assert "job_list" not in here.model.facts[1]
    assert here.states() == ["waiting"] * (1 + len(jobs)) and here.store.jobs("$ask")[0]["name"] == "甲"


def test_a_catch_up_that_breaks_after_saving_does_not_save_again(room):
    here = room((["甲"], fish_bot.ModelError("timed out")), (["乙"], SAVED))
    here.clock += 1000
    here.bot.ingest(ROOM, event("大肥鱼，把甲和乙挂上", event_id="$ask", sender="@reader:example", ts=here.clock), backfilled=False)
    here.store.defer("$ask", ROOM, "@reader:example", 0)
    here.bot.catch_up()
    assert here.titles == ["甲"] and here.store.db.execute("SELECT COUNT(*) FROM deferred").fetchone()[0] == 0
    here.go_on(2)
    assert here.titles == ["甲", "乙"]


def test_what_was_saved_before_every_try_broke_off_is_not_called_missing(room):
    broken = fish_bot.ModelError("down")
    here = room(([], listed("甲")), (["甲"], broken), ([], broken), ([], broken))
    here.call()
    here.go_on(5)
    assert here.states() == ["done"]


def test_a_job_called_failed_is_not_done_by_what_it_saved_before(room):
    here = room(([], listed("甲")), (["错的版本"], said(job_state="failed", job_reason="版本不对")), ([], said("还在找")), ([], said("还在找")))
    here.call()
    here.go_on(5)
    assert here.states() == ["failed"] and "没做成：甲：版本不对 " + COMMONS + "错的版本.pdf" in here.said[-1] and "1. " not in here.said[-1]


def test_every_job_waits_when_there_is_no_money(room):
    here = room(([], listed("甲", "乙", "丙")))
    here.call()
    here.model.purse.left = 0.0
    here.go_on()
    assert here.bot._next_job() is None


def test_the_line_of_an_open_list_is_not_pruned(room):
    here = room(([], listed("甲")), (["甲"], SAVED))
    here.call()
    here.store.prune(here.clock + 1)
    here.go_on(2)
    assert here.states() == ["done"]


def test_links_of_saved_things_are_the_ones_that_may_be_shown():
    link = lambda tool, args, result: fish_bot._saved_entry(tool, args, result)["link"]
    source = "https://example.org/book.pdf"
    issue = "https://github.com/mkpoli/glyph-atlas/issues/1"
    assert link("queue_bookget", {"url": source}, {"ok": True, "html_url": issue}) == issue
    assert link("submit_roadmap_iiif", {"url": source}, {"ok": True}) == source
    assert link("submit_roadmap_iiif", {"url": source + "?X-Amz-Signature=abc"}, {"ok": True}) == ""
    assert link("rare_set_hidden", {"code": "R+1234"}, {"ok": True}) == ""
    assert fish_bot._saves("lib_check_wanted")


def test_a_turn_that_saved_does_not_start_over_without_its_pictures(room, monkeypatch):
    here = room(([], said("好")))
    lookup = here.bot.lookup
    lookup.saved = [{"title": "甲", "tool": "submit_roadmap_iiif", "link": "", "page": "", "result": ""}]
    asked = []

    def post(body, **_):
        asked.append(body)
        raise fish_bot.ModelError("Gemini answered 400: invalid image", status=400)

    model = paid_gemini("key")
    monkeypatch.setattr(model, "_post", post)
    lookup.offer_compendium = False
    with pytest.raises(fish_bot.ModelError):
        model.act("Room", "", [message_row("[image] x.png")], {}, task="called", trigger=0, bot_user_id="@fish:example",
                  images=[(0, "data:image/png;base64,AA")], lookup=lookup)
    assert len(asked) == 1


# Lines the bot has posted, without the names of members.
@pytest.mark.parametrize("line", [
    "好～那本鲸就照这样办，老师有事再喊我一声 🐳", "好喔，那本鯨就先躺平休息了～需要的時候再喊我一聲就好 🐳",
    "凡例譜系那邊還有得補，看到怪例再叫我。", "這些我轉給維護者，要正式開 issue 追蹤就再叫我一聲🐳",
    "宫内厅的金州本还没列进去。要收的话你在 roadmap 页提一下，或者再叫我一声我来开 issue～", "那得另開一條，再叫我一聲就好🐳",
    "記到 #1706 裡了～要切圖的時候再喊我一聲就好🐳", "等入库排上你再叫我看。", "补好的那几条本鲸就不动了，等老师看到了再叫本鲸 🐳",
    "这个 ID 本鲸已经替您记下来，等传满 100% 您再喊一声就好 🐳", "站上没有这个字的记录，要看别的字再叫本鲸 🐳",
    "要看哪本的细节再叫我一声，我来得及的话就帮您查。", "珍字集覽還沒有收錄這個字，有需要再叫本鯨 🐳",
    "All four have scans. Call me again any time you want a closer look.", "Whenever you need more, ping me again!",
])
def test_an_ordinary_closing_line_is_no_unfinished_work(line):
    assert not fish_bot._asks_to_be_called([line])


@pytest.mark.parametrize("line", [
    "這輪我改不動，你再叫我一次，我就把框重切。", "這次我手上沒帶收錄的工具，你再喊我一聲「大肥魚，把它加進珍字集覽」。",
    "这一轮只能先介绍到这儿，等您再叫本鲸一声，本鲸就把版本挑好挂进路线图～ 🐳", "麻烦您再叫本鲸一次，我这回一定真的建好 🐳",
    "這一輪時間到頭了還沒掛上去，您再叫本鯨一聲就補 🐳", "您再叫本鲸一声，本鲸马上把《崇玄历》按史志补挂上去。",
    "还没挂上去～再叫本鲸一声。", "这个需要分两步，您再叫本鲸一声，本鲸就把乙挂上。", "這四部只來得及掛上，您再叫本鯨一聲。",
    "这轮手里只有查看的工具，没有新建和修改记录的工具。您再叫本鲸一声，本鲸就照您说的拆：R+0E06 只留一条出处。",
])
def test_a_line_that_leaves_work_is_known(line):
    assert fish_bot._asks_to_be_called([line])


@pytest.mark.parametrize("lang, msg, expected_fragment", [
    ("zh-Hant", "大肥魚，把這條改一下", "收到，本鯨現在就處理「R+20B0 出處改為 IRG WS2024 頁」"),
    ("zh-Hans", "大肥鱼，把这条改一下", "收到，本鲸现在就处理「R+20B0 出處改為 IRG WS2024 頁」"),
    ("en", "Big Fat Fish, update this", "Got it, I'll handle R+20B0 出處改為 IRG WS2024 頁 now"),
    ("ja", "大肥魚、これを直して", "承知しました、「R+20B0 出處改為 IRG WS2024 頁」をこれから進めて"),
    ("ko", "대비어, 이거 고쳐 줘", "알겠어요, 「R+20B0 出處改為 IRG WS2024 頁」 바로 처리해서"),
    ("vi", "Big Fat Fish, update this", "Đã nhận, mình xử lý 「R+20B0 出處改為 IRG WS2024 頁」 ngay"),
])
def test_single_item_take_jobs_avoids_batch_wrapper_all_locales(room, monkeypatch, lang, msg, expected_fragment):
    here = room(([], listed("R+20B0 出處改為 IRG WS2024 頁")))
    monkeypatch.setattr(here.bot, "_language", lambda *_, **__: lang)
    here.call(msg)
    assert expected_fragment in here.said[0]
    assert "一共 1 件" not in here.said[0] and "一件一件做" not in here.said[0] and "1. " not in here.said[0]
    assert "1 in all" not in here.said[0] and "全部で1件" not in here.said[0] and "모두 1건" not in here.said[0] and "tổng cộng 1" not in here.said[0]


def test_two_item_take_jobs_keeps_numbered_batch_wrapper(room):
    here = room(([], listed("甲", "乙")))
    here.call()
    assert "一共 2 件" in here.said[0] and "1. 甲" in here.said[0] and "2. 乙" in here.said[0]
