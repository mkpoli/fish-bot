"""「let it 私信 to me thru message-hub」: a member's matter goes to 殿下 in private, and "told" is said once it has arrived."""

import json

import pytest

import fish_bot
from test_fish_bot import ROOM, USER, FakeMatrix, act, make_bot, sent_texts

MEMBER = "@reader:example"
OTHER = "@writer:example"
WHAT = "成員想請殿下看一下首頁的介紹文字，覺得第二段容易誤會。"


class Account(FakeMatrix):
    """The room, and the account's own data with the computer that sends what stands there."""

    def __init__(self):
        super().__init__()
        self.data, self.on, self.written = {}, True, []

    def set_account_data(self, user_id, kind, content):
        assert user_id == USER
        self.data[kind] = json.loads(json.dumps(content))
        self.written.append(self.data[kind])
        if self.on:
            self.arrive()

    def account_data(self, user_id, kind):
        return self.data.get(kind, {})

    def arrive(self, state="sent"):
        items = self.data[fish_bot.TELL_KEY]["items"]
        self.data[fish_bot.TOLD_KEY] = {"at": 1, "items": {item["id"]: {"version": item["version"], "state": state, "at": 1} for item in items}}


class Room:
    def __init__(self, tmp_path, monkeypatch):
        self.now, self.pauses, self.count = 1_798_500_000_000, [], 0
        monkeypatch.setattr(fish_bot, "now_ms", lambda: self.now)
        monkeypatch.setattr(fish_bot.time, "sleep", self.pauses.append)
        monkeypatch.setattr(fish_bot, "agents_may_answer", lambda now: True)
        self.matrix = Account()
        config = fish_bot.Config(user_id=USER, display_name="大肥魚", tell_dianxia=True)
        self.bot, _, self.store = make_bot(tmp_path, matrix=self.matrix, config=config)
        self.bot.active_rooms.add(ROOM)
        self.lookup = self.bot.lookup = fish_bot.Lookup(self.bot.gemini, None, self.store, owner="mkpoli")
        self.lookup.tells = self.tells = fish_bot.Tells(self.store, self.matrix, USER)
        self.lookup.language = self.bot._language
        self.lookup.allow_roadmap_submit, self.lookup.here = True, ROOM

    def tell(self, line="魚，跟殿下說一下首頁第二段容易誤會", sender=MEMBER, what=WHAT, wanted="看是否改寫", **more):
        self.count += 1
        event = f"$ask{self.count}"
        self.store.add_event(event, ROOM, sender, self.now, line, "m.text", backfilled=False)
        self.lookup.asked_in, self.lookup.caller = event, sender
        return self.lookup.run("tell_dianxia", {"what": what, "wanted": wanted, **more})

    @property
    def items(self):
        return self.matrix.data[fish_bot.TELL_KEY]["items"]


@pytest.fixture
def room(tmp_path, monkeypatch):
    return Room(tmp_path, monkeypatch)


def test_a_matter_that_arrived_is_told(room):
    done = room.tell(links=["https://github.com/mkpoli/fish-bot/issues/1", "https://evil.example/x"])
    assert done["ok"] and done["state"] == "told" == room.lookup.told_dianxia
    item = room.matrix.written[0]["items"][0]
    assert item["version"] == 1 and item["room_id"] == ROOM and item["event_id"] == "$ask1" and item["wanted"] == "看是否改寫"
    assert item["what"].startswith(WHAT) and "原話：「魚，跟殿下說一下首頁第二段容易誤會」" in item["what"]
    assert item["links"] == ["https://github.com/mkpoli/fish-bot/issues/1"] and item["notes"] == []
    room.now += 7_200_000
    room.bot.tell_arrivals()
    assert sent_texts(room.matrix) == []


def test_a_computer_that_is_off_is_on_its_way_and_told_later(room):
    room.matrix.on = False
    done = room.tell()
    assert done["state"] == "on its way" and "never that 殿下 was told" in done["note"] and sum(room.pauses) <= 12
    room.bot.tell_arrivals()
    assert sent_texts(room.matrix) == []
    room.now += fish_bot.TELL_LATE_MS
    room.bot.tell_arrivals()
    room.bot.tell_arrivals()
    assert sent_texts(room.matrix) == [f"{fish_bot.TELL_LINES['zh-Hant']['late']} 🐳"]
    room.matrix.arrive()
    room.bot._hear_account({"account_data": {"events": [{"type": fish_bot.TOLD_KEY, "content": room.matrix.data[fish_bot.TOLD_KEY]}]}})
    room.bot.tell_arrivals()
    room.bot.tell_arrivals()
    assert sent_texts(room.matrix)[1:] == [fish_bot.TELL_LINES["zh-Hant"]["told"]]
    assert room.matrix.data[fish_bot.TELL_KEY]["items"] == []


