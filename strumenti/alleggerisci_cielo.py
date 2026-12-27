# A cosa serve: dimezza il peso di un cielo HDRI (.hdr, RGBE) senza toccare la parte che si vede. Le righe dall'alto fino
# a pochi gradi sotto l'orizzonte restano identiche byte per byte; piu' in basso (sempre coperto dal terreno) ogni blocco
# di pixel prende il suo colore medio: la luce ambiente dal basso resta la stessa e le righe uguali si comprimono (RLE).
# (serve numpy: usare il Python di Blender, 5.2\python\bin\python.exe)
# uso: python strumenti\alleggerisci_cielo.py ENTRATA.hdr USCITA.hdr [gradi sotto l'orizzonte, 4] [lato dei blocchi in px, 64]
import sys, numpy as np
src, dst = sys.argv[1], sys.argv[2]
gradi = float(sys.argv[3]) if len(sys.argv) > 3 else 4.0
lato = int(sys.argv[4]) if len(sys.argv) > 4 else 64

def leggi(p):
    b = open(p, 'rb').read(); i = b.index(b'\n\n') + 2; j = b.index(b'\n', i)
    t = b[i:j].split(); assert t[0] == b'-Y' and t[2] == b'+X', t
    H, W = int(t[1]), int(t[3]); a = np.zeros((H, W, 4), np.uint8); k = j + 1
    for y in range(H):
        assert b[k] == 2 and b[k + 1] == 2 and b[k + 2] * 256 + b[k + 3] == W, "atteso RLE nuovo"
        k += 4
        for c in range(4):
            x = 0
            while x < W:
                n = b[k]; k += 1
                if n > 128:
                    a[y, x:x + n - 128, c] = b[k]; k += 1; x += n - 128
                else:
                    a[y, x:x + n, c] = np.frombuffer(b, np.uint8, n, k); k += n; x += n
    return b[:i], a

def rle(riga):
    out = bytearray(); W = len(riga); x = 0; r = riga.tolist(); resto = []
    def scarica():
        for q in range(0, len(resto), 128):
            pezzo = resto[q:q + 128]; out.append(len(pezzo)); out.extend(pezzo)
        resto.clear()
    while x < W:
        n = 1
        while x + n < W and n < 127 and r[x + n] == r[x]:
            n += 1
        if n >= 4:
            scarica(); out += bytes((128 + n, r[x]))
        else:
            resto.extend(r[x:x + n])
        x += n
    scarica()
    return bytes(out)

testa, a = leggi(src); H, W = a.shape[:2]
y0 = int(np.ceil(H * (0.5 + gradi / 180.0))); b = a.copy()
lin = np.where(a[..., 3:] > 0, a[..., :3] * np.exp2(a[..., 3:].astype(np.float64) - 136.0), 0.0)
for y in range(y0, H, lato // 2):
    for x in range(0, W, lato):
        m = lin[y:y + lato // 2, x:x + lato].mean((0, 1)); mx = m.max()
        if mx < 1e-32:
            b[y:y + lato // 2, x:x + lato] = 0; continue
        e = int(np.floor(np.log2(mx))) + 1
        b[y:y + lato // 2, x:x + lato] = [*np.clip(np.round(m * 2.0 ** (8 - e)), 0, 255).astype(int), e + 128]
with open(dst, 'wb') as f:
    f.write(testa + b"-Y %d +X %d\n" % (H, W))
    for y in range(H):
        f.write(bytes((2, 2, W >> 8, W & 255)))
        for c in range(4):
            f.write(rle(b[y, :, c]))
_, v = leggi(dst); assert (v == b).all() and (v[:y0] == a[:y0]).all()
import os
print("righe intatte: %d di %d (fino a %.1f gradi sotto l'orizzonte); peso %.2f -> %.2f MB" % (
    y0, H, gradi, os.path.getsize(src) / 1e6, os.path.getsize(dst) / 1e6))
