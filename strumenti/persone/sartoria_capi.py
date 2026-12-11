# Sartoria MPFB: crea capi medievali semplici con la logica di MakeClothes di MPFB2 (estrazione dal corpo base,
# modellazione per script, abbinamento vertici -> .mhclo + .obj + .mhmat + texture di stoffa generata).
# I capi finiscono in <cartella>/<nome>/ e si caricano su qualunque persona MPFB (si adattano al corpo).
# Uso: blender -b --python-exit-code 1 --python strumenti/persone/sartoria_capi.py -- persone/capi [cuffia veste grembiule treccia]
import bpy, bmesh, sys, os, math, uuid, json, time, importlib
import numpy as np
from pathlib import Path
from mathutils import Vector
from mathutils.bvhtree import BVHTree

a = sys.argv[sys.argv.index("--") + 1:]
OUT = Path(a[0]); OUT.mkdir(parents=True, exist_ok=True)
SCELTI = a[1:] or ["cuffia", "veste", "grembiule", "treccia"]
AUTORE = "Borgo medievale (prova)"
TILE = 0.22   # metri di stoffa per una ripetizione della texture

bpy.ops.wm.read_factory_settings(use_empty=True)
importlib.import_module("bl_ext.user_default.mpfb")
from bl_ext.user_default.mpfb.services.humanservice import HumanService
from bl_ext.user_default.mpfb.services.targetservice import TargetService
from bl_ext.user_default.mpfb.services.objectservice import ObjectService
from bl_ext.user_default.mpfb.services.clothesservice import ClothesService
from bl_ext.user_default.mpfb.services.locationservice import LocationService
from bl_ext.user_default.mpfb.entities.meshcrossref import MeshCrossRef
from bl_ext.user_default.mpfb.entities.objectproperties import GeneralObjectProperties

t0 = time.time()
macro = TargetService.get_default_macro_info_dict(); macro.update({"gender": 0.0})
corpo = HumanService.create_human(mask_helpers=False, macro_detail_dict=macro); corpo.name = "donna_base"
HumanService.add_builtin_rig(corpo, "game_engine")   # i gruppi delle ossa (head, ...) servono per abbinare i capi
cache = LocationService.get_user_cache("basemesh_xref")
if not os.path.exists(cache):
    os.makedirs(cache)
    MeshCrossRef(corpo, after_modifiers=False, build_faces_by_group_reference=True, cache_dir=cache, write_cache=True, read_cache=False)
print("TEMPO corpo_base+cache %.1f s" % (time.time() - t0))

# coordinate del corpo con la forma applicata
dg = bpy.context.evaluated_depsgraph_get()
ev = corpo.evaluated_get(dg); me = ev.to_mesh()
CO = np.array([v.co[:] for v in me.vertices]); ev.to_mesh_clear()
GI = {g.name: g.index for g in corpo.vertex_groups}
def vg(nome): return np.array([v.index for v in corpo.data.vertices if any(g.group == GI[nome] for g in v.groups)])
def centro(nome): return Vector(CO[vg(nome)].mean(0))
BODY = vg("body")
# testa senza la geometria ausiliaria (capelli lunghi, occhi, denti...): gruppo nuovo, serve solo per l'abbinamento
_tc = sorted(set(vg("head").tolist()) & set(BODY.tolist()))
_g = corpo.vertex_groups.new(name="testa_corpo"); _g.add(_tc, 1.0, "REPLACE"); GI["testa_corpo"] = _g.index
eye_z = (centro("joint-l-eye").z + centro("joint-r-eye").z) / 2
ear = CO[vg("ears")]; ear_front_y = ear[:, 1].min()
neck = centro("joint-neck"); clav_l = centro("joint-l-clavicle"); knee_z = centro("joint-l-knee").z
sk = CO[vg("helper-skirt")]; sk_top, sk_bot = sk[:, 2].max(), sk[:, 2].min()
print("RIFERIMENTI occhi %.3f orecchio_y %.3f collo %s clavicola %s ginocchio %.3f gonna %.3f-%.3f" % (eye_z, ear_front_y, tuple(round(x, 3) for x in neck), tuple(round(x, 3) for x in clav_l), knee_z, sk_bot, sk_top))

