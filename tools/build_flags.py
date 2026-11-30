#!/usr/bin/env python3
"""Télécharge le drapeau de chaque territoire (flagcdn.com, PNG 80 px) et l'intègre
dans index.html entre les repères FLAGS_BEGIN / FLAGS_END.
Usage : python3 tools/build_flags.py ne_50m_admin_0_countries.geojson index.html"""
import json, re, sys, base64, subprocess
from concurrent.futures import ThreadPoolExecutor

geo, html = sys.argv[1], sys.argv[2]
src = open(html, encoding='utf8').read()
ids = re.findall(r'\["([A-Z]{3})","[^"]+",[0-9.]+,[0-9.]+,"[A-Za-z]{2}"', src)
iso2 = {}
for f in json.load(open(geo, encoding='utf8'))['features']:
    p = f['properties']
    c = p['ISO_A2_EH']
    if c and c != '-99': iso2[p['ADM0_A3']] = c.lower()
FIX = {'KOS': 'xk', 'PSX': 'ps', 'SAH': 'eh', 'TWN': 'tw', 'FRA': 'fr', 'NOR': 'no', 'SDS': 'ss'}
iso2.update(FIX)

def fetch(tid):
    code = iso2.get(tid)
    if not code: return tid, None
    r = subprocess.run(['curl', '-sS', '-m', '30', '-f', 'https://flagcdn.com/w80/%s.png' % code], capture_output=True)
    return tid, r.stdout if r.returncode == 0 and r.stdout[:4] == b'\x89PNG' else None

with ThreadPoolExecutor(12) as ex:
    res = list(ex.map(fetch, ids))
flags = {tid: 'data:image/png;base64,' + base64.b64encode(b).decode() for tid, b in res if b}
missing = [tid for tid, b in res if not b]
block = 'const FLAGS=' + json.dumps(flags, separators=(',', ':')) + ';'
src = re.sub(r'/\*FLAGS_BEGIN\*/.*?/\*FLAGS_END\*/', lambda m: '/*FLAGS_BEGIN*/\n' + block + '\n/*FLAGS_END*/', src, flags=re.S)
open(html, 'w', encoding='utf8').write(src)
sys.stderr.write('drapeaux: %d/%d, manquants: %s, taille: %d Ko\n' % (len(flags), len(ids), missing, len(block) // 1024))
