# Passaggio di realismo, voce 3: PELLE (Blender in background, file separato; NON tocca il borgo ne' il generatore).
# Parte dal .blend con i volti (<nome>_J.blend, da mpfb_volti.py) e ne salva uno nuovo. Sulla texture della pelle di
# viso, collo e mani (corpo semplificato):
# 1. colore non uniforme: abbronzatura di chi lavora all'aperto (viso, collo, mani; sfuma sul petto), macchie leggere,
#    rossore su naso, guance, orecchie e nocche; lentiggini di lei a "nuvola" (leggibili da lontano, discrete);
# 2. mani: unghie corte un po' sporche (bordo libero e cuticole), polpastrelli e pieghe un po' segnati;
# 3. rilievo fine (normal map): pori e piccole irregolarita' (piu' marcati su di lui), pieghe delle nocche;
# 4. lucidita' variabile (mappa di ruvidezza): fronte e naso piu' lucidi, guance opache, unghie lucide.
# Le zone (orecchie, unghie, labbra, nocche) vengono dal corpo base di MakeHuman attraverso l'abbinamento .mhclo.
# Uso: blender -b <nome>_J.blend --python-exit-code 1 --python mpfb_pelle.py -- <nome> <out.blend>
import bpy, sys, os, math, json
import numpy as np
from mathutils import Vector
from mathutils.kdtree import KDTree

a = sys.argv[sys.argv.index("--") + 1:]
NOME, OUT = a[0], a[1]
from bl_ext.user_default.mpfb.services.assetservice import AssetService
from bl_ext.user_default.mpfb.entities.objectproperties import GeneralObjectProperties
from bl_ext.user_default.mpfb.entities.clothes.mhclo import Mhclo

# ---------------------------------------------------------------------------------------------------------------
# PARAMETRI DELLA PELLE (colori come moltiplicatori sRGB; ampiezze del rilievo in mm)
PELLE = {
    # popolano: piu' scuro e segnato dal sole, pori e irregolarita' marcati, rossore da vento e fatica
    "popolano": {"base": None, "sole": (0.84, 0.75, 0.64), "rossore": 0.45, "macchie": 0.10, "grana": 0.045, "pori": 0.070,
                 "irregolare": 0.060, "nocche": 0.07, "sporco_mani": 0.32, "collo": 0.0, "collo_viso": True, "sporco_unghie": 0.55, "lentiggini": None},
    # popolana: abbronzatura leggera, rossore sulle guance, pelle piu' fine; lentiggini su naso e zigomi
    # ("base": la tinta meno pallida che prima dava l'esportazione, ora data qui su tutta la pelle)
    "popolana": {"base": (0.93, 0.83, 0.73), "sole": (0.96, 0.91, 0.84), "rossore": 0.32, "macchie": 0.06, "grana": 0.025, "pori": 0.035,
                 "irregolare": 0.030, "nocche": 0.04, "sporco_mani": 0.16, "collo": 0.04, "collo_viso": False, "sporco_unghie": 0.35,
                 "lentiggini": {"n": 460, "nuvola": 0.09}},
}
P = PELLE[NOME]
rng = np.random.default_rng(41 if NOME == "popolano" else 43)
RUVIDEZZA_PX = 1024       # mappa della lucidita' (l'esportazione la riduce ancora)

sc = bpy.context.scene
base = bpy.data.objects[NOME]
rig = bpy.data.objects[NOME + "_rig"]
corpo = bpy.data.objects[NOME + "_corpo"]
log = {}

def co_di(o):
    co = np.empty(len(o.data.vertices) * 3, np.float32); o.data.vertices.foreach_get("co", co)
    return co.reshape(-1, 3).astype(np.float64)

def mix_co(o):
    k = o.shape_key_add(name="tmp_mix", from_mix=True)
    co = np.empty(len(o.data.vertices) * 3, np.float32); k.data.foreach_get("co", co)
    o.shape_key_remove(k)
    return co.reshape(-1, 3).astype(np.float64)

def gruppo_base(nome_g, soglia=0.0):
    """pesi di un gruppo del corpo base (array per vertice)"""
    g = base.vertex_groups[nome_g].index
    w = np.zeros(len(base.data.vertices))
    for v in base.data.vertices:
        for x in v.groups:
            if x.group == g and x.weight > soglia: w[v.index] = x.weight
    return w

