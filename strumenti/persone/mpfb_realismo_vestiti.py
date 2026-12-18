# Realismo dei vestiti di una persona MPFB (voce 1 del "passaggio di realismo"). Non tocca il borgo ne' il generatore.
# 1. simula la stoffa: le braccia scendono dalla posa di riposo di MPFB (a "A") alla posa ferma, la stoffa cade per
#    gravita' e si piega contro il corpo (e contro i capi sotto); i capi si simulano uno alla volta, dal piu' interno;
# 2. la forma generale della caduta (spostamento levigato) passa nella mesh del capo, riportata alla posa di riposo
#    (pelle inversa), cosi' nella posa ferma il capo ha la forma simulata;
# 3. le pieghe fini (stoffa simulata, suddivisa) si cuociono in una texture di rilievo (normal map, spazio tangente)
#    sulla mesh del capo, piu' l'occlusione (ombra nelle pieghe, sotto le braccia, sotto la cintura);
# 4. colore: tinta (come nell'esportazione) x ombra delle pieghe + usura ai bordi (stoffa schiarita e sporca),
#    polvere all'orlo e in basso, qualche macchia leggera.
# Salva un NUOVO .blend (quello di partenza non cambia) con le texture in <cartella>/textures/realismo/.
# Uso: blender -b <persona_mpfb.blend> --python-exit-code 1 --python mpfb_realismo_vestiti.py -- <out.blend> [px]
import bpy, bmesh, sys, os, json, heapq, time
import numpy as np
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree
sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from stoffe import tinta_di, tingi

a = sys.argv[sys.argv.index("--") + 1:]
OUT_BLEND = os.path.abspath(a[0])
PX = int(a[1]) if len(a) > 1 else 2048          # lato delle texture cotte (l'esportazione le riduce)
T_POSA, T_FINE = 30, 80                          # fotogramma in cui le braccia arrivano giu' e ultimo fotogramma
F_IDLE = 15                                      # fotogramma di Idle usato come posa (nel browser: 0,5 s)

# stoffe: massa (kg), rigidita' (trazione/compressione, taglio, flessione)
STOFFE = {
    "lana":         dict(massa=0.30, trazione=20, taglio=8, flessione=2.5),
    "lana_pesante": dict(massa=0.45, trazione=20, taglio=8, flessione=4.0),
    "lino":         dict(massa=0.15, trazione=15, taglio=5, flessione=0.6),
}
# capi da simulare, in ordine (dal piu' interno). perni: fasce di altezza (z a riposo, m) in cui la stoffa segue il
# corpo (cintura, vita, scollo, dentro gli stivali); parti_ferme: le parti staccate piu' piccole (cintura, fibbia,
# sottogola) seguono il corpo; dentro: capi gia' simulati contro cui urta
CAPI = {
    "popolano": [
        # forma=False: la mesh resta com'e' e le pieghe vanno solo nel rilievo (si spostano in media di 1 cm; la tunica
        # ha strati doppi a scollo, polsini e orlo e la cintura staccata, che con la forma nuova si bucherebbero)
        dict(chiave="viking_pants", stoffa="lana", sudd=1, perni=[(0.93, 9), (-9, 0.35)], forma=False),
        dict(chiave="viking_tunic", stoffa="lana", sudd=1, perni=[(0.90, 0.95), (1.40, 9)], parti_ferme=True,
             dentro=["viking_pants"], forma=False),
    ],
    "popolana": [
        # busto: la gamurra (mpfb_strati.py) ha il corpetto di lana tesa: dalla vita in su la stoffa resta ferma nella
        # forma costruita (braccia escluse: le maniche cadono come prima); libera, cadeva e si afflosciava sul seno
        dict(chiave="borgo_veste", stoffa="lana_pesante", sudd=2, perni=[(0.86, 0.95), (1.28, 9)], busto=(0.90, 9), autocoll=0.80),
        dict(chiave="borgo_grembiule", stoffa="lino", sudd=3, perni=[(0.88, 9)], parti_ferme=True, dentro=["borgo_veste"]),
        # forma="spinta": la forma resta quella costruita (cuffia gonfia sui capelli raccolti, fazzoletto incrociato),
        # si toglie solo dove buca i capi sotto; le pieghe della simulazione vanno nel rilievo (lasciata libera, la
        # cuffia si gonfiava come un sacco e lo scialle di prova scivolava su una spalla)
        dict(chiave="borgo_cuffia", stoffa="lino", sudd=1, perni=[(1.50, 9)], parti_ferme=True, dentro=["borgo_chignon"], forma="spinta"),
        # fazzoletto (da mpfb_strati.py, fase prima): fermo su collo e spalle e con le punte sotto la cintura
        dict(chiave="borgo_fazzoletto", stoffa="lino", sudd=2, perni=[(1.17, 9), (-9, 0.975)], dentro=["borgo_veste", "borgo_grembiule"], forma="spinta",
             infila="borgo_veste"),
    ],
}
RAMPA = 0.03                                     # i perni sfumano in 3 cm fuori dalla fascia
LEVIGA = 1                                       # giri di levigatura dello spostamento passato alla mesh
MARGINE_CORPO, MARGINE_CAPI = 0.001, 0.008     # distanza minima della stoffa dal corpo e dai capi sotto (m)
# (dal corpo si spinge fuori solo quello che ci sta dentro: con 4 mm si gonfiavano spalle e cuffia)
RIL_MIN = 0.40                                   # rilievo: sotto questa componente z (inclinazione > 66 gradi) e' un errore
BRACCIO_SFUMA = 0.15                             # busto fermo: a zero con questo peso sulle ossa del braccio (come mpfb_strati.py)
RIL_BUSTO = 0.55                                 # rilievo tolto sul busto fermo (lana spessa e tesa: niente pieghe fini)

t0 = time.time()
def log(*x): print("REALISMO %5.0fs" % (time.time() - t0), *x, flush=True)

