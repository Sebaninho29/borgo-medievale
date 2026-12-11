# Primo piano di controllo (testa e busto) da 3/4 e di lato. Uso: blender -b f.blend --python mpfb_render_testa.py -- out_base frame
import bpy, sys, math
from mathutils import Vector
a = sys.argv[sys.argv.index("--") + 1:]
sc = bpy.context.scene; sc.frame_set(int(a[1]))
for o in bpy.data.objects:
    if o.name.startswith(("UAL", "Icosphere")) or (o.parent and o.parent.name == "UAL_rig"): o.hide_render = True
rig = next(o for o in bpy.data.objects if o.type == "ARMATURE" and o.name.endswith("_rig") and o.name != "UAL_rig")
testa = rig.matrix_world @ rig.pose.bones["head"].head
sc.render.engine = "BLENDER_WORKBENCH"; sh = sc.display.shading; sh.light = "STUDIO"; sh.color_type = "TEXTURE"
sc.render.resolution_x, sc.render.resolution_y = 800, 800
for i, ang in enumerate((-25, -90, 160)):
    cd = bpy.data.cameras.new("c"); cd.lens = 60
    c = bpy.data.objects.new("cam", cd); sc.collection.objects.link(c)
    r = math.radians(ang); bersaglio = testa + Vector((0, 0, -0.12))
    c.location = bersaglio + Vector((math.sin(r) * 1.1, -math.cos(r) * 1.1, 0.05))
    c.rotation_euler = (bersaglio - c.location).to_track_quat("-Z", "Y").to_euler()
    sc.camera = c; sc.render.filepath = f"{a[0]}_{i}.png"; bpy.ops.render.render(write_still=True)