# ---------- stoffe (texture periodiche generate, sRGB) ----------
def rumore(n, f0, seed):
    r = np.random.default_rng(seed).standard_normal((n, n))
    fx = np.fft.fftfreq(n)[:, None] * n; fy = np.fft.fftfreq(n)[None, :] * n
    f = np.sqrt(fx ** 2 + fy ** 2)
    x = np.real(np.fft.ifft2(np.fft.fft2(r) / (1 + (f / f0) ** 2)))
    return (x - x.mean()) / (x.std() + 1e-9)
def stoffa(path, col, fili, rilievo, seed, ciocche=False):
    n = 512; y, x = np.mgrid[0:n, 0:n] / n
    if ciocche:   # capelli: striature lungo la ciocca (asse v)
        lum = 0.78 + 0.16 * rumore(n, 40, seed).mean(0)[None, :].repeat(n, 0) / 1.0 + 0.06 * rumore(n, 6, seed + 1)
    else:
        tx = 0.5 + 0.5 * np.cos(2 * np.pi * fili * y); ty = 0.5 + 0.5 * np.cos(2 * np.pi * fili * x)
        sopra = (np.floor(fili * x) + np.floor(fili * y)) % 2
        trama = np.where(sopra > 0, tx, ty)
        lum = 0.82 + rilievo * (trama - 0.5) + 0.022 * rumore(n, 3, seed) + 0.035 * rumore(n, 60, seed + 1)
    rgb = np.clip(np.array(col)[None, None, :] * lum[..., None], 0, 1)
    px = np.concatenate([rgb, np.ones((n, n, 1))], 2).astype(np.float32)
    img = bpy.data.images.new(Path(path).stem, n, n, alpha=False)
    img.pixels.foreach_set(px.ravel()); img.filepath_raw = str(path); img.file_format = "PNG"; img.save()
    bpy.data.images.remove(img)

# ---------- utilita' di modellazione ----------
def estrai(gruppo):
    """come 'Extract clothes' di MakeClothes: copia del corpo con la forma applicata, solo i vertici del gruppo"""
    assert len(CO) == len(corpo.data.vertices)
    o = corpo.copy(); o.data = corpo.data.copy(); o.parent = None; o.animation_data_clear()
    bpy.context.collection.objects.link(o)
    for m in list(o.modifiers): o.modifiers.remove(m)
    o.shape_key_clear()
    for v in o.data.vertices: v.co = CO[v.index]
    tieni = set(vg(gruppo).tolist())
    for g in list(o.vertex_groups):
        if g.name != gruppo: o.vertex_groups.remove(g)
    bm = bmesh.new(); bm.from_mesh(o.data)
    orig = bm.verts.layers.int.new("orig")
    for v in bm.verts: v[orig] = v.index
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if v.index not in tieni], context="VERTS")
    bm.to_mesh(o.data); bm.free()
    o.data.materials.clear()
    GeneralObjectProperties.set_value("object_type", "Clothes", entity_reference=o)
    bpy.ops.object.select_all(action="DESELECT"); o.select_set(True); bpy.context.view_layer.objects.active = o
    return o
def tieni_facce(o, tieni):
    bm = bmesh.new(); bm.from_mesh(o.data); bm.normal_update()
    via = [f for f in bm.faces if not tieni(f.calc_center_median(), f.normal)]
    bmesh.ops.delete(bm, geom=via, context="FACES")
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    bm.to_mesh(o.data); bm.free()
def sposta(o, f):   # f(co, normale) -> nuovo co
    bm = bmesh.new(); bm.from_mesh(o.data); bm.normal_update()
    nuovi = [f(v.co.copy(), v.normal.copy()) for v in bm.verts]
    for v, c in zip(bm.verts, nuovi): v.co = c
    bm.to_mesh(o.data); bm.free()
def radiale(n, co):
    d = Vector((n.x, n.y, 0))
    return d.normalized() if d.length > 0.2 else Vector((co.x, co.y + 0.02, 0)).normalized()
def uv_tessuto(o):
    bpy.ops.object.select_all(action="DESELECT"); o.select_set(True); bpy.context.view_layer.objects.active = o
    bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=1.15, island_margin=0.01, scale_to_bounds=False)
    bpy.ops.object.mode_set(mode="OBJECT")
    bm = bmesh.new(); bm.from_mesh(o.data); uvl = bm.loops.layers.uv.active
    a3 = sum(f.calc_area() for f in bm.faces)
    a2 = 0.0
    for f in bm.faces:
        uv = [l[uvl].uv for l in f.loops]
        a2 += abs(sum(uv[i].x * uv[i - 1].y - uv[i - 1].x * uv[i].y for i in range(len(uv)))) / 2
    k = math.sqrt(a3 / max(a2, 1e-9)) / TILE
    for f in bm.faces:
        for l in f.loops: l[uvl].uv *= k
    bm.to_mesh(o.data); bm.free()