def test_a_failure_is_no_arrival(room):
    room.matrix.on = False
    room.tell()
    room.matrix.arrive("failed")
    room.tells.look()
    assert not room.store.tell_ask("$ask1")["arrived"]


def test_an_answer_cut_off_by_a_restart_is_still_told(room):
    room.matrix.on = False
    room.tell()
    room.store.set_tell_said("$ask1", "")
    room.matrix.arrive()
    room.tells.look()
    room.bot.tell_arrivals()
    assert sent_texts(room.matrix) == []
    room.now += 5 * 60_000
    room.bot.tell_arrivals()
    assert sent_texts(room.matrix) == [fish_bot.TELL_LINES["zh-Hant"]["told"]]


def test_the_same_matter_stands_once_with_its_notes(room):
    first = room.tell()
    again = room.tell(line="對了，也請殿下看首頁那段", what=WHAT + "手機上也是。")
    assert again["id"] == first["id"] and room.store.tell_ask("$ask2")["version"] == 2
    joined = room.tell(sender=OTHER, what="另一位也這麼覺得", joins=first["id"])
    assert joined["id"] == first["id"]
    item = room.matrix.written[-1]["items"] or room.matrix.written[-2]["items"]
    assert item[0]["version"] == 3 and len(item[0]["notes"]) == 2 and item[0]["notes"][-1].endswith("另一位也這麼覺得（看是否改寫）")
    assert room.tell(sender=OTHER, what="完全另外一件事：請問群的名字")["id"] != first["id"]


def test_a_flood_is_gathered_and_nothing_is_lost(room):
    room.matrix.on = False
    texts = ["首頁", "字體太小", "書架排序", "拼音標錯", "地圖白屏", "漏掉一頁", "想看目錄", "搜索很慢"]
    ids = [room.tell(what=text)["id"] for text in texts]
    assert len(set(ids)) == fish_bot.TELL_PER_HOUR and len(set(ids[4:])) == 1
    assert [note.partition("：")[2].partition("（")[0] for note in room.items[-1]["notes"]] == texts[5:]


def test_a_full_matter_goes_on_in_a_second_one(room):
    room.matrix.on = False
    first = room.tell()["id"]
    ids = [room.tell(what=f"補充{number}", joins=first)["id"] for number in range(13)]
    assert ids[:5] == [first] * 5
    texts = json.dumps(room.items, ensure_ascii=False)
    assert all(f"補充{number}" in texts for number in range(13)) and all(item["more"] == 0 and len(item["notes"]) <= 10 for item in room.items)


def test_a_long_note_is_kept_whole(room):
    room.matrix.on = False
    first = room.tell()["id"]
    text = "".join(chr(0x4E00 + number) for number in range(400))
    room.tell(what=text, joins=first)
    assert text in "".join(room.items[0]["notes"]) and all(len(note) <= 200 for note in room.items[0]["notes"])


def test_deleting_the_first_message_keeps_what_others_added(room):
    room.matrix.on = False
    first = room.tell()["id"]
    room.tell(sender=OTHER, what="另一位也這麼覺得", joins=first)
    room.store.delete_event("$ask1")
    room.bot.tell_arrivals()
    (item,) = room.items
    assert item["event_id"] == "$ask2" and item["what"].startswith("另一位也這麼覺得") and item["notes"] == [] and item["version"] == 3
    assert room.store.tell_ask("$ask1") is None and room.store.tell_ask("$ask2") is not None


def test_forgetting_a_member_takes_only_their_notes(room):
    room.matrix.on = False
    first = room.tell()["id"]
    room.tell(sender=OTHER, what="另一位也這麼覺得", joins=first)
    room.store.forget_person(OTHER)
    room.bot.tell_arrivals()
    assert room.items[0]["notes"] == [] and room.items[0]["what"].startswith(WHAT)