def gruppo_corpo(nomi):
    """peso massimo di alcuni gruppi (ossa) del corpo semplificato"""
    idx = {corpo.vertex_groups[n].index for n in nomi if n in corpo.vertex_groups}
    w = np.zeros(len(corpo.data.vertices))
    for v in corpo.data.vertices:
        for x in v.groups:
            if x.group in idx and x.weight > w[v.index]: w[v.index] = x.weight
    return w

def smooth(x, a_, b_):
    t = np.clip((x - a_) / (b_ - a_), 0, 1); return t * t * (3 - 2 * t)

# ---------------------------------------------------------------------------------------------------------------
# 1. corpo base (con i cursori del viso), abbinamento del corpo semplificato, punti di riferimento
P1 = mix_co(base)
src = GeneralObjectProperties.get_value("asset_source", entity_reference=corpo)
mh = Mhclo(); mh.load(AssetService.find_asset_absolute_path(src, "proxymeshes"))
NV = len(corpo.data.vertices)
VI = np.zeros((NV, 3), int); WI = np.zeros((NV, 3))
for j, vd in mh.verts.items(): VI[j] = vd["verts"]; WI[j] = vd["weights"]
def al_corpo(w_base):
    """valore di un gruppo del corpo base portato sui vertici del corpo semplificato"""
    return (w_base[VI] * WI).sum(1)
def centro(nome_g):
    w = gruppo_base(nome_g, 0.5); return P1[w > 0].mean(0)

orecchie = al_corpo(gruppo_base("ears"))
unghie = al_corpo(gruppo_base("fingernails"))
labbra = al_corpo(gruppo_base("lips"))
occhio_s, occhio_d = centro("joint-l-eye"), centro("joint-r-eye")
O = (occhio_s + occhio_d) / 2
X = occhio_s - occhio_d; D = float(np.linalg.norm(X)); X /= D
Z = np.array([0, 0, 1.0]); Z -= X * (Z @ X); Z /= np.linalg.norm(Z)
F = np.cross(Z, X)
if F[1] > 0: F = -F
def loc(p):
    q = p - O
    return q @ X / D, q @ Z / D, q @ F
gl = gruppo_base("lips", 0.5)
_, bz, _ = loc(P1[gl > 0].mean(0)[None]); bz = float(bz[0])
V = co_di(corpo)
testa_w = gruppo_corpo(["head"])
lx_, lz_, lf_ = loc(V[testa_w > 0.5])
cand = (np.abs(lx_) < 0.08) & (lz_ < -0.2) & (lz_ > -1.6)
naso_z = float(lz_[cand][np.argmax(lf_[cand])])
collo_z = centro("joint-neck")[2]
# nocche (giunture delle dita) e punte delle dita
NOCCHE, PUNTE = [], []
for lato in "lr":
    for d_ in range(1, 6):
        for k in (1, 2, 3):
            nome_g = f"joint-{lato}-finger-{d_}-{k}"
            if nome_g in base.vertex_groups and (d_ > 1 or k > 1):
                NOCCHE.append((centro(nome_g), 0.0075 if k == 1 else 0.0055))
        nome_t = f"joint-{lato}-finger-{d_}-4"
        if nome_t in base.vertex_groups:
            PUNTE.append((centro(nome_t), centro(f"joint-{lato}-finger-{d_}-3")))
log["riferimenti"] = {"distanza_occhi_mm": round(D * 1000, 1), "nocche": len(NOCCHE), "punte": len(PUNTE)}

