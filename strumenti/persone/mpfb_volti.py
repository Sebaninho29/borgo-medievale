# Passaggio di realismo, voce 2: VOLTI (Blender in background, file separato; NON tocca il borgo ne' il generatore).
# Parte dal .blend finito della persona (<nome>_H.blend) e ne salva uno nuovo:
# 1. tratti personali con i cursori di MPFB (naso, mascella, zigomi, occhi, labbra, orecchie), leggera asimmetria
#    (cursori "asym" di MPFB, destra e sinistra diverse) ed espressione rilassata (unita' d'espressione di MPFB, poco);
# 2. il corpo semplificato, gli occhi, le sopracciglia, la barba, i capelli e la cuffia seguono il viso nuovo
#    (stesso spostamento del corpo base, letto dall'abbinamento .mhclo; per i capi modificati, dai vertici vicini);
# 3. ciglia (MakeHuman, CC0) e sguardo appena orientato (occhi ruotati di pochi gradi, in basso e di lato);
# 4. pelle del viso dipinta sulla texture: rughe d'espressione (lui), contorno delle palpebre, lentiggini e piccole
#    irregolarita' (lei), sopracciglia a peli sfumati (al posto delle carte di MakeHuman) e attaccatura dei capelli
#    sfumata (lui), con la loro texture di rilievo (normal map) per la luce radente;
# 5. cuffia con l'orlo ripiegato (spessore sul bordo attorno al viso).
# Uso: blender -b <nome>_H.blend --python-exit-code 1 --python mpfb_volti.py -- <nome> <out.blend>
import bpy, sys, os, math, shutil, json
import numpy as np
from mathutils import Matrix, Vector

a = sys.argv[sys.argv.index("--") + 1:]
NOME, OUT = a[0], a[1]
RADICE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CILIA_DIR = os.path.join(RADICE, "anteprime", "prova_persone", "mh_system_assets", "estratto", "eyelashes")

from bl_ext.user_default.mpfb.services.targetservice import TargetService
from bl_ext.user_default.mpfb.services.humanservice import HumanService
from bl_ext.user_default.mpfb.services.assetservice import AssetService
from bl_ext.user_default.mpfb.entities.objectproperties import GeneralObjectProperties
from bl_ext.user_default.mpfb.entities.clothes.mhclo import Mhclo
import bl_ext.user_default.mpfb as MPFB
UNITA = os.path.join(os.path.dirname(MPFB.__file__), "data", "targets", "expression", "units", "caucasian")

# ---------------------------------------------------------------------------------------------------------------
# PARAMETRI DEI VOLTI (valori dei cursori MPFB: 0-1; tutto discreto)
VOLTI = {
    # popolano: mezza eta', viso segnato dal lavoro all'aperto; naso con la gobba e un po' storto, zigomi marcati,
    # palpebre piu' pesanti e borse sotto gli occhi, orecchie un po' grandi e non uguali
    "popolano": {
        "forma": {"nose-hump-incr": 0.40, "nose-scale-vert-incr": 0.15, "nose-point-width-incr": 0.25,
                  "nose-flaring-incr": 0.15, "nose-point-down": 0.15,
                  "l-cheek-bones-incr": 0.30, "r-cheek-bones-incr": 0.22, "l-cheek-volume-decr": 0.20, "r-cheek-volume-decr": 0.25,
                  "chin-width-incr": 0.20, "chin-bones-incr": 0.20, "chin-prominent-incr": 0.10,
                  "l-eye-bag-incr": 0.35, "r-eye-bag-incr": 0.30, "l-eye-eyefold-down": 0.25, "r-eye-eyefold-down": 0.30,
                  "l-eye-scale-decr": 0.10, "r-eye-scale-decr": 0.06, "eyebrows-trans-down": 0.15,
                  "mouth-upperlip-volume-decr": 0.20, "mouth-lowerlip-volume-incr": 0.10, "mouth-scale-horiz-incr": 0.10,
                  "l-ear-scale-incr": 0.25, "r-ear-scale-incr": 0.18, "l-ear-flap-incr": 0.30, "r-ear-flap-incr": 0.15,
                  "l-ear-lobe-incr": 0.20, "r-ear-lobe-incr": 0.20, "head-age-incr": 0.25,
                  # asimmetria
                  "asym-nose-1-l": 0.35, "asym-eye-2-r": 0.25, "asym-brown-1-r": 0.30, "asym-mouth-1-l": 0.20,
                  "asym-jaw-1-l": 0.15, "asym-cheek-1-r": 0.15},
        # espressione rilassata: occhi appena socchiusi, un sopracciglio piu' alto, angoli della bocca appena su
        "espressione": {"eye-left-slit": 0.20, "eye-right-slit": 0.15, "eyebrows-right-extern-up": 0.12,
                        "mouth-corner-puller": 0.10},
        "ciglia": "eyelashes01", "iride": (0.34, 0.21, 0.12), "iride_luce": 1.0,      # bruno scuro
        "sguardo": (3.0, -3.5),      # gradi: in basso, di lato (+ verso la sua sinistra)
        "rughe": True, "lentiggini": 0, "bordo": (0.38, 0.14),     # contorno delle palpebre: sopra, sotto
        # sopracciglia dipinte (al posto delle carte di MakeHuman): colore sRGB, mezza altezza alla testa e alla coda (mm),
        # numero di peli per lato, larghezza del pelo (mm)
        "sopracciglia": {"tinta": (0.20, 0.13, 0.08), "testa": 4.6, "coda": 1.9, "peli": 1500, "pelo": 0.30},
        # attaccatura dei capelli: pelle scurita sotto i capelli e peli corti dipinti dove nascono
        "attaccatura": {"tinta": (0.22, 0.16, 0.11), "peli": 2600},
    },
    # popolana: giovane, viso di campagna non "di porcellana": naso con un po' di carattere, guance piene,
    # labbro inferiore pieno, piccola asimmetria
    "popolana": {
        "forma": {"nose-hump-incr": 0.12, "nose-point-width-incr": 0.15, "nose-point-up": 0.10, "nose-scale-horiz-incr": 0.08,
                  "l-cheek-volume-incr": 0.18, "r-cheek-volume-incr": 0.12, "l-cheek-bones-incr": 0.10, "r-cheek-bones-incr": 0.14,
                  "chin-width-incr": 0.10, "chin-height-decr": 0.10,
                  "mouth-lowerlip-volume-incr": 0.20, "mouth-cupidsbow-incr": 0.25, "mouth-upperlip-volume-incr": 0.05,
                  "mouth-scale-horiz-decr": 0.08,
                  "l-eye-scale-incr": 0.04, "l-eye-eyefold-down": 0.10, "r-eye-eyefold-down": 0.14,
                  "l-eye-bag-incr": 0.10, "r-eye-bag-incr": 0.10,
                  # asimmetria
                  "asym-eye-1-l": 0.18, "asym-nose-2-l": 0.15, "asym-mouth-2-r": 0.15, "asym-cheek-1-r": 0.15,
                  "asym-brown-2-l": 0.15},
        "espressione": {"eye-left-slit": 0.10, "eye-right-slit": 0.12, "mouth-corner-puller": 0.12,
                        "eyebrows-left-inner-up": 0.08},
        "ciglia": "eyelashes01", "iride": (0.30, 0.31, 0.21), "iride_luce": 1.9,      # nocciola verde, piu' chiara
        "sguardo": (2.5, 4.0),
        "rughe": False, "lentiggini": 110, "bordo": (0.22, 0.08),
        "sopracciglia": {"tinta": (0.36, 0.25, 0.16), "testa": 3.8, "coda": 1.5, "peli": 1100, "pelo": 0.25},
        "attaccatura": None,
    },
}
P = VOLTI[NOME]
rng = np.random.default_rng(29 if NOME == "popolano" else 31)

