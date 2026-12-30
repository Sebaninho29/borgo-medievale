# A cosa serve: crea in Blender\textures le immagini delle merci del mercato e della brace del forno (tutte disegnate
# da zero, nessuna sorgente; da rifare solo se si cambiano):
#   merci_banchi_diff_1k.jpg   un'immagine sola per tutte le merci (pane, frutta, stoffe, pesce, spezie...): una casella
#                              per ogni nome di CELLE_MERCI (tabella in genera_quartiere.py, letta da qui)
#   merci_pezzi_diff_1k.jpg    i pezzi interi impilati (frutta, pane, tagli di carne, chicchi in rilievo...): caselle di
#                              CELLE_PEZZI (genera_quartiere.py)
#   merci_botteghe_diff_1k.jpg  botteghe di Via Maestra (merce, fondi, insegne): caselle di CELLE_BOTTEGHE
#   tende_botteghe_diff_1k.jpg  tele delle tende di bottega fuori dalla piazza: caselle di CELLE_TENDE (solo queste: ... tende)
#   juta_trama_diff_1k.jpg     tela di juta dei sacchi: fili grossi irregolari (si ripete senza giunte)
#   brace_forno_diff_1k.jpg    carboni con le crepe accese (colore e luce propria della brace)
# Sempre lo stesso risultato (semi fissi). Serve Pillow.
# uso (dalla radice del progetto): python strumenti\crea_texture_merci.py
import ast, math, os, random, re, sys
from PIL import Image
RADICE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
T = os.path.join(RADICE, 'Blender', 'textures')
LATO, GRIGLIA = 1024, 8
_src = open(os.path.join(RADICE, 'genera_quartiere.py'), encoding='utf-8').read()
CELLE = ast.literal_eval(re.search(r'^CELLE_MERCI = (\{.*?\n\})', _src, re.S | re.M).group(1))
CELLE_P = ast.literal_eval(re.search(r'^CELLE_PEZZI = (\{.*?\n\})', _src, re.S | re.M).group(1))
CELLE_B = ast.literal_eval(re.search(r'^CELLE_BOTTEGHE = (\{.*?\n\})', _src, re.S | re.M).group(1))
CELLE_T = ast.literal_eval(re.search(r'^CELLE_TENDE = (\{.*?\n\})', _src, re.S | re.M).group(1))
MARGINE = float(re.search(r'^MARGINE_CELLA = ([\d.]+)', _src, re.M).group(1))

def rumore(seme, nx, ny):
    """Rumore morbido 0-1 di (s, t), che si ripete ogni 1 in s e in t."""
    r = random.Random(seme); g = [[r.random() for _ in range(nx)] for _ in range(ny)]
    def f(s, t):
        x, y = s * nx, t * ny; i, j = math.floor(x), math.floor(y); a, b = x - i, y - j
        a = a * a * (3 - 2 * a); b = b * b * (3 - 2 * b)
        A, B = g[j % ny], g[(j + 1) % ny]; i0, i1 = i % nx, (i + 1) % nx
        return (A[i0] * (1 - a) + A[i1] * a) * (1 - b) + (B[i0] * (1 - a) + B[i1] * a) * b
    return f

def misto(a, b, t):
    t = min(1.0, max(0.0, t)); return tuple(x + (y - x) * t for x, y in zip(a, b))
def sfuma(a, b, x):
    t = min(1.0, max(0.0, (x - a) / (b - a))); return t * t * (3 - 2 * t)
def scala(c, k): return tuple(v * k for v in c)

N1, N2, N3, N4 = rumore(1, 5, 5), rumore(2, 13, 13), rumore(3, 37, 37), rumore(4, 90, 90)

def tela(c, fili=30, forza=0.3):
    def f(s, t):
        a = math.sin(s * fili * 2 * math.pi); b = math.sin(t * fili * 2 * math.pi)
        return scala(c, 1 - forza / 2 + forza * (0.25 * (a + b) + 0.5 * N3(s, t)) + 0.16 * (N1(s, t) - 0.5))
    return f
def buccia(sotto, sopra, da=0.3, a=0.9, puntini=None, picciolo=(70, 48, 26)):
    """Frutto: colore che cambia dal basso all'alto, macchie, incavo del picciolo in cima."""
    def f(s, t):
        c = misto(sotto, sopra, sfuma(da, a, t + 0.35 * (N1(s, t) - 0.5)))
        c = scala(c, 0.86 + 0.28 * N2(s, t * 0.5))
        if puntini and N4(s, t) > 0.86: c = misto(c, puntini, 0.5)
        return misto(c, picciolo, sfuma(0.93, 0.99, t))
    return f
def polvere(c, scuro, forza=0.5):
    return lambda s, t: scala(misto(c, scuro, forza * N4(s, t) * N3(s, t) * 1.6), 0.88 + 0.24 * N2(s, t))
def chicchi(chiaro, scuro, n, semi=9):
    """Chicchi (grano, legumi, pepe): caselle sfalsate con un punto ciascuna, ombra attorno."""
    r = random.Random(semi); g = [[(r.uniform(.3, .7), r.uniform(.3, .7), r.random()) for _ in range(n)] for _ in range(n)]
    def f(s, t):
        x, y = s * n, t * n; m = 9; tono = 0
        for j in range(math.floor(y) - 1, math.floor(y) + 2):
            for i in range(math.floor(x) - 1, math.floor(x) + 2):
                gx, gy, k = g[j % n][i % n]; d = math.hypot(x - i - gx, y - j - gy)
                if d < m: m, tono = d, k
        return misto(misto(chiaro, scuro, 0.45 * tono), scala(scuro, 0.35), sfuma(0.3, 0.75, m))
    return f

def pane(s, t):   # pagnotta vista da sopra: crosta, taglio a croce, farina; bordo piu' cotto
    x, y = s - .5, t - .5; R = math.hypot(x, y)
    c = misto((208, 150, 82), (146, 88, 40), sfuma(0.18, 0.5, R + 0.16 * (N1(s, t) - 0.5)))
    d = min(abs(x + 0.02 * math.sin(y * 30)), abs(y + 0.02 * math.sin(x * 26)))
    if R < 0.37: c = misto((232, 196, 138), c, sfuma(0.012, 0.04, d))
    c = misto(c, (238, 224, 198), 0.6 * sfuma(0.5, 0.78, N2(s, t)) * (1 - sfuma(0.25, 0.46, R)))
    return scala(c, 0.86 + 0.28 * N3(s, t))
