# Esporta una persona MPFB per il telefono (non salva il .blend di partenza).
# - toglie lo scheletro UAL e le sue animazioni, tiene MPFB_Idle_Loop (rinominata "Idle") e le pose di mpfb_pose.py
#   (MPFB_Posa_<nome>, rinominate <Nome>: Chiacchiera, Conserte, Fianchi)
# - toglie il corpo base nascosto, la suddivisione, applica le maschere (parti di corpo coperte dai vestiti)
# - ricolora i vestiti in tinta unita (nuove immagini; i file originali non si toccano)
# - riduce tutte le texture a <tex_px> e le impacchetta nel .glb
# - vestiti passati da mpfb_realismo_vestiti.py (materiale con "realismo"): colore gia' tinto e sporcato, piu' la
#   texture di rilievo (normal map), ridotta a <rilievo_px> (predefinito: come le altre)
# - pelle passata da mpfb_pelle.py (materiale con "pelle"): mappa della lucidita' (al piu' 512 px), niente tinta
# Uso: blender -b <persona_mpfb.blend> --python mpfb_esporta.py -- <out.glb> <tex_px> <json_numeri> <tri_max> [rilievo_px]
import bpy, sys, os, json
import numpy as np
sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from stoffe import tinta_di, tingi   # tinte dei vestiti (in comune con mpfb_realismo_vestiti.py)

a = sys.argv[sys.argv.index("--") + 1:]
OUT, TEX, NUMERI = a[0], int(a[1]), a[2]
TRI_MAX = int(a[3]) if len(a) > 3 else 0
TEX_RIL = int(a[4]) if len(a) > 4 else TEX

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
    if az.name != "MPFB_Idle_Loop" and not az.name.startswith("MPFB_Posa_"): bpy.data.actions.remove(az)
for az in list(bpy.data.actions):
    if az.name.startswith("MPFB_Posa_"): az.name = az.name[len("MPFB_Posa_"):].capitalize()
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
VOLTO_RAPPORTO = 0.6   # il viso (gruppo "volto", da mpfb_volti.py) si semplifica meno: 60% dei triangoli invece di r
def decima_passo(o, r, gruppo=None, inverti=False):
    bpy.context.view_layer.objects.active = o
    m = o.modifiers.new("decima", "DECIMATE"); m.ratio = r
    if gruppo:   # peso 0 = protetto (costo del collasso aumentato), peso 1 = semplificato per primo
        m.vertex_group = gruppo; m.invert_vertex_group = inverti; m.vertex_group_factor = 1000.0
    bpy.ops.object.modifier_move_to_index(modifier=m.name, index=0)
    bpy.ops.object.modifier_apply(modifier=m.name)
def tri_volto(o, gruppo="volto"):
    g = o.vertex_groups[gruppo].index
    dentro = {v.index for v in o.data.vertices if any(x.group == g and x.weight > 0.5 for x in v.groups)}
    return sum(len(p.vertices) - 2 for p in o.data.polygons if all(v in dentro for v in p.vertices))
def decima(o, r):
    if r >= 0.999: return
    if "proteggi" in o.vertex_groups:   # orli (mpfb_volti.py): mai semplificati, il resto del capo fino a r
        n, f = tri(o), tri_volto(o, "proteggi")
        decima_passo(o, (f + r * (n - f)) / n, "proteggi", inverti=True)
        numeri.setdefault("protetti", {})[o.name] = {"orlo": f, "orlo_dopo": tri_volto(o, "proteggi"), "totale_dopo": tri(o)}
        return
    if "volto" not in o.vertex_groups or r >= VOLTO_RAPPORTO:   # gia' poco semplificato: il viso segue il resto
        decima_passo(o, r); return
    # due passi: prima il resto del corpo fino a r (viso protetto), poi il viso fino a VOLTO_RAPPORTO (resto protetto)
    n, f = tri(o), tri_volto(o)
    altri = r * (n - f)
    decima_passo(o, (f + altri) / n, "volto", inverti=True)
    n1, f1 = tri(o), tri_volto(o)
    decima_passo(o, (n1 - f1 + f * VOLTO_RAPPORTO) / n1, "volto", inverti=False)
    numeri["volto"] = {"prima": f, "dopo": tri_volto(o), "resto_prima": n - f, "resto_dopo": tri(o) - tri_volto(o)}
if TRI_MAX:
    # (anche i capi piccoli, sotto 800 triangoli: ridurli risparmia poco e sulle forme piegate capovolge triangoli)
    # strati aggiunti da mpfb_strati.py ("fisso"): interi e fuori dal tetto (sono triangoli in piu')
    strati = [o for o in mesh if o.get("fisso")]
    fissi = [o for o in mesh if o not in strati and (any(k in o.name for k in ("eyebrow", "eyelashes", "low-poly", "short02", "braid01")) or tri(o) < 800)]
    barba = [o for o in mesh if "beard" in o.name]
    resto = [o for o in mesh if o not in fissi and o not in barba and o not in strati]
    numeri["triangoli_strati"] = sum(tri(o) for o in strati)
    for o in barba: decima(o, 0.5)
    spazio = TRI_MAX - sum(tri(o) for o in fissi + barba)
    r = max(0.15, min(1.0, spazio / max(1, sum(tri(o) for o in resto))))
    for o in resto: decima(o, r)
    numeri["rapporto_decimazione"] = round(r, 3)
