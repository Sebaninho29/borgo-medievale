# A cosa serve: genera il quartiere e scrive la "firma" della scena, per verificare che due generazioni (o due versioni dello script) diano lo stesso risultato.
# Esegue un generatore (di norma senza salvare il .blend, mappe dei percorsi in una cartella a parte) e scrive:
#   USCITA.json      firma per oggetto (vertici, facce, baricentro, hash delle coordinate al mm, materiali)
#                    + stato finale di RNG e RNG_D e numero di aperture
#   USCITA_voci.json case/rimesse/orti dell'interno degli isolati (centro, misure, esito delle correzioni, porta aggiunta)
#   USCITA.npz       vertici di Interno_*, Conceria* e Vicoli_e_cortili* (per case_cambiate.py)
# uso (dalla radice del progetto):
#   blender -b --factory-startup --python-exit-code 1 --python strumenti\firma_generatore.py -- GENERATORE.py USCITA.json CARTELLA_MAPPE [salva]
#   "salva" lascia SALVA = True (sovrascrive la scena del progetto e scrive le mappe in anteprime\percorsi).
# Confronto di due firme: strumenti\confronta_firme.py
import os, sys, json, hashlib, time
import numpy as np
a = sys.argv[sys.argv.index("--") + 1:]
SRC, OUT, MAPPE = a[0], a[1], a[2]
SALVA = len(a) > 3 and a[3] == "salva"
RADICE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # radice del progetto (questo file e' in strumenti\)
codice = open(SRC, encoding="utf-8").read()
for vecchio, nuovo in [("SALVA         = True", "SALVA         = True" if SALVA else "SALVA         = False"),
                       ('CARTELLA_PERCORSI = os.path.join(os.path.dirname(CARTELLA_RENDER), "anteprime", "percorsi")',
                        'CARTELLA_PERCORSI = os.path.join(os.path.dirname(CARTELLA_RENDER), "anteprime", "percorsi")' if SALVA
                        else 'CARTELLA_PERCORSI = r"' + os.path.abspath(MAPPE) + '"')]:
    assert codice.count(vecchio) == 1, vecchio
    codice = codice.replace(vecchio, nuovo)
# __file__ del generatore = quello del progetto, cosi' le cartelle relative allo script restano le solite
g = {"__name__": "firma", "__file__": os.path.join(RADICE, "genera_quartiere.py")}
t = time.time()
exec(compile(codice, SRC, "exec"), g)
R = {}
_perc = g['percorsi']
def _percorsi(inn, *x, **k):
    R['inn'] = inn; return _perc(inn, *x, **k)
g['percorsi'] = _percorsi
g['main']()
print("TEMPO main", round(time.time() - t, 1))
from mathutils import Vector as _V
voci = []
for v in R['inn'].voci:
    c = v['M'] @ _V((v['W'] / 2, v['D'] / 2, 0))
    voci.append(dict(tipo=v['tipo'], esito=v.get('esito', ''), tolto=v['tolto'], c=[round(c.x, 2), round(c.y, 2)],
                     W=round(v['W'], 2), D=round(v['D'], 2), M=[list(r) for r in v['M']], porta=v.get('porta_extra')))
json.dump(voci, open(OUT.replace('.json', '_voci.json'), 'w'))
import bpy
bpy.context.view_layer.update()   # posti di camere e luci aggiornati anche senza salvare
firma = {}; completo = {}   # completo: anche facce, materiali, UV, attributi e posto dell'oggetto (stessa scena davvero)
for o in bpy.data.objects:
    if o.type != 'MESH':
        firma[o.name] = [o.type, [round(v, 3) for v in o.matrix_world.translation]]
        continue
    me = o.data; n = len(me.vertices)
    co = np.empty(n * 3); me.vertices.foreach_get('co', co)
    c = co.reshape(-1, 3).mean(0) if n else np.zeros(3)
    h = hashlib.md5(np.round(co * 1000).astype(np.int64).tobytes()).hexdigest()[:12]
    firma[o.name] = [n, len(me.polygons), [round(float(x), 3) for x in c], h,
                     [s.material.name if s.material else '' for s in o.material_slots][:3]]
for o in bpy.data.objects:
    h = hashlib.md5(np.round(np.array(o.matrix_world) * 1e4).astype(np.int64).tobytes())
    if o.type == 'MESH':
        me = o.data; nl = len(me.loops)
        for quanti, tipo, coll, prop in ((3 * len(me.vertices), np.float32, me.vertices, 'co'), (nl, np.int32, me.loops, 'vertex_index'), (len(me.polygons), np.int32, me.polygons, 'loop_start'),
                                         (len(me.polygons), np.int32, me.polygons, 'material_index'), *((2 * nl, np.float32, u.data, 'uv') for u in me.uv_layers if len(u.data)),
                                         *((len(a.data), np.float32, a.data, 'value') for a in me.attributes if a.data_type == 'FLOAT' and len(a.data))):
            x = np.empty(quanti, tipo); coll.foreach_get(prop, x)
            h.update((np.round(x * 1e4).astype(np.int64) if tipo is np.float32 else x).tobytes())
        h.update(repr([m.name if m else '' for m in me.materials]).encode())
    completo[o.name] = h.hexdigest()[:12]
stato = dict(RNG=hashlib.md5(repr(g['RNG'].getstate()).encode()).hexdigest(),
             RNG_D=hashlib.md5(repr(g['RNG_D'].getstate()).encode()).hexdigest(),
             aperture=len(g['APERTURE']))
json.dump(dict(stato=stato, oggetti=firma, completo=completo), open(OUT, "w"), indent=0, sort_keys=True)
arr = {}
for o in bpy.data.objects:
    if o.type == 'MESH' and o.name.startswith(('Interno_', 'Conceria', 'Vicoli_e_cortili')):
        co = np.empty(len(o.data.vertices) * 3); o.data.vertices.foreach_get('co', co); arr[o.name] = co.reshape(-1, 3)
np.savez_compressed(OUT.replace('.json', '.npz'), **arr)
print("FIRMA", len(firma), "oggetti", stato)
