# Render di controllo di una persona MPFB (Workbench, colori texture), senza lo scheletro UAL. Non salva il .blend.
# Uso: blender -b <file.blend> --python mpfb_render_persona.py -- <out.png> <frame>
import bpy, sys, math
from mathutils import Vector
a = sys.argv[sys.argv.index("--") + 1:]
sc = bpy.context.scene; sc.frame_set(int(a[1]))
for o in list(bpy.data.objects):
    if o.name.startswith(("UAL", "Icosphere")) or (o.parent and o.parent.name == "UAL_rig"): o.hide_render = True
sc.render.engine = "BLENDER_WORKBENCH"
sh = sc.display.shading; sh.light = "STUDIO"; sh.color_type = "TEXTURE"; sh.show_cavity = False
sc.render.resolution_x, sc.render.resolution_y = 900, 1000
sc.world = sc.world or bpy.data.worlds.new("w")
cams = []
for i, ang in enumerate((-30, 150)):
    cd = bpy.data.cameras.new("c"); cd.lens = 50
    c = bpy.data.objects.new("cam%d" % i, cd); sc.collection.objects.link(c)
    r = math.radians(ang); d = 4.2
    c.location = Vector((math.sin(r) * d, -math.cos(r) * d, 1.0))
    c.rotation_euler = (math.radians(90), 0, r)
    cams.append(c)
import os
base, ext = os.path.splitext(a[0])
for i, c in enumerate(cams):
    sc.camera = c; sc.render.filepath = f"{base}_{'fronte' if i == 0 else 'retro'}{ext}"
    bpy.ops.render.render(write_still=True)
