# Posa ferma naturale per le persone MPFB (dopo mpfb_trasferisci.py, sull'azione trasferita da Idle_Loop di Quaternius).
# - gambe e bacino: posa di riposo di MPFB (gambe dritte, piedi sotto le anche) al posto delle gambe larghe di Idle_Loop
# - braccia lungo i fianchi, gomito appena piegato (calcolate con lo scheletro, fisse)
# - busto, clavicole, collo e testa: resta solo l'oscillazione di Idle_Loop (respiro) attorno alla posa dritta; la rotazione
#   media della clip (che compensava il bacino storto delle gambe larghe) viene tolta
# Modifica l'azione attiva dello scheletro e salva il file.
# Uso: blender -b <persona_mpfb.blend> --python-exit-code 1 --python mpfb_posa_ferma.py -- <scheletro> [apertura_braccia]
import bpy, sys
from mathutils import Vector, Matrix, Quaternion

a = sys.argv[sys.argv.index("--") + 1:]
R = bpy.data.objects[a[0]]
APRE = float(a[1]) if len(a) > 1 else 0.18   # quanto le mani stanno lontane dai fianchi (0 = braccia verticali)
SMORZA = 1.0                                 # parte dell'oscillazione di busto e testa che resta
az = R.animation_data.action
f0, f1 = (int(round(v)) for v in az.frame_range)
sc = bpy.context.scene

GAMBE = ("Root", "pelvis", "thigh", "calf", "foot", "ball")
BRACCIA = ("upperarm", "lowerarm", "hand")
MORBIDE = ("spine", "neck", "head", "clavicle")
def tipo(n):
    if n.startswith(GAMBE): return "gamba"
    if n.startswith(BRACCIA): return "braccio"
    if n.startswith(MORBIDE): return "morbida"
    return None

def curve(azione):
    try:
        return azione.fcurves
    except AttributeError:   # azioni a strati (Blender 4.4+)
        return azione.layers[0].strips[0].channelbag(azione.slots[0]).fcurves

# 1. via le curve di gambe e braccia: si rimettono sotto con valori fissi
fc = curve(az)
for c in list(fc):
    if c.data_path.startswith('pose.bones["'):
        n = c.data_path.split('"')[1]
        if tipo(n) in ("gamba", "braccio"): fc.remove(c)

# 2. braccia lungo i fianchi (spazio dello scheletro, genitori a riposo)
def rot_attorno(M, q):
    h = M.translation.copy()
    return Matrix.Translation(h) @ q.to_matrix().to_4x4() @ Matrix.Translation(-h) @ M
basi = {}
for lato in ("l", "r"):
    bu, bl = R.data.bones["upperarm_" + lato], R.data.bones["lowerarm_" + lato]
    s = 1.0 if bu.head_local.x > 0 else -1.0
    Ru, Rl = bu.matrix_local.copy(), bl.matrix_local.copy()
    d = Vector((s * APRE, -0.06, -1.0)).normalized()                   # in giu', poco in fuori, poco in avanti
    Mu = rot_attorno(Ru, Ru.col[1].xyz.normalized().rotation_difference(d))
    Ml0 = Mu @ Ru.inverted() @ Rl
    d2 = (d + Vector((0.0, -0.28, 0.04))).normalized()                 # avambraccio un po' in avanti (gomito morbido)
    Ml = rot_attorno(Ml0, Ml0.col[1].xyz.normalized().rotation_difference(d2))
    basi["upperarm_" + lato] = (Ru.inverted() @ Mu).to_quaternion()
    basi["lowerarm_" + lato] = ((Ru.inverted() @ Rl).inverted() @ Mu.inverted() @ Ml).to_quaternion()

# 3. chiavi: gambe e braccia fisse; busto e testa smorzati fotogramma per fotogramma
morbide = [pb for pb in R.pose.bones if tipo(pb.name) == "morbida"]
valori = {}
for f in range(f0, f1 + 1):
    sc.frame_set(f)
    valori[f] = {pb.name: pb.rotation_quaternion.copy() for pb in morbide}
media = {}
for pb in morbide:
    s = Quaternion((0, 0, 0, 0)); q0 = valori[f0][pb.name]
    for f in valori:
        q = valori[f][pb.name]; s = s + (q if q.dot(q0) >= 0 else -q)
    media[pb.name] = s.normalized()
for f in range(f0, f1 + 1):
    for pb in morbide:
        osc = media[pb.name].inverted() @ valori[f][pb.name]
        pb.rotation_quaternion = Quaternion().slerp(osc, SMORZA)
        pb.keyframe_insert("rotation_quaternion", frame=f, group=pb.name)
for pb in R.pose.bones:
    if tipo(pb.name) not in ("gamba", "braccio"): continue
    pb.rotation_mode = "QUATERNION"
    pb.location = (0, 0, 0)
    pb.rotation_quaternion = basi.get(pb.name, Quaternion())
    for f in (f0, f1):
        pb.keyframe_insert("rotation_quaternion", frame=f, group=pb.name)
        pb.keyframe_insert("location", frame=f, group=pb.name)
bpy.ops.wm.save_mainfile()
print("POSA_FERMA", R.name, f0, f1, "apertura", APRE)
