# Esporta una persona MPFB per il telefono (non salva il .blend di partenza).
# - toglie lo scheletro UAL e le sue animazioni, tiene solo MPFB_Idle_Loop (rinominata "Idle")
# - toglie il corpo base nascosto, la suddivisione, applica le maschere (parti di corpo coperte dai vestiti)
# - ricolora i vestiti in tinta unita (nuove immagini; i file originali non si toccano)
# - riduce tutte le texture a <tex_px> e le impacchetta nel .glb
# Uso: blender -b <persona_mpfb.blend> --python mpfb_esporta.py -- <out.glb> <tex_px> <json_numeri> <tri_max>
import bpy, sys, json
import numpy as np

a = sys.argv[sys.argv.index("--") + 1:]
OUT, TEX, NUMERI = a[0], int(a[1]), a[2]
TRI_MAX = int(a[3]) if len(a) > 3 else 0

# tinte (r, g, b) lineari approssimate e contrasto della trama originale (0 = tinta piatta, 1 = trama intera)
TINTE = {
    # valori sRGB (come sono salvati i pixel delle PNG): la prima prova usava valori troppo scuri (tunica quasi nera)
    "viking_tunic": ((0.52, 0.38, 0.24), 0.0, True),   # lana bruna chiara, tinta unita: via cotta di maglia e aquila sul petto
    "viking_pants": ((0.30, 0.26, 0.21), 0.35),   # lana bruno-grigia
    "fisherman_sweater": ((0.62, 0.55, 0.42), 0.60),  # (non piu' usato) lana grezza
    "long_full_skirt": ((0.45, 0.20, 0.15), 0.25),   # (non piu' usato) robbia spenta
}

sc = bpy.context.scene
rig = next(o for o in sc.objects if o.type == "ARMATURE" and o.name.endswith("_rig") and o.name != "UAL_rig")
nome = rig.name[:-4]

# 1. via lo scheletro UAL, i suoi figli e le azioni che non servono
ual = bpy.data.objects.get("UAL_rig")
via = [o for o in sc.objects if o.name.startswith("Icosphere")]
if ual: via += [ual] + list(ual.children_recursive)
via.append(bpy.data.objects[nome])  # corpo base (nascosto dal proxy)
for o in via: bpy.data.objects.remove(o, do_unlink=True)
for az in list(bpy.data.actions):
    if az.name != "MPFB_Idle_Loop": bpy.data.actions.remove(az)
az = bpy.data.actions["MPFB_Idle_Loop"]; az.name = "Idle"
rig.animation_data.action = az

# 2. modificatori: via la suddivisione, maschere applicate (servono mesh senza shape key)
mesh = [o for o in sc.objects if o.type == "MESH"]
for o in mesh:
    bpy.context.view_layer.objects.active = o
    if o.data.shape_keys:
        o.active_shape_key_index = 0
        bpy.ops.object.shape_key_remove(all=True, apply_mix=True)
    for m in list(o.modifiers):
        if m.type == "SUBSURF": o.modifiers.remove(m)
    for m in list(o.modifiers):
        if m.type == "MASK": bpy.ops.object.modifier_apply(modifier=m.name)
    o.name = o.name.replace(nome + ".", "")

def tri(o): return sum(len(p.vertices) - 2 for p in o.data.polygons)
numeri = {"prima": {o.name: tri(o) for o in mesh}}

# 2b. decimazione verso TRI_MAX: capelli, sopracciglia e occhi intatti (sono "carte" trasparenti), barba al massimo a meta'
def decima(o, r):
    if r >= 0.999: return
    bpy.context.view_layer.objects.active = o
    m = o.modifiers.new("decima", "DECIMATE"); m.ratio = r
    bpy.ops.object.modifier_move_to_index(modifier=m.name, index=0)
    bpy.ops.object.modifier_apply(modifier=m.name)
if TRI_MAX:
    fissi = [o for o in mesh if any(k in o.name for k in ("eyebrow", "low-poly", "short02", "braid01"))]
    barba = [o for o in mesh if "beard" in o.name]
    resto = [o for o in mesh if o not in fissi and o not in barba]
    for o in barba: decima(o, 0.5)
    spazio = TRI_MAX - sum(tri(o) for o in fissi + barba)
    r = max(0.15, min(1.0, spazio / max(1, sum(tri(o) for o in resto))))
    for o in resto: decima(o, r)
    numeri["rapporto_decimazione"] = round(r, 3)