sc = bpy.context.scene
base = bpy.data.objects[NOME]
rig = bpy.data.objects[NOME + "_rig"]
corpo = bpy.data.objects[NOME + "_corpo"]
occhi = bpy.data.objects[NOME + ".low-poly"]
log = {}

def mix_co(o):
    """posizioni del corpo base con tutte le shape key (com'e' la persona a riposo)"""
    k = o.shape_key_add(name="tmp_mix", from_mix=True)
    co = np.empty(len(o.data.vertices) * 3, np.float32); k.data.foreach_get("co", co)
    o.shape_key_remove(k)
    return co.reshape(-1, 3).astype(np.float64)

def co_di(o):
    co = np.empty(len(o.data.vertices) * 3, np.float32); o.data.vertices.foreach_get("co", co)
    return co.reshape(-1, 3).astype(np.float64)

def sposta(o, d):
    """aggiunge lo spostamento d (n,3) a un oggetto, anche alle sue shape key se ne ha"""
    if o.data.shape_keys:
        for kb in o.data.shape_keys.key_blocks:
            c = np.empty(len(kb.data) * 3, np.float32); kb.data.foreach_get("co", c)
            kb.data.foreach_set("co", (c.reshape(-1, 3) + d).astype(np.float32).ravel())
    c = co_di(o) + d
    o.data.vertices.foreach_set("co", c.astype(np.float32).ravel()); o.data.update()

# ---------------------------------------------------------------------------------------------------------------
# 1. cursori MPFB sul corpo base
P0 = mix_co(base)
for t, v in P["forma"].items():
    p = TargetService.target_full_path(t)
    if not p: raise FileNotFoundError("cursore " + t)
    TargetService.load_target(base, p, weight=v, name=t)
for t, v in P["espressione"].items():
    p = os.path.join(UNITA, t + ".target.gz")
    if not os.path.exists(p): raise FileNotFoundError(p)
    TargetService.load_target(base, p, weight=v, name="espr-" + t)
P1 = mix_co(base)
DV = P1 - P0
log["spostamento_max_mm"] = round(float(np.linalg.norm(DV, axis=1).max()) * 1000, 2)

# 2. gli oggetti legati al viso seguono il corpo base
from mathutils.kdtree import KDTree
kd = None
def delta_vicini(co):
    """capi modificati (vertici diversi dal .mhclo): media pesata dei 6 vertici del corpo base piu' vicini"""
    global kd
    if kd is None:
        kd = KDTree(len(P0))
        for i, p in enumerate(P0): kd.insert(p, i)
        kd.balance()
    out = np.zeros_like(co)
    for j, p in enumerate(co):
        vic = kd.find_n(p, 6)
        w = np.array([1.0 / max(d, 1e-4) for _, _, d in vic]); w /= w.sum()
        out[j] = sum(wi * DV[i] for wi, (_, i, _) in zip(w, vic))
    return out

def mhclo_di(o):
    src = GeneralObjectProperties.get_value("asset_source", entity_reference=o)
    tipo = GeneralObjectProperties.get_value("object_type", entity_reference=o)
    if not src or not tipo: return None
    sub = {"proxymeshes": "proxymeshes"}.get(str(tipo).lower(), str(tipo).lower())
    pth = AssetService.find_asset_absolute_path(src, sub)
    if not pth or not os.path.exists(pth): return None
    m = Mhclo(); m.load(pth); return m

zona = np.nonzero(np.linalg.norm(DV, axis=1) > 1e-6)[0]
zmin, zmax = P0[zona].min(0) - 0.03, P0[zona].max(0) + 0.03
metodo = {}
for o in [x for x in bpy.data.objects if x.type == "MESH" and x.parent == rig and x != base]:
    co = co_di(o)
    vicino = np.all((co >= zmin) & (co <= zmax), axis=1)
    if not vicino.any(): continue
    m = mhclo_di(o)
    if m and len(m.verts) == len(co):
        d = np.zeros_like(co)
        for j, vd in m.verts.items():
            d[j] = sum(w * DV[v] for v, w in zip(vd["verts"], vd["weights"]))
        metodo[o.name] = "mhclo"
    else:
        d = np.zeros_like(co)
        idx = np.nonzero(vicino)[0]
        d[idx] = delta_vicini(co[idx])
        metodo[o.name] = "vicini (%d vertici)" % len(idx)
    if np.abs(d).max() < 1e-7: metodo.pop(o.name); continue
    sposta(o, d)
log["oggetti_spostati"] = metodo

# 3a. ciglia (MakeHuman CC0), adattate al viso nuovo; texture accanto alle altre (percorso relativo)
OUTDIR = os.path.dirname(os.path.abspath(OUT))
cil = os.path.join(CILIA_DIR, P["ciglia"], P["ciglia"] + ".mhclo")
prima = set(bpy.data.objects)
HumanService.add_mhclo_asset(cil, base, asset_type="Eyelashes", material_type="GAMEENGINE")
nuovi = [o for o in bpy.data.objects if o not in prima and o.type == "MESH"]
ciglia = nuovi[0]; ciglia.name = NOME + "." + P["ciglia"]
for s in ciglia.material_slots:
    if s.material: s.material.name = NOME + "." + P["ciglia"]
