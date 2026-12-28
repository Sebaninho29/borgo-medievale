"""Esporta la campagna dal .blend al sito, a parte dal borgo: terreno con strade e campi (terreno.bin), poderi e pagliai
(case.bin), posti di alberi e ciuffi (campagna.json), in web/_esportazione/campagna. Poi, da web/: npm run campagna.
I muri dei poderi passano per le stesse funzioni di quelli del borgo (esporta_borgo.py): pietre che girano l'angolo,
colature sotto i davanzali, tono diverso per pezzo.
Uso: blender -b Blender\\quartiere_mercato.blend --python-exit-code 1 --python web\\esporta_campagna.py"""
import bpy, json, math, os, numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
QUI = os.path.dirname(os.path.abspath(__file__)); DEST = os.path.join(QUI, '_esportazione', 'campagna'); os.makedirs(DEST, exist_ok=True)
src = open(os.path.join(QUI, 'esporta_borgo.py'), encoding='utf-8').read().rstrip(); assert src.endswith('\nmain()')
B = {'__name__': 'borgo', '__file__': os.path.join(QUI, 'esporta_borgo.py')}; exec(compile(src[:-6], 'esporta_borgo', 'exec'), B)   # solo le funzioni
O = bpy.data.objects; leggi = lambda dati, nome, n, tipo=np.float32: (lambda v: (dati.foreach_get(nome, v), v)[1])(np.empty(n, tipo))
asse = lambda v: v[:, [0, 2, 1]] * [1, 1, -1]      # Blender -> three
def unici(V, T):
    U, inv = np.unique(np.round(V, 4), axis=0, return_inverse=True); return U, inv.ravel()[T]
def geometria(me):
    me.calc_loop_triangles(); L = len(me.loops); vi = leggi(me.loops, 'vertex_index', L, np.int32)
    return leggi(me.vertices, 'co', len(me.vertices) * 3).reshape(-1, 3), vi, leggi(me.corner_normals, 'vector', L * 3).reshape(-1, 3), leggi(me.loop_triangles, 'loops', len(me.loop_triangles) * 3, np.int32)

# ---- terreno
me = O['Campagna'].data; co, vi, no, t = geometria(me); L = len(vi)
ti = leggi(me.attributes['Tinta'].data, 'color', L * 4).reshape(-1, 4)[:, :3] * np.array([0.0645, 0.0743, 0.0046]); ca = leggi(me.attributes['campo'].data, 'color', L * 4).reshape(-1, 4)
st = leggi(me.attributes['strada'].data, 'value', L); so = leggi(me.attributes['solco'].data, 'vector', L * 3).reshape(-1, 3)
rad = lambda c: np.sqrt(np.clip(c, 0, 1))         # colori: radice quadrata a 8 bit
U, T = unici(np.concatenate([asse(co[vi]), asse(no), st[:, None], so[:, :2], rad(ti), rad(ca[:, :3]), ca[:, 3:]], 1), t); n = len(U); assert n < 65536, n
b8 = lambda a: np.round(np.clip(a, 0, 1) * 255).astype(np.uint8)
with open(os.path.join(DEST, 'terreno.bin'), 'wb') as f:
    f.write(U[:, 0:3].astype('<f4').tobytes()); f.write(U[:, 6:9].astype('<f4').tobytes()); f.write(b8(np.concatenate([U[:, 9:12], np.ones((n, 1))], 1)).tobytes()); f.write(b8(U[:, 12:16]).tobytes())
    f.write(np.round(np.concatenate([U[:, 3:6], np.zeros((n, 1))], 1) * 127).astype(np.int8).tobytes()); f.write(T.astype('<u2').tobytes())
D = dict(vertici=n, indici=len(T)); suolo = BVHTree.FromPolygons(co.tolist(), [tuple(p.vertices) for p in me.polygons])

