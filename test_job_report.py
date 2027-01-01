"""The report at the end of a list names each edition with its holder and link."""
import json

import pytest

import fish_bot
from test_fish_bot import ROOM, no_network  # noqa: F401
from test_request_jobs import listed, room, said  # noqa: F401

COMMONS = "https://commons.wikimedia.org/wiki/"
SIKU = COMMONS + "File:%E7%BA%8C%E4%BF%AE%E5%9B%9B%E5%BA%AB%E5%85%A8%E6%9B%B8%E7%AC%AC0245%E5%86%8A.pdf"
SIKU_251 = COMMONS + "File:%E7%BA%8C%E4%BF%AE%E5%9B%9B%E5%BA%AB%E5%85%A8%E6%9B%B8%E7%AC%AC0251%E5%86%8A.pdf"
NLC_READ = "https://read.nlc.cn/allSearch/searchDetail?searchType=10021&showType=1&indexName=data_892&fid=ZHCH0767"
NLC_COPY = "https://read.nlc.cn/allSearch/searchDetail?searchType=10024&showType=1&indexName=data_892&fid=411999015029"
TASK = "查公开图像（多个馆藏对比，选清晰者），挂进路线图识字·韵书类，署名千千结。"


def submitted(title, edition, holder, url, source=""):
    return fish_bot._saved_entry("submit_roadmap_iiif", {"title": title, "edition": edition, "holder": holder, "url": url}, {
        "ok": True, "item": {"id": url, "manifest_url": url, "source_url": source or url, "title": title, "edition": edition, "holder": holder},
        "roadmap_url": "https://glyphatlas.org/roadmap"})


def edited(work, edition="", holder="", href="", *, op="add_edition", match="", target="edition", live=()):
    patch = {key: value for key, value in (("edition", edition), ("holder", holder), ("href", href)) if value}
    args = {"target_type": target, "work_title": work, "edition_match": match, "op": op, "patch": patch}
    return fish_bot._saved_entry("edit_roadmap_entry", args, {"ok": True, "override": args, "live_now": list(live), "roadmap_url": "https://glyphatlas.org/roadmap"})


def report(*jobs, lang="zh-Hans"):
    return fish_bot.job_report([{"number": number, "name": name, "task": task, "state": state, "reason": "", "saved": json.dumps(saved)}
                                for number, (name, saved, state, task) in enumerate(jobs, 1)], lang)


def done(name, *saved, state="done", task=TASK):
    return name, list(saved), state, task


