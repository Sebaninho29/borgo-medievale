# Pose della folla (fase 1, tappa b): sul .blend finito della persona (dopo mpfb_pelle.py) aggiunge, oltre alla posa
# ferma (azione MPFB_Idle_Loop di mpfb_posa_ferma.py, che non cambia), un'azione per ogni altra posa ("MPFB_Posa_<nome>"):
#  - chiacchiera: Idle_Talking_Loop di Quaternius trasferita sullo scheletro MPFB; braccia a una frazione ("gesti")
#    fra la posa ferma e la clip (gesti ridotti), gambe e bacino della posa ferma, busto e testa con l'oscillazione
#    della clip smorzata ("testa"), dita come la clip
#  - conserte: braccia incrociate davanti, gli avambracci sotto il petto, uno sopra e davanti all'altro, le mani
#    appoggiate al braccio opposto sopra il gomito
#  - fianchi: mani appoggiate ai lati della vita sopra la cintura (palmo sul corpo, dita in avanti e in giu', pollice
#    dietro, polso piegato), gomiti in fuori
#  - giunte: mani una sull'altra appoggiate sul grembiule (o sulla tunica), braccia rilassate lungo il corpo
# Conserte, fianchi e giunte: braccia ferme, calcolate sul corpo della persona (misure prese dalle mesh nella posa
# ferma: profilo del busto, raggi del braccio, quota della cintura); busto e testa come la posa ferma, col respiro
# ridotto ("respiro"). Dopo ogni prova il controllo (pose_controllo.py, su tutti i fotogrammi) conta due cose: le
# compenetrazioni (braccia nel busto o una nell'altra) e il CONTATTO dove la posa lo vuole (mani e avambracci entro
# "contatto" m dalla superficie su cui poggiano: le mani non devono restare sospese); i parametri della sezione
# "adatta" si ritoccano finche' tutte e due calano, poi la piega di ogni dito si rifinisce da sola (rifinisci_dita).
# Parametri delle pose: persone/folla.json, sezione "pose"; quali pose fare: riga della persona, esporta.pose (se
# manca: solo posa.nome). Stampa RIEPILOGO_POSE (json) con il controllo di ogni posa, posa ferma compresa.
# Uso: blender -b <id>.blend --python-exit-code 1 --python mpfb_pose.py -- <id> <out.blend>
import bpy, sys, os, json, math, time
import numpy as np
from mathutils import Vector, Matrix, Quaternion
from mathutils.bvhtree import BVHTree
sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import folla, pose_controllo
import mpfb_trasferisci as trasf

a = sys.argv[sys.argv.index("--") + 1:]
NOME, OUT = a[0], os.path.abspath(a[1])
RIGA = folla.riga(NOME); DEF = folla.tabella()["pose"]
POSE = RIGA.get("esporta", {}).get("pose") or [RIGA.get("posa", {}).get("nome", "ferma")]
if len(a) > 2: POSE = a[2].split(",")   # (per le prove: solo alcune pose, per esempio "ferma,conserte")
t0 = time.time()
def log(*x): print("POSE %5.0fs" % (time.time() - t0), *x, flush=True)

sc = bpy.context.scene
rig = bpy.data.objects[NOME + "_rig"]; ual = bpy.data.objects.get("UAL_rig")
FERMA = bpy.data.actions["MPFB_Idle_Loop"]
F0, F1 = (int(round(v)) for v in FERMA.frame_range)
bpy.ops.wm.save_as_mainfile(filepath=OUT)    # da qui i percorsi relativi sono rispetto al nuovo file

GAMBE = ("Root", "pelvis", "thigh", "calf", "foot", "ball")
BRACCIA = ("upperarm", "lowerarm", "hand")
DITA = ("thumb", "index", "middle", "ring", "pinky")
MORBIDE = ("spine", "neck", "head", "clavicle")
def tipo(n):
    if n.startswith(GAMBE): return "gamba"
    if n.startswith(BRACCIA): return "braccio"
    if n.startswith(DITA): return "dito"
    if n.startswith(MORBIDE): return "morbida"
    return None

def curve(az):
    try: return az.fcurves
    except AttributeError: return az.layers[0].strips[0].channelbag(az.slots[0]).fcurves   # azioni a strati

def assegna(az):
    ad = rig.animation_data; ad.action = az
    try:
        if az.slots and ad.action_slot is None: ad.action_slot = az.slots[0]
    except Exception: pass

def valori(az, ossa, f0, f1):
    """rotazioni (basi) delle ossa a ogni fotogramma dell'azione"""
    assegna(az); out = {}
    for f in range(f0, f1 + 1):
        sc.frame_set(f); out[f] = {n: rig.pose.bones[n].rotation_quaternion.copy() for n in ossa}
    return out

def potenza(q, k):   # rotazione q ripetuta k volte (k anche frazionario o > 1)
    ax, ang = q.to_axis_angle(); return Quaternion(ax, ang * k)

def nuova_da_ferma(nome, via):
    """copia della posa ferma senza le curve delle ossa di tipo in 'via'"""
    vecchia = bpy.data.actions.get("MPFB_Posa_" + nome)
    if vecchia: bpy.data.actions.remove(vecchia)
    az = FERMA.copy(); az.name = "MPFB_Posa_" + nome; az.use_fake_user = True
    fc = curve(az)
    for c in list(fc):
        if c.data_path.startswith('pose.bones["') and tipo(c.data_path.split('"')[1]) in via: fc.remove(c)
    return az

