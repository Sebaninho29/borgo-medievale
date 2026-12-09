# Carta dei luoghi, 3/4: mappe SVG per luogo e per materiale (passo a, 04/12/2026). uso: python carta_mappe.py CARTA.pkl DIAGNOSI_DIR USCITA_DIR
import sys, os, json, pickle, base64, zlib, struct, html
import numpy as np
carta, diag, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
os.makedirs(OUT, exist_ok=True)
d = pickle.load(open(carta, 'rb')); OV = d['OV']; tri = d['tri']
tab = json.load(open(os.path.join(diag, 'mappe', 'tabella.json'), encoding='utf-8')); gr = tab['griglia']
mz = np.load(os.path.join(diag, 'mappe', 'mappe.npz'))
muro = pickle.load(open(os.path.join(diag, 'suolo.pkl'), 'rb'))['muro']

COL_LUOGO = dict(strada='#8f8f8f', ronda='#d8b98a', orto='#6f4a26', giardino='#3f8f3a', piazzale='#c98d4a',
                 ruolo='#6c7fa6', cortile='#2f6db5', vicolo='#7fb0e0', isolato='#cfe0f2')
NOMI_LUOGO = dict(strada='strade e piazze', ronda='strada di ronda', orto='orti', giardino='giardini',
                  piazzale='piazzali di lavoro (fabbro, falegname, conceria)', ruolo='lastricati degli edifici con un ruolo',
                  cortile='cortili', vicolo='vicoli (davanti alle case, aperti dal controllo dei percorsi)',
                  isolato="resto dello spazio dell'isolato (oggi toppe ed erba; anche sotto le case)")
COL_MAT = {'selciato': '#8a8a8a', 'lastricato': '#aeb6c4', 'terra battuta': '#c9a065', 'orto (terra)': '#6f4a26',
           'giardino (prato)': '#4c9a2a'}
COL_ZONA = dict(mercanti='#c0392b', artigiani='#d35400', borgo='#8e44ad', nobili='#16a085', chiesa='#2c3e50')

def png_rgba(a):
    h, w, _ = a.shape; raw = b''.join(b'\x00' + a[y].tobytes() for y in range(h))
    ch = lambda t, x: struct.pack('>I', len(x)) + t + x + struct.pack('>I', zlib.crc32(t + x) & 0xffffffff)
    return b'\x89PNG\r\n\x1a\n' + ch(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 6, 0, 0, 0)) + ch(b'IDAT', zlib.compress(raw, 6)) + ch(b'IEND', b'')

# sovrapposizione: tetti grigi semitrasparenti, muri neri (griglia da 10 cm della diagnosi, nord in alto)
# griglie della diagnosi con la riga 0 a sud: capovolte per l'immagine (nord in alto)
tetti = (mz['mappa'] == 6)[::-1]
ov = np.zeros(tetti.shape + (4,), np.uint8)
ov[tetti] = (60, 60, 60, 165)
ov[muro.astype(bool)[::-1]] = (0, 0, 0, 255)
sovra = base64.b64encode(png_rgba(ov)).decode()
X0, Y0, P_ = gr['x0'], gr['y0'], gr['passo']; LX, LY = gr['nx'] * P_, gr['ny'] * P_

