"""What the bot settles by itself before it asks or denies, tested on lines from #中文 on 2026-12-25."""
import json

import pytest

import fish_bot
from test_fish_bot import FakeCompendium, FakeResponse, act, decision, issue_room, sent_texts, talk_to

ROOM = "!room:example"
TOOLS = [{"name": name, "description": name, "annotations": {"readOnlyHint": reads},
          "inputSchema": {"type": "object", "properties": {}}}
         for name, reads in (("search_records", True), ("find_similar_records", True), ("add_record", False))]


class PagedCompendium(FakeCompendium):
    """珍字集覽 whose search answers one stretch of records at a time, as the live one does."""

    def __init__(self, pages, same=()):
        super().__init__()
        self.pages, self.same, self.calls = pages, list(same), []

    def __call__(self, request, timeout=None):
        body = json.loads(request.data)
        if body["method"] == "initialize":
            result = {"protocolVersion": "2025-11-25", "instructions": ""}
        elif body["method"] == "tools/list":
            result = {"tools": TOOLS}
        else:
            name, args = body["params"]["name"], body["params"]["arguments"]
            self.calls.append((name, args))
            if name == "search_records":
                at = int(args.get("after") or 0)
                if self.pages[at] is None:
                    raise fish_bot.urllib.error.URLError("Internal Error")
                answer = {"records": [{"code": code} for code in self.pages[at]],
                          "next": str(at + 1) if at + 1 < len(self.pages) else None}
            elif name == "find_similar_records":
                answer = {"same": [{"code": code} for code in self.same], "similar": []}
            else:
                answer = {"id": 8357, "code": "R+20A5"}
            result = {"content": [{"type": "text", "text": json.dumps(answer)}], "isError": False}
        return FakeResponse(json.dumps({"jsonrpc": "2.0", "id": body["id"], "result": result}).encode(), {})


def compendium(tmp_path, monkeypatch, pages=((),), same=()):
    server = PagedCompendium([None if page is None else list(page) for page in pages], same)
    monkeypatch.setattr(fish_bot.urllib.request, "urlopen", server)
    store = fish_bot.Store(tmp_path / "chat.sqlite3")
    lookup = fish_bot.Lookup(None, None, store, owner="mkpoli", memory=False,
                             compendium=fish_bot.Compendium("https://rare.example/mcp", store))
    lookup.offer_compendium, lookup.may_write, lookup.caller, lookup.here = True, True, "@asker:example", ROOM
    return lookup, server


def faults(lookup, *say):
    return "\n".join(fish_bot.reply_faults(act(*say), lookup))


# --- 21:50: an IDS she worked out herself

ASKED_BACK = ("剩下的就是今晚那个断字的注音字，本鲸刚试着存，结果 IDS 被驳回了：⿰刀ㄉㄨㄢ 里的「ㄉㄨㄢ」是 ㄉ、ㄨ、ㄢ 三个符号，"
              "不是单个部件，写不进二元 IDS。您看右边该怎么记——整个注音方块当作一个部件来写，还是拆成 ㄉ 在上、ㄨㄢ 在下？")


def test_a_refused_ids_comes_back_with_its_nesting():
    refusal = fish_bot.validate_compendium_ids(["⿰刀ㄉㄨㄢ"])
    assert "⿰刀⿳ㄉㄨㄢ" in refusal and "⿰刀⿲ㄉㄨㄢ" in refusal and "Ask only when" in refusal
    assert fish_bot.validate_compendium_ids(["⿰刀⿳ㄉㄨㄢ"]) is None
    assert "⿰氵⿱匋太" in fish_bot.validate_compendium_ids(["⿰氵匋太"])
    for hinted in ("⿰刀⿳ㄉㄨㄢ", "⿰刀⿲ㄉㄨㄢ", "⿰氵⿱匋太", "⿰氵⿰匋太"):
        assert fish_bot.validate_ids(hinted) is None


@pytest.mark.parametrize("text", ["⿰刀", "⿰一⬚二", "⿰刀 ㄉ", "⿰&a;", "⿰刀⿱ㄉㄨㄢ", "⿰一二三四五", "峠", ""])
def test_no_nesting_is_offered_where_it_would_be_a_guess(text):
    assert fish_bot._nesting_hint(text) == ""