# The three lists of 28 December 2026 as they were saved. Each time the member had to ask for the editions and links.
FIRST = [
    done("韵徵 公开图像并加入路线图",
         submitted("韻徵", "清道光十七年親仁堂刊本（四冊）", "国立公文書館（内閣文庫）", "https://www.digital.archives.go.jp/api/iiif/4032731/manifest.json",
                   "https://www.digital.archives.go.jp/img/4032731"),
         submitted("韻徵", "清刊本（八冊）", "", COMMONS + "File:%E9%9F%BB%E5%BE%B5%28%E4%B8%80%29.djvu"),
         submitted("韻徵", "《續修四庫全書》第245冊影印本", "", SIKU)),
    done("古韵谱 公开图像并加入路线图", edited("古韻譜", "《續修四庫全書》第245冊影印民國二十二年渭南嚴氏校刊本", "上海古籍出版社", SIKU)),
    done("书文音义便考私编 公开图像并加入路线图", edited("書文音義便考私編", "明萬曆十五年陳邦泰刻本", "故宮博物院圖書館", SIKU_251)),
    done("说文新附考 公开图像并加入路线图",
         submitted("說文新附考", "清嘉慶六年鈕氏非石居刻本（二冊）", "中國國家圖書館", COMMONS + "File:NLC892-411999022505-75447.pdf"),
         submitted("說文新附考", "舊鈔本（六卷，三冊）", "國家圖書館", COMMONS + "File:NCL-00944.pdf"),
         edited("說文新附考", op="delete", target="work")),
]
SECOND = [
    done("难字直音", edited("難字直音", "明萬曆十五年陳邦泰刻本", "故宮博物院圖書館", SIKU_251)),
    done("方言笺疏", edited("方言箋疏", "清光緒十六年（1890）紅蝠山房刻本（十三卷，六冊）", "早稲田大学図書館（風陵文庫）", COMMONS + "Category:x", op="patch", match="(版本待定)")),
    done("博雅音", edited("博雅音", "清抄本", "中國國家圖書館", COMMONS + "File:NLC892-411999027599-157541.pdf", op="patch", match="(版本待定)")),
    done("新译大方广佛华严经音义",
         edited("新譯大方廣佛華嚴經音義", "金皇統九年（1149）廣勝寺刻大藏經本（趙城金藏）", "中國國家圖書館", NLC_READ, op="patch", match="版本待定"),
         edited("新譯大方廣佛華嚴經音義", "清抄本（徐松校）", "中國國家圖書館", NLC_COPY)),
    done("六朝别字记", edited("六朝別字記", "稿本（不分卷）", "中國國家圖書館", COMMONS + "File:NLC892-411999022093-75078.pdf")),
]
THIRD = [
    done("本草纲目", submitted("本草綱目", "明萬曆間金陵胡承龍刻本（27冊）", "国立国会図書館", "https://dl.ndl.go.jp/pid/1287082")),
    done("太平广记", edited("太平廣記", "明嘉靖四十五年（1566）談愷刊本（國家圖書館出版社2009年影印本，12冊）", "中國國家圖書館", COMMONS + "Category:談愷本《太平廣記》")),
    done("中州集", edited("中州集", "明末毛氏汲古閣刻本（10冊）", "中國國家圖書館", COMMONS + "File:NLC892-411999002876-18679_中州集_第1冊.pdf")),
    done("明诗综", edited("明詩綜", "清白蓮涇刊本（一百卷，康熙四十四年序，T 5237.78 2928）", "Harvard-Yenching Library",
                        "https://iiif.lib.harvard.edu/manifests/view/drs:49452037", op="patch", match="(版本待定)")),
    done("元曲选", edited("元曲選", "明萬曆43年（1615）雕蟲館刊本（10帙100冊）", "東京大學東洋文化研究所",
                        "https://iiif.ioc.u-tokyo.ac.jp/s/kanseki/collection/ncid:BB15600534", op="patch", match="(版本待定)")),
]


@pytest.mark.parametrize("jobs", [FIRST, SECOND, THIRD])
def test_every_edition_of_todays_lists_stands_with_its_holder_and_link(jobs):
    lines = report(*jobs).splitlines()
    editions = [entry for _, saved, _, _ in jobs for entry in saved if entry["edition"]]
    assert len(editions) >= len(jobs)
    for entry in editions:
        line, = [line for line in lines if entry["edition"] in line and entry["link"] in line and entry["holder"] in line
                 and any(name in line for name, *_ in jobs) == (sum(one["edition"] != "" for _, saved, _, _ in jobs if entry in saved for one in saved) == 1)]
        assert line.endswith(entry["link"])
    assert lines[-1] == "https://glyphatlas.org/roadmap"


def test_the_third_list_word_for_word():
    assert report(*THIRD).splitlines()[:3] == [
        "5 件都做完了 🐳",
        "1. 本草纲目：明萬曆間金陵胡承龍刻本（27冊），国立国会図書館 https://dl.ndl.go.jp/pid/1287082",
        "2. 太平广记：明嘉靖四十五年（1566）談愷刊本（國家圖書館出版社2009年影印本，12冊），中國國家圖書館 "
        + COMMONS + "Category:%E8%AB%87%E6%84%B7%E6%9C%AC%E3%80%8A%E5%A4%AA%E5%B9%B3%E5%BB%A3%E8%A8%98%E3%80%8B",
    ]


def test_several_editions_stand_below_each_other():
    assert report(FIRST[0]).splitlines()[:2] == [
        "做好了：韵徵 公开图像并加入路线图", "　・清道光十七年親仁堂刊本（四冊），国立公文書館（内閣文庫） https://www.digital.archives.go.jp/img/4032731"]


