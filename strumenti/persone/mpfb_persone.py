# Prova persone MPFB (Blender in background, file separato; NON tocca il borgo ne' il generatore).
# Crea UNA persona (popolano o popolana), vestiti CC0, scheletro game_engine, corpo semplificato (proxy),
# importa lo scheletro UAL (per trasferire poi la posa ferma) e salva <nome>_mpfb.blend.
# Uso: blender -b --python-exit-code 1 --python strumenti/persone/mpfb_persone.py -- <nome> <cartella_uscita> [cupsize=x] [firmness=y]
# (cupsize/firmness sulla riga di comando sostituiscono il "seno" della tabella: per provare varianti senza toccarla)
# (servono MPFB 2.0.18 e i pacchetti MakeHuman caricati in MPFB; i capi nostri sono in persone/capi)
import bpy, sys, json, importlib, os, shutil
from pathlib import Path

argv = sys.argv[sys.argv.index("--") + 1:]
NOME = argv[0]
OUT = Path(argv[1])
RADICE = Path(__file__).resolve().parents[2]   # cartella del progetto (strumenti/persone/questo file)
UAL = str(RADICE / "anteprime" / "prova_persone" / "scaricati" / "Universal Animation Library_Standard_" / "Universal Animation Library[Standard]" / "Unreal-Godot" / "UAL1_Standard.glb")

CAPI = str(RADICE / "persone" / "capi") + "/"   # capi nostri (CC0): persone/capi/<nome>/<nome>.mhclo
PERSONE = {
    # popolano: piu' basso e robusto, mezza eta', barba (tutto CC0)
    "popolano": {"macro": {"gender": 1.0, "age": 0.62, "muscle": 0.62, "weight": 0.62, "height": 0.40, "proportions": 0.5},   # 1,68 m di corpo (1,71 con capelli e stivali)
                 "pelle": "middleage_caucasian_male", "proxy": "male_generic", "capelli": "short02", "sopracciglia": "eyebrow001",
                 "vestiti": ["rehmanpolanski_viking_tunic", "rehmanpolanski_viking_pants", "rehmanpolanski_viking_boots",
                             "rehmanpolanski_beard_viking"]},
    # popolana: piu' bassa e snella, giovane
    # seno: cursori MPFB "cupsize" (volume, 0,5 = medio) e "firmness" (0,5 = medio); nella folla varia da persona a
    # persona (per esempio cupsize 0,40-0,75 nelle donne adulte, piu' basso nelle ragazze); assente = 0,5 e 0,5
    "popolana": {"macro": {"gender": 0.0, "age": 0.45, "muscle": 0.40, "weight": 0.42, "height": 0.545, "proportions": 0.5},   # 1,58 m (cuffia esclusa)
                 "seno": {"cupsize": 0.65, "firmness": 0.48},   # appena piu' pieno della media (versione O; prima 0,5)
                 "pelle": "young_caucasian_female", "proxy": "female_generic", "capelli": None, "sopracciglia": "eyebrow010",
                 # capi fatti da noi con MakeClothes (sartoria/capi) + scarpe di stoffa CC0
                 "vestiti": [CAPI + "borgo_veste_lana", CAPI + "borgo_grembiule", CAPI + "borgo_cuffia_lino", CAPI + "borgo_treccia",
                             "toigo_mj_cloth_shoes"]},
}

bpy.ops.wm.read_factory_settings(use_empty=True)
importlib.import_module("bl_ext.user_default.mpfb")
from bl_ext.user_default.mpfb.services.humanservice import HumanService
from bl_ext.user_default.mpfb.services.targetservice import TargetService
from bl_ext.user_default.mpfb.services.assetservice import AssetService

def trova(nome, sub, est):
    if os.path.isabs(nome):   # capo nostro: <cartella>/<nome>/<nome>.mhclo
        p = os.path.join(nome, os.path.basename(nome) + est)
        if os.path.exists(p): return p
    p = AssetService.find_asset_absolute_path(nome + est, sub)
    if not p: raise FileNotFoundError(f"{sub}/{nome}{est}")
    return p

d = PERSONE[NOME]
macro = TargetService.get_default_macro_info_dict(); macro.update(d["macro"])
SENO = {"cupsize": 0.5, "firmness": 0.5}; SENO.update(d.get("seno") or {})
for x in argv[2:]:
    k, v = x.split("="); SENO[k] = float(v)
