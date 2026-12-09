# Carta dei luoghi, 2/4: calcolo (passo a, 04/12/2026) dagli ingressi di carta_ingressi.py. Niente scena.
# Orti accorciati sul posto (rettangolo libero piu' grande; proposta B = anche i vicoli, variante A = senza i vicoli),
# triangolazione vincolata di tutti i bordi, luogo di ogni triangolo per priorita', zona e materiale dalla tabella.
# uso: blender -b --factory-startup --python-exit-code 1 --python carta_calcolo.py -- INGRESSI.pkl USCITA.pkl
import sys, time, math, pickle
import numpy as np
from mathutils import Vector, Matrix
from mathutils.geometry import delaunay_2d_cdt, tessellate_polygon
a = sys.argv[sys.argv.index("--") + 1:]
d = pickle.load(open(a[0], 'rb')); uscita = a[1]
selciato, dentro, fuori, luoghi_pav = d['selciato'], d['dentro'], d['fuori'], d['luoghi_pav']
def rett_mondo(M, x0, y0, x1, y1):
    return [tuple((M @ Vector((x, y, 0))).xy) for (x, y) in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]
def zona_di(p):
    for nome, pol in d['zone']:
        if dentro_pol(np.array([p]), pol)[0]:
            return nome
    return None
def dentro_pol(P, pol):
    """Punti P (n, 2) dentro il poligono semplice pol (pari-dispari)."""
    pol = np.asarray(pol); x, y = P[:, 0], P[:, 1]; d = np.zeros(len(P), bool)
    for (ax, ay), (bx, by) in zip(pol, np.roll(pol, -1, 0)):
        c = ((ay > y) != (by > y)) & (x < (bx - ax) * (y - ay) / (by - ay + 1e-30) + ax)
        d ^= c
    return d

# ------------------------------------------------------------------ 1) orti accorciati
def max_rett(libero):
    """Rettangolo di area massima di celle libere: (i0, i1, j0, j1) con i = colonne (x), j = righe (y)."""
    ny, nx = libero.shape; h = np.zeros(nx, int); best = (0, None)
    for j in range(ny):
        h = np.where(libero[j], h + 1, 0)
        pila = []
        for i in range(nx + 1):
            hi = h[i] if i < nx else 0
            inizio = i
            while pila and pila[-1][1] >= hi:
                s, hs = pila.pop()
                if hs * (i - s) > best[0]:
                    best = (hs * (i - s), (s, i, j - hs + 1, j + 1))
                inizio = s
            pila.append((inizio, hi))
    return best[1]