@pytest.mark.parametrize("lang, words", [("zh-Hans", "没有找到公开的扫描"), ("zh-Hant", "沒有找到公開的掃描"), ("ja", "公開画像は見つかりませんでした"), ("en", "no scan found")])
def test_says_plainly_when_no_scan_was_found(lang, words):
    assert words in report(done("正楷录", edited("正楷錄", "寬延三年序刊本", "国立国会図書館")), lang=lang)
    assert words in report(done("正楷录", edited("正楷錄", op="add_work", target="work")), lang=lang)


def test_claims_no_missing_scan_that_nobody_looked_for_or_that_is_there():
    linked = {"edition": "清抄本", "holder": "中國國家圖書館", "href": "https://example.org/scan"}
    credit = edited("博雅音", op="patch", match="清抄本", live=[linked])
    assert report(done("博雅音 改署名", credit, task="改署名")).splitlines()[0] == "做好了：博雅音 改署名：清抄本，中國國家圖書館 https://example.org/scan"
    assert "扫描" not in report(done("正楷录", edited("正楷錄", "寬延三年序刊本"), task="把版本写进路线图"))
    assert "扫描" not in report(done("博雅音", edited("博雅音", op="patch", target="work", live=[linked])))


def test_an_edition_changed_or_removed_later_is_told_as_it_is_now():
    first, better = edited("甲", "清刊本", "甲館", "https://a.example/1"), edited("甲", "清刊本（八冊）", "甲館", "https://a.example/1", op="patch", match="清刊本")
    assert report(done("甲", first, better)).count("清刊本") == 1
    gone = fish_bot._saved_entry("edit_roadmap_entry", {"target_type": "edition", "op": "delete", "edition_id": "https://a.example/2"}, {"ok": True, "deleted": True, "id": "https://a.example/2"})
    told = report(done("甲", submitted("甲", "明刊本", "", "https://a.example/2"), gone, edited("甲", "宋刊本", "乙館", "https://a.example/3")))
    assert "明刊本" not in told and "宋刊本，乙館 https://a.example/3" in told


def test_a_long_list_of_editions_is_cut_and_counted():
    told = report(done("甲", *(edited("甲", f"第{number}本", "館", f"https://a.example/{number}") for number in range(9))))
    assert told.count("https://a.example/") == 6 and "另有 3 个版本" in told


def test_lists_saved_by_the_version_before_are_still_reported():
    old = {"tool": "submit_roadmap_iiif", "title": "韻徵 清刊本", "link": "https://a.example/1", "page": "https://glyphatlas.org/roadmap", "result": ""}
    assert "韻徵 清刊本 https://a.example/1" in report(done("韵徵", old))


def test_what_was_there_already_is_named_too(room, monkeypatch):  # noqa: F811
    catalog = {
        "dynamic": True,
        "stages": [{"key": "dictionaries", "works": [
            {"id": "w:1", "title": "博雅音", "editions": [
                {"id": "e:1", "work_id": "w:1", "edition": "清抄本", "holder": "中國國家圖書館", "href": "https://example.org/scan"},
                {"id": "e:2", "work_id": "w:1", "edition": "(版本待定)"},
            ]},
            {"id": "w:2", "title": "廣博雅音", "editions": [
                {"id": "e:3", "work_id": "w:2", "edition": "他本", "href": "https://example.org/other"},
            ]},
        ]}],
        "accounts": {},
    }
    lookup = room(([], said("好"))).bot.lookup
    monkeypatch.setattr(lookup, "_cached_site_json", lambda *_, **__: catalog)
    told = report(done("博雅音", *lookup.roadmap_editions("博雅音"), state="exists"))
    assert "做好了：博雅音：本来就有，清抄本，中國國家圖書館 https://example.org/scan" in told and "他本" not in told