for img in {n.image for s in ciglia.material_slots if s.material for n in s.material.node_tree.nodes if n.type == "TEX_IMAGE" and n.image}:
    src = bpy.path.abspath(img.filepath)
    dest = os.path.join(OUTDIR, "textures", P["ciglia"], os.path.basename(src))
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    if not os.path.exists(dest): shutil.copy2(src, dest)
    img.filepath = bpy.path.relpath(dest)
log["ciglia_triangoli"] = sum(len(p.vertices) - 2 for p in ciglia.data.polygons)

# 3b. sguardo: ogni occhio ruota di pochi gradi attorno al suo centro (in basso e di lato)
def gruppo_centro(nome_g):
    g = base.vertex_groups[nome_g].index
    idx = [v.index for v in base.data.vertices if any(x.group == g and x.weight > 0.5 for x in v.groups)]
    return P1[idx].mean(0)
occhio_s = gruppo_centro("joint-l-eye"); occhio_d = gruppo_centro("joint-r-eye")
co = co_di(occhi)
sx = np.sign(occhio_s[0])               # lato x dell'occhio sinistro (sinistra della persona)
giu, lato = P["sguardo"]
R = (Matrix.Rotation(math.radians(lato) * sx, 3, "Z") @ Matrix.Rotation(math.radians(giu), 3, "X"))
R = np.array(R)
nuovo = co.copy()
for meta in (co[:, 0] * sx > 0, co[:, 0] * sx <= 0):
    c = (co[meta].min(0) + co[meta].max(0)) / 2
    nuovo[meta] = (co[meta] - c) @ R.T + c
occhi.data.vertices.foreach_set("co", nuovo.astype(np.float32).ravel()); occhi.data.update()
CENTRI, RAGGI = [], []
for meta in (co[:, 0] * sx > 0, co[:, 0] * sx <= 0):
    CENTRI.append((co[meta].min(0) + co[meta].max(0)) / 2); RAGGI.append(float(((co[meta].max(0) - co[meta].min(0)) / 2).mean()))

# 3c. iride: il "brown" di MakeHuman e' rosso mattone; tinta naturale a luminosita' invariata, anello esterno piu' scuro
mo = occhi.material_slots[0].material
src_o = next(n.image for n in mo.node_tree.nodes if n.type == "TEX_IMAGE" and n.image)
wo, ho = src_o.size
e = np.array(src_o.pixels[:], np.float32).reshape(ho, wo, 4)
rgb = e[..., :3]
satur = rgb.max(-1) - rgb.min(-1)
yy, xx = np.mgrid[0:ho, 0:wo]
forte = (satur > 0.15) & (rgb[..., 0] - rgb[..., 2] > 0.12) & (rgb.mean(-1) < 0.5)   # iride: rossiccia e scura (non il disco azzurro)
irid = np.zeros((ho, wo)); dmin = np.full((ho, wo), 9.0)
for meta in ((xx + yy) < (wo + ho) / 2, (xx + yy) >= (wo + ho) / 2):   # due occhi sulla diagonale della texture
    m = forte & meta
    if m.sum() < 50: continue
    cy, cx = yy[m].mean(), xx[m].mean()
    rr = float(np.percentile(np.hypot(yy[m] - cy, xx[m] - cx), 99)) * 1.04   # bordo reale dell'iride
    d = np.hypot(yy - cy, xx - cx) / rr
    irid = np.maximum(irid, np.clip((1.08 - d) / 0.08, 0, 1))
    dmin = np.minimum(dmin, d)
    anello = np.exp(-((d - 0.97) / 0.06) ** 2)
    rgb *= (1 - 0.35 * anello * (d < 1.1))[..., None]
lum = rgb.mean(-1, keepdims=True)
irid = irid * np.clip((0.55 - lum[..., 0]) / 0.15, 0, 1)   # solo i pixel scuri dell'iride, non il bianco dell'occhio
tinta = np.array(P["iride"]); tinta = tinta / tinta.mean()
pup = np.clip((lum - 0.05) / 0.05, 0, 1) * np.clip((0.92 - dmin) / 0.08, 0, 1)[..., None]   # pupilla nera, bordo non schiarito
rgb[:] = rgb * (1 - irid[..., None]) + np.clip(lum * tinta * (1 + (P["iride_luce"] - 1) * pup), 0, 1) * irid[..., None]
img_o = bpy.data.images.new(NOME + "_occhi", wo, ho, alpha=True)
img_o.pixels.foreach_set(e.ravel())
TEXDIR = os.path.join(OUTDIR, "textures", "volti"); os.makedirs(TEXDIR, exist_ok=True)
f = os.path.join(TEXDIR, NOME + "_occhi.png"); img_o.filepath_raw = f; img_o.file_format = "PNG"; img_o.save()
img_o.filepath = bpy.path.relpath(f); img_o.reload()
for n in mo.node_tree.nodes:
    if n.type == "TEX_IMAGE" and n.image == src_o: n.image = img_o

# ---------------------------------------------------------------------------------------------------------------
# 4. pelle del viso: mappa "texel -> punto 3D" della testa nel corpo semplificato, poi rughe e contorni definiti in 3D
mat = corpo.material_slots[0].material
nt = mat.node_tree
bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
pelle = next(n.image for n in nt.nodes if n.type == "TEX_IMAGE" and n.image)
S = pelle.size[0]
me = corpo.data
me.calc_loop_triangles()
nlt = len(me.loop_triangles)
tv = np.empty(nlt * 3, np.int32); me.loop_triangles.foreach_get("vertices", tv); tv = tv.reshape(-1, 3)
tl = np.empty(nlt * 3, np.int32); me.loop_triangles.foreach_get("loops", tl); tl = tl.reshape(-1, 3)
uv = np.empty(len(me.loops) * 2, np.float32); me.uv_layers.active.data.foreach_get("uv", uv); uv = uv.reshape(-1, 2).astype(np.float64)
V = co_di(corpo)
VN = np.empty(len(me.vertices) * 3, np.float32); me.vertices.foreach_get("normal", VN); VN = VN.reshape(-1, 3).astype(np.float64)
gt = corpo.vertex_groups["head"].index
testa = np.zeros(len(V), bool)
for v in me.vertices:
    for x in v.groups:
        if x.group == gt and x.weight > 0.5: testa[v.index] = True
