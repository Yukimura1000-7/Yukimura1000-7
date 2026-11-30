#!/usr/bin/env python3
"""Генерация статичных SVG-карточек статистики для профиля.

Карточки лежат в assets/ и обновляются workflow-ем .github/workflows/refresh-cards.yml.
Никаких сторонних сервисов: всё считается по GitHub REST API и рисуется здесь же.

    python3 tools/make_cards.py            # обычный запуск (нужен интернет)
    CARDS_DATA_JSON=dump.json python3 ...  # рисовать по ранее сохранённым данным

Переменные окружения:
    GH_USER         — логин (по умолчанию Yukimura1000-7)
    GITHUB_TOKEN    — токен, поднимает лимит API с 60 до 5000 запросов в час
    CARDS_DATA_JSON — путь к JSON с уже собранными данными (для отладки)
"""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone

USER = os.environ.get("GH_USER", "Yukimura1000-7")
TOKEN = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN") or ""
API = "https://api.github.com"
SKIP_REPOS = {"clone"}  # большие клоны чужих репозиториев — в статистику не берём

BG = "#0B1220"
BORDER = "#1B2740"
TITLE = "#7C90B0"
TEXT = "#E6EDF7"
MUTED = "#8FA3C0"
BAR_BG = "#16233A"
FOOT = "#55677F"
PALETTE = ["#8B5CF6", "#22D3EE", "#34D399", "#FBBF24", "#F472B6", "#94A3B8"]

FONT = ("-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, "
        "'Helvetica Neue', Arial, sans-serif")


def api_get(url: str) -> tuple[object, dict]:
    req = urllib.request.Request(url, headers={
        "Accept": "application/vnd.github+json",
        "User-Agent": "profile-stat-cards",
        **({"Authorization": f"Bearer {TOKEN}"} if TOKEN else {}),
    })
    with urllib.request.urlopen(req, timeout=25) as resp:
        return json.load(resp), dict(resp.headers)


def collect() -> dict:
    user, _ = api_get(f"{API}/users/{USER}")
    repos, _ = api_get(f"{API}/users/{USER}/repos?per_page=100&type=owner")

    languages: dict[str, dict[str, int]] = {}
    for repo in repos:
        if repo["fork"] or repo["name"] in SKIP_REPOS:
            continue
        try:
            data, _ = api_get(repo["languages_url"])
            languages[repo["name"]] = data
        except (urllib.error.URLError, urllib.error.HTTPError) as exc:
            print(f"  пропускаю языки {repo['name']}: {exc}", file=sys.stderr)

    commits = None
    try:
        found, _ = api_get(f"{API}/search/commits?q=author:{USER}")
        commits = found.get("total_count")
    except (urllib.error.URLError, urllib.error.HTTPError) as exc:
        print(f"  не удалось узнать число коммитов: {exc}", file=sys.stderr)

    return {"user": user, "repos": repos, "langs": languages, "commits_total": commits}


def summarise(data: dict) -> dict:
    user = data["user"]
    repos = [r for r in data["repos"] if not r["fork"] and r["name"] not in SKIP_REPOS]

    bytes_by_lang: dict[str, int] = {}
    for repo_name, langs in data["langs"].items():
        if repo_name in SKIP_REPOS:
            continue
        for name, size in langs.items():
            bytes_by_lang[name] = bytes_by_lang.get(name, 0) + int(size)

    total = sum(bytes_by_lang.values()) or 1
    top = sorted(bytes_by_lang.items(), key=lambda kv: -kv[1])[:5]
    languages = [(name, 100.0 * size / total) for name, size in top]

    return {
        "repos": user.get("public_repos", len(repos)),
        "stars": sum(int(r.get("stargazers_count", 0)) for r in repos),
        "commits": data.get("commits_total"),
        "followers": user.get("followers", 0),
        "languages": languages,
    }