def intreccio(s, t):   # vimini: montanti e corsi alternati
    nx, ny = 12, 14; i = math.floor(s * nx); j = math.floor(t * ny); a, b = s * nx - i, t * ny - j
    sopra = (i + j) % 2; corso = math.sin(math.pi * b) ** 0.6
    onda = math.sin(math.pi * a); k = corso * (0.55 + 0.45 * (onda if sopra else 1 - onda))
    r = random.Random(j % ny * 31 + 7).random()
    c = misto((168, 120, 66), (198, 156, 96), 0.7 * r + 0.3 * N3(s, t))
    return misto((52, 34, 18), c, 0.12 + 0.95 * k)
def crosta(s, t):
    return misto(scala((206, 156, 74), 0.85 + 0.3 * N2(s, t)), (138, 92, 44), 0.65 * sfuma(0.5, 0.8, N1(s, t)) + 0.25 * N3(s, t))
def pasta(s, t):
    c = scala((240, 212, 140), 0.93 + 0.12 * N2(s, t)); return misto(c, (178, 138, 70), 0.8 * sfuma(0.8, 0.88, N2(s + .3, t + .1)))
def lardo(s, t):
    return misto(scala((232, 206, 186), 0.94 + 0.1 * N3(s, t)), (176, 82, 70), 0.75 * sfuma(0.86, 1.0, abs(math.sin(t * 9.4 + 1.4 * N1(s, t)))))
def mattoni(s, t):   # interno del forno: mattoni affumicati, nerofumo verso l'alto
    ny, nx = 9, 5; j = math.floor(t * ny); b = t * ny - j; x = s * nx + 0.5 * (j % 2); i = math.floor(x); a = x - i
    k = random.Random((i % nx) * 17 + (j % ny) * 131).random()
    c = misto((112, 62, 40), (74, 44, 32), k); giunto = min(min(a, 1 - a) / nx * ny, min(b, 1 - b))
    c = misto((60, 50, 42), c, sfuma(0.05, 0.13, giunto))
    c = scala(c, 0.7 + 0.5 * N2(s, t))
    return misto(c, (9, 7, 6), 0.35 + 0.62 * sfuma(0.1, 0.85, t + 0.25 * (N1(s, t) - 0.5)))
def pesce(s, t):   # di fianco: testa a sinistra (s 0), dorso in alto
    y = t - 0.5; c = misto((216, 220, 214), (62, 84, 100), sfuma(-0.08, 0.3, y + 0.06 * (N2(s, t) - .5)))
    if 0.22 < s < 0.84:
        a = (s * 40 + (math.floor(t * 26) % 2) * .5) % 1 - .5; b = (t * 26) % 1 - .5
        c = scala(c, 0.82 + 0.26 * (1 - 2 * math.hypot(a, b)))
        if y > 0.06 and N2(s * 1.3, t * .7) > 0.62: c = scala(c, 0.62)
    c = misto(c, (120, 72, 66), 0.75 * (1 - sfuma(0.0, 0.016, abs(s - 0.205 - 0.25 * y * y)))) if abs(y) < .33 else c
    d = math.hypot((s - 0.095) * 2, y - 0.07)
    if d < 0.085: c = (236, 214, 130) if d > 0.05 else (14, 14, 16)
    if s > 0.86: c = scala((96, 104, 104), 0.75 + 0.35 * abs(math.sin(t * 40)))
    return c
def carne(s, t):   # taglio: magro rosso marezzato, bordo di grasso, osso
    x, y = s - .5, t - .5; R = math.hypot(x, y) + 0.05 * (N1(s, t) - 0.5)
    c = scala((158, 32, 30), 0.8 + 0.4 * N2(s, t)); c = misto(c, (226, 178, 164), 0.85 * sfuma(0.66, 0.78, N2(s * 1.7 + .2, t * .8) * .6 + N3(s, t) * .4))
    c = misto(c, (236, 212, 192), sfuma(0.37, 0.4, R)); c = misto(c, (150, 92, 62), sfuma(0.465, 0.49, R))
    o = math.hypot(x + 0.13, y - 0.08); return misto((238, 224, 200) if o > 0.03 else (150, 70, 60), c, sfuma(0.06, 0.075, o))
def cavolo(s, t):   # foglie: nervature chiare a ventaglio
    v = abs(((s * 5 + 0.35 * math.sin(t * 5)) % 1) - .5); n = abs(((t * 9 + 3.0 * v) % 1) - .5)
    c = misto((64, 108, 40), (122, 156, 74), 0.35 + 0.9 * (N1(s, t) - .3) + 0.3 * t)
    c = misto((184, 202, 140), c, sfuma(0.015, 0.06, v)); c = misto(c, (166, 188, 118), 0.5 * (1 - sfuma(0.03, 0.1, n)))
    return scala(c, 0.72 + 0.5 * N2(s, t))
def legno(s, t):   # assicelle: venature orizzontali e giunti
    j = math.floor(t * 3); b = t * 3 - j; k = random.Random(j % 3 + 5).random()
    c = misto((112, 94, 76), (82, 68, 55), k); g = math.sin((t * 60 + 5 * N1(s, t) + 2 * N2(s * .4, t)) * 2.2)
    return misto((44, 30, 18), scala(c, 0.9 + 0.05 * g + 0.16 * N3(s * .2, t)), 0.15 + 0.85 * sfuma(0.0, 0.05, min(b, 1 - b)))
def salume(s, t): return misto(scala((112, 34, 26), 0.8 + 0.4 * N2(s, t)), (214, 170, 150), 0.7 * sfuma(0.74, 0.84, N3(s, t)))
def cotenna(s, t): return misto(scala((134, 74, 36), 0.78 + 0.44 * N2(s, t)), (212, 158, 108), 0.75 * (1 - sfuma(0.06, 0.3, t + .12 * (N1(s, t) - .5))))
def coccio(c, scuro, giri=22):
    return lambda s, t: misto(scala(c, 0.88 + 0.1 * math.sin(t * giri * 6.28) + 0.16 * N2(s, t)), scuro, 0.55 * sfuma(0.5, 0.8, N1(s, t)))
