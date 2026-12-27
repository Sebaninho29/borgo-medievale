# A cosa serve: crea in Blender\textures le immagini che non esistono gia' pronte (da rifare solo se si cambiano):
#   legna_anelli_diff_1k.jpg    quattro teste di tronco segate (anelli, spacchi, corteccia attorno), una per quadrante:
#                               disegnate da zero, nessuna sorgente
#   forno_argilla_diff_1k.jpg   la cupola del forno srotolata (u = giro, bocca a u 0,5; v = dal basamento alla cima):
#   forno_argilla_nor_gl_1k.jpg argilla di clay_plaster (Poly Haven, CC0) con chiazze, crepe e la fuliggine della bocca
# Sempre lo stesso risultato (semi fissi). Serve Pillow.
# uso (dalla radice del progetto): python strumenti\crea_texture_legna_forno.py
import math, os, random
from PIL import Image
T = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'Blender', 'textures')
LATO = 1024
FULIGGINE = 0.93          # quanto e' nera attorno alla bocca (0-1)
R_CUPOLA, H_CUPOLA = 1.25, 1.15   # misure della cupola (forno() del generatore)

def rumore(seme, nx, ny, w=LATO, h=LATO):
    """Rumore morbido 0-1, periodico in orizzontale: griglia nx x ny ingrandita."""
    r = random.Random(seme); g = [[r.random() for _ in range(nx)] for _ in range(ny + 1)]
    im = Image.new('F', (nx + 4, ny + 1)); im.putdata([g[j][(i - 2) % nx] for j in range(ny + 1) for i in range(nx + 4)])
    p = w / nx
    return im.resize((w, h), Image.BICUBIC, box=(2.0, 0.0, nx + 2.0, ny + 1.0)).load()

def misto(a, b, t): return tuple(x + (y - x) * t for x, y in zip(a, b))
def sfuma(a, b, x):
    t = min(1.0, max(0.0, (x - a) / (b - a))); return t * t * (3 - 2 * t)