numeri["oggetti"] = {o.name: tri(o) for o in mesh}
numeri["triangoli"] = sum(numeri["oggetti"].values())

# 3. texture: ricolorate dove serve, ridotte a TEX, nuove immagini impacchettate
def nuova_img(src, nome_img, tinta, alfa, molt=None):
    w, h = src.size
    px = np.array(src.pixels[:], dtype=np.float32).reshape(h, w, 4)
    if molt: px[..., :3] *= np.array(molt, dtype=np.float32)
    if tinta:
        col, k = tinta[0], tinta[1]
        lum = px[..., :3] @ np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)
        m = max(float(lum[px[..., 3] > 0.5].mean()) if (px[..., 3] > 0.5).any() else float(lum.mean()), 1e-3)
        f = 1.0 + k * (lum / m - 1.0)
        if len(tinta) > 2 and tinta[2]:   # trama di lana nuova (fili e rumore) al posto del disegno originale
            yy, xx = np.mgrid[0:h, 0:w] / max(w, h)
            fili = 220
            trama = np.where((np.floor(fili * xx) + np.floor(fili * yy)) % 2 > 0, np.cos(2 * np.pi * fili * yy), np.cos(2 * np.pi * fili * xx))
            rng = np.random.default_rng(5); r = rng.standard_normal((h // 32 + 1, w // 32 + 1))
            macchie = np.kron(r, np.ones((32, 32)))[:h, :w]
            f = f + 0.05 * trama + 0.025 * macchie
        px[..., :3] = np.clip(np.array(col, dtype=np.float32) * f[..., None], 0, 1)
    img = bpy.data.images.new(nome_img, w, h, alpha=alfa)
    img.pixels.foreach_set(px.ravel())
    if max(w, h) > TEX: img.scale(min(w, TEX), min(h, TEX))
    img.file_format = "PNG" if alfa else "JPEG"
    img.pack()
    return img

ALFA = ("eyebrow", "short02", "braid01", "beard", "low-poly")   # trasparenza a taglio (capelli, ciglia, occhi)
tex = {}
# pelle: moltiplicata (valori sRGB), per una pelle meno pallida (popolana al sole)
MOLTIPLICA = {"popolana.body": (0.93, 0.83, 0.73)}
for mat in {s.material for o in mesh for s in o.material_slots if s.material}:
    nt = mat.node_tree
    bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    tinta = next((v for k, v in TINTE.items() if k in mat.name), None)
    molt = MOLTIPLICA.get(mat.name)
    alfa = any(k in mat.name for k in ALFA)
    imgs = [n for n in nt.nodes if n.type == "TEX_IMAGE" and n.image]
    if imgs:
        src = imgs[0].image
        img = nuova_img(src, mat.name.replace(nome + ".", "") + ("_tinta" if tinta else ""), tinta, alfa, molt)
        for n in imgs: n.image = img
        tex[mat.name] = list(img.size)
    if not alfa:  # opachi: via il collegamento dell'alfa
        for l in list(nt.links):
            if l.to_socket == bsdf.inputs["Alpha"]: nt.links.remove(l)
        bsdf.inputs["Alpha"].default_value = 1.0
        mat.surface_render_method = "DITHERED"
    bsdf.inputs["Metallic"].default_value = 0.0
    bsdf.inputs["Roughness"].default_value = 0.88 if "low-poly" not in mat.name else 0.3
    mat.name = mat.name.replace(nome + ".", "")
numeri["texture"] = tex

# 4. esportazione GLB (scheletro + pelle + una sola animazione)
bpy.ops.export_scene.gltf(filepath=OUT, export_format="GLB", export_animations=True, export_animation_mode="ACTIONS",
                          export_skins=True, export_morph=False, export_apply=False, export_yup=True,
                          export_image_format="WEBP", export_image_quality=80, export_texcoords=True, export_normals=True)
import os
numeri["kb_glb"] = round(os.path.getsize(OUT) / 1024)
numeri["ossa"] = len(rig.data.bones)
json.dump(numeri, open(NUMERI, "w"), indent=1)
print("NUMERI", json.dumps(numeri))