def chiavi_fisse(az, basi, f0=F0, f1=F1):
    assegna(az)
    for n, q in basi.items():
        pb = rig.pose.bones[n]; pb.rotation_mode = "QUATERNION"; pb.rotation_quaternion = q
        for f in (f0, f1): pb.keyframe_insert("rotation_quaternion", frame=f, group=n)

# ================================================================ misure del corpo (posa ferma, fotogramma F0)
CTRL = pose_controllo.Controllo(rig, base=NOME)
assegna(FERMA)
V, WL, WR, F, FO = CTRL.mesh_al_fotogramma(F0)
BUSTO = (WL < 0.1) & (WR < 0.1)
Vv = [Vector(x) for x in V]
T_BUSTO = BVHTree.FromPolygons(Vv, [p for p in F if all(BUSTO[j] for j in p)])
def colpo(o, d, lim=2.0):
    h = T_BUSTO.ray_cast(Vector(o), Vector(d).normalized(), lim); return h[0]
def fronte(x, z):   # y della superficie davanti del busto (dal davanti)
    h = colpo((x, -1.0, z), (0, 1, 0)); return h.y if h else None
def dietro(x, z):
    h = colpo((x, 1.0, z), (0, -1, 0)); return h.y if h else None
def fianco(s, y, z):   # x della superficie del fianco (lato s = +1 sinistro, -1 destro)
    h = colpo((s * 1.0, y, z), (-s, 0, 0)); return h.x if h else None
def normale_busto(p):
    q, n, _, _ = T_BUSTO.find_nearest(Vector(p)); return q, n

LATI = {"l": 1.0, "r": -1.0}
def riposo(n): return rig.data.bones[n].matrix_local.copy()
def testa(n): return rig.data.bones[n].head_local.copy()
L1 = {s: (testa("lowerarm_" + s) - testa("upperarm_" + s)).length for s in LATI}
L2 = {s: (testa("hand_" + s) - testa("lowerarm_" + s)).length for s in LATI}
SP = {s: testa("upperarm_" + s) for s in LATI}
def raggio(osso, t_da, t_a):
    """raggio del braccio (pelle o manica, il piu' esterno) attorno all'osso, fra t_da e t_a della sua lunghezza"""
    pb = rig.pose.bones[osso]; h = np.array(rig.matrix_world @ pb.head); ax = np.array(rig.matrix_world @ pb.tail) - h
    L = np.linalg.norm(ax); ax = ax / L
    lato = osso[-1]; w = WL if lato == "l" else WR
    d = V - h; t = d @ ax / L; r = np.linalg.norm(d - np.outer(d @ ax, ax), axis=1)
    sel = (w > 0.5) & (t > t_da) & (t < t_a) & (r < 0.09)
    return float(np.percentile(r[sel], 92)) if sel.any() else 0.04
RU = {s: raggio("upperarm_" + s, 0.6, 1.0) for s in LATI}
RF = {s: raggio("lowerarm_" + s, 0.2, 0.7) for s in LATI}   # (a meta' avambraccio: il risvolto del polsino e' piu' largo)
log("misure: omero %.3f/%.3f m, avambraccio %.3f/%.3f m, raggi omero %.3f avambraccio %.3f" %
    (L1["l"], L1["r"], L2["l"], L2["r"], RU["l"], RF["l"]))

# ================================================================ braccio da direzioni (genitori a riposo)
def rot_attorno(M, q, c=None):
    h = M.translation.copy() if c is None else Vector(c)
    return Matrix.Translation(h) @ q.to_matrix().to_4x4() @ Matrix.Translation(-h) @ M
def angolo_attorno(a_, b_, asse):   # angolo con segno da a_ a b_ attorno ad asse (entrambi proiettati)
    a_ = (a_ - asse * a_.dot(asse)).normalized(); b_ = (b_ - asse * b_.dot(asse)).normalized()
    return math.atan2(asse.dot(a_.cross(b_)), a_.dot(b_))
SEGNO_CERNIERA = {}
for s in LATI:
    d1 = testa("lowerarm_" + s) - testa("upperarm_" + s); d2 = testa("hand_" + s) - testa("lowerarm_" + s)
    SEGNO_CERNIERA[s] = 1.0 if riposo("upperarm_" + s).col[0].xyz.dot(d1.cross(d2)) > 0 else -1.0
PALMO = {}   # asse della mano che esce dal palmo (a riposo il palmo guarda la coscia: verso l'interno)
for s, sx in LATI.items():
    Rh = riposo("hand_" + s); PALMO[s] = 1.0 if Rh.col[2].xyz.dot(Vector((-sx, 0, 0))) > 0 else -1.0

def braccio(s, u, v, torsione=0.0, mano=None):
    """basi di omero, avambraccio e mano: omero lungo u, avambraccio lungo v (la cerniera del gomito perpendicolare
    al piano u, v), avambraccio ruotato di 'torsione' attorno a se stesso, mano(Mh0) -> matrice voluta della mano"""
    Ru, Rl, Rh = riposo("upperarm_" + s), riposo("lowerarm_" + s), riposo("hand_" + s)
    u = Vector(u).normalized(); v = Vector(v).normalized()
    Mu = rot_attorno(Ru, Ru.col[1].xyz.normalized().rotation_difference(u))
    cern = u.cross(v).normalized() * SEGNO_CERNIERA[s]
    Mu = rot_attorno(Mu, Quaternion(u, angolo_attorno(Mu.col[0].xyz, cern, u)))
    Ml = Mu @ Ru.inverted() @ Rl
    Ml = rot_attorno(Ml, Ml.col[1].xyz.normalized().rotation_difference(v))
    if torsione: Ml = rot_attorno(Ml, Quaternion(v, torsione))
    Mh0 = Ml @ Rl.inverted() @ Rh
    Mh = mano(Mh0, Ml) if mano else Mh0
    return {"upperarm_" + s: (Ru.inverted() @ Mu).to_quaternion(),
            "lowerarm_" + s: ((Ru.inverted() @ Rl).inverted() @ Mu.inverted() @ Ml).to_quaternion(),
            "hand_" + s: ((Rl.inverted() @ Rh).inverted() @ Ml.inverted() @ Mh).to_quaternion()}, Mu, Ml, Mh