def invetriata(s, t):   # smalto verde che cola sul coccio
    return misto((172, 98, 58), scala((38, 104, 58), 0.8 + 0.4 * N2(s, t)), sfuma(0.2, 0.26, t + 0.2 * (rumore_c(s, t) - .5)))
rumore_c = rumore(8, 9, 1)
def maiolica(s, t):   # smalto bianco con fasce brune e verdi (maiolica arcaica)
    c = scala((226, 218, 196), 0.94 + 0.08 * N2(s, t))
    if abs(t - .32) < .02 or abs(t - .78) < .02: c = (92, 56, 38)
    d = abs(((s * 4) % 1) - .5) + abs(t - .55) * 2.4
    return misto((48, 112, 74), c, sfuma(0.02, 0.05, abs(d - .3)))
def porro(s, t):   # lungo t: radici bianche, gambo, foglie verdi
    c = misto((236, 234, 212), (150, 180, 96), sfuma(0.3, 0.55, t)); c = misto(c, (52, 92, 46), sfuma(0.5, 0.85, t))
    return scala(c, 0.8 + 0.28 * abs(math.sin(s * 25)) + 0.1 * N3(s, t))
def erbe(s, t): return misto((44, 66, 28), (128, 146, 74), 0.9 * abs(math.sin(s * 32 + 4 * N2(s, t))) * N3(s, t) + 0.35 * N2(s, t))

DISEGNI = dict(pane=pane, intreccio=intreccio, crosta=crosta, pasta=pasta, lardo=lardo, mattoni=mattoni, pesce=pesce, carne=carne,
    cavolo=cavolo, legno=legno, salume=salume, cotenna=cotenna, tela_grezza=tela((150, 116, 74), 26, 0.55),
    stoffa_rossa=tela((158, 30, 26)), stoffa_blu=tela((34, 62, 118)), stoffa_ocra=tela((206, 150, 44)), stoffa_verde=tela((52, 98, 52)),
    stoffa_panna=tela((222, 206, 172)), stoffa_vino=tela((92, 24, 52)),
    terracotta=coccio((186, 98, 58), (120, 62, 40)), terracotta_scura=coccio((132, 70, 46), (62, 40, 32)), invetriata=invetriata, maiolica=maiolica,
    mela_rossa=buccia((206, 150, 58), (166, 22, 22), 0.05, 0.6, (226, 180, 110)), mela_verde=buccia((196, 190, 78), (118, 150, 40), puntini=(226, 226, 160)),
    pera=buccia((182, 162, 58), (150, 132, 52), puntini=(104, 82, 40)), uva_nera=buccia((52, 22, 60), (76, 44, 92), puntini=(140, 128, 160)),
    uva_bianca=buccia((164, 168, 76), (192, 192, 104)), cedro=buccia((216, 180, 40), (190, 178, 52), puntini=(160, 136, 30)),
    porro=porro, rapa=buccia((238, 230, 218), (138, 52, 104), 0.45, 0.75, picciolo=(92, 128, 58)), cipolla=buccia((190, 142, 84), (142, 90, 48), picciolo=(206, 180, 130)),
    carota=lambda s, t: scala(misto((120, 62, 82), (74, 26, 56), t), 0.85 + 0.2 * abs(math.sin(t * 60)) * N2(s, t)),
    lagenaria=lambda s, t: misto(scala((168, 184, 116), 0.9 + 0.2 * N2(s, t)), (92, 126, 66), 0.7 * sfuma(0.5, 0.68, N2(s * 1.4, t * 1.4))),
    castagna=buccia((86, 42, 22), (112, 56, 28), picciolo=(196, 160, 112)), aglio=buccia((232, 224, 208), (214, 196, 188)), erbe=erbe,
    zafferano=polvere((214, 128, 18), (160, 66, 10)), cannella=polvere((140, 74, 36), (84, 40, 20)), pepe=chicchi((66, 54, 46), (30, 24, 22), 20),
    zenzero=polvere((214, 184, 122), (164, 128, 76)), robbia=polvere((150, 34, 20), (92, 18, 14)), grano=chicchi((198, 166, 112), (150, 114, 66), 26),
    farina=polvere((236, 230, 214), (206, 196, 176), 0.3), legumi=chicchi((186, 164, 124), (112, 82, 58), 14, 4))

# --- pezzi interi: toni naturali, poco saturi, con macchie morbide (somma di rumori, niente quadretti) ---
_R = [rumore(40 + k, 3 * 2 ** k, 3 * 2 ** k) for k in range(6)]
def morbido(s, t, k0=0, n=4):
    return sum(_R[min(5, k0 + k)](s + .13 * k, t + .37 * k) * .5 ** k for k in range(n)) / sum(.5 ** k for k in range(n))
def mela(fondo, rosso, quanto, punti=(206, 186, 140)):
    """Buccia: fondo giallo-verde, guancia rossa solo da una parte, striature dal picciolo, lenticelle, incavo rugginoso."""
    def f(s, t):
        guancia = .5 + .5 * math.cos(2 * math.pi * (s - .3)); strie = morbido(s * 6 % 1, t * .18, 1, 3)
        q = quanto + .75 * (guancia - .5) + .9 * (strie - .5) + .6 * (morbido(s, t) - .5)
        c = misto(fondo, rosso, sfuma(.2, .75, q)); c = scala(c, .8 + .4 * morbido(s, t, 1))
        if N4(s, t) > .9: c = misto(c, punti, .4)
        c = misto(c, (128, 104, 62), .75 * sfuma(.86, .97, t + .06 * (morbido(s, t, 2) - .5)))
        return misto((84, 70, 44), c, sfuma(.02, .07, t))
    return f
def frutto(a, b, punti=None, cima=(96, 78, 48), base=None, forza=1.0):
    def f(s, t):
        c = misto(a, b, .5 + 1.5 * forza * (morbido(s, t) - .5)); c = scala(c, .82 + .36 * morbido(s, t, 2))
        if punti and N4(s, t) > .84: c = misto(c, punti, .45)
        c = misto(c, cima, .8 * sfuma(.9, .99, t))
        return misto(base, c, sfuma(.02, .12, t)) if base else c
    return f