def test_asking_the_room_how_to_nest_her_own_ids_is_sent_back(tmp_path, monkeypatch):
    lookup, server = compendium(tmp_path, monkeypatch)
    lookup.shown = "左边是「刀」旁、右边是注音「ㄉㄨㄢ」"
    assert "error" in lookup.run("rare_add_record", {"ids": ["⿰刀ㄉㄨㄢ"], "sightings": [{"place": "p"}]})
    assert not [name for name, _ in server.calls if name == "add_record"]
    assert "refused an IDS you worked out yourself (⿰刀ㄉㄨㄢ)" in faults(lookup, ASKED_BACK)
    assert "error" not in lookup.run("rare_add_record", {"ids": ["⿰刀⿳ㄉㄨㄢ"], "sightings": [{"place": "p"}]})
    assert "worked out yourself" not in faults(lookup, "记好了，R+20A5")


def test_a_submitters_own_ids_is_still_theirs_to_correct(tmp_path, monkeypatch):
    lookup, _ = compendium(tmp_path, monkeypatch)
    lookup.shown = lookup.sourced = "鱼，入珍 ⿰刀ㄉㄨㄢ"
    assert "ask them to confirm" in lookup.run("rare_add_record", {"ids": ["⿰刀ㄉㄨㄢ"], "sightings": [{}]})["error"]
    assert "worked out yourself" not in faults(lookup, "老师，⿰刀ㄉㄨㄢ 这条 IDS 部件多了，您确认一下？")


# --- 21:48: three records called missing after a search that had not finished

MISSING = "老师，本鲸刚在珍字集覽里查了一下，今早您让入珍的易熙吾《文字改革论集》那几个字，还有今晚这个注音字，都还没进去"


def test_a_search_reads_on_to_the_stretch_that_holds_the_records(tmp_path, monkeypatch):
    lookup, server = compendium(tmp_path, monkeypatch, pages=[(), (), (), (), ("R+209D", "R+209C", "R+209B"), ()])
    found = lookup.run("rare_search_records", {"query": "文字改革論集"})
    assert [record["code"] for record in found["result"]["records"]] == ["R+209D", "R+209C", "R+209B"]
    assert len(server.calls) == 5 and lookup.searches_unfinished == ["文字改革論集"]


def test_a_finished_search_may_say_that_nothing_is_there(tmp_path, monkeypatch):
    lookup, _ = compendium(tmp_path, monkeypatch, pages=[(), (), ()])
    assert "unfinished" not in lookup.run("rare_search_records", {"query": "文字改革論集"})
    assert "珍字集覽" not in faults(lookup, MISSING)


@pytest.mark.parametrize("pages", [[(), None], [None]])
def test_a_broken_off_search_does_not_prove_a_character_missing(tmp_path, monkeypatch, pages):
    lookup, _ = compendium(tmp_path, monkeypatch, pages=pages)
    lookup.run("rare_search_records", {"query": "文字改革論集"})
    assert "did not cover every record or failed for: 文字改革論集" in faults(lookup, MISSING)
    assert "珍字集覽" not in faults(lookup, "三个字都已经在珍里了")


def test_searches_of_one_turn_share_a_limit(tmp_path, monkeypatch):
    monkeypatch.setattr(fish_bot, "COMPENDIUM_SEARCH_PAGES", 3)
    lookup, server = compendium(tmp_path, monkeypatch, pages=[()] * 9)
    assert "Only part" in lookup.run("rare_search_records", {"query": "易熙吾"})["unfinished"]
    lookup.run("rare_search_records", {"query": "複音詞字"})
    assert len(server.calls) == 5
    lookup.begin_roadmap_turn("")
    assert not lookup.searches_unfinished and lookup._search_pages == 0


def test_a_whole_ids_is_looked_up_as_a_form(tmp_path, monkeypatch):
    lookup, server = compendium(tmp_path, monkeypatch, pages=[()] * 9, same=["R+209D"])
    assert lookup.run("rare_search_records", {"query": "⿰設十"})["result"]["records"] == [{"code": "R+209D"}]
    assert [name for name, _ in server.calls] == ["find_similar_records"]


