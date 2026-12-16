#!/usr/bin/env python3
"""Auto-update angka di assets/stats.svg langsung dari GitHub API.
Dijalankan GitHub Actions (schedule tiap 6 jam / manual). Stdlib saja, tanpa dependensi.

Yang diupdate: bintang (semua repo), jumlah repo, followers, kontribusi 12 bulan,
lebar & persen bar bahasa (C++/C/Python/Go dihitung dari bahasa utama tiap repo).
Gagal di satu bagian = bagian itu dilewati (angka lama dipertahankan)."""
import json
import os
import re
import sys
import urllib.request
from collections import Counter

USER = "Katon17"
TOKEN = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN") or ""
SVG = "assets/stats.svg"
BAR_LANGS = ["C++", "C", "Python", "Go"]  # key: cpp, c, py, go
BAR_KEYS = {"C++": "cpp", "C": "c", "Python": "py", "Go": "go"}


def _headers():
    h = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "profile-stats-bot",
    }
    if TOKEN:
        h["Authorization"] = f"Bearer {TOKEN}"
    return h


def rest(path):
    req = urllib.request.Request(
        "https://api.github.com" + path,
        headers=_headers(),
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def graphql(query):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query}).encode(),
        headers={
            **_headers(),
            "Content-Type": "application/json",
        },
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def set_text(svg, eid, value):
    """Ganti konten teks pertama di elemen ber-id (menghormati child <animate>)."""
    pat = re.compile(rf'(<text[^>]*id="{eid}"[^>]*>)[^<]*(<)')
    out, n = pat.subn(lambda m: m.group(1) + str(value) + "\n    " + m.group(2), svg)
    if n != 1:
        print(f"  ! id '{eid}' tidak ditemukan (n={n})")
        return svg, False
    return out, True


def main():
    print(f"update_stats: user={USER} token={'ada' if TOKEN else 'TIDAK ADA'}")

    # 1. REST: profil + daftar repo
    profile = rest(f"/users/{USER}")
    repos = rest(f"/users/{USER}/repos?per_page=100&sort=updated")
    followers = profile["followers"]
    n_repos = profile["public_repos"]
    stars = sum(r.get("stargazers_count", 0) for r in repos)
    print(f"  stars={stars} repos={n_repos} followers={followers}")

    # 2. Kontribusi 12 bulan (GraphQL) — gagal = skip
    contrib = None
    try:
        q = (
            '{{ user(login: "{u}") {{ contributionsCollection '
            "{{ contributionCalendar {{ totalContributions }} }} }} }}"
        ).format(u=USER)
        g = graphql(q)
        contrib = g["data"]["user"]["contributionsCollection"]["contributionCalendar"][
            "totalContributions"
        ]
        print(f"  contributions={contrib}")
    except Exception as e:
        print(f"  ! kontribusi dilewati: {e}")

    # 3. Bar bahasa: hitung dari bahasa utama repo (kecuali repo profile sendiri)
    langs = Counter(
        r["language"]
        for r in repos
        if r.get("language") in BAR_LANGS and r["name"] != USER
    )
    total = sum(langs.values())
    print(f"  bahasa: {dict(langs)} total={total}")

    svg = open(SVG).read()
    ok = True
    for eid, val in [
        ("stat-stars", stars),
        ("stat-repos", n_repos),
        ("stat-followers", followers),
    ]:
        svg, good = set_text(svg, eid, val)
        ok = ok and good
    if contrib is not None:
        svg, good = set_text(svg, "stat-contributions", contrib)
        ok = ok and good

    if total > 0:
        for lang, key in BAR_KEYS.items():
            frac = langs.get(lang, 0) / total
            w = int(540 * frac + 0.5)
            pct = int(100 * frac + 0.5)
            svg, n1 = re.subn(
                rf'(<rect[^>]*id="bar-{key}"[^>]*\bwidth=")\d+(")',
                lambda m: m.group(1) + str(w) + m.group(2),
                svg,
            )
            svg, n2 = re.subn(
                rf'(<text[^>]*id="pct-{key}"[^>]*>)[^<]*(<)',
                lambda m: m.group(1) + f"{pct}%" + m.group(2),
                svg,
            )
            if n1 != 1 or n2 != 1:
                print(f"  ! bar '{key}' tidak lengkap (rect={n1} pct={n2})")
                ok = False
            else:
                print(f"  bar {lang}: {pct}% w={w}")

    if not ok:
        print("sebagian gagal — tetap lanjut simpan yang berhasil")

    open(SVG, "w").write(svg)
    print(f"ditulis: {SVG} ({len(svg)} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