tri_testa = np.nonzero(testa[tv].all(1))[0]

tid = np.full((S, S), -1, np.int32)
bar = np.zeros((S, S, 3), np.float32)
for t in tri_testa:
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
    yy, xx = ys[dentro], xs[dentro]
    tid[yy, xx] = t
    bar[yy, xx] = np.stack([l0[dentro], l1[dentro], l2[dentro]], -1)
pix = np.nonzero(tid >= 0)
T_ = tid[pix]; B_ = bar[pix].astype(np.float64)
pos = (B_[:, :, None] * V[tv[T_]]).sum(1)
nor = (B_[:, :, None] * VN[tv[T_]]).sum(1); nor /= np.linalg.norm(nor, axis=1, keepdims=True)
# direzioni della texture sulla superficie (dP/du, dP/dv) per triangolo
E1 = V[tv[:, 1]] - V[tv[:, 0]]; E2 = V[tv[:, 2]] - V[tv[:, 0]]
D1 = uv[tl[:, 1]] - uv[tl[:, 0]]; D2 = uv[tl[:, 2]] - uv[tl[:, 0]]
r = 1.0 / np.where(np.abs(D1[:, 0] * D2[:, 1] - D2[:, 0] * D1[:, 1]) < 1e-12, 1e-12, D1[:, 0] * D2[:, 1] - D2[:, 0] * D1[:, 1])
TT = (E1 * D2[:, 1:2] - E2 * D1[:, 1:2]) * r[:, None]
BB = (E2 * D1[:, 0:1] - E1 * D2[:, 0:1]) * r[:, None]
Tn = TT[T_]; Tn -= nor * (Tn * nor).sum(1, keepdims=True); Tn /= np.linalg.norm(Tn, axis=1, keepdims=True) + 1e-12
Bn = BB[T_]; Bn -= nor * (Bn * nor).sum(1, keepdims=True); Bn /= np.linalg.norm(Bn, axis=1, keepdims=True) + 1e-12

# sistema del viso: origine tra gli occhi, X verso la sinistra della persona, Z in alto, F in avanti
O = (occhio_s + occhio_d) / 2
X = (occhio_s - occhio_d); D = float(np.linalg.norm(X)); X /= D
Z = np.array([0, 0, 1.0]); Z -= X * (Z @ X); Z /= np.linalg.norm(Z)
F = np.cross(Z, X)
if F[1] > 0: F = -F          # MPFB: la persona guarda verso -Y
def loc(p):
    q = p - O
    return q @ X / D, q @ Z / D, q @ F       # x, z in unita' di distanza tra gli occhi; profondita' in metri
# bocca: centro delle labbra (gruppo "lips" del corpo base); punta del naso: il punto piu' avanti del viso al centro
gl = base.vertex_groups["lips"].index
labbra = [v.index for v in base.data.vertices if any(x.group == gl and x.weight > 0.5 for x in v.groups)]
_, bz, _ = loc(P1[labbra].mean(0)[None])
lx_, lz_, lf_ = loc(V[testa])
cand = (np.abs(lx_) < 0.08) & (lz_ < -0.2) & (lz_ > -1.6)
naso_z = float(lz_[cand][np.argmax(lf_[cand])])
log["viso"] = {"distanza_occhi_mm": round(D * 1000, 1), "bocca_z": round(float(bz[0]), 3), "naso_z": round(naso_z, 3)}

def dist_poli(L, pts):
    """distanza (in unita' D) di ogni punto L (n,2) da una polilinea pts (m,2) e posizione lungo la linea (0-1)"""
    best = np.full(len(L), 1e9); tpar = np.zeros(len(L))
    m = len(pts) - 1
    for i in range(m):
        a_, b_ = pts[i], pts[i + 1]; ab = b_ - a_
        s = np.clip(((L - a_) @ ab) / (ab @ ab), 0, 1)
        d = np.linalg.norm(L - (a_ + s[:, None] * ab), axis=1)
        u = d < best; best[u] = d[u]; tpar[u] = (i + s[u]) / m
    return best, tpar

def curva(pts, n=12):
    """spline semplice (Catmull-Rom) per linee morbide"""
    pts = np.array(pts, float)
    if len(pts) < 3: return pts
    out = []
    P_ = np.vstack([pts[0], pts, pts[-1]])
    for i in range(1, len(P_) - 2):
        p0, p1, p2, p3 = P_[i - 1], P_[i], P_[i + 1], P_[i + 2]
        for t in np.linspace(0, 1, n, endpoint=False):
            out.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t + (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3))
    out.append(pts[-1])
    return np.array(out)

# rughe: (punti in unita' D [x, z], profondita' mm, larghezza mm, scurimento 0-1, ondulazione, alone mm, scurimento alone)
# il solco stretto da' la linea (rilievo + colore); l'alone largo e' l'ombra morbida che si legge anche da lontano
RUGHE = []
if P["rughe"]:
    for k, (z0, prof) in enumerate(((0.38, 0.50), (0.50, 0.60), (0.62, 0.45))):
        # fronte: tre linee orizzontali appena arcuate, interrotte e non perfettamente simmetriche
        xs = np.linspace(-0.72 + 0.05 * k, 0.70 - 0.04 * k, 9)
        pts = [(x, z0 + 0.05 * (1 - (x / 0.8) ** 2) + 0.012 * math.sin(3.1 * x + k)) for x in xs]
        RUGHE.append((pts, prof, 1.2, 0.20, 0.55, 3.5, 0.04))
    for s in (1, -1):
        # tra le sopracciglia (due trattini verticali, appena)
        RUGHE.append(([(0.07 * s, 0.13), (0.085 * s, 0.21), (0.08 * s, 0.29)], 0.25, 0.8, 0.09, 0.2, 0, 0))
        # zampe di gallina: tre linee a ventaglio dall'angolo esterno dell'occhio
        for ang, lun in ((28, 0.22), (2, 0.26), (-24, 0.22)):
            r0 = math.radians(ang); x0, z0 = 0.80 * s, 0.02
            pts = [(x0, z0), (x0 + s * lun * 0.5 * math.cos(r0), z0 + lun * 0.5 * math.sin(r0) + 0.01),
                   (x0 + s * lun * math.cos(r0), z0 + lun * math.sin(r0))]
            RUGHE.append((pts, 0.30, 0.75, 0.17, 0.3, 2.5, 0.04))
        # solco sotto l'occhio (borsa) e occhiaia leggera
        RUGHE.append(([(0.30 * s, -0.30), (0.50 * s, -0.37), (0.72 * s, -0.31)], 0.35, 1.2, 0.14, 0.2, 5.0, 0.09))
        # solchi naso-bocca: dall'ala del naso verso l'angolo della bocca, verso l'esterno
        RUGHE.append(([(0.27 * s, naso_z + 0.06), (0.41 * s, (naso_z + bz[0]) / 2), (0.50 * s, bz[0] - 0.12)], 1.0, 2.0, 0.22, 0.15, 6.0, 0.09))
