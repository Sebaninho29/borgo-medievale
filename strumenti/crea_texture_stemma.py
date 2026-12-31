# A cosa serve: disegna la tela e gli scudi con lo stemma del borgo (torre merlata d'oro su blu scuro), usati da
# stendardi_borgo() e scudi_borgo() in genera_quartiere.py. La torre e' la stessa della sopravveste delle guardie:
# stesse misure (armatura2.py, in metri attorno al centro) e stessi colori (armatura.py: BLU, BLU_S, ORO).
# Scrive in Blender\textures: stemma_borgo_diff_2k.jpg (colore) e stemma_borgo_nor_gl_1k.jpg (rilievo).
# Meta' sinistra = dritto, meta' destra = retro (fodera piu' scura, cuciture): il sito sceglie la meta' dal verso della faccia.
# uso: blender -b --factory-startup --python-exit-code 1 --python strumenti\crea_texture_stemma.py   (numeri casuali fissi: rifatta, e' identica)
import os, bpy, numpy as np
QUI = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'Blender', 'textures')
L = 2048
BLU, BLU_S, ORO = (.066, .096, .196), (.078, .114, .226), (.500, .385, .190)
# riquadri (px, y dall'alto): x, y, px al metro, larghezza m, altezza m, punta m, centro della torre dall'alto (m), scala della torre
# (gli stessi numeri sono in STEMMA_RIQUADRI di genera_quartiere.py)
R = dict(lungo=(16, 16, 472, .95, 3.40, .36, 1.32, 7.4), corto=(496, 16, 472, .80, 2.10, .30, .92, 6.3),
         scudo=(496, 1040, 300, 1.60, 2.10, 0, .87, 7.6), bandiera=(496, 1700, 440, 1.15, .73, .14, .33, 3.0))
rng = np.random.default_rng(1405)

def allarga(a, w, h):
    """Porta una griglia piccola a w x h con passaggi morbidi (smoothstep)."""
    def assi(n, m):
        t = np.linspace(0, n - 1, m); i = np.minimum(t.astype(int), n - 2); f = (t - i).astype(np.float32); return i, f * f * (3 - 2 * f)
    i, f = assi(a.shape[0], h); a = a[i] * (1 - f[:, None]) + a[i + 1] * f[:, None]
    i, f = assi(a.shape[1], w); return a[:, i] * (1 - f) + a[:, i + 1] * f

def sfoca(a, s):
    n = int(3 * s + 1); k = np.exp(-.5 * (np.arange(-n, n + 1) / s)**2); k /= k.sum()
    for asse in (0, 1): a = sum(w * np.roll(a, d, asse) for w, d in zip(k, range(-n, n + 1)))
    return a

def salva(a, nome, qualita):
    h, w = a.shape[:2]; img = bpy.data.images.new(nome, w, h); px = np.ones((h, w, 4), np.float32); px[..., :3] = np.clip(a[::-1], 0, 1); img.pixels.foreach_set(px.ravel())
    img.filepath_raw = os.path.join(QUI, nome); img.file_format = 'JPEG'; img.save(quality=qualita)

def rumore(passo, ottave=3):
    """Rumore morbido 0-1 su tutta l'immagine; passo in px (x, y)."""
    s = np.zeros((L, L)); w = 0
    for o in range(ottave):
        n = (max(2, int(L * 2**o / passo[0])), max(2, int(L * 2**o / passo[1])))
        s += allarga(rng.random((n[1], n[0])).astype(np.float32), L, L) * .5**o; w += .5**o
    s /= w; return np.clip((s - s.mean()) / (4 * s.std()) + .5, 0, 1)

def torre(X, Z):
    """Torre delle guardie: maschera e fughe dei mattoni (X, Z in metri alla misura della sopravveste)."""
    ax = abs(X)
    corpo = (ax < .0290 + np.clip(-Z - .030, 0, .05) * .16) & (Z > -.075) & (Z < .030); zocc = (ax < .0430) & (Z > -.088) & (Z <= -.075)
    mens = (ax < .0290 + np.clip((Z - .022) * 1.2, 0, .0125)) & (Z >= .022) & (Z < .034); cor = (ax < .0415) & (Z >= .034) & (Z < .052)
    mer = (Z >= .052) & (Z < .073) & ((ax < .0095) | ((ax > .0220) & (ax < .0415)))
    porta = (ax < .0105) & (Z > -.076) & (Z < -.045) | ((X**2 + (Z + .045)**2) < .0105**2) & (Z >= -.045)
    fin = (ax < .0045) & (Z > -.013) & (Z < .006) | ((X**2 + (Z - .006)**2) < .0045**2)
    T = (corpo | zocc | mens | cor | mer) & ~porta & ~fin
    r = np.floor(Z / .0128); fughe = T & ((abs(Z / .0128 - np.round(Z / .0128)) < .055) | (abs((X / .013 + .5 * (r % 2)) % 1 - .5) > .455))
    return T, fughe