# ---------------------------------------------------------------------------------------------------------------
# 2. mappa "texel -> punto 3D" della pelle scoperta: testa, collo, petto alto, mani (e polsi)
mat = corpo.material_slots[0].material
nt = mat.node_tree
bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
nril = next((n for n in nt.nodes if n.type == "TEX_IMAGE" and n.image and any(l.to_node.type == "NORMAL_MAP" for l in n.outputs["Color"].links)), None)
ncol = [n for n in nt.nodes if n.type == "TEX_IMAGE" and n.image and n is not nril]
pelle = ncol[0].image
S = pelle.size[0]
me = corpo.data; me.calc_loop_triangles()
nlt = len(me.loop_triangles)
tv = np.empty(nlt * 3, np.int32); me.loop_triangles.foreach_get("vertices", tv); tv = tv.reshape(-1, 3)
tl = np.empty(nlt * 3, np.int32); me.loop_triangles.foreach_get("loops", tl); tl = tl.reshape(-1, 3)
uv = np.empty(len(me.loops) * 2, np.float32); me.uv_layers.active.data.foreach_get("uv", uv); uv = uv.reshape(-1, 2).astype(np.float64)
VN = np.empty(NV * 3, np.float32); me.vertices.foreach_get("normal", VN); VN = VN.reshape(-1, 3).astype(np.float64)
mani_w = gruppo_corpo([g.name for g in corpo.vertex_groups if g.name.startswith(("hand_", "thumb_", "index_", "middle_", "ring_", "pinky_"))])
collo_w = gruppo_corpo(["neck_01"])
polso_w = gruppo_corpo(["lowerarm_l", "lowerarm_r"])
alto = smooth(V[:, 2], collo_z - 0.16, collo_z - 0.10)          # petto alto e spalle (scollo)
scoperto = np.maximum.reduce([testa_w, collo_w, mani_w, polso_w * 0.6, alto])
tri_sel = np.nonzero(scoperto[tv].max(1) > 0.05)[0]

tid = np.full((S, S), -1, np.int32); bar = np.zeros((S, S, 3), np.float32)
for t in tri_sel:
    U = uv[tl[t]] * S - 0.5
    x0, y0 = np.floor(U.min(0)).astype(int); x1, y1 = np.ceil(U.max(0)).astype(int)
    x0, y0 = max(x0, 0), max(y0, 0); x1, y1 = min(x1, S - 1), min(y1, S - 1)
    if x1 < x0 or y1 < y0: continue
    xs, ys = np.meshgrid(np.arange(x0, x1 + 1), np.arange(y0, y1 + 1))
    (ax, ay), (bx, by), (cx, cy) = U
    den = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
    if abs(den) < 1e-12: continue
    l0 = ((by - cy) * (xs - cx) + (cx - bx) * (ys - cy)) / den
    l1 = ((cy - ay) * (xs - cx) + (ax - cx) * (ys - cy)) / den
    l2 = 1 - l0 - l1
    dentro = (l0 >= -0.02) & (l1 >= -0.02) & (l2 >= -0.02)
    tid[ys[dentro], xs[dentro]] = t
    bar[ys[dentro], xs[dentro]] = np.stack([l0[dentro], l1[dentro], l2[dentro]], -1)
pix = np.nonzero(tid >= 0)
T_ = tid[pix]; B_ = bar[pix].astype(np.float64)
def interp(attr): return (B_ * attr[tv[T_]]).sum(1)
pos = (B_[:, :, None] * V[tv[T_]]).sum(1)
nor = (B_[:, :, None] * VN[tv[T_]]).sum(1); nor /= np.linalg.norm(nor, axis=1, keepdims=True)
E1 = V[tv[:, 1]] - V[tv[:, 0]]; E2 = V[tv[:, 2]] - V[tv[:, 0]]
D1 = uv[tl[:, 1]] - uv[tl[:, 0]]; D2 = uv[tl[:, 2]] - uv[tl[:, 0]]
det = D1[:, 0] * D2[:, 1] - D2[:, 0] * D1[:, 1]; det = np.where(np.abs(det) < 1e-12, 1e-12, det)
TT = (E1 * D2[:, 1:2] - E2 * D1[:, 1:2]) / det[:, None]
BB = (E2 * D1[:, 0:1] - E1 * D2[:, 0:1]) / det[:, None]
Tn = TT[T_]; Tn -= nor * (Tn * nor).sum(1, keepdims=True); Tn /= np.linalg.norm(Tn, axis=1, keepdims=True) + 1e-12
Bn = BB[T_]; Bn -= nor * (Bn * nor).sum(1, keepdims=True); Bn /= np.linalg.norm(Bn, axis=1, keepdims=True) + 1e-12
w_sc, w_te, w_ma, w_or, w_un, w_la = (interp(x) for x in (scoperto, testa_w, mani_w, orecchie, unghie, labbra))
lx, lz, lf = loc(pos)
viso = (w_te > 0.5) & (lf > -0.035)
log["texel"] = int(len(pos))