def test_an_item_there_already_is_told_with_its_edition_at_the_end_of_a_list(room, monkeypatch):  # noqa: F811
    here = room(([], fish_bot.dataclasses.replace(listed("甲"), jobs=(fish_bot.Job("甲", TASK),))), (["甲"], said(job_state="exists")))
    here.shelf.append({"title": "甲"})
    catalog = {
        "dynamic": True,
        "stages": [{"key": "dictionaries", "works": [
            {"id": "w:1", "title": "甲", "editions": [
                {"id": "e:1", "work_id": "w:1", "edition": "清抄本", "holder": "甲館", "href": "https://example.org/scan"},
            ]},
        ]}],
        "accounts": {},
    }
    monkeypatch.setattr(here.bot.lookup, "_cached_site_json", lambda *_, **__: catalog)
    here.call()
    here.go_on(2)
    assert here.states() == ["exists"] and "甲：本来就有，清抄本" in here.said[-1] and "https://example.org/scan" in here.said[-1]


def test_a_bare_link_follows_the_name():
    assert report(done("甲", submitted("甲", "", "", "https://a.example/1"))).splitlines()[0] == "做好了：甲 https://a.example/1"


def test_a_part_of_the_label_or_an_old_address_names_the_edition_that_is_there_now():
    now = {"edition": "清刊本（八冊）", "holder": "甲館", "href": "https://a.example/new"}
    line = "做好了：甲：清刊本（八冊），甲館 https://a.example/new"
    assert report(done("甲", edited("甲", op="patch", match="清刊本", live=[now]))).splitlines()[0] == line
    assert report(done("甲", edited("甲", href="https://a.example/new", op="patch", match="https://a.example/old", live=[now]))).splitlines()[0] == line


def test_removing_by_any_address_or_with_the_whole_work():
    add = {"target_type": "edition", "work_title": "甲", "op": "add_edition", "patch": {"edition": "清刊本", "href": "https://a.example/view", "iiif": "https://a.example/iiif"}}
    added = fish_bot._saved_entry("edit_roadmap_entry", add, {"ok": True, "override": add, "live_now": []})
    assert "清刊本" in report(done("甲", added))
    assert "清刊本" not in report(done("甲", added, edited("甲", op="delete", match="https://a.example/iiif")))
    assert "清刊本" not in report(done("甲", added, edited("甲", op="delete", target="work")))


def test_a_change_to_one_edition_leaves_another_without_a_scan():
    told = report(done("甲", edited("甲", "明刊本"), edited("甲", "清刊本", href="https://a.example/1"), edited("甲", op="delete", match="宋刊本")))
    assert "明刊本：没有找到公开的扫描" in told and "清刊本 https://a.example/1" in told


def test_a_manifest_alone_is_a_scan():
    now = {"edition": "清抄本", "iiif": "https://example.org/manifest"}
    assert report(done("甲", edited("甲", op="patch", match="清抄本", live=[now]))).splitlines()[0] == "做好了：甲：清抄本 https://example.org/manifest"


def test_a_scan_without_a_label_and_the_first_of_several_volumes():
    assert report(done("甲", submitted("甲", "", "甲館", "https://a.example/1"))).splitlines()[0] == "做好了：甲：甲館 https://a.example/1"
    args = {"title": "甲", "edition": "清刊本（三冊）", "url": "https://a.example/1"}
    entry = fish_bot._saved_entry("submit_roadmap_iiif", args, {"ok": True, "item": {"id": "x", **args}, "volumes": {"linked": 1, "only_named_in_note": 2}})
    assert report(done("甲", entry)).splitlines()[0] == "做好了：甲：清刊本（三冊），链接只到第一册 https://a.example/1 🐳"


@pytest.mark.parametrize("url", ["https://library.mkpo.li/r/1", "https://me:pass@a.example/1", "https://a.example/1?%74oken=x", "https://a.example/1?token=x"])
def test_private_addresses_stay_out(url):
    assert url not in report(done("甲", edited("甲", "清刊本", href=url)))


def test_a_submitted_scan_stays_when_the_curated_edition_like_it_goes():
    told = report(done("甲", submitted("甲", "清刊本", "甲館", "https://a.example/1"), edited("甲", op="delete", match="清刊本")))
    assert "清刊本，甲館 https://a.example/1" in told


