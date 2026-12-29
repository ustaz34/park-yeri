"""OpenStreetMap İstanbul dosyasından data.json üretir.
Kullanım: pip install osmium; python veri-yap.py marmara-latest.osm.pbf data.json
Kaynak: https://download.openstreetmap.fr/extracts/europe/turkey/marmara-latest.osm.pbf"""
import sys, re, json, math, datetime
from collections import defaultdict
import osmium
src, dst = sys.argv[1:3]
KX, KY = 111195*math.cos(math.radians(41.05)), 111195
MAIN = re.compile(r'^(motorway|trunk|primary|secondary|tertiary)(_link)?$')
SIDE = {'residential', 'living_street', 'unclassified'}
NOPE = {'no', 'private', 'permit', 'delivery', 'customers'}
YES = {'lane', 'street_side', 'half_on_kerb', 'parallel', 'diagonal', 'perpendicular', 'yes'}
NOPARK = {'no', 'no_parking', 'no_stopping', 'no_standing', 'separate'}
BUSY = {'restaurant', 'cafe', 'fast_food', 'bank', 'school', 'hospital'}
closed = lambda t: any(t.get(k) in NOPE for k in ('access', 'vehicle', 'motor_vehicle', 'motorcar'))
def park(t):
    side = lambda s: t.get('parking:'+s) or t.get('parking:lane:'+s)
    l, r = side('both') or side('left'), side('both') or side('right')
    return 1 if l in YES or r in YES else -1 if l in NOPARK and r in NOPARK else 0
def narrow(t):
    m = re.match(r'[\d.]+', t.get('width', ''))
    return bool(m) and float(m[0]) < 5
