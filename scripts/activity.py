"""Génère le panneau d'activité (clair et sombre) affiché sur le profil GitHub."""
import datetime as dt
import json
import os
import urllib.request
from html import escape

GITHUB_USER = "sacha-lma"
LEETCODE_USER = "PochyDerme"
FONT = "'Space Grotesk','Segoe UI',Helvetica,Arial,sans-serif"
THEMES = {
    "light": dict(bg="#f4f2ed", ink="#121316", muted="#5e6066", accent="#a65f00", line="#d6d4d0"),
    "dark": dict(bg="#0c0d0f", ink="#ebe9e4", muted="#979aa1", accent="#f3b45a", line="#2a2b2e"),
}


def post(url, query, variables, headers):
    body = json.dumps({"query": query, "variables": variables}).encode()
    request = urllib.request.Request(url, body, {"Content-Type": "application/json", **headers})
    with urllib.request.urlopen(request, timeout=30) as response:
        payload = json.load(response)
    if payload.get("errors"):
        raise RuntimeError(payload["errors"])
    return payload["data"]


def github(query, **variables):
    headers = {"Authorization": f"bearer {os.environ['GITHUB_TOKEN']}"}
    return post("https://api.github.com/graphql", query, {"login": GITHUB_USER, **variables}, headers)["user"]


def fetch():
    user = github("""query($login:String!){user(login:$login){
        contributionsCollection{contributionYears}
        repositories(first:100,ownerAffiliations:OWNER,isFork:false,privacy:PUBLIC){
          nodes{languages(first:10){edges{size node{name}}}}}}}""")
    days = {}
    for year in user["contributionsCollection"]["contributionYears"]:
        calendar = github("""query($login:String!,$from:DateTime!,$to:DateTime!){user(login:$login){
            contributionsCollection(from:$from,to:$to){contributionCalendar{
              weeks{contributionDays{date contributionCount}}}}}}""",
                          **{"from": f"{year}-01-01T00:00:00Z", "to": f"{year}-12-31T23:59:59Z"})
        for week in calendar["contributionsCollection"]["contributionCalendar"]["weeks"]:
            for day in week["contributionDays"]:
                days[dt.date.fromisoformat(day["date"])] = day["contributionCount"]

    languages = {}
    for repo in user["repositories"]["nodes"]:
        for edge in repo["languages"]["edges"]:
            name = edge["node"]["name"]
            if name != "Makefile":
                languages[name] = languages.get(name, 0) + edge["size"]

    leetcode = post("https://leetcode.com/graphql",
                    "query($u:String!){matchedUser(username:$u){submitStatsGlobal{acSubmissionNum{difficulty count}}}}",
                    {"u": LEETCODE_USER},
                    {"User-Agent": "Mozilla/5.0", "Referer": "https://leetcode.com/"})
    solved = {row["difficulty"]: row["count"]
              for row in leetcode["matchedUser"]["submitStatsGlobal"]["acSubmissionNum"]}
    return days, languages, solved


def streaks(days, today):
    current = longest = run = 0
    for date in sorted(d for d in days if d <= today):
        run = run + 1 if days[date] else 0
        longest = max(longest, run)
        # une journée pas encore terminée ne casse pas la série
        if date != today or days[date]:
            current = run
    return current, longest


def text(x, y, content, size, color, weight=400, anchor="start"):
    return (f'<text x="{x}" y="{y}" font-family="{FONT}" font-size="{size}" font-weight="{weight}" '
            f'text-anchor="{anchor}" fill="{color}">{escape(str(content))}</text>')


def render(theme, days, languages, solved, today):
    t = THEMES[theme]
    start = today - dt.timedelta(days=(today.weekday() + 1) % 7 + 52 * 7)
    year = [(start + dt.timedelta(days=i), days.get(start + dt.timedelta(days=i), 0))
            for i in range((today - start).days + 1)]
    current, longest = streaks(days, today)
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 430" width="1200" height="430" '
           f'role="img" aria-label="Activité GitHub et LeetCode">',
           f'<rect x=".75" y=".75" width="1198.5" height="428.5" rx="14" fill="{t["bg"]}" stroke="{t["line"]}" stroke-width="1.5"/>']

    for x in (428, 828):
        out.append(f'<rect x="{x}" y="40" width="1.5" height="164" fill="{t["line"]}"/>')

    out += [text(56, 62, "GitHub", 24, t["ink"], 700),
            text(56, 132, f"{sum(days.values()):,}".replace(",", " "), 56, t["ink"], 700),
            text(56, 166, "contributions", 21, t["muted"]),
            text(56, 200, f"Série : {current} j  ·  record : {longest} j", 21, t["accent"])]

    out.append(text(468, 62, "Langages", 24, t["ink"], 700))
    total = sum(languages.values()) or 1
    for i, (name, size) in enumerate(sorted(languages.items(), key=lambda kv: -kv[1])[:4]):
        y = 102 + i * 33
        share = size / total
        out += [text(468, y + 6, name, 20, t["muted"]),
                f'<rect x="590" y="{y - 4}" width="140" height="8" rx="4" fill="{t["line"]}"/>',
                f'<rect x="590" y="{y - 4}" width="{max(8, 140 * share):.0f}" height="8" rx="4" fill="{t["accent"]}"/>',
                text(788, y + 6, f"{share * 100:.0f} %", 20, t["ink"], anchor="end")]

    out += [text(868, 62, "LeetCode", 24, t["ink"], 700),
            text(868, 132, solved.get("All", 0), 56, t["ink"], 700),
            text(868, 166, "problèmes résolus", 21, t["muted"]),
            text(868, 200, f"Facile {solved.get('Easy', 0)}  ·  Moyen {solved.get('Medium', 0)}  ·  "
                           f"Difficile {solved.get('Hard', 0)}", 21, t["accent"])]

    peak = max((count for _, count in year), default=0) or 1
    for i, (_, count) in enumerate(year):
        week, weekday = divmod(i, 7)
        level = 0 if not count else min(4, 1 + int(3 * (count / peak) ** 0.5))
        fill, opacity = (t["line"], 1) if not level else (t["accent"], (0.3, 0.5, 0.75, 1)[level - 1])
        out.append(f'<rect x="{56 + week * 20.63:.1f}" y="{242 + weekday * 20}" width="15.5" height="15.5" '
                   f'rx="3" fill="{fill}" fill-opacity="{opacity}"/>')
    out.append(text(56, 406, "Contributions GitHub des 12 derniers mois", 19, t["muted"]))
    out.append(text(1144, 406, f"Mis à jour le {today:%d/%m/%Y}", 19, t["muted"], anchor="end"))
    out.append("</svg>")
    return "\n".join(out)


def main():
    today = dt.datetime.now(dt.timezone.utc).date()
    days, languages, solved = fetch()
    os.makedirs("dist", exist_ok=True)
    for theme in THEMES:
        with open(f"dist/activity-{theme}.svg", "w", encoding="utf-8") as file:
            file.write(render(theme, days, languages, solved, today))


if __name__ == "__main__":
    main()
