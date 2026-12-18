# Strati dei vestiti (aggiunta alla voce 1 del "passaggio di realismo"): capi e accessori sopra i vestiti, fatti
# per script (geometria e texture generate qui: CC0). Non tocca il borgo ne' il generatore.
# Due fasi, prima e dopo la simulazione della stoffa (mpfb_realismo_vestiti.py):
# Le operazioni di ogni fase, nell'ordine, sono nella riga della persona (persone/folla.json, voce "strati"):
#   prima (dal .blend della persona): correzioni e capi che si simulano
#     - estendi_maschere: corpo nascosto anche dove spuntava dai vestiti (macchie chiare sulla schiena della tunica)
#     - togli_cintura_tunica: via la vecchia cintura di stoffa della tunica (la sostituisce quella di cuoio, dopo)
#     - abbassa_scollo, corpetto_teso, scopri_corpo (gamurra): scollo tondo piu' basso, corpetto di lana tesa
#     - liscia_scollo: scollo della veste lisciato (era a dentini)
#     - cuffia_morbida: via la treccia, capelli raccolti sotto la cuffia, che scende sulla nuca, si gonfia sulla
#       crocchia e si arriccia
#     - fazzoletto: fazzoletto di lino incrociato sul petto (con la gamurra: stretto e infilato nello scollo)
#   dopo (dal .blend uscito dal realismo): accessori rigidi, adattati alla forma finale dei vestiti
#     - cintura_cuoio: cintura di cuoio con fibbia e puntale, borsa con patta, coltello nel fodero
#     - gambali: gambali fasciati con lacci incrociati; braghe e stivali nascosti sotto (spuntavano: segnetti scuri)
#     - fazzoletto_dopo: fazzoletto appoggiato a veste e grembiule simulati, veste nascosta sotto
#     - pelle_scollo (gamurra): pelle nascosta sotto il corpetto vicino allo scollo
#     - cintura_stoffa: cintura di lana (robbia spenta) annodata con le code sopra le punte del fazzoletto,
#       borsellino; con la gamurra anche l'allacciatura davanti
#     - risvolti: risvolti delle maniche
# Misure: le quote prese dal corpo (scollo, crocchia, stazioni del fazzoletto, fasce dello scollo...) sono tarate sul
# corpo alto "statura_rif" e si scalano sulla statura (KS, 1 per il corpo di riferimento); gli oggetti (cinture,
# borse, coltello, occhielli) e gli spessori restano della loro misura.
# Ogni oggetto nuovo: legato allo scheletro (pesi presi dal corpo o dal capo sotto), una texture di colore e una di
# rilievo (normal map), proprieta' "fisso" (l'esportazione non lo riduce e non lo conta nel tetto dei triangoli).
# Uso: blender -b <in.blend> --python-exit-code 1 --python mpfb_strati.py -- <prima|dopo> <out.blend> [px=1024]
import bpy, bmesh, sys, os, math, json, time
import numpy as np
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree

a = sys.argv[sys.argv.index("--") + 1:]
FASE, OUT_BLEND = a[0], os.path.abspath(a[1])
PX = int(a[2]) if len(a) > 2 else 1024
assert FASE in ("prima", "dopo")
TILE = 0.22          # metri di stoffa per una ripetizione della texture a piastrelle (come la sartoria)

t0 = time.time()
def log(*x): print("STRATI %5.0fs" % (time.time() - t0), *x, flush=True)

sc = bpy.context.scene; vl = bpy.context.view_layer
rig = next(o for o in sc.objects if o.type == "ARMATURE" and o.name.endswith("_rig") and o.name != "UAL_rig")
nome = rig.name[:-4]
corpo = bpy.data.objects[nome + "_corpo"]          # corpo visibile (proxy), con i pesi delle ossa
sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import folla
STRATI = folla.riga(nome)["strati"]
# gamurra trecentesca: corpetto di lana tesa sul busto (un'unica forma piena), allacciatura incrociata davanti,
# scollo tondo piu' basso, gonna svasata come la veste; fazzoletto stretto sulle spalle e infilato nello scollo
GAMURRA = bool(STRATI.get("gamurra", False))
KS = folla.scala(folla.statura(corpo), STRATI["statura_rif"])   # scala delle quote prese dal corpo
SCOLLO_DAVANTI = 0.085 * KS   # m: quanto scende lo scollo davanti, al centro, sotto l'attacco del collo (osso neck_01)
CORPETTO_STACCO = 0.006  # m: distanza minima del corpetto dal corpo (e dall'inviluppo teso)
CORPETTO_LISCIA = 6      # giri di lisciatura del corpetto teso (arrotonda gli spigoli dell'inviluppo)
CORPETTO_CEDE = 0.003    # m: quanto la lisciatura puo' rientrare dentro l'inviluppo teso (0 = ponte piatto)
BRACCIO_SFUMA = 0.15     # peso sulle ossa del braccio a cui il corpetto (e il busto fermo) arrivano a zero
DIR_TEX = os.path.join(os.path.dirname(OUT_BLEND), "textures", "strati")
os.makedirs(DIR_TEX, exist_ok=True)
bpy.ops.wm.save_as_mainfile(filepath=OUT_BLEND)    # da qui i percorsi relativi sono rispetto al nuovo file
sc.frame_set(0)

def capo(chiave):
    return next((o for o in sc.objects if o.type == "MESH" and o.name.startswith(nome + ".") and chiave in o.name), None)
for o in [corpo] + [x for x in sc.objects if x.type == "MESH" and x.name.startswith(nome + ".")]:
    # tutto si calcola nelle coordinate dell'oggetto (= mondo): la persona sta nell'origine
    assert all(abs(o.matrix_world[i][j] - (1.0 if i == j else 0.0)) < 1e-5 for i in range(4) for j in range(4)), o.name
OSSA = {b.name for b in rig.data.bones if b.use_deform}
def osso(n, coda=False): b = rig.data.bones[n]; return (rig.matrix_world @ (b.tail_local if coda else b.head_local))

# ---------------------------------------------------------------- utilita' di mesh
def coords(o):
    v = np.empty(len(o.data.vertices) * 3); o.data.vertices.foreach_get("co", v); return v.reshape(-1, 3)
def normali(o):
    v = np.empty(len(o.data.vertices) * 3); o.data.vertices.foreach_get("normal", v); return v.reshape(-1, 3)
def bvh_di(*ogg):
    V, F = [], []
    for o in ogg:
        off = len(V); V += [Vector(x) for x in coords(o)]; F += [tuple(off + i for i in p.vertices) for p in o.data.polygons]
    return BVHTree.FromPolygons(V, F)
def vicini(me):
    adj = [[] for _ in range(len(me.vertices))]
    for e in me.edges:
        i, j = e.vertices; adj[i].append(j); adj[j].append(i)
    return adj
def pesi_di(o):
    nomi = {g.index: g.name for g in o.vertex_groups if g.name in OSSA}
    return [{nomi[g.group]: g.weight for g in v.groups if g.group in nomi and g.weight > 0} for v in o.data.vertices]
def tri(o): return sum(len(p.vertices) - 2 for p in o.data.polygons)

class Pesi:
    """pesi delle ossa in un punto qualunque: media (inverso della distanza) dei vertici piu' vicini delle sorgenti"""
    def __init__(self, *sorgenti):
        self.p = np.concatenate([coords(o) for o in sorgenti]); self.w = sum((pesi_di(o) for o in sorgenti), [])
        self.kd = KDTree(len(self.p))
        for i, x in enumerate(self.p): self.kd.insert(x, i)
        self.kd.balance()
    def __call__(self, p, k=6):
        acc = {}
        for _, i, d in self.kd.find_n(Vector(p), k):
            f = 1.0 / (d + 0.004)
            for b, x in self.w[i].items(): acc[b] = acc.get(b, 0.0) + f * x
        top = sorted(acc.items(), key=lambda t: -t[1])[:4]; s = sum(x for _, x in top) or 1.0
        return {b: x / s for b, x in top}

def raggio(bvh, c, d, lim):
    """distanza dello strato piu' esterno dal punto c (dentro il corpo) lungo d, entro lim (ultimo urto)"""
    o = c.copy(); r = None
    while True:
        rem = lim - (o - c).length
        if rem <= 1e-4: break
        hit = bvh.ray_cast(o, d, rem)
        if hit[0] is None: break
        r = (hit[0] - c).length; o = hit[0] + d * 1e-4
    return r

def sporgenza(bvh, c0, n, t, xs, zs, lim=0.35):
    """quanto sporgono i vestiti lungo n (orizzontale) dall'asse c0, nella zona larga xs (lungo t) e alta zs"""
    best = 0.0
    for x in xs:
        for z in zs:
            r = raggio(bvh, Vector((c0.x, c0.y, z)) + t * x, n, lim)
            if r: best = max(best, r)
    return best

# ---------------------------------------------------------------- costruzione dei pezzi (bmesh con UV per angolo)
class Pezzo:
    def __init__(self):
        self.bm = bmesh.new(); self.uv = self.bm.loops.layers.uv.new("UVMap"); self.pesi = []
    def vert(self, p, W):
        v = self.bm.verts.new(Vector(p)); self.pesi.append(W(p) if callable(W) else W); return v
    def griglia(self, P, W, rett, chiuso=False, vs=None, us=None, spigoli_righe=False, spigoli_colonne=False, liscio=True):
        """P: righe di punti (tutte lunghe N); facce fra righe consecutive; chiuso: l'ultima colonna si lega alla prima"""
        R, N = len(P), len(P[0]); nu = N if chiuso else N - 1
        V = [[self.vert(p, W) for p in riga] for riga in P]
        vs = vs or [r / (R - 1) for r in range(R)]; us = us or [j / nu for j in range(nu + 1)]
        u0, v0, u1, v1 = rett
        for r in range(R - 1):
            for j in range(nu):
                j2 = (j + 1) % N
                q = [V[r][j], V[r][j2], V[r + 1][j2], V[r + 1][j]]
                uv = [(us[j], vs[r]), (us[j + 1], vs[r]), (us[j + 1], vs[r + 1]), (us[j], vs[r + 1])]
                f = self.bm.faces.new(q); f.smooth = liscio
                for l, (u, v) in zip(f.loops, uv): l[self.uv].uv = (u0 + (u1 - u0) * u, v0 + (v1 - v0) * v)
        if spigoli_righe:
            for riga in V:
                for j in range(nu): self.bm.edges.get((riga[j], riga[(j + 1) % N])).smooth = False
        if spigoli_colonne:
            for r in range(R - 1):
                for j in range(N): self.bm.edges.get((V[r][j], V[r + 1][j])).smooth = False
        return V
    def ventaglio(self, anello, centro, W, rett, v=0.5):
        """chiude un anello con un vertice al centro"""
        c = self.vert(centro, W); N = len(anello); u0, v0, u1, v1 = rett
        for j in range(N):
            f = self.bm.faces.new((anello[j], anello[(j + 1) % N], c)); f.smooth = True
            for l, (u, vv) in zip(f.loops, ((j / N, v), ((j + 1) / N, v), ((j + 0.5) / N, v))):
                l[self.uv].uv = (u0 + (u1 - u0) * u, v0 + (v1 - v0) * vv)
        return c
    def tubo(self, path, raggi, W, rett, lati=8, ref=None, chiudi=(True, True)):
        """sezione ellittica (ra lungo il riferimento, rb di traverso) lungo un percorso, trasporto parallelo"""
        T = [(path[min(k + 1, len(path) - 1)] - path[max(k - 1, 0)]).normalized() for k in range(len(path))]
        Nk = (ref or Vector((0, 0, 1))).copy()
        if abs(Nk.dot(T[0])) > 0.95: Nk = Vector((1, 0, 0))
        righe = []
        for k, p in enumerate(path):
            Nk = (Nk - T[k] * Nk.dot(T[k])).normalized(); Bk = T[k].cross(Nk)
            ra, rb = raggi[k] if isinstance(raggi[k], tuple) else (raggi[k], raggi[k])
            righe.append([p + Nk * (ra * math.cos(2 * math.pi * j / lati)) + Bk * (rb * math.sin(2 * math.pi * j / lati)) for j in range(lati)])
        V = self.griglia(righe, W, rett, chiuso=True)
        if chiudi[0]: self.ventaglio(V[0], path[0], W, rett, 0.0)
        if chiudi[1]: self.ventaglio(V[-1], path[-1], W, rett, 1.0)
        return V
    def ellissoide(self, c, e1, e2, e3, r1, r2, r3, W, rett, lati=10, anelli=7):
        path = [c + e3 * (r3 * math.cos(math.pi * (1 - k / anelli))) for k in range(anelli + 1)]
        s = [max(0.12, math.sin(math.pi * k / anelli)) for k in range(anelli + 1)]
        path[0] = c - e3 * (r3 * 0.995); path[-1] = c + e3 * (r3 * 0.995)
        return self.tubo(path, [(r1 * x, r2 * x) for x in s], W, rett, lati, ref=e1)

def crea_oggetto(chiave, pz, mat):
    me = bpy.data.meshes.new(f"{nome}.{chiave}")
    bmesh.ops.recalc_face_normals(pz.bm, faces=pz.bm.faces[:])
    pz.bm.to_mesh(me); pz.bm.free()
    o = bpy.data.objects.new(f"{nome}.{chiave}", me)
    corpo.users_collection[0].objects.link(o)
    o.parent = rig; o.matrix_parent_inverse = rig.matrix_world.inverted(); o.matrix_world = Matrix.Identity(4)
    gruppi = {}
    for i, w in enumerate(pz.pesi):
        for b, x in w.items():
            g = gruppi.get(b) or o.vertex_groups.new(name=b); gruppi[b] = g; g.add([i], float(x), "REPLACE")
    m = o.modifiers.new("Armature", "ARMATURE"); m.object = rig
    me.materials.append(mat); o["fisso"] = 1
    log("  oggetto %s: %d vertici, %d triangoli" % (o.name, len(me.vertices), tri(o)))
    return o

