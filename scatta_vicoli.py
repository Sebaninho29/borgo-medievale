"""
SCATTA_VICOLI - screenshot di controllo dei vicoli da inquadrature fisse (sempre le stesse: prima/dopo confrontabili).
Non salva mai la scena: le texture mancanti (scene copiate in backup senza la cartella textures, percorsi relativi
//textures) si reindirizzano solo in memoria sulla cartella Blender\\textures del progetto.

USO DAL PROMPT DEI COMANDI:
  "C:\\Program Files\\Blender Foundation\\Blender 5.2\\blender.exe" --background SCENA.blend --python scatta_vicoli.py -- ETICHETTA [CARTELLA]
  es. ... --background Blender\\quartiere_mercato.blend --python scatta_vicoli.py -- dopo
  -> anteprime\\percorsi\\vicolo1_dopo.jpg, vicolo2_dopo.jpg, vicolo3_dopo.jpg
"""
import bpy, os, sys, math
from mathutils import Vector

# =======================================================================
#  PARAMETRI
# =======================================================================
QUI = os.path.dirname(os.path.abspath(__file__))
TEXTURE = os.path.join(QUI, "Blender", "textures")          # dove cercare le texture mancanti
USCITA = os.path.join(QUI, "anteprime", "percorsi")         # cartella predefinita degli scatti
# inquadrature: numero, posizione della camera (x, y) e punto mirato (x, y), in metri (vicoli aperti il 03/11/2026)
VISTE = [(1, (-84.83, -7.03), (-84.08, -14.03)),
         (2, (8.92, 29.22), (15.67, 25.22)),
         (3, (-66.58, 5.72), (-68.58, -2.28))]
ALTEZZA_OCCHI = 1.65      # quota della camera (m)
ALTEZZA_MIRA = 1.45       # quota del punto mirato (m)
OBIETTIVO = 20.0          # focale (mm) su sensore da 36 mm
RISOLUZIONE = (1280, 720)
CAMPIONI = 64             # campioni EEVEE (Cycles, se EEVEE non c'e': la meta' con il denoise)
QUALITA_JPEG = 90
# =======================================================================

def argomenti():
    a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    return (a[0] if a else "scatto"), (a[1] if len(a) > 1 else USCITA)

def ripara_texture():
    """Texture con il file mancante: si cercano per nome in TEXTURE (solo in memoria, la scena non si salva)."""
    rimappate = 0
    for im in bpy.data.images:
        if im.source == 'FILE' and im.packed_file is None and not os.path.exists(bpy.path.abspath(im.filepath)):
            nuovo = os.path.join(TEXTURE, os.path.basename(bpy.path.abspath(im.filepath)))
            if os.path.exists(nuovo):
                im.filepath = nuovo; im.reload(); rimappate += 1
    mancanti = [im.name for im in bpy.data.images if im.source == 'FILE' and im.packed_file is None
                and not os.path.exists(bpy.path.abspath(im.filepath))]
    print("Texture reindirizzate:", rimappate, "- ancora mancanti:", len(mancanti), mancanti[:5])

def prepara_render():
    sc = bpy.context.scene
    for motore in ('BLENDER_EEVEE', 'BLENDER_EEVEE_NEXT'):   # il nome cambia fra le versioni di Blender
        try:
            sc.render.engine = motore; break
        except TypeError:
            pass
    if sc.render.engine.startswith('BLENDER_EEVEE'):
        sc.eevee.taa_render_samples = CAMPIONI
    else:
        sc.render.engine = 'CYCLES'; sc.cycles.samples = CAMPIONI // 2; sc.cycles.use_denoising = True
    sc.render.resolution_x, sc.render.resolution_y = RISOLUZIONE; sc.render.resolution_percentage = 100
    sc.render.image_settings.file_format = 'JPEG'; sc.render.image_settings.quality = QUALITA_JPEG
    print("Motore:", sc.render.engine)
    return sc

def main():
    etichetta, cartella = argomenti()
    os.makedirs(cartella, exist_ok=True)
    ripara_texture(); sc = prepara_render()
    dati = bpy.data.cameras.new("Cam_vicoli"); dati.lens = OBIETTIVO; dati.sensor_width = 36.0; dati.clip_start = 0.1
    cam = bpy.data.objects.new("Cam_vicoli", dati); sc.collection.objects.link(cam); sc.camera = cam
    for n, (cx, cy), (mx, my) in VISTE:
        p = Vector((cx, cy, ALTEZZA_OCCHI)); m = Vector((mx, my, ALTEZZA_MIRA))
        cam.location = p; cam.rotation_euler = (m - p).to_track_quat('-Z', 'Y').to_euler()
        sc.render.filepath = os.path.join(cartella, f"vicolo{n}_{etichetta}.jpg")
        bpy.ops.render.render(write_still=True)
        print("Scatto:", sc.render.filepath)

main()