numeri["oggetti"] = {o.name: tri(o) for o in mesh}
numeri["triangoli"] = sum(numeri["oggetti"].values())

# 3. texture: ricolorate dove serve, ridotte a TEX, nuove immagini impacchettate
def nuova_img(src, nome_img, tinta, alfa, molt=None, lato=None, dati=False):
    lato = lato or TEX
    w, h = src.size
    if dati: src.colorspace_settings.name = "Non-Color"   # rilievo: valori grezzi, niente conversione sRGB
    px = np.array(src.pixels[:], dtype=np.float32).reshape(h, w, 4)
    if molt: px[..., :3] *= np.array(molt, dtype=np.float32)
    if tinta: px = tingi(px, tinta)
    img = bpy.data.images.new(nome_img, w, h, alpha=alfa)
    if dati: img.colorspace_settings.name = "Non-Color"
    img.pixels.foreach_set(px.ravel())
    if max(w, h) > lato: img.scale(min(w, lato), min(h, lato))
    img.file_format = "PNG" if alfa else "JPEG"
    img.pack()
    return img

ALFA = ("eyebrow", "eyelashes", "short02", "braid01", "beard", "low-poly")   # trasparenza a taglio (capelli, ciglia, occhi)
tex = {}
# pelle: moltiplicata (valori sRGB) per la tinta "base" della pelle della persona (persone/folla.json), solo se la
# pelle non e' passata da mpfb_pelle.py (che la da' gia')
import folla
_base = folla.riga(nome)["pelle"].get("base")
MOLTIPLICA = {nome + ".body": tuple(_base)} if _base else {}
for mat in {s.material for o in mesh for s in o.material_slots if s.material}:
    nt = mat.node_tree
    bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    tinta = None if mat.get("realismo") else tinta_di(mat.name)   # realismo: tinta gia' nel colore
    molt = None if mat.get("pelle") else MOLTIPLICA.get(mat.name)   # pelle (mpfb_pelle.py): tinta gia' nel colore
    alfa = any(k in mat.name for k in ALFA)
    # rilievo (normal map): nodo collegato al Normal Map; tutti gli altri nodi immagine usano il colore
    ril = [n for n in nt.nodes if n.type == "TEX_IMAGE" and n.image and any(l.to_node.type == "NORMAL_MAP" for l in n.outputs["Color"].links)]
    # lucidita' (mpfb_pelle.py): nodo "Ruvidezza", canale verde -> Roughness (glTF: metallicRoughness)
    lucida = [n for n in nt.nodes if n.type == "TEX_IMAGE" and n.image and n.name.startswith("Ruvidezza")]
    imgs = [n for n in nt.nodes if n.type == "TEX_IMAGE" and n.image and n not in ril and n not in lucida]
    if imgs:
        src = imgs[0].image
        img = nuova_img(src, mat.name.replace(nome + ".", "") + ("_tinta" if tinta else ""), tinta, alfa, molt)
        for n in imgs: n.image = img
        tex[mat.name] = list(img.size)
    for n in ril:
        img = nuova_img(n.image, mat.name.replace(nome + ".", "") + "_rilievo", None, False, lato=TEX_RIL, dati=True)
        n.image = img
        tex[mat.name + "_rilievo"] = list(img.size)
    for n in lucida:
        img = nuova_img(n.image, mat.name.replace(nome + ".", "") + "_ruvidezza", None, False, lato=min(TEX, 512), dati=True)
        n.image = img
        tex[mat.name + "_ruvidezza"] = list(img.size)
    if not alfa:  # opachi: via il collegamento dell'alfa
        for l in list(nt.links):
            if l.to_socket == bsdf.inputs["Alpha"]: nt.links.remove(l)
        bsdf.inputs["Alpha"].default_value = 1.0
        mat.surface_render_method = "DITHERED"
    bsdf.inputs["Metallic"].default_value = 0.0
    # occhi lucidi (riflesso umido del cielo)
    bsdf.inputs["Roughness"].default_value = 0.08 if "low-poly" in mat.name else 0.88
    mat.name = mat.name.replace(nome + ".", "")
numeri["texture"] = tex

# 4. esportazione GLB (scheletro + pelle + una sola animazione)
bpy.ops.export_scene.gltf(filepath=OUT, export_format="GLB", export_animations=True, export_animation_mode="ACTIONS",
                          export_skins=True, export_morph=False, export_apply=False, export_yup=True,
                          export_image_format="WEBP", export_image_quality=80, export_texcoords=True, export_normals=True)
numeri["kb_glb"] = round(os.path.getsize(OUT) / 1024)
numeri["ossa"] = len(rig.data.bones)
json.dump(numeri, open(NUMERI, "w"), indent=1)
print("NUMERI", json.dumps(numeri))