sc = bpy.context.scene
vl = bpy.context.view_layer
rig = next(o for o in sc.objects if o.type == "ARMATURE" and o.name.endswith("_rig") and o.name != "UAL_rig")
nome = rig.name[:-4]
DIR_TEX = os.path.join(os.path.dirname(OUT_BLEND), "textures", "realismo")
os.makedirs(DIR_TEX, exist_ok=True)
bpy.ops.wm.save_as_mainfile(filepath=OUT_BLEND)   # da qui in poi i percorsi relativi sono rispetto al nuovo file
for o in sc.objects:   # lo scheletro UAL e i suoi figli non servono qui (restano nel file, nascosti)
    if o.name.startswith(("UAL", "Icosphere")) or (o.parent and o.parent.name == "UAL_rig"):
        o.hide_viewport = True; o.hide_render = True

def capo(chiave):
    return next((o for o in sc.objects if o.type == "MESH" and o.name.startswith(nome + ".") and chiave in o.name), None)
# (i capi che mancano nel file si saltano: per esempio il fazzoletto, che aggiunge mpfb_strati.py)
CAPI[nome] = [dict(C, dentro=[k for k in C.get("dentro", []) if capo(k)]) for C in CAPI[nome] if capo(C["chiave"])]
nascosti = {o.name: o.hide_render for o in sc.objects}   # si rimettono come prima alla fine

# ---------------------------------------------------------------- 0. UV unica per i capi con la stoffa a piastrelle
# I capi della sartoria hanno UV in metri (la stoffa si ripete: valori fino a ~10): per cuocere serve una UV unica
# 0-1. Si aggiunge "UVCotta" (proiezione intelligente, come nella sartoria) e diventa quella attiva e di render; alla
# fine la vecchia UV si toglie e la stoffa a piastrelle viene ricopiata (cotta) sulla UV unica.
PIASTRELLE = set()
for C in CAPI[nome]:
    o = capo(C["chiave"]); me = o.data
    uv = np.empty(len(me.loops) * 2); me.uv_layers.active.data.foreach_get("uv", uv)
    if uv.max() < 1.001 and uv.min() > -0.001: continue
    PIASTRELLE.add(C["chiave"])
    nuova = me.uv_layers.new(name="UVCotta"); me.uv_layers.active = nuova; nuova.active_render = True
    bpy.ops.object.select_all(action="DESELECT"); o.hide_set(False); o.select_set(True); vl.objects.active = o
    bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=1.15, island_margin=0.006, scale_to_bounds=False)
    bpy.ops.object.mode_set(mode="OBJECT")
    log("UV unica per", o.name, "(stoffa a piastrelle, UV fino a %.1f)" % uv.max())

# ---------------------------------------------------------------- 1. azione di simulazione: riposo -> posa ferma
az_orig = rig.animation_data.action
sc.frame_set(F_IDLE)
posa = {pb.name: (pb.location.copy(), pb.rotation_quaternion.copy(), pb.scale.copy()) for pb in rig.pose.bones}
az_sim = bpy.data.actions.new("SimPieghe")
rig.animation_data.action = az_sim
for pb in rig.pose.bones:
    pb.rotation_mode = "QUATERNION"
    for f, (l, q, s) in ((1, (Vector(), Matrix().to_quaternion(), Vector((1, 1, 1)))), (T_POSA, posa[pb.name]), (T_FINE, posa[pb.name])):
        pb.location, pb.rotation_quaternion, pb.scale = l, q, s
        for p in ("location", "rotation_quaternion", "scale"):
            pb.keyframe_insert(p, frame=f, group=pb.name)
sc.frame_start, sc.frame_end = 1, T_FINE

# ---------------------------------------------------------------- collisori: corpo intero, terreno
coll = bpy.data.collections.new("collisori"); sc.collection.children.link(coll)
def collisore(o, nome_c):
    c = o.copy(); c.data = o.data.copy(); c.name = nome_c
    coll.objects.link(c)
    for m in list(c.modifiers):
        if m.type in ("SUBSURF", "CLOTH") or (m.type == "MASK" and m.name == "Hide base mesh"): c.modifiers.remove(m)
    cm = c.modifiers.new("Collisione", "COLLISION")
    c.collision.thickness_outer = 0.004; c.collision.cloth_friction = 8.0; c.collision.damping = 0.8
    c.hide_render = True
    return c
corpo = collisore(bpy.data.objects[nome], "coll_corpo")          # corpo base (nascosto nel file) senza aiutanti
bpy.ops.mesh.primitive_plane_add(size=4, location=(0, 0, 0)); terra = bpy.context.active_object; terra.name = "coll_terra"
for c in terra.users_collection: c.objects.unlink(terra)
coll.objects.link(terra); terra.modifiers.new("Collisione", "COLLISION"); terra.hide_render = True

# ---------------------------------------------------------------- utilita' di mesh
def coords(me):
    v = np.empty(len(me.vertices) * 3, np.float64); me.vertices.foreach_get("co", v); return v.reshape(-1, 3)

def valutata(o):
    dg = bpy.context.evaluated_depsgraph_get(); ev = o.evaluated_get(dg)
    me = ev.to_mesh(); M = np.array(ev.matrix_world)
    v = coords(me); ev.to_mesh_clear()
    return v @ M[:3, :3].T + M[:3, 3]           # coordinate mondo

def vicini(me):
    n = len(me.vertices); adj = [[] for _ in range(n)]
    for e in me.edges:
        i, j = e.vertices; adj[i].append(j); adj[j].append(i)
    return adj

def leviga(campo, adj, giri=3, k=0.5):
    for _ in range(giri):
        m = np.array([campo[a].mean(0) if a else campo[i] for i, a in enumerate(adj)])
        campo = campo + k * (m - campo)
    return campo

def parti(me):
    adj = vicini(me); n = len(me.vertices); lab = -np.ones(n, int); k = 0
    for s in range(n):
        if lab[s] >= 0: continue
        pila = [s]; lab[s] = k
        while pila:
            x = pila.pop()
            for y in adj[x]:
                if lab[y] < 0: lab[y] = k; pila.append(y)
        k += 1
    return lab