# ---- poderi e pagliai: pos f32x3, uv i16x2 (1/512), normale i8x4, ao u8x4, materiale u8x4, indici u32
SCALA = {}   # ripetizioni per metro delle texture nel sito (dai .gltf del borgo)
for z in ('centro', 'nord', 'sud', 'est', 'ovest'):
    for m in json.load(open(os.path.join(QUI, 'public', 'citta', z + '.gltf'), encoding='utf-8'))['materials']:
        t = m['pbrMetallicRoughness'].get('baseColorTexture', {}); SCALA.setdefault(m['name'].removesuffix('_web'), t.get('extensions', {}).get('KHR_texture_transform', {}).get('scale', [1.0])[0])
mats = []; pezzi = []; om = []; edifici = []; f_ = open(os.path.join(DEST, 'case.bin'), 'wb'); pos = 0
g = np.random.default_rng(5); dirs = []
while len(dirs) < 26:
    v = g.normal(size=3); v /= np.linalg.norm(v); dirs.append(Vector(v))
for ob in [o for o in O if o.name.startswith('Campagna_casale_')] + [O['Campagna_pagliai']]:
    casa = 'casale' in ob.name; q = ob['porte'][2] if casa else 0.0
    for m_ in list(ob.modifiers): ob.modifiers.remove(m_)
    if casa: B['uv_muri'](ob); B['colature_davanzali'](ob)
    me = ob.data; co, vi, no, t = geometria(me); L = len(vi); P = len(me.polygons)
    nomi = [s.material.name if s.material else '' for s in ob.material_slots]; mi = leggi(me.polygons, 'material_index', P, np.int32).astype(np.int64); quanti = leggi(me.polygons, 'loop_total', P, np.int32).astype(np.int64); inizio = leggi(me.polygons, 'loop_start', P, np.int32).astype(np.int64)
    for i in sorted(set(mi.tolist())):
        if nomi[i] not in mats: mats.append(nomi[i])
    k = np.repeat(np.array([mats.index(x) if x in mats else 0 for x in nomi])[mi], quanti); uv = leggi(me.uv_layers.active.data, 'uv', L * 2).reshape(-1, 2)
    # occlusione a raggi corti contro il podere e il terreno
    qui = BVHTree.FromPolygons(co.tolist(), [tuple(p.vertices) for p in me.polygons]); nf = np.repeat(leggi(me.polygons, 'normal', P * 3).reshape(-1, 3), quanti, 0); memo = {}; dati = np.zeros(L * 4, np.float32)
    for i in range(L):
        ch = (int(vi[i]), *np.round(nf[i], 1).tolist())
        if ch not in memo:
            N = Vector(nf[i].tolist()); p = Vector(co[vi[i]].tolist()) + N * 0.03; tot = libero = 0.0
            for d in dirs:
                c = d.dot(N)
                if c < 0: d = -d; c = -c
                h = qui.ray_cast(p, d, 2.5); s = suolo.ray_cast(p, d, 2.5); w = min(x[3] if x[0] else 2.5 for x in (h, s)) / 2.5; tot += c; libero += c * min(1, w * 1.15)
            memo[ch] = libero / tot
        dati[4 * i] = memo[ch]
    dati[0::4] = np.round(dati[0::4] * 24) / 24
    if not casa: dati[0::4] = np.maximum(dati[0::4], 0.62)
    else:
        B['tono_per_pezzo'](me, dati, mi, inizio, quanti, vi, co.ravel(), nomi)
        muro = np.repeat(np.array([x in B['MURI'] for x in nomi])[mi], quanti)
        dati[1::4][muro] = 0; dati[3::4][muro] = 0
        for nome, c in (('gronda', 3), ('davanzale', 1)):
            a = me.attributes.get(nome)
            if a: v = leggi(a.data, 'value', L); dati[c::4][muro] = v[muro]
    sc = np.array([SCALA.get(x, 1.0) for x in mats])[k][:, None]; uv = uv - np.round(uv[np.repeat(inizio, quanti)] * sc) / sc   # di un numero intero di ripetizioni: entro +-64 e senza giunte
    assert np.abs(uv).max() < 63.9, (ob.name, np.abs(uv).max())
    V, T = unici(np.concatenate([asse(co[vi]), np.round(uv * 512) / 512, asse(no), dati.reshape(-1, 4), k[:, None]], 1), t); n = len(V)
    for a in (V[:, 0:3].astype('<f4'), np.round(V[:, 3:5] * 512).astype('<i2'), np.round(np.concatenate([V[:, 5:8], np.zeros((n, 1))], 1) * 127).astype(np.int8), b8(V[:, 8:12]), np.repeat(V[:, 12:13].astype(np.uint8), 4, 1), T.astype('<u4')): f_.write(a.tobytes())
    pezzi.append(dict(nome=ob.name, vertici=n, indici=len(T), inizio=pos)); pos += n * 28 + len(T) * 4
    if casa:
        im = list(ob['impronta']); im = [im[i:i + 3] for i in range(0, len(im), 3)]
        for j, h2 in enumerate((7.6, 4.2, 6.6)):
            c = im[j * 9 + 4]; r = sum(math.dist(c[:2], im[j * 9 + e][:2]) for e in (1, 3, 5, 7)) / 4; om.append([round(c[0], 1), round(-c[1], 1), round(r, 1), h2])
        po = list(ob['porte']); pe = list(ob['percorso']); edifici.append(dict(nome=ob.name, centro=[round(x, 3) for x in ob['centro']], percorso=[[round(pe[i], 2), round(pe[i + 1], 2)] for i in range(0, len(pe), 2)], quota=round(q, 3), impronta=[[round(x, 2), round(-y, 2)] for x, y, _ in im], porte=[[round(po[i], 2), round(-po[i + 1], 2), round(po[i + 2], 3), round(po[i + 3], 2)] for i in range(0, len(po), 4)]))
    else:
        d = list(ob['pagliai']); D['pagliai'] = [[round(d[i], 2), round(-d[i + 1], 2), round(d[i + 2], 2), round(d[i + 3], 3), round(d[i + 4], 2)] for i in range(0, len(d), 5)]; om += [[p[0], p[1], p[2], p[4]] for p in D['pagliai']]
