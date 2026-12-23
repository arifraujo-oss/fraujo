#!/usr/bin/env python3
"""Atualiza links do FraujoTV.m3u8 cruzando com listas oficiais do iptv-org (BR, UK, US, CA)."""

import os
import re
import sys
import unicodedata
import urllib.request
from pathlib import Path

REPO = "arifraujo-oss/fraujo"
BRANCH = "main"
RAW_URL = f"https://raw.githubusercontent.com/{REPO}/{BRANCH}/FraujoTV.m3u8"

OFFICIAL_URLS = [
    "https://iptv-org.github.io/iptv/countries/br.m3u",
    "https://iptv-org.github.io/iptv/countries/uk.m3u",
    "https://iptv-org.github.io/iptv/countries/us.m3u",
    "https://iptv-org.github.io/iptv/countries/ca.m3u",
]

STOPWORDS = {
    'hd', 'sd', 'brasil', 'brazil', 'latin', 'america', 'pt', 'pt-br', 'ptbr',
    '720p', '1080p', '1080i', '480p', '360p', '582p', 'uk', 'us', 'ca', 'canada',
    'united', 'kingdom', 'states',
}


def normalize(name: str) -> str:
    s = re.sub(r'\(\d+p\)', '', name, flags=re.IGNORECASE)
    s = re.sub(r'\(\d+i\)', '', s, flags=re.IGNORECASE)
    s = s.lower()
    s = unicodedata.normalize('NFKD', s).encode('ascii', 'ignore').decode('ascii')
    s = re.sub(r'[^a-z0-9\s]', ' ', s)
    return re.sub(r'\s+', ' ', s).strip()


def keywords(name: str):
    return [w for w in normalize(name).split() if w not in STOPWORDS]


def fetch(url: str) -> str:
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read().decode('utf-8', errors='replace')


def parse_m3u(text: str):
    lines = text.splitlines()
    channels = []
    i = 0
    while i < len(lines):
        line = lines[i]
        if line.startswith('#EXTINF:'):
            extinf = line
            name = extinf.split(',', 1)[-1].strip() if ',' in extinf else ''
            opts = []
            i += 1
            while i < len(lines) and lines[i].startswith('#EXTVLCOPT:'):
                opts.append(lines[i])
                i += 1
            url = ''
            if i < len(lines) and not lines[i].startswith('#'):
                url = lines[i].strip()
                i += 1
            channels.append({'extinf': extinf, 'name': name, 'opts': opts, 'url': url})
        else:
            i += 1
    return channels


def build_index(official_texts):
    index_exato = {}
    all_official = []
    for text in official_texts:
        for ch in parse_m3u(text):
            all_official.append(ch)
            n = normalize(ch['name'])
            index_exato.setdefault(n, []).append(ch)
    return index_exato, all_official


def find_replacement(ch, index_exato, all_official):
    n_exato = normalize(ch['name'])
    if n_exato in index_exato:
        return index_exato[n_exato][0]['url']

    kw_old = set(keywords(ch['name']))
    if not kw_old:
        return None

    best = None
    best_score = -1
    best_len = 9999
    for c in all_official:
        kw_new = set(keywords(c['name']))
        inter = kw_old & kw_new
        if inter:
            score = len(inter)
            nome_len = len(c['name'])
            if score > best_score or (score == best_score and nome_len < best_len):
                best_score = score
                best = c
                best_len = nome_len
    return best['url'] if best else None


def main():
    try:
        current_text = fetch(RAW_URL)
    except Exception as e:
        print(f"Erro ao baixar playlist atual: {e}")
        sys.exit(1)

    current_channels = parse_m3u(current_text)
    print(f"Canais na playlist atual: {len(current_channels)}")

    official_texts = []
    for url in OFFICIAL_URLS:
        try:
            t = fetch(url)
            official_texts.append(t)
            print(f"Baixado: {url} ({len(t)} bytes)")
        except Exception as e:
            print(f"Aviso: falha ao baixar {url}: {e}")

    index_exato, all_official = build_index(official_texts)
    print(f"Canais oficiais indexados: {len(all_official)}")

    updated = 0
    out_lines = ['#EXTM3U']

    for ch in current_channels:
        new_url = find_replacement(ch, index_exato, all_official)
        url = new_url if new_url else ch['url']
        if new_url:
            updated += 1
        out_lines.append(ch['extinf'])
        for o in ch['opts']:
            out_lines.append(o)
        out_lines.append(url)

    new_text = '\n'.join(out_lines) + '\n'

    if new_text == current_text:
        print("Nenhuma mudança necessária.")
        return

    print(f"Links atualizados: {updated} de {len(current_channels)}")

    path = Path("FraujoTV.m3u8")
    path.write_text(new_text, encoding='utf-8')

    token = os.environ.get("GH_PAT")
    if not token:
        print("ERRO: GH_PAT não definida. Não foi possível fazer push.")
        sys.exit(1)

    import subprocess
    subprocess.run(["git", "config", "user.name", "github-actions[bot]"], check=True)
    subprocess.run(["git", "config", "user.email", "github-actions[bot]@users.noreply.github.com"], check=True)

    subprocess.run(
        ["git", "config", "--local", "--unset-all", "http.https://github.com/.extraheader"],
        check=False,
    )
    remote_url = f"https://x-access-token:{token}@github.com/{REPO}.git"
    subprocess.run(["git", "remote", "set-url", "origin", remote_url], check=True)

    subprocess.run(["git", "add", "FraujoTV.m3u8"], check=True)

    result = subprocess.run(["git", "diff", "--cached", "--quiet"], capture_output=True)
    if result.returncode == 0:
        print("Nenhuma mudança para commitar.")
        return

    subprocess.run(["git", "commit", "-m", "atualiza links IPTV via iptv-org [skip ci]"], check=True)
    subprocess.run(["git", "push", "origin", BRANCH], check=True)
    print("Push realizado com sucesso.")


if __name__ == "__main__":
    main()