PASSO_ORTO = 0.1; MARGINE_ORTO = 0.1
orti = []
for v in d['orti_voci']:
        if v['tolto']:
            continue
        pref = v['prefisso']; W, D, M = v['W'], v['D'], Matrix(v['M'])
        if v.get('nuovo') is not None or 'W0' in v:   # accorciato dal controllo dei percorsi: misure correnti
            pass
        us = np.arange(PASSO_ORTO / 2, W, PASSO_ORTO); vs = np.arange(PASSO_ORTO / 2, D, PASSO_ORTO)
        U, V = np.meshgrid(us, vs); L = np.c_[U.ravel(), V.ravel()]
        M2 = np.array(M)[:2]; Pm = L @ M2[:, :2].T + M2[:, 3]
        occ = ~dentro_pol(Pm, dentro); perche = {}
        perche['ronda'] = occ.sum()
        xmn, ymn = Pm.min(0) - 1; xmx, ymx = Pm.max(0) + 1
        def vicino(pol):
            p = np.asarray(pol); return not (p[:, 0].max() < xmn or p[:, 0].min() > xmx or p[:, 1].max() < ymn or p[:, 1].min() > ymx)
        s = np.zeros(len(Pm), bool)
        for pol in selciato:
            if vicino(pol): s |= dentro_pol(Pm, pol)
        perche['strada'] = s.sum(); occ |= s; occA = occ.copy()
        propri = {tuple(map(lambda c: round(c, 3), p)) for p in rett_mondo(M, 0, 0, W, D)}
        for lp in luoghi_pav:
            if {tuple(map(lambda c: round(c, 3), p)) for p in lp['pol']} == propri:
                continue   # il lotto stesso dell'orto
            if vicino(lp['pol']):
                c = dentro_pol(Pm, lp['pol']); perche[lp['tipo']] = perche.get(lp['tipo'], 0) + c.sum(); occ |= c
                if lp['tipo'] != 'vicolo': occA |= c
        occA = occA.reshape(U.shape); oA = occA.copy()   # variante A: i vicoli davanti alle porte non accorciano
        oA[1:] |= occA[:-1]; oA[:-1] |= occA[1:]; oA[:, 1:] |= occA[:, :-1]; oA[:, :-1] |= occA[:, 1:]
        rA = (0, W / PASSO_ORTO, 0, D / PASSO_ORTO) if not oA.any() else max_rett(~oA)
        nuovoA = None if rA is None else tuple(q * PASSO_ORTO for q in rA)
        occ = occ.reshape(U.shape)
        oc2 = occ.copy()                       # margine di una cella
        oc2[1:] |= occ[:-1]; oc2[:-1] |= occ[1:]; oc2[:, 1:] |= occ[:, :-1]; oc2[:, :-1] |= occ[:, 1:]
        if not oc2.any():
            nuovo = (0.0, W, 0.0, D)
        else:
            r = max_rett(~oc2)
            nuovo = None if r is None else (r[0] * PASSO_ORTO, r[1] * PASSO_ORTO, r[2] * PASSO_ORTO, r[3] * PASSO_ORTO)
            if nuovo and (nuovo[1] - nuovo[0] > W - 0.15) and (nuovo[3] - nuovo[2] > D - 0.15):
                nuovo = (0.0, W, 0.0, D)
        Wn = nuovo[1] - nuovo[0] if nuovo else 0; Dn = nuovo[3] - nuovo[2] if nuovo else 0
        mn = d['P_MIN_ORTO']
        tolto = not nuovo or min(Wn, Dn) < mn[0] or Wn * Dn < mn[2]
        cx, cy = (M @ Vector((W / 2, D / 2, 0))).xy
        orti.append(dict(prefisso=pref, W=W, D=D, M=[list(r) for r in M], centro=(cx, cy), nuovo=nuovo, Wn=Wn, Dn=Dn,
                         tolto=tolto, perche={k: round(n * PASSO_ORTO ** 2, 1) for k, n in perche.items() if n},
                         pol=[tuple(p) for p in rett_mondo(M, 0, 0, W, D)], nuovoA=nuovoA,
                         pol_A=None if not nuovoA else [tuple(p) for p in rett_mondo(M, nuovoA[0], nuovoA[2], nuovoA[1], nuovoA[3])],
                         pol_nuovo=None if tolto else [tuple(p) for p in rett_mondo(M, nuovo[0], nuovo[2], nuovo[1], nuovo[3])]))
        print("ORTO", pref, "centro", (round(cx, 1), round(cy, 1)), "da", (round(W, 2), round(D, 2)), "a",
              (round(Wn, 2), round(Dn, 2)), "TOLTO" if tolto else "", orti[-1]['perche'],
              "variante A", None if not nuovoA else (round(nuovoA[1] - nuovoA[0], 2), round(nuovoA[3] - nuovoA[2], 2)))

# ------------------------------------------------------------------ 2) carta: triangolazione vincolata
PRIO = dict(strada=0, ronda=1, orto=2, giardino=2, piazzale=3, ruolo=3, cortile=4, vicolo=5, isolato=6)
facce = []   # (tipo, poligono, info)
for pol in selciato:
    facce.append(('strada', pol, None))
n = len(dentro)
for k in range(n):
    facce.append(('ronda', [dentro[k], dentro[(k + 1) % n], fuori[(k + 1) % n], fuori[k]], None))
for o in orti:
    if not o['tolto']:
        facce.append(('orto', o['pol_nuovo'], None))
for (x0, y0, x1, y1) in d['giardini']:
    facce.append(('giardino', [(x0, y0), (x1, y0), (x1, y1), (x0, y1)], None))
for lp in luoghi_pav:
    facce.append((lp['tipo'], lp['pol'], lp['chi']))
facce.append(('isolato', dentro, None))

t = time.time()
# la triangolazione serve solo a tagliare lungo tutti i bordi: il luogo di ogni triangolo si decide col baricentro
vco = []; lati = []
for (_, pol, _) in facce:
    i0 = len(vco); vco += [Vector((x, y)) for (x, y) in pol]; n_ = len(pol)
    lati += [(i0 + q, i0 + (q + 1) % n_) for q in range(n_)]
ov, oe, of, *_ = delaunay_2d_cdt(vco, lati, [], 0, 1e-6)
OV = np.array([tuple(v) for v in ov])
F = [list(f) for f in of]
C = np.array([OV[f].mean(0) for f in F])
AR = np.array([0.5 * abs(np.dot(OV[f][:, 0], np.roll(OV[f][:, 1], -1)) - np.dot(OV[f][:, 1], np.roll(OV[f][:, 0], -1))) for f in F])
vince = np.full(len(F), -1)
for n_, (tipo, pol, _) in enumerate(facce):        # ordine: a pari priorita' vince il luogo registrato dopo
    P = np.asarray(pol); bb = (C[:, 0] >= P[:, 0].min()) & (C[:, 0] <= P[:, 0].max()) & (C[:, 1] >= P[:, 1].min()) & (C[:, 1] <= P[:, 1].max())
    q = np.nonzero(bb)[0]
    if not len(q):
        continue
    q = q[dentro_pol(C[q], P)]
    w = vince[q]; meglio = (w < 0) | np.array([PRIO[tipo] <= PRIO[facce[x][0]] if x >= 0 else True for x in w])
    vince[q[meglio]] = n_
