# A cosa serve: disegna le foglie (e i ciuffi d'erba con i fiori) degli alberi della campagna. Nessuna immagine di partenza.
# uso: python strumenti\crea_foglie.py   -> Blender\modelli\campagna\textures\<specie>_leaves_diff.png e ciuffo_<n>.png
# Ogni immagine delle foglie ha 2 x 2 foglie diverse (tono e forma), sfondo trasparente col colore medio (niente aloni).
import os, math, random
from PIL import Image, ImageDraw, ImageFilter
QUI = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(QUI, 'Blender', 'modelli', 'campagna', 'textures'); os.makedirs(OUT, exist_ok=True)
L = 512
# colore (sRGB), forma: mezza larghezza in funzione di t (0 = picciolo, 1 = punta), lobi (quanti, profondita')
SPECIE = {
    'quercia': dict(c=(86, 104, 44), larg=0.30, picco=0.62, lobi=(4.5, 0.30)),
    'pioppo': dict(c=(104, 124, 60), larg=0.40, picco=0.34, lobi=(14, 0.05)),
    'melo': dict(c=(92, 116, 52), larg=0.29, picco=0.5, lobi=(18, 0.04)),
    'biancospino': dict(c=(74, 98, 42), larg=0.33, picco=0.6, lobi=(3, 0.36)),
}
def foglia(sp, rng, frutto=False):
    im = Image.new('RGBA', (L, L), (*sp['c'], 0)); d = ImageDraw.Draw(im)
    if frutto:   # melo: una foglia su quattro e' una mela piccola ancora mezza verde
        for k in range(60):
            r = L * 0.23 * (1 - k / 60); o = k * 0.9
            t = k / 60; c = tuple(int(a + (b - a) * t) for a, b in zip((128, 60, 34), (190, 128, 66)))
            d.ellipse((L / 2 - r - o * .5, L / 2 - r - o * .5, L / 2 + r - o * .5, L / 2 + r - o * .5), fill=(*c, 255))
        return im
    k = rng.uniform(0.84, 1.16); g = rng.uniform(-8, 8)
    base = tuple(max(0, min(255, int(v * k + dv))) for v, dv in zip(sp['c'], (g, g * .4, -g * .3)))
    n, prof = sp['lobi']; f = rng.uniform(0, 1); piega = rng.uniform(-0.05, 0.05)
    def mezza(t):
        p = sp['picco']; a = math.log(0.5) / math.log(p)
        w = math.sin(math.pi * t ** a) ** 0.8 * sp['larg']
        return w * (1 - prof + prof * math.cos(2 * math.pi * (n * t + f)))
    def asse(t): return (L * (0.5 + piega * math.sin(math.pi * t)), L * (0.95 - 0.88 * t))
    N = 90
    for lato, luce in ((-1, 0.93), (1, 1.07)):   # due meta': una un poco piu' chiara (la foglia e' piegata sulla costa)
        pts = [asse(i / N) for i in range(N + 1)] + [(asse(i / N)[0] + lato * L * mezza(i / N), asse(i / N)[1] - L * 0.05 * mezza(i / N)) for i in range(N, -1, -1)]
        d.polygon(pts, fill=(*[min(255, int(v * luce)) for v in base], 255))
    ch = tuple(min(255, int(v * 1.28 + 10)) for v in base)
    d.line([asse(i / N) for i in range(0, N, 3)], fill=(*ch, 255), width=6)
    for i in range(1, 8):
        t = 0.1 + i * 0.1; x, y = asse(t)
        for s in (-1, 1):
            w = mezza(min(1, t + 0.06)) * 0.8 * L; d.line([(x, y), (x + s * w, y - w * 0.55)], fill=(*ch, 255), width=3)
    d.line([(L / 2, L * 0.95), (L / 2, L)], fill=(96, 84, 48, 255), width=8)
    return im
for nome, sp in SPECIE.items():
    rng = random.Random(nome); A = Image.new('RGBA', (2 * L, 2 * L), (*sp['c'], 0))
    for k in range(4):
        A.paste(foglia(sp, rng, nome == 'melo' and k == 3), (k % 2 * L, k // 2 * L))
    A.resize((512, 512), Image.LANCZOS).save(os.path.join(OUT, nome + '_leaves_diff.png'))
# ciuffi: erba alta di giugno, con spighe; papaveri, margherite, fiordalisi. 512 px, base in basso
S = 1024
def ciuffo(seme, fiore, steli):
    rng = random.Random(seme); im = Image.new('RGBA', (S, S), (112, 118, 58, 0)); d = ImageDraw.Draw(im); teste = []
    for i in range(steli):
        x0 = S / 2 + rng.gauss(0, S * 0.1); h = S * rng.uniform(0.35, 0.86); piega = rng.gauss(0, S * 0.17) + (x0 - S / 2) * 0.8
        secco = rng.random(); c0 = (84, 104, 40); c1 = (168, 156, 88)
        q = 0.15 + 0.55 * secco ** 2; c = tuple(int(a + (b - a) * q + rng.uniform(-8, 8)) for a, b in zip(c0, c1))
        P = lambda t: (x0 + piega * t * t, S - 1 - h * (t - 0.12 * t * t * abs(piega) / S * 4))
        w0 = rng.uniform(9, 17); N = 22
        for j in range(N):
            a, b = P(j / N), P((j + 1) / N); o = 0.62 + 0.45 * j / N
            d.line([a, b], fill=(*[int(min(255, v * o)) for v in c], 255), width=max(3, int(w0 * (1 - j / N))))
        if fiore is None and i % 4 == 0:   # spighetta
            for j in range(9):
                x, y = P(0.86 + j * 0.018); d.ellipse((x - 9, y - 12, x + 9, y + 12), fill=(172, 154, 92, 255))
        if fiore is not None and i % 6 == 0:
            teste.append(P(1.0))
    for (x, y) in teste:
        r = {'papavero': 46, 'margherita': 34, 'fiordaliso': 32}[fiore] * rng.uniform(.8, 1.15); y = max(y, r * 1.3)
        if fiore == 'papavero':
            for a in range(5):
                an = a * 1.2566 + rng.random(); cx, cy = x + math.cos(an) * r * .45, y + math.sin(an) * r * .3
                d.ellipse((cx - r * .68, cy - r * .5, cx + r * .68, cy + r * .5), fill=(*[int(v * rng.uniform(.85, 1.08)) for v in (186, 44, 28)], 255))
            d.ellipse((x - r * .2, y - r * .16, x + r * .2, y + r * .16), fill=(44, 26, 26, 255))
        else:
            col = (226, 222, 206) if fiore == 'margherita' else (82, 104, 178)
            for a in range(12):
                an = a * math.pi / 6; cx, cy = x + math.cos(an) * r * .6, y + math.sin(an) * r * .42
                d.ellipse((cx - r * .3, cy - r * .22, cx + r * .3, cy + r * .22), fill=(*[int(v * rng.uniform(.9, 1.05)) for v in col], 255))
            d.ellipse((x - r * .28, y - r * .22, x + r * .28, y + r * .22), fill=(*((206, 164, 52) if fiore == 'margherita' else (58, 60, 112)), 255))
    return im.resize((512, 512), Image.LANCZOS)
for k, (f, n) in enumerate(((None, 60), (None, 34), ('papavero', 44), ('margherita', 46), ('fiordaliso', 44))):
    ciuffo(k + 1, f, n).save(os.path.join(OUT, f'ciuffo_{k}.png'))