SS = 2   # disegno al doppio e poi ridotto: bordi senza scalini
def ridotto(a): return a.reshape(L, SS, L, SS).mean((1, 3))
yy, xx = np.mgrid[0:L * SS, 0:L * SS].astype(np.float32); xx = (xx + .5) / SS; yy = (yy + .5) / SS
oro = np.zeros((L * SS, L * SS), bool); fug = oro.copy(); cuc = oro.copy(); rilievo = np.zeros((L * SS, L * SS), np.float32); legno = oro.copy()
giu = np.zeros((L * SS, L * SS), np.float32)   # 0 all'asta, 1 in punta
for lato in (0, 1):
    for nome, (px, py, k, w, h, punta, cz, sc) in R.items():
        m = 14; x0 = px + lato * L // 2; qui = (slice(int((py - m) * SS), int((py + h * k + m) * SS)), slice(int((x0 - m) * SS), int((x0 + w * k + m) * SS)))
        X = (xx[qui] - x0) / k - w / 2; Z = (yy[qui] - py) / k                     # metri: X dal centro, Z verso il basso
        if nome == 'scudo':
            q = np.clip((Z / h - .45) / .55, 0, 1); hw = w / 2 * (1 - q**2.2); pend = np.where(q > 0, w / 2 * 2.2 * q**1.2 / (.55 * h), 0)
            d = np.minimum((hw - abs(X)) / np.sqrt(1 + pend**2), Z); bordo = .085
        else:
            pen = punta / (w / 2); d = np.minimum(w / 2 - abs(X), (h - punta + punta * (1 - abs(X) / (w / 2)) - Z) / np.sqrt(1 + pen**2)); bordo = .055 if nome != 'bandiera' else .04
        T, F = torre(X / sc, -(Z - cz) / sc); B = d < bordo
        oro[qui] = T | B; fug[qui] = F & ~B; giu[qui] = np.clip(Z / h, 0, 1); legno[qui] = nome == 'scudo'
        # cuciture: a tratti lungo il bordo; sul retro anche due teli uniti al centro
        tratto = ((xx[qui] + yy[qui]) / k / .022 % 1) < .6
        if nome != 'scudo': cuc[qui] = (abs(d - bordo + .007) < .0022) & tratto | ((abs(X - .012) < .002) & (lato == 1) & tratto & ~T)
        rilievo[qui] = np.where(T | B, 1.0, 0.0)
O = ridotto(oro); FU = ridotto(fug); C = ridotto(cuc); G = ridotto(giu); LE = ridotto(legno); retro = np.arange(L)[None, :] >= L // 2
bordoscuro = sfoca(O, 2.2)
bordoscuro = np.where(O > .5, np.clip((1 - bordoscuro) * 2, 0, 1), np.clip(bordoscuro * 2, 0, 1) * .8)
# trama: tela grossa, fili ogni 3 px (circa 6 mm) piu' irregolarita' dei fili
Y, Xp = np.mgrid[0:L, 0:L]; tela = np.where((Xp // 2 + Y // 2) % 2 == 0, 1.0, -1.0); fv, fo = rumore((5, 420), 2) - .5, rumore((420, 5), 2) - .5
largo, medio, colate = rumore((420, 420)), rumore((90, 120)), rumore((34, 900), 2)
trama = (.055 * tela + .11 * (fv + fo)) * (1 - LE) + LE * .30 * (rumore((9, 700), 2) - .5)
col = np.zeros((L, L, 3))
usura = np.clip(.15 + .8 * (largo - .35) + .5 * (medio - .5) + .30 * (1 - G), 0, 1) * np.where(retro, .35, 1)   # il sole scolora in alto e sul dritto
for c in range(3):
    b = BLU[c] + (BLU_S[c] - BLU[c]) * np.clip(usura * 1.6, 0, 1) + (.030, .034, .040)[c] * np.clip(usura - .45, 0, 1)
    b = b * (1 + 1.3 * trama) * np.where(retro, .90, 1) * (1 - .20 * np.clip(colate - .55, 0, 1) * 2 * G)
    o = ORO[c] * (.86 + .20 * medio) * (1 + .9 * trama) * (1 - .10 * (1 - G) * largo) * (1 - (.14, .17, .22)[c] * np.clip(colate - .5, 0, 1) * 2 * G) * np.where(retro, .86, 1)
    o = o * (1 - .40 * FU * np.where(retro, .55, 1)); v = b * (1 - O) + o * O
    v = v * (1 - .42 * bordoscuro * np.where(O > .5, 1, .5)); v = v * (1 - C) + C * ORO[c] * np.where(O > .5, .62, .80); col[..., c] = v
polvere = (.30, .26, .20)   # orlo in basso: polvere e pioggia
p = np.clip((G - .86) / .14, 0, 1) * .16 * (.4 + 1.2 * medio) * (1 - LE)
col = col * (1 - p[..., None]) + np.array(polvere) * p[..., None]
salva(col, 'stemma_borgo_diff_2k.jpg', 95)
# rilievo (1k, OpenGL: verde verso l'alto): oro cucito sopra la tela, cuciture infossate, grinze
A = .9 * sfoca(ridotto(rilievo), 1.6) - .35 * FU - .5 * C + (5.0 * (rumore((130, 300)) - .5) + 1.6 * (rumore((40, 60), 2) - .5)) * (1 - LE) + (.35 * tela + .5 * (fv + fo)) * (1 - LE)
gy, gx = np.gradient(A); N = np.dstack([-gx * .55, gy * .55, np.ones_like(A)]).reshape(L // 2, 2, L // 2, 2, 3).mean((1, 3)); N /= np.linalg.norm(N, axis=2, keepdims=True)
salva(N * .5 + .5, 'stemma_borgo_nor_gl_1k.jpg', 93)
print('stemma_borgo: fatto')