# ---------------------------------------------------------------------------------------------------------------
# rumore 3D (valori su una griglia, interpolati): base di macchie, pori e irregolarita'
TAB = rng.random(1 << 20)
def rumore(p, cella):
    q = p / cella
    i = np.floor(q).astype(np.int64); f = q - i; f = f * f * (3 - 2 * f)
    def h(dx, dy, dz):
        return TAB[(((i[:, 0] + dx) * 73856093) ^ ((i[:, 1] + dy) * 19349663) ^ ((i[:, 2] + dz) * 83492791)) & ((1 << 20) - 1)]
    x0 = h(0, 0, 0) * (1 - f[:, 0]) + h(1, 0, 0) * f[:, 0]
    x1 = h(0, 1, 0) * (1 - f[:, 0]) + h(1, 1, 0) * f[:, 0]
    x2 = h(0, 0, 1) * (1 - f[:, 0]) + h(1, 0, 1) * f[:, 0]
    x3 = h(0, 1, 1) * (1 - f[:, 0]) + h(1, 1, 1) * f[:, 0]
    y0 = x0 * (1 - f[:, 1]) + x1 * f[:, 1]; y1 = x2 * (1 - f[:, 1]) + x3 * f[:, 1]
    return (y0 * (1 - f[:, 2]) + y1 * f[:, 2]) * 2 - 1

def gauss(p, c, r): return np.exp(-(np.linalg.norm(p - c, axis=1) / r) ** 2)
def gauss_viso(x0, z0, rx, rz): return np.exp(-((lx - x0) / rx) ** 2 - ((lz - z0) / rz) ** 2) * viso

# ---------------------------------------------------------------------------------------------------------------
# 3. colore
px = np.array(pelle.pixels[:], np.float32).reshape(S, S, 4)
if P["base"]: px[..., :3] *= np.array(P["base"], np.float32)
col = px[pix][:, :3].astype(np.float64)
# abbronzatura (sfuma ai bordi della zona scoperta)
sole = np.clip(w_sc * 1.15, 0, 1)
col *= 1 - sole[:, None] * (1 - np.array(P["sole"]))
# macchie leggere (due scale) e lieve variazione di tinta
m1 = rumore(pos, 0.006) * 0.6 + rumore(pos, 0.016) * 0.4
m2 = rumore(pos + 3.7, 0.010)
col *= (1 + P["macchie"] * m1 * w_sc)[:, None]
col[:, 0] *= 1 + 0.02 * m2 * w_sc
# grana fine (1,5 mm): la "pelle" che si legge ancora da 1,3 m dopo la riduzione delle texture
col *= (1 + P["grana"] * rumore(pos + 7.7, 0.0015) * w_sc)[:, None]
# collo: piu' esposto al sole del petto (nuca e lati), segnato come il viso
solo_collo = np.clip(interp(collo_w) - w_te, 0, 1)
col *= 1 - (P["collo"] * solo_collo)[:, None] * np.array([0.6, 0.9, 1.1])
# rossore: naso, guance, orecchie, nocche e punte delle dita
ros = np.zeros(len(pos))
ros = np.maximum(ros, 0.9 * gauss_viso(0.0, naso_z + 0.05, 0.20, 0.28))
for s in (1, -1):
    ros = np.maximum(ros, 0.75 * gauss_viso(0.62 * s, (naso_z + bz) / 2 + 0.05, 0.30, 0.26))
    ros = np.maximum(ros, 0.35 * gauss_viso(0.30 * s, naso_z - 0.02, 0.12, 0.10))      # ali del naso