def zucca_fiasco(s, t):
    """Buccia opaca di lagenaria: verde salvia, venature chiare dal fondo al collo che si spezzano in macchie, qualche graffio secco."""
    c = misto((104, 118, 70), (128, 138, 88), morbido(s, t)); v = 0
    for k in range(10):   # venature: dieci, ondulate, larghe in modo diverso
        x = (k + .5) / 10 + .022 * math.sin(9 * t + 2.4 * k) + .03 * (N1(k * .13, t) - .5); d = abs((s - x + .5) % 1 - .5)
        v = max(v, (1 - sfuma(.004, .017 + .009 * (k % 3), d)) * (.45 + .55 * sfuma(.35, .6, morbido(s + k * .17, t))))
    c = misto(c, (178, 180, 134), .72 * v); c = misto(c, (166, 170, 124), .5 * sfuma(.55, .75, morbido(s, t, 1)) * (1 - v))
    c = scala(c, .88 + .24 * N3(s, t)); c = misto(c, (150, 130, 88), .45 * sfuma(.6, .8, morbido(s, t + .37)))   # dove ha toccato terra
    if N4(s, t) > .9: c = misto(c, (92, 92, 60), .4)
    return misto(misto((150, 140, 96), c, sfuma(.0, .07, t)), (120, 112, 70), .7 * sfuma(.93, 1, t))
def acino(a, b, pruina):
    def f(s, t):
        c = misto(a, b, morbido(s, t)); return misto(c, pruina, .1 + .6 * sfuma(.42, .8, morbido(s, t, 1)))
    return f
def crosta_pane(taglio):
    def f(s, t):   # vista da sopra; bordo piu' cotto, bolle, farina a chiazze
        x, y = s - .5, t - .5; R = math.hypot(x, y) if taglio == 'croce' else math.hypot(x * .8, y)
        c = misto((186, 132, 76), (112, 66, 34), sfuma(.12, .52, R + .3 * (morbido(s, t) - .5)))
        c = scala(c, .76 + .48 * morbido(s, t, 2))
        if taglio == 'croce':
            d = min(abs(x + .03 * math.sin(y * 17)), abs(y + .025 * math.sin(x * 15 + 1))); lim = R < .3
        else:
            u = (s * 5 - t * 1.1) % 1 - .5; d = abs(u) * .13; lim = abs(y) < .26 and .1 < s < .9
        if lim: c = misto(misto((206, 172, 122), (170, 122, 74), morbido(s, t, 3)), c, sfuma(.008, .035, d))
        return misto(c, (214, 200, 176), .6 * sfuma(.5, .72, morbido(s + .4, t, 1)) * (1 - sfuma(.2, .5, R)))
    return f
def foglia_cavolo(s, t):   # una foglia: costa in basso al centro, nervature che si aprono, bordo piu' chiaro
    x = s - .5; c = misto((74, 100, 58), (112, 134, 84), morbido(s, t, 1)); v = 9
    for k in range(-4, 5):
        if k: v = min(v, abs(x - k * .115 * max(0, t - .12 * abs(k) + .1) ** .8 * 1.5) / (.5 + .6 * t))
    c = misto((128, 148, 98), c, sfuma(.002, .022, v)); c = misto((160, 176, 128), c, sfuma(.008 * (1.2 - t), .034 * (1.25 - t), abs(x)))
    c = misto(c, (146, 160, 108), .5 * sfuma(.86, 1, max(t, abs(x) * 2))); return scala(c, .74 + .5 * morbido(s, t, 2))
def carne_cruda(s, t):   # magro rosso scuro con fibre e poca marezzatura avorio
    fibra = morbido((s * .7 + t * .2) % 1, t * 3 % 1, 2, 3); c = misto((80, 30, 27), (106, 44, 37), .5 + 1.4 * (morbido(s, t) - .5)); c = scala(c, .74 + .5 * fibra)
    m = morbido(s + .1 * morbido(s, t, 1), t * .8, 1, 4); return misto(c, (170, 128, 108), .55 * (1 - sfuma(.008, .03, abs(m - .56))) * sfuma(.4, .6, morbido(t, s)))
def rilievo(chiaro, scuro, n, semi, allungati):
    """Chicchi in rilievo fitti: ognuno ha la sua direzione, un lato in luce e l'ombra attorno (si ripete senza giunte)."""
    r = random.Random(semi); g = [[(r.uniform(.25, .75), r.uniform(.25, .75), r.random(), r.uniform(0, 3.14), r.random()) for _ in range(n)] for _ in range(n)]
    def f(s, t):
        x, y = s * n, t * n; best = (9, 0, 0)
        for j in range(math.floor(y) - 1, math.floor(y) + 2):
            for i in range(math.floor(x) - 1, math.floor(x) + 2):
                gx, gy, k, a, h = g[j % n][i % n]; u, v = x - i - gx, y - j - gy
                p, q = u * math.cos(a) + v * math.sin(a), -u * math.sin(a) + v * math.cos(a)
                d = math.hypot(p / allungati, q) + .12 * h
                if d < best[0]: best = (d, k, .5 - .9 * (u * .6 - v * .8))
        d, k, luce = best; c = misto(chiaro, scuro, k)
        return scala(c, (.55 + .62 * luce) * (1 - .82 * sfuma(.36, .72, d)))
    return f
def paglia(s, t):   # fondo di paglia in ombra
    a = morbido(s * 7 % 1, (t + .3 * s) * .5 % 1, 2, 4); b = morbido((s - .4 * t) * .5 % 1, t * 7 % 1, 2, 4); return misto((22, 17, 11), (84, 66, 40), 1.6 * (max(a, b) - .42))
def lardo_avorio(s, t):   # taglio del lardo: grasso avorio, vena di magro irregolare che si assottiglia e si spezza, cotenna in alto
    c = scala(misto((214, 198, 166), (198, 172, 134), .5 + 1.2 * (morbido(s, t) - .5)), .9 + .2 * morbido(s, t, 2))
    for q, spesso, forza, k in ((.44, .075, .95, 0), (.68, .028, .75, .4), (.2, .016, .5, .7)):
        d = abs(t - q - .3 * (morbido(s + k, .3 + k, 0, 3) - .5)); lar = spesso * max(0, 2.6 * morbido(s * 1.0 + k, .8, 1, 3) - .55)
        c = misto(misto((132, 58, 50), (164, 92, 78), morbido(s, t, 3)), c, 1 - forza * (1 - sfuma(lar * .5, lar + .02, d)))
    return misto(c, scala((134, 88, 50), .8 + .4 * morbido(s, t, 2)), sfuma(.87, .92, t + .03 * (morbido(s, t, 2) - .5)))