def anelli():
    im = Image.new('RGB', (LATO, LATO)); px = im.load(); m = LATO // 2
    fine = rumore(1, 340, 340); medio = rumore(2, 60, 60)
    for q in range(4):
        r = random.Random(100 + q); cx, cy = r.uniform(-0.05, 0.05), r.uniform(-0.05, 0.05)   # midollo fuori centro
        onde = [(k, r.uniform(0.004, 0.022) / k ** 0.5, r.uniform(0, 6.28)) for k in (1, 2, 3, 5)]
        largh = [r.uniform(0.6, 1.4) for _ in range(40)]; somma = [0.0]
        for l in largh: somma.append(somma[-1] + l)
        n_anelli = r.randint(11, 15)
        spacchi = [(r.uniform(0, 6.28), r.uniform(0.18, 0.37), r.uniform(0.006, 0.011)) for _ in range(r.randint(3, 5))]
        chiaro = misto((205, 168, 120), (186, 158, 124), r.random())
        for j in range(m):
            for i in range(m):
                X, Y = (i + 0.5) / m - 0.5, (j + 0.5) / m - 0.5
                R = math.hypot(X, Y); I, J = i + (q % 2) * m, j + (q // 2) * m
                f, md = fine[I, J], medio[I, J]
                bordo = 0.392 + 0.022 * (md - 0.5)
                if R > bordo:
                    c = misto((62, 49, 39), (112, 93, 76), f * 0.6 + md * 0.4)
                    c = misto((38, 28, 21), c, sfuma(0.0, 0.012, R - bordo))
                else:
                    x, y = X - cx * (1 - R / 0.4), Y - cy * (1 - R / 0.4); a = math.atan2(y, x)
                    ra = math.hypot(x, y) + sum(A * math.sin(k * a + fa) for k, A, fa in onde) * min(1.0, R / 0.1)
                    t = max(0.0, ra) / 0.4 * n_anelli; k = min(38, int(t))
                    fr = (t - k) ** 2.2 * min(1.0, 0.55 + 0.35 * largh[k])   # legno estivo piu' scuro verso il bordo dell'anello
                    c = misto(chiaro, (128, 88, 54), 0.8 * fr)
                    c = misto(c, (146, 98, 60), 0.4 * (1 - sfuma(0.05, 0.24, ra)))          # durame
                    c = misto(c, (132, 120, 104), 0.12 + 0.28 * md)                         # ingrigito all'aria
                    c = tuple(v * (0.9 + 0.2 * f) for v in c)
                    for a0, lu, la in spacchi:
                        d = (a - a0 + math.pi) % (2 * math.pi) - math.pi
                        if abs(d) < 1.0 and R < lu:
                            s = abs(d + 0.05 * (md - 0.5)) * ra / (la * (0.35 + 0.65 * min(1.0, ra / 0.2)) * (1 - R / lu) ** 0.5 + 1e-4)
                            c = misto((52, 34, 22), c, sfuma(0.5, 1.2, s))
                    c = misto((92, 62, 40), c, sfuma(0.0, 0.014, bordo - R))
                px[I, J] = tuple(int(min(255, max(0, v))) for v in c)
    im.save(os.path.join(T, 'legna_anelli_diff_1k.jpg'), quality=93)

def cupola():
    def tessuta(nome):   # clay_plaster (2 m) attorno alla cupola: 4 volte nel giro (7,9 m), una volta in altezza
        s = Image.open(os.path.join(T, nome)).convert('RGB').resize((LATO // 4, LATO), Image.LANCZOS)
        im = Image.new('RGB', (LATO, LATO)); [im.paste(s, (k * LATO // 4, 0)) for k in range(4)]
        return im
    tessuta('clay_plaster_nor_gl_1k.jpg').save(os.path.join(T, 'forno_argilla_nor_gl_1k.jpg'), quality=93)
    im = tessuta('clay_plaster_diff_1k.jpg'); px = im.load()
    grandi, medie, fini = rumore(11, 9, 3), rumore(12, 34, 9), rumore(13, 230, 60)
    crepe = [rumore(14, 14, 4), rumore(15, 40, 11)]
    for j in range(LATO):
        el = (1 - (j + 0.5) / LATO) * math.pi / 2; z = H_CUPOLA * math.sin(el); giro = R_CUPOLA * math.cos(el)
        for i in range(LATO):
            az = ((i + 0.5) / LATO - 0.5) * 2 * math.pi
            g, m, f = grandi[i, j], medie[i, j], fini[i, j]
            c = tuple(v * (0.84 + 0.2 * g + 0.14 * m + 0.06 * f) for v in px[i, j])
            c = misto(c, (150, 128, 98), 0.35 * sfuma(0.5, 0.85, m))                       # argilla asciutta, piu' chiara
            cr = abs(crepe[0][i, j] - 0.5 + 0.25 * (crepe[1][i, j] - 0.5))                 # crepe sottili da calore
            if g > 0.45: c = misto((58, 42, 28), c, 1 - 0.65 * (1 - sfuma(0.0, 0.007, cr)) * sfuma(0.45, 0.6, g))
            if abs(az) < 1.6:   # fuliggine: distanza dall'arco della bocca visto di fronte, in alto sale come il fumo
                x = giro * math.sin(az); dz = z - 0.25
                d = max(0.0, (math.hypot(x, dz * 0.92) if dz > 0 else abs(x)) - 0.60)
                s = FULIGGINE * math.exp(-(d / (0.26 + 0.16 * m)) ** 1.6) * (0.82 + 0.3 * f) * sfuma(1.6, 1.1, abs(az))
                c = misto(c, (25, 21, 18), min(1.0, s))
            px[i, j] = tuple(int(min(255, max(0, v))) for v in c)
    im.save(os.path.join(T, 'forno_argilla_diff_1k.jpg'), quality=93)

if __name__ == '__main__':
    anelli(); cupola(); print('texture create in', os.path.relpath(T))
