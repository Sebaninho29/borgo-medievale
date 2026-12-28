"""Texture dei pagliai, disegnate da zero (nessuna immagine di partenza): 'pagliaio' = steli lunghi che ricadono dall'alto,
ripetibile, con la sua normale; 'pagliaio_fili' = a sinistra quattro ciocche sfrangiate con trasparenza, a destra
due chiazze di fili sciolti caduti a terra. Uso: python strumenti\\crea_paglia.py"""
import os, math, random
from PIL import Image, ImageDraw, ImageFilter, ImageChops
D = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'Blender', 'modelli', 'campagna', 'textures'); L = 1024; S = 2
g = random.Random(1348)
TONI = [(214, 180, 104), (196, 158, 84), (226, 196, 126), (178, 140, 72), (206, 172, 98), (160, 124, 62), (190, 160, 96), (232, 206, 142)]
def stelo(ds, x, y, lung, largo, col, quota, piega):
    P = []; a = g.gauss(0, piega); c = g.gauss(0, 0.18)
    for i in range(7):
        t = i / 6; P.append((x + math.sin(a) * lung * t + c * lung * t * t * 0.5, y + lung * t))
    for d, v in zip(ds, (col, quota)):
        for ox in (-L * S, 0, L * S):
            for oy in (-L * S, 0, L * S):
                if max(p[0] for p in P) + ox < -9 or min(p[0] for p in P) + ox > L * S + 9 or P[-1][1] + oy < -9 or P[0][1] + oy > L * S + 9: continue
                d.line([(p[0] + ox, p[1] + oy) for p in P], fill=v, width=largo, joint='curve')
im = Image.new('RGB', (L * S, L * S), (84, 60, 28)); al = Image.new('L', (L * S, L * S), 20); ds = (ImageDraw.Draw(im), ImageDraw.Draw(al)); N = 6200
for i in range(N):   # dal fondo scuro alla superficie chiara
    k = i / N; c = g.choice(TONI); f = (0.46 + 0.56 * k) * g.uniform(0.86, 1.1); stelo(ds, g.uniform(0, L * S), g.uniform(0, L * S), g.uniform(180, 620), g.choice((4, 5, 6, 7)), tuple(min(255, int(v * f)) for v in c), int(40 + 200 * k * g.uniform(.8, 1)), 0.13 if g.random() < .86 else 0.6)
im = im.resize((L, L), Image.LANCZOS); al = al.resize((L, L), Image.LANCZOS); im.save(os.path.join(D, 'pagliaio_diff.png'))
b = al.filter(ImageFilter.GaussianBlur(0.8)); dx = ImageChops.subtract(ImageChops.offset(b, 1, 0), ImageChops.offset(b, -1, 0), 1.3, 128); dy = ImageChops.subtract(ImageChops.offset(b, 0, -1), ImageChops.offset(b, 0, 1), 1.3, 128)
Image.merge('RGB', (dx, dy, Image.new('L', (L, L), 226))).save(os.path.join(D, 'pagliaio_nor.png'))
H = 512; W = 1024; fi = Image.new('RGBA', (2 * W * S, H * S), (170, 134, 70, 0)); d = ImageDraw.Draw(fi)
for q in range(4):   # ciocche: attaccate in alto, sfrangiate in basso
    for i in range(210):
        k = i / 210; x = (q + 0.5 + g.gauss(0, 0.17)) * W * S / 4; x = min(max(x, (q + .06) * W * S / 4), (q + .94) * W * S / 4); y = g.uniform(-60, 160); l = g.uniform(0.35, 0.92) * H * S * (1 - 0.55 * abs(x / (W * S / 4) - q - .5)); a = g.gauss(0, 0.16); f = (0.6 + 0.45 * k) * g.uniform(.85, 1.1)
        P = [(min(max(x + math.sin(a) * l * t * (0.4 + 0.6 * t), q * W * S / 4 + 8), (q + 1) * W * S / 4 - 8), y + l * t) for t in (0, .25, .5, .75, 1)]
        d.line(P, fill=(*[min(255, int(v * f)) for v in g.choice(TONI)], 255), width=g.choice((6, 7, 8)), joint='curve')
for q in range(2):   # chiazze di fili: girati a caso, a mucchietti, piu' radi verso il bordo; ogni chiazza e' un quadrato di circa 0,9 m
    R = H * S / 2; cx, cy = W * S + W * S / 2, R / 2 + q * R; mu = [(g.gauss(0, 0.15), g.gauss(0, 0.15)) for _ in range(4)]
    for i in range(120):
        m = g.choice(mu); u, v = (m[0] + g.gauss(0, 0.09), m[1] + g.gauss(0, 0.09)) if i % 5 else (g.gauss(0, .2), g.gauss(0, .2)); a = g.uniform(0, 6.283); l = g.uniform(0.05, 0.15); c = g.gauss(0, 0.3); f = (0.62 + 0.4 * i / 120) * g.uniform(.85, 1.1); P = []
        if math.hypot(u, v) + l * 1.05 > 0.48: continue   # niente fili tagliati dal bordo dell'immagine
        for t in (-1, -.5, 0, .5, 1): P.append((cx + (u + math.cos(a + c * t) * l * t) * W * S, cy + (v + math.sin(a + c * t) * l * t) * R))
        col = (*[min(255, int(k * f)) for k in g.choice(TONI)], 255); la = g.uniform(0.0035, 0.0055)   # la chiazza e' larga il quadruplo di quanto e' alta: spessore pieno in tutte le direzioni con un poligono
        for p, r in zip(P, P[1:]):
            dx, dy = (r[0] - p[0]) / (W * S), (r[1] - p[1]) / R; n = math.hypot(dx, dy) or 1; ox, oy = -dy / n * la * W * S, dx / n * la * R
            d.polygon([(p[0] + ox, p[1] + oy), (r[0] + ox, r[1] + oy), (r[0] - ox, r[1] - oy), (p[0] - ox, p[1] - oy)], fill=col)
fi.resize((W, H), Image.LANCZOS).save(os.path.join(D, 'pagliaio_fili_diff.png')); print('fatto')