def cotenna_del_lardo(s, t):   # cotenna: bruno ambrato, pori, qualche incisione e grani di sale
    c = scala(misto((168, 118, 68), (120, 76, 44), .5 + 1.5 * (morbido(s, t) - .5)), .8 + .4 * morbido(s, t, 3))
    if N4(s, t) > .88: c = scala(c, .7)
    c = misto(scala(c, .62), c, sfuma(.0, .02, abs((s * 3 + .25 * t + .06 * morbido(s, t)) % 1 - .5) * .33)); return misto(c, (214, 204, 184), .5 * sfuma(.64, .76, morbido(t, s, 3)))
def foglia_insalata(s, t):   # costa bianca larga in basso, lembo verde chiaro increspato, bordo piu' scuro
    x = abs(s - .5); c = misto((150, 172, 92), (92, 128, 50), sfuma(.15, .95, t + .5 * x + .5 * (morbido(s, t, 1) - .5)))
    c = scala(c, .72 + .56 * morbido(s, t, 3)); v = abs((t * 5 - x * 5 + .5 * morbido(s, t, 1)) % 1 - .5) * .2; c = misto((176, 190, 128), c, .45 + .55 * sfuma(.0, .03, v))
    return misto((178, 192, 128), c, .25 + .75 * sfuma(.006 + .03 * max(0, 1 - t) ** 2, .02 + .11 * max(0, 1 - t) ** 1.5, x))
def foglia_della_zucca(s, t):   # vista da sopra: nervature chiare che partono dal picciolo (s 0,35)
    x, y = s - .35, t - .5; R = math.hypot(x, y); a = math.atan2(y, x); c = scala(misto((70, 98, 44), (98, 124, 60), .5 + 1.4 * (morbido(s, t, 1) - .5)), .74 + .5 * morbido(s, t, 3))
    v = min(abs(math.sin(a - k)) * R if math.cos(a - k) > 0 else 9 for k in (0, .75, -.75, 1.6, -1.6, 2.5, -2.5)); r2 = abs((R * 9 - 2.2 * abs(((a / .78 + .5) % 1) - .5)) % 1 - .5) / 9
    c = misto(misto((128, 148, 84), c, .5), c, sfuma(.002, .012, r2)); return misto((158, 172, 112), c, sfuma(.004, .02, v))
def crosta_infarinata(casella, chiara, scura, farina):
    """Crosta vista da sopra coi tagli nei punti di _taglio_crosta (genera_quartiere.py): mollica chiara nel taglio, orlo cotto, farina attorno."""
    def f(s, t):
        x, y = s - .5, t - .5; R = math.hypot(x, y); c = scala(misto(chiara, scura, sfuma(.1, .5, R + .35 * (morbido(s, t) - .5))), .78 + .44 * morbido(s, t, 2))
        c = misto(c, (216, 204, 182), farina * sfuma(.4, .62, morbido(s + .2, t, 2)) * (1 - sfuma(.3, .48, R)))
        d = (min(abs(x + .25 * y - k) for k in (-.2, 0, .2)) if abs(y) < .27 else 9) if casella == 'pane_b' else (abs(y - .25 * x * x) if abs(x) < .34 else 9)
        d += .03 * sfuma(.55, 1, (abs(y) / .27) if casella == 'pane_b' else abs(x) / .34) + .012 * (morbido(s, t, 3) - .5)   # il taglio si stringe in punta
        c = misto(scala(scura, .8), c, sfuma(.03, .06, d)); return misto(misto((204, 170, 120), (172, 128, 80), morbido(s, t, 3)), c, sfuma(.012, .034, d))
    return f
def cotenna_scura(s, t):   # prosciutto: cotenna bruna, grasso avorio che affiora, sale e pepe in basso
    c = misto((108, 62, 36), (72, 40, 26), .5 + 1.6 * (morbido(s, t) - .5)); c = misto(c, (186, 150, 108), .6 * sfuma(.5, .7, morbido(s + .2, t, 1)) * (1 - sfuma(.5, .8, t)))
    c = scala(c, .8 + .4 * morbido(s, t, 3)); return misto((58, 38, 28), c, sfuma(.05, .22, t + .1 * (morbido(s, t, 1) - .5)))
def salume_scuro(s, t): return misto(scala((98, 42, 32), .74 + .5 * morbido(s, t, 1)), (170, 128, 106), .55 * sfuma(.6, .72, morbido(s, t, 3)))
def rapa(s, t):
    c = misto((212, 202, 182), (108, 68, 86), sfuma(.48, .74, t + .22 * (morbido(s, t) - .5))); return scala(c, .82 + .36 * morbido(s, t, 2))
def cipolla(a, b):   # tuniche: righe da polo a polo
    def f(s, t):
        r_ = .5 + .5 * math.sin(s * 2 * math.pi * 14 + 2 * morbido(s, t)); c = misto(a, b, .3 * r_ + .9 * morbido(s, t) - .1)
        c = scala(c, .8 + .4 * morbido(s, t, 2)); return misto(misto((120, 96, 66), c, sfuma(.02, .08, t)), (150, 122, 80), .7 * sfuma(.84, .95, t))
    return f
def castagna(a, b):   # buccia lucida bruna, ilo chiaro in basso, ciuffo chiaro in punta
    def f(s, t):
        r_ = .5 + .5 * math.sin(s * 2 * math.pi * 11); c = scala(misto(a, b, .25 * r_ + .8 * morbido(s, t) - .05), .85 + .3 * morbido(s, t, 2))
        return misto(misto((122, 92, 62), c, sfuma(.1, .15, t + .04 * (morbido(s, t, 1) - .5))), (142, 116, 84), .7 * sfuma(.9, .97, t))
    return f

