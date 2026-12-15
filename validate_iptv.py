#!/usr/bin/env python3
"""
Validador de playlist M3U para IPTV.
Uso: python validate_iptv.py --sources URL1 URL2 ... --output saida.m3u --bad-output bad.txt
"""
import argparse, sys, gzip, re
from urllib.request import Request, urlopen
from urllib.error import URLError, HTTPError
from http.client import RemoteDisconnected
import ssl

HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
    'Accept': '*/*',
    'Range': 'bytes=0-3000',
}
TIMEOUT = 10
SSL_CTX = ssl.create_default_context()
SSL_CTX.check_hostname = False
SSL_CTX.verify_mode = ssl.CERT_NONE

def fetch_head(url: str) -> bytes:
    req = Request(url, headers=HEADERS, method='HEAD')
    try:
        with urlopen(req, timeout=TIMEOUT, context=SSL_CTX) as r:
            return r.read(3000)
    except (URLError, HTTPError, TimeoutError, RemoteDisconnected, ValueError):
        return b''

def is_valid_m3u(data: bytes) -> bool:
    if not data:
        return False
    if data[:2] == b'\x1f\x8b':
        try:
            data = gzip.decompress(data)
        except Exception:
            return False
    # Rejeita payloads não-M3U conhecidos
    if data.startswith(b'<') or data.startswith(b'<?xml') or data[:4] == b'FLV\x01' or data[:4] == b'\x1aE\xdf\xa3':
        return False
    return data.lstrip().startswith(b'#EXTM3U')

def parse_m3u(content: str):
    lines = content.replace('\r\n', '\n').split('\n')
    i = 0
    while i < len(lines):
        line = lines[i].strip()
        if line.startswith('#EXTINF:'):
            name = line.split(',', 1)[1] if ',' in line else 'Desconhecido'
            j = i + 1
            while j < len(lines) and lines[j].startswith('#'):
                j += 1
            url = lines[j].strip() if j < len(lines) else ''
            if url:
                yield name, url
            i = j + 1
        else:
            i += 1

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--sources', nargs='+', required=True, help='URLs das playlists fonte')
    ap.add_argument('--output', required=True, help='Arquivo M3U de saída (apenas válidos)')
    ap.add_argument('--bad-output', required=True, help='Arquivo de log dos ruins')
    args = ap.parse_args()

    all_entries = []
    for src in args.sources:
        print(f'Baixando {src}...')
        try:
            req = Request(src, headers={'User-Agent': HEADERS['User-Agent']})
            with urlopen(req, timeout=30, context=SSL_CTX) as r:
                raw = r.read()
            if raw[:2] == b'\x1f\x8b':
                raw = gzip.decompress(raw)
            text = raw.decode('utf-8', errors='replace')
            all_entries.extend(parse_m3u(text))
            print(f'  {len(all_entries)} entradas acumuladas')
        except Exception as e:
            print(f'  ERRO ao baixar {src}: {e}', file=sys.stderr)

    print(f'Total de entradas: {len(all_entries)}')
    ok, bad = [], []
    for name, url in all_entries:
        data = fetch_head(url)
        if is_valid_m3u(data):
            ok.append((name, url))
            print(f'  OK: {name}')
        else:
            bad.append((name, url, data[:100] if data else b'(vazio)'))
            print(f'  BAD: {name} -> {url[:80]}')

    # Escreve playlist válida
    with open(args.output, 'w', encoding='utf-8') as f:
        f.write('#EXTM3U\n')
        for name, url in ok:
            f.write(f'#EXTINF:-1,{name}\n{url}\n')
    print(f'✅ {len(ok)} canais válidos salvos em {args.output}')

    # Escreve log dos ruins
    with open(args.bad_output, 'w', encoding='utf-8') as f:
        for name, url, sample in bad:
            f.write(f'{name}\t{url}\t{sample}\n')
    print(f'⚠️  {len(bad)} canais ruins logados em {args.bad_output}')

if __name__ == '__main__':
    main()