else:
    for s in (1, -1):
        RUGHE.append(([(0.32 * s, -0.31), (0.50 * s, -0.37), (0.68 * s, -0.31)], 0.08, 1.2, 0.06, 0.0, 5.0, 0.05))
        RUGHE.append(([(0.27 * s, naso_z + 0.05), (0.38 * s, (naso_z + bz[0]) / 2), (0.44 * s, bz[0] - 0.05)], 0.12, 1.8, 0.05, 0.0, 5.0, 0.035))
# piega della palpebra superiore (tutti e due): arco sopra l'occhio
for s in (1, -1):
    RUGHE.append(([(0.28 * s, 0.10), (0.50 * s, 0.15), (0.72 * s, 0.10)], 0.40 if P["rughe"] else 0.30, 0.9, 0.17 if P["rughe"] else 0.13, 0.0, 0, 0))

def altezza(p, colore=False):
    """profilo delle rughe: valori negativi = solco (metri); con colore=True anche lo scurimento (0-1)"""
    lx, lz, lf = loc(p)
    L = np.stack([lx, lz], 1)
    h = np.zeros(len(p)); scu = np.zeros(len(p))
    davanti = lf > -0.035
    for pts, prof, larg, sc_, ond, alone, sc_al in RUGHE:
        pts = curva(pts)
        d, t = dist_poli(L, pts)
        dm = d * D * 1000                                     # mm
        if not (dm < max(larg, alone) * 3).any(): continue
        ampiezza = np.sin(np.pi * np.clip(t, 0, 1)) ** 0.7 * (1 - ond + ond * (0.5 + 0.5 * np.sin(t * 17.0 + prof * 40)))
        g = np.exp(-(dm / larg) ** 2) * ampiezza * davanti
        h -= prof * 1e-3 * g
        if colore:
            scu = 1 - (1 - scu) * (1 - sc_ * g)
            if alone: scu = 1 - (1 - scu) * (1 - sc_al * np.exp(-(dm / alone) ** 2) * ampiezza * davanti)
    return h, scu

# tutta la testa (per sopracciglia e attaccatura dei capelli), poi solo i texel del viso (rughe)
pix_t, pos_t, nor_t = pix, pos, nor
lenT_t = np.linalg.norm(TT[T_], axis=1); lenB_t = np.linalg.norm(BB[T_], axis=1)   # metri per unita' UV
lx0, lz0, lf0 = loc(pos)
zv = (lf0 > -0.04) & (np.abs(lx0) < 1.35) & (lz0 < 1.45) & (lz0 > -2.2)
pix = (pix[0][zv], pix[1][zv]); pos, nor, Tn, Bn = pos[zv], nor[zv], Tn[zv], Bn[zv]
h0, scuro = altezza(pos, colore=True)
eps = 2e-4
dT = (altezza(pos + Tn * eps)[0] - altezza(pos - Tn * eps)[0]) / (2 * eps)
dB = (altezza(pos + Bn * eps)[0] - altezza(pos - Bn * eps)[0]) / (2 * eps)
nts = np.stack([-dT, -dB, np.ones_like(dT)], 1); nts /= np.linalg.norm(nts, axis=1, keepdims=True)

# contorno delle palpebre: la pelle che tocca il bulbo (entro 1,6 mm) e' un po' piu' scura, sopra piu' che sotto
bordo = np.zeros(len(pos))
for c, rr in zip(CENTRI, RAGGI):
    gap = np.linalg.norm(pos - c, axis=1) - rr
    sopra = ((pos - c) @ Z) > -0.25 * rr
    avanti = ((pos - c) @ F) > 0.2 * rr          # solo il bordo della palpebra, non l'interno dell'orbita
    bordo = np.maximum(bordo, np.exp(-(np.clip(gap, 0, None) / 0.0011) ** 2) * np.where(sopra, *P["bordo"]) * (gap < 0.004) * avanti)

# colore: pelle originale, scurita nei solchi e sul contorno delle palpebre
px = np.array(pelle.pixels[:], np.float32).reshape(S, S, 4)
col = px[pix][:, :3].astype(np.float64)
col = col * (1 - scuro[:, None] * np.array([0.55, 0.68, 0.70]))   # i solchi scuriscono verso il bruno-rosato, non il grigio
col = col * (1 - bordo[:, None] * np.array([0.70, 0.78, 0.80]))
lx, lz, lf = loc(pos)
viso = (lf > -0.03) & (np.abs(lx) < 1.25) & (lz > bz[0] - 0.9) & (lz < 1.4)
if P["lentiggini"]:
    # pelle non "di porcellana": macchie leggere (variazione lenta) e lentiggini su naso e guance (sole dei campi)
    dirs = rng.normal(size=(6, 3)); dirs /= np.linalg.norm(dirs, axis=1, keepdims=True)
    var = sum(np.sin(pos @ d_ * (90 + 40 * i) + rng.uniform(0, 6)) for i, d_ in enumerate(dirs)) / 6
    col *= (1 + 0.05 * var * viso)[:, None]
    zona_l = viso & (np.abs(lx) < 0.95) & (lz < -0.05) & (lz > naso_z - 0.25)
    scelti = rng.choice(np.nonzero(zona_l)[0], P["lentiggini"], replace=False)
    lent = np.zeros(len(pos))
    for i in scelti:
        rmm = rng.uniform(0.6, 1.1) * 1e-3
        d2 = np.linalg.norm(pos - pos[i], axis=1)
        lent = np.maximum(lent, np.exp(-(d2 / rmm) ** 2) * rng.uniform(0.09, 0.17))
    col = col * (1 - lent[:, None] * np.array([0.35, 0.6, 0.85]))