def matrici_pelle(o):
    """Per ogni vertice la matrice 4x4 della deformazione dello scheletro (spazio dell'oggetto), come il modificatore."""
    me = o.data; n = len(me.vertices)
    arm = next(m for m in o.modifiers if m.type == "ARMATURE")
    assert not arm.use_deform_preserve_volume
    Mo = np.array(o.matrix_world); Mr = np.array(rig.matrix_world)
    da = np.linalg.inv(Mr) @ Mo; a_o = np.linalg.inv(da)
    ossa = {}
    for g in o.vertex_groups:
        pb = rig.pose.bones.get(g.name)
        if pb and pb.bone.use_deform:
            ossa[g.index] = a_o @ np.array(pb.matrix @ pb.bone.matrix_local.inverted()) @ da
    S = np.zeros((n, 4, 4)); W = np.zeros(n)
    for v in me.vertices:
        for g in v.groups:
            if g.group in ossa and g.weight > 0:
                S[v.index] += g.weight * ossa[g.group]; W[v.index] += g.weight
    nul = W < 1e-4
    S[~nul] /= W[~nul, None, None]; S[nul] = np.eye(4)
    return S

# ---------------------------------------------------------------- 2. simulazione, un capo alla volta
fatti = {}
riepilogo = {}
for C in CAPI[nome]:
    o = capo(C["chiave"]); me = o.data; n = len(me.vertices)
    log("simulo", o.name, n, "vertici")
    sc.frame_set(1)
    # perni (fasce di altezza a riposo) e parti staccate ferme
    z = coords(me)[:, 2]
    w = np.zeros(n)
    for lo, hi in C["perni"]:
        d = np.maximum(lo - z, z - hi)
        w = np.maximum(w, np.clip(1 - d / RAMPA, 0, 1))
    if C.get("busto"):
        lo, hi = C["busto"]
        ids = {g.index for g in o.vertex_groups if g.name.startswith(("upperarm", "lowerarm", "hand", "thumb", "index", "middle", "ring", "pinky"))}
        wb = np.array([sum(g.weight for g in v.groups if g.group in ids) for v in me.vertices])
        # (come il corpetto in mpfb_strati.py: fermo solo a 5 cm dalla manica, sfumato da 2; fermo fino al giro manica,
        # la manica si appiattiva in strisce)
        P0 = coords(me); kd = KDTree(int((wb > 0.3).sum()))
        for k, i in enumerate(np.nonzero(wb > 0.3)[0]): kd.insert(P0[i], k)
        kd.balance()
        dm = np.array([kd.find(P0[i])[2] for i in range(n)])
        d = np.maximum(lo - z, z - hi)
        # (sul peso del braccio una sfumatura: con il taglio "wb < 0,05" un vertice fermo stava accanto a uno libero,
        # a 13 mm, e la stoffa libera si pizzicava fra quelli fermi: la tacca scura sul fianco del seno in R)
        wbu = np.clip(1 - d / RAMPA, 0, 1) * np.clip((dm - 0.02) / 0.03, 0, 1) * np.clip(1 - wb / BRACCIO_SFUMA, 0, 1)
        w = np.maximum(w, wbu)
        # il peso del busto viaggia con la mesh (attributo: la suddivisione lo interpola) fino alla cottura del rilievo
        at = me.attributes.get("busto_fermo") or me.attributes.new("busto_fermo", "FLOAT", "POINT")
        at.data.foreach_set("value", wbu.astype(np.float32))
        log("  busto fermo: %d vertici" % int((w > 0.5).sum()))
    lab = parti(me)
    if C.get("parti_ferme"):
        grande = np.bincount(lab).argmax(); w[lab != grande] = 1.0
    g = o.vertex_groups.get("perno") or o.vertex_groups.new(name="perno")
    for i in range(n): g.add([i], float(w[i]), "REPLACE")
    if C.get("autocoll"):
        ga = o.vertex_groups.get("autocoll") or o.vertex_groups.new(name="autocoll")
        for i in np.nonzero(z < C["autocoll"])[0]: ga.add([int(i)], 1.0, "REPLACE")
    # collisori di questo capo: corpo, terra, capi interni (gia' simulati, solo scheletro)
    tmp = [collisore(capo(k), "coll_" + k) for k in C.get("dentro", [])]
    sub = next(m for m in o.modifiers if m.type == "SUBSURF")
    liv_orig = (sub.levels, sub.render_levels); sub.levels = sub.render_levels = C["sudd"]
    cl = o.modifiers.new("Stoffa", "CLOTH"); s = cl.settings; st = STOFFE[C["stoffa"]]
    s.quality = 10; s.mass = st["massa"]; s.air_damping = 1.0
    s.tension_stiffness = s.compression_stiffness = st["trazione"]; s.shear_stiffness = st["taglio"]
    s.bending_stiffness = st["flessione"]
    s.vertex_group_mass = "perno"; s.pin_stiffness = 1.0
    cs = cl.collision_settings; cs.collision_quality = 5; cs.distance_min = 0.004; cs.collection = coll
    cs.use_self_collision = bool(C.get("autocoll"))
    if cs.use_self_collision: cs.self_distance_min = 0.002; cs.vertex_group_self_collisions = "autocoll"
    cl.point_cache.frame_start, cl.point_cache.frame_end = 1, T_FINE
    for f in range(1, T_FINE + 1): sc.frame_set(f)
    alto_v = valutata(o)                                         # stoffa simulata (suddivisa)
    dg = bpy.context.evaluated_depsgraph_get()
    alto_me = bpy.data.meshes.new_from_object(o.evaluated_get(dg))
    alto = bpy.data.objects.new("alto_" + C["chiave"], alto_me); alto.matrix_world = o.matrix_world
    sc.collection.objects.link(alto); alto.hide_render = True; alto.hide_viewport = True
    cl.show_viewport = False
    senza_v = valutata(o)                                        # stessa suddivisione, senza stoffa
    sub.show_viewport = False
    basso_v = valutata(o)                                        # mesh del capo in posa ferma (solo scheletro)
    sub.show_viewport = True
    # i primi n vertici della mesh suddivisa sono i vertici originali (controllo: devono stare vicini)
    scarto = np.linalg.norm(senza_v[:n] - basso_v, axis=1)
    log("  controllo suddivisione: scarto medio %.4f max %.4f m" % (scarto.mean(), scarto.max()))
    # (con due livelli di suddivisione su una mesh grossolana i vertici si spostano di piu': conta la media)
    assert scarto.mean() < 0.01 and scarto.max() < 0.08, "ordine dei vertici della suddivisione inatteso"
    spost = alto_v[:n] - senza_v[:n]
    spost = leviga(spost, vicini(me), giri=LEVIGA)               # la forma generale; le pieghe fini vanno nel rilievo
    # la stoffa non deve entrare nel corpo ne' nei capi sotto (la mesh del capo e' piu' grossolana della simulazione)
    # (la spinta si allarga ai vicini, cosi' gli strati doppi - risvolto dello scollo, orlo - si spostano insieme e lo
    # strato interno non buca quello esterno)
    nuovo = basso_v + spost if C.get("forma", True) != "spinta" else basso_v.copy()
    adj_c = vicini(me)
    def allarga(P, giri=4, cala=0.85):
        for _ in range(giri):
            m = np.linalg.norm(P, axis=1); Q = P.copy()
            for i, a in enumerate(adj_c):
                if not a: continue
                j = a[int(np.argmax(m[a]))]
                if m[j] * cala > m[i]: Q[i] = P[j] * cala
            P = Q
        return P
    # gamurra: le bande del fazzoletto che davanti scendono nello scollo restano sotto il corpetto (mpfb_strati.py,
    # fase dopo, le infila a 3 mm sotto la veste). Spinte fuori, con il corpetto teso (fino a 5 cm sopra il corpo)
    # si aprivano a vela davanti al petto (versione S, prima prova)
    infila = None
    if C.get("infila") and capo(C["infila"]) is not None and capo(C["infila"]).get("gamurra"):
        z_sp = (rig.matrix_world @ rig.data.bones["neck_01"].head_local).z - 0.02
        infila = (tmp[C["dentro"].index(C["infila"])], (basso_v[:, 1] < -0.02) & (basso_v[:, 2] < z_sp))
    for c, marg in [(corpo, MARGINE_CORPO)] + [(t, MARGINE_CAPI) for t in tmp]:
        ev = c.evaluated_get(bpy.context.evaluated_depsgraph_get()); mc = ev.to_mesh(); Mc = ev.matrix_world
        bvh = BVHTree.FromPolygons([Mc @ v.co for v in mc.vertices], [tuple(q.vertices) for q in mc.polygons])
        ev.to_mesh_clear(); spinti = 0; P = np.zeros((n, 3)); lasciati = 0
        for i in range(n):
            q, nr, _, _ = bvh.find_nearest(Vector(nuovo[i]))
            if q is None: continue
            d = (Vector(nuovo[i]) - q).dot(nr)
            if infila and c is infila[0] and infila[1][i] and d < 0: lasciati += 1; continue
            if d < marg and d > -0.05:
                P[i] = (marg - d) * np.array(nr); spinti += 1
        nuovo += allarga(P) if c is not corpo else P   # dal corpo niente allargamento (squadrava le spalle della veste)
        log("  spinti fuori da %s: %d vertici" % (c.name, spinti) + (" (%d lasciati sotto, nello scollo)" % lasciati if lasciati else ""))
    spost = nuovo - basso_v
    # le parti staccate ferme (cintura, fibbia, sottogola) si spostano come la stoffa vicina, se no restano fuori o dentro
    if C.get("parti_ferme"):
        principale = lab == np.bincount(lab).argmax(); ip = np.nonzero(principale)[0]
        kd = KDTree(len(ip))
        for k, i in enumerate(ip): kd.insert(basso_v[i], k)
        kd.balance()
        for i in np.nonzero(~principale)[0]: spost[i] = spost[ip[kd.find(basso_v[i])[1]]]
    dist = np.linalg.norm(spost, axis=1)
    log("  spostamento della stoffa: medio %.3f, 95%% %.3f, max %.3f m" % (dist.mean(), np.percentile(dist, 95), dist.max()))
    if not C.get("forma", True): spost[:] = 0; log("  forma del capo invariata: le pieghe solo nel rilievo")
    # pelle inversa: nuova forma a riposo tale che lo scheletro (in posa ferma) la porti sulla forma simulata
    S = matrici_pelle(o)
    Mo = np.array(o.matrix_world); Mi = np.linalg.inv(Mo)
    p_ogg = (basso_v + spost) @ Mi[:3, :3].T + Mi[:3, 3]
    ph = np.c_[p_ogg, np.ones(n)]
    riposo = np.einsum("nij,nj->ni", np.linalg.inv(S), ph)[:, :3]
    # controllo della pelle: la vecchia forma a riposo deve tornare in posa sulla mesh valutata
    vecchio = np.einsum("nij,nj->ni", S, np.c_[coords(me), np.ones(n)])[:, :3] @ Mo[:3, :3].T + Mo[:3, 3]
    log("  controllo pelle: errore max %.5f m" % np.abs(vecchio - basso_v).max())
    me.vertices.foreach_set("co", riposo.ravel()); me.update()
    o.modifiers.remove(cl); sub.levels, sub.render_levels = liv_orig
    for c in tmp: bpy.data.objects.remove(c, do_unlink=True)
    fatti[C["chiave"]] = alto
    riepilogo[C["chiave"]] = {"vertici": n, "spost_medio_cm": round(100 * dist.mean(), 1), "spost_max_cm": round(100 * dist.max(), 1)}