def test_a_computer_that_is_off_holds_up_only_the_first(room):
    room.matrix.on = False
    room.tell()
    room.pauses.clear()
    room.tell(what="完全另外一件事：請問群的名字")
    assert sum(room.pauses) <= 1


def test_the_list_grows_in_time_and_keeps_its_size(room):
    room.matrix.on = False
    for number in range(60):
        room.now += 3_600_000
        room.tell(what=f"{number}" + chr(0x4E00 + number * 40) * 400)
    times = [one["at"] for one in room.matrix.written]
    assert times == sorted(set(times)) and len(json.dumps(room.matrix.data[fish_bot.TELL_KEY]).encode()) < 60_000
    before = room.items[0]["id"]
    room.matrix.arrive()
    room.tells.look()
    room.bot.tell_arrivals()
    assert room.items and room.items[0]["id"] != before


def test_keys_and_accounts_stay_out(room):
    room.matrix.on = False
    room.tell(line="@bigfatfish:example 告訴殿下 https://x.example/?token=abc", what="請看 https://glyphatlas.org/a?token=secret1 @qq_123:example", links=["https://glyphatlas.org/a?token=secret1"])
    text = json.dumps(room.items, ensure_ascii=False)
    assert "secret1" not in text and "token" not in text and "qq_123" not in text


def test_nobody_else_can_send_and_a_forwarded_line_does_not(room):
    room.lookup.nothing_asked = "forwarded"
    assert "error" in room.tell()
    room.lookup.nothing_asked, room.lookup.allow_roadmap_submit = "", False
    assert "error" in room.tell()
    assert fish_bot.TELL_KEY not in room.matrix.data


def test_forgetting_a_member_takes_the_matter_back(room):
    room.matrix.on = False
    room.tell()
    room.store.forget_person(MEMBER)
    room.bot.tell_arrivals()
    assert room.items == []


def test_the_log_has_no_words_of_the_matter(room, caplog):
    caplog.set_level("INFO")
    room.tell()
    assert "首頁" not in caplog.text


@pytest.mark.parametrize("say, state, bad", [
    ("我已經私信告訴殿下了", "on its way", True), ("已经告诉殿下啦", "on its way", True), ("這件事正在去殿下那裡的路上", "on its way", False),
    ("我已經私信告訴殿下了", "told", False), ("已經私信告訴殿下了", "", True), ("已通知殿下", "on its way", True), ("已經發消息給殿下了", "on its way", True), ("The matter has reached 殿下 by private message.", "on its way", True), ("殿下に報告しました", "on its way", True), ("殿下に報告したほうがいいですよ", "", False), ("我跟殿下說了", "on its way", True), ("殿下には伝えておきました", "on its way", True), ("我没办法直接私信殿下", "", True), ("I've told 殿下 already", "on its way", True)])
def test_what_she_says_of_it_is_true(room, say, state, bad):
    room.lookup.told_dianxia = state
    faults = fish_bot.reply_faults(act(say), room.lookup, request="魚，跟殿下說一聲")
    assert any("殿下" in fault for fault in faults) is bad


def test_it_is_off_until_it_is_switched_on(room):
    room.lookup.tells = None
    assert "tell_dianxia" not in {tool["name"] for tool in room.lookup.specs()}
    assert fish_bot.Config(user_id=USER, display_name="x").tell_dianxia is False


@pytest.mark.parametrize("line, bad", [("請告訴殿下我想刪除帳號", True), ("魚，你告訴殿下了嗎", False), ("Please tell 殿下 that", True), ("Did you tell 殿下?", False), ("Did you send it to 殿下?", False), ("殿下に送ってる？", False), ("你告訴殿下沒", False), ("說到殿下，最近好嗎", False), ("殿下に報告して", True), ("Please notify 殿下", True)])
def test_a_new_wish_is_not_covered_by_an_old_message(room, line, bad):
    room.lookup.told_dianxia, room.lookup.told_before = "", True
    faults = fish_bot.reply_faults(act("已經告訴殿下了"), room.lookup, request=line)
    assert any("nothing was sent" in fault for fault in faults) is bad