def svg(colore_di, vb, titolo, larg=1000, extra=''):
    x0, y0, x1, y1 = vb
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{x0} {-y1} {x1 - x0} {y1 - y0}" width="{larg}" '
           f'height="{larg * (y1 - y0) / (x1 - x0):.0f}" style="background:#f4f4f0">']
    sw = (x1 - x0) / larg * 0.8
    for t in tri:
        P = OV[t['f']]
        if P[:, 0].max() < x0 or P[:, 0].min() > x1 or P[:, 1].max() < y0 or P[:, 1].min() > y1:
            continue
        c = colore_di(t)
        out.append('<polygon points="' + ' '.join(f'{x:.3f},{-y:.3f}' for x, y in P) + f'" fill="{c}" stroke="{c}" stroke-width="{sw:.3f}"/>')
    out.append(f'<image href="data:image/png;base64,{sovra}" x="{X0}" y="{-(Y0 + LY)}" width="{LX}" height="{LY}" '
               f'preserveAspectRatio="none" style="image-rendering:pixelated"/>')
    for nome, pol in d['zone']:
        out.append('<polygon points="' + ' '.join(f'{x},{-y}' for x, y in pol) + f'" fill="none" stroke="{COL_ZONA[nome]}" '
                   f'stroke-width="{sw * 2.5:.3f}" stroke-dasharray="{sw * 12:.2f},{sw * 6:.2f}"/>')
    for o in d['orti']:
        out.append('<polygon points="' + ' '.join(f'{x},{-y}' for x, y in o['pol']) + f'" fill="none" stroke="#e0002a" '
                   f'stroke-width="{sw * 2:.3f}" stroke-dasharray="{sw * 5:.2f},{sw * 4:.2f}"/>')
        if o.get('pol_A') and o['pol_A'] != o['pol_nuovo']:
            out.append('<polygon points="' + ' '.join(f'{x},{-y}' for x, y in o['pol_A']) + f'" fill="none" stroke="#00c8ff" '
                       f'stroke-width="{sw * 2:.3f}" stroke-dasharray="{sw * 3:.2f},{sw * 3:.2f}"/>')
        if o['pol_nuovo']:
            out.append('<polygon points="' + ' '.join(f'{x},{-y}' for x, y in o['pol_nuovo']) + f'" fill="none" stroke="#ffe000" stroke-width="{sw * 2.5:.3f}"/>')
        else:
            cx, cy = o['centro']; r = 1.2
            out.append(f'<path d="M{cx - r},{-cy - r}L{cx + r},{-cy + r}M{cx - r},{-cy + r}L{cx + r},{-cy - r}" stroke="#e0002a" stroke-width="{sw * 4:.3f}"/>')
    out.append(extra + '</svg>')
    return '\n'.join(out)

ISO = ('cortile', 'vicolo', 'isolato')
col_luogo = lambda t: COL_LUOGO[t['tipo']]
col_mat = lambda t: COL_MAT[t['mat']]
TUTTO = (-92, -88, 114, 90)
open(os.path.join(OUT, 'carta_luoghi.svg'), 'w', encoding='utf-8').write(svg(col_luogo, TUTTO, 'luoghi', 1400))
open(os.path.join(OUT, 'carta_materiali.svg'), 'w', encoding='utf-8').write(svg(col_mat, TUTTO, 'materiali', 1400))

# ingrandimenti negli stessi punti della diagnosi
punti = [(f"{i['tipo']}_{n}", i['centro'][0], i['centro'][1], max(i['W'], i['D']) / 2 + 4) for n, i in enumerate(tab['impronte'])]
punti += [('ronda_nordovest', -66.7, 65.1, 10), ('ronda_nordest', 63.3, 67.1, 10), ('vicoli_sudovest', -35.7, -32.9, 10),
          ('vicoli_nordest', 38.3, 34.1, 10)]
zoom = []
for nome, cx, cy, m in punti:
    vb = (cx - m, cy - m, cx + m, cy + m)
    for k, f in (('luoghi', col_luogo), ('materiali', col_mat)):
        open(os.path.join(OUT, f'zoom_{nome}_{k}.svg'), 'w', encoding='utf-8').write(svg(f, vb, nome, 460))
    zoom.append((nome, cx, cy, m))

# aree
from collections import Counter
A_l = Counter(); A_m = Counter(); A_lz = Counter()
for t in tri:
    A_l[t['tipo']] += t['area']; A_m[t['mat']] += t['area']
    if t['tipo'] in ISO: A_lz[(t['zona'], t['mat'])] += t['area']
json.dump(dict(luoghi=A_l, materiali=A_m, zone={f'{z}|{m}': v for (z, m), v in A_lz.items()}, punti=zoom,
               orti=[{k: (float(v) if isinstance(v, (np.floating,)) else v) for k, v in o.items() if k not in ('M',)} for o in d['orti']]),
          open(os.path.join(OUT, 'aree.json'), 'w', encoding='utf-8'), indent=1, default=float)
print("MAPPE SCRITTE", len(zoom), "ingrandimenti")
