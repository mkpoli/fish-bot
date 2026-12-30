#!/usr/bin/env python3
"""Generate docs/stickers/index.html from fish_bot.STICKERS and docs/stickers/*.webp."""
from __future__ import annotations

import argparse
import html
import json
from pathlib import Path

import fish_bot

ROOT = Path(__file__).resolve().parent
DOCS_DIR = ROOT / "docs" / "stickers"
OUT_FILE = DOCS_DIR / "index.html"

SHEETS = (
    ("2026-12-a.webp", "64 stickers — original 16 by @wr3162 + first 48 community additions"),
    ("2026-12-29-a.webp", "16 stickers — 29 December 2026"),
    ("2026-12-29-b.webp", "28 stickers — 29 December 2026"),
    ("2026-12-30-a.webp", "8 stickers — Unicode & IRG set (30 December 2026)"),
)


def render(*, img_prefix: str = "../../stickers/") -> str:
    local = [s for s in fish_bot.STICKERS if not s.media]
    external = [s for s in fish_bot.STICKERS if s.media]
    prefix = img_prefix.rstrip("/") + "/"

    cards: list[str] = []
    for idx, s in enumerate(local):
        name = html.escape(s.name)
        desc = html.escape(s.meaning)
        src = html.escape(f"{prefix}{s.name}.png", quote=True)
        # First sticker gets high fetch priority; below-the-fold stickers use lazy loading alone.
        img_attrs = 'fetchpriority="high"' if idx == 0 else ('loading="lazy"' if idx >= 12 else "")
        search_val = html.escape(f"{s.name} {s.meaning}".casefold())
        cards.append(
            f'      <li class="card" data-q="{search_val}">\n'
            f'        <button type="button" class="card-btn" data-name="{name}" data-desc="{desc}" data-src="{src}">\n'
            f'          <span class="thumb"><img src="{src}" alt="{name}: {desc}" width="240" height="240" decoding="async" {img_attrs}></span>\n'
            f'          <span class="name">{name}</span>\n'
            f'          <span class="desc">{desc}</span>\n'
            f'        </button>\n'
            f'      </li>'
        )

    ext_rows = "\n".join(
        f'          <li><code>{html.escape(s.name)}</code> — {html.escape(s.meaning)}</li>'
        for s in external
    )

    sheet_items = "\n".join(
        f'      <figure class="sheet">\n'
        f'        <img src="{html.escape(fname)}" alt="{html.escape(caption)}" loading="lazy" decoding="async">\n'
        f'        <figcaption>{html.escape(caption)}</figcaption>\n'
        f'      </figure>'
        for fname, caption in SHEETS
    )

    total = len(fish_bot.STICKERS)
    local_count = len(local)
    ext_count = len(external)

    return f"""<!doctype html>
<html lang="zh-Hant">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="light dark">
<title>大肥魚表情集 · Stickers of 大肥魚</title>
<style>
  :root {{
    --bg-light: #fafaf9;
    --bg-dark: #121215;
    --surface-light: #ffffff;
    --surface-dark: #1c1c21;
    --thumb-light: #f4f4f5;
    --thumb-dark: #27272e;
    --fg-light: #18181b;
    --fg-dark: #f4f4f5;
    --muted-light: #52525b;
    --muted-dark: #a1a1aa;
    --border-light: #e4e4e7;
    --border-dark: #2e2e36;
    --accent-light: #1d4ed8;
    --accent-dark: #60a5fa;

    --bg: var(--bg-light);
    --surface: var(--surface-light);
    --thumb: var(--thumb-light);
    --fg: var(--fg-light);
    --muted: var(--muted-light);
    --border: var(--border-light);
    --accent: var(--accent-light);

    @media (prefers-color-scheme: dark) {{
      --bg: var(--bg-dark);
      --surface: var(--surface-dark);
      --thumb: var(--thumb-dark);
      --fg: var(--fg-dark);
      --muted: var(--muted-dark);
      --border: var(--border-dark);
      --accent: var(--accent-dark);
    }}

    @supports (color: light-dark(white, black)) {{
      --bg: light-dark(var(--bg-light), var(--bg-dark));
      --surface: light-dark(var(--surface-light), var(--surface-dark));
      --thumb: light-dark(var(--thumb-light), var(--thumb-dark));
      --fg: light-dark(var(--fg-light), var(--fg-dark));
      --muted: light-dark(var(--muted-light), var(--muted-dark));
      --border: light-dark(var(--border-light), var(--border-dark));
      --accent: light-dark(var(--accent-light), var(--accent-dark));
    }}

    color-scheme: light dark;
    accent-color: var(--accent);
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0;
    background: var(--bg);
    color: var(--fg);
    font: 15px/1.55 system-ui, -apple-system, "Noto Sans CJK TC", sans-serif;
  }}
  .wrap {{ max-width: 1180px; margin: 0 auto; padding: 24px 16px 56px; }}
  header {{ display: flex; flex-wrap: wrap; align-items: baseline; justify-content: space-between; gap: 12px 20px; margin-bottom: 20px; }}
  h1 {{ margin: 0; font-size: 1.5rem; letter-spacing: 0.01em; }}
  .counts {{ color: var(--muted); font-size: 0.92rem; }}
  .search-bar {{ display: flex; align-items: center; gap: 10px; margin-bottom: 20px; }}
  .search-bar input {{
    flex: 1;
    max-width: 420px;
    padding: 9px 12px;
    border: 1px solid var(--border);
    border-radius: 8px;
    background: var(--surface);
    color: var(--fg);
    font: inherit;
  }}
  .search-bar output {{ color: var(--muted); font-size: 0.9rem; }}
  .grid {{
    list-style: none;
    margin: 0;
    padding: 0;
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(156px, 1fr));
    gap: 12px;
  }}
  .card[hidden] {{ display: none; }}
  .card-btn {{
    width: 100%;
    height: 100%;
    display: flex;
    flex-direction: column;
    align-items: center;
    text-align: center;
    gap: 6px;
    padding: 10px;
    border: 1px solid var(--border);
    border-radius: 12px;
    background: var(--surface);
    color: inherit;
    font: inherit;
    cursor: pointer;
    transition: border-color 120ms ease, transform 120ms ease;
  }}
  .card-btn:hover, .card-btn:focus-visible {{ border-color: var(--accent); transform: translateY(-1px); outline: none; }}
  .thumb {{
    width: 100%;
    aspect-ratio: 1 / 1;
    display: grid;
    place-items: center;
    background: var(--thumb);
    border-radius: 8px;
    overflow: hidden;
    padding: 6px;
  }}
  .thumb img {{ width: 100%; height: 100%; object-fit: contain; display: block; }}
  .name {{ font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 0.88rem; font-weight: 600; }}
  .desc {{ font-size: 0.78rem; color: var(--muted); display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }}
  h2 {{ margin: 36px 0 12px; font-size: 1.15rem; }}
  .sheets {{ display: grid; gap: 16px; }}
  .sheet {{ margin: 0; padding: 12px; border: 1px solid var(--border); border-radius: 12px; background: var(--surface); }}
  .sheet img {{ width: 100%; height: auto; display: block; border-radius: 8px; background: #fff; }}
  .sheet figcaption {{ margin-top: 8px; font-size: 0.88rem; color: var(--muted); }}
  .original-list {{ columns: 2 280px; column-gap: 24px; padding-left: 18px; color: var(--muted); font-size: 0.88rem; }}
  .original-list code {{ color: var(--fg); }}
  dialog {{
    border: 1px solid var(--border);
    border-radius: 14px;
    background: var(--surface);
    color: var(--fg);
    padding: 18px;
    max-width: min(440px, 92vw);
    width: 100%;
  }}
  dialog::backdrop {{ background: rgba(0, 0, 0, 0.55); backdrop-filter: blur(2px); }}
  .lb-head {{ display: flex; justify-content: space-between; align-items: center; gap: 12px; margin-bottom: 12px; }}
  .lb-head h3 {{ margin: 0; font-family: ui-monospace, monospace; font-size: 1.05rem; }}
  .lb-close {{
    border: 1px solid var(--border);
    border-radius: 8px;
    background: var(--thumb);
    color: var(--fg);
    padding: 4px 10px;
    font: inherit;
    cursor: pointer;
  }}
  .lb-img-wrap {{ display: grid; place-items: center; background: var(--thumb); border-radius: 10px; padding: 16px; margin-bottom: 12px; }}
  .lb-img-wrap img {{ width: 240px; height: 240px; max-width: 100%; height: auto; object-fit: contain; }}
  .lb-desc {{ margin: 0 0 10px; color: var(--muted); font-size: 0.92rem; }}
  .lb-link {{ color: var(--accent); font-size: 0.88rem; text-decoration: none; }}
  .lb-link:hover {{ text-decoration: underline; }}
  @media (max-width: 520px) {{
    .grid {{ grid-template-columns: repeat(auto-fill, minmax(132px, 1fr)); gap: 8px; }}
  }}
</style>
</head>
<body>
  <main class="wrap">
    <header>
      <h1>大肥魚表情集 · Stickers of 大肥魚</h1>
      <span class="counts">{total} stickers ({local_count} in repository · {ext_count} original set by @wr3162)</span>
    </header>
    <div class="search-bar">
      <input id="filter" type="search" placeholder="Filter by name or mood (e.g. poem, book, whale, 詩)…" aria-label="Filter stickers">
      <output id="shown" for="filter">{local_count} / {local_count}</output>
    </div>
    <ul class="grid" id="grid">
{chr(10).join(cards)}
    </ul>

    <h2>Overview Sheets</h2>
    <div class="sheets">
{sheet_items}
    </div>

    <h2>Original 16 Stickers</h2>
    <p class="counts">By Nobu.Mashiro (<a class="lb-link" href="https://x.com/wr3162/status/2122581552219734149" rel="noopener noreferrer">@wr3162</a>); shown on the first sheet above and fetched directly from the original post by the bot.</p>
    <ul class="original-list">
{ext_rows}
    </ul>
  </main>

  <dialog id="lightbox" closedby="any" aria-labelledby="lb-title">
    <form method="dialog">
      <div class="lb-head">
        <h3 id="lb-title"></h3>
        <button type="submit" class="lb-close">Close</button>
      </div>
      <div class="lb-img-wrap"><img id="lb-img" alt="" width="240" height="240"></div>
      <p id="lb-desc" class="lb-desc"></p>
      <a id="lb-link" class="lb-link" target="_blank" rel="noopener noreferrer">Open PNG</a>
    </form>
  </dialog>

  <script>
    const input = document.getElementById('filter');
    const shown = document.getElementById('shown');
    const cards = Array.from(document.querySelectorAll('#grid .card'));
    const total = {json.dumps(local_count)};
    input.addEventListener('input', () => {{
      const q = input.value.trim().toLowerCase();
      let count = 0;
      for (const card of cards) {{
        const match = !q || card.dataset.q.includes(q);
        card.hidden = !match;
        if (match) count += 1;
      }}
      shown.textContent = `${{count}} / ${{total}}`;
    }});

    const dialog = document.getElementById('lightbox');
    const lbTitle = document.getElementById('lb-title');
    const lbImg = document.getElementById('lb-img');
    const lbDesc = document.getElementById('lb-desc');
    const lbLink = document.getElementById('lb-link');

    document.getElementById('grid').addEventListener('click', (event) => {{
      const btn = event.target.closest('.card-btn');
      if (!btn) return;
      lbTitle.textContent = btn.dataset.name;
      lbImg.src = btn.dataset.src;
      lbImg.alt = `${{btn.dataset.name}}: ${{btn.dataset.desc}}`;
      lbDesc.textContent = btn.dataset.desc;
      lbLink.href = btn.dataset.src;
      dialog.showModal();
    }});

    if (!('closedBy' in HTMLDialogElement.prototype)) {{
      dialog.addEventListener('click', (event) => {{
        if (event.target !== dialog) return;
        const rect = dialog.getBoundingClientRect();
        const inside = rect.top <= event.clientY && event.clientY <= rect.top + rect.height
          && rect.left <= event.clientX && event.clientX <= rect.left + rect.width;
        if (!inside) dialog.close();
      }});
    }}
  </script>
</body>
</html>
"""


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate the 大肥魚 sticker gallery HTML page.")
    parser.add_argument("--out", type=Path, default=OUT_FILE, help="Output HTML path")
    parser.add_argument("--img-prefix", default="../../stickers/", help="URL prefix for sticker PNGs")
    args = parser.parse_args()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(render(img_prefix=args.img_prefix), encoding="utf-8")


if __name__ == "__main__":
    main()