xy = lambda lon, lat: (lon*KX, lat*KY)
deg = defaultdict(int)
mains, shops, side, lots = defaultdict(list), defaultdict(list), [], []
key = lambda p, g: (int(p[0]//g), int(p[1]//g))
KUTU = 40.78, 27.95, 41.60, 29.95  # güney, batı, kuzey, doğu: İstanbul'un tamamı
in_box = lambda lat, lon: KUTU[0] < lat < KUTU[2] and KUTU[1] < lon < KUTU[3]
for o in osmium.FileProcessor(src).with_locations().with_filter(osmium.filter.EntityFilter(osmium.osm.NODE | osmium.osm.WAY)).with_filter(osmium.filter.KeyFilter('highway', 'amenity', 'shop')):
    q = o if o.is_node() else o.nodes[0] if len(o.nodes) else None
    if q is None or not q.location.valid() or not in_box(q.lat, q.lon): continue
    t = {k: v for k, v in o.tags}
    if not t: continue
    if o.is_node():
        p = xy(o.lon, o.lat)
        if 'shop' in t or t.get('amenity') in BUSY: shops[key(p, 45)].append(p)
        if t.get('amenity') == 'parking': lots.append((p, t))
    elif o.is_way():
        nds = [n for n in o.nodes if n.location.valid()]
        pts = [xy(n.lon, n.lat) for n in nds]
        if len(pts) < 2: continue
        h = t.get('highway', '')
        ids = [n.ref for n in nds]
        if MAIN.match(h) or h in SIDE or h == 'service':  # düğümden çıkan yol sayısı: 1 ise çıkmaz
            for k, i in enumerate(ids): deg[i] += 1 if k in (0, len(ids)-1) else 2
        if t.get('amenity') == 'parking':
            xs, ys = zip(*pts); lots.append((((min(xs)+max(xs))/2, (min(ys)+max(ys))/2), t))
        elif MAIN.match(h):
            for a, b in zip(pts, pts[1:]):  # uzun parçaları sıklaştır ki uzaklık doğru çıksın
                n = max(1, int(math.dist(a, b)//20))
                for i in range(n+1):
                    p = (a[0]+(b[0]-a[0])*i/n, a[1]+(b[1]-a[1])*i/n); mains[key(p, 150)].append(p)
        elif h in SIDE and not closed(t) and t.get('tunnel', 'no') == 'no' and t.get('bridge', 'no') == 'no' and not narrow(t) and park(t) >= 0:
            
            ow = t.get('oneway') in ('yes', 'true', '1', '-1') or t.get('junction') == 'roundabout'
            if t.get('oneway') == '-1': pts.reverse(); ids.reverse()
            side.append([pts, ids, t.get('name', ''), ow, park(t)])
near = lambda grid, p, g: (q for i in (-1, 0, 1) for j in (-1, 0, 1) for q in grid.get((key(p, g)[0]+i, key(p, g)[1]+j), ()))
names, idx, S, P = [''], {'': 0}, [], []
def nm(s):
    if s not in idx: idx[s] = len(names); names.append(s)
    return idx[s]
def mid(pts, at):
    for a, b in zip(pts, pts[1:]):
        d = math.dist(a, b)
        if at <= d: f = at/d if d else 0; return a[0]+(b[0]-a[0])*f, a[1]+(b[1]-a[1])*f
        at -= d
    return pts[-1]
E = lambda p: [round(p[1]/KY*1e5), round(p[0]/KX*1e5)]
length = lambda pts: sum(math.dist(a, b) for a, b in zip(pts, pts[1:]))
# Haritada parça parça çizilmiş aynı adlı sokağı, 400 metreyi geçmeyecek şekilde birleştir
ends = defaultdict(set)
for i, w in enumerate(side):
    if w[2]: ends[w[1][0]].add(i); ends[w[1][-1]].add(i)
def grow(i):
    w = side[i]
    while True:
        n = w[1][-1]
        for j in ends[n] - {i}:
            v = side[j]
            if v is None or v[2:] != w[2:] or v[1][0] == v[1][-1] or length(w[0]) + length(v[0]) > 400: continue
            if v[1][0] != n:
                if w[3]: continue  # tek yönde ters parça eklenmez
                v = [v[0][::-1], v[1][::-1]] + v[2:]
            w[0] += v[0][1:]; w[1] += v[1][1:]
            for k in (side[j][1][0], side[j][1][-1]): ends[k].discard(j)
            side[j] = None
            break
        else: return
for i, w in enumerate(side):
    if not w or not w[2] or w[1][0] == w[1][-1]: continue
    grow(i)
    if not w[3]: w[0].reverse(); w[1].reverse(); grow(i)
def cut(pts, a, b):
    """Çizginin a ile b metre arasındaki kısmı."""
    out, at = [mid(pts, a)], 0
    for p, q in zip(pts, pts[1:]):
        at += math.dist(p, q)
        if a < at < b: out.append(q)
    return out + [mid(pts, b)]
for w in side:
    if not w: continue
    pts, ids, name, ow, pt = w
    L = length(pts)
    if L < 50: continue
    d0, d1 = deg[ids[0]] == 1, deg[ids[-1]] == 1
    if d0 and d1: continue
    if d0 and not ow: pts = pts[::-1]
    kind = 2 if d0 or d1 else 1 if ow else 0  # 0 çift yön, 1 tek yön, 2 çıkmaz; tek yön ve çıkmazda ilk nokta giriştir
    n = max(1, round(L/300))
    for i in range(n):
        seg = cut(pts, L*i/n, L*(i+1)/n); l = L/n; ic = min(18, l/4)
        a, m, b = mid(seg, ic), mid(seg, l/2), mid(seg, l-ic)  # uçlardan biraz içeride ki hedef yan yola kaymasın
        dm = min((math.dist(m, q) for q in near(mains, m, 150)), default=150)
        ns = sum(math.dist(m, q) < 45 for q in near(shops, m, 45))
        A, B = E(a), E(b)
        S += A + [B[0]-A[0], B[1]-A[1], nm(name), min(400, round(l)), min(150, round(dm)), min(6, ns), pt, kind]
for p, t in lots:
    if closed(t) or t.get('parking') in ('street_side', 'lane'): continue
    P += E(p) + [nm(t.get('name', '')), {'no': 1, 'yes': 2}.get(t.get('fee'), 0), int(t.get('parking') in ('underground', 'multi-storey'))]
json.dump({'tarih': datetime.date.today().isoformat(), 'kutu': KUTU, 'ad': names, 's': S, 'p': P}, open(dst, 'w'), ensure_ascii=False, separators=(',', ':'))
print(len(S)//10, 'sokak noktası,', len(P)//5, 'otopark')