def coperti(capo, portata=0.30):
    """vertici del corpo (gruppo body) coperti dal capo: raggio lungo la normale che colpisce il capo; poi si toglie un anello di margine"""
    bm = bmesh.new(); bm.from_mesh(capo.data); bvh = BVHTree.FromBMesh(bm); bm.free()
    nor = {}
    ev = corpo.evaluated_get(bpy.context.evaluated_depsgraph_get()); m = ev.to_mesh()
    for i in BODY:
        v = m.vertices[i]
        hit = bvh.ray_cast(v.co, v.normal, portata)
        nor[i] = hit[0] is not None
    adiac = {}
    for p in m.polygons:
        for i in p.vertices: adiac.setdefault(i, set()).update(p.vertices)
    ev.to_mesh_clear()
    cop = {i for i, c in nor.items() if c}
    margine = {i for i in cop if all(j in cop for j in adiac.get(i, ()))}   # erosione di un anello
    return sorted(margine)
def scrivi(capo, nome, desc, tex, col, fili, rilievo, seed, cancella=True, ciocche=False, in_piu=()):
    t = time.time()
    d = OUT / nome; d.mkdir(exist_ok=True)
    capo.name = nome
    if not ciocche: uv_tessuto(capo)
    stoffa(d / tex, col, fili, rilievo, seed, ciocche)
    props = {"name": nome, "author": AUTORE, "license": "CC0", "description": desc, "uuid": str(uuid.uuid4())}
    mhclo = ClothesService.create_mhclo_from_clothes_matching(corpo, capo, properties_dict=props, delete_group=None)
    if cancella:
        mhclo.delverts = sorted(set(coperti(capo)) | set(in_piu)); mhclo.delete = bool(mhclo.delverts)
    mhclo.write_mhclo(str(d / (nome + ".mhclo")), reference_scale=ClothesService.get_reference_scale(corpo), also_export_mhmat=True)
    (d / (nome + ".mhmat")).write_text(
        f"# Materiale per {nome}\nname {nome}\nambientColor 1 1 1\ndiffuseColor 1 1 1\nspecularColor 0 0 0\n"
        f"shininess 0.05\nopacity 1\ndiffuseTexture {tex}\n", encoding="utf-8")
    q = sum(1 for _ in capo.data.polygons)
    print("CAPO %s: %d vertici, %d facce, %d vertici del corpo nascosti, scrittura %.1f s" % (nome, len(capo.data.vertices), q, len(mhclo.delverts or []), time.time() - t))

def controlla(capo):
    r = ClothesService.mesh_is_valid_as_clothes(capo, corpo)
    if not r["all_checks_ok"]: raise RuntimeError("capo non valido: " + json.dumps({k: v for k, v in r.items()}, default=str))

def bvh_corpo():
    ev = corpo.evaluated_get(bpy.context.evaluated_depsgraph_get()); m = ev.to_mesh()
    bm = bmesh.new(); bm.from_mesh(m); ev.to_mesh_clear()
    tieni = set(BODY.tolist())
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if v.index not in tieni], context="VERTS")
    b = BVHTree.FromBMesh(bm); bm.free(); return b
def spingi_fuori(bvh, punti, dist):
    for _ in range(3):
        for i, p in enumerate(punti):
            q, n, _, _ = bvh.find_nearest(p)
            if q is not None and (p - q).dot(n) < dist: punti[i] = q + n * dist
        punti[1:-1] = [(punti[i - 1] + 2 * punti[i] + punti[i + 1]) / 4 for i in range(1, len(punti) - 1)]
    return punti
def spline(P, passi):
    Q = [P[0]] + P + [P[-1]]
    cr = lambda p0, p1, p2, p3, s: 0.5 * ((2 * p1) + (-p0 + p2) * s + (2 * p0 - 5 * p1 + 4 * p2 - p3) * s * s + (-p0 + 3 * p1 - 3 * p2 + p3) * s ** 3)
    return [cr(Q[i], Q[i + 1], Q[i + 2], Q[i + 3], s / passi) for i in range(len(Q) - 3) for s in range(passi)] + [P[-1]]
