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
          nodes{name languages(first:10){edges{size node{name}}}}}}}""")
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
        if repo["name"] == GITHUB_USER:  # le dépôt du profil ne compte pas
            continue
        for edge in repo["languages"]["edges"]:
            name = edge["node"]["name"]
            if name != "Makefile":
                languages[name] = languages.get(name, 0) + edge["size"]

    return days, languages, fetch_leetcode()


def fetch_leetcode():
    """Problèmes résolus par difficulté et soumissions par jour."""
    query = """query($u:String!,$y:Int!){matchedUser(username:$u){
        submitStatsGlobal{acSubmissionNum{difficulty count}}
        userCalendar(year:$y){submissionCalendar}}}"""
    headers = {"User-Agent": "Mozilla/5.0", "Referer": "https://leetcode.com/"}
    this_year = dt.datetime.now(dt.timezone.utc).year
    solved, calendar = {}, {}
    for year in (this_year - 1, this_year):
        user = post("https://leetcode.com/graphql", query, {"u": LEETCODE_USER, "y": year}, headers)["matchedUser"]
        solved = {row["difficulty"]: row["count"] for row in user["submitStatsGlobal"]["acSubmissionNum"]}
        for stamp, count in json.loads(user["userCalendar"]["submissionCalendar"] or "{}").items():
            calendar[dt.datetime.fromtimestamp(int(stamp), dt.timezone.utc).date()] = count
    return solved, calendar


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


def panel(t, height, label):
    return [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 {height}" width="1200" height="{height}" '
            f'role="img" aria-label="{label}">',
            f'<rect x=".75" y=".75" width="1198.5" height="{height - 1.5}" rx="14" fill="{t["bg"]}" '
            f'stroke="{t["line"]}" stroke-width="1.5"/>']


def separator(t, x):
    return f'<rect x="{x}" y="40" width="1.5" height="164" fill="{t["line"]}"/>'


def figure(t, x, value, label):
    return [text(x, 108, value, 56, t["ink"], 700), text(x, 146, label, 21, t["muted"])]


def render_github(theme, days, languages, today):
    t = THEMES[theme]
    current, longest = streaks(days, today)
    out = panel(t, 240, "Statistiques GitHub") + [separator(t, 348), separator(t, 678)]
    out += figure(t, 56, f"{sum(days.values()):,}".replace(",", " "), "contributions")
    out.append(text(56, 190, f"depuis {min(d for d in days if days[d]):%m/%Y}", 21, t["accent"]))
    out += figure(t, 388, f"{current} j", "série en cours")
    out.append(text(388, 190, f"record : {longest} j", 21, t["accent"]))

    total = sum(languages.values()) or 1
    for i, (name, size) in enumerate(sorted(languages.items(), key=lambda kv: -kv[1])[:4]):
        y = 68 + i * 36
        share = size / total
        out += [text(720, y + 7, name, 21, t["muted"]),
                f'<rect x="880" y="{y - 4}" width="180" height="9" rx="4.5" fill="{t["line"]}"/>',
                f'<rect x="880" y="{y - 4}" width="{max(9, 180 * share):.0f}" height="9" rx="4.5" fill="{t["accent"]}"/>',
                text(1144, y + 7, f"{share * 100:.0f} %", 21, t["ink"], anchor="end")]
    out.append("</svg>")
    return "\n".join(out)


def render_leetcode(theme, solved, calendar, today):
    t = THEMES[theme]
    out = panel(t, 430, "Statistiques LeetCode")
    for i, (key, label) in enumerate((("All", "problèmes résolus"), ("Easy", "faciles"),
                                      ("Medium", "moyens"), ("Hard", "difficiles"))):
        x = 56 + i * 284
        out += figure(t, x, solved.get(key, 0), label)
        if i:
            out.append(separator(t, x - 40))

    start = today - dt.timedelta(days=(today.weekday() + 1) % 7 + 52 * 7)
    year = [calendar.get(start + dt.timedelta(days=i), 0) for i in range((today - start).days + 1)]
    peak = max(year, default=0) or 1
    for i, count in enumerate(year):
        week, weekday = divmod(i, 7)
        level = 0 if not count else min(4, 1 + int(3 * (count / peak) ** 0.5))
        fill, opacity = (t["line"], 1) if not level else (t["accent"], (0.3, 0.5, 0.75, 1)[level - 1])
        out.append(f'<rect x="{56 + week * 20.63:.1f}" y="{242 + weekday * 20}" width="15.5" height="15.5" '
                   f'rx="3" fill="{fill}" fill-opacity="{opacity}"/>')
    out.append(text(56, 406, "Soumissions LeetCode des 12 derniers mois", 19, t["muted"]))
    out.append(text(1144, 406, f"Mis à jour le {today:%d/%m/%Y}", 19, t["muted"], anchor="end"))
    out.append("</svg>")
    return "\n".join(out)


def write(folder, days, languages, leetcode, today):
    solved, calendar = leetcode
    os.makedirs(folder, exist_ok=True)
    for theme in THEMES:
        for name, svg in (("github", render_github(theme, days, languages, today)),
                          ("leetcode", render_leetcode(theme, solved, calendar, today))):
            with open(f"{folder}/{name}-{theme}.svg", "w", encoding="utf-8") as file:
                file.write(svg)


def main():
    today = dt.datetime.now(dt.timezone.utc).date()
    write("dist", *fetch(), today)


if __name__ == "__main__":
    main()
