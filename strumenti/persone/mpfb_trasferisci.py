# Trasferisce animazioni della Universal Animation Library (Quaternius) sullo scheletro game_engine di MPFB.
# Metodo: per ogni osso, rotazione nel mondo = (posa UAL * riposo UAL^-1) * riposo MPFB; il bacino segue anche lo
# spostamento (scalato sull'altezza). Uso: blender -b file.blend --python mpfb_trasferisci.py -- MPFB_rig UAL_rig Idle_Loop [altre]
import bpy, sys
from mathutils import Matrix, Quaternion

MAPPA = {"head": "Head", "Root": None}
# dita: si tiene solo questa frazione della piega della clip (UAL chiude le mani a pugno): mani rilassate, semiaperte
DITA = 0.30
E_DITO = lambda n: any(k in n for k in ("thumb", "index", "middle", "ring", "pinky"))

def ordine(arm):
    out = []
    def giu(b):
        out.append(b.name)
        for c in b.children: giu(c)
    for b in arm.data.bones:
        if b.parent is None: giu(b)
    return out

def prepara(T, S):
    """ordine delle ossa, matrici di riposo, scala del bacino e correzione di riposo per la coppia di scheletri"""
    ORD = ordine(T)
    restT = {b.name: T.matrix_world @ b.matrix_local for b in T.data.bones}
    restS = {b.name: S.matrix_world @ b.matrix_local for b in S.data.bones}
    scala = (restT["pelvis"].translation.z) / (restS["pelvis"].translation.z)
    # correzione di riposo: ruota ogni osso MPFB perche' punti come il suo omologo UAL a riposo (posa ad A -> posa UAL)
    corr = {}
    for n in restT:
        ns = MAPPA.get(n, n)
        if ns and ns in restS:
            dT = restT[n].to_3x3().col[1].normalized(); dS = restS[ns].to_3x3().col[1].normalized()
            corr[n] = dT.rotation_difference(dS)
    return ORD, restT, restS, scala, corr

def trasferisci(clip, T, S):
    """trasferisce la clip UAL <clip> sullo scheletro T: nuova azione "MPFB_<clip>" (restituita)"""
    ORD, restT, restS, scala, corr = prepara(T, S)
    az = bpy.data.actions[clip]
    S.animation_data_create(); S.animation_data.action = az
    try:
        if az.slots: S.animation_data.action_slot = az.slots[0]
    except Exception: pass
    f0, f1 = (int(round(v)) for v in az.frame_range)
    nuova = bpy.data.actions.new("MPFB_" + clip)
    T.animation_data_create(); T.animation_data.action = nuova
    sc = bpy.context.scene
    for f in range(f0, f1 + 1):
        sc.frame_set(f)
        poseW = {}
        for n in ORD:
            pb = T.pose.bones[n]; b = pb.bone
            ns = MAPPA.get(n, n)
            if ns and ns in S.pose.bones:
                ps = S.matrix_world @ S.pose.bones[ns].matrix
                rot = ps.to_quaternion() @ restS[ns].to_quaternion().inverted() @ corr[n] @ restT[n].to_quaternion()
            else:
                rot = None
            if b.parent is None:
                head = restT[n].translation.copy()
            else:
                rel = restT[b.parent.name].inverted() @ restT[n]
                head = (poseW[b.parent.name] @ rel).translation
                if rot is None: rot = (poseW[b.parent.name] @ rel).to_quaternion()
            if n == "pelvis" and ns in S.pose.bones:
                ps = S.matrix_world @ S.pose.bones[ns].matrix
                head = restT[n].translation + (ps.translation - restS[ns].translation) * scala
            if rot is None: rot = restT[n].to_quaternion()
            poseW[n] = Matrix.LocRotScale(head, rot, None)
        for n in ORD:
            pb = T.pose.bones[n]; b = pb.bone
            if b.parent is None:
                base = restT[n].inverted() @ poseW[n]
            else:
                rel = restT[b.parent.name].inverted() @ restT[n]
                base = rel.inverted() @ poseW[b.parent.name].inverted() @ poseW[n]
            if E_DITO(n):
                base = Quaternion().slerp(base.to_quaternion(), DITA).to_matrix().to_4x4()
            pb.matrix_basis = base
            pb.rotation_mode = "QUATERNION"
            pb.keyframe_insert("rotation_quaternion", frame=f, group=n)
            if n == "pelvis": pb.keyframe_insert("location", frame=f, group=n)
    nuova.use_fake_user = True
    print("trasferita", clip, f0, f1)
    return nuova

if __name__ == "__main__":   # (importato da mpfb_pose.py: solo le funzioni)
    argv = sys.argv[sys.argv.index("--") + 1:]
    NOME_T, NOME_S, CLIP = argv[0], argv[1], argv[2:]
    T, S = bpy.data.objects[NOME_T], bpy.data.objects[NOME_S]
    for c in CLIP: trasferisci(c, T, S)
    T.animation_data.action = bpy.data.actions["MPFB_" + CLIP[0]]
    bpy.ops.wm.save_mainfile()