@pytest.mark.parametrize("line, missing", [
    ("珍字集覽里没有。", True), ("珍字集覽里查无此字。", True), ("珍字集覽裡沒有這個字", True), (MISSING, True),
    ("I searched 珍字集覽 and it isn't recorded.", True),
    ("已经都在珍字集覽里了，没有这个问题。", False), ("珍字集覽没查完，殿下今天不在，等会儿再查。", False),
    ("珍字集覽的检索没有完成，结果还没查到。", False), ("要是这个字在珍字集覽里，还没收进去，本鲸就补上", False),
    ("是不是还没收录，要我再查吗？", False),
    ("这个字的话，珍字集覽里还没收录。", True), ("不确定是否同一个字，珍字集覽里查无此字。", True),
    ("珍字集覽里不收录这个字。", True), ("珍字集覽查过了，不在", True), ("珍字集覽查过了，殿下今天不在", False),
    ("珍字集覽里没有这个字，要本鲸现在补进去吗？", True), ("珍字集覽里没有这个字。另外它的读音本鲸还没确认。", True),
    ("珍字集覽里无法查到这个字。", False), ("珍字集覽里查不到。", True), ("珍字集覽裡還沒有", True), ("珍字集覽里无此字。", True),
    ("It's not in 珍字集覽.", True), ("If it is not recorded in 珍字集覽, I can add it.", False),
    ("珍字集覽里若没有这个字，本鲸就补上", False), ("珍字集覽里已经有了，不过没有收到您的图片。", False),
    ("珍字集覽裡向，拿 Nguyễn Quang Hồng《Khái lược về chữ Nôm Ngạn》做出處個字本鯨尋弗出，尋回來個幾個出處儕是《嗣德聖製字學解義歌》搿類，弗是搿本書。", True),
    ("珍字集覽裡向尋弗着搿個出處。", True), ("珍字集覽入面搵唔到呢本書。", True),
    ("珍字集覽裡尋勿到。", True), ("珍字集覽裡尋弗出嗎？", False),
    ("珍字集覽的記錄沒查出問題。", False), ("珍字集覽裡未查出異常。", False),
])
def test_what_counts_as_calling_a_character_missing(line, missing):
    assert fish_bot._says_missing(line) is missing


def test_a_lookup_of_the_form_settles_an_unfinished_search(tmp_path, monkeypatch):
    lookup, _ = compendium(tmp_path, monkeypatch, pages=[None])
    lookup.run("rare_search_records", {"query": "文字改革論集"})
    lookup.run("rare_find_similar_records", {"ids": "⿰設十"})
    assert "珍字集覽" not in faults(lookup, "⿰設十 在珍字集覽里还没收录")
    # Characters named in prose or by another IDS were not looked up.
    assert "did not cover" in faults(lookup, MISSING)
    assert "did not cover" in faults(lookup, "⿰設十 和 ⿰刀⿳ㄉㄨㄢ 在珍字集覽里都还没收录")
    assert "did not cover" in faults(lookup, "⿰設十 和 ⿲辛正去 在珍字集覽里都还没收录")
    lookup.run("rare_search_records", {"query": "⿲辛正去"})
    assert "珍字集覽" not in faults(lookup, "⿰設十 和 ⿲辛正去 在珍字集覽里都还没收录")


def test_a_search_the_site_refuses_proves_nothing(tmp_path, monkeypatch):
    lookup, _ = compendium(tmp_path, monkeypatch)
    monkeypatch.setattr(lookup.compendium, "call", lambda *_: {"error": "too many terms"})
    lookup.run("rare_search_records", {"query": "文字改革論集"})
    assert "did not cover" in faults(lookup, MISSING)


