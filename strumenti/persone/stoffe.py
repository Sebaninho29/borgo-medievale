# Tinte dei vestiti MPFB, in comune tra mpfb_realismo_vestiti.py e mpfb_esporta.py (che lo importano).
# Le tinte sono valori sRGB, come sono salvati i pixel delle PNG.
import numpy as np

# capo (parte del nome del materiale) -> (colore sRGB, contrasto della trama originale [0 = tinta piatta, 1 = trama intera],
#                                         trama di lana nuova al posto del disegno originale)
TINTE = {
    # la prima prova usava valori troppo scuri (tunica quasi nera)
    "viking_tunic": ((0.52, 0.38, 0.24), 0.0, True),   # lana bruna chiara, tinta unita: via cotta di maglia e aquila sul petto
    "viking_pants": ((0.30, 0.26, 0.21), 0.35),   # lana bruno-grigia
    "fisherman_sweater": ((0.62, 0.55, 0.42), 0.60),  # (non piu' usato) lana grezza
    "long_full_skirt": ((0.45, 0.20, 0.15), 0.25),   # (non piu' usato) robbia spenta
}


def tinta_di(nome_materiale):
    return next((v for k, v in TINTE.items() if k in nome_materiale), None)


def liscio(r, h, w, cella):
    """interpolazione morbida (smoothstep) di una griglia r a h x w pixel, una cella ogni `cella` pixel"""
    y = np.arange(h) / cella; x = np.arange(w) / cella
    y0 = y.astype(int); x0 = x.astype(int); fy = (y - y0)[:, None]; fx = (x - x0)[None, :]
    fy = fy * fy * (3 - 2 * fy); fx = fx * fx * (3 - 2 * fx)
    a = r[y0][:, x0]; b = r[y0][:, x0 + 1]; c = r[y0 + 1][:, x0]; d = r[y0 + 1][:, x0 + 1]
    return (a * (1 - fx) + b * fx) * (1 - fy) + (c * (1 - fx) + d * fx) * fy


def tingi(px, tinta):
    """px: pixel (h, w, 4) float32 sRGB, modificati e restituiti."""
    h, w = px.shape[:2]
    col, k = tinta[0], tinta[1]
    lum = px[..., :3] @ np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)
    m = max(float(lum[px[..., 3] > 0.5].mean()) if (px[..., 3] > 0.5).any() else float(lum.mean()), 1e-3)
    f = 1.0 + k * (lum / m - 1.0)
    if len(tinta) > 2 and tinta[2]:   # trama di lana nuova (fili e rumore) al posto del disegno originale
        yy, xx = np.mgrid[0:h, 0:w] / max(w, h)
        fili = 220
        trama = np.where((np.floor(fili * xx) + np.floor(fili * yy)) % 2 > 0, np.cos(2 * np.pi * fili * yy), np.cos(2 * np.pi * fili * xx))
        rng = np.random.default_rng(5); r = rng.standard_normal((h // 32 + 2, w // 32 + 2))
        macchie = liscio(r, h, w, 32)   # (prima: quadretti di 32 px con np.kron)
        f = f + 0.05 * trama + 0.025 * macchie
    px[..., :3] = np.clip(np.array(col, dtype=np.float32) * f[..., None], 0, 1)
    return px