ros = np.maximum(ros, 0.85 * np.clip(w_or, 0, 1))
for c, r in NOCCHE: ros = np.maximum(ros, 0.8 * gauss(pos, c, r) * (w_ma > 0.3))
for tip, _ in PUNTE: ros = np.maximum(ros, 0.5 * gauss(pos, tip, 0.008) * (w_ma > 0.3))
ros *= 0.85 + 0.15 * m2
col *= 1 - (P["rossore"] * ros)[:, None] * np.array([-0.04, 0.30, 0.30])
# lentiggini di lei: nuvola leggera (si legge da lontano) e lentiggini di varie misure, fitte su naso e zigomi
L = P["lentiggini"]
if L:
    zona = np.exp(-(lx / 0.95) ** 2 - ((lz - (naso_z + 0.10)) / 0.45) ** 2) * viso
    zona = np.maximum(zona, 0.8 * np.exp(-(lx / 0.25) ** 2 - ((lz - (naso_z + 0.25)) / 0.35) ** 2) * viso)   # dorso del naso
    col *= 1 - (L["nuvola"] * zona * (0.7 + 0.3 * m1))[:, None] * np.array([0.35, 0.65, 0.95])
    ix = np.nonzero(zona > 0.15)[0]
    pr = zona[ix] ** 1.5; pr /= pr.sum()
    scelti = ix[rng.choice(len(ix), L["n"], replace=False, p=pr)]
    kd = KDTree(len(ix))
    for k, j in enumerate(ix): kd.insert(pos[j], k)
    kd.balance()
    lent = np.zeros(len(pos))
    for j in scelti:
        r = rng.uniform(0.9, 2.1) * 1e-3
        ids = np.array([ix[i] for _, i, _ in kd.find_range(pos[j], 3 * r)], int)
        if len(ids): lent[ids] = np.maximum(lent[ids], np.exp(-(np.linalg.norm(pos[ids] - pos[j], axis=1) / r) ** 2) * rng.uniform(0.12, 0.24))
    col *= 1 - lent[:, None] * np.array([0.35, 0.60, 0.85])
    log["lentiggini"] = L["n"]
# collo come il viso (popolano al sole): il collo scoperto prende il tono medio del viso (zone non arrossate);
# il passaggio morbido (2,5 cm) sta solo sotto la stoffa, cioe' dove un raggio dalla pelle incontra i vestiti
if P["collo_viso"]:
    from mathutils.bvhtree import BVHTree
    esclusi = ("short02", "beard", "low-poly", "eyelashes", "eyebrow")
    vesti = [o for o in bpy.data.objects if o.type == "MESH" and o.parent == rig and o is not corpo and o.name != NOME
             and not any(k in o.name for k in esclusi)]
    vv, pp, off = [], [], 0
    for o in vesti:
        cv = co_di(o); vv += [Vector(v) for v in cv]
        pp += [tuple(i + off for i in p_.vertices) for p_ in o.data.polygons]; off += len(cv)
    bvh_v = BVHTree.FromPolygons(vv, pp)
    zona = np.nonzero((w_te < 0.98) & (w_sc > 0.05) & (w_ma < 0.3) & (pos[:, 2] > collo_z - 0.30))[0]
    sotto = np.zeros(len(pos), bool)
    for j in zona:
        if bvh_v.ray_cast(Vector(pos[j] + nor[j] * 5e-4), Vector(nor[j]), 0.05)[0] is not None: sotto[j] = True
    nudo = zona[~sotto[zona]]
    rif_viso = np.median(col[viso & (ros < 0.12) & (lz > naso_z) & (lz < 0.45)], 0)
    rif_collo = np.median(col[nudo[w_te[nudo] < 0.2]], 0)
    lum = lambda c: float(c @ np.array([0.2126, 0.7152, 0.0722]))
    # stessa luminosita' del viso, tinta appena calda (il rapporto canale per canale arrossava troppo il collo)
    fatt = np.clip(lum(rif_viso) / lum(rif_collo) * np.array([1.03, 0.99, 0.95]), 0.6, 1.05)
    kd_n = KDTree(len(nudo[::2]))
    for k, j in enumerate(nudo[::2]): kd_n.insert(pos[j], k)
    kd_n.balance()
    g = np.zeros(len(pos)); g[nudo] = 1
    cop = zona[sotto[zona]]
    dcop = np.array([kd_n.find(pos[j])[2] for j in cop])
    g[cop] = 1 - smooth(dcop, 0.0, 0.025)
    g *= 1 - np.clip(w_te, 0, 1)                         # sulla testa il colore e' gia' quello del viso
    col *= 1 - g[:, None] * (1 - fatt)
    log["collo"] = {"texel_scoperti": int(len(nudo)), "texel_sotto_stoffa": int(len(cop)),
                    "fattore": [round(float(x), 3) for x in fatt]}

