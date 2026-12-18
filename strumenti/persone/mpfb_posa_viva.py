# Prova (18/12): posa ferma "viva" sulla popolana. Copia la posa ferma (MPFB_Idle_Loop, col suo respiro) in
# MPFB_Posa_viva e ci somma una postura asimmetrica: peso su una gamba (bacino spostato sopra il piede d'appoggio e
# inclinato: scende l'anca libera), busto e spalle inclinati al contrario (contrapposto), testa girata e inclinata,
# braccia diverse (quella dal lato libero un poco avanti e piegata, l'altra un poco scostata dal fianco), gamba libera
# piegata col piede un poco avanti e in fuori. I piedi restano dove sono: le gambe si richiudono con un IK a due ossa.
# Quanto si avvicinano le braccia al corpo lo decide il controllo delle compenetrazioni (pose_controllo.py).
# Le correzioni si calcolano al primo fotogramma (spazio dell'armatura, attorno alla testa dell'osso) e si applicano
# uguali a tutti i fotogrammi: il respiro della ferma resta.
# Uso: blender -b <id>_pose.blend --python-exit-code 1 --python mpfb_posa_viva.py -- <id> <out.blend>
import bpy, sys, os, math, json
from mathutils import Vector, Matrix, Quaternion
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

# ---------------------------------------------------------------- parametri (gradi e metri)
APPOGGIO = "r"            # gamba che porta il peso
BACINO_LATO = 0.05       # spostamento del bacino verso il piede d'appoggio
BACINO_GIU = 0.018        # il bacino scende un poco (la gamba libera si piega)
BACINO_ROLLIO = 7.0       # inclinazione del bacino: scende l'anca libera
BACINO_GIRO = 4.0         # il bacino ruota un poco verso la gamba libera
BUSTO_ROLLIO = -13.0      # busto inclinato al contrario (somma su spine_01..03): spalla d'appoggio piu' bassa
BUSTO_GIRO = -5.0         # il busto torna un poco indietro rispetto al bacino
TESTA_GIRO = 14.0         # testa girata (verso il lato libero)
TESTA_ROLLIO = 6.0        # testa inclinata
TESTA_CHINA = 4.0         # testa un poco china
PIEDE_AVANTI = 0.10       # piede libero avanti
PIEDE_FUORI = 0.04       # piede libero in fuori
PIEDE_GIRO = 18.0         # punta del piede libero in fuori
BRACCIO_LIBERO_AVANTI = 5.0     # braccio dal lato libero un poco avanti
GOMITO_LIBERO = 16.0            # e piegato al gomito
POLSO_LIBERO = 6.0
BRACCIA_DENTRO = 8.0            # le braccia della ferma pendono aperte ad A: si avvicinano al corpo, fino a questo
                                # angolo; si cala di 2 gradi alla volta finche' il braccio non entra nel vestito piu'
                                # che nella ferma (anca spinta in fuori: la mano d'appoggio entrerebbe nella gonna)
MARGINE_VERTICI = 5             # vertici dentro in piu' rispetto alla ferma, per braccio, ancora accettati
BRACCIO_APPOGGIO_FUORI = 3.0    # braccio dal lato d'appoggio scostato dal fianco (l'anca spinge in fuori)
BRACCIO_APPOGGIO_INDIETRO = 4.0
GOMITO_APPOGGIO = 8.0

a = sys.argv[sys.argv.index("--") + 1:]
NOME, OUT = a[0], os.path.abspath(a[1])
sc = bpy.context.scene
rig = bpy.data.objects[NOME + "_rig"]
FERMA = bpy.data.actions["MPFB_Idle_Loop"]
F0, F1 = (int(round(v)) for v in FERMA.frame_range)
LATI = {"l": 1.0, "r": -1.0}   # lato sinistro della persona = +x (guarda verso -y)
LIBERA = "l" if APPOGGIO == "r" else "r"
sa, sl = LATI[APPOGGIO], LATI[LIBERA]

import pose_controllo
P = rig.pose.bones
for pb in P: pb.rotation_mode = "QUATERNION"
ad = rig.animation_data
Mw = rig.matrix_world.to_3x3().normalized(); Mi = Mw.inverted()
def assegna(az):
    ad.action = az
    try:
        if az.slots and ad.action_slot is None: ad.action_slot = az.slots[0]
    except Exception: pass