nuova = px.copy()
nuova[pix[0], pix[1], :3] = np.clip(col, 0, 1)

ril = np.zeros((S, S, 4), np.float32); ril[..., 0] = 0.5; ril[..., 1] = 0.5; ril[..., 2] = 1.0; ril[..., 3] = 1.0
ril[pix[0], pix[1], :3] = (nts * 0.5 + 0.5).astype(np.float32)

# ---------------------------------------------------------------------------------------------------------------
# 4b. peli dipinti (sopracciglia, attaccatura): tratti sottili in 3D sulla pelle, sommati in una "copertura" 0-1
def albero(pts):
    k = KDTree(len(pts))
    for i, p in enumerate(pts): k.insert(p, i)
    k.balance(); return k

def tangente(v, n):
    v = v - n * (v @ n); return v / (np.linalg.norm(v) + 1e-12)

def pennellate(P_, kd, peli, cov):
    """peli: (radice, direzione, lunghezza m, larghezza m, opacita'); il pelo e' piu' spesso e scuro alla radice"""
    for r0, dv, L, w, al in peli:
        ids = np.array([i for _, i, _ in kd.find_range(r0 + dv * L / 2, L / 2 + 3 * w)], int)
        if not len(ids): continue
        q = P_[ids] - r0
        s_ = np.clip(q @ dv / L, 0, 1)
        d = np.linalg.norm(q - np.outer(s_ * L, dv), axis=1)
        g = al * np.exp(-(d / (w * (1 - 0.45 * s_))) ** 2) * (1 - 0.35 * s_)
        cov[ids] = 1 - (1 - cov[ids]) * (1 - g)

lxt, lzt, lft = loc(pos_t)
col_t = nuova[pix_t[0], pix_t[1], :3].astype(np.float64)
alt_t = np.zeros(len(pos_t))           # rilievo dei peli (m)
cov_s = np.zeros(len(pos_t)); fondo_s = np.zeros(len(pos_t))

# sopracciglia: linea di mezzo presa dalle carte di MakeHuman (seguono i cursori del viso), poi le carte si tolgono
PS = P["sopracciglia"]
carte = [o for o in bpy.data.objects if o.type == "MESH" and o.parent == rig and "eyebrow" in o.name]
cb = co_di(carte[0]); bx_, bz_, _ = loc(cb)
for lato in (1, -1):
    sel = bx_ * lato > 0.02
    xs, zs = np.abs(bx_[sel]), bz_[sel]
    bins = np.linspace(xs.min(), xs.max(), 9)
    linea = []
    for a_, b_ in zip(bins[:-1], bins[1:]):
        m = (xs >= a_) & (xs <= b_)
        if m.any(): linea.append((lato * xs[m].mean(), zs[m].mean()))
    linea = curva(linea, 6)
    L2 = np.stack([lxt, lzt], 1)
    vic = (lft > -0.04) & (lxt * lato > 0) & (np.abs(lzt - np.mean(linea[:, 1])) < 0.45)
    iv = np.nonzero(vic)[0]
    d, t = dist_poli(L2[iv], linea)
    dmm = d * D * 1000
    semi = PS["testa"] * (1 - t) + PS["coda"] * t
    fine = np.clip(t / 0.10, 0, 1) * np.clip((1 - t) / 0.12, 0, 1)
    dens = np.exp(-(dmm / semi) ** 4) * fine
    fondo_s[iv] = np.maximum(fondo_s[iv], np.exp(-(dmm / (semi * 1.15)) ** 2) * fine)
    # radici scelte in proporzione alla densita'
    pr = dens / dens.sum()
    radici = rng.choice(len(iv), PS["peli"], replace=False, p=pr)
    kd_s = albero(pos_t[iv])
    peli = []
    for k in radici:
        j = iv[k]; tt = t[k]
        # direzione lungo il sopracciglio (verso l'esterno) in quel punto
        i0 = min(int(tt * (len(linea) - 1)), len(linea) - 2)
        tg = linea[i0 + 1] - linea[i0]; tg /= np.linalg.norm(tg)
        su = np.array([-tg[1], tg[0]]) if lato > 0 else np.array([tg[1], -tg[0]])
        if su[1] < 0: su = -su
        zc = np.interp(abs(lxt[j]), np.abs(linea[:, 0]), linea[:, 1])
        sopra = lzt[j] > zc
        # testa: peli quasi in piedi; corpo e coda: coricati verso l'esterno; sopra un po' in giu', sotto un po' in su
        th = np.radians(68 - 56 * min(1, tt / 0.35) + (-9 if sopra else 7) + rng.normal(0, 8))
        v2 = np.cos(th) * tg + np.sin(th) * su
        v3 = tangente(v2[0] * X + v2[1] * Z, nor_t[j])
        L = (rng.uniform(4.5, 7.0) * (1 - tt) + rng.uniform(3.5, 5.5) * tt) * 1e-3
        peli.append((pos_t[j], v3, L, PS["pelo"] * 1e-3 * rng.uniform(0.8, 1.2), rng.uniform(0.3, 0.55)))
    cs = np.zeros(len(iv)); pennellate(pos_t[iv], kd_s, peli, cs)
    cov_s[iv] = np.maximum(cov_s[iv], cs)
tinta_s = np.array(PS["tinta"])
col_t = col_t * (1 - 0.5 * fondo_s[:, None]) + (0.45 * col_t + 0.55 * tinta_s) * 0.5 * fondo_s[:, None]   # velatura sotto i peli
col_t = col_t * (1 - 0.88 * cov_s[:, None]) + tinta_s * 0.88 * cov_s[:, None]
alt_t += 0.05e-3 * cov_s
for o in carte: bpy.data.objects.remove(o, do_unlink=True)
log["sopracciglia"] = {"peli_per_lato": PS["peli"], "carte_tolte": len(carte)}

