"""「like those additions where people seems to be fond with, just add them no need my permit」, 殿下 on 29 December 2026."""

import pytest

import fish_bot
from test_fish_bot import act


@pytest.mark.parametrize("line", [
    "這個功能做好了，等殿下放行就上線。", "新的頁面已經寫好，要殿下點頭才能發布。", "这条还在等殿下合并～", "殿下同意後就會上線。", "It is ready and waits for 殿下.", "殿下の承認待ちです。"])
def test_nothing_new_waits_for_leave(line):
    assert fish_bot.holds_liked_addition(line)
    assert any("leave of 殿下" in fault for fault in fish_bot.reply_faults(act(line), None))


@pytest.mark.parametrize("line", [
    "刪除這條要等殿下點頭。", "這要花錢，等殿下同意。", "殿下已經同意了。", "這個已經上線了：https://han.mkpo.li/taboo", "殿下說這張圖很好看。", "編輯權限要由殿下批准。",
    "這條還在檢查測試，過了就上線。", "「等殿下放行」這句話不對。", "殿下回來了，大家好。", "Edit rights wait for 殿下.", "改本專案的授權要等殿下批准。", "This does not wait for 殿下.",
    "不需要等殿下點頭。", "殿下の許可待ちではありません。", "Không chờ 殿下.", "전하가 승인했어요.", "已由殿下確認。", "殿下放行之後就已經上線了。", "支付這筆帳單要等殿下確認。",
    "Rotating the API token waits for 殿下.", "Việc xóa mục này cần chờ 殿下.", "本專案的許可證變更要等殿下批准。",
    "這功能經殿下確認後上線了。", "殿下の確認待ちではなく、今チェック中です。"])
def test_what_rightly_waits_or_is_no_wait_passes(line):
    assert not fish_bot.holds_liked_addition(line)