def agg(): bpy.context.view_layer.update()
def ruota(nome, asse, gradi):
    """ruota l'osso (asse nello spazio del mondo) attorno alla sua testa, figli compresi"""
    pb = P[nome]; R = Matrix.Rotation(math.radians(gradi), 4, Mi @ Vector(asse))
    h = pb.matrix.translation.copy()
    pb.matrix = Matrix.Translation(h) @ R @ Matrix.Translation(-h) @ pb.matrix; agg()
def sposta(nome, v):
    pb = P[nome]; pb.matrix = Matrix.Translation(Mi @ Vector(v)) @ pb.matrix; agg()
def punta(nome, verso):
    """ruota l'osso (rotazione minima) perche' punti verso 'verso' (armatura)"""
    pb = P[nome]; d = (pb.tail - pb.head).normalized(); q = d.rotation_difference(verso.normalized())
    h = pb.matrix.translation.copy()
    pb.matrix = Matrix.Translation(h) @ q.to_matrix().to_4x4() @ Matrix.Translation(-h) @ pb.matrix; agg()
def curve(az):
    try: return az.fcurves
    except AttributeError: return az.layers[0].strips[0].channelbag(az.slots[0]).fcurves   # azioni a strati

# la ferma, fotogramma per fotogramma (basis di ogni osso)
assegna(FERMA); FERMA_BASI = {}
for f in range(F0, F1 + 1):
    sc.frame_set(f); FERMA_BASI[f] = {pb.name: pb.matrix_basis.copy() for pb in P}

def gamba(s, dove, giro_piede, piedi0, lung):
    """IK a due ossa verso la caviglia, ginocchio in avanti; il piede tiene l'orientamento della ferma (piu' il giro)"""
    H = P["thigh_" + s].head.copy(); L1, L2 = lung[s]
    d = dove - H; D = min(d.length, (L1 + L2) * 0.9995); u = d.normalized()
    x = (L1 * L1 - L2 * L2 + D * D) / (2 * D); y = math.sqrt(max(0.0, L1 * L1 - x * x))
    avanti = Mi @ Vector((0, -1, 0)); polo = (avanti - u * avanti.dot(u)).normalized()
    K = H + u * x + polo * y
    punta("thigh_" + s, K - H); punta("calf_" + s, dove - P["calf_" + s].head)
    M = piedi0[s].copy(); R = Matrix.Rotation(math.radians(giro_piede), 4, Mi @ Vector((0, 0, 1)))
    M = Matrix.Translation(P["foot_" + s].head) @ R @ Matrix.Translation(-M.translation) @ M
    P["foot_" + s].matrix = M; agg()