def esc(text: str) -> str:
    return (text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


def plural(n: int, one: str, few: str, many: str) -> str:
    if n % 10 == 1 and n % 100 != 11:
        return one
    if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
        return few
    return many


def card_frame(title: str, stamp: str) -> str:
    return f'''  <defs>
    <linearGradient id="accent" x1="24" y1="0" x2="150" y2="0" gradientUnits="userSpaceOnUse">
      <stop offset="0" stop-color="#8B5CF6"/>
      <stop offset="1" stop-color="#22D3EE"/>
    </linearGradient>
  </defs>
  <rect x="0.5" y="0.5" width="439" height="199" rx="14" fill="{BG}" stroke="{BORDER}"/>
  <circle cx="26" cy="31" r="3" fill="#8B5CF6"/>
  <text x="38" y="35" font-family="{FONT}" font-size="10.5" font-weight="700"
        letter-spacing="2.4" fill="{TITLE}">{esc(title)}</text>
  <rect x="24" y="48" width="126" height="2" rx="1" fill="url(#accent)" opacity="0.9"/>
  <text x="416" y="186" text-anchor="end" font-family="{FONT}" font-size="9" fill="{FOOT}">{esc(stamp)}</text>
'''


def stats_svg(s: dict, stamp: str) -> str:
    commits = "—" if s["commits"] is None else str(s["commits"])
    stars = s["stars"]
    cells = [
        (24, 100, str(s["repos"]), plural(s["repos"], "репозиторий", "репозитория", "репозиториев")),
        (240, 100, commits, plural(s["commits"] or 0, "коммит", "коммита", "коммитов")),
        (24, 168, str(stars), plural(stars, "звезда", "звезды", "звёзд")),
        (240, 168, str(s["followers"]), plural(s["followers"], "подписчик", "подписчика", "подписчиков")),
    ]
    body = ""
    for x, y, value, label in cells:
        body += (f'  <text x="{x}" y="{y}" font-family="{FONT}" font-size="34" font-weight="700" '
                 f'fill="{TEXT}">{esc(value)}</text>\n')
        body += (f'  <text x="{x}" y="{y + 20}" font-family="{FONT}" font-size="11" '
                 f'fill="{MUTED}">{esc(label)}</text>\n')
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="440" height="200" viewBox="0 0 440 200" '
            f'role="img" aria-label="Статистика GitHub">\n'
            f'  <title>Статистика GitHub</title>\n'
            + card_frame("СТАТИСТИКА", stamp) + body + '</svg>\n')


def langs_svg(s: dict, stamp: str) -> str:  # stamp не рисуется: не хватает места под 5 строк
    body = ""
    rows = s["languages"] or [("—", 0.0)]
    y = 76
    for index, (name, share) in enumerate(rows):
        color = PALETTE[index % len(PALETTE)]
        width = max(2.0, 236.0 * share / 100.0)
        body += (f'  <text x="24" y="{y}" font-family="{FONT}" font-size="12.5" font-weight="600" '
                 f'fill="{TEXT}">{esc(name)}</text>\n')
        body += (f'  <rect x="132" y="{y - 10}" width="236" height="9" rx="4.5" fill="{BAR_BG}"/>\n')
        body += (f'  <rect x="132" y="{y - 10}" width="{width:.1f}" height="9" rx="4.5" fill="{color}"/>\n')
        body += (f'  <text x="416" y="{y}" text-anchor="end" font-family="{FONT}" font-size="11.5" '
                 f'fill="{MUTED}">{share:.1f}%</text>\n')
        y += 26
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="440" height="200" viewBox="0 0 440 200" '
            f'role="img" aria-label="Языки программирования">\n'
            f'  <title>Языки программирования</title>\n'
            + card_frame("ЯЗЫКИ", "") + body + '</svg>\n')


def main() -> int:
    cache = os.environ.get("CARDS_DATA_JSON")
    if cache and os.path.exists(cache):
        data = json.load(open(cache, encoding="utf-8"))
        print(f"данные из кеша {cache}")
    else:
        print(f"собираю данные для {USER}")
        data = collect()

    summary = summarise(data)
    stamp = "обновлено " + datetime.now(timezone.utc).strftime("%d.%m.%Y")

    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    out = os.path.join(root, "assets")
    os.makedirs(out, exist_ok=True)

    stats_path = os.path.join(out, "stats.svg")
    langs_path = os.path.join(out, "langs.svg")
    open(stats_path, "w", encoding="utf-8").write(stats_svg(summary, stamp))
    open(langs_path, "w", encoding="utf-8").write(langs_svg(summary, stamp))

    print(f"  {stats_path}")
    print(f"  {langs_path}")
    print(f"  репозиториев {summary['repos']}, коммитов {summary['commits']}, "
          f"языков {len(summary['languages'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