def ik(S, W, l1, l2, polo):
    """gomito per spalla S, polso W, lunghezze l1, l2, verso del gomito polo: direzioni u (omero) e v (avambraccio)"""
    S, W = Vector(S), Vector(W); d = W - S; D = min(d.length, (l1 + l2) * 0.999); dn = d.normalized()
    a_ = (l1 * l1 - l2 * l2 + D * D) / (2 * D); h = math.sqrt(max(0.0, l1 * l1 - a_ * a_))
    p = Vector(polo); p = (p - dn * p.dot(dn)).normalized()
    E = S + dn * a_ + p * h
    return (E - S).normalized(), (S + dn * D - E).normalized(), E

def mano_verso(dita, palmo_dentro, s):
    """funzione mano: dita lungo 'dita', palmo verso 'palmo_dentro' (direzione in cui guarda il palmo)"""
    def f(Mh0, Ml):
        y = Vector(dita).normalized(); z = Vector(palmo_dentro) * PALMO[s]
        z = (z - y * z.dot(y)).normalized(); x = y.cross(z)
        M = Matrix((x, y, z)).transposed().to_4x4(); M.translation = Mh0.translation
        return M
    return f

def torsione_utile(s, u, v, mano, quota=0.5):
    """parte (quota) della rotazione della mano attorno all'avambraccio, data all'avambraccio (non ci sono ossa di
    torsione: meta' al polso e meta' all'avambraccio, il polso non si attorciglia)"""
    _, _, Ml, Mh = braccio(s, u, v, 0.0, mano)
    Mh0 = Ml @ riposo("lowerarm_" + s).inverted() @ riposo("hand_" + s)
    q = Mh.to_quaternion() @ Mh0.to_quaternion().inverted(); vv = Vector(v).normalized()
    qv = Vector((q.x, q.y, q.z))
    ang = 2 * math.atan2(qv.dot(vv), q.w)   # angolo della torsione attorno a v (scomposizione oscillazione-torsione)
    return quota * math.atan2(math.sin(ang), math.cos(ang))

# ================================================================ chiacchiera
def chiacchiera(P):
    if ual is None: raise RuntimeError("manca lo scheletro UAL: la clip " + P["clip"] + " non si puo' trasferire")
    nome_t = "MPFB_" + P["clip"]
    if nome_t in bpy.data.actions: bpy.data.actions.remove(bpy.data.actions[nome_t])
    talk = trasf.trasferisci(P["clip"], rig, ual)
    f0, f1 = (int(round(v)) for v in talk.frame_range)
    ossa = [pb.name for pb in rig.pose.bones if tipo(pb.name) in ("braccio", "dito", "morbida")]
    vt = valori(talk, ossa, f0, f1)
    vf = valori(FERMA, ossa, F0, F0)[F0]
    media = {}
    for n in ossa:
        if tipo(n) != "morbida": continue
        s_ = Quaternion((0, 0, 0, 0)); q0 = vt[f0][n]
        for f in vt: q = vt[f][n]; s_ = s_ + (q if q.dot(q0) >= 0 else -q)
        media[n] = s_.normalized()
    vecchia = bpy.data.actions.get("MPFB_Posa_chiacchiera")
    if vecchia: bpy.data.actions.remove(vecchia)
    az = bpy.data.actions.new("MPFB_Posa_chiacchiera"); az.use_fake_user = True
    assegna(az)
    for f in range(f0, f1 + 1):
        for n in ossa:
            pb = rig.pose.bones[n]; pb.rotation_mode = "QUATERNION"; t = tipo(n)
            if t == "braccio": q = vf[n].slerp(vt[f][n], P["gesti"])
            elif t == "dito": q = vf[n].slerp(vt[f][n], P.get("dita", 1.0))
            else: q = Quaternion().slerp(media[n].inverted() @ vt[f][n], P["testa"])
            pb.rotation_quaternion = q; pb.keyframe_insert("rotation_quaternion", frame=f, group=n)
    for pb in rig.pose.bones:   # gambe e bacino fermi, come nella posa ferma
        if tipo(pb.name) != "gamba": continue
        pb.rotation_mode = "QUATERNION"; pb.rotation_quaternion = Quaternion(); pb.location = (0, 0, 0)
        for f in (f0, f1):
            pb.keyframe_insert("rotation_quaternion", frame=f, group=pb.name); pb.keyframe_insert("location", frame=f, group=pb.name)
    bpy.data.actions.remove(talk)
    return az

# ================================================================ braccia conserte
def inclina(M, verso, angolo):
    """mano ruotata attorno al polso: le dita si piegano di 'angolo' (gradi) verso la direzione 'verso'"""
    y = M.col[1].xyz.normalized(); d = Vector(verso); d = (d - y * d.dot(y)).normalized()
    a_ = math.radians(angolo); return rot_attorno(M, y.rotation_difference(y * math.cos(a_) + d * math.sin(a_)))