print("CDT", len(vco), "vertici,", len(lati), "lati ->", len(F), "triangoli", round(time.time() - t, 1), "s")
tri = []
for k_, f in enumerate(F):
    if vince[k_] < 0 or AR[k_] < 1e-9:
        continue
    w = vince[k_]; tri.append(dict(f=f, tipo=facce[w][0], chi=facce[w][2], luogo=w, area=float(AR[k_]), c=C[k_]))
print("triangoli assegnati", len(tri))

# ------------------------------------------------------------------ 3) zone e materiali
# cortili e vicoli: la zona del loro rettangolo (del lotto), mai divisi; spazio dell'isolato: la zona del punto
# (pezzi connessi e zone dei vicini solo come informazione)
zona_luogo = {}
for t_ in tri:
    if t_['tipo'] in ('cortile', 'vicolo') and t_['luogo'] not in zona_luogo:
        P = np.asarray(facce[t_['luogo']][1]); zona_luogo[t_['luogo']] = zona_di(tuple(P.mean(0))) or 'misto'
lato = {}
for i, t_ in enumerate(tri):
    f = t_['f']
    for a_, b_ in zip(f, f[1:] + f[:1]):
        lato.setdefault((min(a_, b_), max(a_, b_)), []).append(i)
res = [i for i, t_ in enumerate(tri) if t_['tipo'] == 'isolato']
padre = {i: i for i in res}
def trova(i):
    while padre[i] != i:
        padre[i] = padre[padre[i]]; i = padre[i]
    return i
for (a_, b_), ii in lato.items():
    if len(ii) == 2 and ii[0] in padre and ii[1] in padre:
        ra, rb = trova(ii[0]), trova(ii[1])
        if ra != rb: padre[ra] = rb
comp = {}
for i in res:
    comp.setdefault(trova(i), []).append(i)
isolati = []
for c_, membri in sorted(comp.items(), key=lambda kv: -sum(tri[i]['area'] for i in kv[1])):
    voto = {}; ms = set(membri)
    for i in membri:
        f = tri[i]['f']
        for a_, b_ in zip(f, f[1:] + f[:1]):
            for j in lato[(min(a_, b_), max(a_, b_))]:
                if j not in ms and tri[j]['tipo'] in ('cortile', 'vicolo'):
                    z = zona_luogo[tri[j]['luogo']]; voto[z] = voto.get(z, 0.0) + float(np.hypot(*(OV[a_] - OV[b_])))
    A = sum(tri[i]['area'] for i in membri)
    cx = sum(tri[i]['c'][0] * tri[i]['area'] for i in membri) / A; cy = sum(tri[i]['c'][1] * tri[i]['area'] for i in membri) / A
    zona = max(voto, key=voto.get) if voto else (zona_di((cx, cy)) or 'misto')   # solo informativa
    isolati.append(dict(zona=zona, area=A, voto=voto, centro=(cx, cy)))
for t_ in tri:
    if t_['tipo'] in ('cortile', 'vicolo'):
        t_['zona'] = zona_luogo[t_['luogo']]
    elif 'zona' not in t_:
        t_['zona'] = zona_di(tuple(t_['c'])) or 'misto'

TABELLA = {'strada': 'selciato', 'ronda': 'terra battuta', 'orto': 'orto (terra)', 'giardino': 'giardino (prato)',
           'piazzale': 'terra battuta', 'ruolo': 'lastricato'}
ISO = ('cortile', 'vicolo', 'isolato')
def materiale(t_):
    if t_['tipo'] in ISO:
        return 'terra battuta' if t_['zona'] == 'borgo' else 'lastricato'
    return TABELLA[t_['tipo']]
for t_ in tri:
    t_['mat'] = materiale(t_)

pickle.dump(dict(OV=OV, tri=tri, isolati=isolati, orti=orti, luoghi_pav=luoghi_pav, giardini=d['giardini'],
                 zone=d['zone'], mura=d['mura'], dentro=dentro, strade=d['strade']), open(uscita, 'wb'))
print("CARTA SCRITTA", len(tri), "triangoli", len(isolati), "pezzi di spazio dell'isolato", len(orti), "orti")