# attaccatura dei capelli: la pelle coperta dai capelli (raggio lungo la normale) diventa scura come la radice; sotto il
# bordo, peli corti che salgono verso i capelli e un'ombra leggera
PA = P["attaccatura"]
cap = next((o for o in bpy.data.objects if o.type == "MESH" and o.parent == rig and "short02" in o.name), None)
if PA and cap:
    from mathutils.bvhtree import BVHTree
    from mathutils.geometry import barycentric_transform
    cme = cap.data; cme.calc_loop_triangles()
    cv = co_di(cap)
    ctri = [tuple(t.vertices) for t in cme.loop_triangles]; cloop = [tuple(t.loops) for t in cme.loop_triangles]
    uvc = cme.uv_layers.active.data
    bvh = BVHTree.FromPolygons([Vector(v) for v in cv], ctri)
    imgc = next(n.image for n in cap.material_slots[0].material.node_tree.nodes if n.type == "TEX_IMAGE" and n.image)
    wc, hc = imgc.size
    alfa_c = np.array(imgc.pixels[:], np.float32).reshape(hc, wc, 4)[..., 3]
    def alfa_in(p_, fi):
        a_, b_, c_ = ctri[fi]; la, lb, lc = cloop[fi]
        u_ = barycentric_transform(p_, Vector(cv[a_]), Vector(cv[b_]), Vector(cv[c_]),
                                   uvc[la].uv.to_3d(), uvc[lb].uv.to_3d(), uvc[lc].uv.to_3d())
        return alfa_c[int(u_[1] % 1 * (hc - 1)), int(u_[0] % 1 * (wc - 1))]
    # pelle coperta da capelli VISIBILI: lungo la normale, la prima carta dei capelli con alfa > 0,5 (fino a 3 carte)
    zona = np.nonzero(lzt > -1.6)[0]
    coperto = np.zeros(len(pos_t), bool)
    for j in zona:
        o_ = Vector(pos_t[j] + nor_t[j] * 5e-4); dv_ = Vector(nor_t[j])
        for _ in range(3):
            hit = bvh.ray_cast(o_, dv_, 0.03)
            if hit[0] is None: break
            if alfa_in(hit[0], hit[2]) > 0.5: coperto[j] = True; break
            o_ = hit[0] + dv_ * 1e-4
    # linea dell'attaccatura: attorno alla testa (angolo dal davanti), la quota piu' bassa dove i capelli sono fitti,
    # lisciata e con una lieve irregolarita' naturale (niente seghettature)
    Ct = O - F * 0.085
    q = pos_t - Ct
    phi = np.arctan2(q @ X, q @ F)
    zmm = (pos_t - O) @ Z * 1000
    NB = 90
    bi = np.clip(((phi + np.pi) / (2 * np.pi) * NB).astype(int), 0, NB - 1)
    linea_z = np.full(NB, np.nan)
    for b in range(NB):
        m = (bi == b) & (lzt > -1.6)
        if m.sum() < 50: continue
        zz, cc = zmm[m], coperto[m]
        fette = np.arange(np.floor(zz.min()), np.ceil(zz.max()) + 1, 1.0)
        fr = np.array([cc[(zz >= f) & (zz < f + 1)].mean() if ((zz >= f) & (zz < f + 1)).any() else 0 for f in fette])
        ok = np.nonzero(np.convolve(fr > 0.55, np.ones(4), "same") >= 4)[0]
        if len(ok): linea_z[b] = fette[ok[0]]
    valid = ~np.isnan(linea_z)
    xb = np.arange(NB)
    linea_z = np.interp(xb, xb[valid], linea_z[valid], period=NB)
    linea_z = np.convolve(np.concatenate([linea_z[-3:], linea_z, linea_z[:3]]), np.ones(7) / 7, "valid")
    ang = (xb + 0.5) / NB * 2 * np.pi
    linea_z += 1.2 * np.sin(ang * 7 + 1.3) + 0.7 * np.sin(ang * 13 + 0.4)
    dz = zmm - np.interp((phi + np.pi) / (2 * np.pi) * NB - 0.5, xb, linea_z, period=NB)   # mm sopra la linea
    davanti = np.abs(phi) < np.radians(115)
    cuoio = np.where(davanti, np.clip((dz + 1.0) / 4.0, 0, 1), coperto.astype(float))   # pelle sotto i capelli
    tinta_a = np.array(PA["tinta"])
    col_t = col_t * (1 - 0.72 * cuoio[:, None]) + (0.35 * col_t + 0.65 * tinta_a) * 0.72 * cuoio[:, None]
    # sotto la linea: ombra leggera e peli corti che salgono verso i capelli
    banda = np.nonzero(davanti & (dz > -9) & (dz < 2.5) & (lzt > -1.6))[0]
    sotto = np.clip(-dz[banda], 0, None)
    col_t[banda] *= 1 - 0.22 * np.exp(-sotto / 2.5)[:, None] * np.array([0.80, 0.90, 0.95])   # ombra calda, non grigia
    pr = np.exp(-sotto / 2.8); pr /= pr.sum()
    radici = rng.choice(len(banda), min(PA["peli"], len(banda)), replace=False, p=pr)
    kd_a = albero(pos_t[banda])
    peli = []
    for k in radici:
        j = banda[k]
        v3 = tangente(Z * 0.75 - F * 0.45 + rng.normal(0, 0.2, 3), nor_t[j])
        peli.append((pos_t[j], v3, rng.uniform(2.5, 5.0) * 1e-3, rng.uniform(0.22, 0.30) * 1e-3, rng.uniform(0.35, 0.6)))
    ca = np.zeros(len(banda)); pennellate(pos_t[banda], kd_a, peli, ca)
    cov_a = np.zeros(len(pos_t)); cov_a[banda] = ca
    col_t = col_t * (1 - 0.8 * cov_a[:, None]) + tinta_a * 0.8 * cov_a[:, None]
    alt_t += 0.04e-3 * cov_a
    log["attaccatura"] = {"texel_coperti": int(coperto.sum()), "peli": len(peli),
                          "linea_fronte_mm": [round(float(v), 1) for v in linea_z[NB // 2 - 4: NB // 2 + 5]]}

# cuffia: la pelle sotto la stoffa e' in ombra (non deve trasparire chiara dai bordi) e appena sotto il bordo c'e'
# un'ombra morbida di contatto
cuf = next((o for o in bpy.data.objects if o.type == "MESH" and o.parent == rig and "cuffia" in o.name), None)
if cuf:
    from mathutils.bvhtree import BVHTree
    bvc = BVHTree.FromPolygons([Vector(v) for v in co_di(cuf)], [tuple(p.vertices) for p in cuf.data.polygons])
    zona = np.nonzero(lzt > -2.5)[0]
    sotto_c = np.zeros(len(pos_t), bool)
    for j in zona:
        if bvc.ray_cast(Vector(pos_t[j] + nor_t[j] * 5e-4), Vector(nor_t[j]), 0.04)[0] is not None: sotto_c[j] = True
    col_t[sotto_c] *= np.array([0.50, 0.46, 0.44])
    kd_c = albero(pos_t[np.nonzero(sotto_c)[0][::3]])
    fuori = zona[~sotto_c[zona]]
    dd = np.array([kd_c.find(pos_t[j])[2] for j in fuori])
    vic = dd < 0.008
    col_t[fuori[vic]] *= 1 - 0.30 * np.exp(-dd[vic] / 0.0022)[:, None] * np.array([0.85, 0.92, 0.95])
    log["ombra_cuffia"] = {"texel_sotto": int(sotto_c.sum()), "texel_bordo": int(vic.sum())}

nuova[pix_t[0], pix_t[1], :3] = np.clip(col_t, 0, 1)
# rilievo dei peli: pendenza dell'altezza in pixel, convertita in metri con la scala della texture, sommata al rilievo
Him = np.zeros((S, S)); Him[pix_t] = alt_t
gy, gx = np.gradient(Him)
dhdT = gx[pix_t] / (lenT_t / S); dhdB = gy[pix_t] / (lenB_t / S)
n_old = ril[pix_t[0], pix_t[1], :3].astype(np.float64) * 2 - 1
n_new = n_old + np.stack([-dhdT, -dhdB, np.zeros_like(dhdT)], 1)
n_new /= np.linalg.norm(n_new, axis=1, keepdims=True)
ril[pix_t[0], pix_t[1], :3] = (n_new * 0.5 + 0.5).astype(np.float32)

def salva(nome_img, dati, noncolor):
    img = bpy.data.images.get(nome_img) or bpy.data.images.new(nome_img, S, S, alpha=True)
    if noncolor: img.colorspace_settings.name = "Non-Color"
    img.pixels.foreach_set(dati.ravel())
    f = os.path.join(TEXDIR, nome_img + ".png")
    img.filepath_raw = f; img.file_format = "PNG"; img.save()
    img.filepath = bpy.path.relpath(f); img.reload()
    if noncolor: img.colorspace_settings.name = "Non-Color"
    return img
img_c = salva(NOME + "_pelle_volto", nuova, False)
img_r = salva(NOME + "_pelle_volto_rilievo", ril, True)
for n in nt.nodes:
    if n.type == "TEX_IMAGE" and n.image == pelle: n.image = img_c
nr = nt.nodes.new("ShaderNodeTexImage"); nr.image = img_r; nr.name = "RilievoVolto"; nr.location = (-600, -400)
nm = nt.nodes.new("ShaderNodeNormalMap"); nm.location = (-300, -400); nm.inputs["Strength"].default_value = 1.0
nt.links.new(nr.outputs["Color"], nm.inputs["Color"]); nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
log["texel_testa"] = int(len(pos))

# 5. viso da non semplificare troppo all'esportazione: gruppo "volto" (davanti, dalla fronte al mento)
lxv, lzv, lfv = loc(V)
g = corpo.vertex_groups.get("volto") or corpo.vertex_groups.new(name="volto")
sel = np.nonzero(testa & (lfv > -0.045) & (np.abs(lxv) < 1.3) & (lzv > bz[0] - 1.0) & (lzv < 1.3))[0]
g.add(sel.tolist(), 1.0, "REPLACE")
log["volto_vertici"] = int(len(sel))
in_volto = np.zeros(len(V), bool); in_volto[sel] = True
log["volto_triangoli"] = int(in_volto[tv].all(1).sum())

# 6. cuffia: orlo ripiegato su tutti i bordi liberi (2,5 mm di spessore e 7 mm di risvolto all'interno), cosi' il bordo
#    non sembra una pellicola; i vertici dell'orlo vanno nel gruppo "proteggi" (l'esportazione non li semplifica)
import bmesh
for o in [x for x in bpy.data.objects if x.type == "MESH" and x.parent == rig and "cuffia" in x.name]:
    bm = bmesh.new(); bm.from_mesh(o.data); bm.normal_update()
    cen = Vector(np.mean([v.co[:] for v in bm.verts], 0))
    verso = 1 if np.mean([v.normal.dot(v.co - cen) for v in bm.verts]) > 0 else -1   # normali verso l'esterno?
    bordo = [e for e in bm.edges if e.is_boundary]
    vb = {v for e in bordo for v in e.verts}
    nrm = {v: v.normal * verso for v in vb}
    dentro = {}
    for v in vb:
        c = Vector(np.mean([f.calc_center_median()[:] for f in v.link_faces], 0)) - v.co
        c -= nrm[v] * c.dot(nrm[v]); dentro[v] = c.normalized()
    def estrudi(edges):
        r_ = bmesh.ops.extrude_edge_only(bm, edges=edges)
        nuovi = [g for g in r_["geom"] if isinstance(g, bmesh.types.BMVert)]
        bordo_n = [g for g in r_["geom"] if isinstance(g, bmesh.types.BMEdge) and all(v in nuovi for v in g.verts)]
        orig = {}
        for nv in nuovi:
            for e in nv.link_edges:
                ov = e.other_vert(nv)
                if ov not in nuovi: orig[nv] = ov
        return nuovi, bordo_n, orig
    n1, b1, o1 = estrudi(bordo)
    for nv in n1: nv.co = o1[nv].co - nrm[o1[nv]] * 0.0025
    n2, b2, o2 = estrudi(b1)
    for nv in n2:
        base_v = o1[o2[nv]]
        nv.co = o2[nv].co + dentro[base_v] * 0.007
    idx_bordo = [v.index for v in vb]
    bm.to_mesh(o.data); bm.free(); o.data.update()
    gp = o.vertex_groups.get("proteggi") or o.vertex_groups.new(name="proteggi")
    nb = len(o.data.vertices)
    gp.add(list(range(nb - len(n1) - len(n2), nb)), 1.0, "REPLACE")
    gp.add(idx_bordo, 1.0, "REPLACE")
    pesati = sum(1 for v in o.data.vertices[nb - len(n2):] if len(v.groups) > 1)
    log["orlo_cuffia"] = {"bordi": len(bordo), "vertici_nuovi": len(n1) + len(n2), "con_pesi_ossa": pesati,
                          "triangoli": sum(len(p.vertices) - 2 for p in o.data.polygons)}

# fine: il file nuovo (la persona di partenza non si tocca)
bpy.ops.wm.save_as_mainfile(filepath=OUT)
print("VOLTI", json.dumps(log, indent=1))
print("FATTO", NOME)