def costruisci(dentro):
    """azione MPFB_Posa_viva con le braccia avvicinate al corpo di dentro[lato] gradi"""
    vecchia = bpy.data.actions.get("MPFB_Posa_viva")
    if vecchia: bpy.data.actions.remove(vecchia)
    assegna(FERMA); sc.frame_set(F0); agg()
    basi0 = {pb.name: pb.matrix_basis.copy() for pb in P}
    piedi0 = {s: P["foot_" + s].matrix.copy() for s in "lr"}
    lung = {s: ((P["calf_" + s].head - P["thigh_" + s].head).length, (P["foot_" + s].head - P["calf_" + s].head).length) for s in "lr"}
    dir0 = {n + s_: (P[n + s_].tail - P[n + s_].head).normalized() for s_ in "lr" for n in ("upperarm_", "lowerarm_", "hand_")}
    # bacino: spostato sopra l'appoggio, un poco giu', inclinato (scende l'anca libera) e girato
    sposta("pelvis", (sa * BACINO_LATO, 0.0, -BACINO_GIU))
    ruota("pelvis", (0, 1, 0), sl * BACINO_ROLLIO)          # +y: il lato +x scende
    ruota("pelvis", (0, 0, 1), sl * BACINO_GIRO)
    # busto al contrario (diviso sulle tre vertebre), testa
    for n in ("spine_01", "spine_02", "spine_03"):
        ruota(n, (0, 1, 0), sl * BUSTO_ROLLIO / 3); ruota(n, (0, 0, 1), sl * BUSTO_GIRO / 3)
    ruota("neck_01", (0, 0, 1), sl * TESTA_GIRO * 0.4); ruota("head", (0, 0, 1), sl * TESTA_GIRO * 0.6)
    ruota("head", (0, 1, 0), sl * TESTA_ROLLIO); ruota("head", (1, 0, 0), -TESTA_CHINA)
    # braccia: prima tornano a pendere come nella ferma (col busto inclinato andrebbero in fuori), poi si avvicinano
    # al corpo, la libera un poco avanti e piegata, quella d'appoggio scostata e un poco indietro
    for s_ in "lr":
        for n in ("upperarm_", "lowerarm_", "hand_"): punta(n + s_, dir0[n + s_])
        ruota("upperarm_" + s_, (0, 1, 0), LATI[s_] * dentro[s_])   # (attorno a +y il braccio che pende va verso -x)
    ruota("upperarm_" + LIBERA, (1, 0, 0), -BRACCIO_LIBERO_AVANTI)
    ruota("lowerarm_" + LIBERA, (1, 0, 0), -GOMITO_LIBERO)
    ruota("hand_" + LIBERA, (1, 0, 0), -POLSO_LIBERO)
    ruota("upperarm_" + APPOGGIO, (0, 1, 0), -sa * BRACCIO_APPOGGIO_FUORI)   # verso il proprio lato
    ruota("upperarm_" + APPOGGIO, (1, 0, 0), BRACCIO_APPOGGIO_INDIETRO)
    ruota("lowerarm_" + APPOGGIO, (1, 0, 0), -GOMITO_APPOGGIO)
    # gambe: l'appoggio resta dov'era, la libera avanti e in fuori con la punta girata
    gamba(APPOGGIO, piedi0[APPOGGIO].translation.copy(), 0.0, piedi0, lung)
    gamba(LIBERA, piedi0[LIBERA].translation + Mi @ Vector((sl * PIEDE_FUORI, -PIEDE_AVANTI, 0.0)), sl * PIEDE_GIRO, piedi0, lung)
    # correzione di ogni osso (basis nuova = delta @ basis della ferma), uguale su tutti i fotogrammi
    delta = {pb.name: pb.matrix_basis @ basi0[pb.name].inverted() for pb in P}
    cambiati = [n for n, d in delta.items() if any(abs(d[i][j] - (1.0 if i == j else 0.0)) > 1e-6 for i in range(4) for j in range(4))]
    viva = FERMA.copy(); viva.name = "MPFB_Posa_viva"; viva.use_fake_user = True   # (resta nel file anche senza utenti)
    assegna(viva); fc = curve(viva)
    for n in cambiati:
        for c in [c for c in fc if c.data_path.startswith(f'pose.bones["{n}"].')]: fc.remove(c)
    for f, vv in FERMA_BASI.items():
        for n in cambiati:
            loc, rot, _ = (delta[n] @ vv[n]).decompose(); pb = P[n]
            pb.location = loc; pb.rotation_quaternion = rot
            pb.keyframe_insert("location", frame=f, group=n); pb.keyframe_insert("rotation_quaternion", frame=f, group=n)
    return viva

# quanto entra ogni braccio nel vestito, sui fotogrammi di prova (vertici dentro, profondita' massima)
CTRL = pose_controllo.Controllo(rig, base=NOME)
PROVA = sorted({F0, (F0 + F1) // 2, F0 + 15, F1 - 14})
def per_braccio(az):
    assegna(az); n = {"l": 0, "r": 0}
    for f in PROVA:
        r = CTRL.fotogramma(f)
        for k, v in r["dove"].items(): n[k.split(" ")[0][-1]] = max(n[k.split(" ")[0][-1]], 0) + v
    return n
base = per_braccio(FERMA)
dentro = {}; prova_ = BRACCIA_DENTRO
while len(dentro) < 2 and prova_ >= 0:   # (mai piu' aperte della ferma)
    az = costruisci({s: dentro.get(s, prova_) for s in "lr"}); n = per_braccio(az)
    print("VIVA prova", prova_, "gradi: vertici dentro", n, "(ferma", base, ")")
    for s in "lr":
        if s not in dentro and n[s] <= base[s] + MARGINE_VERTICI * len(PROVA): dentro[s] = prova_
    prova_ -= 2
for s in "lr": dentro.setdefault(s, prova_ + 2)
viva = costruisci(dentro)
print("VIVA braccia avvicinate di", dentro)
r = CTRL.azione(viva, passo=1); r0 = CTRL.azione(FERMA, passo=1)
print("VIVA_CONTROLLO", json.dumps({"viva": r, "ferma": r0}))
assegna(FERMA)
bpy.ops.wm.save_as_mainfile(filepath=OUT)