BVH = bvh_corpo()

tempi = {}
# ---------- 1. cuffia di lino ----------
if "cuffia" in SCELTI:
    t = time.time()
    o = estrai("testa_corpo")
    tieni_facce(o, lambda c, n: c.z > eye_z + 0.052 or (c.y > ear_front_y - 0.004 and c.z > neck.z + 0.035))
    zt = max(v.co.z for v in o.data.vertices)
    ORECCHIE = set(vg("ears").tolist())
    bm = bmesh.new(); bm.from_mesh(o.data); orig = bm.verts.layers.int["orig"]
    orecchio = [v for v in bm.verts if v[orig] in ORECCHIE and not v.is_boundary]
    for _ in range(60):   # membrana: ogni vertice dell'orecchio va verso la media dei vicini (il resto fermo)
        nuovi = [sum((e.other_vert(v).co for e in v.link_edges), Vector()) / len(v.link_edges) for v in orecchio]
        for v, c in zip(orecchio, nuovi): v.co = c
    bordo = [v for v in bm.verts if v.is_boundary]
    for _ in range(12):   # bordo liscio (media dei due vicini sul bordo)
        nuovi = []
        for v in bordo:
            vic = [e.other_vert(v) for e in v.link_edges if e.is_boundary]
            nuovi.append(v.co * 0.5 + sum((u.co for u in vic), Vector()) / max(1, len(vic)) * 0.5 if vic else v.co)
        for v, c in zip(bordo, nuovi): v.co = c
    bm.to_mesh(o.data); bm.free()
    sposta(o, lambda co, n: co + n * (0.011 + 0.012 * max(0.0, min(1.0, (co.y - ear_front_y) / 0.08)) * max(0.0, min(1.0, (co.z - eye_z) / (zt - eye_z)))))
    # sottogola: nastro di lino da un orecchio all'altro passando sotto il mento
    testa = CO[vg("head")]
    davanti = testa[(np.abs(testa[:, 0]) < 0.012) & (testa[:, 1] < ear_front_y - 0.03)]
    mento = Vector(davanti[davanti[:, 2].argmin()])
    orec = CO[vg("ears")]; ol = Vector(orec[orec[:, 0] > 0][orec[orec[:, 0] > 0][:, 2].argmin()])
    P = [Vector((ol.x + 0.004, ol.y + 0.005, ol.z + 0.004)), Vector((ol.x * 0.75, (ol.y + mento.y) / 2 + 0.012, (ol.z + mento.z) / 2 - 0.012)),
         Vector((0.0, mento.y + 0.028, mento.z - 0.008))]
    P = P + [Vector((-q.x, q.y, q.z)) for q in reversed(P[:-1])]
    linea = spingi_fuori(BVH, spline(P, 10), 0.006)
    bm = bmesh.new(); bm.from_mesh(o.data)
    dl = bm.verts.layers.deform.verify(); gi = o.vertex_groups["testa_corpo"].index
    file_prec = None
    for k, c in enumerate(linea):
        T = (linea[min(k + 1, len(linea) - 1)] - linea[max(k - 1, 0)]).normalized()
        q, nn, _, _ = BVH.find_nearest(c); lato = T.cross(nn).normalized()
        fila = [bm.verts.new(c + lato * (0.012 * s)) for s in (-1, 0, 1)]
        for v in fila: v[dl][gi] = 1.0
        if file_prec:
            for j in range(2): bm.faces.new((file_prec[j], file_prec[j + 1], fila[j + 1], fila[j]))
        file_prec = fila
    bm.to_mesh(o.data); bm.free()
    controlla(o)
    scrivi(o, "borgo_cuffia_lino", "Cuffia di lino bianco con sottogola, medievale", "cuffia_lino.png", (0.66, 0.63, 0.56), 90, 0.07, 11, in_piu=ORECCHIE)
    tempi["cuffia"] = time.time() - t