# mani: un po' di sporco (piu' sulle punte delle dita e nelle pieghe), unghie corte con il bordo e le cuticole sporchi
sporco = np.clip(0.35 + 0.8 * rumore(pos + 9.1, 0.005), 0, 1) * (w_ma > 0.3)
for tip, _ in PUNTE: sporco = np.maximum(sporco, 0.95 * gauss(pos, tip, 0.013) * (w_ma > 0.3))
for c, r in NOCCHE: sporco = np.maximum(sporco, 0.6 * gauss(pos, c, r * 0.8) * (w_ma > 0.3))   # nelle pieghe
tinta_sporco = np.array([0.30, 0.24, 0.18])                                                        # terra e fuliggine
k_s = (P["sporco_mani"] * sporco)[:, None]
col = col * (1 - k_s) + tinta_sporco * k_s
un = np.clip((w_un - 0.35) / 0.4, 0, 1)
# unghie corte: via il bordo libero bianco della texture di MakeHuman (chiaro e poco saturo sulle dita), al suo posto
# la punta del dito con un filo di sporco
c0 = px[pix][:, :3].astype(np.float64)
lum0 = c0.mean(1); sat0 = c0.max(1) - c0.min(1)
bianco = np.clip((lum0 - 0.62) / 0.12, 0, 1) * np.clip((0.22 - sat0) / 0.08, 0, 1) * (w_ma > 0.3)
col = col * (1 - 0.55 * un[:, None]) + np.array([0.66, 0.50, 0.44]) * 0.55 * un[:, None]          # unghia: rosata, opaca
punta_un = np.zeros(len(pos))
for tip, prev in PUNTE:
    asse = (tip - prev) / np.linalg.norm(tip - prev)
    a_ = (pos - tip) @ asse
    punta_un = np.maximum(punta_un, smooth(a_, -0.004, -0.0015) * gauss(pos, tip, 0.011))
bordo_un = np.clip(1 - np.abs(w_un - 0.45) / 0.25, 0, 1)                  # cuticole (margine dell'unghia)
sp_un = np.clip(np.maximum(un * punta_un, bianco) + 0.4 * bordo_un, 0, 1) * P["sporco_unghie"]
col = col * (1 - sp_un[:, None]) + np.array([0.20, 0.16, 0.12]) * sp_un[:, None]
pelle_dito = np.clip(bianco * 1.0 - sp_un, 0, 1)[:, None]                          # resto del bianco: pelle della punta
col = col * (1 - pelle_dito) + np.array(col[(w_ma > 0.3) & (un < 0.1)].mean(0)) * pelle_dito
log["unghie_texel"] = int((un > 0.5).sum()); log["bordo_bianco_texel"] = int((bianco > 0.5).sum())

# ---------------------------------------------------------------------------------------------------------------
# 4. rilievo fine: pori (fitti su naso e guance), irregolarita', pieghe delle nocche
pori_zona = np.clip(0.55 + 0.45 * (gauss_viso(0.0, naso_z, 0.35, 0.4) + np.maximum(gauss_viso(0.6, naso_z - 0.1, 0.4, 0.4), gauss_viso(-0.6, naso_z - 0.1, 0.4, 0.4))), 0, 1)
def altezza(p, idx=None):
    w = w_sc if idx is None else w_sc[idx]
    pz = pori_zona if idx is None else pori_zona[idx]
    pr_ = np.clip(rumore(p, 0.0007) - 0.25, 0, None)              # pori: piccole fossette
    h = -P["pori"] * 1e-3 * pr_ * 2.2 * pz
    h += P["irregolare"] * 1e-3 * (rumore(p + 1.3, 0.0018) * 0.6 + rumore(p + 5.1, 0.004) * 0.4)
    wm = (w_ma > 0.3) if idx is None else (w_ma[idx] > 0.3)
    for c, r in NOCCHE:
        d = np.linalg.norm(p - c, axis=1)
        vic = (d < r * 1.2) & wm
        if not vic.any(): continue
        # pieghe: anelli attorno alla giuntura (righe trasversali al dito)
        h[vic] -= P["nocche"] * 1e-3 * (0.5 + 0.5 * np.cos(d[vic] / 0.0011 * np.pi)) * (1 - d[vic] / (r * 1.2))
    return h * w