log("simulazione finita")

# ---------------------------------------------------------------- 3. cottura: rilievo, ombra, maschere di sporco
sc.frame_set(T_FINE)
try: sc.render.engine = "CYCLES"
except TypeError as e: log("motore", e)
sc.cycles.device = "CPU"; sc.cycles.samples = 48
bk = sc.render.bake; bk.margin = 8; bk.use_clear = True

def nuova_img(nome_i, px, dati=True):
    i = bpy.data.images.get(nome_i)
    if i: bpy.data.images.remove(i)
    i = bpy.data.images.new(nome_i, px, px, alpha=False, float_buffer=dati)
    if dati: i.colorspace_settings.name = "Non-Color"
    return i

def cuoci(ogg, tipo, img, **kw):
    m = bpy.data.materials.new("cuoci"); m.use_nodes = True; nt = m.node_tree
    if kw.get("campiona"):   # (immagine, uv): la stoffa a piastrelle letta con la sua UV, emessa com'e'
        src, uvn = kw["campiona"]
        for nd in list(nt.nodes):
            if nd.type == "BSDF_PRINCIPLED": nt.nodes.remove(nd)
        um = nt.nodes.new("ShaderNodeUVMap"); um.uv_map = uvn
        tx = nt.nodes.new("ShaderNodeTexImage"); tx.image = src; tx.extension = "REPEAT"
        em = nt.nodes.new("ShaderNodeEmission")
        nt.links.new(um.outputs["UV"], tx.inputs["Vector"]); nt.links.new(tx.outputs["Color"], em.inputs["Color"])
        nt.links.new(em.outputs["Emission"], next(nd for nd in nt.nodes if nd.type == "OUTPUT_MATERIAL").inputs["Surface"])
    if kw.get("attributo"):
        for nd in list(nt.nodes):
            if nd.type == "BSDF_PRINCIPLED": nt.nodes.remove(nd)
        at = nt.nodes.new("ShaderNodeAttribute"); at.attribute_name = kw["attributo"]
        em = nt.nodes.new("ShaderNodeEmission")
        nt.links.new(at.outputs["Color"], em.inputs["Color"])
        nt.links.new(em.outputs["Emission"], next(nd for nd in nt.nodes if nd.type == "OUTPUT_MATERIAL").inputs["Surface"])
    ti = nt.nodes.new("ShaderNodeTexImage"); ti.image = img; nt.nodes.active = ti
    ogg.data.materials.clear(); ogg.data.materials.append(m)
    bpy.ops.object.select_all(action="DESELECT")
    ogg.hide_set(False); ogg.hide_viewport = False; ogg.hide_render = False; ogg.select_set(True)
    vl.objects.active = ogg
    bpy.ops.object.bake(type=tipo, use_selected_to_active=False, margin=8, use_clear=True)
    bpy.data.materials.remove(m)

