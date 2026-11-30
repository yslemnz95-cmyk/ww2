#!/usr/bin/env python3
"""Construit les données géographiques embarquées dans index.html.
Source : Natural Earth 50m admin_0 (domaine public). Usage :
  python3 tools/build_geo.py ne_50m_admin_0_countries.geojson > geodata.js
"""
import json, sys, math
import numpy as np

Q = 20            # 1 unité = 0,05°
EPS = 0.045       # tolérance de simplification (degrés)
MIN_AREA = 0.45   # deg² : en dessous, le territoire est trop petit pour être jouable
MERGE = {'SOL': 'SOM', 'CYN': 'CYP'}
SKIP_CONT = {'Antarctica', 'Seven seas (open ocean)'}
SKIP = {'KAB', 'ATA'}
KEEP_SEPARATE = {'GRL', 'PSX', 'SAH', 'KOS', 'TWN'}

def polys_of(geom):
    return geom['coordinates'] if geom['type'] == 'MultiPolygon' else [geom['coordinates']]

def area(ring):
    s = 0.0
    for i in range(len(ring) - 1):
        s += ring[i][0] * ring[i + 1][1] - ring[i + 1][0] * ring[i][1]
    return s / 2

def warea(poly):
    ring = poly[0]
    lat = sum(p[1] for p in ring) / len(ring)
    return abs(area(ring + [ring[0]])) * math.cos(math.radians(lat))

def main_polys(polys, frac=0.25):
    ar = [warea(p) for p in polys]
    mx = max(ar) if ar else 0
    return [p for p, a in zip(polys, ar) if a >= frac * mx]

def dp(points, eps):
    n = len(points)
    if n < 3: return points
    keep = [False] * n; keep[0] = keep[-1] = True
    stack = [(0, n - 1)]
    while stack:
        a, b = stack.pop()
        ax, ay = points[a]; bx, by = points[b]
        dx, dy = bx - ax, by - ay; L = math.hypot(dx, dy)
        best, idx = -1, -1
        for i in range(a + 1, b):
            px, py = points[i]
            d = abs(dy * (px - ax) - dx * (py - ay)) / L if L else math.hypot(px - ax, py - ay)
            if d > best: best, idx = d, i
        if best > eps:
            keep[idx] = True; stack.append((a, idx)); stack.append((idx, b))
    return [p for p, k in zip(points, keep) if k]

def simplify_ring(ring):
    pts = ring[:-1]
    # ancrer sur deux points éloignés pour éviter d'écraser les petits anneaux
    s = dp(pts + [pts[0]], EPS)[:-1]
    return s if len(s) >= 3 else None

def inside(pt, rings):
    x, y = pt; c = False
    for ring in rings:
        j = len(ring) - 1
        for i in range(len(ring)):
            xi, yi = ring[i]; xj, yj = ring[j]
            if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi: c = not c
            j = i
    return c

def label_point(polys):
    best = max(polys, key=lambda p: abs(area(p[0] + [p[0][0]])))
    outer = best[0]
    A = area(outer + [outer[0]])
    cx = cy = 0.0
    for i in range(len(outer)):
        x0, y0 = outer[i]; x1, y1 = outer[(i + 1) % len(outer)]
        f = x0 * y1 - x1 * y0; cx += (x0 + x1) * f; cy += (y0 + y1) * f
    if abs(A) < 1e-9: return outer[0]
    cx /= 6 * A; cy /= 6 * A
    if inside((cx, cy), best): return (cx, cy)
    xs = [p[0] for p in outer]; ys = [p[1] for p in outer]
    bestp, bd = None, 1e18
    N = 40
    for i in range(N + 1):
        for j in range(N + 1):
            p = (min(xs) + (max(xs) - min(xs)) * i / N, min(ys) + (max(ys) - min(ys)) * j / N)
            if inside(p, best):
                d = (p[0] - cx) ** 2 + (p[1] - cy) ** 2
                if d < bd: bd, bestp = d, p
    return bestp or outer[0]