f_.close(); piante = {}
for o in bpy.context.scene.objects:
    if o.name.startswith('camp_') and o.instance_collection:
        p, r, s = o.matrix_world.decompose(); v = o.instance_collection.name; riga = [round(p.x, 2), round(p.z, 3), round(-p.y, 2), round(r.to_euler().z, 2), round(s.x, 2), round(s.z, 2)]
        if o.get('borgo'): riga.append(1)   # dentro le mura (piante_borgo): fa ombra anche da lontano
        if v.startswith('ciuffo'): riga += [round(c, 2) for c in o.color[:3]]
        piante.setdefault(v, []).append(riga)
# ---- base dei muri (punto 8): mappa a due canali (vicinanza al muro, forza) e posti di ciuffi, foglie e sassolini
b_ = O['Campagna_base_muri']; im_ = bpy.data.images['base_muri_mappa']; px = np.empty(im_.size[0] * im_.size[1] * 4, np.float32); im_.pixels.foreach_get(px)
px = b8(px.reshape(im_.size[1], im_.size[0], 4)[::-1, :, :3]); open(os.path.join(DEST, 'base_muri.bin'), 'wb').write(px.tobytes())
p_ = np.array(b_['posti']).reshape(-1, 10); D['base'] = dict(lati=list(im_.size), riquadro=[round(v, 2) for v in b_['mappa']],
    posti=[[round(x, 2), round(z, 3), round(-y, 2), round(r, 1), round(s, 2), round(h, 2), int(k), *[round(c, 2) for c in t]] for x, y, z, r, s, h, k, *t in p_.tolist()])
D.update(ombre=[[round(x, 1) for x in o] for o in om], edifici=edifici, pezzi=pezzi, nomi_materiali=mats, piante=dict(sorted(piante.items())))
json.dump(D, open(os.path.join(DEST, 'campagna.json'), 'w'), separators=(',', ':'))
print('CAMPAGNA terreno', D['vertici'], D['indici'] // 3, 'pezzi', [(p['nome'], p['vertici'], p['indici'] // 3) for p in pezzi], 'materiali', len(mats))