def rilievo_per_angolo(alto_me, liscio_me):
    """normale della stoffa simulata (alto) nello spazio tangente della superficie liscia, per ogni angolo di faccia.
    alto e liscio sono la stessa mesh suddivisa (stessi vertici, angoli e UV): niente raggi, niente errori agli orli"""
    nl = len(liscio_me.loops)
    vi_a = np.empty(nl, np.int64); alto_me.loops.foreach_get("vertex_index", vi_a)
    vi_l = np.empty(nl, np.int64); liscio_me.loops.foreach_get("vertex_index", vi_l)
    assert len(alto_me.loops) == nl and (vi_a == vi_l).all(), "alto e liscio con topologia diversa"
    liscio_me.calc_tangents(uvmap=next((u.name for u in liscio_me.uv_layers if u.active_render), liscio_me.uv_layers.active.name))
    T = np.empty(nl * 3); liscio_me.loops.foreach_get("tangent", T); T = T.reshape(-1, 3)
    N = np.empty(nl * 3); liscio_me.loops.foreach_get("normal", N); N = N.reshape(-1, 3)
    sg = np.empty(nl); liscio_me.loops.foreach_get("bitangent_sign", sg)
    B = sg[:, None] * np.cross(N, T)
    vn = np.empty(len(alto_me.vertices) * 3); alto_me.vertex_normals.foreach_get("vector", vn)
    Nh = vn.reshape(-1, 3)[vi_a]
    x = np.c_[(Nh * T).sum(1), (Nh * B).sum(1), (Nh * N).sum(1)]
    x /= np.linalg.norm(x, axis=1, keepdims=True) + 1e-9
    return x

def pixel(img):
    w, h = img.size; p = np.empty(w * h * 4, np.float32); img.pixels.foreach_get(p); return p.reshape(h, w, 4)