eps = 1.5e-4
dT = (altezza(pos + Tn * eps) - altezza(pos - Tn * eps)) / (2 * eps)
dB = (altezza(pos + Bn * eps) - altezza(pos - Bn * eps)) / (2 * eps)
if nril is not None:
    r0 = np.array(nril.image.pixels[:], np.float32).reshape(S, S, 4)
else:
    r0 = np.zeros((S, S, 4), np.float32); r0[..., :2] = 0.5; r0[..., 2:] = 1
n_old = r0[pix][:, :3].astype(np.float64) * 2 - 1
n_new = n_old + np.stack([-dT, -dB, np.zeros_like(dT)], 1)
n_new /= np.linalg.norm(n_new, axis=1, keepdims=True)
ril = r0.copy(); ril[pix[0], pix[1], :3] = (n_new * 0.5 + 0.5).astype(np.float32)

# ---------------------------------------------------------------------------------------------------------------
# 5. lucidita' (ruvidezza 0-1): pelle 0,66; fronte e naso piu' lucidi, guance opache, labbra e unghie lucide
rug = np.full(len(pos), 0.66)
tz = np.maximum(gauss_viso(0.0, 0.75, 0.55, 0.35), gauss_viso(0.0, naso_z + 0.15, 0.22, 0.45))
rug -= 0.17 * tz
for s in (1, -1): rug += 0.09 * gauss_viso(0.62 * s, (naso_z + bz) / 2, 0.32, 0.3)
rug -= 0.14 * np.clip(w_la, 0, 1)
rug -= 0.26 * un
rug += 0.06 * sporco * (w_ma > 0.3)
rug += 0.04 * m1
rug = np.clip(rug, 0.3, 0.85)
R = np.full((S, S), 0.70, np.float32); R[pix] = rug

# ---------------------------------------------------------------------------------------------------------------
# salvataggio delle immagini e materiale
OUTDIR = os.path.dirname(os.path.abspath(OUT))
TEXDIR = os.path.join(OUTDIR, "textures", "pelle"); os.makedirs(TEXDIR, exist_ok=True)
def salva(nome_img, dati, noncolor, lato=None):
    h_, w_ = dati.shape[:2]
    img = bpy.data.images.new(nome_img, w_, h_, alpha=True)
    if noncolor: img.colorspace_settings.name = "Non-Color"
    img.pixels.foreach_set(dati.astype(np.float32).ravel())
    if lato and lato < w_: img.scale(lato, lato)
    f = os.path.join(TEXDIR, nome_img + ".png")
    img.filepath_raw = f; img.file_format = "PNG"; img.save()
    img.filepath = bpy.path.relpath(f); img.reload()
    if noncolor: img.colorspace_settings.name = "Non-Color"
    return img
nuova = px.copy(); nuova[pix[0], pix[1], :3] = np.clip(col, 0, 1)
img_c = salva(NOME + "_pelle", nuova, False)
img_r = salva(NOME + "_pelle_rilievo", ril, True)
Rimg = np.ones((S, S, 4), np.float32); Rimg[..., 0] = R; Rimg[..., 1] = R; Rimg[..., 2] = R
img_g = salva(NOME + "_pelle_ruvidezza", Rimg, True, RUVIDEZZA_PX)
for n in ncol: n.image = img_c
if nril is not None:
    nril.image = img_r
else:
    nril = nt.nodes.new("ShaderNodeTexImage"); nril.image = img_r
    nm = nt.nodes.new("ShaderNodeNormalMap")
    nt.links.new(nril.outputs["Color"], nm.inputs["Color"]); nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
ng = nt.nodes.new("ShaderNodeTexImage"); ng.image = img_g; ng.name = "Ruvidezza"; ng.location = (-600, -700)
ns = nt.nodes.new("ShaderNodeSeparateColor"); ns.location = (-300, -700)
nt.links.new(ng.outputs["Color"], ns.inputs["Color"]); nt.links.new(ns.outputs["Green"], bsdf.inputs["Roughness"])
mat["pelle"] = 1          # l'esportazione non deve ritingere la pelle (tinta gia' nel colore)

bpy.ops.wm.save_as_mainfile(filepath=OUT)
print("PELLE", json.dumps(log, indent=1))
print("FATTO", NOME)