DISEGNI_P = dict(pane=crosta_pane('croce'), filone=crosta_pane('obliqui'), cavolo=foglia_cavolo, carne=carne_cruda,
    mela_a=mela((164, 142, 78), (114, 48, 38), .66), mela_b=mela((176, 150, 82), (130, 64, 44), .45), mela_c=mela((158, 140, 76), (98, 40, 35), .85),
    mela_verde=mela((132, 140, 66), (150, 108, 58), .12), mela_verde_b=mela((150, 148, 78), (146, 82, 50), .28),
    pera=frutto((148, 134, 66), (128, 112, 54), (98, 80, 46), base=(92, 74, 44)), pera_b=frutto((158, 128, 62), (136, 92, 50), (100, 78, 44), base=(92, 74, 44)),
    cedro=frutto((188, 160, 60), (164, 148, 58), (150, 122, 42), cima=(120, 124, 52)),
    grano=rilievo((196, 160, 104), (146, 110, 64), 30, 3, 1.7), legumi=rilievo((176, 150, 108), (108, 78, 54), 17, 4, 1.25),
    cotenna=cotenna_scura, crosta=frutto((176, 136, 76), (134, 96, 52), None, cima=(134, 96, 52)), provola=frutto((196, 158, 92), (164, 120, 62), None, cima=(150, 112, 62)),
    castagna=castagna((78, 40, 24), (54, 28, 18)), castagna_b=castagna((98, 54, 32), (66, 36, 24)),
    uva_nera=acino((40, 27, 31), (60, 39, 42), (98, 95, 98)), uva_nera_b=acino((58, 33, 34), (76, 48, 46), (106, 98, 100)),
    uva_bianca=acino((136, 138, 74), (156, 146, 82), (176, 176, 138)), uva_bianca_b=acino((146, 140, 74), (156, 140, 80), (178, 172, 130)),
    rapa=rapa, cipolla=cipolla((170, 122, 70), (128, 80, 44)), cipolla_b=cipolla((152, 98, 56), (108, 62, 40)), aglio=cipolla((214, 204, 188), (188, 168, 166)),
    grasso=lambda s, t: misto(carne_cruda(s, t), scala((196, 174, 136), .84 + .3 * morbido(s, t, 1)), sfuma(.05, .3, min(s, 1 - s, 1.3 * t, 1.3 * (1 - t)) + .1 * (morbido(s, t) - .5))), osso=lambda s, t: scala((206, 192, 164), .8 + .3 * morbido(s, t, 1)),
    paglia=paglia, picciolo=lambda s, t: scala((84, 62, 38), .7 + .6 * morbido(s, t, 1)), foglia=lambda s, t: scala(misto((66, 92, 44), (106, 126, 66), t), .75 + .5 * morbido(s, t, 1)),
    ombra=lambda s, t: scala((26, 20, 18), .8 + .4 * morbido(s, t)), formaggio_fresco=frutto((216, 206, 178), (196, 180, 142), None, cima=(204, 190, 156)),
    lagenaria=zucca_fiasco, farina=polvere((226, 218, 200), (196, 184, 162), .3), lardo=lardo_avorio, salume=salume_scuro,
    insalata=foglia_insalata, foglia_zucca=foglia_della_zucca, cotenna_lardo=cotenna_del_lardo, pane_b=crosta_infarinata('pane_b', (180, 124, 70), (106, 62, 34), .5),
    pane_c=crosta_infarinata('pane_c', (156, 104, 62), (84, 50, 32), .65),
    pasta=pasta)

# --- botteghe di Via Maestra: legni invecchiati, ferro battuto, cuoio, rame, vetro, cera (toni naturali) ---
def legno_vecchio(a, b, vernice=None, resta=.55):
    """Tavola invecchiata: vena verticale, fessure, bordi grigi; vernice = colore dipinto e consumato (resta = quanta ne rimane)."""
    def f(s, t):
        vena = morbido((s * 3.1 + .12 * morbido(s, t)) % 1, t * .22, 2, 4); c = scala(misto(a, b, .5 + 1.7 * (vena - .5)), .8 + .4 * morbido(s, t, 2))
        if vernice:
            q = sfuma(.5 - .12, .5 + .1, morbido(s * .9 + .2, t * .6, 1, 4) + .5 * (resta - .5) + .25 * (vena - .5)); c = misto(c, scala(vernice, .72 + .5 * vena), .9 * q)
        return misto(scala(c, .35), c, sfuma(.0, .035, abs(morbido((s * 2.3) % 1, t * .12, 2, 3) - .47) + .02 * morbido(s, t, 1)))
    return f
def metallo(a, b, ruggine=None, colpi=.35, quanta=.6):
    """Metallo battuto: colpi di martello morbidi, macchie, eventuale ruggine o ossido."""
    def f(s, t):
        c = scala(misto(a, b, .5 + 1.5 * (morbido(s, t, 1) - .5)), 1 - colpi / 2 + colpi * morbido(s, t, 3, 2))
        return misto(c, ruggine, quanta * sfuma(.52, .7, morbido(s + .3, t, 2))) if ruggine else c
    return f
def pelle(a, b):
    return lambda s, t: scala(misto(a, b, .5 + 1.6 * (morbido(s, t) - .5)), .84 + .2 * morbido(s, t, 3) + .1 * N4(s, t))
def doghe(s, t):   # botte: doghe lungo t, bordi scuri
    k = s * 12; j = math.floor(k); b = k - j; r = random.Random(j % 12 + 3).random()
    c = misto((118, 88, 58), (84, 60, 40), .5 * r + .6 * morbido((s * 4) % 1, t * .3, 2, 3)); return misto((30, 21, 14), c, .15 + .85 * sfuma(0, .1, min(b, 1 - b)))
def pagine(s, t):   # taglio dei fogli: righe sottili orizzontali
    return scala(misto((206, 188, 148), (170, 146, 104), morbido(s, t, 1)), .8 + .2 * abs(math.sin(t * 60 + 3 * morbido(s, t))))
def corda(s, t): return scala(misto((168, 140, 96), (120, 94, 58), morbido(s, t, 2)), .55 + .5 * abs(math.sin((s * 6 + t * 26) * math.pi)))
def buio(s, t):   # interno della bottega: tavolato affumicato che sparisce nell'ombra (t = 1 in fondo)
    j = math.floor(s * 6); b = s * 6 - j; c = scala(misto((134, 106, 78), (104, 80, 58), random.Random(j % 6).random()), .75 + .5 * morbido((s * 3) % 1, t * .3, 2, 3))
    return scala(misto((14, 10, 7), c, sfuma(0, .06, min(b, 1 - b))), 1 - .4 * sfuma(0, 1, t))