def rumore(h, w, cella, seme):
    """rumore liscio (interpolazione bilineare di una griglia casuale), valori 0..1"""
    r = np.random.default_rng(seme).random((h // cella + 2, w // cella + 2)).astype(np.float32)
    y = np.arange(h) / cella; x = np.arange(w) / cella
    y0 = y.astype(int); x0 = x.astype(int); fy = (y - y0)[:, None]; fx = (x - x0)[None, :]
    fy = fy * fy * (3 - 2 * fy); fx = fx * fx * (3 - 2 * fx)
    a = r[y0][:, x0]; b = r[y0][:, x0 + 1]; c = r[y0 + 1][:, x0]; d = r[y0 + 1][:, x0 + 1]
    return (a * (1 - fx) + b * fx) * (1 - fy) + (c * (1 - fx) + d * fx) * fy

def ingrandisci(p, n):
    """interpolazione bilineare di p (h, w, c) a n x n"""
    h, w = p.shape[:2]
    if (h, w) == (n, n): return p
    y = (np.arange(n) + 0.5) * h / n - 0.5; x = (np.arange(n) + 0.5) * w / n - 0.5
    y0 = np.clip(np.floor(y).astype(int), 0, h - 2); x0 = np.clip(np.floor(x).astype(int), 0, w - 2)
    fy = np.clip(y - y0, 0, 1)[:, None, None]; fx = np.clip(x - x0, 0, 1)[None, :, None]
    a = p[y0][:, x0]; b = p[y0][:, x0 + 1]; c = p[y0 + 1][:, x0]; d = p[y0 + 1][:, x0 + 1]
    return (a * (1 - fx) + b * fx) * (1 - fy) + (c * (1 - fx) + d * fx) * fy

def sfoca(p, giri=1):
    for _ in range(giri):
        q = np.pad(p, ((1, 1), (1, 1), (0, 0)), mode="edge")
        p = (q[:-2, 1:-1] + q[2:, 1:-1] + q[1:-1, :-2] + q[1:-1, 2:] + 2 * q[1:-1, 1:-1]) / 6
    return p

def riempi(campo, valido, giri=12, resto=None):
    """i pixel non validi prendono la media dei vicini validi, a cerchi successivi; quelli rimasti valgono `resto`"""
    campo = campo.copy(); campo[~valido] = 0
    peso = valido.astype(np.float32)[..., None]
    for _ in range(giri):
        q = np.pad(campo * peso, ((1, 1), (1, 1), (0, 0))); qp = np.pad(peso, ((1, 1), (1, 1), (0, 0)))
        som = q[:-2, 1:-1] + q[2:, 1:-1] + q[1:-1, :-2] + q[1:-1, 2:]
        cnt = qp[:-2, 1:-1] + qp[2:, 1:-1] + qp[1:-1, :-2] + qp[1:-1, 2:]
        nuovi = (peso[..., 0] == 0) & (cnt[..., 0] > 0)
        campo[nuovi] = som[nuovi] / cnt[nuovi]; peso[nuovi] = 1
    if resto is not None: campo[peso[..., 0] == 0] = resto
    return campo

def frattale(h, w, seme, celle=(96, 32, 8)):
    t = sum(rumore(h, w, c, seme + i) * (0.5 ** i) for i, c in enumerate(celle))
    return t / sum(0.5 ** i for i in range(len(celle)))

# figure visibili per l'ombra: corpo intero (collisore) e capi; niente capelli, barba, stivali, terra
for x in sc.objects:
    if x.type == "MESH" and x.name.startswith(nome):
        x.hide_render = not any(x.name.startswith(nome + ".") and C["chiave"] in x.name for C in CAPI[nome])
corpo.hide_render = False; terra.hide_render = True
corpo.modifiers["Collisione"].show_render = False
sc.world = sc.world or bpy.data.worlds.new("mondo")
sc.world.light_settings.distance = 0.15          # ombra solo da vicino (pieghe, ascelle, cintura)
for x in fatti.values():
    for p in x.data.polygons: p.use_smooth = True

for C in CAPI[nome]:
    o = capo(C["chiave"]); alto = fatti[C["chiave"]]
    log("cuocio", o.name)
    chiave = C["chiave"]
    sub = next(m for m in o.modifiers if m.type == "SUBSURF"); liv = sub.levels
    sub.levels = C["sudd"]                                       # liscio: come l'alto, ma senza le pieghe fini
    dg = bpy.context.evaluated_depsgraph_get()
    liscio = bpy.data.objects.new("liscio_" + chiave, bpy.data.meshes.new_from_object(o.evaluated_get(dg)))
    sub.levels = liv; sub.show_viewport = False                  # basso: la mesh del capo in posa ferma
    dg = bpy.context.evaluated_depsgraph_get()
    basso = bpy.data.objects.new("basso_" + chiave, bpy.data.meshes.new_from_object(o.evaluated_get(dg)))
    sub.show_viewport = True
    for x in (liscio, basso):
        x.matrix_world = o.matrix_world; sc.collection.objects.link(x)
        for p in x.data.polygons: p.use_smooth = True
    for x in (liscio, basso, alto):   # si cuoce sulla UV unica (se c'e')
        u = x.data.uv_layers.get("UVCotta")
        if u: x.data.uv_layers.active = u; u.active_render = True
    # basso, liscio e il capo vero non devono fare ombra durante la cottura (stanno quasi dove sta la stoffa alta)
    for x in (basso, liscio, o):
        x.visible_diffuse = x.visible_glossy = x.visible_shadow = x.visible_transmission = False
    alto.hide_render = False
    # rilievo (normal map, spazio tangente), calcolato per angolo e steso sulla texture con le UV
    ril = rilievo_per_angolo(alto.data, liscio.data)
    ab = liscio.data.attributes.get("busto_fermo")
    if C.get("busto"):
        if ab is None: log("  ATTENZIONE: manca l'attributo busto_fermo sul liscio, rilievo del busto non ridotto")
        else:
            # busto fermo (corpetto di lana tesa): le pieghe fini della simulazione li' non ci sono, il rilievo si riduce
            wv = np.empty(len(liscio.data.vertices), np.float32); ab.data.foreach_get("value", wv)
            vi = np.empty(len(liscio.data.loops), np.int64); liscio.data.loops.foreach_get("vertex_index", vi)
            k = (RIL_BUSTO * np.clip(wv[vi], 0, 1))[:, None]
            ril = ril * (1 - k) + np.array([0.0, 0.0, 1.0]) * k
            ril /= np.linalg.norm(ril, axis=1, keepdims=True) + 1e-9
            log("  rilievo del busto fermo ridotto: %d angoli (peso medio %.2f)" % (int((k[:, 0] > 0.05).sum()), float(k[k > 0.05].mean() / RIL_BUSTO) if (k > 0.05).any() else 0))
    at = liscio.data.color_attributes.new("rilievo", "FLOAT_COLOR", "CORNER")
    at.data.foreach_set("color", np.c_[ril * 0.5 + 0.5, np.ones(len(ril))].astype(np.float32).ravel())
    i_ril = nuova_img(f"{nome}_{chiave}_rilievo", PX)
    cuoci(liscio, "EMIT", i_ril, attributo="rilievo")
    # occlusione (ombra nelle pieghe e sotto braccia e cintura) sulla stoffa simulata; meta' risoluzione: e' morbida
    # (gli altri capi restano fuori: dove la stoffa li attraversa darebbero macchie nere; conta il corpo e il capo stesso)
    altri = [capo(K["chiave"]) for K in CAPI[nome] if K["chiave"] != chiave]
    for x in altri: x.hide_render = True
    i_ao = nuova_img(f"{nome}_{chiave}_ombra", PX // 2)
    cuoci(alto, "AO", i_ao)
    # ombra del solo corpo: sul liscio (che non fa ombra a se stesso), con la stoffa simulata nascosta
    i_aoc = nuova_img(f"{nome}_{chiave}_ombra_corpo", PX // 2)
    alto.hide_render = True
    cuoci(liscio, "AO", i_aoc)
    alto.hide_render = False
    for x in altri: x.hide_render = False
    # maschere per vertice: R usura ai bordi, G polvere in basso, B orlo (bordo piu' basso)
    me = basso.data; nv = len(me.vertices); P = coords(me) @ np.array(basso.matrix_world)[:3, :3].T + np.array(basso.matrix_world)[:3, 3]
    bm = bmesh.new(); bm.from_mesh(me); bm.verts.ensure_lookup_table()
    perno = np.zeros(nv)
    gi = o.vertex_groups["perno"].index
    for v in o.data.vertices:
        for g in v.groups:
            if g.group == gi: perno[v.index] = g.weight
    # bordi consumati: solo i bordi lunghi (orlo, polsini, scollo: anelli di bordo oltre 25 cm), non i forellini
    # interni della mesh (passanti della cintura e simili), e non dove il capo e' tenuto fermo
    lati = [e for e in bm.edges if e.is_boundary]; anello = {}; lung = []
    for e0 in lati:
        if e0.index in anello: continue
        k = len(lung); pila = [e0]; anello[e0.index] = k; tot = 0.0
        while pila:
            e = pila.pop(); tot += e.calc_length()
            for v in e.verts:
                for f in v.link_edges:
                    if f.is_boundary and f.index not in anello: anello[f.index] = k; pila.append(f)
        lung.append(tot)
    lunghi = {v.index for e in lati if lung[anello[e.index]] > 0.25 for v in e.verts}
    sorg = [i for i in lunghi if perno[i] < 0.5]
    dist = np.full(nv, 9.0); coda = [(0.0, i) for i in sorg]
    for i in sorg: dist[i] = 0.0
    while coda:
        d, i = heapq.heappop(coda)
        if d > dist[i] or d > 0.2: continue
        for e in bm.verts[i].link_edges:
            j = e.other_vert(bm.verts[i]).index; nd = d + e.calc_length()
            if nd < dist[j]: dist[j] = nd; heapq.heappush(coda, (nd, j))
    bm.free()
    usura = np.exp(-dist / 0.025)
    zmin = P[:, 2].min()
    polvere = np.clip((0.45 - P[:, 2]) / 0.40, 0, 1) ** 1.5
    orlo = usura * np.clip((zmin + 0.12 - P[:, 2]) / 0.12, 0, 1)
    at = me.color_attributes.new("sporco", "FLOAT_COLOR", "POINT")
    at.data.foreach_set("color", np.c_[usura, polvere, orlo, np.ones(nv)].astype(np.float32).ravel())
    i_msk = nuova_img(f"{nome}_{chiave}_maschere", PX // 2)
    cuoci(basso, "EMIT", i_msk, attributo="sporco")
    # pulizia del rilievo: inclinazioni impossibili (stoffa compenetrata) tornano piatte, con passaggio sfumato;
    # poi una leggera sfocatura
    # (validi: vettori di lunghezza 1 e inclinazione possibile; gli altri, compresi bordi e sfondo, si riempiono dai
    # vicini validi, poi piatto; niente sfocatura che mescoli lo sfondo coi bordi delle isole)
    ril = pixel(i_ril)[..., :3] * 2 - 1
    lung = np.linalg.norm(ril, axis=2)
    isola = (lung > 0.5) & (lung < 1.3)   # (lo sfondo nero vale (-1,-1,-1), lunghezza 1,73)
    # (fra gli angoli i vettori si interpolano, quindi dentro i triangoli sono un po' piu' corti di 1)
    valido = (lung > 0.7) & (lung < 1.2) & (ril[..., 2] > RIL_MIN * lung)
    ril = riempi(ril, valido, 12, (0, 0, 1))
    ril /= np.linalg.norm(ril, axis=2, keepdims=True) + 1e-6
    pr = pixel(i_ril); pr[..., :3] = ril * 0.5 + 0.5; i_ril.pixels.foreach_set(pr.ravel())
    log("  rilievo: %.2f%% dei pixel delle isole riempiti dai vicini" % (100 * (isola & ~valido).sum() / max(1, isola.sum())))
    for x in (basso, o):
        x.visible_diffuse = x.visible_glossy = x.visible_shadow = x.visible_transmission = True

    # ------------------------------------------------ 4. colore: tinta x ombra + usura + polvere + macchie
    mat = o.active_material; nt = mat.node_tree
    bsdf = next(nd for nd in nt.nodes if nd.type == "BSDF_PRINCIPLED")
    n_col = next(l.from_node for l in nt.links if l.to_socket == bsdf.inputs["Base Color"])
    src = n_col.image
    if chiave in PIASTRELLE:   # stoffa a piastrelle ricopiata sulla UV unica (cottura lineare -> sRGB come i PNG)
        i_st = nuova_img(f"{nome}_{chiave}_stoffa", PX)
        cuoci(basso, "EMIT", i_st, campiona=(src, next(u.name for u in o.data.uv_layers if u.name != "UVCotta")))
        lin = np.clip(pixel(i_st), 0, 1); bpy.data.images.remove(i_st)
        base = np.where(lin <= 0.0031308, 12.92 * lin, 1.055 * lin ** (1 / 2.4) - 0.055).astype(np.float32)
        base[..., 3] = 1.0
    else:
        base = pixel(src).copy()
    t = tinta_di(mat.name)
    if t: base = tingi(base, t)
    sh, sw = base.shape[:2]
    tmp = bpy.data.images.new("tmp_base", sw, sh, alpha=True); tmp.pixels.foreach_set(base.ravel())
    if (sw, sh) != (PX, PX): tmp.scale(PX, PX)
    base = pixel(tmp); bpy.data.images.remove(tmp)
    def grande(img): return ingrandisci(pixel(img), PX)   # (la copia di un'immagine generata riparte vuota)
    # ombra = ombra del corpo x ombra della stoffa su se stessa (rapporto fra le due cotture). Dove la stoffa si fa
    # troppa ombra da sola (sotto 0,6: strati che si incrociano, lembi sovrapposti, cintura) e' un errore della
    # simulazione, non una piega: si riempie dai vicini, con un margine di 2 pixel
    ao_t = pixel(i_ao)[..., :1]; ao_c = pixel(i_aoc)[..., :1]; bpy.data.images.remove(i_aoc)
    # (anche l'ombra del corpo sotto 0,35 e' un errore: la forma originale del capo sta dentro il corpo intero, dove nel
    # modello il corpo e' nascosto, per esempio la tunica dietro sotto la cintura)
    se = np.clip(ao_t / np.maximum(ao_c, 0.05), 0, 1)
    buono = (se[..., 0] > 0.6) & (ao_c[..., 0] > 0.35)
    for _ in range(2):
        buono = buono & np.roll(buono, 1, 0) & np.roll(buono, -1, 0) & np.roll(buono, 1, 1) & np.roll(buono, -1, 1)
    ao = riempi(np.clip(ao_c, 0, 1) * se, buono, 64, 1.0)
    # lo stesso errore nel rilievo: dove la stoffa si pizzica (per esempio sotto il bordo della striscia del fazzoletto
    # sui busti piu' pieni) la normal map piega di colpo e nel sito si vede una tacca scura. Li' il rilievo si
    # appiattisce, con un passaggio sfumato; fuori dalle isole della texture non si tocca niente
    dentro = (ao_c[..., 0] > 0.02) | (ao_t[..., 0] > 0.02)
    errore = (dentro & ~buono).astype(np.float32)[..., None]
    if errore.any():
        w_err = np.clip(sfoca(ingrandisci(errore, PX), 3)[..., 0] * 1.6, 0, 1)[..., None]
        rp = pixel(i_ril); piatto = np.array([0.5, 0.5, 1.0], np.float32)
        rp[..., :3] = rp[..., :3] * (1 - w_err) + piatto * w_err
        i_ril.pixels.foreach_set(rp.ravel())
        riepilogo[chiave]["rilievo_appiattito_px"] = int((w_err[..., 0] > 0.5).sum())
    ao = sfoca(ingrandisci(ao, PX), 2)[..., 0]; msk = grande(i_msk)
    h = w = PX
    n1 = frattale(h, w, 11); n2 = frattale(h, w, 23, (48, 16, 4)); n3 = frattale(h, w, 37); n4 = frattale(h, w, 51, (160, 64))
    col = base[..., :3]
    col *= (0.40 + 0.60 * np.clip(ao, 0, 1))[..., None]                         # ombra nelle pieghe (0,5 -> 0,7)
    us = np.clip(msk[..., 0] * (0.55 + 0.9 * (n1 - 0.5) + 0.45), 0, 1)
    grigio = (col @ np.array([0.2126, 0.7152, 0.0722], np.float32))[..., None]
    col = col * (1 - 0.18 * us[..., None]) + 0.18 * us[..., None] * np.clip(grigio * 1.15 + 0.03, 0, 1)   # fili sbiaditi
    col *= (1 - 0.22 * us * n2)[..., None]                                      # sudicio sui bordi
    pv = np.clip(msk[..., 1] * (0.35 + 0.9 * n3) + 0.7 * msk[..., 2] * n2, 0, 1)
    terra_c = np.array([0.47, 0.41, 0.33], np.float32)
    col = col * (1 - 0.55 * pv[..., None]) + 0.55 * pv[..., None] * terra_c * (0.85 + 0.3 * n1[..., None])
    col *= (1 - 0.07 * np.clip((n4 - 0.62) * 6, 0, 1))[..., None]               # macchie leggere
    base[..., :3] = np.clip(col, 0, 1)
    i_col = bpy.data.images.new(f"{nome}_{chiave}_colore", PX, PX, alpha=True)
    i_col.pixels.foreach_set(base.ravel())
    for img, nome_f in ((i_col, f"{nome}_{chiave}_colore.png"), (i_ril, f"{nome}_{chiave}_rilievo.png")):
        img.filepath_raw = os.path.join(DIR_TEX, nome_f); img.file_format = "PNG"; img.save()
    for img, nome_f in ((i_ao, "ombra"), (i_msk, "maschere")):   # di controllo
        img.filepath_raw = os.path.join(DIR_TEX, f"{nome}_{chiave}_{nome_f}.png"); img.file_format = "PNG"; img.save()
    # le due texture usate si ricaricano dal file (percorso relativo al .blend)
    def da_file(img):
        f = img.filepath_raw; nuovo = bpy.data.images.load(f); nuovo.filepath = bpy.path.relpath(f)
        bpy.data.images.remove(img); return nuovo
    i_col = da_file(i_col); i_ril = da_file(i_ril)
    for img in (i_ao, i_msk): bpy.data.images.remove(img)
    # materiale del capo: colore nuovo + rilievo
    for nd in nt.nodes:
        if nd.type == "TEX_IMAGE" and nd.image == src: nd.image = i_col
    if "perno" in o.vertex_groups: o.vertex_groups.remove(o.vertex_groups["perno"])
    if "autocoll" in o.vertex_groups: o.vertex_groups.remove(o.vertex_groups["autocoll"])
    if o.data.attributes.get("busto_fermo"): o.data.attributes.remove(o.data.attributes["busto_fermo"])
    i_ril.colorspace_settings.name = "Non-Color"
    nr = nt.nodes.new("ShaderNodeTexImage"); nr.name = nr.label = "Rilievo"; nr.image = i_ril; nr.interpolation = "Linear"
    nm = nt.nodes.new("ShaderNodeNormalMap"); nm.space = "TANGENT"; nm.inputs["Strength"].default_value = 1.0
    nt.links.new(nr.outputs["Color"], nm.inputs["Color"]); nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
    mat["realismo"] = 1          # l'esportazione non deve ritingere (la tinta e' gia' nel colore)
    if chiave in PIASTRELLE:     # resta solo la UV unica (e' quella che va nel .glb)
        me = o.data
        for u in [u for u in me.uv_layers if u.name != "UVCotta"]: me.uv_layers.remove(u)
        me.uv_layers["UVCotta"].name = "UVMap"; me.uv_layers.active = me.uv_layers[0]; me.uv_layers[0].active_render = True
    bpy.data.objects.remove(basso, do_unlink=True); bpy.data.objects.remove(liscio, do_unlink=True)
    riepilogo[chiave]["texture"] = [os.path.basename(i_col.filepath_raw), os.path.basename(i_ril.filepath_raw)]

# ---------------------------------------------------------------- pulizia e salvataggio
for x in list(coll.objects) + list(fatti.values()): bpy.data.objects.remove(x, do_unlink=True)
bpy.data.collections.remove(coll)
rig.animation_data.action = az_orig; bpy.data.actions.remove(az_sim)
sc.frame_set(0)
for o in sc.objects:
    if o.name in nascosti: o.hide_render = nascosti[o.name]
for img in bpy.data.images:
    if img.filepath and not img.filepath.startswith("//") and img.source == "FILE":
        img.filepath = bpy.path.relpath(bpy.path.abspath(img.filepath))
bpy.ops.wm.save_as_mainfile(filepath=OUT_BLEND)
print("RIEPILOGO", json.dumps(riepilogo))
log("FATTO", OUT_BLEND)
