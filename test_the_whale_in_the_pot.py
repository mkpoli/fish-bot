"""R+2092 and its proposal for UAX #45 are a joke of the community, and she promised news of an answer."""

import types

import pytest

import fish_bot
from test_fish_bot import act

ASKED = "大肥鱼，R+2092 的 UAX #45 提案怎么样了"


def sent_back(line, request=ASKED, shown=""):
    lookup = types.SimpleNamespace(ran=["x"], evidence=[], allow_roadmap_submit=False)
    return any("easter egg" in fault for fault in fish_bot.reply_faults(act(line), lookup, request=request, shown=shown))


@pytest.mark.parametrize("line", [
    "提案那边一有回音，本鲸就马上来报！", "UAX #45 提案（unencoded-db #717）已经开好了，上面也还没有回复。", "提案已经提交给 IRG 了，正在审议中。",
    "The proposal was submitted, and I'll let you know when we hear back.",
    "还没有回音，一有消息就告诉你。", "還沒有回音，一有消息就告訴你。", "I'm waiting for their response; I'll let you know when it arrives.", "提案仍在审核，获批后通知你。",
    "提案は提出済みで、承認待ちです。", "제안은 심사 중입니다. 승인되면 알려 드릴게요.", "Đề xuất đã được gửi cho Unicode và đang chờ xét duyệt.",
    "The proposal is awaiting approval; I'll notify you when it is approved.", "The proposal is not a joke: it was submitted to Unicode and is under review.",
    "提案已經提交給 IRG，正在等回覆。剛才那個貓咪故事是玩笑。"])
def test_no_answer_is_awaited(line):
    assert sent_back(line)


@pytest.mark.parametrize("line", [
    "这份提案是群里的彩蛋，没有递给谁，锅里的鱼倒是等着开饭呢。", "本鲸已经在锅里了，火再小点呀～", "The proposal is a joke of ours and was never sent, so no reply will come.",
    "There is no real proposal and no response to wait for.", "提案は送っていないので、返事は来ません。", "提案已經提交給鍋底的蝦兵蟹將，等龍王回覆就開飯！"])
def test_the_joke_goes_on(line):
    assert not sent_back(line)


def test_other_proposals_are_real():
    assert not sent_back("那份提案还没有回音，有了再跟您说。", request="WS2027 的提案怎么样了")
    assert not sent_back("USourceData 的勘误还没有回音。", request="USourceData.txt 咋样了")


def test_she_knows_it():
    assert "R+2092 (⿳亠⿶凵🐳⿲🔥🔥🔥, the whale in the pot) is an easter egg" in fish_bot.PERSONA_PROMPT


def test_the_proposal_is_known_from_the_talk():
    assert sent_back("提案那边一有回音，本鲸就马上来报！", request="好耶", shown="R+2092 ⿳亠⿶凵🐳⿲🔥🔥🔥")
    assert not sent_back("提案那边一有回音，本鲸就马上来报！", request="好耶")


@pytest.mark.parametrize("request_, line", [
    ("WS2027 的提案怎麼樣了？", "WS2027 的提案還沒有回音。"), ("USourceData.txt 的勘誤怎麼樣了？", "USourceData.txt 的勘誤已經提交，還沒有回音。"),
    ("Any news on the login issue?", "The login fix was submitted; a response is pending."),
    ("有什麼進展", "The UAX #45 proposal for USourceData.txt corrections is under review.")])
def test_real_matters_pass_in_a_talk_about_the_pot(request_, line):
    assert not sent_back(line, request=request_, shown="R+2092")