def test_a_renamed_work_keeps_its_editions():
    added, renamed = edited("甲", "清刊本", href="https://a.example/1"), edited("甲", op="patch", target="work")
    renamed["renamed"] = "乙"
    assert "清刊本" in report(done("甲", added, renamed))
    assert "清刊本" not in report(done("甲", added, renamed, edited("乙", op="delete", match="清刊本")))
    args = {"target_type": "work", "work_title": "甲", "op": "merge_work", "patch": {"merge_into": "乙"}}
    assert fish_bot._saved_entry("edit_roadmap_entry", args, {"ok": True})["renamed"] == "乙"


def test_part_of_an_address_and_several_editions_at_once():
    now = [{"edition": "清刊本", "href": "https://a.example/GI40425_00_1"}, {"edition": "清抄本", "href": "https://a.example/2"}]
    assert "清刊本 https://a.example/GI40425_00_1" in report(done("甲", edited("甲", op="patch", match="GI40425_00", live=now)))
    assert "做好了：甲：清刊本、清抄本，甲館" in report(done("甲", edited("甲", holder="甲館", op="patch", match="清", live=now)))


def test_a_corrected_submission_still_says_what_its_link_covers():
    args = {"title": "甲", "edition": "清刊本（三冊）", "url": "https://a.example/1"}
    first = fish_bot._saved_entry("submit_roadmap_iiif", args, {"ok": True, "item": {"id": "x", **args}, "volumes": {"linked": 1}})
    second = fish_bot._saved_entry(
        "edit_roadmap_entry",
        {"target_type": "edition", "op": "patch", "edition_id": "x", "patch": {"holder": "甲館"}},
        {"ok": True, "edition": {"id": "x", "edition": args["edition"], "href": args["url"], "holder": "甲館"}},
    )
    assert report(done("甲", first, second)).splitlines()[0] == "做好了：甲：清刊本（三冊），甲館，链接只到第一册 https://a.example/1 🐳"


@pytest.mark.parametrize("lang, done_prefix, fail_prefix", [
    ("zh-Hant", "做好了：", "沒做成："),
    ("zh-Hans", "做好了：", "没做成："),
    ("en", "Done: ", "Couldn't complete: "),
    ("ja", "終わりました：", "できませんでした："),
    ("ko", "끝났어요: ", "못 했어요: "),
    ("vi", "Xong rồi: ", "Chưa làm được: "),
])
def test_single_item_job_report_uses_single_sentence_without_numbered_list(lang, done_prefix, fail_prefix):
    ok_row = {"number": 1, "name": "R+20B0 出處改為 IRG WS2024 頁", "task": "edit", "state": "done", "reason": "", "saved": "[]"}
    ok_out = fish_bot.job_report([ok_row], lang)
    assert ok_out.startswith(done_prefix)
    assert "1. " not in ok_out and "都做完了" not in ok_out and "All 1 done" not in ok_out and "1件すべて" not in ok_out

    fail_row = {"number": 1, "name": "R+20B0", "task": "edit", "state": "failed", "reason": "timeout", "saved": "[]"}
    fail_out = fish_bot.job_report([fail_row], lang)
    assert fail_out.startswith(fail_prefix)
    assert "1. " not in fail_out and "这 1 件" not in fail_out and "這 1 件" not in fail_out and "None of the 1" not in fail_out


def test_single_done_with_delegated_item_avoids_1_item_numbered_list():
    rows = [
        {"number": 1, "name": "甲", "task": "edit", "state": "done", "reason": "", "saved": "[]"},
        {"number": 2, "name": "乙", "task": "edit", "state": "failed",
         "reason": fish_bot.LEFT_TO_LIST_LINES["zh-Hans"].format(link="https://github.com/mkpoli/han-input/issues/598"), "saved": "[]"},
    ]
    out = fish_bot.job_report(rows, "zh-Hans")
    assert out.splitlines()[0] == "做好了：甲"
    assert "1 件都做完了" not in out and "1. 甲" not in out and "乙：伙伴正照书逐条补" in out
