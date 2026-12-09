# Carta dei luoghi, 1/4: ingressi (passo a del piano del suolo, 04/12/2026). SOLA LETTURA del progetto.
# Esegue genera_quartiere.py senza salvare (le mappe dei percorsi vanno accanto a USCITA.pkl, in percorsi_carta) e
# registra i luoghi che il generatore conosce: facce del selciato (strade e piazze), linea della ronda, rettangoli
# pavimentati (cortili, vicoli, lastricati e piazzali dei ruoli, con la funzione che li ha chiesti), orti e giardini.
# Catena (da radice del progetto, Blender 5.2):
#   blender -b --factory-startup --python-exit-code 1 --python strumenti/carta_ingressi.py -- . INGRESSI.pkl
#   blender -b --factory-startup --python-exit-code 1 --python strumenti/carta_calcolo.py -- INGRESSI.pkl CARTA.pkl
#   python strumenti/carta_mappe.py CARTA.pkl DIAGNOSI_DIR MAPPE_DIR      (DIAGNOSI_DIR: mappe.npz, tabella.json, suolo.pkl)
#   python strumenti/foglio_carta.py CARTA.pkl MAPPE_DIR FONTANA_DIR USCITA_DIR
# (python = il Python di Blender, serve numpy)
import os, sys, time, math, pickle
sys.stdout.reconfigure(line_buffering=True)
import numpy as np
a = sys.argv[sys.argv.index("--") + 1:]
radice, uscita = os.path.abspath(a[0]), a[1]
src = os.path.join(radice, "genera_quartiere.py")
codice = open(src, encoding="utf-8").read()
for vecchio, nuovo in [("SALVA         = True", "SALVA         = False"),
                       ('CARTELLA_PERCORSI = os.path.join(os.path.dirname(CARTELLA_RENDER), "anteprime", "percorsi")',
                        'CARTELLA_PERCORSI = r"' + os.path.join(os.path.dirname(uscita), "percorsi_carta") + '"')]:
    assert codice.count(vecchio) == 1, vecchio
    codice = codice.replace(vecchio, nuovo)
g = {"__name__": "carta", "__file__": src}
exec(compile(codice, src, "exec"), g)
import bpy
from mathutils import Vector
from mathutils.geometry import delaunay_2d_cdt

# ------------------------------------------------------------------ registrazione dei luoghi del generatore
REG = dict(pav=[], interni={})
In = g['Interno']
_pav = In.pavimenta
def pavimenta(self, M, x0, y0, x1, y1):
    chi = sys._getframe(1).f_code.co_name
    REG['pav'].append(dict(prefisso=self.prefisso, chi=chi, pol=[tuple(p) for p in g['rett_mondo'](M, x0, y0, x1, y1)]))
    return _pav(self, M, x0, y0, x1, y1)
In.pavimenta = pavimenta
_init = In.__init__
def init(self, *x, **k):
    _init(self, *x, **k); REG['interni'][self.prefisso] = self
In.__init__ = init

t = time.time(); g['main'](); print("TEMPO main", round(time.time() - t, 1))

# ------------------------------------------------------------------ poligoni di partenza
MC = g['mura_orarie']()
dentro = [tuple(p) for p in g['scosta_chiusa'](MC, -5.0)]          # linea interna della ronda (dritta)
fuori = [tuple(p) for p in g['scosta_chiusa'](MC, 3.4)]
ob = bpy.data.objects['Selciato']; mw = ob.matrix_world
selciato = [[tuple((mw @ ob.data.vertices[i].co).xy) for i in f.vertices] for f in ob.data.polygons]

def dentro_pol(P, pol):
    """Punti P (n, 2) dentro il poligono semplice pol (pari-dispari)."""
    pol = np.asarray(pol); x, y = P[:, 0], P[:, 1]; d = np.zeros(len(P), bool)
    for (ax, ay), (bx, by) in zip(pol, np.roll(pol, -1, 0)):
        c = ((ay > y) != (by > y)) & (x < (bx - ax) * (y - ay) / (by - ay + 1e-30) + ax)
        d ^= c
    return d

VICOLI = ('casa', 'riempi_spazi', '_apri', 'applica_eccezioni')
PIAZZALI = ('fabbro', 'falegname', 'conceria')
luoghi_pav = []
for r in REG['pav']:
    if r['prefisso'] == 'Ruoli':
        tipo = 'piazzale' if r['chi'] in PIAZZALI else 'ruolo'
    elif r['chi'] in ('cortile', 'edifici_zone'):
        tipo = 'cortile'
    else:
        tipo = 'vicolo'
    luoghi_pav.append(dict(tipo=tipo, chi=r['chi'], prefisso=r['prefisso'], pol=r['pol']))

orti_voci = []
for pref in ('Accessori', 'Interno'):
    inn = REG['interni'].get(pref)
    for v in (inn.voci if inn else []):
        if v['tipo'] == 'orto':
            orti_voci.append(dict(prefisso=pref, W=v['W'], D=v['D'], M=[list(r) for r in v['M']], tolto=v['tolto']))
ZP = {}
for nome, pol in g['ZONE']:
    ZP.setdefault(nome, []).append(pol)
pickle.dump(dict(selciato=selciato, dentro=dentro, fuori=fuori, luoghi_pav=luoghi_pav, orti_voci=orti_voci,
                 giardini=g['GIARDINI'], zone=g['ZONE'], mura=[tuple(p) for p in MC], strade=g['STRADE'],
                 P_MIN_ORTO=g['P_MIN']['orto']), open(uscita, 'wb'))
print("INGRESSI SCRITTI", len(selciato), "facce di selciato", len(luoghi_pav), "luoghi", len(orti_voci), "orti")
