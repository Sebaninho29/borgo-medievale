"""
SCATTA_DALL_ALTO - viste dall'alto (camera ortogonale, nord in alto) dei vicoli ciechi e della conceria, da
inquadrature fisse: prima/dopo confrontabili. Per ogni vista due scatti: "alto" (con i tetti) e "pianta" (sezione
tagliata a ALTEZZA_SEZIONE m, mostra il suolo sotto tetti e gronde).
Non salva mai la scena: le texture mancanti (scene copiate in backup senza la cartella textures, percorsi relativi
//textures) si reindirizzano solo in memoria sulla cartella Blender\\textures del progetto.

USO DAL PROMPT DEI COMANDI:
  "C:\\Program Files\\Blender Foundation\\Blender 5.2\\blender.exe" --background SCENA.blend --python scatta_dall_alto.py -- ETICHETTA [opzioni]
  opzioni (facoltative, nella forma chiave=valore):
    cartella=CARTELLA           dove salvare (predefinita: anteprime\\ciechi)
    viste=vicolo3,conceria      solo queste viste (predefinite: tutte quelle di VISTE)
    segni=ciechi.json           segni colorati dall'analisi dei vicoli ciechi (arancio = vicolo cieco,
    avanti=ciechi_avanti.json   viola = strettoia della conceria, azzurro = collegamento possibile)
  es. ... --background Blender\\quartiere_mercato.blend --python scatta_dall_alto.py -- dopo viste=vicolo3,vicolo5,conceria
  -> anteprime\\ciechi\\vicolo3_alto_dopo.jpg, vicolo3_pianta_dopo.jpg, ...
"""
import bpy, bmesh, os, sys, json

# =======================================================================
#  PARAMETRI
# =======================================================================
QUI = os.path.dirname(os.path.abspath(__file__))
TEXTURE = os.path.join(QUI, "Blender", "textures")          # dove cercare le texture mancanti
USCITA = os.path.join(QUI, "anteprime", "ciechi")           # cartella predefinita degli scatti
# inquadrature: nome, centro (x, y) in metri, lato del riquadro (m). Centri = punte dei vicoli ciechi trovati
# dal controllo dei percorsi il 02/12/2026, e il cortile della conceria
VISTE = [("vicolo1", (-25.08, -67.28), 32.0),
         ("vicolo2", (28.42, -72.78), 32.0),
         ("vicolo3", (27.67, 9.22), 32.0),
         ("vicolo4", (-73.33, 35.97), 32.0),
         ("vicolo5", (-69.58, 54.47), 32.0),
         ("conceria", (21.14, -66.68), 26.0)]
QUOTA_CAMERA = 80.0       # quota della camera (m)
ALTEZZA_SEZIONE = 3.5     # vista "pianta": si taglia tutto cio' che sta sopra (sotto tetti e gronde)
RISOLUZIONE = 1000        # pixel per lato (immagini quadrate)
CAMPIONI = 32             # campioni EEVEE (Cycles, se EEVEE non c'e': la meta' con il denoise)
QUALITA_JPEG = 90
COLORI = dict(cieco=(1.0, 0.45, 0.0), collegamento=(0.1, 0.6, 1.0), strettoia=(0.9, 0.2, 0.85))
# =======================================================================

def argomenti():
    a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    etichetta = a[0] if a and "=" not in a[0] else "scatto"
    opz = dict(x.split("=", 1) for x in a if "=" in x)
    return etichetta, opz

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
    sc.render.resolution_x = sc.render.resolution_y = RISOLUZIONE; sc.render.resolution_percentage = 100
    sc.render.image_settings.file_format = 'JPEG'; sc.render.image_settings.quality = QUALITA_JPEG
    print("Motore:", sc.render.engine)
    return sc

def materiale(nome, col):
    m = bpy.data.materials.new(nome); m.use_nodes = True
    nt = m.node_tree; nt.nodes.clear()
    e = nt.nodes.new('ShaderNodeEmission'); e.inputs['Color'].default_value = (*col, 1); e.inputs['Strength'].default_value = 3.0
    o = nt.nodes.new('ShaderNodeOutputMaterial'); nt.links.new(e.outputs[0], o.inputs[0])
    return m

def segni(sc, nome, punti, lato, col, z=0.12):
    """Quadratini colorati (luminosi, senza ombre) appoggiati al suolo."""
    bm = bmesh.new(); h = lato / 2
    for (x, y) in punti:
        bm.faces.new([bm.verts.new((x + dx, y + dy, z)) for dx, dy in ((-h, -h), (h, -h), (h, h), (-h, h))])
    me = bpy.data.meshes.new(nome); bm.to_mesh(me); bm.free()
    ob = bpy.data.objects.new(nome, me); ob.data.materials.append(materiale(nome, col)); sc.collection.objects.link(ob)

def aggiungi_segni(sc, opz):
    """Segni dall'analisi dei vicoli ciechi (file JSON dell'analisi del 02/12/2026), se richiesti."""
    if 'segni' not in opz:
        return
    rep = json.load(open(opz['segni'], encoding="utf-8"))
    avanti = json.load(open(opz['avanti'], encoding="utf-8")) if 'avanti' in opz else None
    for c in rep.get('ciechi', []):
        segni(sc, f"cieco{c['n']}", c['celle'], 0.3, COLORI['cieco'])
        if avanti:
            v = avanti[c['n'] - 1]['avanti']
            p = v.get('rispettando 2,5 m dagli edifici fissi') or v.get('solo senza attraversare edifici fissi')
            if p:
                segni(sc, f"collegamento{c['n']}", p['linea'][::2], 0.22, COLORI['collegamento'], z=0.14)
    if 'conceria' in rep:
        segni(sc, "strettoia", rep['conceria']['celle'], 0.26, COLORI['strettoia'])

def main():
    etichetta, opz = argomenti()
    cartella = opz.get('cartella', USCITA); os.makedirs(cartella, exist_ok=True)
    scelte = opz['viste'].split(",") if 'viste' in opz else [v[0] for v in VISTE]
    ignote = [n for n in scelte if n not in [v[0] for v in VISTE]]
    if ignote:
        raise SystemExit(f"Viste sconosciute: {ignote} (disponibili: {[v[0] for v in VISTE]})")
    ripara_texture(); sc = prepara_render(); aggiungi_segni(sc, opz)
    dati = bpy.data.cameras.new("Cam_alto"); dati.type = 'ORTHO'; dati.clip_end = QUOTA_CAMERA + 20.0
    cam = bpy.data.objects.new("Cam_alto", dati); sc.collection.objects.link(cam); sc.camera = cam
    for nome, (x, y), lato in VISTE:
        if nome not in scelte:
            continue
        cam.location = (x, y, QUOTA_CAMERA); cam.rotation_euler = (0, 0, 0); dati.ortho_scale = lato
        for tipo, clip in (("alto", 0.1), ("pianta", QUOTA_CAMERA - ALTEZZA_SEZIONE)):
            dati.clip_start = clip
            sc.render.filepath = os.path.join(cartella, f"{nome}_{tipo}_{etichetta}.jpg")
            bpy.ops.render.render(write_still=True)
            print("Scatto:", sc.render.filepath)

main()
