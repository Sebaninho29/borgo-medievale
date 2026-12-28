# A cosa serve: disegna le foglie e gli acini della vite sulla pergola della Locanda (genera_quartiere.py, vite_pergola), da zero.
# uso: python strumenti\crea_vite.py   -> Blender\textures\vite_diff_1k.jpg
# 2 x 2 caselle: tre foglie (fondo pieno: il contorno a cinque lobi lo fa la geometria) e la buccia dell'uva acerba.
import os, math, random
from PIL import Image, ImageDraw, ImageFilter
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'Blender', 'textures', 'vite_diff_1k.jpg')
L = 1024; A = Image.new('RGB', (2 * L, 2 * L))
def nuvole(rng, passo):
    n = L // passo; im = Image.new('L', (n, n)); im.putdata([rng.randrange(256) for _ in range(n * n)]); return im.resize((L, L), Image.BICUBIC)
def foglia(k):
    rng = random.Random(f'vite {k}'); base = ((92, 118, 46), (106, 128, 50), (80, 108, 44))[k]
    im = Image.new('RGB', (L, L), base)
    im = Image.composite(Image.new('RGB', (L, L), tuple(int(v * 1.22) for v in base)), im, nuvole(rng, 128).point(lambda v: v * 0.55))
    im = Image.composite(Image.new('RGB', (L, L), tuple(int(v * 0.72) for v in base)), im, nuvole(rng, 32).point(lambda v: max(0, v - 90) * 0.7))
    # stessa posizione delle UV nel generatore: picciolo a (0,5; 0,4 dal basso), x * 0,8 L, y * 0,54 L
    P = lambda x, y: (L * (.5 + x * .8), L * (1 - (.4 + y * .54)))
    # lembo fra le nervature: piu' scuro accanto alla nervatura, chiaro in mezzo; margine appena ingiallito
    vene = Image.new('L', (L, L), 0); d = ImageDraw.Draw(vene); ombra = Image.new('L', (L, L), 0); o = ImageDraw.Draw(ombra)
    for (x, y, w) in ((0, 1.02, 15), (.47, .7, 12), (-.47, .7, 12), (.58, .16, 10), (-.58, .16, 10), (.31, -.18, 7), (-.31, -.18, 7)):
        for j in range(24):
            t0, t1 = j / 24, (j + 1) / 24; q = [P(x * t, y * t) for t in (t0, t1)]; d.line(q, fill=255, width=max(3, int(w * (1 - .75 * t0)))); o.line(q, fill=200, width=int(w * 4 * (1 - .6 * t0)))
        for j in range(1, 7):   # nervature secondarie a spina
            t = j / 7.5; l = math.hypot(x, y) * .3 * (1 - .55 * t); an = math.atan2(y, x)
            for s in (-1, 1): d.line([P(x * t, y * t), P(x * t + l * math.cos(an + s * .8), y * t + l * math.sin(an + s * .8))], fill=190, width=4)
    im = Image.composite(Image.new('RGB', (L, L), tuple(int(v * .62) for v in base)), im, ombra.filter(ImageFilter.GaussianBlur(22)))
    im = Image.composite(Image.new('RGB', (L, L), tuple(min(255, int(v * 1.45 + 18)) for v in base)), im, vene.filter(ImageFilter.GaussianBlur(1.6)).point(lambda v: v * .8))
    for _ in range(26):   # macchioline secche
        x, y, r = rng.uniform(0, L), rng.uniform(0, L), rng.uniform(3, 11); ImageDraw.Draw(im).ellipse((x - r, y - r * .8, x + r, y + r * .8), fill=(118, 98, 52))
    return im
def acino():
    rng = random.Random('acino'); b = (128, 146, 66); im = Image.new('RGB', (L, L), b)
    return Image.composite(Image.new('RGB', (L, L), (164, 176, 104)), im, nuvole(rng, 64).point(lambda v: v * .6))
for k in range(3): A.paste(foglia(k), (k % 2 * L, k // 2 * L))
A.paste(acino(), (L, L)); A.resize((1024, 1024), Image.LANCZOS).save(OUT, quality=92)
print('scritta', OUT)