def sezione(zs, r):
    """contorni orizzontali del busto alle quote zs, allargati di r: [(z, [punti 2D (x, y)]), ...]"""
    yc = (fronte(0, zs[len(zs) // 2]) + dietro(0, zs[len(zs) // 2])) / 2
    out = []
    for z in zs:
        pts = []
        for k in range(73):
            th = math.radians(-180 + 2.5 * k); d = Vector((math.cos(th), math.sin(th), 0))
            h = T_BUSTO.ray_cast(Vector((0, yc, z)) + d * 0.6, -d, 0.6)
            if h[0] is None: continue
            n = Vector((h[1].x, h[1].y, 0)); n = n.normalized() if n.length > 1e-6 else d
            if n.dot(d) < 0: n = -n
            pts.append(Vector((h[0].x, h[0].y)) + Vector((n.x, n.y)) * r)
        out.append((z, pts))
    return out

def tangente(E, sx, livelli, zc, r, davanti=0.03):
    """angolo (radianti, 0 = dritto verso l'altro lato, positivo = verso il davanti) della retta dal gomito E che passa
    davanti ai punti del contorno piu' avanti del gomito (di almeno "davanti" m verso l'altro lato); di ogni punto conta
    solo il contorno alla quota dove passa l'avambraccio (da E.z al gomito fino a zc al centro, piu' o meno r)"""
    a_max = -math.pi / 2; global CHI_TANGENTE; CHI_TANGENTE = None
    for z, pts in livelli:
        for q in pts:
            a = -sx * (q.x - E.x); b = -(q.y - E.y)
            if a <= davanti: continue
            zf = E.z + (zc - E.z) * min(1.0, a / max(abs(E.x), 1e-3))
            if abs(z - zf) > r: continue
            if math.atan2(b, a) > a_max: a_max = math.atan2(b, a); CHI_TANGENTE = (round(z, 3), round(q.x, 3), round(q.y, 3))
    return a_max

def conserte(P):
    """braccia conserte sotto il seno: il gomito viene dagli angoli dell'omero; l'avambraccio passa tangente al busto
    (allargato del suo raggio e del margine) piu' "avanti" gradi, e scende o sale fino a "quota" (m rispetto al punto
    piu' sporgente del petto) dove incrocia il centro. Prima quello di sotto, poi quello di sopra, che passa davanti
    e sopra al primo. Parametri per braccio (suffisso _sopra / _sotto): omero_avanti, omero_fuori, quota, avanti, polso."""
    sopra = P["sopra"]; sotto = "r" if sopra == "l" else "l"; M = P["margine"]
    zs_ = [SP["l"].z - 0.05 - 0.005 * i for i in range(60)]
    zP = min(zs_, key=lambda z: fronte(0.06, z) or 9)        # quota del petto (seno) piu' sporgente
    basi = {}; info = {"z_petto": round(zP, 3)}; asse = {}
    for s in (sotto, sopra):
        sx = LATI[s]; k = "_sopra" if s == sopra else "_sotto"
        # spalla portata in avanti: la clavicola gira attorno alla sua testa (asse verticale) di "spalle_avanti" gradi
        Rc = riposo("clavicle_" + s); qc = Quaternion((0, 0, 1), -sx * math.radians(P["spalle_avanti"]))
        Cw = rot_attorno(Matrix.Identity(4), qc, Rc.translation)
        basi["clavicle_" + s] = (Rc.inverted() @ Cw @ Rc).to_quaternion()
        Ci = qc.inverted()
        Sp = Cw @ SP[s]
        u = Vector((sx * math.tan(math.radians(P["omero_fuori" + k])), -math.tan(math.radians(P["omero_avanti" + k])), -1)).normalized()
        E = Sp + u * L1[s]; zc = zP + P["quota" + k]
        zs = [min(E.z, zc) - RF[s] + 0.01 * i for i in range(int((abs(E.z - zc) + 2 * RF[s]) / 0.01) + 1)]
        ost = []   # punti 2D (alla quota zc) da cui stare lontani
        if s == sopra:   # l'avambraccio di sotto e' un ostacolo (alla quota di questo)
            A, B = asse[sotto]; dz = zc - (A.z + B.z) / 2; R = RF[sotto] + RF[s] + M
            if abs(dz) < R:
                w = math.sqrt(R * R - dz * dz); d2 = Vector((B.x - A.x, B.y - A.y)).normalized(); nn = Vector((-d2.y, d2.x))
                for t in range(11):
                    c = A.lerp(B, t / 10); ost += [Vector((c.x, c.y)) + nn * w, Vector((c.x, c.y)) - nn * w]
        livelli = sezione(zs, RF[s] + M) + [(zc, ost)]
        al = tangente(E, sx, livelli, zc, RF[s]) + math.radians(P["avanti" + k])
        h = Vector((-sx * math.cos(al), -math.sin(al), 0))
        t = abs(E.x) / max(abs(h.x), 1e-3)                    # orizzontale fino al centro
        v = (h + Vector((0, 0, (zc - E.z) / t))).normalized()
        asse[s] = (E.copy(), E + v * L2[s])
        verso = (0, 0.5, -1) if k == "_sopra" else (0, 0.3, 1)     # sopra: le dita scendono sul braccio di sotto; sotto: risalgono
        # (le basi del braccio sono relative alla clavicola: direzioni riportate nel suo riferimento a riposo)
        b, Mu, Ml, Mh = braccio(s, Ci @ u, Ci @ v, 0.0, lambda Mh0, Ml, verso=Ci @ Vector(verso), k=k: inclina(Mh0, verso, P["polso" + k]))
        basi.update(b)
        info[s] = {"gomito": [round(x, 3) for x in E], "polso": [round(x, 3) for x in E + v * L2[s]],
                   "angolo_tangente": round(math.degrees(al), 1), "punto_tangente": CHI_TANGENTE, "piega_gomito": round(math.degrees(u.angle(v)), 1)}
    return basi, info

def pollice(s, Mh, dita, fuori, P):
    """pollice disteso nel piano del palmo, girato indietro di "pollice_indietro" gradi e staccato dal corpo di
    "pollice_stacco" gradi (quello di MPFB, anche disteso, sta davanti al palmo: col palmo sul fianco entrava nella vita)"""
    Rh = riposo("hand_" + s); out = {}
    R1 = riposo("thumb_01_" + s); Mt0 = Mh @ Rh.inverted() @ R1
    y = Mt0.col[1].xyz.normalized(); fuori = Vector(fuori).normalized(); dita = Vector(dita).normalized()
    nel_piano = (y - fuori * y.dot(fuori)).normalized()
    a_ = math.radians(P["pollice_indietro"])
    d = (nel_piano * math.cos(a_) - dita * math.sin(a_)).normalized()
    d = (d + fuori * math.tan(math.radians(P["pollice_stacco"]))).normalized()
    Mt = rot_attorno(Mt0, y.rotation_difference(d))
    out["thumb_01_" + s] = ((Rh.inverted() @ R1).inverted() @ Mh.inverted() @ Mt).to_quaternion()
    for k in ("02", "03"): out[f"thumb_{k}_" + s] = Quaternion()
    return out

def cima_cintura():
    cin = [o for o in bpy.data.objects if o.type == "MESH" and o.find_armature() == rig and "cintura" in o.name]
    if cin:
        Z = np.array([(o.matrix_world @ v.co).z for o in cin for v in o.data.vertices if abs(v.co.x) > 0.08])
        return float(np.percentile(Z, 98))
    return SP["l"].z - L1["l"] - 0.12

DITA4 = ("index", "middle", "ring", "pinky")
ASSE_DITA = {}   # asse della piega di ogni falange: quello della piega della posa ferma (le dita a riposo sono piegate)
for _n, _q in valori(FERMA, [pb.name for pb in rig.pose.bones if tipo(pb.name) == "dito"], F0, F0)[F0].items():
    _ax = _q.axis if _q.angle > 0.03 else Vector((1, 0, 0)); ASSE_DITA[_n] = _ax.normalized()
def piega_dita(s, angolo, quote=(1.0, 0.9, 0.6)):
    """dita (non il pollice) piegate di 'angolo' gradi alla prima falange, 'quote' per le tre falangi"""
    return {f"{d}_0{k + 1}_{s}": Quaternion(ASSE_DITA[f"{d}_0{k + 1}_{s}"], math.radians(angolo * quote[k]))
            for d in DITA4 for k in range(3) if f"{d}_0{k + 1}_{s}" in ASSE_DITA}
def angoli_dita(Q):
    """pieghe dito per dito trovate dalla rifinitura ({"index_l": gradi, ...}): sostituiscono quelle della posa"""
    out = {}
    for k, a in Q.get("dita_angoli", {}).items():
        d, s = k.rsplit("_", 1); out.update({n: q for n, q in piega_dita(s, a).items() if n.startswith(d + "_")})
    return out

def ossa_mano(s, pollice=True):
    return ["hand_" + s] + [f"{d}_0{k}_{s}" for d in (DITA4 + (("thumb",) if pollice else ())) for k in (1, 2, 3)]
def ossa_braccio(s): return ["upperarm_" + s, "lowerarm_" + s]

def fianchi(P):
    """mani sui fianchi: palmo sul lato della vita (meta' profondita' del busto, "sopra_cintura" m sopra la cintura),
    dita in avanti e in basso di "dita_giu" gradi, piegate di "piega" gradi attorno al fianco, pollice dietro, gomiti
    in fuori (il polso si piega da se': la mano segue il fianco, l'avambraccio viene dal gomito)"""
    cima = cima_cintura(); basi = {}; info = {"cima_cintura": round(cima, 3)}
    for s, sx in LATI.items():
        zc = cima + P["sopra_cintura"]
        ym = (fronte(0, zc) + dietro(0, zc)) / 2 + P["indietro"]
        Pc = Vector((fianco(sx, ym, zc), ym, zc))               # punto del fianco sotto il palmo
        q, n = normale_busto(Pc); n = Vector(n)
        if n.x * sx < 0: n = -n
        giu = math.radians(P["dita_giu"])
        dita = Vector((0, -math.cos(giu), -math.sin(giu))); dita = (dita - n * dita.dot(n)).normalized()
        palmo_c = Pc + n * (P["spessore_mano"] + P["margine"] + P["stacco"])
        # la mano segue la corda del fianco: le dita puntano a un punto della vita piu' avanti (la vita gira verso il
        # davanti: una mano tangente al punto del palmo lascerebbe le dita staccate)
        # (piu' punti lungo le dita: si prende quello che chiede di aprire di piu' la mano, cosi' nessuno entra; sotto
        # la vita il fianco si allarga)
        al_max = -1.0; n2m = n
        for t in [P["lungo_dita"] * f for f in (0.4, 0.6, 0.8, 1.0, 1.2)]:
            q2, n2 = normale_busto(palmo_c + dita * t); n2 = Vector(n2)
            if n2.dot(n) < 0: n2 = -n2
            c_ = Vector(q2) + n2 * (P["spessore_dita"] + P["margine"] + P["stacco"]) - palmo_c
            al = math.atan2(c_.dot(n), c_.dot(dita))
            if al > al_max: al_max, n2m = al, n2
        dita = (dita * math.cos(al_max) + n * math.sin(al_max)).normalized()
        nm = (n + n2m).normalized(); nm = (nm - dita * nm.dot(dita)).normalized()
        W = palmo_c - dita * P["polso_palmo"]                 # il polso sta dietro il centro del palmo
        u, v, E = ik(SP[s], W, L1[s], L2[s], (sx, P["gomito_indietro"], -0.15))
        n = nm; mano = mano_verso(dita, -n, s)
        tw = torsione_utile(s, u, v, mano, P["torsione_quota"])
        b, Mu, Ml, Mh = braccio(s, u, v, tw, mano)
        basi.update(b); basi.update(pollice(s, Mh, dita, n, P)); basi.update(piega_dita(s, P["piega"]))
        info[s] = {"gomito": [round(x, 3) for x in E], "polso": [round(x, 3) for x in W],
                   "torsione_gradi": round(math.degrees(tw), 1), "piega_gomito": round(math.degrees(u.angle(v)), 1)}
    return basi, info

def dita_fianchi(P): return [(s, "busto") for s in LATI]
def dita_conserte(P):
    sopra = P["sopra"]; sotto = "r" if sopra == "l" else "l"
    return [(sopra, ossa_braccio(sotto)), (sotto, ossa_braccio(sopra))]
def dita_giunte(P):
    sotto = P["sotto"]; sopra = "r" if sotto == "l" else "l"
    return [(sopra, ossa_mano(sotto) + ["busto"]), (sotto, "busto")]

def contatti_fianchi(P):
    m = P["contatto"]; out = []
    for s in LATI:
        out.append({"nome": "palmo_" + s, "gruppi": [["hand_" + s]], "su": "busto", "max": m})
        out.append({"nome": "dita_" + s, "gruppi": [[f"{d}_0{k}_{s}" for k in (1, 2, 3)] for d in DITA4], "su": "busto",
                    "max": m, "almeno": 4 if P.get("dita_tutte") else 3})
    return out

def contatti_conserte(P):
    m = P["contatto"]; sopra = P["sopra"]; sotto = "r" if sopra == "l" else "l"
    return [{"nome": "avambracci", "gruppi": [["lowerarm_" + sopra]], "su": ["lowerarm_" + sotto], "max": m},
            {"nome": "mano_" + sopra, "gruppi": [ossa_mano(sopra)], "su": ossa_braccio(sotto), "max": m},
            {"nome": "mano_" + sotto, "gruppi": [ossa_mano(sotto)], "su": ossa_braccio(sopra), "max": m}]

# ================================================================ mani giunte
def giunte(P):
    """mani giunte appoggiate sul grembiule, braccia rilassate: la mano "sotto" col palmo sul piano tangente al
    davanti (sotto la cima della cintura di "quota" m), quella di sopra parallela, con le dita sulle dita dell'altra
    ("spessore_dorso" = distanza fra i due piani delle mani); i polsi restano larghi ("scosta_x": i gomiti girano
    attorno al seno, piu' vicini entrerebbero); dita verso l'altro lato e in basso ("dita_giu" gradi),
    piegate di "piega_sotto" / "piega_sopra" gradi; gomiti indietro e in fuori (IK)"""
    sotto = P["sotto"]; sopra = "r" if sotto == "l" else "l"; cima = cima_cintura(); zh = cima + P["quota"]
    x0 = LATI[sotto] * P["scosta_x_sotto"]
    Pc = Vector((x0, fronte(x0, zh), zh)); q, n = normale_busto(Pc); n = Vector(n)
    if n.y > 0: n = -n                                            # verso il davanti
    basi = {}; info = {"cima_cintura": round(cima, 3), "centro": [round(x, 3) for x in Pc]}
    a_sotto = P["spessore_mano"] + P["margine"] + P["stacco_sotto"]
    for s in (sotto, sopra):
        sx = LATI[s]; k = "_sotto" if s == sotto else "_sopra"
        giu = math.radians(P.get("dita_giu", P.get("dita_giu" + k, 0)))
        dita = Vector((-sx * math.cos(giu), 0, -math.sin(giu))); dita = (dita - n * dita.dot(n)).normalized()
        if k == "_sotto": palmo_c = Pc + n * a_sotto
        else:
            lato = Vector((1, 0, 0)); lato = (lato - n * lato.dot(n)).normalized(); su = n.cross(lato).normalized()
            if su.z < 0: su = -su
            palmo_c = (Pc + n * (a_sotto + P["spessore_dorso"] + P["margine"] + P["stacco_sopra"])
                       + lato * (sx * P["scosta_x_sopra"] - x0) + su * P["alza_sopra"])
        W = palmo_c - dita * P["polso_palmo"]
        u, v, E = ik(SP[s], W, L1[s], L2[s], (sx * P.get("gomito_fuori" + k, P["gomito_fuori"]), P.get("gomito_indietro" + k, P["gomito_indietro"]), 0.0))
        mano = mano_verso(dita, -n, s)                          # palmo verso il corpo
        tw = torsione_utile(s, u, v, mano, P["torsione_quota"])
        b, Mu, Ml, Mh = braccio(s, u, v, tw, mano)
        basi.update(b); basi.update(piega_dita(s, P["piega" + k])); basi.update(pollice(s, Mh, dita, n, P))
        info[s] = {"gomito": [round(x, 3) for x in E], "polso": [round(x, 3) for x in W],
                   "piega_gomito": round(math.degrees(u.angle(v)), 1)}
    return basi, info

def contatti_giunte(P):
    m = P["contatto"]; sotto = P["sotto"]; sopra = "r" if sotto == "l" else "l"
    return [{"nome": "mano_su_mano", "gruppi": [["hand_" + sopra]], "su": ossa_mano(sotto), "max": m},
            {"nome": "dita_su_dita", "gruppi": [[f"{d}_0{k}_{sopra}" for k in (1, 2, 3)] for d in DITA4], "su": ossa_mano(sotto),
             "max": m, "almeno": 2},
            {"nome": "dita_appoggiate", "gruppi": [[f"{d}_0{k}_{sopra}" for k in (1, 2, 3)] for d in DITA4],
             "su": ossa_mano(sotto) + ["busto"], "max": m},
            {"nome": "mano_sul_grembiule", "gruppi": [["hand_" + sotto]], "su": "busto", "max": m}]

# ================================================================ dita (conserte: un poco piu' chiuse attorno al braccio)
def dita(P):
    vf = valori(FERMA, [pb.name for pb in rig.pose.bones if tipo(pb.name) == "dito"], F0, F0)[F0]
    return {n: potenza(q, P.get("pollice", P.get("dita", 1.0)) if n.startswith("thumb") else P.get("dita", 1.0)) for n, q in vf.items()}

def smorza_respiro(az, r):
    """curve di busto, collo, testa e clavicole (ossa "morbide") ridotte di 'r' attorno al valore a F0: le mani
    appoggiate seguono le spalle, non la vita, e col respiro pieno perderebbero il contatto o entrerebbero"""
    for c in curve(az):
        if not c.data_path.startswith('pose.bones["') or tipo(c.data_path.split('"')[1]) != "morbida": continue
        v0 = c.evaluate(F0)
        for kp in c.keyframe_points:
            for pt in (kp.co, kp.handle_left, kp.handle_right): pt[1] = v0 + r * (pt[1] - v0)
        c.update()

def rifinisci_dita(Q, costruisci_azione, prova, richieste):
    """per ogni dito (non il pollice) delle mani in 'richieste' [(lato, superficie)] la piega che lo porta a contatto
    (entro Q["contatto"]) senza compenetrazioni, sui fotogrammi di prova: una mano alla volta, prima quelle appoggiate
    al busto (la mano sopra delle mani giunte poggia sulle dita di quella sotto: si sceglie dopo); per ogni mano si
    provano le quattro dita insieme con lo stesso angolo (indipendenti fra loro), si sceglie dito per dito, poi un
    ritocco di +-4 e +-2 gradi"""
    m = Q["contatto"]; PC = Q.get("peso_contatto", 1.0); Q = dict(Q); costi_fin = {}
    for s, su in sorted(richieste, key=lambda r: r[1] != "busto"):
        dita_ = [(s, d) for d in DITA4]
        CT = [{"nome": f"{d}_{s}", "gruppi": [[f"{d}_0{k}_{s}" for k in (1, 2, 3)]], "su": su, "max": m} for d in DITA4]
        def costi(angoli):
            Q2 = dict(Q); Q2["dita_angoli"] = {**Q.get("dita_angoli", {}), **{f"{d}_{s_}": angoli[(s_, d)] for s_, d in dita_}}
            az, _ = costruisci_azione(Q2); assegna(az); c = {k: 0.0 for k in dita_}
            for f in prova:
                r = CTRL.fotogramma(f, dettagli=True, contatti=CT)
                for k in dita_: c[k] += PC * max(0.0, r["contatti"][f"{k[1]}_{k[0]}"] - m * 1000)
                for v in r["vertici"]:
                    for k in dita_:
                        if v[1].startswith(k[1] + "_") and v[1].endswith("_" + k[0]): c[k] += 1 + 0.5 * v[4] / 10
            return c
        prima = {k: Q.get("dita_angoli", {}).get(f"{k[1]}_{k[0]}", Q.get("piega", 10)) for k in dita_}
        c0 = costi(prima); migliore = {k: (c0[k], prima[k]) for k in dita_}
        for a in range(-20, 80, 8):
            c = costi({k: a for k in dita_})
            for k in dita_:
                if c[k] < migliore[k][0] - 1e-6: migliore[k] = (c[k], a)
        for passo in (4, 2):
            for segno in (1, -1):
                prova_a = {k: migliore[k][1] + segno * passo for k in dita_}; c = costi(prova_a)
                for k in dita_:
                    if c[k] < migliore[k][0] - 1e-6: migliore[k] = (c[k], prova_a[k])
        Q["dita_angoli"] = {**Q.get("dita_angoli", {}), **{f"{d}_{s}": migliore[(s, d)][1] for _, d in dita_}}
        costi_fin.update({f"{d}_{s}": round(migliore[(s, d)][0], 1) for _, d in dita_})
    log("dita: %s (costo per dito %s)" % (Q["dita_angoli"], costi_fin))
    return Q

def ferma_con_braccia(nome, P, costruisci, contatti=None, dita_su=None):
    """posa ferma con le braccia calcolate da costruisci(P); i parametri in P["adatta"] ({nome: [min, max, passo]})
    si ritoccano uno alla volta (passo in piu' o in meno, poi passo dimezzato) finche' le compenetrazioni (vertici
    dentro, piu' la profondita') smettono di calare, con una piccola penalita' per l'allontanarsi dai valori di
    partenza (la posa resta quella pensata). Controllo su FOTOGRAMMI_PROVA fotogrammi (respiro), poi su tutti."""
    Q = dict(P); spazio = P.get("adatta", {}); prova = sorted({F0, (F0 + F1) // 2})
    if os.environ.get("POSE_FISSE"):   # (per le prove: niente ritocchi, la posa con i valori scritti)
        spazio = {}; P = dict(P, tornate=1)
    CT = contatti(P) if contatti else None; PC = P.get("peso_contatto", 1.0)
    def costruisci_azione(Q):
        basi, info = costruisci(Q)
        az = nuova_da_ferma(nome, ("braccio", "dito"))
        fc = curve(az)
        for c in list(fc):
            if c.data_path.startswith('pose.bones["') and c.data_path.split('"')[1] in basi: fc.remove(c)
        if "respiro" in Q: smorza_respiro(az, Q["respiro"])
        basi = {**dita(Q), **basi, **angoli_dita(Q)}   # (le dita della posa, poi quelle calcolate, poi la rifinitura)
        chiavi_fisse(az, basi); return az, info
    def costo(Q):
        az, _ = costruisci_azione(Q); assegna(az)
        r = [CTRL.fotogramma(f, contatti=CT) for f in prova]
        pen = sum(x["dentro"] for x in r) + 0.5 * max(x["max_mm"] for x in r)
        if CT: pen += PC * sum(x["manca_mm"] for x in r)        # millimetri che mancano al contatto
        reg = sum(((Q[k] - P[k]) / (b[2] * 4)) ** 2 for k, b in spazio.items())
        return pen + P.get("penalita", 1.0) * reg, pen
    prove = 0
    for tornata in range(P.get("tornate", 4)):
        c, pen = costo(Q); prove += 1
        log("%s: tornata %d sui fotogrammi %s, partenza %.1f (compenetrazioni e contatti mancati %.1f)" % (nome, tornata, prova, c, pen))
        for livello in (1.0, 0.5):
            migliora = True
            while migliora and prove < P.get("prove_max", 120) * (tornata + 1) and pen > 0:
                migliora = False
                for k, (lo, hi, passo) in spazio.items():
                    for segno in (1, -1):
                        Q2 = dict(Q); Q2[k] = min(hi, max(lo, Q[k] + segno * passo * livello))
                        if Q2[k] == Q[k]: continue
                        c2, pen2 = costo(Q2); prove += 1
                        if c2 < c - 1e-6: Q, c, pen = Q2, c2, pen2; migliora = True; break
                    if pen == 0: break
        if dita_su and not os.environ.get("POSE_FISSE"):
            Q = rifinisci_dita(Q, costruisci_azione, prova, dita_su(P)); c, pen = costo(Q); prove += 1
            log("%s: dopo le dita %.1f (compenetrazioni e contatti mancati %.1f)" % (nome, c, pen))
        # controllo su tutta l'animazione (il respiro sposta il busto): il fotogramma peggiore entra nelle prove
        az, _ = costruisci_azione(Q); r = CTRL.azione(az, passo=P.get("passo_controllo", 3), contatti=CT)
        log("%s: tornata %d, su tutta l'animazione %d fotogrammi con compenetrazioni (max %d vertici, %.1f mm, peggiore %s)%s"
            % (nome, tornata, r["con_compenetrazioni"], r["vertici_max"], r["profondita_max_mm"], r["fotogramma_peggiore"],
               (", %d senza contatto %s" % (r["senza_contatto"], r["contatti_mm"])) if CT else ""))
        nuovi = set()
        if r["con_compenetrazioni"]: nuovi.add(int(r["fotogramma_peggiore"]))
        if CT and r["senza_contatto"]: nuovi.add(int(r["peggiore_contatto"]))
        if not nuovi - set(prova): break
        prova = sorted(set(prova) | nuovi)
    az, info = costruisci_azione(Q)
    info["parametri"] = {k: round(Q[k], 4) for k in spazio}; info["prove"] = prove
    if "dita_angoli" in Q: info["dita_angoli"] = Q["dita_angoli"]
    log("%s: %d prove, compenetrazioni e contatti mancati %.1f, parametri %s" % (nome, prove, pen, info["parametri"]))
    return az, info

# ================================================================ si fanno le pose richieste
riepilogo = {"pose": POSE, "controllo": {}, "info": {}}
def parametri(nome):
    """parametri della posa: quelli comuni (sezione "pose" di folla.json) con sopra quelli della persona
    ("pose_parametri" della sua riga; "adatta" si fonde voce per voce)"""
    P = json.loads(json.dumps(DEF[nome])); su = RIGA.get("pose_parametri", {}).get(nome, {})
    for k, v in su.items():
        if k == "adatta": P.setdefault("adatta", {}).update(v)
        else: P[k] = v
    return P
CALCOLATE = {"conserte": (conserte, contatti_conserte, dita_conserte), "fianchi": (fianchi, contatti_fianchi, dita_fianchi),
             "giunte": (giunte, contatti_giunte, dita_giunte)}
for nome in POSE:
    if nome == "ferma": continue
    P = parametri(nome)
    if nome == "chiacchiera": az = chiacchiera(P); riepilogo["info"][nome] = {"gesti": P["gesti"]}
    elif nome in CALCOLATE: az, riepilogo["info"][nome] = ferma_con_braccia(nome, P, *CALCOLATE[nome])
    else: raise KeyError("posa sconosciuta: " + nome)
    log("fatta", nome, az.name, tuple(az.frame_range))
for nome in POSE:
    az = FERMA if nome == "ferma" else bpy.data.actions["MPFB_Posa_" + nome]
    riepilogo["controllo"][nome] = CTRL.azione(az, passo=1, contatti=CALCOLATE[nome][1](parametri(nome)) if nome in CALCOLATE else None)
    log("controllo", nome, json.dumps(riepilogo["controllo"][nome]))
CTRL.chiudi()
assegna(FERMA); sc.frame_set(F0)
bpy.ops.wm.save_as_mainfile(filepath=OUT)
print("RIEPILOGO_POSE", json.dumps(riepilogo))
log("FATTO", OUT)