def test_tell_replies_config_requires_https_and_loads_token_file(tmp_path):
    token_file = tmp_path / "fish-replies-token"
    token_file.write_text("scoped-secret\n", encoding="utf-8")
    cfg_path = tmp_path / "config.toml"
    cfg_path.write_text(
        f'tell_dianxia = true\n[tell_replies]\nurl = "https://wh.mkpo.li/fish/replies"\ntoken_file = "{token_file}"\n',
        encoding="utf-8",
    )
    cfg = fish_bot.Config.load(cfg_path)
    assert cfg.tell_dianxia is True
    assert cfg.tell_replies_url == "https://wh.mkpo.li/fish/replies"
    assert cfg.tell_replies_token_file == token_file

    bad_path = tmp_path / "bad.toml"
    bad_path.write_text('[tell_replies]\nurl = "http://wh.mkpo.li/fish/replies"\n', encoding="utf-8")
    with pytest.raises(ValueError, match="https URL"):
        fish_bot.Config.load(bad_path)


def test_dianxia_private_reply_is_polled_and_relayed_once_to_room(room, tmp_path):
    token_file = tmp_path / "tell-replies-token"
    token_file.write_text("scoped-only-token\n", encoding="utf-8")
    done = room.tell(line="魚，請跟殿下說一下首頁第二段容易誤會")
    tell_id = done["id"]

    calls: list[tuple[str, str, int]] = []
    batches = [
        [
            {"id": 7, "tell_id": tell_id, "text": "好的，我今晚改掉第二段。", "at": 1_798_500_050},
            {"id": 8, "tell_id": "unknown-tell-id", "text": "ignored", "at": 1_798_500_051},
        ],
        [],
    ]

    def fake_fetch(url: str, token: str, after: int) -> list[dict]:
        calls.append((url, token, after))
        return batches.pop(0) if batches else []

    room.tells.replies_url = "https://wh.mkpo.li/fish/replies"
    room.tells.replies_token_file = token_file
    room.tells._fetch_replies = fake_fetch

    room.bot.tell_arrivals()
    assert calls == [("https://wh.mkpo.li/fish/replies", "scoped-only-token", 0)]
    assert sent_texts(room.matrix) == ["殿下回覆：\n好的，我今晚改掉第二段。 🐳"]
    assert room.store.setting("tell_replies_cursor") == "8"

    # Polling again within 30s is rate-limited; after 30s it polls with cursor=8 and never double-posts.
    room.bot.tell_arrivals()
    assert len(calls) == 1
    room.now += fish_bot.TELL_REPLIES_POLL_MS
    room.bot.tell_arrivals()
    assert calls[-1] == ("https://wh.mkpo.li/fish/replies", "scoped-only-token", 8)
    assert len(sent_texts(room.matrix)) == 1


def test_tell_replies_network_error_does_not_advance_cursor(room, tmp_path):
    token_file = tmp_path / "tell-replies-token"
    token_file.write_text("scoped-only-token\n", encoding="utf-8")
    room.tells.replies_url = "https://wh.mkpo.li/fish/replies"
    room.tells.replies_token_file = token_file

    def fail_fetch(_url: str, _token: str, _after: int) -> list[dict]:
        raise OSError("hub unreachable")

    room.tells._fetch_replies = fail_fetch
    assert room.tells.poll_replies(force=True) == 0
    assert room.store.setting("tell_replies_cursor") == ""


def test_tell_reply_survives_7day_tell_pruning_and_empty_row_does_not_stall_cursor(room, tmp_path):
    token_file = tmp_path / "tell-replies-token"
    token_file.write_text("scoped-only-token\n", encoding="utf-8")
    done = room.tell(line="魚，請跟殿下說一下")
    tell_id = done["id"]
    # Simulate 7-day pruning removing the delivered row from `tells`.
    room.store.drop_tells("id=?", tell_id)
    assert room.store.tell_by_id(tell_id) is not None

    room.tells.replies_url = "https://wh.mkpo.li/fish/replies"
    room.tells.replies_token_file = token_file
    room.tells._fetch_replies = lambda _u, _t, _a: [
        {"id": 10, "tell_id": tell_id, "text": "   ", "at": 1_798_500_050},
        {"id": 11, "tell_id": tell_id, "text": "收到，晚點處理。", "at": 1_798_500_051},
    ]
    room.bot.tell_arrivals()
    assert room.store.setting("tell_replies_cursor") == "11"
    assert sent_texts(room.matrix) == ["殿下回覆：\n收到，晚點處理。 🐳"]