def fondo_buio(s, t):   # parete di fondo: in penombra in alto e ai lati, piu' luce in basso al centro (le tavole si leggono)
    return scala(buio(s, 0), .55 + .4 * (1 - sfuma(.1, .8, math.hypot((s - .5) * 1.2, t - .25))))
def fiori_secchi(s, t): return misto(erbe(s, t), (124, 98, 132), .8 * sfuma(.55, .75, morbido(s, t, 3)) * sfuma(.5, .2, t))
def paglia_int(s, t):   # cappello di paglia: trecce cucite in tondo (t dal centro sotto alla cima)
    k = t * 24; j = math.floor(k); c = misto((218, 188, 122), (172, 134, 74), .25 + .5 * morbido(s, t, 2) + .3 * (random.Random(j).random() - .5))
    return scala(c, (.58 + .42 * math.sin(math.pi * (k - j)) ** .5) * (.86 + .2 * abs(math.sin((s * 40 + (.5 if j % 2 else 0) + .6 * (k - j)) * math.pi))))
_G = ((112, 96, 78), (72, 60, 49))
DISEGNI_B = dict(intreccio=intreccio, legno=legno, legno_vecchio=legno_vecchio(*_G), legno_scuro=legno_vecchio((74, 54, 38), (46, 33, 24)), legno_chiaro=legno_vecchio((166, 132, 92), (128, 96, 62)),
    ins_rosso=legno_vecchio(*_G, (126, 44, 32)), ins_verde=legno_vecchio(*_G, (58, 84, 56)), ins_ocra=legno_vecchio(*_G, (184, 136, 58), .6), ins_blu=legno_vecchio(*_G, (52, 72, 100)),
    ins_panna=legno_vecchio((176, 160, 130), (140, 122, 96), (216, 200, 164), .85), ins_viola=legno_vecchio(*_G, (82, 46, 78), .62), ins_bruno=legno_vecchio((120, 82, 50), (78, 50, 30)),
    ferro=metallo((52, 50, 48), (34, 32, 31), (92, 54, 34), .5, .55), acciaio=metallo((158, 160, 160), (118, 120, 122), (96, 82, 68), .2, .35), ottone=metallo((176, 136, 66), (126, 92, 40), (84, 74, 44), .3, .5),
    rame=metallo((184, 104, 66), (138, 70, 42), (92, 58, 42), .45, .5), rame_scuro=metallo((112, 66, 46), (74, 46, 34), (62, 84, 70), .4, .4), peltro=metallo((142, 142, 138), (104, 104, 102), None, .3),
    cuoio=pelle((140, 88, 50), (98, 58, 32)), cuoio_scuro=pelle((78, 50, 34), (48, 31, 22)), cuoio_rosso=pelle((124, 48, 34), (82, 30, 24)), cuoio_nero=pelle((52, 44, 39), (32, 27, 25)),
    cera=frutto((226, 212, 176), (206, 186, 140), forza=.6, cima=(188, 160, 110)), cera_gialla=frutto((206, 160, 78), (178, 126, 54), forza=.7, cima=(150, 104, 44)),
    vetro_verde=metallo((66, 96, 76), (40, 64, 52), None, .25), vetro_ambra=metallo((134, 84, 36), (88, 50, 22), None, .25), pagine=pagine, corda=corda, doghe=doghe, buio=buio, fondo_buio=fondo_buio,
    feltro_grigio=pelle((112, 106, 98), (84, 78, 72)), feltro_verde=pelle((70, 86, 58), (48, 62, 42)), feltro_rosso=pelle((128, 48, 42), (92, 32, 30)), feltro_nero=pelle((50, 46, 48), (34, 31, 33)), feltro_bruno=pelle((122, 92, 66), (90, 66, 46)), feltro_blu=pelle((88, 90, 94), (64, 66, 70)), feltro_robbia=pelle((122, 72, 60), (92, 52, 44)), feltro_oliva=pelle((98, 98, 74), (72, 72, 52)), paglia_int=paglia_int, tela_sacco=tela((172, 146, 106), 18, .16),
    erbe=erbe, fiori_secchi=fiori_secchi, grano=rilievo((196, 158, 98), (150, 108, 60), 15, 21, 1.9), legumi=rilievo((178, 150, 108), (112, 76, 50), 10, 22, 1.2), segale=rilievo((134, 112, 82), (92, 72, 50), 16, 23, 2.1),
    lana=frutto((210, 200, 178), (182, 168, 140), forza=1.2, cima=(170, 156, 130)),
    **{k: DISEGNI[k] for k in ('tela_grezza', 'terracotta', 'terracotta_scura', 'invetriata', 'maiolica', 'stoffa_rossa', 'stoffa_blu', 'stoffa_ocra', 'stoffa_verde', 'stoffa_panna', 'stoffa_vino', 'zafferano', 'cannella', 'pepe', 'robbia', 'farina')})

def atlante(CELLE=CELLE, DISEGNI=DISEGNI, uscita='merci_banchi_diff_1k.jpg', LATO=LATO, GRIGLIA=GRIGLIA):
    im = Image.new('RGB', (LATO, LATO), (120, 100, 80)); px = im.load(); q = LATO // GRIGLIA
    assert set(DISEGNI) == set(CELLE), set(DISEGNI) ^ set(CELLE)
    for nome, (c, r, w, h) in CELLE.items():
        f = DISEGNI[nome]
        for j in range(h * q):
            t = ((h - (j + .5) / q) - MARGINE) / (h - 2 * MARGINE)
            for i in range(w * q):
                s = ((i + .5) / q - MARGINE) / (w - 2 * MARGINE)
                px[c * q + i, r * q + j] = tuple(int(min(255, max(0, v))) for v in f(s, t))
    im.save(os.path.join(T, uscita), quality=93, subsampling=0)