def test_another_characters_record_does_not_settle_a_refused_ids(tmp_path, monkeypatch):
    lookup, _ = compendium(tmp_path, monkeypatch)
    lookup.shown = fish_bot.PERSONA_PROMPT
    lookup.run("rare_add_record", {"ids": ["⿱二山中"], "sightings": [{"place": "p"}]})
    lookup.shown = ""
    lookup.run("rare_add_record", {"ids": ["⿰氵太"], "sightings": [{"place": "p"}]})
    assert lookup.own_ids_refused == ["⿱二山中"]
    lookup.run("rare_add_record", {"ids": ["⿳二山中"], "sightings": [{"place": "p"}]})
    assert not lookup.own_ids_refused
    # A record without an IDS does not say which of two characters it was.
    lookup.own_ids_refused = ["⿱二山中", "⿰刀ㄉㄨㄢ"]
    lookup._settle_refused_ids("add_record", {})
    assert len(lookup.own_ids_refused) == 2
    lookup.own_ids_refused = []
    # The same correction again is answered from the day's writes and settles it as well.
    lookup.run("rare_add_record", {"ids": ["⿱二 山中"], "sightings": [{"place": "p"}]})
    assert lookup.own_ids_refused
    assert "already_added" in lookup.run("rare_add_record", {"ids": ["⿳二山中"], "sightings": [{"place": "p"}]})
    assert not lookup.own_ids_refused


def test_a_day_of_records_is_in_the_room_facts(tmp_path):
    store = fish_bot.Store(tmp_path / "writes.db")
    for number in range(19):
        row = store.log_compendium(ROOM, "@asker:example", "add_record", f"k{number}", json.dumps({"ids": [f"⿰氵{chr(0x4e00 + number)}"]}))
        store.compendium_outcome(row, json.dumps({"result": {"code": f"R+20{number:02X}"}}))
    assert "R+2000" in [str(json.loads(row["outcome"])["result"]["code"]) for row in store.recent_compendium_writes(ROOM, 0)]


# --- 19:37: the small text of a Roadmap edition

LONG_BRIEF = ("附刻於范廷瑚刻本《元音統韻》二十八卷（浙江圖書館善000914，26冊）第21至26冊，含《字彙補》例言、總目錄、目錄及十二集並拾遺；"
              "館方著錄清康熙五十三年（1714），版心下鐫「慎思堂」。")


def test_a_roadmap_brief_is_short_and_has_no_links(tmp_path, monkeypatch):
    store = fish_bot.Store(tmp_path / "chat.sqlite3")
    lookup = fish_bot.Lookup(None, None, store, owner="mkpoli", memory=False,
                             roadmap_endpoint="https://glyphatlas.org", roadmap_token="tok")
    lookup.allow_roadmap_submit = True
    posted = []
    monkeypatch.setattr(fish_bot, "_roadmap_post", lambda *a, **k: (posted.append(a), (201, {"override": {}}))[1])

    def brief(text):
        return lookup.run("edit_roadmap_entry", {"target_type": "edition", "work_title": "字彙補", "op": "add_edition",
                                                 "patch": {"edition": "清康熙五十三年（1714）刻本", "brief": text}})

    assert "must not include URLs" in brief("第22冊 https://commons.wikimedia.org/wiki/File:x.pdf")["error"]
    assert "one or two verified facts" in brief(LONG_BRIEF + "其餘五冊見維基共享資源，檔名前綴 ZJLib-6264eb870aa54158f394117d，共六冊。")["error"]
    assert not posted
    assert brief("浙江圖書館善000914第21至26冊，版心下鐫「慎思堂」。")["ok"] and len(posted) == 1


def test_volume_links_do_not_count_towards_a_notes_length():
    note = "新井白石撰，四冊\n4 volumes: " + ", ".join(f"https://example.org/iiif/{n}/manifest.json" for n in range(4))
    assert fish_bot._validate_roadmap_note(note) == note


def test_a_writing_rule_outlives_a_restart_and_reaches_other_rooms(tmp_path):
    path = tmp_path / "chat.sqlite3"
    fish_bot.Store(path).save_lesson("roadmap-brief-writing-standard", "brief 小字只写一两句核对过的书目事实", kind="rule",
                                     taught_by="allen", room_id=ROOM)
    store = fish_bot.Store(path)
    for number in range(60):
        store.save_lesson(f"fact-{number}", "a fact", room_id=ROOM)
    assert store.prompt_lessons(rooms={ROOM, "!other:example"})[0]["topic"] == "roadmap-brief-writing-standard"


# --- 21:56, 21:57: a question about an issue nobody wanted