# ---------- 2. veste lunga di lana (corpetto con maniche + gonna svasata, un solo capo) ----------
def gonna_d(z): t = max(0.0, min(1.0, (sk_top - z) / (sk_top - sk_bot))); return 0.012 + 0.15 * t ** 1.3
_zb = np.round(sk[:, 2] / 0.015)
ANELLI = {}
for b in np.unique(_zb):
    pts = sk[_zb == b]; c = pts[:, :2].mean(0); ANELLI[b] = (c, np.linalg.norm(pts[:, :2] - c, axis=1).mean())
def pos_gonna(co, extra):
    b = min(ANELLI, key=lambda k: abs(k - round(co.z / 0.015)))
    c, rm = ANELLI[b]; d = Vector((co.x - c[0], co.y - c[1], 0)); r = d.length
    t = max(0.0, min(1.0, (sk_top - co.z) / (sk_top - sk_bot)))
    nuovo = r + gonna_d(co.z) + extra + 0.8 * math.sqrt(t) * max(0.0, rm - r)
    d = d.normalized() if r > 1e-6 else Vector((0, -1, 0))
    return Vector((c[0], c[1], co.z)) + d * nuovo
if "veste" in SCELTI:
    t = time.time()
    sopra = estrai("helper-tights")
    tieni_facce(sopra, lambda c, n: sk_top - 0.07 < c.z < neck.z - 0.02)
    sposta(sopra, lambda co, n: co + n * 0.007)
    sotto = estrai("helper-skirt")
    sposta(sotto, lambda co, n: pos_gonna(co, 0.0))
    bpy.ops.object.select_all(action="DESELECT"); sotto.select_set(True); sopra.select_set(True)
    bpy.context.view_layer.objects.active = sopra; bpy.ops.object.join()
    controlla(sopra)
    GAMBE = set()
    for g in ("thigh_l", "thigh_r", "calf_l", "calf_r"):
        GAMBE |= {i for i in vg(g).tolist() if sk_bot + 0.015 < CO[i][2] < sk_top - 0.06}
    GAMBE &= set(BODY.tolist())
    scrivi(sopra, "borgo_veste_lana", "Veste lunga di lana con maniche lunghe, medievale", "veste_lana.png", (0.36, 0.42, 0.50), 48, 0.22, 12, in_piu=GAMBE)
    tempi["veste"] = time.time() - t

# ---------- 3. grembiule di lino grezzo (pettorina no: davanti dalla cintura al ginocchio + cintura) ----------
if "grembiule" in SCELTI:
    t = time.time()
    o = estrai("helper-skirt")
    tieni_facce(o, lambda c, n: c.z > sk_top - 0.035 or (n.y < -0.62 and c.z > knee_z - 0.05))
    def sp(co, n):
        cint = co.z > sk_top - 0.045
        return pos_gonna(co, 0.020 if cint else 0.012)
    sposta(o, sp)
    controlla(o)
    scrivi(o, "borgo_grembiule", "Grembiule di lino grezzo con cintura, medievale", "grembiule_lino.png", (0.78, 0.73, 0.62), 80, 0.08, 13, cancella=False)
    tempi["grembiule"] = time.time() - t

