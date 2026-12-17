"""Update public organization metrics; no private API data or third-party rendering services."""
import datetime as dt
import html
import json
import os
import pathlib
import re
import urllib.parse
import urllib.request
from collections import Counter

ROOT = pathlib.Path(__file__).resolve().parents[1]
ORG = os.environ.get("GITHUB_REPOSITORY_OWNER", "").strip()
START = "<!-- CYZER:ACTIVITY:START -->"
END = "<!-- CYZER:ACTIVITY:END -->"

def fetch(path):
    # Intentionally unauthenticated. Only public API data is accessible.
    req = urllib.request.Request(
        "https://api.github.com" + path,
        headers={"Accept": "application/vnd.github+json", "User-Agent": "cyzer-public-profile"},
    )
    with urllib.request.urlopen(req, timeout=25) as response:
        return json.load(response)

def public_repos(org):
    result = []
    for page in range(1, 101):
        batch = fetch(f"/orgs/{urllib.parse.quote(org)}/repos?type=public&per_page=100&page={page}")
        if not isinstance(batch, list):
            raise RuntimeError("Unexpected API response")
        result.extend(r for r in batch if r.get("private") is False and r.get("visibility") == "public" and not r.get("archived") and not r.get("fork") and r.get("name") not in (".github", ".github-private"))
        if len(batch) < 100:
            return result
    raise RuntimeError("Repository pagination exceeded limit")

def clean(s):
    return html.escape(str(s).replace("\n", " ").replace("\r", " "), quote=False).replace("[", "&#91;").replace("]", "&#93;").replace("|", "&#124;")

def safe_link(url):
    from urllib.parse import urlsplit
    parsed = urlsplit(url or "")
    if parsed.scheme == "https" and parsed.hostname == "github.com":
        return url.replace(" ", "%20").replace("(", "%28").replace(")", "%29")
    raise ValueError("Expected GitHub HTTPS link")

def block(repos, releases, lang):
    en = lang == "en"
    timestamp = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d")
    langs = Counter(r.get("language") for r in repos if r.get("language"))
    count_label = "Active public repositories" if en else "Repositórios públicos não arquivados"
    stars_label = "Public stars" if en else "Estrelas públicas"
    langs_label = "Most common primary languages" if en else "Linguagens principais mais frequentes"
    lines=[f"| {count_label} | {stars_label} |", "| ---: | ---: |", f"| **{len(repos)}** | **{sum(r.get('stargazers_count',0) for r in repos)}** |", "", f"**{langs_label}:** " + (", ".join(clean(l) for l,_ in langs.most_common(6)) or ("No public data yet." if en else "Sem dados públicos ainda.")), "", "**" + ("Recent public releases" if en else "Releases públicas recentes") + "**"]
    if releases:
        for release in releases:
            lines.append(f"- [{clean(release['repo'])} · {clean(release['tag_name'])}]({safe_link(release['html_url'])}) · {release['published_at'][:10]}")
    else:
        lines.append("_No releases found in recently pushed public repositories._" if en else "_Nenhuma release encontrada nos repositórios públicos com push recente._")
    lines.extend(["", f"<sub>{'Last refresh' if en else 'Última atualização'}: {timestamp} UTC · {'Public data only' if en else 'Somente dados públicos'}.</sub>"])
    return "\n".join(lines)

def update(path, body):
    text = path.read_text(encoding="utf-8")
    pattern = re.escape(START) + r".*?" + re.escape(END)
    new, count = re.subn(pattern, lambda _: START+"\n"+body+"\n"+END, text, flags=re.S)
    if count != 1:
        raise RuntimeError(f"Expected exactly one activity block: {path}")
    path.write_text(new, encoding="utf-8")

def main():
    if not re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})", ORG):
        raise RuntimeError("Set GITHUB_REPOSITORY_OWNER to the organization slug")
    repos=public_repos(ORG)
    releases=[]
    # Sample up to ten public repositories with recent pushes. No drafts or private data.
    for repo in sorted(repos,key=lambda r:r.get("pushed_at") or "",reverse=True)[:10]:
        name=urllib.parse.quote(repo["name"], safe="")
        for rel in fetch(f"/repos/{urllib.parse.quote(ORG)}/{name}/releases?per_page=5"):
            if rel.get("draft") or rel.get("prerelease") or not rel.get("published_at"):
                continue
            releases.append({**rel, "repo":repo["name"]})
    releases=sorted(releases,key=lambda r:r["published_at"],reverse=True)[:4]
    for lang, filename in [("pt","README.md"),("en","README.en.md")]:
        update(ROOT / "profile" / filename,block(repos,releases,lang))

if __name__=="__main__":
    main()
