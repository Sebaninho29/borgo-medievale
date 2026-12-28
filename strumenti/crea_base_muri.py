"""Foglie secche e sassolini sparsi alla base dei muri (genera_quartiere.py, base_muri), disegnati da zero: un quadrato di 512 px
con trasparenza diviso in quattro riquadri: in basso due chiazze di foglie, in alto due di sassolini.
Uso: python strumenti\\crea_base_muri.py"""
import os, math, random
from PIL import Image, ImageDraw, ImageFilter
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'Blender', 'modelli', 'campagna', 'textures')
S = 1024; g = random.Random(1311)   # ogni riquadro a 1024 px, poi ridotto a 256
def posto(largo):
    while True:
        x, y = g.gauss(0, 0.2), g.gauss(0, 0.2)
        if math.hypot(x, y) + largo < 0.46: return (x + .5) * S, (y + .5) * S
def foglia(im, x, y, l, a, c):
    """Foglia lobata di quercia o ovale, accartocciata: meta' in luce e meta' in ombra, nervatura, ombra a terra."""
    lob = g.random() < .6; N = 28; P = []
    for i in range(N + 1):
        t = i / N; w = math.sin(math.pi * t ** .8) * (.3 if lob else .24) * (1 + (.3 * math.sin(t * 19) if lob else 0)); P.append((t - .5, w))
    piega = g.uniform(-.25, .25); ca, sa = math.cos(a), math.sin(a); M = lambda u, v: (x + (u * ca - (v + piega * u * u) * sa) * l, y + (u * sa + (v + piega * u * u) * ca) * l)
    sotto = [M(u, w) for u, w in P]; sopra = [M(u, -w * .92) for u, w in P]; d = ImageDraw.Draw(im)
    om = Image.new('L', im.size, 0); ImageDraw.Draw(om).polygon([(p + 3, q + 5) for p, q in sotto + sopra[::-1]], fill=130); im.paste((58, 44, 28), (0, 0), om.filter(ImageFilter.GaussianBlur(2)))
    asse = [M(u, 0) for u, _ in P]; k = g.uniform(.72, .86)
    d.polygon(sotto + asse[::-1], fill=(*c, 255)); d.polygon(sopra + asse[::-1], fill=(*[int(v * k) for v in c], 255)); d.line(asse + [M(.62, .0)], fill=(*[int(v * .55) for v in c], 255), width=max(3, int(l * .025)))
    for i in range(4, N - 4, 4): d.line([asse[i], tuple((p + q) / 2 for p, q in zip(asse[i + 2], sotto[i + 2]))], fill=(*[int(v * .72) for v in c], 255), width=2); d.line([asse[i], tuple((p + q) / 2 for p, q in zip(asse[i + 2], sopra[i + 2]))], fill=(*[int(v * .6) for v in c], 255), width=2)
def sasso(im, x, y, r):
    """Scheggia di pietra spigolosa e schiacciata: tinte calde vicine alla terra, faccia di sopra appena piu' chiara dei fianchi."""
    c = g.choice(((128, 104, 78), (112, 90, 66), (142, 120, 92), (120, 94, 66), (98, 80, 62))); a = g.uniform(0, 6.28); sx = g.uniform(.55, .85); n = g.choice((5, 6, 7))
    P = [(math.cos(t) * r * q, math.sin(t) * r * sx * q) for i in range(n) for t in [(i + g.uniform(-.25, .25)) * 6.283 / n] for q in [g.uniform(.82, 1.12)]]
    P = [(x + u * math.cos(a) - v * math.sin(a), y + u * math.sin(a) + v * math.cos(a)) for u, v in P]; d = ImageDraw.Draw(im); o = r * .1
    d.polygon([(u + o, v + o * 1.4) for u, v in P], fill=(46, 36, 25, 255))
    C = [(x + (u - x) * .74 - o * .6, y + (v - y) * .74 - o) for u, v in P]
    for i in range(n): k = i - 1; t = math.atan2((P[i][1] + P[k][1]) / 2 - y, (P[i][0] + P[k][0]) / 2 - x); q = .84 - .16 * math.cos(t - .95); d.polygon([P[k], P[i], C[i], C[k]], fill=(*[int(v * q) for v in c], 255))
    d.polygon(C, fill=(*c, 255))
    for _ in range(9): q = g.uniform(.82, 1.1); u, v = x - o * .6 + g.gauss(0, r * .24), y - o + g.gauss(0, r * .2); e = r * g.uniform(.04, .11); d.ellipse((u - e, v - e, u + e, v + e), fill=(*[int(w * q) for w in c], 255))
A = Image.new('RGBA', (512, 512)); FOGLIE = ((132, 92, 48), (150, 112, 62), (112, 74, 38), (160, 130, 74), (124, 100, 58), (98, 70, 42))
for k in range(4):
    im = Image.new('RGBA', (S, S), (104, 82, 52, 0))
    if k < 2:
        for i in range(9 if k else 6): l = g.uniform(.13, .2); foglia(im, *posto(l * .55), l * S, g.uniform(0, 6.28), g.choice(FOGLIE))
    else:
        for i in range(9 if k == 2 else 6): r = g.uniform(.012, .03) * (1.5 if i < 2 else 1); sasso(im, *posto(r * 1.4), r * S)
    A.paste(im.resize((256, 256), Image.LANCZOS), (k % 2 * 256, 256 - k // 2 * 256))
A.save(os.path.join(OUT, 'base_foglie.png')); print('fatto')