# ---------------------------------------------------------------- texture generate (valori sRGB, come le PNG)
def rumore(h, w, cella, seme):
    cella = max(2, int(cella))
    r = np.random.default_rng(seme).random((h // cella + 2, w // cella + 2)).astype(np.float32)
    y = np.arange(h) / cella; x = np.arange(w) / cella
    y0 = y.astype(int); x0 = x.astype(int); fy = (y - y0)[:, None]; fx = (x - x0)[None, :]
    fy = fy * fy * (3 - 2 * fy); fx = fx * fx * (3 - 2 * fx)
    a_ = r[y0][:, x0]; b_ = r[y0][:, x0 + 1]; c_ = r[y0 + 1][:, x0]; d_ = r[y0 + 1][:, x0 + 1]
    return (a_ * (1 - fx) + b_ * fx) * (1 - fy) + (c_ * (1 - fx) + d_ * fx) * fy
def frattale(h, w, seme, celle):
    t = sum(rumore(h, w, c, seme + i) * (0.5 ** i) for i, c in enumerate(celle))
    return t / sum(0.5 ** i for i in range(len(celle)))
def C3(c): return np.array(c, np.float32)[None, None, :]

def immagine(nome_i, rgb, dati=False):
    h, w = rgb.shape[:2]
    px = np.concatenate([np.clip(rgb, 0, 1), np.ones((h, w, 1), np.float32)], 2).astype(np.float32)
    img = bpy.data.images.new(nome_i, w, h, alpha=False)
    if dati: img.colorspace_settings.name = "Non-Color"
    img.pixels.foreach_set(px.ravel())
    f = os.path.join(DIR_TEX, nome_i + ".png"); img.filepath_raw = f; img.file_format = "PNG"; img.save()
    bpy.data.images.remove(img)
    nuovo = bpy.data.images.load(f); nuovo.filepath = bpy.path.relpath(f)
    if dati: nuovo.colorspace_settings.name = "Non-Color"
    return nuovo

def normale(alt, forza=1.0):
    dx = (np.roll(alt, -1, 1) - np.roll(alt, 1, 1)) / 2; dy = (np.roll(alt, -1, 0) - np.roll(alt, 1, 0)) / 2
    n = np.dstack([-dx * forza, -dy * forza, np.ones_like(alt)])
    return n / np.linalg.norm(n, axis=2, keepdims=True) * 0.5 + 0.5

def materiale(chiave, img_col, img_ril):
    m = bpy.data.materials.new(f"{nome}.{chiave}"); m.use_nodes = True; nt = m.node_tree
    bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    tc = nt.nodes.new("ShaderNodeTexImage"); tc.image = img_col
    nt.links.new(tc.outputs["Color"], bsdf.inputs["Base Color"])
    if img_ril:
        tr = nt.nodes.new("ShaderNodeTexImage"); tr.image = img_ril; tr.label = "Rilievo"; tr.interpolation = "Linear"
        nm = nt.nodes.new("ShaderNodeNormalMap"); nm.space = "TANGENT"
        nt.links.new(tr.outputs["Color"], nm.inputs["Color"]); nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
    bsdf.inputs["Roughness"].default_value = 0.85; bsdf.inputs["Metallic"].default_value = 0.0
    m["realismo"] = 1; m.use_backface_culling = False
    return m

class Atlante:
    """una texture per oggetto, divisa in zone (una per pezzo); ogni zona ha la sua funzione colore/altezza"""
    def __init__(self, S):
        self.S = S; self.col = np.full((S, S, 3), 0.5, np.float32); self.alt = np.zeros((S, S), np.float32); self.rett = {}
    def zona(self, nome_z, rett, fn):
        u0, v0, u1, v1 = rett; S = self.S
        x0, x1, y0, y1 = int(round(u0 * S)), int(round(u1 * S)), int(round(v0 * S)), int(round(v1 * S))
        h, w = y1 - y0, x1 - x0
        V, U = np.mgrid[0:h, 0:w].astype(np.float32); U = (U + 0.5) / w; V = (V + 0.5) / h
        col, alt = fn(U, V, h, w)
        self.col[y0:y1, x0:x1] = col; self.alt[y0:y1, x0:x1] = alt
        m = 3.0 / S   # le UV stanno 3 pixel dentro la zona (niente colori della zona accanto)
        self.rett[nome_z] = (u0 + m, v0 + m, u1 - m, v1 - m)
    def materiale(self, chiave):
        return materiale(chiave, immagine(f"{nome}_{chiave}_colore", self.col), immagine(f"{nome}_{chiave}_rilievo", normale(self.alt), True))

# colori e altezze (altezza in "pixel": pendenza 1 = 45 gradi)
def f_cuoio(base, lun_u, lun_v, seme, bordo="v", cuciture=True, scuro=0.80):
    def fn(U, V, h, w):
        g = rumore(h, w, 2, seme) * 0.7 + rumore(h, w, 5, seme + 1) * 0.5
        m = frattale(h, w, seme + 2, (max(4, w // 5), max(3, w // 20)))
        m2 = rumore(h, w, max(3, w // 12), seme + 3)
        if bordo == "v": e = np.minimum(V, 1 - V) * lun_v; x = U * lun_u
        elif bordo == "u": e = np.minimum(U, 1 - U) * lun_u; x = V * lun_v
        else: e = np.full_like(U, 1.0); x = U * lun_u
        bev = np.clip(e / 0.0025, 0, 1)
        alt = g * 0.9 + bev * 1.5
        col = C3(base) * (0.80 + 0.32 * m)[..., None] * (scuro + (1 - scuro) * bev)[..., None] * (0.94 + 0.06 * g)[..., None]
        col = col + 0.07 * np.clip((m2 - 0.7) * 4, 0, 1)[..., None]                       # graffi chiari
        if cuciture and bordo:
            st = (np.abs(e - 0.0045) < 0.0007) & ((x / 0.006) % 1 < 0.55)
            alt = alt - 1.2 * st; col = col * (1 - 0.4 * st)[..., None]
        return col, alt
    return fn
def f_ferro(seme):
    def fn(U, V, h, w):
        n = frattale(h, w, seme, (max(3, w // 6), 3)); r = rumore(h, w, max(3, w // 8), seme + 5)
        ruggine = np.clip((r - 0.55) * 3, 0, 1)[..., None]
        col = C3((0.24, 0.235, 0.23)) * (0.75 + 0.5 * n)[..., None] * (1 - ruggine) + ruggine * C3((0.36, 0.21, 0.11)) * (0.8 + 0.4 * n)[..., None]
        return col, n * 1.2 + ruggine[..., 0] * 0.8
    return fn
def f_legno(base, giri, seme):
    def fn(U, V, h, w):
        n = rumore(h, w, max(3, w // 10), seme)
        vena = 0.5 + 0.5 * np.sin(2 * np.pi * (U * giri + 0.8 * n + 0.15 * np.sin(6 * V)))
        col = C3(base) * (0.78 + 0.28 * vena)[..., None] * (0.9 + 0.2 * rumore(h, w, 3, seme + 1))[..., None]
        return col, vena * 0.8
    return fn
def f_stoffa(base, lun_u, lun_v, fili, seme, bordo=None):
    def fn(U, V, h, w):
        x = U * lun_u * fili; y = V * lun_v * fili
        tx = 0.5 + 0.5 * np.cos(2 * np.pi * y); ty = 0.5 + 0.5 * np.cos(2 * np.pi * x)
        trama = np.where((np.floor(x) + np.floor(y)) % 2 > 0, tx, ty)
        m = frattale(h, w, seme, (max(4, w // 4), max(3, w // 16)))
        col = C3(base) * (0.86 + 0.14 * trama)[..., None] * (0.86 + 0.26 * m)[..., None]
        alt = trama * 0.7 + rumore(h, w, 2, seme + 3) * 0.3
        if bordo == "v":   # orlo ripiegato: bordi un po' piu' scuri e rialzati
            e = np.minimum(V, 1 - V) * lun_v; b = np.clip(1 - e / 0.006, 0, 1)
            col = col * (1 - 0.15 * b)[..., None]; alt = alt + b * 0.8
        return col, alt
    return fn
def f_lana(base, lun_u, lun_v, fili, seme, bordo=None, usura=1.0):
    """lana tessuta a spina (diagonale), fibra pelosa, usura: zone sbiadite e lise, bordi consumati, qualche pallino"""
    def fn(U, V, h, w):
        x = U * lun_u * fili; y = V * lun_v * fili
        diag = 0.5 + 0.5 * np.cos(2 * np.pi * (x + y) / 3.0)                  # saia: righe in diagonale ogni 3 fili
        filo = 0.5 + 0.5 * np.cos(2 * np.pi * x) * np.cos(2 * np.pi * y)
        pelo = rumore(h, w, 2, seme) * 0.6 + rumore(h, w, 3, seme + 1) * 0.4
        m = frattale(h, w, seme + 2, (max(4, w // 4), max(3, w // 14)))
        sbiadito = np.clip((frattale(h, w, seme + 4, (max(5, w // 3), max(4, w // 9))) - 0.52) * 3.0, 0, 1) * usura
        col = C3(base) * (0.88 + 0.05 * diag + 0.07 * filo)[..., None] * (0.90 + 0.16 * m)[..., None] * (0.93 + 0.10 * pelo)[..., None]
        grigio = (col.mean(2, keepdims=True) * 1.12)
        col = col * (1 - 0.35 * sbiadito[..., None]) + grigio * 0.35 * sbiadito[..., None]   # tinta che se ne va
        pall = np.clip((rumore(h, w, 2, seme + 6) - 0.86) * 6, 0, 1) * usura
        col = col + 0.06 * pall[..., None]
        alt = diag * 0.5 + filo * 0.4 + pelo * 0.5 + pall * 0.6
        if bordo == "v":   # orlo: ripiegato, rialzato, consumato e piu' chiaro dove sfrega
            e = np.minimum(V, 1 - V) * lun_v; b = np.clip(1 - e / 0.006, 0, 1)
            col = col * (1 - 0.10 * b)[..., None] + (grigio * 0.20 * usura) * (b * (0.5 + 0.5 * pelo))[..., None]
            alt = alt + b * 0.8
        return col, alt
    return fn
def f_fasce(base, H, larga, seme):
    """gambali: una fascia di lana avvolta a spirale; ogni giro copre il bordo alto del precedente"""
    def fn(U, V, h, w):
        f = (V * H / larga + U) % 1.0
        n = frattale(h, w, seme, (max(4, w // 8), 4)); g = rumore(h, w, 2, seme + 1)
        alt = 3.0 * (1 - f) * np.clip(f / 0.04, 0.5, 1) + g * 0.5
        ombra = np.clip((f - 0.78) / 0.22, 0, 1)
        col = C3(base) * (0.84 + 0.26 * n)[..., None] * (1 - 0.24 * ombra)[..., None] * (0.92 + 0.12 * g)[..., None]
        return col, alt
    return fn
def f_capelli(base, seme):
    def fn(U, V, h, w):
        rng = np.random.default_rng(seme); s = np.zeros_like(U)
        for k in range(5, 70, 2):
            s += rng.uniform(0.3, 1.0) / math.sqrt(k) * np.sin(2 * np.pi * (k * U + rng.uniform() + 0.4 * np.sin(2 * np.pi * V * int(rng.integers(1, 4)))))
        s = (s - s.min()) / (s.max() - s.min() + 1e-6)
        col = C3(base) * (0.55 + 0.75 * s)[..., None] * (0.9 + 0.2 * rumore(h, w, max(3, h // 30), seme + 2))[..., None]
        return col, s * 2.5
    return fn

def tinta_unita(c):   # (per le zone piccole)
    def fn(U, V, h, w): return C3(c) * np.ones((h, w, 1), np.float32), np.zeros((h, w), np.float32)
    return fn

riepilogo = {"fase": FASE, "persona": nome, "oggetti": {}}

# ================================================================ FASE PRIMA
def estendi_maschere():
    """il corpo si nasconde anche dove un capo lo copre ma la maschera di MPFB lo lasciava (spuntava in posa)"""
    V = coords(corpo); NV = normali(corpo); adj = vicini(corpo.data)
    for m in corpo.modifiers:
        if m.type != "MASK" or not m.name.startswith("Delete."): continue
        c = capo(m.name[len("Delete."):])
        g = corpo.vertex_groups.get(m.vertex_group)
        if not c or not g or not m.invert_vertex_group: continue
        if any(k in c.name for k in ("beard", "eyebrow", "short", "braid", "treccia")): continue   # trasparenti: la pelle sotto si vede
        bvh = bvh_di(c)
        cop = np.zeros(len(V), bool)
        for i in range(len(V)):
            n = Vector(NV[i]); hit = bvh.ray_cast(Vector(V[i]) - n * 0.002, n, 0.10)
            cop[i] = hit[0] is not None
        for _ in range(2):   # due anelli di margine verso i bordi del capo
            cop = np.array([cop[i] and all(cop[j] for j in adj[i]) for i in range(len(V))])
        gi = g.index
        prima = {v.index for v in corpo.data.vertices if any(x.group == gi for x in v.groups)}
        nuovi = [int(i) for i in np.nonzero(cop)[0] if i not in prima]
        if nuovi: g.add(nuovi, 1.0, "REPLACE")
        log("  maschera %s: %d vertici nascosti in piu' (prima %d)" % (m.name, len(nuovi), len(prima)))

def togli_parti_piccole(o):
    """toglie le parti staccate (tutte tranne la piu' grande); restituisce le coordinate tolte"""
    bm = bmesh.new(); bm.from_mesh(o.data); bm.verts.ensure_lookup_table()
    lab = {}; k = 0
    for v in bm.verts:
        if v.index in lab: continue
        pila = [v]; lab[v.index] = k
        while pila:
            x = pila.pop()
            for e in x.link_edges:
                y = e.other_vert(x)
                if y.index not in lab: lab[y.index] = k; pila.append(y)
        k += 1
    grande = np.bincount(list(lab.values())).argmax()
    via = [v for v in bm.verts if lab[v.index] != grande]
    co = np.array([v.co[:] for v in via])
    bmesh.ops.delete(bm, geom=via, context="VERTS"); bm.to_mesh(o.data); bm.free(); o.data.update()
    return co

def anelli_di_bordo(bm):
    """anelli di bordo: liste ordinate di vertici"""
    fatti = set(); anelli = []
    for e0 in bm.edges:
        if not e0.is_boundary or e0.index in fatti: continue
        v = e0.verts[0]; prec = None; anello = []
        while True:
            anello.append(v)
            nx = [e for e in v.link_edges if e.is_boundary and e.index not in fatti]
            if not nx: break
            e = nx[0]; fatti.add(e.index); v = e.other_vert(v)
            if v is anello[0]: break
        anelli.append(anello)
    return anelli

def liscia_scollo(veste):
    bm = bmesh.new(); bm.from_mesh(veste.data); bm.verts.ensure_lookup_table()
    anelli = anelli_di_bordo(bm)
    sc_ = max(anelli, key=lambda an: np.mean([v.co.z for v in an]))
    prima = [v.co.copy() for v in sc_]
    for _ in range(25):   # media coi due vicini sul bordo
        nuovi = []
        for v in sc_:
            vic = [e.other_vert(v) for e in v.link_edges if e.is_boundary]
            nuovi.append(v.co * 0.5 + (vic[0].co + vic[1].co) * 0.25 if len(vic) == 2 else v.co.copy())
        for v, c in zip(sc_, nuovi): v.co = c
    bordo = set(sc_); anello1 = {e.other_vert(v) for v in sc_ for e in v.link_edges} - bordo
    for _ in range(4):
        nuovi = [(v, v.co * 0.5 + sum((e.other_vert(v).co for e in v.link_edges), Vector()) / len(v.link_edges) * 0.5) for v in anello1]
        for v, c in nuovi: v.co = c
    bvh = bvh_di(corpo)
    for v in list(bordo) + list(anello1):   # di nuovo a 7 mm dal corpo (come la sartoria)
        q, n, _, _ = bvh.find_nearest(v.co)
        if q is not None: v.co = q + n * 0.007
    mosso = max((v.co - p).length for v, p in zip(sc_, prima))
    bm.to_mesh(veste.data); bm.free(); veste.data.update()
    log("  scollo della veste lisciato: %d vertici di bordo, spostamento max %.1f cm" % (len(sc_), mosso * 100))

def uv_tessuto(o):
    bpy.ops.object.select_all(action="DESELECT"); o.select_set(True); vl.objects.active = o
    bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=1.15, island_margin=0.01, scale_to_bounds=False)
    bpy.ops.object.mode_set(mode="OBJECT")
    bm = bmesh.new(); bm.from_mesh(o.data); uvl = bm.loops.layers.uv.active
    a3 = sum(f.calc_area() for f in bm.faces); a2 = 0.0
    for f in bm.faces:
        uv = [l[uvl].uv for l in f.loops]
        a2 += abs(sum(uv[i].x * uv[i - 1].y - uv[i - 1].x * uv[i].y for i in range(len(uv)))) / 2
    k = math.sqrt(a3 / max(a2, 1e-9)) / TILE
    for f in bm.faces:
        for l in f.loops: l[uvl].uv *= k
    bm.to_mesh(o.data); bm.free()

def stoffa_piastrella(nome_i, col, fili, seme):
    n = 512; fn = f_stoffa(col, 1.0, 1.0, fili, seme)
    V, U = np.mgrid[0:n, 0:n].astype(np.float32); U = (U + 0.5) / n; V = (V + 0.5) / n
    c, h = fn(U, V, n, n)
    # (frattale non e' periodico: per la piastrella si usa solo la trama, con un rumore periodico leggero)
    x = U * fili; y = V * fili
    trama = np.where((np.floor(x) + np.floor(y)) % 2 > 0, 0.5 + 0.5 * np.cos(2 * np.pi * y), 0.5 + 0.5 * np.cos(2 * np.pi * x))
    c = C3(col) * (0.86 + 0.14 * trama)[..., None]
    return immagine(nome_i, c), immagine(nome_i + "_rilievo", normale(trama * 0.7), True)

def corpo_liscio(passi=24):
    """BVH di una copia del corpo lisciata (Taubin: non si restringe): la stoffa non segue capezzoli, clavicole, costole"""
    L = coords(corpo); adj = vicini(corpo.data)
    for k in range(passi):
        f = 0.6 if k % 2 == 0 else -0.63
        L = L + f * (np.array([L[a_].mean(0) if a_ else L[i] for i, a_ in enumerate(adj)]) - L)
    return BVHTree.FromPolygons([Vector(x) for x in L], [tuple(p.vertices) for p in corpo.data.polygons])

def cuffia_morbida():
    """la cuffia scende sulla nuca e avvolge i capelli raccolti a crocchia (nascosta sotto: gonfia la stoffa), con le
    pieghe arricciate attorno; via la treccia. Prima la cuffia finiva sopra la crocchia, che si vedeva come un anello."""
    tr = capo("borgo_treccia")
    if tr: bpy.data.objects.remove(tr, do_unlink=True); log("  treccia tolta")
    for o in (corpo, bpy.data.objects.get(nome)):
        if o:
            for m in [m for m in o.modifiers if m.type == "MASK" and "treccia" in m.name]: o.modifiers.remove(m)
    V = coords(corpo)
    collo = osso("neck_01"); zc = collo.z + 0.048 * KS
    # nuca: il punto piu' indietro del corpo all'altezza della crocchia
    sel = (np.abs(V[:, 0]) < 0.02) & (np.abs(V[:, 2] - zc) < 0.012)
    yb = V[sel, 1].max()
    nb = Vector((0, math.cos(math.radians(22)), -math.sin(math.radians(22))))   # la crocchia guarda indietro e un po' in giu'
    e1 = Vector((1, 0, 0)); e2 = nb.cross(e1).normalized()
    C = Vector((0, yb + 0.010, zc))
    cu = capo("borgo_cuffia"); bvh_c = bvh_di(corpo); pp = Pesi(corpo)
    # 1. la stoffa scende sulla nuca: file nuove sotto il tratto di bordo che passa dietro il collo
    bm = bmesh.new(); bm.from_mesh(cu.data); bm.verts.ensure_lookup_table()
    an = max(anelli_di_bordo(bm), key=lambda a_: max(v.co.y for v in a_))
    n = len(an); dietro = [v.co.y > -0.05 for v in an]
    i0 = next(i for i in range(n) if not dietro[i])
    giro = [an[(i0 + k) % n] for k in range(n)]
    tratti, cur = [], []
    for v in giro:
        if v.co.y > -0.05: cur.append(v)
        elif cur: tratti.append(cur); cur = []
    if cur: tratti.append(cur)
    tratto = max(tratti, key=len)
    dl = bm.verts.layers.deform.verify()
    gnomi = {g.index: g.name for g in cu.vertex_groups}
    def gruppo(nm):
        g = cu.vertex_groups.get(nm) or cu.vertex_groups.new(name=nm); gnomi[g.index] = nm; return g.index
    K = 6; righe = [tratto]; cn_y = -0.012
    for k in range(1, K + 1):
        t = k / K; riga = []
        for v in tratto:
            w = min(1.0, max(0.0, (v.co.y + 0.05) / 0.05)); w = w * w * (3 - 2 * w)
            D = 0.004 + 0.036 * w
            z = v.co.z - D * t
            cn = Vector((0, cn_y, z)); d = Vector((v.co.x, v.co.y - cn_y, 0)); rb = d.length; d.normalize()
            rs = raggio(bvh_c, cn, d, 0.15) or rb
            off = 0.008 if k < K else 0.005                     # l'ultima fila si rimbocca verso il collo
            r = max(rs + off, rb * (1 - t) + (rs + off) * t)
            nv = bm.verts.new(cn + d * r)
            pw = {gnomi[i]: x * (1 - t) for i, x in v[dl].items() if i in gnomi}
            for b, x in pp(nv.co, 4).items(): pw[b] = pw.get(b, 0.0) + x * t
            for b, x in pw.items():
                if x > 1e-4: nv[dl][gruppo(b)] = x
            riga.append(nv)
        righe.append(riga)
    # la faccia vecchia accanto al bordo da' il verso (normali coerenti), il materiale e le UV
    e0 = next(e for e in tratto[0].link_edges if e.other_vert(tratto[0]) is tratto[1])
    f0 = e0.link_faces[0]; lo = next(l for l in f0.loops if l.vert is tratto[0])
    avanti = lo.link_loop_next.vert is tratto[1]         # nella faccia vecchia il bordo va da tratto[0] a tratto[1]
    uvl = list(bm.loops.layers.uv)
    uv0 = []   # per ogni vertice del tratto e strato UV: uv sul bordo, verso in giu' nell'UV, UV per metro
    for v in tratto:
        l = next(l for l in v.link_loops)
        a_ = next((e.other_vert(v) for e in v.link_edges if not e.is_boundary), None)
        dati = []
        for L_ in uvl:
            u = l[L_].uv.copy()
            la = next((x for x in a_.link_loops if x.face in v.link_faces), None) if a_ else None
            if la is not None and (v.co - a_.co).length > 1e-6:
                du = u - la[L_].uv; s_ = du.length / (v.co - a_.co).length; du = du.normalized() if du.length > 1e-9 else du
            else: du, s_ = u * 0, 0.0
            dati.append((u, du, s_))
        uv0.append(dati)
    nuove = []
    for k in range(K):
        for j in range(len(tratto) - 1):
            q = [righe[k][j], righe[k][j + 1], righe[k + 1][j + 1], righe[k + 1][j]]
            if avanti: q = q[::-1]
            f = bm.faces.new(q); f.material_index = f0.material_index; f.smooth = True; nuove.append(f)
            for l in f.loops:
                kk = next(i for i in range(K + 1) if l.vert in righe[i]); jj = righe[kk].index(l.vert)
                dist = (l.vert.co - tratto[jj].co).length
                for L_, (u, du, s_) in zip(uvl, uv0[jj]): l[L_].uv = u + du * (s_ * dist)
    bm.to_mesh(cu.data); bm.free(); cu.data.update()
    log("  cuffia: %d file nuove sulla nuca (%d facce)" % (K, len(nuove)))
    # 2. la stoffa si gonfia sui capelli raccolti: i vertici dentro l'ellissoide della crocchia vanno sulla superficie
    #    (proiezione dal centro), lo spostamento si allarga ai vicini; poi niente dentro il collo
    P = coords(cu); adj = vicini(cu.data)
    Ce = C + nb * 0.008; A1, A2, B_ = 0.048, 0.042, 0.032
    D = np.zeros_like(P); fissi = np.zeros(len(P), bool)
    for i, p in enumerate(P):
        d = Vector(p) - Ce; x1, x2, x3 = d.dot(e1), d.dot(e2), d.dot(nb)
        if x3 < -0.035: continue
        f = math.sqrt((x1 / A1) ** 2 + (x2 / A2) ** 2 + (max(x3, 0) / B_) ** 2)
        if 1e-6 < f < 1.0:
            q = Ce + e1 * (x1 / f) + e2 * (x2 / f) + nb * (max(x3, 0.0) / f)
            D[i] = np.array(q - Vector(p)); fissi[i] = True
    D0 = D.copy()
    for _ in range(12):
        D = np.array([D[a_].mean(0) * 0.7 + D[i] * 0.3 if a_ else D[i] for i, a_ in enumerate(adj)])
        D[fissi] = np.where(np.linalg.norm(D0[fissi], axis=1, keepdims=True) > np.linalg.norm(D[fissi], axis=1, keepdims=True), D0[fissi], D[fissi])
    P = P + D
    for i, p in enumerate(P):
        q, nn, _, _ = bvh_c.find_nearest(Vector(p))
        if q is not None and (Vector(p) - q).dot(nn) < 0.005: P[i] = np.array(q + nn * 0.005)
    cu.data.vertices.foreach_set("co", P.ravel()); cu.data.update()
    # 3. arricciatura: pieghe che partono dalla crocchia, come una cuffia stretta da un laccio dietro
    N = normali(cu); n_p = 0
    for i, p in enumerate(P):
        d = Vector(p) - Ce
        if d.dot(nb) < -0.04: continue
        x1, x2 = d.dot(e1), d.dot(e2); rho = math.hypot(x1, x2); phi = math.atan2(x2, x1)
        a_ = 0.0040 * min(1.0, max(0.0, (rho - 0.010) / 0.02)) * min(1.0, max(0.0, (0.095 - rho) / 0.035))
        if a_ > 0: P[i] = P[i] + N[i] * a_ * math.sin(11 * phi + 0.6 * math.sin(3 * phi)); n_p += 1
    cu.data.vertices.foreach_set("co", P.ravel()); cu.data.update()
    log("  cuffia gonfia sui capelli raccolti: %d vertici spinti, max %.1f cm; %d vertici nelle pieghe arricciate"
        % (fissi.sum(), 100 * np.linalg.norm(D, axis=1).max(), n_p))

def peso_braccia(o):
    """peso dei vertici sulle ossa di braccia e mani"""
    ids = {g.index for g in o.vertex_groups if g.name.startswith(("upperarm", "lowerarm", "hand", "thumb", "index", "middle", "ring", "pinky"))}
    w = np.zeros(len(o.data.vertices))
    for v in o.data.vertices: w[v.index] = sum(g.weight for g in v.groups if g.group in ids)
    return w

def abbassa_scollo(veste):
    """scollo tondo della gamurra: davanti scende fino a neck_01 - SCOLLO_DAVANTI al centro e risale verso le spalle,
    dove resta quello della sartoria; dietro non cambia"""
    Nz = osso("neck_01").z
    bm = bmesh.new(); bm.from_mesh(veste.data)
    alti = [v.co.copy() for v in bm.verts if v.is_boundary and v.co.z > Nz - 0.06 * KS and v.co.y < 0]
    L = max(abs(c.x) for c in alti); z0 = min(c.z for c in alti); zb = Nz - SCOLLO_DAVANTI
    def taglio(x): return zb + (z0 + 0.01 - zb) * min(1.0, abs(x) / L) ** 2.2
    via = [f for f in bm.faces if (lambda c: c.y < -0.02 and abs(c.x) < L * 1.05 and zb - 0.03 < c.z and c.z > taglio(c.x))(f.calc_center_median())]
    bmesh.ops.delete(bm, geom=via, context="FACES")
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    bm.to_mesh(veste.data); bm.free(); veste.data.update()
    log("  gamurra: scollo davanti abbassato da z %.3f a %.3f (semilarghezza %.3f), %d facce tolte" % (z0, zb, L, len(via)))

def inviluppo_busto(Pc, wc, z0, z1):
    """inviluppo convesso del busto (braccia escluse) fra z0 e z1, con le normali verso fuori: e' la forma della lana
    tesa, che passa dritta da un seno all'altro e dal seno alla vita senza entrare negli incavi"""
    bm = bmesh.new()
    for x in Pc[(wc < 0.3) & (Pc[:, 2] > z0) & (Pc[:, 2] < z1)]: bm.verts.new(Vector(x))
    r = bmesh.ops.convex_hull(bm, input=list(bm.verts))
    via = {v for v in r["geom_interior"] + r["geom_unused"] if isinstance(v, bmesh.types.BMVert)}
    via |= {v for v in bm.verts if not v.link_faces}
    bmesh.ops.delete(bm, geom=list(via), context="VERTS")
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    c = sum((v.co for v in bm.verts), Vector()) / len(bm.verts)
    if sum((f.calc_center_median() - c).dot(f.normal) for f in bm.faces) < 0: bmesh.ops.reverse_faces(bm, faces=list(bm.faces))
    bvh = BVHTree.FromBMesh(bm); nf = len(bm.faces); bm.free()
    return bvh, nf

def corpetto_teso(veste, SZ):
    """corpetto della gamurra: dalla vita allo scollo la veste prende la forma della lana tesa sul busto, cioe'
    l'inviluppo convesso del corpo staccato di CORPETTO_STACCO: un'unica forma piena, la stoffa passa dritta sopra
    l'incavo fra i seni e sotto il seno (nessuna separazione visibile), il volume resta (l'inviluppo sta solo fuori dal
    corpo). Poi una lisciatura leggera arrotonda gli spigoli (al massimo CORPETTO_CEDE dentro l'inviluppo); sfuma nella
    gonna sotto la vita, verso le spalle e nelle maniche.
    (prima, R: seguiva il corpo a 6 mm, lisciata 14 giri: una pellicola elastica che separava i seni con l'incavo in
    mezzo; e il taglio netto sul peso del braccio, < 0,05, lasciava un vertice fermo accanto a uno libero: spigolo di
    41 gradi sul fianco del seno, la tacca scura nel rilievo cotto)"""
    P = coords(veste); adj = vicini(veste.data); wb = peso_braccia(veste)
    Pc = coords(corpo); wc = peso_braccia(corpo)
    bc = BVHTree.FromPolygons([Vector(x) for x in Pc], [tuple(p.vertices) for p in corpo.data.polygons if wc[list(p.vertices)].max() < 0.3])
    Nz = osso("neck_01").z
    bh, nf = inviluppo_busto(Pc, wc, SZ - 0.04, Nz + 0.02)
    # l'inviluppo conta pieno sotto il petto alto e sopra la vita; verso le spalle e il collo sfuma (li' il coperchio
    # dell'inviluppo farebbe da spallina), e sotto la vita c'e' il coperchio di fondo
    h = np.clip((Nz - 0.03 - P[:, 2]) / 0.04, 0, 1) * np.clip((P[:, 2] - (SZ - 0.02)) / 0.03, 0, 1)
    def teso(i, x, quota):
        q, n, _, _ = bh.find_nearest(Vector(x), 0.30)
        if q is None: return x
        s = (Vector(x) - q).dot(n)
        return x + h[i] * (np.array(q + n * quota) - x) if s < quota else x
    # lontano dalle maniche: entro 2-5 cm dalla stoffa della manica (peso del braccio > 0,3) il corpetto sfuma a zero;
    # aderente fino al giro manica, la manica si stringeva all'attaccatura e nella simulazione si appiattiva in strisce
    kd = KDTree(int((wb > 0.3).sum()))
    for k, i in enumerate(np.nonzero(wb > 0.3)[0]): kd.insert(P[i], k)
    kd.balance()
    dm = np.array([kd.find(P[i])[2] for i in range(len(P))])
    # (sul peso del braccio una sfumatura, non un taglio: con "wb < 0,05" due vertici vicini, uno a 0,04 e uno a 0,06,
    # finivano uno spostato e uno no)
    f = np.clip((P[:, 2] - (SZ - 0.05)) / 0.07, 0, 1) * np.clip((dm - 0.02) / 0.03, 0, 1) * np.clip(1 - wb / BRACCIO_SFUMA, 0, 1)
    sel = np.nonzero(f > 0)[0]
    T = P.copy()
    for i in sel:
        q, n, _, _ = bc.find_nearest(Vector(P[i]), 0.25)
        if q is not None: T[i] = np.array(q + n * CORPETTO_STACCO)
        T[i] = teso(i, T[i], CORPETTO_STACCO)
    sporg = np.array([(lambda r: r[3] if r[0] is not None else 0.0)(bc.find_nearest(Vector(T[i]), 0.25)) for i in sel])
    for _ in range(CORPETTO_LISCIA):
        L = T.copy()
        for i in sel:
            if adj[i]: L[i] = 0.5 * T[i] + 0.5 * T[adj[i]].mean(0)
        T = L
        for i in sel:
            T[i] = teso(i, T[i], CORPETTO_STACCO - CORPETTO_CEDE)
            q, n, _, _ = bc.find_nearest(Vector(T[i]), 0.25)
            if q is not None and (Vector(T[i]) - q).dot(n) < CORPETTO_STACCO - 0.001: T[i] = np.array(q + n * (CORPETTO_STACCO - 0.001))
    Pn = P + f[:, None] * (T - P)
    veste.data.vertices.foreach_set("co", Pn.ravel()); veste.data.update()
    veste["gamurra"] = 1   # (mpfb_realismo_vestiti.py: le bande del fazzoletto nello scollo restano sotto il corpetto)
    d = np.linalg.norm(Pn - P, axis=1)
    dc = np.array([(lambda r: r[3] if r[0] is not None else 0.0)(bc.find_nearest(Vector(Pn[i]), 0.25)) for i in sel])
    log("  gamurra: corpetto teso (inviluppo del busto, %d facce), %d vertici, spostamento medio %.1f mm, massimo %.1f mm;"
        " distanza dal corpo: mediana %.1f mm, massima %.1f mm (prima della lisciatura %.1f)"
        % (nf, len(sel), d[sel].mean() * 1000, d.max() * 1000, np.median(dc) * 1000, dc.max() * 1000, sporg.max() * 1000))
    return f

def scopri_corpo(veste):
    """la pelle che lo scollo nuovo scopre torna visibile: dalla maschera della veste escono i vertici del corpo che la
    veste non copre piu' (lungo la normale), con due anelli di margine dentro il bordo (allargando invece la zona
    coperta, nello scollo mancava la pelle a gradini); il corpo che vicino al bordo resta visibile sotto la veste si
    nasconde nella fase dopo (nascondi_sotto con il bordo, sulla veste gia' simulata)"""
    V = coords(corpo); NV = normali(corpo); adj = vicini(corpo.data); bvh = bvh_di(veste)
    for m in corpo.modifiers:
        if m.type != "MASK" or not m.name.startswith("Delete.") or capo(m.name[len("Delete."):]) != veste: continue
        g = corpo.vertex_groups.get(m.vertex_group); gi = g.index
        nel = np.array([any(x.group == gi for x in v.groups) for v in corpo.data.vertices])
        cop = np.array([bvh.ray_cast(Vector(V[i]) - Vector(NV[i]) * 0.002, Vector(NV[i]), 0.10)[0] is not None for i in range(len(V))])
        for _ in range(2):
            cop = np.array([cop[i] and all(cop[j] for j in adj[i]) for i in range(len(V))])
        fuori = [int(i) for i in np.nonzero(nel & ~cop & (V[:, 2] > osso("neck_01").z - SCOLLO_DAVANTI - 0.06 * KS) & (V[:, 1] < 0))[0]]
        if fuori: g.remove(fuori)
        log("  gamurra: %d vertici del corpo di nuovo visibili nello scollo (maschera %s)" % (len(fuori), m.name))

def fazzoletto():
    """fazzoletto triangolare di lino piegato in diagonale: la punta dietro a meta' schiena, le due bande passano sulle
    spalle, si incrociano sul petto (la sinistra sopra) e le punte finiscono sotto la cintura. Costruito come una striscia
    (colonne lungo il fazzoletto, righe di traverso) appoggiata al corpo lisciato, staccata di 1,4 cm; poi si simula."""
    Nz = osso("neck_01").z
    SZ = float(coords(capo("borgo_grembiule"))[:, 2].max()) - 0.021 * KS      # quota della cintura (come nella fase dopo)
    bvh = corpo_liscio()
    def tocca(m, a_, b_):
        if m == "F": h = bvh.ray_cast(Vector((a_, -0.6, b_)), Vector((0, 1, 0)), 1.2)
        elif m == "B": h = bvh.ray_cast(Vector((a_, 0.6, b_)), Vector((0, -1, 0)), 1.2)
        else: h = bvh.ray_cast(Vector((a_, b_, Nz + 0.03)), Vector((0, 0, -1)), 0.5)   # dall'alto, sotto le orecchie
        assert h[0] is not None, (m, a_, b_); return h[0]
    def nz(d): return Nz - d * KS          # quote scalate (KS = 1: come prima)
    def sz(d): return SZ + d * KS
    # stazioni (lato sinistro, x > 0; il destro e' lo specchio): bordo piegato (verso il collo) e bordo libero
    if GAMURRA:
        # stretto e leggero: attorno al collo e sulle spalle, le punte davanti si infilano nello scollo (finiscono
        # 3-4 cm sotto il bordo, dentro la gamurra: vedi la fase dopo); dietro scende solo fino alle scapole
        zs = Nz - SCOLLO_DAVANTI
        # (davanti il bordo esterno resta dentro l'apertura dello scollo, sopra la pelle: passa sotto la gamurra solo
        # al fondo dello scollo; se attraversasse la stoffa piu' in alto si vedrebbe una fessura)
        I = [("B", 0.0, nz(0.028)), ("B", 0.035, nz(0.024)), ("T", 0.062, 0.010), ("F", 0.050, nz(0.030)),
             ("F", 0.030, zs + 0.030 * KS), ("F", 0.012, zs + 0.002 * KS), ("F", 0.004, zs - 0.035 * KS)]
        O = [("B", 0.0, nz(0.115)), ("B", 0.070, nz(0.075)), ("T", 0.112, 0.010), ("F", 0.092, nz(0.025)),
             ("F", 0.066, zs + 0.045 * KS), ("F", 0.045, zs + 0.016 * KS), ("F", 0.026, zs - 0.030 * KS)]
    else:
        I = [("B", 0.0, nz(0.028)), ("B", 0.035, nz(0.024)), ("T", 0.070, 0.010), ("F", 0.052, nz(0.050)),
             ("F", 0.012, nz(0.115)), ("F", -0.025, nz(0.185)), ("F", -0.055, nz(0.265)), ("F", -0.075, sz(0.045)),
             ("F", -0.082, sz(-0.008))]
        O = [("B", 0.0, nz(0.27)), ("B", 0.082, nz(0.160)), ("T", 0.138, 0.010), ("F", 0.122, nz(0.090)),
             ("F", 0.095, nz(0.160)), ("F", 0.050, nz(0.228)), ("F", 0.008, nz(0.295)), ("F", -0.022, sz(0.035)),
             ("F", -0.038, sz(-0.008))]
    def curva(st, s):
        P = [tocca(m, s * x * KS, z) for m, x, z in st]   # (le x si scalano come le quote)
        return P
    def catmull(P, nseg):
        out = []
        for i in range(len(P) - 1):
            p0, p1, p2, p3 = P[max(i - 1, 0)], P[i], P[i + 1], P[min(i + 2, len(P) - 1)]
            for k in range(nseg[i]):
                t = k / nseg[i]; t2, t3 = t * t, t * t * t
                out.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t2 + (-p0 + 3 * p1 - 3 * p2 + p3) * t3))
        out.append(P[-1].copy()); return out
    lati = {}
    for s in (1, -1):
        Pi, Po = curva(I, s), curva(O, s)
        nseg = [max(2, int(math.ceil(max((Pi[i + 1] - Pi[i]).length, (Po[i + 1] - Po[i]).length) / 0.022))) for i in range(len(I) - 1)]
        ci, co_ = catmull(Pi, nseg), catmull(Po, nseg)
        staz = []                       # indice della stazione di ogni colonna (frazionario)
        for i, ns in enumerate(nseg): staz += [i + k / ns for k in range(ns)]
        staz.append(len(I) - 1.0)
        lati[s] = (ci, co_, staz)
    # colonne: dalla punta destra, dietro (colonna centrale una volta sola), alla punta sinistra
    cols = []
    ci, co_, staz = lati[-1]
    for k in range(len(ci) - 1, 0, -1): cols.append((ci[k], co_[k], staz[k], -1))
    ci, co_, staz = lati[1]
    for k in range(len(ci)): cols.append((ci[k], co_[k], staz[k], 1 if k > 0 else 0))
    NC = len(cols); K = 9
    G = np.zeros((NC, K, 3)); OFF = np.zeros((NC, K)); banda = np.zeros(NC, int)
    for c, (pi, po, st, s) in enumerate(cols):
        davanti = st >= 3.0
        fr = min(1.0, max(0.0, (st - 4.0) / 4.0))            # 0 sul petto alto, 1 alla punta: stoffa raccolta
        banda[c] = s if st >= 3.5 else 0
        for r in range(K):
            v = r / (K - 1)
            off = 0.014 - 0.004 * fr * fr if davanti else 0.014
            if s == 1 and st >= 3.0: off += 0.009 * min(1.0, (st - 3.0) / 0.8) * (1 - 0.6 * fr)   # la banda sinistra sta sopra
            if davanti: off += (0.0015 + 0.0040 * fr) * math.sin(math.pi * (2.2 * v + 0.3) + 1.3 * st)  # pieghe lungo la banda
            else: off += 0.0016 * math.sin(2 * math.pi * (st * 1.7 + 0.35 * v))                      # cadute morbide dietro
            q, nn, _, _ = bvh.find_nearest(pi.lerp(po, v))
            G[c, r] = np.array(q + nn * off); OFF[c, r] = off
    # lisciatura (righe e colonne), tenendo la stoffa alla sua distanza dal corpo
    for _ in range(8):
        L = G.copy()
        L[1:-1, 1:-1] = G[1:-1, 1:-1] * 0.5 + (G[:-2, 1:-1] + G[2:, 1:-1] + G[1:-1, :-2] + G[1:-1, 2:]) * 0.125
        L[1:-1, 0] = G[1:-1, 0] * 0.5 + (G[:-2, 0] + G[2:, 0]) * 0.25
        L[1:-1, -1] = G[1:-1, -1] * 0.5 + (G[:-2, -1] + G[2:, -1]) * 0.25
        G = L
        for c in range(NC):
            for r in range(K):
                q, nn, _, _ = bvh.find_nearest(Vector(G[c, r]))
                if q is not None and (Vector(G[c, r]) - q).dot(nn) < OFF[c, r] - 0.002: G[c, r] = np.array(q + nn * (OFF[c, r] - 0.002))
    # orli: una fila in piu' per lato, ripiegata verso il corpo (lo spessore della stoffa)
    righe = []
    for r_, (a_, b_) in ((0, (0, 1)), (K - 1, (K - 1, K - 2))):
        orlo = []
        for c in range(NC):
            p = Vector(G[c, a_]); fuori = (p - Vector(G[c, b_])).normalized()
            q, nn, _, _ = bvh.find_nearest(p)
            orlo.append(np.array(p + fuori * 0.0015 - nn * 0.0045))
        righe.append(np.array(orlo))
    G = np.concatenate([righe[0][:, None], G, righe[1][:, None]], 1); K2 = K + 2
    bm = bmesh.new(); VV = [[bm.verts.new(Vector(G[c, r])) for r in range(K2)] for c in range(NC)]
    uvl = bm.loops.layers.uv.new("UVMap")
    lung = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(G[:, K2 // 2], axis=0), axis=1))])
    trav = np.concatenate([np.zeros((NC, 1)), np.cumsum(np.linalg.norm(np.diff(G, axis=1), axis=2), axis=1)], 1)
    for c in range(NC - 1):
        for r in range(K2 - 1):
            f = bm.faces.new([VV[c][r], VV[c + 1][r], VV[c + 1][r + 1], VV[c][r + 1]]); f.smooth = True
            for l, (cc, rr) in zip(f.loops, ((c, r), (c + 1, r), (c + 1, r + 1), (c, r + 1))):
                l[uvl].uv = (lung[cc] / TILE, trav[cc, rr] / TILE)
    bm.normal_update()
    # normali verso fuori (controllo su una faccia dietro)
    bm.faces.ensure_lookup_table(); fc = bm.faces[(NC // 2) * (K2 - 1) + K2 // 2]
    q, nn, _, _ = bvh.find_nearest(fc.calc_center_median())
    if fc.normal.dot(nn) < 0: bmesh.ops.reverse_faces(bm, faces=list(bm.faces))
    me = bpy.data.meshes.new(f"{nome}.borgo_fazzoletto"); bm.to_mesh(me); bm.free()
    # banda di ogni vertice davanti (+1 sinistra, sopra; -1 destra, sotto): serve alla fase dopo
    att = me.attributes.new("fazzoletto_banda", "INT", "POINT")
    att.data.foreach_set("value", [int(banda[c]) for c in range(NC) for r in range(K2)])
    o = bpy.data.objects.new(f"{nome}.borgo_fazzoletto", me); corpo.users_collection[0].objects.link(o)
    o.parent = rig; o.matrix_parent_inverse = rig.matrix_world.inverted(); o.matrix_world = Matrix.Identity(4)
    pp = Pesi(corpo); gruppi = {}
    for v in me.vertices:
        for b, x in pp(v.co, 4).items():
            g = gruppi.get(b) or o.vertex_groups.new(name=b); gruppi[b] = g; g.add([v.index], float(x), "REPLACE")
    m = o.modifiers.new("Armature", "ARMATURE"); m.object = rig
    s_ = o.modifiers.new("Subdivision", "SUBSURF"); s_.levels = s_.render_levels = 1   # (la simulazione la usa, come per i capi MPFB)
    ic, ir = stoffa_piastrella(f"{nome}_borgo_fazzoletto_lino", (0.80, 0.75, 0.62), 110, 23)
    me.materials.append(materiale("borgo_fazzoletto", ic, ir)); o["fisso"] = 1
    log("  fazzoletto: %d colonne x %d righe, %d vertici, %d triangoli, punte a z %.3f (cintura %.3f)"
        % (NC, K2, len(me.vertices), tri(o), G[0, :, 2].mean(), SZ))
    riepilogo["oggetti"]["borgo_fazzoletto"] = tri(o)

def togli_cintura_tunica():
    tu = capo("viking_tunic"); via = togli_parti_piccole(tu)
    rig["cintura_z"] = float(np.median(via[:, 2]))
    log("  tunica: tolta la vecchia cintura di stoffa (%d vertici), centro a z %.3f" % (len(via), rig["cintura_z"]))
def quota_grembiule():   # quota della cintura di stoffa: poco sotto l'orlo alto del grembiule
    return float(coords(capo("borgo_grembiule"))[:, 2].max()) - 0.021 * KS
PRIMA = {
    "estendi_maschere": estendi_maschere,          # (dopo la cuffia: il collo sotto la stoffa nuova si nasconde)
    "togli_cintura_tunica": togli_cintura_tunica,
    "abbassa_scollo": lambda: abbassa_scollo(capo("borgo_veste")),
    "liscia_scollo": lambda: liscia_scollo(capo("borgo_veste")),
    "corpetto_teso": lambda: corpetto_teso(capo("borgo_veste"), quota_grembiule()),
    "cuffia_morbida": cuffia_morbida,
    "scopri_corpo": lambda: scopri_corpo(capo("borgo_veste")),
    "fazzoletto": fazzoletto,
}
if FASE == "prima":
    log("operazioni prima:", ", ".join(STRATI["prima"]), "(quote x%.3f)" % KS)
    for op in STRATI["prima"]: PRIMA[op]()

# ================================================================ FASE DOPO
def centro_vita(o, z, larg=0.25):
    P = coords(o); s = (np.abs(P[:, 2] - z) < 0.03) & (np.abs(P[:, 0]) < larg)
    c = P[s].mean(0); return Vector((c[0], c[1], 0))

def cintura(pz, bvh, c, zc, alt, spess, N, rett, W, gioco=0.003, raggi=None):
    """fascia chiusa attorno alla vita, sopra i vestiti; restituisce la funzione del bordo esterno (angolo -> raggio).
    raggi = (sotto, sopra): raggi interni gia' calcolati per il bordo basso e alto (fascia a tronco di cono che
    stringe la vita, vedi stringi_vita); senza, cilindro verticale sullo strato piu' sporgente"""
    if raggi is None:
        zs = [zc - alt / 2 - 0.004, zc - alt / 4, zc, zc + alt / 4, zc + alt / 2 + 0.004]
        r = np.zeros(N)
        for j in range(N):
            th = 2 * math.pi * j / N; d = Vector((math.cos(th), math.sin(th), 0))
            r[j] = max((raggio(bvh, Vector((c.x, c.y, z)), d, 0.32) or 0.0) for z in zs)
        grezzo = r.copy()
        for _ in range(3): r = 0.25 * np.roll(r, 1) + 0.5 * r + 0.25 * np.roll(r, -1)
        r = np.maximum(r, grezzo - 0.002) + gioco
        for _ in range(2): r = 0.25 * np.roll(r, 1) + 0.5 * r + 0.25 * np.roll(r, -1)
        rB = rT = r
    else:
        rB, rT = raggi; r = 0.5 * (rB + rT)
    sez = [(0.0, -alt / 2), (spess, -alt / 2), (spess, alt / 2), (0.0, alt / 2), (0.0, -alt / 2)]
    P = [[Vector((c.x + ((rB[j] if dz < 0 else rT[j]) + o_) * math.cos(2 * math.pi * j / N),
                  c.y + ((rB[j] if dz < 0 else rT[j]) + o_) * math.sin(2 * math.pi * j / N), zc + dz))
          for j in range(N)] for o_, dz in sez]
    pz.griglia(P, W, rett, chiuso=True, vs=[0.0, 0.03, 0.97, 1.0, 1.0], spigoli_righe=True)
    def esterno(th):
        f = (th % (2 * math.pi)) / (2 * math.pi) * N; j = int(f) % N; t = f - int(f)
        return r[j] * (1 - t) + r[(j + 1) % N] * t + spess
    return esterno

def stringi_vita(strati, c, zc, alt, N, T_VE=0.006, T_GR=0.003, T_FZ=0.005, GIOCO=0.001, SVASO=0.035):
    """cintura di stoffa stretta alla vita: i raggi interni seguono il corpo (sotto e sopra, quindi a tronco di cono)
    piu' lo spessore degli strati che passano sotto (veste raccolta T_VE, grembiule T_GR, punte del fazzoletto T_FZ,
    dove ci sono). Gli strati che sporgono vengono raccolti sotto la fascia, ognuno al suo posto (veste dentro,
    fazzoletto fuori); sopra e sotto la fascia la stoffa si riapre per SVASO metri. strati = [(oggetto, ordine)],
    ordine 0 veste, 1 grembiule, 2 fazzoletto. Restituisce (raggi sotto, raggi sopra)."""
    def braccio(o):      # peso dei vertici sulle ossa di braccia e mani (maniche e braccia restano fuori)
        ids = {g.index for g in o.vertex_groups if g.name.startswith(("upperarm", "lowerarm", "hand", "thumb", "index", "middle", "ring", "pinky"))}
        w = np.zeros(len(o.data.vertices))
        for v in o.data.vertices: w[v.index] = sum(g.weight for g in v.groups if g.group in ids)
        return w
    wc = braccio(corpo); Pc = coords(corpo)
    bc = BVHTree.FromPolygons([Vector(x) for x in Pc], [tuple(p.vertices) for p in corpo.data.polygons if wc[list(p.vertices)].max() < 0.3])
    z0, z1 = zc - alt / 2, zc + alt / 2
    bv = {k: bvh_di(o) for o, k in strati}
    rb = np.zeros((3, N)); pres = {1: np.zeros(N), 2: np.zeros(N)}
    for j in range(N):
        th = 2 * math.pi * j / N; d = Vector((math.cos(th), math.sin(th), 0))
        for k, z in enumerate((z0, zc, z1)):
            o = Vector((c.x, c.y, z)); rb[k, j] = raggio(bc, o, d, 0.32) or 0.0
            for q in (1, 2):
                if q in bv and raggio(bv[q], o, d, 0.32): pres[q][j] = 1.0
    gira = lambda a: 0.25 * np.roll(a, 1) + 0.5 * a + 0.25 * np.roll(a, -1)
    for _ in range(3): pres = {q: gira(a) for q, a in pres.items()}
    rin = rb + T_VE + T_GR * pres[1] + T_FZ * pres[2] + GIOCO
    for k in range(3):
        a = rin[k].copy()
        for _ in range(2): a = gira(a)
        rin[k] = np.maximum(a, rin[k])
    rB, rT = rin[0].copy(), rin[2].copy()
    manca = np.maximum(0.0, rin[1] - 0.5 * (rB + rT)); rB += manca; rT += manca     # il fianco in mezzo non sporge
    def interp(a, th):
        f = (th % (2 * math.pi)) / (2 * math.pi) * N; j = int(f) % N; t = f - int(f)
        return a[j] * (1 - t) + a[(j + 1) % N] * t
    for o, k in strati:
        P = coords(o); n = 0; spost = 0.0; wb = braccio(o)
        for i in range(len(P)):
            z = P[i, 2]; fuori = max(z0 - z, z - z1, 0.0)
            if fuori >= SVASO or wb[i] > 0.3: continue
            vx, vy = P[i, 0] - c.x, P[i, 1] - c.y; r = math.hypot(vx, vy)
            if r < 1e-6: continue
            th = math.atan2(vy, vx); u = min(max((z - z0) / (z1 - z0), 0.0), 1.0)
            R = interp(rB, th) * (1 - u) + interp(rT, th) * u
            L = R - GIOCO - (T_FZ * interp(pres[2], th) if k < 2 else 0.0) - (T_GR * interp(pres[1], th) if k < 1 else 0.0)
            L += fuori * 0.9
            if r <= L: continue
            s_ = fuori / SVASO; w = s_ * s_ * (3 - 2 * s_)
            r2 = L + (r - L) * w; P[i, 0] = c.x + vx / r * r2; P[i, 1] = c.y + vy / r * r2; n += 1; spost = max(spost, r - r2)
        o.data.vertices.foreach_set("co", P.ravel()); o.data.update()
        log("  %s: %d vertici raccolti sotto la cintura (al massimo %.1f cm)" % (o.name, n, spost * 100))
    return rB, rT

def nastro(pz, path, larg, spess, W, rett, avanti, punta=0):
    """striscia con spessore lungo un percorso; 'avanti' = verso fuori (spessore); larghezza di traverso"""
    righe = []
    for k, p in enumerate(path):
        T = (path[min(k + 1, len(path) - 1)] - path[max(k - 1, 0)]).normalized()
        f = avanti(k) if callable(avanti) else avanti
        f = (f - T * f.dot(T)).normalized(); s = T.cross(f).normalized()
        w = larg(k) if callable(larg) else larg
        righe.append([p - s * w / 2, p + s * w / 2, p + s * w / 2 + f * spess, p - s * w / 2 + f * spess])
    pz.griglia(righe, W, rett, chiuso=True, us=[0.0, 0.45, 0.5, 0.95, 1.0], spigoli_colonne=True)

def davanti_a(bvh, x, z, stacco, y0=-0.6):
    """punto sulla superficie davanti (raggio da -y verso +y) alla quota z e ascissa x, staccato verso -y"""
    hit = bvh.ray_cast(Vector((x, y0, z)), Vector((0, 1, 0)), 1.0)
    return None if hit[0] is None else hit[0] + Vector((0, -stacco, 0))

def cornice(pz, centro, t, n, mezza_l, mezza_a, rag, filo, W, rett, passi=28):
    """fibbia: rettangolo arrotondato di filo di ferro nel piano (t, z), davanti a centro lungo n"""
    up = Vector((0, 0, 1)); pts = []
    for k in range(passi):
        ang = 2 * math.pi * k / passi
        x = math.copysign(min(abs(math.cos(ang)) ** 0.35, 1.0), math.cos(ang)) * mezza_l
        y = math.copysign(min(abs(math.sin(ang)) ** 0.35, 1.0), math.sin(ang)) * mezza_a
        pts.append(centro + t * x + up * y)
    pts.append(pts[0].copy())
    pz.tubo(pts, [filo] * len(pts), W, rett, lati=6, ref=n, chiudi=(False, False))

def nascondi_sotto(c, sopra, chiave, giro=0.08, margine=2, bordo=None, zona=None):
    """i vertici del capo c coperti dall'oggetto 'sopra' (raggio lungo la normale) si nascondono con una maschera
    (due anelli di margine dai bordi): in posa le pelli diverse fanno spuntare il capo sotto (macchie).
    bordo (metri): invece degli anelli, si nasconde solo dove il punto coperto sta ad almeno 'bordo' dal bordo libero
    di 'sopra' (adatto a strisce strette come il fazzoletto, dove gli anelli mangiano quasi tutto); con zona (funzione
    del punto -> bool) il criterio del bordo vale solo nella zona, altrove restano gli anelli"""
    bvh_s = bvh_di(sopra); P = coords(c); N = normali(c); adj = vicini(c.data)
    colpi = [bvh_s.ray_cast(Vector(P[i]) - Vector(N[i]) * 0.002, Vector(N[i]), giro)[0] for i in range(len(P))]
    cop = np.array([h is not None for h in colpi])
    if bordo is not None:
        conta = {}
        for e in sopra.data.edges: conta[e.key] = 0
        for pg in sopra.data.polygons:
            for k in pg.edge_keys: conta[k] = conta.get(k, 0) + 1
        Ps = coords(sopra); lib = {v for k, n in conta.items() if n == 1 for v in k}
        kd = KDTree(len(lib))
        for j, v in enumerate(lib): kd.insert(Vector(Ps[v]), j)
        kd.balance()
        # la maschera toglie ogni faccia che tocca un vertice nascosto (e, dopo la suddivisione, i pesi sfumano): il
        # buco arriva fino al lato piu' lungo attorno al vertice, quindi quel lato si aggiunge al margine dal bordo
        lato = np.array([max((np.linalg.norm(P[i] - P[j]) for j in adj[i]), default=0.0) for i in range(len(P))])
        cop_b = np.array([h is not None and kd.find(h)[2] >= bordo + lato[i] for i, h in enumerate(colpi)])
        if zona is not None:
            for _ in range(margine):
                cop = np.array([cop[i] and all(cop[j] for j in adj[i]) for i in range(len(P))])
            dentro = np.array([zona(P[i]) for i in range(len(P))])
            cop = np.where(dentro, cop_b, cop)
        else: cop = cop_b
        margine = 0
    for _ in range(margine):
        cop = np.array([cop[i] and all(cop[j] for j in adj[i]) for i in range(len(P))])
    g = c.vertex_groups.new(name=f"Delete.{chiave}"); g.add([int(i) for i in np.nonzero(cop)[0]], 1.0, "REPLACE")
    m = c.modifiers.new(f"Delete.{chiave}", "MASK"); m.vertex_group = g.name; m.invert_vertex_group = True
    log("  %s: %d vertici nascosti sotto %s" % (c.name, cop.sum(), sopra.name))

def cintura_cuoio():
    tu = capo("viking_tunic"); pa = capo("viking_pants")
    BZ = float(rig.get("cintura_z", 0.955)); ALT, SP = 0.046, 0.005
    bvh_t = bvh_di(tu); bvh_tp = bvh_di(tu, pa)
    c = centro_vita(tu, BZ); pt = Pesi(tu)
    at = Atlante(PX)
    at.zona("cintura", (0.0, 0.90, 1.0, 1.0), f_cuoio((0.27, 0.165, 0.095), 1.0, ALT, 31))
    at.zona("puntale", (0.0, 0.62, 0.10, 0.90), f_cuoio((0.27, 0.165, 0.095), 0.04, 0.20, 32, bordo="u"))
    at.zona("borsa", (0.10, 0.40, 0.55, 0.90), f_cuoio((0.36, 0.24, 0.135), 0.30, 0.18, 33, bordo=None, cuciture=False, scuro=1.0))
    at.zona("patta", (0.55, 0.62, 1.0, 0.90), f_cuoio((0.33, 0.22, 0.12), 0.15, 0.12, 34, bordo="v", scuro=0.75))
    at.zona("fodero", (0.55, 0.30, 0.80, 0.62), f_cuoio((0.20, 0.13, 0.08), 0.06, 0.20, 35, bordo="u", scuro=0.7))
    at.zona("legno", (0.80, 0.30, 1.0, 0.62), f_legno((0.46, 0.31, 0.17), 3, 36))
    at.zona("ferro", (0.0, 0.0, 0.25, 0.25), f_ferro(37))
    at.zona("passanti", (0.0, 0.40, 0.10, 0.62), f_cuoio((0.25, 0.155, 0.09), 0.03, 0.08, 38, bordo="u", cuciture=False))
    pz = Pezzo()
    # cintura
    est = cintura(pz, bvh_t, c, BZ, ALT, SP, 56, at.rett["cintura"], lambda p: pt(p))
    def sulla(th, fuori=0.0, dz=0.0):
        d = Vector((math.cos(th), math.sin(th), 0)); return Vector((c.x, c.y, BZ + dz)) + d * (est(th) + fuori), d
    # fibbia di ferro davanti, un po' a sinistra, e puntale che pende
    thf = -math.pi / 2 + 0.035 / est(-math.pi / 2)
    pf, df = sulla(thf, 0.004); tf = Vector((0, 0, 1)).cross(df).normalized()
    Wf = pt(pf)
    cornice(pz, pf, tf, df, 0.022, 0.029, 0, 0.0032, Wf, at.rett["ferro"])
    pz.tubo([pf + tf * 0.020 + df * 0.002, pf + tf * 0.001 + df * 0.003], [0.0022, 0.0022], Wf, at.rett["ferro"], lati=6, ref=df)
    xs = pf.x - 0.012; path = []
    for k in range(21):
        z = BZ - 0.004 - 0.15 * k / 20
        q = davanti_a(bvh_t, xs, z, 0.009)
        if q is None: break
        yb = sulla(math.atan2(q.y - c.y, q.x - c.x), 0.006, 0)[0].y
        if z > BZ - ALT / 2 - 0.004: q.y = min(q.y, yb)
        path.append(q)
    for _ in range(2): path = [path[0]] + [(path[i - 1] + path[i] * 2 + path[i + 1]) / 4 for i in range(1, len(path) - 1)] + [path[-1]]
    nastro(pz, path, lambda k: 0.033 * (1 - 0.75 * max(0, k - (len(path) - 3)) / 2), 0.004, lambda p: pt(p), at.rett["puntale"], Vector((0, -1, 0)))
    # borsa a destra davanti, appesa a due passanti
    thb = math.atan2(-0.60, -0.80); pb, db = sulla(thb); tb = Vector((0, 0, 1)).cross(db).normalized(); up = Vector((0, 0, 1))
    Hb, Wb, Db = 0.140, 0.120, 0.046; ztop = BZ - ALT / 2 + 0.002
    B = max(est(thb) + 0.003, sporgenza(bvh_tp, c, db, tb, (-Wb / 2, 0, Wb / 2), [ztop - Hb * f for f in (0.1, 0.4, 0.7, 1.0)]) + 0.004)
    O = Vector((c.x, c.y, ztop)) + db * B
    Wb_ = pt(Vector((c.x, c.y, BZ)) + db * est(thb))
    def L(X, Y, Z): return O + tb * X + db * Y + up * Z
    R, Nn = 9, 14; righe = []
    def mezza(S):
        fondo = math.sqrt(max(0.0, 1 - ((S - 0.62) / 0.38) ** 2)) if S > 0.62 else 1.0
        return Wb / 2 * (0.86 + 0.14 * math.sin(math.pi * min(S * 1.2, 1))) * max(fondo, 0.08), Db / 2 * (0.5 + 0.5 * min(1, S * 3)) * max(fondo, 0.15)
    for k in range(R):
        S = k / (R - 1); aa, bb = mezza(S)
        riga = []
        for j in range(Nn):
            ph = 2 * math.pi * j / Nn; sn = math.sin(ph)
            Y = bb * 0.3 + bb * 1.7 * sn if sn > 0 else bb * 0.3 * (1 + sn)
            riga.append(L(aa * math.cos(ph), Y, -Hb * S))
        righe.append(riga)
    V = pz.griglia(righe, Wb_, at.rett["borsa"], chiuso=True)
    pz.ventaglio(V[0], L(0, mezza(0)[1] * 0.3, 0.002), Wb_, at.rett["borsa"], 0.0)
    pz.ventaglio(V[-1], L(0, mezza(1)[1] * 0.3, -Hb - 0.004), Wb_, at.rett["borsa"], 1.0)
    def fronte(X, Z):
        S = min(1.0, max(0.0, -Z / Hb)); aa, bb = mezza(S)
        return bb * 0.3 + bb * 1.7 * math.sqrt(max(0.0, 1 - (X / (aa + 1e-6)) ** 2))
    patta = []; giu = [0.0, -0.012, -0.026, -0.042, -0.058, -0.072, -0.082]
    for k, Z in enumerate([None, None] + giu):
        riga = []
        for j in range(9):
            u = -1 + 2 * j / 8
            if k == 0: X = u * (mezza(0)[0] + 0.004); riga.append(L(X, 0.002, 0.006)); continue
            if k == 1: X = u * (mezza(0)[0] + 0.004); riga.append(L(X, fronte(X, 0) * 0.6 + 0.004, 0.010)); continue
            S = -Z / Hb; aa = mezza(S)[0] + 0.004
            if k - 2 == len(giu) - 1: aa *= 0.55          # bordo della patta arrotondato
            elif k - 2 == len(giu) - 2: aa *= 0.88
            X = u * aa; riga.append(L(X, fronte(X, Z) + 0.004, Z))
        patta.append(riga)
    pz.griglia(patta, Wb_, at.rett["patta"])
    pz.ellissoide(L(0, fronte(0, -0.078) + 0.010, -0.078), tb, up, db, 0.008, 0.008, 0.006, Wb_, at.rett["legno"], lati=8, anelli=4)
    for X in (-0.04, 0.04):
        y0_ = est(thb) - B + 0.0006
        pz.griglia([[L(X - 0.01, y0_, Z), L(X + 0.01, y0_, Z), L(X + 0.01, y0_ + 0.003, Z), L(X - 0.01, y0_ + 0.003, Z)]
                    for Z in (-0.012, (BZ + ALT / 2 + 0.004) - ztop)], Wb_, at.rett["passanti"], chiuso=True, spigoli_colonne=True)
    # coltello nel fodero, a sinistra un po' dietro, inclinato (punta indietro)
    thk = math.atan2(0.62, 0.78); pk, dk = sulla(thk); tk = Vector((0, 0, 1)).cross(dk).normalized()
    Lf = 0.20; incl = math.radians(24); asse = (-up * math.cos(incl) + tk * math.sin(incl)).normalized()
    e1 = asse.cross(dk).normalized()
    zs_ = [BZ - ALT / 2 - Lf * f * math.cos(incl) for f in (0.0, 0.5, 1.0)]
    Bk = max(est(thk) + 0.004, sporgenza(bvh_tp, c, dk, tk, (0.0, Lf * 0.25, Lf * 0.45), zs_) + 0.003) + 0.009
    S0 = Vector((c.x, c.y, BZ - ALT / 2 - 0.006)) + dk * Bk
    Wk = pt(Vector((c.x, c.y, BZ)) + dk * est(thk))
    path = [S0 + asse * (Lf * k / 10) for k in range(11)]
    rag = [((0.021 * (1 - k / 10) + 0.006 * (k / 10)) * (0.4 if k == 10 else 1.0), 0.0085 * (1 - 0.45 * k / 10)) for k in range(11)]
    pz.tubo(path, rag, Wk, at.rett["fodero"], lati=10, ref=e1)
    pz.tubo([S0 - asse * 0.003, S0 - asse * 0.011], [(0.025, 0.012), (0.025, 0.012)], Wk, at.rett["ferro"], lati=10, ref=e1)
    man = [S0 - asse * (0.011 + 0.095 * k / 6) for k in range(7)]
    pz.tubo(man, [(0.0125 * (1 + 0.12 * math.sin(math.pi * k / 6)), 0.011 * (1 + 0.12 * math.sin(math.pi * k / 6))) for k in range(7)],
            Wk, at.rett["legno"], lati=10, ref=e1, chiudi=(False, False))
    pz.ellissoide(S0 - asse * 0.114, e1, dk, asse, 0.014, 0.012, 0.011, Wk, at.rett["ferro"], lati=8, anelli=5)
    yk = est(thk) + 0.0008
    pa_ = Vector((c.x, c.y, 0)) + dk * yk
    pz.griglia([[pa_ + tk * (-0.009) + up * z, pa_ + tk * 0.009 + up * z, pa_ + tk * 0.009 + dk * 0.003 + up * z, pa_ + tk * (-0.009) + dk * 0.003 + up * z]
                for z in (BZ + ALT / 2 + 0.003, S0.z - 0.006)], Wk, at.rett["passanti"], chiuso=True, spigoli_colonne=True)
    o = crea_oggetto("cintura_cuoio", pz, at.materiale("cintura_cuoio")); riepilogo["oggetti"]["cintura_cuoio"] = tri(o)

def gambali():
    # gambali: fascia di lana a spirale dalla bocca degli stivali al ginocchio, lacci di cuoio incrociati
    pa = capo("viking_pants"); st = capo("viking_boots")
    ag = Atlante(PX // 2)
    ginocchio = osso("calf_l").z
    P_pa = coords(pa); P_st = coords(st); bvh_ps = bvh_di(pa, st); bvh_p = bvh_di(pa); pg = Pesi(pa)
    pz = Pezzo()
    for lato in (1, -1):
        gamba_st = P_st[P_st[:, 0] * lato > 0.03]; bocca = float(np.percentile(gamba_st[:, 2], 97))
        z0 = bocca - 0.012; z1 = ginocchio - 0.02; R = max(6, int(round((z1 - z0) / 0.014)) + 1); N = 20
        if lato == 1:
            H = z1 - z0
            ag.zona("fasce", (0.0, 0.25, 1.0, 1.0), f_fasce((0.50, 0.46, 0.37), H, 0.048, 41))
            ag.zona("lacci", (0.0, 0.0, 0.5, 0.25), f_cuoio((0.50, 0.36, 0.22), 0.008, 0.5, 42, bordo="u", cuciture=False))
            ag.zona("nodo", (0.5, 0.0, 0.75, 0.25), f_cuoio((0.50, 0.36, 0.22), 0.03, 0.03, 43, bordo=None, cuciture=False))
        zz = [z0 + (z1 - z0) * r / (R - 1) for r in range(R)]
        cc, rg = [], np.zeros((R, N))
        for r, z in enumerate(zz):
            s = (P_pa[:, 0] * lato > 0.03) & (np.abs(P_pa[:, 2] - z) < 0.012)
            m = P_pa[s].mean(0); cc.append(Vector((m[0], m[1], z)))
            for j in range(N):
                th = 2 * math.pi * j / N
                # sopra la bocca dello stivale conta solo la braca (lo stivale si allarga in fuori)
                rg[r, j] = raggio(bvh_p if z > bocca + 0.004 else bvh_ps, cc[-1], Vector((math.cos(th), math.sin(th), 0)), 0.16) or 0.05
        for _ in range(2):
            rg = 0.25 * np.roll(rg, 1, 1) + 0.5 * rg + 0.25 * np.roll(rg, -1, 1)
        rg[1:] = np.maximum(rg[1:], 0.5 * rg[1:] + 0.5 * rg[:-1] - 0.002)   # niente gradino sopra lo stivale
        rg += 0.006
        def pt_g(r, j, extra=0.0, dz=0.0):
            th = 2 * math.pi * j / N
            return cc[r] + Vector((math.cos(th), math.sin(th), 0)) * (rg[r, j] + extra) + Vector((0, 0, dz))
        righe = [[pt_g(0, j, -0.004, -0.002) for j in range(N)]] + [[pt_g(r, j) for j in range(N)] for r in range(R)] + \
                [[pt_g(R - 1, j, -0.004, 0.003) for j in range(N)]]
        pz.griglia(righe, lambda p: pg(p), ag.rett["fasce"], chiuso=True, vs=[0.0] + [0.01 + 0.98 * r / (R - 1) for r in range(R)] + [1.0])
        def sulla_fascia(th, z, extra):   # raggio interpolato (quota e angolo)
            fr = (z - z0) / (z1 - z0) * (R - 1); r = min(R - 2, max(0, int(fr))); t = min(1.0, max(0.0, fr - r))
            fj = (th % (2 * math.pi)) / (2 * math.pi) * N; j = int(fj) % N; u = fj - int(fj)
            rr = (rg[r, j] * (1 - u) + rg[r, (j + 1) % N] * u) * (1 - t) + (rg[r + 1, j] * (1 - u) + rg[r + 1, (j + 1) % N] * u) * t
            cz = cc[r] * (1 - t) + cc[r + 1] * t
            return Vector((cz.x, cz.y, z)) + Vector((math.cos(th), math.sin(th), 0)) * (rr + extra)
        thd = -math.pi / 2; giri = 2.0
        for verso, extra in ((1, 0.0022), (-1, 0.0038)):
            path = [sulla_fascia(thd + verso * 2 * math.pi * giri * k / 40, z0 + 0.014 + (z1 - z0 - 0.028) * k / 40, extra) for k in range(41)]
            def fuori(k, path=path):   # verso fuori dalla gamba (orizzontale)
                d = path[k] - cc[min(R - 1, max(0, int(round((path[k].z - z0) / (z1 - z0) * (R - 1)))))]; d.z = 0
                return d.normalized()
            nastro(pz, path, 0.0065, 0.0012, lambda p: pg(p), ag.rett["lacci"], fuori)
        nodo = sulla_fascia(thd, z1 - 0.014, 0.008)
        dn = (nodo - cc[-1]); dn.z = 0; dn.normalize()
        pz.ellissoide(nodo, Vector((0, 0, 1)).cross(dn).normalized(), Vector((0, 0, 1)), dn, 0.009, 0.007, 0.006, pg(nodo), ag.rett["nodo"], lati=8, anelli=4)
        for k, cod in enumerate((-1, 1)):   # due capi del laccio che pendono dal nodo
            lat = Vector((0, 0, 1)).cross(dn).normalized()
            pth = [nodo + Vector((0, 0, -0.004 - 0.012 * i)) + lat * (cod * 0.004 * (1 + i)) + dn * 0.002 for i in range(5)]
            nastro(pz, pth, 0.0055, 0.0012, pg(nodo), ag.rett["lacci"], dn)
    o = crea_oggetto("gambali", pz, ag.materiale("gambali")); riepilogo["oggetti"]["gambali"] = tri(o)
    # segnetti scuri sui gambali = braca e stivale che spuntavano in posa: sotto le fasce si nascondono
    nascondi_sotto(pa, o, "gambali", margine=1); nascondi_sotto(st, o, "gambali", margine=1)

def fazzoletto_dopo():
    ve = capo("borgo_veste"); gr = capo("borgo_grembiule"); fz = capo("borgo_fazzoletto")
    if fz:
        # fazzoletto sopra veste e grembiule simulati: staccato di almeno 1 cm; la banda sinistra resta sopra la destra
        # (almeno 6 mm); la veste coperta si nasconde (dove sporgeva, bucava la stoffa)
        Pf = coords(fz)
        # aderenza: dopo la simulazione il davanti scendeva dritto dalle spalle alla cintura (una tavoletta staccata dal
        # petto) e il lembo dietro restava in piedi. Ogni vertice piu' lontano di FZ_APPOGGIO dal busto della veste
        # (maniche escluse) torna verso il busto, tenendo solo FZ_RESTO dello scarto (si appoggia, non e' incollato);
        # lo spostamento si liscia sulla stoffa, cosi' pieghe e cadute restano
        FZ_APPOGGIO, FZ_RESTO, FZ_LISCIA, FZ_GIRI = 0.010, 0.10, 6, 3
        braccia = {ve.vertex_groups[n].index for n in ve.vertex_groups.keys() if n.startswith(("upperarm", "lowerarm", "hand"))}
        w_br = np.zeros(len(ve.data.vertices))
        for v in ve.data.vertices:
            w_br[v.index] = sum(g.weight for g in v.groups if g.group in braccia)
        Pv = coords(ve); Pg = coords(gr)
        Vb = [Vector(x) for x in Pv] + [Vector(x) for x in Pg]
        Fb = [tuple(p.vertices) for p in ve.data.polygons if w_br[list(p.vertices)].max() < 0.4] + \
             [tuple(len(Pv) + i for i in p.vertices) for p in gr.data.polygons]
        bvh_busto = BVHTree.FromPolygons(Vb, Fb)
        vic = [[] for _ in range(len(Pf))]
        for e in fz.data.edges:
            a_, b_ = e.vertices; vic[a_].append(b_); vic[b_].append(a_)
        avvicinati = set(); scarto_max = 0.0
        # (gamurra: niente aderenza, il fazzoletto stretto sta attorno al collo e la simulazione lo lascia gia' posato;
        # cercando la veste piu' vicina, nello scollo trovava il bordo e accartocciava la striscia a dente di sega)
        for giro_ in range(0 if GAMURRA else FZ_GIRI):   # piu' giri: lo spostamento lisciato da solo non basta a chiudere il vuoto
            sposta = np.zeros_like(Pf)
            for i, p in enumerate(Pf):
                q, n, _, _ = bvh_busto.find_nearest(Vector(p), 0.15)
                if q is None: continue
                d = (Vector(p) - q).dot(n)
                if d > FZ_APPOGGIO:
                    sposta[i] = -np.array(n) * (d - FZ_APPOGGIO) * (1 - FZ_RESTO); avvicinati.add(i)
                    if giro_ == 0: scarto_max = max(scarto_max, d)
            for _ in range(FZ_LISCIA):
                sposta = np.array([sposta[i] * 0.5 + np.mean(sposta[vic[i]], 0) * 0.5 if vic[i] else sposta[i] for i in range(len(Pf))])
            Pf = Pf + sposta
        avvicinati = len(avvicinati)
        log("  fazzoletto: %d vertici avvicinati al busto (scarto massimo %.1f cm)" % (avvicinati, scarto_max * 100))
        bvh_vg = bvh_di(ve, gr); spinti = 0
        for i, p in enumerate(Pf):
            q, n, _, _ = bvh_vg.find_nearest(Vector(p))
            if q is None: continue
            d = (Vector(p) - q).dot(n)
            if -0.03 < d < 0.010 and not GAMURRA: Pf[i] = np.array(q + n * 0.010); spinti += 1
        banda = np.zeros(len(Pf), int); fz.data.attributes["fazzoletto_banda"].data.foreach_get("value", banda)
        sotto = [tuple(p.vertices) for p in fz.data.polygons if all(banda[i] == -1 for i in p.vertices)]
        bvh_a = BVHTree.FromPolygons([Vector(x) for x in Pf], sotto); alzati = 0
        for _ in range(2):
            for i in np.nonzero(banda == 1)[0]:
                q, n, _, _ = bvh_a.find_nearest(Vector(Pf[i]), 0.03)
                if q is None: continue
                # (n e' la normale della banda sotto, verso fuori: anche un vertice finito sotto torna sopra)
                if n.dot(Vector(Pf[i]) - q) < 0.006: Pf[i] = np.array(q + n * 0.006); alzati += 1
        fz.data.vertices.foreach_set("co", Pf.ravel()); fz.data.update()
        fz.data.attributes.remove(fz.data.attributes["fazzoletto_banda"])
        log("  fazzoletto: %d vertici staccati da veste e grembiule, %d della banda sinistra alzati sopra la destra" % (spinti, alzati))
        if GAMURRA:
            # dove la striscia copre la veste: davanti (sotto la spalla) passa dentro lo scollo, 3 mm sotto la stoffa (il
            # bordo dello scollo la copre); su spalle e schiena resta sopra, a 4 mm. Si cerca la veste lungo la normale
            # del fazzoletto (non il punto piu' vicino, che nello scollo e' il bordo); lo spostamento sfuma sui vicini
            # (4 anelli, i vertici sulla veste restano al loro posto): niente denti di sega fra un vertice e l'altro
            Pf = coords(fz); Nf = normali(fz); bvh_v = bvh_di(ve); z_spalla = osso("neck_01").z - 0.02 * KS
            meta = {}; dentro = sopra = 0
            for i in range(len(Pf)):
                for verso in (-1, 1):
                    # (6 cm: sotto il corpetto teso le bande nello scollo stanno anche a qualche cm dalla veste)
                    h = bvh_v.ray_cast(Vector(Pf[i]), Vector(Nf[i]) * verso, 0.06)
                    if h[0] is not None: break
                if h[0] is None: continue
                nv = h[1] if h[1].dot(Vector(Nf[i])) > 0 else -h[1]
                if Pf[i, 1] < -0.02 and Pf[i, 2] < z_spalla:
                    meta[i] = np.array(h[0] - nv * 0.003); dentro += 1
                elif (Vector(Pf[i]) - h[0]).dot(nv) < 0.004:
                    meta[i] = np.array(h[0] + nv * 0.004); sopra += 1
            D = np.zeros_like(Pf)
            for i, t in meta.items(): D[i] = t - Pf[i]
            for _ in range(4):
                D = np.array([D[i] if i in meta or not vic[i] else D[i] * 0.4 + np.mean(D[vic[i]], 0) * 0.6 for i in range(len(Pf))])
            Pf = Pf + D
            fz.data.vertices.foreach_set("co", Pf.ravel()); fz.data.update()
            log("  gamurra: fazzoletto, %d vertici infilati nello scollo, %d alzati sulla veste (sfumati sui vicini)" % (dentro, sopra))
        # nascosta solo a 2,5 cm dal bordo libero del fazzoletto: con 2 anelli la veste mancava anche dove il bordo si
        # stacca accanto al collo (di fianco si vedeva attraverso, puntino chiaro); con 4 anelli restavano nascosti 19
        # vertici e, semplificata l'esportazione, la veste spuntava in mezzo alle bande (puntino blu, versione O)
        # sul petto (davanti, sotto le clavicole) a distanza dal bordo; su spalle e schiena 4 anelli: li' la striscia e'
        # stretta e staccata, e di sbieco si vedrebbero i ritagli della veste nascosta
        z_petto = osso("neck_01").z - 0.07 * KS
        # giro 2,5 cm: si nasconde solo dove il fazzoletto sta addosso alla veste; con 8 cm, sui busti piu' pieni (P, Q)
        # la veste spariva anche dove il fazzoletto passa a ponte fra i seni e di sbieco si vedeva il ritaglio
        nascondi_sotto(ve, fz, "borgo_fazzoletto", giro=0.025, margine=4, bordo=0.025, zona=lambda p: p[1] < -0.02 and p[2] < z_petto)
def pelle_scollo():
    # pelle sotto il corpetto vicino allo scollo: i due anelli di margine la lasciavano visibile e, semplificata
    # l'esportazione, sulla spalla spuntava dalla veste (triangolino chiaro); qui si nasconde fino a 4 mm (piu' il
    # lato del corpo) dal bordo libero della veste, solo sul busto alto (altrove restano le maschere di prima)
    ve = capo("borgo_veste")
    z_sc = osso("neck_01").z - SCOLLO_DAVANTI - 0.06 * KS
    nascondi_sotto(corpo, ve, "gamurra_scollo", giro=0.03, margine=2, bordo=0.004, zona=lambda p: p[2] > z_sc)
def cintura_stoffa():
    # cintura stretta alla vita (non un anello rigido largo quanto lo strato piu' sporgente): veste, grembiule e punte
    # del fazzoletto si raccolgono sotto, la fascia segue il corpo davanti e dietro
    ve = capo("borgo_veste"); gr = capo("borgo_grembiule"); fz = capo("borgo_fazzoletto")
    SZ = quota_grembiule(); ALT, SP = 0.050, 0.006
    c = centro_vita(ve, SZ)
    raggi = stringi_vita([(ve, 0), (gr, 1)] + ([(fz, 2)] if fz else []), c, SZ, ALT, 56)
    bvh = bvh_di(ve, gr, fz) if fz else bvh_di(ve, gr)    # la cintura passa sopra le punte del fazzoletto
    pv = Pesi(ve, gr)
    ROSSO = (0.46, 0.25, 0.20)    # robbia spenta (lavata e stinta al sole), non rosso vivo
    at = Atlante(PX)
    at.zona("fascia", (0.0, 0.88, 1.0, 1.0), f_lana(ROSSO, 1.0, ALT, 330, 51, bordo="v"))
    at.zona("code", (0.0, 0.50, 0.30, 0.88), f_lana(ROSSO, 0.06, 0.30, 330, 52))
    at.zona("nodo", (0.30, 0.62, 0.55, 0.88), f_lana(ROSSO, 0.08, 0.08, 330, 53, usura=0.6))
    at.zona("borsellino", (0.55, 0.40, 1.0, 0.88), f_cuoio((0.47, 0.33, 0.19), 0.22, 0.11, 54, bordo=None, cuciture=False, scuro=1.0))
    at.zona("cordino", (0.30, 0.50, 0.55, 0.62), f_cuoio((0.33, 0.22, 0.12), 0.01, 0.06, 55, bordo="u", cuciture=False))
    if GAMURRA:
        at.zona("laccio", (0.0, 0.30, 0.40, 0.40), f_cuoio((0.24, 0.16, 0.09), 0.01, 0.30, 56, bordo="u", cuciture=False))
        at.zona("occhielli", (0.40, 0.30, 0.55, 0.40), f_lana((0.20, 0.23, 0.29), 0.02, 0.02, 330, 57, usura=0.3))
        at.zona("camicia", (0.55, 0.30, 1.0, 0.40), f_stoffa((0.80, 0.76, 0.66), 0.02, 0.30, 110, 58))
    pz = Pezzo()
    est = cintura(pz, bvh, c, SZ, ALT, SP, 56, at.rett["fascia"], lambda p: pv(p), raggi=raggi)
    up = Vector((0, 0, 1))
    def sulla(th, fuori=0.0, dz=0.0):
        d = Vector((math.cos(th), math.sin(th), 0)); return Vector((c.x, c.y, SZ + dz)) + d * (est(th) + fuori), d
    # nodo davanti a sinistra e due code che pendono sul grembiule
    thn = -math.pi / 2 + 0.075 / est(-math.pi / 2); pn, dn = sulla(thn, 0.010); tn = up.cross(dn).normalized()
    Wn = pv(pn)
    pz.ellissoide(pn, tn, up, dn, 0.026, 0.022, 0.014, Wn, at.rett["nodo"], lati=10, anelli=6)
    for k, (dx, lung, larg) in enumerate(((-0.014, 0.25, 0.044), (0.016, 0.31, 0.040))):
        path = []
        for i in range(16):
            f = i / 15; z = pn.z - 0.012 - lung * f
            q = davanti_a(bvh, pn.x + dx + 0.03 * f * (1 if dx > 0 else -1), z, 0.006 + 0.004 * k)
            if q is None: break
            if i == 0: q = pn + Vector((dx, -0.006, -0.012))
            path.append(q)
        for _ in range(2): path = [path[0]] + [(path[i - 1] + path[i] * 2 + path[i + 1]) / 4 for i in range(1, len(path) - 1)] + [path[-1]]
        nastro(pz, path, larg, 0.004, lambda p: pv(p), at.rett["code"], Vector((0, -1, 0)))
    # borsellino a destra, appeso con un cordino: davanti sul fianco, fuori dalla zona della mano (a -144 gradi, dove
    # stava prima, la mano a riposo ci entrava); cordino corto (BORSELLINO_LACCIO: quanto pende sotto la cintura)
    BORSELLINO_ANGOLO, BORSELLINO_LACCIO = -126.0, 0.020
    thp = math.radians(BORSELLINO_ANGOLO); pp_, dp = sulla(thp); tp = up.cross(dp).normalized()
    prof = [(0.0, 0.020), (-0.007, 0.025), (-0.015, 0.013), (-0.021, 0.0135), (-0.038, 0.030), (-0.062, 0.037), (-0.082, 0.031), (-0.096, 0.017), (-0.101, 0.004)]
    ztop = SZ - ALT / 2 - BORSELLINO_LACCIO
    Bp = max(est(thp) + 0.003, sporgenza(bvh, c, dp, tp, (-0.03, 0, 0.03), [ztop + z for z, _ in prof[::2]]) + 0.004) + 0.037 * 0.62
    Op = Vector((c.x, c.y, ztop)) + dp * Bp
    Wp = pv(Vector((c.x, c.y, SZ)) + dp * est(thp))
    Np = 12
    righe = [[Op + up * z + tp * (r * math.cos(2 * math.pi * j / Np)) + dp * (r * 0.62 * math.sin(2 * math.pi * j / Np)) for j in range(Np)] for z, r in prof]
    V = pz.griglia(righe, Wp, at.rett["borsellino"], chiuso=True)
    pz.ventaglio(V[-1], Op + up * (-0.103), Wp, at.rett["borsellino"], 1.0)
    pz.ventaglio(V[0], Op + up * (-0.004), Wp, at.rett["borsellino"], 0.0)
    a0 = Vector((c.x, c.y, SZ - ALT / 2 + 0.012)) + dp * (est(thp) + 0.002)
    cord = [a0.lerp(Op + up * (-0.016), k / 6) + dp * (0.004 * math.sin(math.pi * k / 6)) for k in range(7)]
    # chiuso alle due estremita': aperto, il ricalcolo delle normali poteva rivoltarlo e nel sito (facce viste da un
    # lato solo) dall'estremita' si vedeva il grembiule chiaro dietro (puntino bianco in cima al borsellino)
    pz.tubo(cord, [0.0026] * 7, Wp, at.rett["cordino"], lati=6, chiudi=(True, True))
    if GAMURRA:
        # allacciatura della gamurra, dal fondo dello scollo alla cintura: lo spacco del corpetto con la camicia di
        # lino sotto, due file di occhielli cuciti e un laccio di cuoio incrociato (due tratti a X fra le file)
        bvh_ve = bvh_di(ve); zs = osso("neck_01").z - SCOLLO_DAVANTI
        z_a, z_b = zs - 0.012 * KS, SZ + ALT / 2 + 0.002
        NL, XL = 7, 0.011
        zk = [z_a + (z_b - z_a) * k / NL for k in range(NL + 1)]
        su = lambda x, z, st: davanti_a(bvh_ve, x, z, st)
        spacco = [su(0.0, z_a - 0.004 + (z_b - z_a + 0.004) * k / 24, 0.0006) for k in range(25)]
        spacco = [q for q in spacco if q is not None]
        nastro(pz, spacco, 0.016, 0.0006, lambda p: pv(p), at.rett["camicia"], Vector((0, -1, 0)))
        n_occ = 0
        for z in zk:
            for sx in (-1, 1):
                q = su(sx * XL, z, 0.0011)
                if q is None: continue
                cornice(pz, q, Vector((1, 0, 0)), Vector((0, -1, 0)), 0.0021, 0.0021, 0.0, 0.0007, lambda p: pv(p), at.rett["occhielli"], passi=12)
                n_occ += 1
        for lato in (-1, 1):
            path = []
            for k in range(NL):
                xa = lato * XL * (1 if k % 2 == 0 else -1); xb = -xa
                for t in range(6):
                    # all'incrocio (a meta' tratto) il laccio destro passa 2,2 mm sopra il sinistro
                    f = t / 6; q = su(xa + (xb - xa) * f, zk[k] + (zk[k + 1] - zk[k]) * f, 0.0015 + (0.0012 + (0.0022 if lato > 0 else 0)) * math.sin(math.pi * f))
                    if q is not None: path.append(q)
            q = su(lato * XL * (1 if NL % 2 == 0 else -1), zk[-1], 0.0015)
            if q is not None: path.append(q)
            pz.tubo(path, [0.0010] * len(path), lambda p: pv(p), at.rett["laccio"], lati=5)
        # in cima: nodo e due capi corti che pendono
        nodo = su(0.0, z_a + 0.002, 0.003)
        pz.ellissoide(nodo, Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, -1, 0)), 0.0035, 0.003, 0.0025, lambda p: pv(p), at.rett["laccio"], lati=8, anelli=4)
        for sx in (-1, 1):
            capo_l = [su(sx * (0.002 + 0.0025 * i), z_a - 0.004 - 0.007 * i, 0.003) for i in range(6)]
            capo_l = [q for q in capo_l if q is not None]
            if len(capo_l) > 2: pz.tubo(capo_l, [0.0010] * len(capo_l), lambda p: pv(p), at.rett["laccio"], lati=5)
        log("  gamurra: allacciatura da z %.3f a %.3f, %d occhielli, laccio incrociato %d volte" % (z_a, z_b, n_occ, NL))
    o = crea_oggetto("cintura_stoffa", pz, at.materiale("cintura_stoffa")); riepilogo["oggetti"]["cintura_stoffa"] = tri(o)

def risvolti():
    # risvolti delle maniche (foderati di lino chiaro)
    ve = capo("borgo_veste"); pv = Pesi(ve, capo("borgo_grembiule"))
    ar = Atlante(PX // 4)
    ar.zona("lino", (0, 0, 1, 1), f_stoffa((0.72, 0.68, 0.58), 0.30, 0.08, 300, 61, bordo="v"))
    bm = bmesh.new(); bm.from_mesh(ve.data); bm.verts.ensure_lookup_table()
    anelli = [an for an in anelli_di_bordo(bm) if abs(np.mean([v.co.x for v in an])) > 0.3]
    bvh_v = bvh_di(ve); pz = Pezzo()
    for an in anelli:
        P = [v.co.copy() for v in an]; cen = sum(P, Vector()) / len(P)
        lato = "l" if cen.x > 0 else "r"
        asse = (osso(f"hand_{lato}") - osso(f"lowerarm_{lato}")).normalized()
        rad = [((p - cen) - asse * (p - cen).dot(asse)).normalized() for p in P]
        def sul(j, d, extra):
            q = cen - asse * d; r = raggio(bvh_v, q, rad[j], 0.10)
            return q + rad[j] * ((r if r else (P[j] - cen).length) + extra)
        righe = [[P[j] - rad[j] * 0.003 + asse * 0.001 for j in range(len(P))],
                 [P[j] + rad[j] * 0.0015 + asse * 0.0045 for j in range(len(P))],
                 [P[j] + rad[j] * 0.0065 + asse * 0.0015 for j in range(len(P))]] + \
                [[sul(j, d, 0.0065) for j in range(len(P))] for d in (0.022, 0.045, 0.062)] + \
                [[sul(j, 0.066, 0.0012) for j in range(len(P))]]
        pz.griglia(righe, lambda p: pv(p), ar.rett["lino"], chiuso=True, vs=[0.0, 0.06, 0.12, 0.42, 0.72, 0.94, 1.0])
    bm.free()
    o = crea_oggetto("risvolti", pz, ar.materiale("risvolti")); riepilogo["oggetti"]["risvolti"] = tri(o)

DOPO = {"cintura_cuoio": cintura_cuoio, "gambali": gambali, "fazzoletto_dopo": fazzoletto_dopo,
        "pelle_scollo": pelle_scollo, "cintura_stoffa": cintura_stoffa, "risvolti": risvolti}
if FASE == "dopo":
    log("operazioni dopo:", ", ".join(STRATI["dopo"]), "(quote x%.3f)" % KS)
    for op in STRATI["dopo"]: DOPO[op]()

for img in bpy.data.images:
    if img.filepath and not img.filepath.startswith("//") and img.source == "FILE":
        img.filepath = bpy.path.relpath(bpy.path.abspath(img.filepath))
bpy.ops.wm.save_as_mainfile(filepath=OUT_BLEND)
print("RIEPILOGO_STRATI", json.dumps(riepilogo))
log("FATTO", OUT_BLEND)