assert set(SENO) == {"cupsize", "firmness"} and all(0.0 <= x <= 1.0 for x in SENO.values()), SENO
macro.update(SENO); print("SENO", NOME, SENO)
macro["race"] = {"asian": 0.0, "caucasian": 1.0, "african": 0.0}
corpo = HumanService.create_human(macro_detail_dict=macro)
corpo.name = NOME
rig = HumanService.add_builtin_rig(corpo, "game_engine"); rig.name = NOME + "_rig"
# corpo semplificato (come fa MPFB quando carica un personaggio con proxy): il corpo base viene nascosto
proxy = HumanService.add_mhclo_asset(trova(d["proxy"], "proxymeshes", ".proxy"), corpo, asset_type="Proxymeshes", material_type="NONE")
proxy.name = NOME + "_corpo"
m = corpo.modifiers.new("Hide base mesh", "MASK"); m.vertex_group = "body"; m.invert_vertex_group = True
HumanService.set_character_skin(trova(d["pelle"], "skins", ".mhmat"), corpo, bodyproxy=proxy, skin_type="GAMEENGINE")
HumanService.add_mhclo_asset(trova("low-poly", "eyes", ".mhclo"), corpo, asset_type="Eyes", material_type="GAMEENGINE")
HumanService.add_mhclo_asset(trova(d["sopracciglia"], "eyebrows", ".mhclo"), corpo, asset_type="Eyebrows", material_type="GAMEENGINE")
if d["capelli"]: HumanService.add_mhclo_asset(trova(d["capelli"], "hair", ".mhclo"), corpo, asset_type="Hair", material_type="GAMEENGINE")
for v in d["vestiti"]:
    HumanService.add_mhclo_asset(trova(v, "clothes", ".mhclo"), corpo, asset_type="Clothes", material_type="GAMEENGINE")

# gonne nostre (veste, grembiule): il peso di cosce e polpacci si divide in parti uguali tra le due cosce, cosi' la gonna
# segue la media delle gambe e resta dritta tra le due (non si gonfia ne' si storce con le gambe divaricate)
for o in bpy.data.objects:
    if o.type != "MESH" or not any(k in o.name for k in ("borgo_veste", "borgo_grembiule")): continue
    nomi = {g.index: g.name for g in o.vertex_groups}
    gl = o.vertex_groups.get("thigh_l") or o.vertex_groups.new(name="thigh_l")
    gr = o.vertex_groups.get("thigh_r") or o.vertex_groups.new(name="thigh_r")
    for v in o.data.vertices:
        tot = 0.0
        for g in v.groups:
            if nomi[g.group].startswith(("thigh", "calf")):
                tot += g.weight; g.weight = 0.0
        if tot:
            gl.add([v.index], tot / 2, "REPLACE"); gr.add([v.index], tot / 2, "REPLACE")

# scheletro UAL (Quaternius, CC0) per la posa ferma
bpy.ops.import_scene.gltf(filepath=UAL)
ual = next(o for o in bpy.context.scene.objects if o.type == "ARMATURE" and o != rig)
ual.name = "UAL_rig"

OUT.mkdir(parents=True, exist_ok=True)
# texture accanto ai .blend (niente percorsi in AppData): OUT/textures/<cartella dell'asset>/<file>, percorsi relativi
FILE_BLEND = OUT / f"{NOME}_mpfb.blend"
bpy.ops.wm.save_as_mainfile(filepath=str(FILE_BLEND))
for img in bpy.data.images:
    src = bpy.path.abspath(img.filepath)
    if not img.filepath or not os.path.exists(src): continue
    if str(RADICE).lower() in os.path.abspath(src).lower(): continue       # gia' nel progetto (capi nostri)
    dest = OUT / "textures" / os.path.basename(os.path.dirname(src)) / os.path.basename(src)
    dest.parent.mkdir(parents=True, exist_ok=True)
    if not dest.exists(): shutil.copy2(src, dest)
    img.filepath = bpy.path.relpath(str(dest))
for img in bpy.data.images:
    if img.filepath and not img.filepath.startswith("//"): img.filepath = bpy.path.relpath(bpy.path.abspath(img.filepath))
bpy.ops.wm.save_as_mainfile(filepath=str(FILE_BLEND))
print("PERCORSI_TEXTURE", sorted({img.filepath for img in bpy.data.images if img.filepath}))

info = {}
dg = bpy.context.evaluated_depsgraph_get()
for o in bpy.data.objects:
    if o.type != "MESH" or o.parent == ual or (o.parent and o.parent.name == "UAL_rig"): continue
    ev = o.evaluated_get(dg); me = ev.to_mesh()
    tri = sum(len(p.vertices) - 2 for p in me.polygons); ev.to_mesh_clear()
    info[o.name] = {"tri_visibili": tri, "modificatori": [(x.type, x.name) for x in o.modifiers],
                    "materiali": [s.material.name for s in o.material_slots if s.material]}
print("RIASSUNTO", json.dumps(info, indent=1))
print("FATTO", NOME)
