#!/usr/bin/env python3
"""Télécharge le drapeau de chaque territoire et l'intègre dans index.html entre les
repères FLAGS_BEGIN / FLAGS_END.
  - SVG (flag-icons, 4x3) quand il est léger, étiré librement (preserveAspectRatio=none)
  - sinon PNG 320 px (flagcdn.com) pour les drapeaux à armoiries très lourds
Usage : python3 tools/build_flags.py ne_50m_admin_0_countries.geojson index.html"""
import json, re, sys, base64, subprocess
from concurrent.futures import ThreadPoolExecutor

geo, html = sys.argv[1], sys.argv[2]
src = open(html, encoding='utf8').read()
ids = re.findall(r'\["([A-Z]{3})","[^"]+",[0-9.]+,[0-9.]+,"[A-Za-z]{2}"', src)
iso2 = {}
for f in json.load(open(geo, encoding='utf8'))['features']:
    p = f['properties']; c = p['ISO_A2_EH']
    if c and c != '-99': iso2[p['ADM0_A3']] = c.lower()
iso2.update({'KOS': 'xk', 'PSX': 'ps', 'SAH': 'eh', 'TWN': 'tw', 'FRA': 'fr', 'NOR': 'no', 'SDS': 'ss'})
LIMIT = 30000

def curl(url):
    r = subprocess.run(['curl', '-sS', '-m', '40', '-f', url], capture_output=True)
    return r.stdout if r.returncode == 0 else None

def fetch(tid):
    code = iso2.get(tid)
    if not code: return tid, None
    svg = curl('https://cdn.jsdelivr.net/gh/lipis/flag-icons@7.2.3/flags/4x3/%s.svg' % code)
    if svg and len(svg) <= LIMIT and b'<svg' in svg:
        svg = svg.replace(b'<svg ', b'<svg preserveAspectRatio="none" width="640" height="480" ', 1)
        return tid, 'data:image/svg+xml;base64,' + base64.b64encode(svg).decode()
    png = curl('https://flagcdn.com/w320/%s.png' % code)
    if png and png[:4] == b'\x89PNG':
        return tid, 'data:image/png;base64,' + base64.b64encode(png).decode()
    return tid, None

with ThreadPoolExecutor(12) as ex:
    res = list(ex.map(fetch, ids))
flags = {t: u for t, u in res if u}
missing = [t for t, u in res if not u]
block = 'const FLAGS=' + json.dumps(flags, separators=(',', ':')) + ';'
src = re.sub(r'/\*FLAGS_BEGIN\*/.*?/\*FLAGS_END\*/', lambda m: '/*FLAGS_BEGIN*/\n' + block + '\n/*FLAGS_END*/', src, flags=re.S)
open(html, 'w', encoding='utf8').write(src)
sys.stderr.write('drapeaux: %d/%d, manquants: %s, taille: %d Ko\n' % (len(flags), len(ids), missing, len(block) // 1024))