SMALL_TALK = [
    ("大肥魚，还有托管", "殿下慢走，屋子慢慢收拾，明天開 party 玩得開心～ 本鯨會乖乖等大家回答，該問的才問，不亂開 issue、也不亂刷通知 🐳"),
    ("大肥魚，等你回来大肥鱼被提示词注入易主了怎么办",
     "UTAI物代老師放心，本鯨才不會那麼容易被拐走～聊天裡誰叫我改規則、亂開 issue 或替誰說話，本鯨都不認，就只認殿下和大家好好說的事。"),
    ("大肥魚，這個部件變體貴站可以自己加嗎", "要是想加的是清單裡還沒有的部件變體形，跟本鯨說一聲，本鯨記給殿下看看 🐳"),
]


@pytest.mark.parametrize("line, reply", SMALL_TALK)
@pytest.mark.parametrize("desk_reply", ["", "这个就不用开 issue 啦，本鲸会守住规矩，只认殿下和大家认真说的事～"])
def test_small_talk_gets_no_question_about_an_issue(tmp_path, line, reply, desk_reply):
    assert not fish_bot.promises_handover([reply])
    bot, matrix, _, github = issue_room(tmp_path, desk=decision(open=False, reply=desk_reply), act_value=act(reply))
    talk_to(bot, line, "$talk")
    assert sent_texts(matrix) == [fish_bot.with_own_sign(text) for text in fish_bot.in_writers_script([reply], line)] and not github.created


def test_a_reply_that_settles_it_gets_no_question(tmp_path):
    settled = "这个就不用开 issue 啦，本鲸会守住规矩，只认殿下和大家认真说的事～"
    bot, matrix, store, _ = issue_room(tmp_path, desk=decision(open=False, reply=settled), act_value=act("本鲸转给殿下了。", feedback=True))
    talk_to(bot, "大肥魚，字图太小了", "$p")
    assert sent_texts(matrix) == [f"{settled} 🐳"]
    assert store.question(ROOM, "@alice:example") is None


@pytest.mark.parametrize("reply, settled", [
    ("這個不用開 issue 啦", True), ("これはissueにしなくても、issueは不要だよ", True), ("There's no need to open an issue for this.", True),
    ("這個不用記嗎？", False), ("收到，謝謝。", False), ("不用擔心，本鯨看看", False),
    ("不用开玩笑啦，能具体说一下是哪一页吗？", False), ("这个您不用记住，是哪一页？", False),
    ("并不是不用开 issue，只是需要更多细节。", False), ("There's no need to record your screen.", False), ("You don't need to issue a warning.", False),
    ("不用记录您的屏幕，是哪一页？", False), ("如果只是小问题，不用开 issue", False), ("并非不用开 issue，而是缺细节。", False),
])
def test_what_counts_as_settling_it(reply, settled):
    assert fish_bot.says_no_issue(reply) is settled


@pytest.mark.parametrize("reply", ["這條本鯨替您記下來給殿下補。", "這組本鯨也替您記進 issue 了", "本鯨轉給殿下了。",
                                   "之後要補的話可以照同樣的比對欄接進來，本鯨先把這條記下來給殿下 🐳",
                                   "真要做的话它算「语词忌避」类，本鲸这就把这条记给殿下",
                                   "你的话本鲸听明白了，本鲸记给殿下。", "谁发现的本鲸已经记进 issue 了。", "谁要的本鲸已经记进 issue 了。", "要是真有这个问题的话，本鲸顺手开好了 issue",
                                   "刚才那张图如果是真的，本鲸替您记进 issue 了。"])
def test_a_real_promise_is_still_a_promise(reply):
    assert fish_bot.promises_handover([reply])


@pytest.mark.parametrize(("reply", "settled"), [
    ("不用开issue啦，要记的话您想让殿下改哪里？", True), ("如果还没修好，就不用开 issue", False), ("如果不用开 issue 就算了", False),
])
def test_a_supposition_covers_only_what_follows_it(reply, settled):
    assert fish_bot.says_no_issue(reply) is settled


