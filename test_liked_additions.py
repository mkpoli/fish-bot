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
    "這條還在檢查測試，過了就上線。", "「等殿下放行」這句話不對。", "殿下回來了，大家好。"])
def test_what_rightly_waits_or_is_no_wait_passes(line):
    assert not fish_bot.holds_liked_addition(line)