# ---------- 4. treccia sulla spalla sinistra (tre ciocche intrecciate) ----------
if "treccia" in SCELTI:
    t = time.time()
    bvh = BVH
    testa = CO[vg("head")]; dietro = testa[:, 1].max()
    seno = centro("nipple").z if "nipple" in GI else clav_l.z - 0.15
    P = [Vector((0.035, dietro - 0.015, neck.z + 0.05)), Vector((0.075, dietro - 0.03, neck.z - 0.005)),
         Vector((clav_l.x + 0.035, neck.y - 0.03, clav_l.z + 0.035)), Vector((clav_l.x + 0.04, neck.y - 0.12, clav_l.z - 0.06)),
         Vector((clav_l.x + 0.04, neck.y - 0.15, seno - 0.02)), Vector((clav_l.x + 0.035, neck.y - 0.15, seno - 0.12))]
    def cr(p0, p1, p2, p3, s):
        return 0.5 * ((2 * p1) + (-p0 + p2) * s + (2 * p0 - 5 * p1 + 4 * p2 - p3) * s * s + (-p0 + 3 * p1 - 3 * p2 + p3) * s ** 3)
    Q = [P[0]] + P + [P[-1]]
    linea = [cr(Q[i], Q[i + 1], Q[i + 2], Q[i + 3], s / 20) for i in range(len(Q) - 3) for s in range(20)] + [P[-1]]
    for _ in range(3):   # spingi fuori dal corpo (+ spazio per veste e cuffia)
        for i, p in enumerate(linea):
            q, n, _, dist = bvh.find_nearest(p)
            if q is not None and ((p - q).dot(n) < 0.040):
                linea[i] = q + n * 0.040
        linea = [linea[0]] + [(linea[i - 1] + 2 * linea[i] + linea[i + 1]) / 4 for i in range(1, len(linea) - 1)] + [linea[-1]]
    lung = [0.0]
    for i in range(1, len(linea)): lung.append(lung[-1] + (linea[i] - linea[i - 1]).length)
    L = lung[-1]; N = 96
    def punto(s):
        for i in range(1, len(lung)):
            if lung[i] >= s:
                f = (s - lung[i - 1]) / max(1e-9, lung[i] - lung[i - 1]); return linea[i - 1].lerp(linea[i], f)
        return linea[-1]
    cs = [punto(L * k / N) for k in range(N + 1)]
    bm = bmesh.new(); uvl = bm.loops.layers.uv.new()
    T0 = (cs[1] - cs[0]).normalized(); fuori = (Vector((0.4, 0.2, 0)) if False else None)
    q0, n0, _, _ = bvh.find_nearest(cs[0]); B = (cs[0] - q0).normalized(); Nn = T0.cross(B).normalized()
    anelli = 6; passo = 0.055; w, dd, r0 = 0.014, 0.008, 0.0108
    for strand in range(3):
        fi = 2 * math.pi * strand / 3
        ring_prev = None
        Bk, Nk = B.copy(), Nn.copy()
        for k in range(N + 1):
            Tk = (cs[min(k + 1, N)] - cs[max(k - 1, 0)]).normalized()
            Bk = (Bk - Tk * Bk.dot(Tk)).normalized(); Nk = Tk.cross(Bk).normalized()   # trasporto parallelo
            s = L * k / N; th = 2 * math.pi * s / passo + fi
            coda = max(0.0, (s - (L - 0.06)) / 0.06)       # in fondo le ciocche si chiudono nel fiocco
            ww = w * (1 - 0.8 * coda); rr = r0 * (1 - 0.35 * coda) * (0.85 if k == 0 else 1.0)
            c = cs[k] + Nk * (ww * math.sin(th)) + Bk * (dd * (1 - coda) * math.sin(2 * th))
            ring = [bm.verts.new(c + (Nk * math.cos(2 * math.pi * j / anelli) + Bk * math.sin(2 * math.pi * j / anelli)) * rr) for j in range(anelli)]
            if ring_prev:
                for j in range(anelli):
                    f = bm.faces.new((ring_prev[j], ring_prev[(j + 1) % anelli], ring[(j + 1) % anelli], ring[j]))
                    for l, (u, v) in zip(f.loops, ((j / anelli, (k - 1) / 12), ((j + 1) / anelli, (k - 1) / 12), ((j + 1) / anelli, k / 12), (j / anelli, k / 12))):
                        l[uvl].uv = (u + strand / 3, v * 160 / 96)
            ring_prev = ring
    mesh = bpy.data.meshes.new("treccia"); bm.to_mesh(mesh); bm.free()
    o = bpy.data.objects.new("treccia", mesh); bpy.context.collection.objects.link(o)
    o.matrix_world = corpo.matrix_world.copy()
    vgr = o.vertex_groups.new(name="body"); vgr.add(list(range(len(mesh.vertices))), 1.0, "REPLACE")
    GeneralObjectProperties.set_value("object_type", "Clothes", entity_reference=o)
    controlla(o)
    scrivi(o, "borgo_treccia", "Treccia sulla spalla sinistra (tre ciocche)", "treccia_capelli.png", (0.20, 0.13, 0.08), 0, 0, 14, cancella=False, ciocche=True)
    tempi["treccia"] = time.time() - t

# file di lavoro della sartoria (corpo base + capi): nelle anteprime, fuori dal repository
LAVORO = Path(__file__).resolve().parents[2] / "anteprime" / "prova_persone" / "mpfb" / "sartoria"
LAVORO.mkdir(parents=True, exist_ok=True)
bpy.ops.wm.save_as_mainfile(filepath=str(LAVORO / "sartoria_capi.blend"))
print("TEMPI_CAPI", json.dumps({k: round(v, 1) for k, v in tempi.items()}))