def tende():
    """Tele delle tende: s lungo la facciata, t dall'orlo della balza (0) al muro (1). Tinture naturali (robbia, guado, ocra,
    verde oliva) o lino grezzo, scolorite dal sole sulla falda, con cuciture, polvere e aloni di pioggia."""
    C = dict(robbia=(144, 74, 58), guado=(84, 102, 122), ocra=(184, 144, 80), oliva=(108, 112, 74), lino=(196, 182, 152), paglierino=(200, 174, 122))
    V = dict(robbia=('robbia', None, 0), guado=('guado', None, 0), ocra=('ocra', None, 0), oliva=('oliva', None, 0), lino=('lino', None, 0),
             guado_righe=('guado', 'lino', 9), robbia_righe=('robbia', 'paglierino', 7), oliva_righe=('lino', 'oliva', -9), ocra_righe=('ocra', 'lino', 11), lino_bordo=('lino', 'robbia', 0))
    assert set(V) == set(CELLE_T), set(V) ^ set(CELLE_T)
    W, H = 512, 256; im = Image.new('RGB', (2 * W, 5 * H)); px = im.load(); m = 1 - 2 * MARGINE
    for n, (nome, (a, b, righe)) in enumerate(V.items()):
        r = random.Random(40 + n); col, rig = CELLE_T[nome]; A, B = C[a], C[b or a]; largo, medio, acqua = rumore(50 + n, 6, 4), rumore(70 + n, 20, 12), rumore(90 + n, 8, 5)
        filo = [math.sin(i * .9) for i in range(W)]
        for j in range(H):
            t = min(1, max(0, (1 - (j + .5) / H - MARGINE) / m)); batte = (.55 + .45 * sfuma(.1, .35, t)) * (1 - .8 * sfuma(.75, .98, t)); trama = 1 + .012 * math.sin(j * 1.1) - .3 * math.exp(-((t - .022) / .006) ** 2)
            sporca = .3 * math.exp(-((t - .17) / .03) ** 2) + .4 * sfuma(.93, 1, t) + .3 * (1 - sfuma(0, .08, t)); bordo = .03 < t < .13 or .2 < t < .225
            for i in range(W):
                s = min(1, max(0, ((i + .5) / W - MARGINE) / m)); L, M = largo(s, t), medio(s, t); x = min(.9999, max(0, s + .003 * (M - .5)))
                if righe > 0: q = math.floor(x * righe) % 2                                       # righe larghe
                elif righe < 0: k = (x * -righe) % 1; q = .3 < k < .5 or .6 < k < .66              # una riga larga e una sottile
                else: q = b and bordo                                                             # bordo tinto sulla balza
                c = B if q else A; g = sum(c) / 3; sole = batte * (.45 + .75 * L)                  # scolorita dove batte il sole
                c = misto(tuple(v + (g - v) * .26 * sole for v in c), (222, 212, 190), .1 * sole)
                k = (trama + .1 * (M - .5) + .11 * (r.random() - .5) + .012 * filo[i]) * (1 - .1 * math.exp(-((acqua(s, t) - .5) / .02) ** 2) * sfuma(.55, .75, L))   # trama e aloni di pioggia
                k *= 1 - .28 * (math.exp(-((s - 1 / 3) / .0022) ** 2) + math.exp(-((s - 2 / 3) / .0022) ** 2))   # cuciture fra i teli
                c = misto(scala(c, k), (112, 98, 78), min(.55, sporca * (.5 + M))); px[col * W + i, rig * H + j] = tuple(int(min(255, max(0, v))) for v in c)
    im.save(os.path.join(T, 'tende_botteghe_diff_1k.jpg'), quality=93, subsampling=0)

def brace():
    """Carboni accesi. In alto nell'immagine (sopra il carbone) nero e cenere con poche crepe, in basso il rosso del fuoco:
    il generatore mette le UV secondo la quota di ogni punto. Si ripete solo in orizzontale."""
    L = 512; im = Image.new('RGB', (L, L)); px = im.load()
    for j in range(L):
        for i in range(L):
            s, t = i / L, j / L; f = morbido(s, t, 1); fino = morbido(s + .5, t, 3)
            caldo = sfuma(.3, .95, t + .75 * (f - .5)); crepa = (1 - sfuma(.0, .05, abs(morbido(s + .2, t + .1, 1, 4) - .5))) * sfuma(.12, .6, t + .3 * (fino - .5))
            c = misto((22, 18, 17), (112, 104, 98), sfuma(.42, .72, fino) * (1 - .8 * t))        # carbone e cenere
            c = misto(c, (150, 30, 6), .9 * caldo); c = misto(c, (226, 92, 18), max(.75 * caldo * caldo * fino, .7 * crepa))
            px[i, j] = tuple(int(min(255, v)) for v in misto(c, (255, 176, 70), .6 * sfuma(.75, 1, t) * caldo * fino))
    im.save(os.path.join(T, 'brace_forno_diff_1k.jpg'), quality=92)

def juta():
    L, n = 512, 26; im = Image.new('RGB', (L, L)); px = im.load(); r = random.Random(5)
    ka, kb = [r.uniform(.72, 1.1) for _ in range(n)], [r.uniform(.72, 1.1) for _ in range(n)]
    for j in range(L):
        for i in range(L):
            s, t = i / L, j / L; x = s * n + .35 * (N2(s, t) - .5); y = t * n + .35 * (N2(t, s) - .5)
            a, b = math.floor(x), math.floor(y); u, v = x - a, y - b
            su = (a + b) % 2; k = (ka[a % n] * math.sin(math.pi * u) ** .5 * (.7 + .3 * math.sin(math.pi * v)) if su else
                                   kb[b % n] * math.sin(math.pi * v) ** .5 * (.7 + .3 * math.sin(math.pi * u)))
            c = misto((62, 46, 28), (176, 142, 96), k * (.8 + .4 * N4(s, t)))
            px[i, j] = tuple(int(min(255, q)) for q in scala(c, .92 + .16 * N1(s, t)))
    im.save(os.path.join(T, 'juta_trama_diff_1k.jpg'), quality=92)

if __name__ == '__main__':
    if 'tende' in sys.argv: tende(); sys.exit()   # solo questa
    if 'botteghe' in sys.argv: atlante(CELLE_B, {**DISEGNI_B, **{k: DISEGNI_P[k[2:]] for k in CELLE_B if k.startswith('p_')}}, 'merci_botteghe_diff_1k.jpg', 1280, 10); sys.exit()   # solo questa
    atlante(); atlante(CELLE_B, {**DISEGNI_B, **{k: DISEGNI_P[k[2:]] for k in CELLE_B if k.startswith('p_')}}, 'merci_botteghe_diff_1k.jpg', 1280, 10); atlante(CELLE_P, DISEGNI_P, 'merci_pezzi_diff_1k.jpg'); tende(); brace(); juta(); print('fatto')
