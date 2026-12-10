# A cosa serve: elenca le posizioni degli oggetti che fanno suono (fontana, pozzo, campanile, insegna, forgia, forno,
# porte, festoni, canne...): centro e dimensioni del riquadro in coordinate mondo di Blender (x est, y nord, z alto).
# Sola lettura: non salva il file. Uso (dalla cartella del progetto):
#   "C:\Program Files\Blender Foundation\Blender 5.2\blender.exe" -b Blender\quartiere_mercato.blend --python strumenti\posizioni_suoni.py
# Le righe utili iniziano con OGG.
import bpy, re
from mathutils import Vector
pat = re.compile(r'(Fontana|Pozzo|Abbever|Torre_Campanaria|Campan|Chiesa|Insegna|Festo|Tend|Luce_|Fabbro|Forno|Ponte|Porta|Fossato_canne|Bandier|Stendard|Locanda|Concer|Vasch|Stall|Mura|Torre)', re.I)
out = []
for o in bpy.data.objects:
    if not pat.search(o.name): continue
    if o.type == 'MESH' and len(o.data.vertices):
        bb = [o.matrix_world @ Vector(c) for c in o.bound_box]
        mn = [min(v[i] for v in bb) for i in range(3)]; mx = [max(v[i] for v in bb) for i in range(3)]
        out.append((o.name, o.type, [round((a + b) / 2, 1) for a, b in zip(mn, mx)], [round(b - a, 1) for a, b in zip(mn, mx)], len(o.data.polygons)))
    else:
        out.append((o.name, o.type, [round(x, 1) for x in o.matrix_world.translation], None, 0))
for r in sorted(out): print('OGG', r)