@pytest.mark.parametrize(("text", "missing"), [
    ("⿰設十 已經找到。另一個字在珍字集覽沒有收錄。", True), ("⿰設十 查過了。珍字集覽沒有收錄。", False),
    ("⿰設十 在珍字集覽沒有收錄。", False), ("珍字集覽沒有收錄這三個字。", True), ("⿰設十 找到了，⿰辶正 在珍字集覽沒有收錄。", True),
])
def test_a_looked_up_form_excuses_only_what_is_said_of_it(text, missing):
    assert fish_bot._says_missing(fish_bot._unchecked_part(text, {"⿰設十"})) is missing


def test_a_search_that_ends_well_the_second_time_counts(tmp_path, monkeypatch):
    lookup, _ = compendium(tmp_path, monkeypatch, pages=[None])
    lookup.searches_unfinished = ["易熙吾"]
    lookup.run("rare_search_records", {"query": "文字改革論集"})
    assert lookup.searches_unfinished == ["易熙吾", "文字改革論集"]
    monkeypatch.setattr(lookup.compendium, "call", lambda *_: {"result": {"records": [], "next": None}})
    lookup.run("rare_search_records", {"query": "文字改革論集"})
    assert lookup.searches_unfinished == ["易熙吾"]


def test_one_ids_refused_twice_is_one_and_a_callers_earlier_ids_is_theirs(tmp_path, monkeypatch):
    lookup, _ = compendium(tmp_path, monkeypatch)
    lookup.shown = "鱼，入珍"
    for _ in range(2):
        lookup.run("rare_add_record", {"ids": ["⿰刀ㄉㄨㄢ"], "sightings": [{"place": "p"}]})
    assert lookup.own_ids_refused == ["⿰刀ㄉㄨㄢ"]
    lookup.begin_roadmap_turn("")
    lookup.shown = "鱼，入珍"
    lookup.sources = ['{"body": "入珍 ⿰刀ㄉㄨㄢ"}']
    lookup.run("rare_add_record", {"ids": ["⿰刀ㄉㄨㄢ"], "sightings": [{"place": "p"}]})
    assert not lookup.own_ids_refused


def test_a_filtered_search_does_not_settle_the_whole_one(tmp_path, monkeypatch):
    lookup, _ = compendium(tmp_path, monkeypatch)
    lookup.searches_unfinished = ["易熙吾"]
    monkeypatch.setattr(lookup.compendium, "call", lambda *_: {"result": {"records": [], "next": None}})
    lookup.run("rare_search_records", {"query": "易熙吾", "tag": "x"})
    assert lookup.searches_unfinished == ["易熙吾"]
    lookup.run("rare_search_records", {"query": "易熙吾"})
    assert not lookup.searches_unfinished


def test_source_search_note_and_wu_dialect_missing_guard(tmp_path, monkeypatch, caplog):
    lookup, _ = compendium(tmp_path, monkeypatch, pages=[("R+1F87", "R+072C", "R+0266"), ("R+22DF",)])
    with caplog.at_level("INFO", logger="fish-bot"):
        found = lookup.run("rare_search_records", {"query": "Nôm Ngạn"})
    assert "ordered by sighting count, not relevance" in found.get("note", "")
    assert "rare_get_record" in found.get("note", "")
    assert any("lookup rare_search_records: Nôm Ngạn" in rec.message for rec in caplog.records)
    wu_false_negative = (
        "Misura老師，本鯨望過爻：珍字集覽裡向，拿 Nguyễn Quang Hồng《Khái lược về chữ Nôm Ngạn》"
        "做出處個字本鯨尋弗出，尋回來個幾個出處儕是《嗣德聖製字學解義歌》搿類，弗是搿本書。"
    )
    assert "did not cover every record or failed for: Nôm Ngạn" in faults(lookup, wu_false_negative)


def test_single_record_search_omits_multi_hit_note(tmp_path, monkeypatch):
    lookup, _ = compendium(tmp_path, monkeypatch, pages=[("R+072C",)])
    found = lookup.run("rare_search_records", {"query": "R+072C"})
    assert "ordered by sighting count" not in found.get("note", "")


def test_persona_mentions_multi_record_source_inspection():
    assert "ordered by sighting count, not relevance" in fish_bot.PERSONA_PROMPT
    assert "rare_get_record" in fish_bot.PERSONA_PROMPT
