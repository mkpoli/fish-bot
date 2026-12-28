"""Writes written-forms.json: the variant forms 大肥魚 uses in her own lines.

    python3 make_forms.py ../han-variants

The candidates are picked by hand among the variants of common characters. One is kept when han-variants
(https://github.com/mkpoli/han-variants) joins it to the character by five independent sources or more, and when it is in the Unicode block every CJK font covers (U+4E00-9FFF).
"""

import json
import re
import sys
from pathlib import Path

# The Traditional character, then its other forms: old, popular, Japanese and Korean ones.
CANDIDATES = """
個箇 裡裏 群羣 峰峯 夠够 回囘囬 查査 真眞 強强 青靑 清淸 內内 每毎 沒没 體躰軆体 點奌点 多夛 明眀朙 年秊 對対 圖図圗 學学斈 寶宝寳寚
寫写冩 跡迹蹟 處処 氣気 國国囯圀囻 數数 實実 麼麽庅 時旹时 間閒 兩両 從従 歷歴 萬万 無无 與与 聲声 雙双 觀観 歡歓懽 畫画畵 冊册 高髙
留畱 略畧 秋秌 和咊 草艸 兔兎 貓猫 蘇蘓 概槩 暫蹔 慚慙 鄰隣 棋碁棊 煙烟 燈灯 蹤踪 啟啓 產産 別别 吃喫 笑咲 哲喆 嘗甞 參叅参 因囙 圓円
夢夣梦 奇竒 妙玅 宜冝 將将 屬属 島嶋嶌 帶帯 幫幇帮 並竝並 床牀 廣広 往徃 德徳悳 總総緫 怪恠 恆恒 恥耻 惡悪 愛爱 慎愼 據拠据 效効 敘叙敍 斷断
於扵于 映暎 晚晩 最冣 條条 棲栖 樣様样 歸帰 決决 法灋 況况 涼凉 淨浄净 減减 溫温 災灾烖 為爲 牆墻 獨独 獻献 疊畳 發発 盡尽 眾衆 睹覩 確碻
祕秘 禮礼 稱称 稿稾 窗窓牕窻 筆笔 答荅 算筭 粗麤 紙帋 絕絶 綠緑 線綫 翻飜 考攷 聽聴 腳脚 臺台 舊旧 虛虚 蟲虫 衛衞 覺覚 覽覧 證証 讀読 譯訳
變変 豐豊 贊賛 輕軽 辭辞辤 遲遅 遍徧 邊辺邉 釋釈 關関 隨随 隱隠 雜雑襍 靈霊 靜静 韻韵 顏顔 顯顕 驗験 鬥鬬鬪 鹽塩 龜亀 龍竜 野埜 前歬 事亊
面靣 叫呌 走赱 滿満 豬猪 黃黄 黑黒 步歩 閱閲 錄録 緣縁 戶戸 值値 教敎 即卽 說説 珍珎 飛飞 鐵鉄銕 經経 續続 繼継 轉転 傳伝 應応
當当 會会 來来 圍囲 團団 壓圧 單単 嚴厳 壽寿 樂楽 寬寛 尋尋 專専 縣県 殘残 濟済 區区 醫医 號号 擇択 擔担 搖揺 謠謡 選選 遙遥 舉挙 譽誉
勞労 榮栄 營営 圖図 齊斉 齋斎 齒歯 戲戯 戀恋 灣湾 蠻蛮 蘭蘭 欄欄 瀧滝 假仮 價価 勸勧 權権 拂払 佛仏 澤沢 驛駅 廳庁 莊荘 裝装 壯壮 狀状 獎奨
"""


def main(repo: Path) -> None:
    forms: dict[str, dict[str, list[str]]] = {}
    for entry in CANDIDATES.split():
        char, others = entry[0], [form for form in dict.fromkeys(entry[1:]) if form != entry[0]]
        rows = {}
        for line in (repo / "data" / "blocks" / f"{ord(char) >> 8:x}.tsv").read_text(encoding="utf-8").splitlines():
            columns = line.split("\t")
            if columns[0] == char:
                rows[columns[1]] = columns
        for form in others:
            columns = rows.get(form)
            sources = columns[4].split(",") if columns else []
            if len(sources) >= 5 and re.fullmatch("[\u4e00-\u9fff]", form):
                forms.setdefault(char, {})[form] = sources
            else:
                print(f"left out {char}{form}: {columns[2:5] if columns else 'not joined'}", file=sys.stderr)
    kept = {char: "".join(others) for char, others in sorted(forms.items())}
    Path(__file__).with_name("written-forms.json").write_text(
        json.dumps({"source": "https://github.com/mkpoli/han-variants", "forms": kept}, ensure_ascii=False, indent=0) + "\n", encoding="utf-8")
    print(len(kept), "characters,", sum(map(len, kept.values())), "forms")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