def main(path):
    g = json.load(open(path, encoding='utf8'))
    feats = []
    for f in g['features']:
        p = f['properties']
        a3 = p['ADM0_A3']
        if p['CONTINENT'] in SKIP_CONT or a3 in SKIP: continue
        feats.append((a3, p, f['geometry']))
    by = {}
    sov_ids = {a3 for a3, p, _ in feats if p['TYPE'] in ('Sovereign country', 'Country')}
    for a3, p, geom in feats:
        tid = MERGE.get(a3, a3)
        if a3 not in KEEP_SEPARATE and p['TYPE'] in ('Dependency', 'Indeterminate', 'Lease') and p['SOV_A3'] in sov_ids and p['SOV_A3'] != a3:
            tid = p['SOV_A3']
        e = by.setdefault(tid, {'id': tid, 'name': None, 'pop': 0.0, 'gdp': 0.0, 'cont': p['CONTINENT'], 'polys': []})
        if a3 == tid or e['name'] is None:
            e['name'] = p['NAME_FR'] or p['NAME']; e['cont'] = p['CONTINENT']
        e['pop'] += max(0, p['POP_EST']) / 1e6
        e['gdp'] += max(0, p['GDP_MD']) / 1e6
        e['polys'].extend(polys_of(geom))
    # rendre le nom du territoire fusionné celui de la souveraine
    for tid, e in by.items():
        for a3, p, _ in feats:
            if a3 == tid: e['name'] = p['NAME_FR'] or p['NAME']
    # sommets partagés -> voisins terrestres (avant simplification)
    vert = {}
    for tid, e in by.items():
        for poly in main_polys(e['polys']):            # exclaves et outre-mer : pas de frontière
            for ring in poly:
                for x, y in ring: vert.setdefault((round(x, 3), round(y, 3)), set()).add(tid)
    shared = {}
    for k, s in vert.items():
        if len(s) > 1:
            l = sorted(s)
            for i in range(len(l)):
                for j in range(i + 1, len(l)): shared[(l[i], l[j])] = shared.get((l[i], l[j]), 0) + 1
    land = {tid: set() for tid in by}
    for (a, b), c in shared.items():
        if c >= 2: land[a].add(b); land[b].add(a)
    # frontière terrestre réelle portée par un petit morceau (Irlande du Nord)
    for x, y in (('GBR', 'IRL'),):
        if x in land and y in land: land[x].add(y); land[y].add(x)
    # simplification
    out = {}
    for tid, e in by.items():
        polys = []
        tot = 0.0
        for poly in e['polys']:
            if max(y for _, y in poly[0]) < -57.5: continue
            rings = []
            for k, ring in enumerate(poly):
                s = simplify_ring(ring)
                if s is None: continue
                if k > 0 and abs(area(s + [s[0]])) < 0.02: continue
                rings.append(s)
            if rings and abs(area(rings[0] + [rings[0][0]])) >= 0.004:
                polys.append(rings); tot += abs(area(rings[0] + [rings[0][0]]))
        if not polys: continue
        e['polys'] = polys; e['area'] = tot
        out[tid] = e
    # petits territoires : fusion dans le voisin le plus proche si dépendance, sinon suppression
    drop = [tid for tid, e in out.items() if e['area'] < MIN_AREA and tid not in ('TWN',)]
    for tid in drop: out.pop(tid)
    for tid in list(land):
        land[tid] = {n for n in land[tid] if n in out}
    # liens maritimes par proximité
    ids = sorted(out)
    pts = {}
    for tid in ids:
        arr = np.array([p for poly in main_polys(out[tid]['polys']) for p in poly[0]][::2] or [out[tid]['polys'][0][0][0]])
        pts[tid] = arr
    bbox = {t: (pts[t][:, 0].min(), pts[t][:, 1].min(), pts[t][:, 0].max(), pts[t][:, 1].max()) for t in ids}
    def mind(a, b, want=False):
        A, B = pts[a], pts[b]
        d = np.sqrt(((A[:, None, :] - B[None, :, :]) ** 2).sum(-1))
        if want:
            i, j = np.unravel_index(d.argmin(), d.shape)
            return float(d.min()), A[i], B[j]
        return float(d.min())
    def is_land(x, y):
        for t in ids:
            x0, y0, x1, y1 = bbox[t]
            if x0 <= x <= x1 and y0 <= y <= y1:
                for poly in out[t]['polys']:
                    if inside((x, y), poly): return True
        return False
    def water_between(a, b):
        d, pa, pb = mind(a, b, True)
        return not any(is_land(pa[0] + (pb[0] - pa[0]) * f, pa[1] + (pb[1] - pa[1]) * f) for f in (.25, .5, .75))
    def bdist(a, b):
        ax0, ay0, ax1, ay1 = bbox[a]; bx0, by0, bx1, by1 = bbox[b]
        dx = max(bx0 - ax1, ax0 - bx1, 0); dy = max(by0 - ay1, ay0 - by1, 0)
        return math.hypot(dx, dy)
    nbr = {t: set(land[t]) for t in ids}
    insular = {t for t in ids if len(land[t]) <= 1}      # îles et presqu'îles : peuvent franchir un bras de mer
    cand = {t: [] for t in ids}
    for i, a in enumerate(ids):
        for b in ids[i + 1:]:
            if b in land[a] or bdist(a, b) > 4.5: continue
            d = mind(a, b)
            if d > 3.0 or not water_between(a, b): continue
            if d <= 1.5:                                   # détroit étroit (Manche, Gibraltar, Øresund…)
                nbr[a].add(b); nbr[b].add(a)
            elif a in insular or b in insular:
                cand[a].append((d, b)); cand[b].append((d, a))
    for t in insular:
        for d, o in sorted(cand[t])[:3]:
            nbr[t].add(o); nbr[o].add(t)
    # aucun pays isolé : on le relie à ses deux voisins maritimes les plus proches
    for t in ids:
        if nbr[t]: continue
        near = sorted((mind(t, o), o) for o in ids if o != t and bdist(t, o) < 20)[:2]
        for d, o in near:
            nbr[t].add(o); nbr[o].add(t)
    # sérialisation
    rows = []
    for tid in sorted(out, key=lambda t: -out[t]['area']):
        e = out[tid]
        lp = label_point(e['polys'])
        polys = []
        for poly in e['polys']:
            rings = []
            for ring in poly:
                q = [(round(x * Q), round(y * Q)) for x, y in ring]
                flat = [q[0][0], q[0][1]]
                for i in range(1, len(q)): flat += [q[i][0] - q[i - 1][0], q[i][1] - q[i - 1][1]]
                rings.append(flat)
            polys.append(rings)
        rows.append([tid, e['name'], round(e['pop'], 3), round(e['gdp'], 4), e['cont'][:2], round(lp[0], 2), round(lp[1], 2), polys, sorted(nbr[tid])])
    sys.stdout.write('const GEO_Q=%d;\nconst GEO=%s;\n' % (Q, json.dumps(rows, separators=(',', ':'), ensure_ascii=False)))
    sys.stderr.write('territoires: %d, supprimés: %s\n' % (len(rows), sorted(drop)))

if __name__ == '__main__': main(sys.argv[1])
