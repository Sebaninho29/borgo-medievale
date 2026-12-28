# -*- coding: utf-8 -*-
"""
esporta_borgo.py  -  Fase 2, passo 2: esporta la citta' intera per il web, divisa in zone.

Apre il .blend del borgo senza salvarlo e scrive in web/_esportazione/citta e web/public/citta:
    "C:\\Program Files\\Blender Foundation\\Blender 5.2\\blender.exe" --background
        "D:\\Quartiere_Mercato\\Blender\\quartiere_mercato.blend" --python web\\esporta_borgo.py
poi "npm run citta" comprime (meshopt, WebP) in web/public/citta.

Passi:
1. alberi e cespugli (istanze Poly Haven) -> impostori: un'immagine con trasparenza per variante + posizioni;
2. case interne degli isolati semplificate: via vetri, imposte, davanzali e architravi, finestre dipinte
   in una texture "a cella" (2,6 m x 2,8 m = un modulo di facciata per piano);
3. materiali procedurali -> materiali glTF semplici (texture 1k con tinta gia' applicata, normale);
4. tutto unito e diviso per zone (centro = piazza + Via Maestra, poi nord, sud, est, ovest);
5. occlusione ambientale cotta con Cycles nei colori dei vertici (le facce grandi vengono suddivise);
6. una .gltf per zona (texture esterne condivise) + citta.json con zone, impostori e camere.
"""
import bpy, bmesh, os, math, time, json, hashlib, heapq
import numpy as np
from mathutils import Vector, Matrix
from mathutils.kdtree import KDTree

# ============================== PARAMETRI ==============================
LATO_TEX     = 1024         # texture dei materiali
LATO_IMPOST  = 1024         # immagini degli impostori (da vicino a 512 px le foglie erano sfocate)
LATO_MAX_AO  = 3.0          # lato massimo (m) dei poligoni prima della cottura dell'AO
CAMPIONI_AO  = 64
DISTANZA_AO  = 4.0          # m: raggio dell'occlusione
CELLA        = (2.6, 2.8)   # modulo di facciata delle finestre dipinte (larghezza, altezza)
LATO_RIQUADRO = 25.0        # m: le zone si dividono in riquadri (precisione della quantizzazione, culling, ombre)
FONDO_QUOTA = 0.01          # m: facce rivolte in basso sotto questa quota, chiuse fra pareti: fondi appoggiati a terra (si tolgono)
FONDO_MAT = ('prato', 'terra', 'selciato', 'lastricato')   # ...solo di questi materiali (aiuole, prati, lastre); i fondi
                            # degli edifici restano girati in su: sul web fanno da pavimento (in Cycles si vede il retro)
CAMPAGNA_VICINA = 400.0     # m: il prato con tutti i vertici entro questa distanza dalla fontana va a riquadri anche lui
                            # (la campagna lontana, fino a 2,5 km, quantizzata in un pezzo solo ha ~8 cm di precisione)
SEMPLIFICA_INTERNI = False  # True = case interne con finestre dipinte (meno triangoli, brutte da vicino)
LATO_TEX_SUOLO = 2048       # suolo vicino al giocatore: texture piu' fini
SUOLO = {'selciato', 'terra', 'terra_erbosa', 'pietra_cordoli'}   # 2k: strade, cortili e cordoli (visti da
                            # vicino); fossato e campagna restano a 1k
CONTRASTO_TERRA = 0.6       # la terra battuta, schiarita, diventava troppo contrastata
TETTI_WEB = {'coppi_web', 'ardesia_web', 'paglia_web', 'coppi_vecchi_web'}
A_RIGHE = ('telo_', 'tenda', 'stendardo', 'festone')   # tessuti a righe: le UV hanno un verso, non riproiettarle
LEGNI_WEB = {'legno_travi_web', 'legno_grezzo_web', 'argilla_forno_web', 'legno_corteccia_web',
             'legno_anelli_web'}   # venatura lungo il pezzo (_uv_legno del generatore): idem
AREA_PENDIO = 0.5           # m2: sotto questa area le facce inclinate tengono le UV del generatore
CORSI_PAGLIA = 4            # corsi di paglia per ripetizione della texture (2,5 m): da lontano la falda si legge
SEGMENTI_TRONCO = 32        # tronchi del falegname ricostruiti lisci, con UV cilindriche
TINTA_ARDESIA = (0.6, 0.66, 0.76)   # lastre di ardesia sul web: grigio-azzurro, non beige
EMISSIONE_BRACE = 2.0       # la brace (30 in Cycles) sul web diventava una macchia bianca
CUOCI = ('foglie', 'fieno')  # materiali procedurali senza immagine (rilievo Voronoi o rumore): colore e normale cotti
LATO_CUOCI = 1024            # in immagini da 1 m di lato che si ripetono senza giunte
SCURO_CAVITA, CHIARO_CIUFFI = 0.72, 1.15   # colore cotto: fattore sul colore di base nelle cavita' e sui ciuffi
MACCHIE = ('terracotta', 'juta')   # tinta unita con macchie di sporco e variazione di tono (rumore): colore cotto
LATO_MACCHIE = 512                 # in immagini da 1 m di lato che si ripetono senza giunte (macchie morbide)
SCALA_MACCHIE = (6.0, 1.5)         # rumore delle macchie e del tono, per metro: in Blender il rumore e' in
                                   # coordinate di oggetto a scala 0,35 (chiazze di metri); sul web le macchie
                                   # devono stare sul singolo vaso o sacco
SPORCO_MACCHIE = {'terracotta': 0.35}   # sporco massimo cotto (in Blender 0,22): sui vasi piccoli non si vedeva
LATO_NOR_MACCHIE = 512             # normale del tessuto dei sacchi: basta 512 px (a 1k pesava quasi tutto il punto)
# tinte unite di semplice() cotte come le macchie (colore di base, tono e macchie a rumore, si ripete ogni metro):
# macchie = colore delle macchie, intervallo del rumore (da, a, forza minima, forza massima), scala (macchie, tono) per metro
TINTE_COTTE = {
    'cuoio':  dict(macchie=(0.13, 0.065, 0.03), intervallo=(0.45, 0.75, 0.0, 0.55), scala=(5.0, 1.2)),    # pelli: chiazze scure
    'cavolo': dict(macchie=(0.06, 0.16, 0.03), intervallo=(0.4, 0.7, 0.0, 0.6), scala=(14.0, 4.0)),      # foglie a venature
    'zucca':  dict(macchie=(0.42, 0.48, 0.24), intervallo=(0.4, 0.7, 0.0, 0.4), scala=(9.0, 2.5)),       # zucca a fiasco: verde chiaro appena marezzato
    'pane':   dict(macchie=(0.78, 0.7, 0.55), intervallo=(0.55, 0.75, 0.0, 0.5), scala=(12.0, 3.0)),     # crosta con farina
}
# contrasto delle immagini cotte: scarto tipo della luminosita' / luminosita' media (i colori cotti uscivano quasi
# piatti, +-3-4%: il fieno sembrava una scatola beige). L'immagine si allarga attorno alla media fino a questo valore
CONTRASTO_COTTO = {'fieno': 0.15, 'foglie': 0.08, 'juta': 0.12, 'terracotta': 0.12,
                   'cuoio': 0.12, 'cavolo': 0.12, 'zucca': 0.06, 'pane': 0.12}
# tono variabile per pezzo (come 'Random Per Island' di variazione() in Blender): valore 1 +- var e tinta +- var * 0,2
# di giro, scritti nei canali liberi dell'AO dei vertici (G = tinta + 0,5; A = valore / 2) dove non c'e' una tela (B = 0)
TONO_PEZZI = ('fiori_', 'mela', 'arancia', 'limone', 'uva', 'formaggio', 'cavolo', 'zucca', 'pane', 'cuoio', 'canne', 'merci',
              'legno_travi', 'legno_grezzo', 'pietra_cornici', 'legno_corteccia', 'legno_anelli')
TONO_SENZA_TINTA = ('cuoio', 'legno_', 'pietra_cornici', 'merci', 'zucca')   # solo luminosita': con la tinta qualche pelle diventava giallo-oliva
# interni delle botteghe (attributo 'penombra' del generatore, 0-1): quanto si toglie dell'occlusione cotta e quanto si
# alza il colore dei vertici (canale A) in fondo; restano in penombra, ma scaffali e merce si riconoscono da 5 m
INTERNI_BOTTEGHE = dict(ao=0.75, tono=0.75, ao_fondo=0.6, tono_fondo=0.1)   # fondo = tavole e scaffali, piu' scuri della merce
# fibre cotte: fattori sulla scala del rumore lungo u (orizzontale) e v; il fieno era 6 volte piu' fitto in altezza
# (macchie corte e tonde): fibre lunghe e sottili lungo la balla
FIBRE_COTTE = {'fieno': (0.2, 1.5)}
# festoni: la normale del tessuto della juta (stessa immagine, gia' nel sito), UV piane in metri sulle bandierine
NORMALE_FESTONI = 'juta'
# il selciato delle strade ha sul web uno spostamento di profondita' forte (citta.js) per vincere sul suolo:
# gli altri oggetti con lo stesso materiale (lastricato dei passaggi e dei cortili) usano una copia senza
LASTRICATO_SPOSTATO = ('Selciato',)
# colature sotto i davanzali degli intonaci (canale G dell'AO dove non c'e' una tela; citta.js, intonacoVissuto): quanto
# scendono (m), quanto sbordano ai lati della finestra, sfumatura laterale, distanza massima fra vetro e filo del muro
COLATURE = dict(alto=0.95, sbordo=0.1, sfuma=0.16, muro=0.4)
# vento: tipo di tela nel canale B dell'AO (codice / 8); G = liberta', A = dondolio dei festoni (citta.js, VENTO_GLSL)
TELE = {'stendardo': 1, 'banderuola': 2, 'telo': 3, 'tenda': 4, 'festone': 5, 'insegna': 6}
# oggetti rigidi che dondolano a pendolo attorno all'asse Y locale passante per l'origine (tipo 'insegna')
INSEGNE = ('Insegna_Cinghiale',)
# ripetizioni dei muri (uv_muri): la texture gira gli spigoli invece di specchiarsi, e ogni casa parte da un punto suo
MURI = ('pietra_blocchi', 'pietra_muro', 'pietra_mura', 'mattoni', 'intonaco_bianco', 'intonaco_giallo', 'intonaco_rosa',
        'pietra_chiesa', 'pietra_campanile')
MURI_LEGNO = {'tavole': 4.0, 'assi': 4.0}   # pareti di tavole: solo i pezzi di almeno tanti m2 (porte e casse restano com'erano)
VOLTA = 1.1                                 # m: oltre questa profondita' un arco e' una volta e si srotola come un cilindro
VOLTA_AO = 0.6                              # occlusione minima in chiave delle volte
GRONDA_MAX = 20.0                           # m: scala della distanza dalla gronda nel canale A dell'AO (citta.js, GRONDA)
# macchie che si riconoscono nella texture ripetuta: (quanto si spianano le chiazze larghe, scarto massimo di tinta di un
# sasso rispetto agli altri e quanto ne resta oltre, idem per la luminosita' dei segni chiari)
SPIANA = {'pietra_blocchi': (0.8, 0.7, 0.15, 3.0), 'pietra_muro': (0.75, 1.3, 0.4, 3.0), 'pietra_mura': (0.75, 1.3, 0.4, 3.0),
          'mattoni': (0.8, 0.9, 0.3, 3.0), 'assi': (0.6, 1.5, 0.3, 1.6), 'tavole': (0.6, 1.5, 0.3, 1.6)}
# =======================================================================

QUI = os.path.dirname(os.path.abspath(__file__))
ESPORT = os.path.join(QUI, "_esportazione", "citta")
TEX_TMP = os.path.join(QUI, "_tex_esportazione")
PUBBLICO = os.path.join(QUI, "public", "citta")
for d in (ESPORT, TEX_TMP, PUBBLICO, os.path.join(PUBBLICO, "impostori")):
    os.makedirs(d, exist_ok=True)

ZONE = ['centro', 'nord', 'sud', 'est', 'ovest']

def zona_di(x, y):
    """centro = piazza + Via Maestra fino al ponte della Porta Est (da caricare per prima)."""
    if -32 <= x <= 32 and -28 <= y <= 28:
        return 'centro'
    if 14 <= x <= 135 and abs(y - (0.6 + (x - 32) * 0.186)) <= 26:
        return 'centro'
    if x < -32: return 'ovest'
    if y > 24: return 'nord'
    if x < 35: return 'sud'
    return 'est'

def b2t(v):   # Blender (x, y, z) -> three (x, z, -y)
    return [round(v[0], 3), round(v[2], 3), round(-v[1], 3)]

# ----------------------------------------------------------------------
#  TEXTURE E MATERIALI PER IL WEB
# ----------------------------------------------------------------------
def srgb_lin(c): return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
def lin_srgb(c): return np.where(c <= 0.0031308, c * 12.92, 1.055 * np.power(np.maximum(c, 0), 1 / 2.4) - 0.055)

def allarga_contrasto(img, obiettivo):
    """Allarga i colori dell'immagine attorno alla media finche' lo scarto tipo della luminosita' (pesi 0,299 / 0,587
    / 0,114, sui valori sRGB come nel sito) diventa 'obiettivo' volte la luminosita' media. Restituisce (prima, dopo)."""
    if not obiettivo:
        return None
    n = img.size[0] * img.size[1]; px = np.empty(n * 4, np.float32); img.pixels.foreach_get(px); px = px.reshape(n, 4)
    lum = px[:, :3] @ np.array([0.299, 0.587, 0.114], np.float32)
    prima = float(lum.std() / max(lum.mean(), 1e-6))
    k = obiettivo / max(prima, 1e-6)
    media = px[:, :3].mean(0)
    px[:, :3] = np.clip(media + (px[:, :3] - media) * k, 0.0, 1.0)
    lum = px[:, :3] @ np.array([0.299, 0.587, 0.114], np.float32)
    img.pixels.foreach_set(px.ravel()); img.update()
    return round(prima, 3), round(float(lum.std() / max(lum.mean(), 1e-6)), 3)

def salva(img, nome, formato='JPEG'):
    img.name = nome
    img.filepath_raw = os.path.join(TEX_TMP, nome + ('.jpg' if formato == 'JPEG' else '.png'))
    img.file_format = formato; img.save()
    return img

_IMMAGINI = {}
def spiana(rgb, lato, forza, soglia, resto, chiari):
    """Toglie dalla texture (lineare, lato x lato) cio' che si riconosce quando si ripete: le chiazze larghe di tono e di
    tinta (divise per la loro sfocatura, che si ripete anche lei) e i sassi di un colore molto diverso dagli altri."""
    c = np.maximum(rgb.reshape(lato, lato, 3), 1e-4)
    k = np.fft.fftfreq(lato) * lato; filtro = np.exp(-2 * (np.pi * 0.09) ** 2 * (k[:, None] ** 2 + k[None, :] ** 2))
    for i in range(3):
        largo = np.real(np.fft.ifft2(np.fft.fft2(c[..., i]) * filtro)); c[..., i] *= (largo.mean() / np.maximum(largo, 1e-4)) ** forza
    peso = np.array([0.2126, 0.7152, 0.0722]); lum = c @ peso
    # tinta: rapporti rosso/verde e blu/verde, sfocati su pochi pixel (il sasso intero, non la grana)
    fine = np.exp(-2 * (np.pi * 0.006) ** 2 * (k[:, None] ** 2 + k[None, :] ** 2))
    for i in (0, 2):
        x = np.log(c[..., i] / c[..., 1]); x = np.real(np.fft.ifft2(np.fft.fft2(x) * fine)); m, s = np.median(x), x.std()
        e = np.abs(x - m) - soglia * s; c[..., i] *= np.exp(-np.sign(x - m) * np.maximum(e, 0) * (1 - resto))
    c *= (lum / np.maximum(c @ peso, 1e-4))[..., None]
    tetto = lum.mean() + chiari * lum.std(); c *= (np.minimum(lum, tetto + (lum - tetto) * 0.3) / np.maximum(lum, 1e-4))[..., None]
    return c.reshape(-1, 3).astype(np.float32)

def immagine_web(img, tinta=None, sat=1.0, dati=False, lato=LATO_TEX, contrasto=1.0, macchie=None):
    """Copia a 'lato' px con tinta, saturazione e contrasto applicati in lineare; nome deterministico."""
    chiave = (img.filepath, tinta and tuple(round(t, 3) for t in tinta), round(sat, 3), lato, round(contrasto, 3)) + ((macchie,) if macchie else ())
    if chiave in _IMMAGINI:
        return _IMMAGINI[chiave]
    nuova = img.copy(); nuova.scale(lato, lato)
    # dal nome dell'immagine: os.path.basename('//textures\x.jpg') in Blender da' '' e tutte le mappe delle normali
    # finivano nello stesso file "Image" (sul web ogni materiale aveva la normale dell'ultimo scritto)
    base = os.path.splitext(img.name)[0].replace('_2k', '').replace('_1k', '')
    if lato != LATO_TEX:
        base += "_%d" % lato
    if not dati and (tinta is not None or sat != 1.0 or contrasto != 1.0 or macchie):
        px = np.empty(lato * lato * 4, np.float32); nuova.pixels.foreach_get(px); px = px.reshape(-1, 4)
        rgb = srgb_lin(px[:, :3])
        if macchie:
            rgb = spiana(rgb, lato, *macchie)
        if sat != 1.0:
            lum = rgb @ np.array([0.2126, 0.7152, 0.0722], np.float32); rgb = lum[:, None] + (rgb - lum[:, None]) * sat
        if tinta is not None:
            rgb = rgb * np.array(tinta, np.float32)
        if contrasto != 1.0:
            media = rgb.mean(axis=0); rgb = media + (rgb - media) * contrasto
        px[:, :3] = lin_srgb(np.clip(rgb, 0, 1)); nuova.pixels.foreach_set(px.ravel())
        base += "_" + hashlib.md5(repr(chiave).encode()).hexdigest()[:6]
    salva(nuova, base)
    if dati:
        nuova.colorspace_settings.name = 'Non-Color'
    _IMMAGINI[chiave] = nuova
    return nuova

def immagine_righe(c1, c2):
    nome = "righe_" + hashlib.md5(repr((c1, c2)).encode()).hexdigest()[:6]
    if nome in _IMMAGINI:
        return _IMMAGINI[nome]
    img = bpy.data.images.new(nome, 64, 4)
    px = np.zeros((4, 64, 4), np.float32)
    px[:, :32, :3] = lin_srgb(np.array(c1, np.float32)); px[:, 32:, :3] = lin_srgb(np.array(c2, np.float32)); px[..., 3] = 1
    img.pixels.foreach_set(px.ravel()); salva(img, nome, 'PNG')
    _IMMAGINI[nome] = img
    return img

def tetto_leggibile(img, nome, corsi=0, contrasto=1.35, luce=1.0):
    """Tetti leggibili anche da lontano: fili e lastre con piu' contrasto, chiazze larghe (materiale piu' vecchio
    e piu' nuovo) e, per la paglia, corsi sovrapposti con le punte chiare e l'ombra sotto il corso di sopra.
    Le texture originali hanno solo dettagli fini e da 10-20 m diventavano un colore uniforme."""
    lato = img.size[0]
    px = np.empty(lato * lato * 4, np.float32); img.pixels.foreach_get(px); px = px.reshape(lato, lato, 4)
    rgb = srgb_lin(px[..., :3])
    media = rgb.reshape(-1, 3).mean(axis=0); rgb = media + (rgb - media) * contrasto
    x = np.arange(lato)[None, :] / lato; v = np.arange(lato)[:, None] / lato     # v cresce verso il colmo
    f = np.ones((lato, lato), np.float32)
    if corsi:
        rng = np.random.default_rng(7)
        bordo = sum(a * np.sin(2 * np.pi * (k * x + rng.random())) for k, a in ((3, 0.05), (7, 0.03), (17, 0.015)))
        c = (v * corsi + bordo) % 1.0                                           # 0 = punte del corso
        f = np.where(c < 0.1, 1.25 - c, 1.15 - 0.45 * np.clip((c - 0.1) / 0.9, 0, 1) ** 1.6)
    chiazze = 1.0 + 0.16 * np.sin(2 * np.pi * (x + 0.3 * np.sin(2 * np.pi * v))) * np.sin(2 * np.pi * (2 * v + 0.2))         + 0.08 * np.sin(2 * np.pi * (3 * x - 2 * v + 0.6))
    rgb = rgb * (f * chiazze)[..., None] * luce
    px[..., :3] = lin_srgb(np.clip(rgb, 0, 1))
    nuova = bpy.data.images.new(nome, lato, lato); nuova.pixels.foreach_set(px.ravel())
    return salva(nuova, nome)

def _collegato_da(sock, tipo):
    return sock.is_linked and sock.links[0].from_node.type == tipo

def leggi_materiale(m):
    d = dict(diff=None, nor=None, forza_nor=1.0, scala=1.0, tinta=None, sat=1.0, colore=None, righe=None,
             passo_righe=0.22, rugo=0.8, metallo=0.0, emissione=None, alfa=1.0)
    if not m.use_nodes or m.node_tree is None:
        d['colore'] = tuple(m.diffuse_color[:3]); return d
    nodi = m.node_tree.nodes
    b = next((n for n in nodi if n.type == 'BSDF_PRINCIPLED'), None)
    for n in nodi:
        if n.type == 'TEX_IMAGE' and n.image:
            f = n.image.filepath.lower()
            if '_diff_' in f: d['diff'] = n.image
            elif '_nor_gl_' in f: d['nor'] = n.image
        elif n.type == 'MAPPING' and _collegato_da(n.inputs['Vector'], 'TEX_COORD') \
                and n.inputs['Vector'].links[0].from_socket.name == 'UV':
            d['scala'] = n.inputs['Scale'].default_value[0]
        elif n.type == 'NORMAL_MAP':
            d['forza_nor'] = n.inputs['Strength'].default_value
        elif n.type == 'MIX' and n.data_type == 'RGBA':
            fa = n.inputs[0]
            A = next(s for s in n.inputs if s.name == 'A' and s.type == 'RGBA')
            B = next(s for s in n.inputs if s.name == 'B' and s.type == 'RGBA')
            if n.blend_type == 'MULTIPLY' and not fa.is_linked and fa.default_value > 0.99 and not B.is_linked \
                    and _collegato_da(A, 'HUE_SAT'):
                d['tinta'] = tuple(B.default_value[:3])
            if n.blend_type == 'MIX' and fa.is_linked and fa.links[0].from_node.type == 'MATH' \
                    and fa.links[0].from_node.operation == 'GREATER_THAN':
                d['righe'] = (tuple(A.default_value[:3]), tuple(B.default_value[:3]))
        elif n.type == 'HUE_SAT' and not n.inputs['Saturation'].is_linked and n.inputs['Saturation'].default_value < 0.99:
            d['sat'] = n.inputs['Saturation'].default_value
        elif n.type == 'RGB':
            d['colore'] = tuple(n.outputs[0].default_value[:3])
        elif n.type == 'MATH' and n.operation == 'MULTIPLY' and not n.inputs[1].is_linked and n.inputs[1].default_value > 1:
            d['passo_righe'] = 1.0 / n.inputs[1].default_value
    if b:
        if not b.inputs['Roughness'].is_linked: d['rugo'] = b.inputs['Roughness'].default_value
        d['metallo'] = b.inputs['Metallic'].default_value
        if d['colore'] is None and not b.inputs['Base Color'].is_linked:
            d['colore'] = tuple(b.inputs['Base Color'].default_value[:3])
        try:
            if b.inputs['Emission Strength'].default_value > 0:
                d['emissione'] = (tuple(b.inputs['Emission Color'].default_value[:3]), b.inputs['Emission Strength'].default_value)
        except KeyError:
            pass
        d['alfa'] = b.inputs['Alpha'].default_value
    return d

def nuovo_mat_web(nome):
    w = bpy.data.materials.new(nome); w.use_nodes = True
    nt = w.node_tree; nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputMaterial'); b = nt.nodes.new('ShaderNodeBsdfPrincipled')
    nt.links.new(b.outputs[0], out.inputs['Surface'])
    return w, nt, b

def _immagine_su(nt, b, img, scala, sock='Base Color'):
    tc = nt.nodes.new('ShaderNodeTexCoord'); mp = nt.nodes.new('ShaderNodeMapping')
    mp.inputs['Scale'].default_value = (scala[0], scala[1], 1.0)
    nt.links.new(tc.outputs['UV'], mp.inputs['Vector'])
    t = nt.nodes.new('ShaderNodeTexImage'); t.image = img
    nt.links.new(mp.outputs[0], t.inputs['Vector'])
    if sock == 'Normal':
        nm = nt.nodes.new('ShaderNodeNormalMap'); nt.links.new(t.outputs['Color'], nm.inputs['Color'])
        nt.links.new(nm.outputs['Normal'], b.inputs['Normal']); return nm
    nt.links.new(t.outputs['Color'], b.inputs[sock])

def cuoci_procedurale(m):
    """Colore e normale (spazio tangente, OpenGL) di un materiale procedurale senza immagine, cotti con Cycles in
    immagini LATO_CUOCI px che coprono 1 m di UV. Il rilievo e' quello del materiale (stesso nodo Voronoi o rumore,
    stesse impostazioni, stesso Bump), calcolato su coordinate periodiche: le UV (u, v) diventano un toro in 4D,
    (Ru cos 2pi u, Ru sin 2pi u, Rv cos 2pi v, Rv sin 2pi v), con 2pi R = 1 m per la scala del Mapping del materiale
    (il fieno e' 6 volte piu' fitto in altezza): la texture si ripete ogni metro senza giunte. Il colore e' quello di
    base del materiale (in Blender la variazione per isola cambia solo il tono di ogni pezzo). La scena non cambia:
    tutto avviene in una scena temporanea che poi si cancella."""
    nodi = m.node_tree.nodes
    tex = next(n for n in nodi if n.type in ('TEX_VORONOI', 'TEX_NOISE'))
    bump = next(n for n in nodi if n.type == 'BUMP')
    uscita = next(l.from_socket.name for l in m.node_tree.links if l.from_node == tex and l.to_node == bump)
    rgb = next(n for n in nodi if n.type == 'RGB').outputs[0].default_value[:3]
    mp = next((n for n in nodi if n.type == 'MAPPING'), None)
    sx, sy, sz = mp.inputs['Scale'].default_value if mp else (1.0, 1.0, 1.0)
    fu, fv = FIBRE_COTTE.get(m.name, (1.0, 1.0))
    ru, rv = sx * fu / (2 * math.pi), sz * fv / (2 * math.pi)            # u lungo l'orizzontale, v lungo la verticale
    sc = bpy.data.scenes.new("_cuoci_" + m.name); sc.render.engine = 'CYCLES'; sc.cycles.samples = 16
    sc.render.bake.margin = 0
    me = bpy.data.meshes.new("_cuoci"); me.from_pydata([(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)], [], [(0, 1, 2, 3)])
    uv = me.uv_layers.new(); [setattr(uv.data[i], 'uv', c) for i, c in enumerate(((0, 0), (1, 0), (1, 1), (0, 1)))]
    ob = bpy.data.objects.new("_cuoci", me); sc.collection.objects.link(ob)
    w = bpy.data.materials.new("_cuoci_" + m.name); w.use_nodes = True; nt = w.node_tree; L = nt.links
    b = next(n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED'); out = next(n for n in nt.nodes if n.type == 'OUTPUT_MATERIAL')
    tc = nt.nodes.new('ShaderNodeTexCoord'); se = nt.nodes.new('ShaderNodeSeparateXYZ'); L.new(tc.outputs['UV'], se.inputs[0])
    def mat_(op, a, v):
        n = nt.nodes.new('ShaderNodeMath'); n.operation = op
        L.new(a, n.inputs[0]) if not isinstance(a, float) else None
        n.inputs[1].default_value = v
        return n.outputs[0]
    def trig(op, s, r):
        ang = mat_('MULTIPLY', s, 2 * math.pi); n = nt.nodes.new('ShaderNodeMath'); n.operation = op
        L.new(ang, n.inputs[0]); return mat_('MULTIPLY', n.outputs[0], r)
    cx = nt.nodes.new('ShaderNodeCombineXYZ')
    L.new(trig('COSINE', se.outputs['X'], ru), cx.inputs['X']); L.new(trig('SINE', se.outputs['X'], ru), cx.inputs['Y'])
    L.new(trig('COSINE', se.outputs['Y'], rv), cx.inputs['Z'])
    t2 = nt.nodes.new(tex.bl_idname)
    if tex.type == 'TEX_VORONOI':
        t2.voronoi_dimensions = '4D'
        for pr in ('feature', 'distance', 'normalize'):
            if hasattr(tex, pr): setattr(t2, pr, getattr(tex, pr))
    else:
        t2.noise_dimensions = '4D'
        for pr in ('noise_type', 'normalize'):
            if hasattr(tex, pr): setattr(t2, pr, getattr(tex, pr))
    for s in tex.inputs:
        if s.name not in ('Vector', 'W') and not s.is_linked and s.name in t2.inputs and hasattr(s, 'default_value'):
            t2.inputs[s.name].default_value = s.default_value
    L.new(cx.outputs[0], t2.inputs['Vector']); L.new(trig('SINE', se.outputs['Y'], rv), t2.inputs['W'])
    b2 = nt.nodes.new('ShaderNodeBump')
    b2.inputs['Strength'].default_value = bump.inputs['Strength'].default_value
    b2.inputs['Distance'].default_value = bump.inputs['Distance'].default_value
    L.new(t2.outputs[uscita], b2.inputs['Height']); L.new(b2.outputs['Normal'], b.inputs['Normal'])
    # colore: quello di base, piu' scuro nelle cavita' del rilievo e piu' chiaro sui ciuffi (un'immagine a tinta
    # unita, prune() di prepara_citta.mjs la trasformerebbe in un colore e basta)
    mr = nt.nodes.new('ShaderNodeMapRange'); mr.clamp = True
    lo, hi = (0.0, 0.6) if tex.type == 'TEX_VORONOI' else (0.3, 0.7)
    for k, v in (('From Min', lo), ('From Max', hi), ('To Min', SCURO_CAVITA), ('To Max', CHIARO_CIUFFI)):
        mr.inputs[k].default_value = v
    L.new(t2.outputs[uscita], mr.inputs['Value'])
    mc = nt.nodes.new('ShaderNodeVectorMath'); mc.operation = 'SCALE'; mc.inputs[0].default_value = rgb
    L.new(mr.outputs[0], mc.inputs['Scale'])
    em = nt.nodes.new('ShaderNodeEmission'); L.new(mc.outputs[0], em.inputs['Color'])
    me.materials.append(w)
    immagini = {}
    for tipo, nome, dati in (('EMIT', m.name + "_cotto_col", False), ('NORMAL', m.name + "_cotto_nor", True)):
        img = bpy.data.images.new(nome, LATO_CUOCI, LATO_CUOCI, alpha=False)
        if dati:
            img.colorspace_settings.name = 'Non-Color'
        ti = nt.nodes.new('ShaderNodeTexImage'); ti.image = img; nt.nodes.active = ti
        L.new((em if tipo == 'EMIT' else b).outputs[0], out.inputs['Surface'])
        with bpy.context.temp_override(scene=sc, view_layer=sc.view_layers[0], active_object=ob, object=ob,
                                       selected_objects=[ob], selected_editable_objects=[ob]):
            ob.select_set(True, view_layer=sc.view_layers[0]); sc.view_layers[0].objects.active = ob
            bpy.ops.object.bake(type=tipo, normal_space='TANGENT', use_clear=True, margin=0)
        if tipo == 'EMIT':
            print("  contrasto", m.name, allarga_contrasto(img, CONTRASTO_COTTO.get(m.name)))
        immagini[tipo] = salva(img, nome, 'PNG' if dati else 'JPEG')
        if dati:
            img.colorspace_settings.name = 'Non-Color'
    bpy.data.objects.remove(ob); bpy.data.meshes.remove(me); bpy.data.materials.remove(w); bpy.data.scenes.remove(sc)
    print("Cotto", m.name, f"({tex.type}, uscita {uscita}, scala {tuple(round(v, 2) for v in (sx, sy, sz))}):",
          [i.name for i in immagini.values()])
    return immagini['EMIT'], immagini['NORMAL']

def cuoci_macchie(m):
    """Colore di un materiale a tinta unita di pbr() (vasi, sacchi), cotto con Cycles in un'immagine LATO_MACCHIE px
    che copre 1 m di UV e si ripete senza giunte (toro in 4D, come cuoci_procedurale): il colore di base con la
    variazione di tono (+-var del materiale) e le macchie di sporco (stesso colore e stesso intervallo del rumore del
    materiale), a scala SCALA_MACCHIE. La scena non cambia: tutto avviene in una scena temporanea che poi si cancella."""
    nodi = m.node_tree.nodes; L0 = m.node_tree.links
    rgb = next(n for n in nodi if n.type == 'RGB').outputs[0].default_value[:3]
    if m.name in TINTE_COTTE:   # semplice(): nessun rumore nel materiale, macchie e scala dalla tabella
        t_ = TINTE_COTTE[m.name]; sporco = t_['macchie']; intervallo = list(t_['intervallo']); scala_m = t_['scala']
        dettaglio = 4.0
    else:
        no = next(n for n in nodi if n.type == 'TEX_NOISE' and _collegato_da(n.inputs['Vector'], 'TEX_COORD'))
        mr0 = next(l.to_node for l in L0 if l.from_node == no and l.to_node.type == 'MAP_RANGE')
        mix0 = next(l.to_node for l in L0 if l.from_node == mr0 and l.to_node.type == 'MIX')
        sporco = next(x for x in mix0.inputs if x.name == 'B' and x.type == 'RGBA').default_value[:3]
        intervallo = [mr0.inputs[k].default_value for k in ('From Min', 'From Max', 'To Min', 'To Max')]
        intervallo[3] = SPORCO_MACCHIE.get(m.name, intervallo[3])
        scala_m = SCALA_MACCHIE; dettaglio = no.inputs['Detail'].default_value
    hs = next(n for n in nodi if n.type == 'HUE_SAT' and n.inputs['Value'].is_linked)   # variazione()
    var = hs.inputs['Value'].links[0].from_node.inputs['To Max'].default_value - 1.0
    sc = bpy.data.scenes.new("_cuoci_" + m.name); sc.render.engine = 'CYCLES'; sc.cycles.samples = 4
    sc.render.bake.margin = 0
    me = bpy.data.meshes.new("_cuoci"); me.from_pydata([(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)], [], [(0, 1, 2, 3)])
    uv = me.uv_layers.new(); [setattr(uv.data[i], 'uv', c) for i, c in enumerate(((0, 0), (1, 0), (1, 1), (0, 1)))]
    ob = bpy.data.objects.new("_cuoci", me); sc.collection.objects.link(ob)
    w = bpy.data.materials.new("_cuoci_" + m.name); w.use_nodes = True; nt = w.node_tree; L = nt.links
    out = next(n for n in nt.nodes if n.type == 'OUTPUT_MATERIAL')
    tc = nt.nodes.new('ShaderNodeTexCoord'); se = nt.nodes.new('ShaderNodeSeparateXYZ'); L.new(tc.outputs['UV'], se.inputs[0])
    r = 1.0 / (2 * math.pi)                                     # 2pi r = 1 m: si ripete ogni metro
    def trig(op, s_):
        a = nt.nodes.new('ShaderNodeMath'); a.operation = 'MULTIPLY'; L.new(s_, a.inputs[0]); a.inputs[1].default_value = 2 * math.pi
        t = nt.nodes.new('ShaderNodeMath'); t.operation = op; L.new(a.outputs[0], t.inputs[0])
        k = nt.nodes.new('ShaderNodeMath'); k.operation = 'MULTIPLY'; L.new(t.outputs[0], k.inputs[0]); k.inputs[1].default_value = r
        return k.outputs[0]
    cx = nt.nodes.new('ShaderNodeCombineXYZ')
    L.new(trig('COSINE', se.outputs['X']), cx.inputs['X']); L.new(trig('SINE', se.outputs['X']), cx.inputs['Y'])
    L.new(trig('COSINE', se.outputs['Y']), cx.inputs['Z']); w4 = trig('SINE', se.outputs['Y'])
    def rumore(scala):
        n = nt.nodes.new('ShaderNodeTexNoise'); n.noise_dimensions = '4D'
        n.inputs['Scale'].default_value = scala; n.inputs['Detail'].default_value = dettaglio
        L.new(cx.outputs[0], n.inputs['Vector']); L.new(w4, n.inputs['W'])
        return n.outputs['Fac']
    def intervallo_(v, a, b_, c, d):
        n = nt.nodes.new('ShaderNodeMapRange'); n.clamp = True
        for k, x in zip(('From Min', 'From Max', 'To Min', 'To Max'), (a, b_, c, d)):
            n.inputs[k].default_value = x
        L.new(v, n.inputs['Value']); return n.outputs[0]
    tono = nt.nodes.new('ShaderNodeVectorMath'); tono.operation = 'SCALE'; tono.inputs[0].default_value = rgb
    L.new(intervallo_(rumore(scala_m[1]), 0.3, 0.7, 1 - var, 1 + var), tono.inputs['Scale'])
    mx = nt.nodes.new('ShaderNodeMix'); mx.data_type = 'RGBA'
    L.new(intervallo_(rumore(scala_m[0]), *intervallo), mx.inputs['Factor'])
    L.new(tono.outputs[0], mx.inputs['A']); mx.inputs['B'].default_value = (*sporco, 1.0)
    em = nt.nodes.new('ShaderNodeEmission'); L.new(mx.outputs['Result'], em.inputs['Color'])
    L.new(em.outputs[0], out.inputs['Surface']); me.materials.append(w)
    nome = m.name + "_cotto_col"
    img = bpy.data.images.new(nome, LATO_MACCHIE, LATO_MACCHIE, alpha=False)
    ti = nt.nodes.new('ShaderNodeTexImage'); ti.image = img; nt.nodes.active = ti
    with bpy.context.temp_override(scene=sc, view_layer=sc.view_layers[0], active_object=ob, object=ob,
                                   selected_objects=[ob], selected_editable_objects=[ob]):
        ob.select_set(True, view_layer=sc.view_layers[0]); sc.view_layers[0].objects.active = ob
        bpy.ops.object.bake(type='EMIT', use_clear=True, margin=0)
    print("  contrasto", m.name, allarga_contrasto(img, CONTRASTO_COTTO.get(m.name)))
    img = salva(img, nome, 'JPEG')
    bpy.data.objects.remove(ob); bpy.data.meshes.remove(me); bpy.data.materials.remove(w); bpy.data.scenes.remove(sc)
    print("Cotto", m.name, f"(macchie: colore {tuple(round(v, 2) for v in rgb)}, tono +-{var:.2f}, sporco "
          f"{tuple(round(v, 2) for v in sporco)} fino a {intervallo[3]:.2f}):", img.name)
    return img

_MAT_LASTRICATO = {}
def materiale_lastricato(w):
    """Copia del materiale web del selciato per il lastricato di passaggi e cortili: stesse immagini, altro nome
    (citta.js da' lo spostamento di profondita' forte solo ai materiali che iniziano per 'selciato')."""
    if w.name not in _MAT_LASTRICATO:
        c = w.copy(); c.name = w.name.replace('selciato', 'lastricato', 1); _MAT_LASTRICATO[w.name] = c
    return _MAT_LASTRICATO[w.name]

_MAT_WEB = {}
def materiale_web(m):
    if m.name in _MAT_WEB:
        return _MAT_WEB[m.name]
    d = leggi_materiale(m)
    w, nt, b = nuovo_mat_web(m.name + "_web")
    b.inputs['Roughness'].default_value = min(1.0, d['rugo']); b.inputs['Metallic'].default_value = d['metallo']
    lato = LATO_TEX_SUOLO if m.name in SUOLO else LATO_TEX
    contrasto = CONTRASTO_TERRA if m.name.startswith('terra') and m.name != 'terracotta' else 1.0
    if m.name == 'interno_buio' and 'tavole' in bpy.data.materials:
        # fondo delle botteghe e delle rimesse: tavole scure invece del nero pieno (il web aggiunge un filo di luce)
        dt = leggi_materiale(bpy.data.materials['tavole'])
        d = dict(d, diff=dt['diff'], nor=None, tinta=tuple(c * 0.75 for c in dt['tinta'] or (0.8, 0.6, 0.42)),
                 sat=dt['sat'], scala=dt['scala'])
        b.inputs['Roughness'].default_value = 0.9
    if m.name == 'fango' and 'terra_fossato' in bpy.data.materials:
        # fango delle sponde: la stessa immagine della terra del fossato (nessun file in piu'); citta.js la scurisce
        d = dict(leggi_materiale(bpy.data.materials['terra_fossato']), rugo=d['rugo'])
        contrasto = CONTRASTO_TERRA
    if m.name == 'brace' and d['emissione']:
        d['emissione'] = (d['emissione'][0], min(d['emissione'][1], EMISSIONE_BRACE))
    if m.name in CUOCI:   # procedurale senza immagine: colore e rilievo cotti in immagini che si ripetono ogni metro
        col, nor = cuoci_procedurale(m)
        _immagine_su(nt, b, col, (1.0, 1.0))
        _immagine_su(nt, b, nor, (1.0, 1.0), 'Normal').inputs['Strength'].default_value = 1.0
    elif (m.name in MACCHIE and d['diff'] is None) or m.name in TINTE_COTTE:   # tinta unita con macchie e tono: colore cotto, ogni metro
        _immagine_su(nt, b, cuoci_macchie(m), (1.0, 1.0))
    elif m.name == 'paglia' and d['diff'] is not None:
        _immagine_su(nt, b, tetto_leggibile(immagine_web(d['diff'], d['tinta'], d['sat'], lato=lato), 'paglia_corsi',
                                            corsi=CORSI_PAGLIA, luce=1.7), (d['scala'], d['scala']))
    elif m.name == 'ardesia' and d['diff'] is not None:   # lastre grigio-azzurre (la tinta di Cycles non arrivava)
        _immagine_su(nt, b, tetto_leggibile(immagine_web(d['diff'], TINTA_ARDESIA, d['sat'], lato=lato), 'ardesia_chiazze',
                                            contrasto=1.5), (d['scala'], d['scala']))
    elif d['diff'] is not None:
        _immagine_su(nt, b, immagine_web(d['diff'], d['tinta'], d['sat'], lato=lato, contrasto=contrasto, macchie=SPIANA.get(m.name)), (d['scala'], d['scala']))
    elif d['righe'] is not None:
        _immagine_su(nt, b, immagine_righe(*d['righe']), (1.0 / (2 * d['passo_righe']), 1.0))
    else:
        b.inputs['Base Color'].default_value = (*(d['colore'] or (0.5, 0.5, 0.5)), 1.0)
    if (d['diff'] is not None or m.name in MACCHIE) and d['nor'] is not None:   # (la trama del sacco di juta)
        # le normali del suolo restano a 1k: a 2k pesavano 1,7 MB l'una e il dettaglio si vede nel colore
        lato_n = LATO_NOR_MACCHIE if m.name in MACCHIE else min(lato, LATO_TEX)
        nm = _immagine_su(nt, b, immagine_web(d['nor'], dati=True, lato=lato_n), (d['scala'], d['scala']), 'Normal')
        nm.inputs['Strength'].default_value = d['forza_nor']
    if m.name.startswith('festone') and NORMALE_FESTONI in bpy.data.materials:   # la trama della juta (stessa immagine)
        dj = leggi_materiale(bpy.data.materials[NORMALE_FESTONI])
        if dj['nor'] is not None:
            nm = _immagine_su(nt, b, immagine_web(dj['nor'], dati=True, lato=LATO_NOR_MACCHIE), (dj['scala'], dj['scala']), 'Normal')
            nm.inputs['Strength'].default_value = dj['forza_nor']
    if d['emissione']:
        b.inputs['Emission Color'].default_value = (*d['emissione'][0], 1.0)
        b.inputs['Emission Strength'].default_value = d['emissione'][1]
    if d['alfa'] < 0.99:
        b.inputs['Alpha'].default_value = d['alfa']
    w['_info'] = repr((d['scala'], d['tinta'], d['sat']))
    _MAT_WEB[m.name] = (w, d)
    return w, d

# --- finestre dipinte per le case interne -------------------------------
DA_DIPINGERE = {'pietra_blocchi', 'pietra_muro', 'mattoni', 'intonaco_bianco', 'intonaco_giallo', 'intonaco_rosa', 'tavole'}
_FINESTRE = {}
def materiale_finestre(nome_mat, d):
    """Materiale 'facciata con finestre': il muro (texture gia' tinta) ricampionato su una cella 2,6 x 2,8 m
    con una finestra dipinta: cornice, vetro scuro con croce, davanzale, imposte."""
    if nome_mat in _FINESTRE:
        return _FINESTRE[nome_mat]
    W, H = 512, int(round(512 * CELLA[1] / CELLA[0]))
    src = immagine_web(d['diff'], d['tinta'], d['sat'])
    px = np.empty(LATO_TEX * LATO_TEX * 4, np.float32); src.pixels.foreach_get(px); px = px.reshape(LATO_TEX, LATO_TEX, 4)
    tile = 1.0 / max(1e-3, d['scala'])
    xs = ((np.arange(W) / W * CELLA[0] / tile) % 1.0 * LATO_TEX).astype(int)
    zs = ((np.arange(H) / H * CELLA[1] / tile) % 1.0 * LATO_TEX).astype(int)
    c = px[zs][:, xs].copy()
    m2p = lambda x, z: (int(x / CELLA[0] * W), int(z / CELLA[1] * H))
    def rett(x0, z0, x1, z1, col):
        (a, b_), (c_, d_) = m2p(x0, z0), m2p(x1, z1)
        c[max(0, b_):d_, max(0, a):c_, :3] = col
    legno, vetro, chiaro = (0.2, 0.13, 0.08), (0.05, 0.06, 0.07), (0.72, 0.68, 0.6)
    imp = [(0.27, 0.42, 0.3), (0.5, 0.2, 0.15), (0.3, 0.38, 0.5), (0.35, 0.25, 0.16)][int(hashlib.md5(nome_mat.encode()).hexdigest(), 16) % 4]
    xc, w, za, zb = CELLA[0] / 2, 0.75, 0.35, 1.5          # finestra (piano a partire da 0,5 m)
    if nome_mat.startswith('intonaco'):
        rett(xc - w / 2 - 0.13, za, xc + w / 2 + 0.13, zb + 0.13, chiaro)      # cornice di pietra
    rett(xc - w / 2 - 0.05, za - 0.05, xc + w / 2 + 0.05, zb + 0.05, legno)
    rett(xc - w / 2 + 0.04, za + 0.04, xc + w / 2 - 0.04, zb - 0.04, vetro)
    rett(xc - 0.02, za, xc + 0.02, zb, legno); rett(xc - w / 2, za + 0.62 * (zb - za) - 0.02, xc + w / 2, za + 0.62 * (zb - za) + 0.02, legno)
    rett(xc - w / 2 - 0.1, za - 0.1, xc + w / 2 + 0.1, za - 0.01, chiaro)    # davanzale
    for (a, b_) in ((xc - w - 0.04, xc - w / 2 - 0.06), (xc + w / 2 + 0.06, xc + w + 0.04)):   # imposte aperte
        rett(a, za, b_, zb, imp)
        for k in range(1, 4):
            rett(a, za + k * (zb - za) / 4 - 0.01, b_, za + k * (zb - za) / 4 + 0.01, tuple(v * 0.7 for v in imp))
    c[..., :3] = np.where(c[..., :3] > 1.0, 1.0, c[..., :3])
    img = bpy.data.images.new("finestre_" + nome_mat, W, H); img.pixels.foreach_set(c.ravel())
    salva(img, "finestre_" + nome_mat)
    w_, nt, b = nuovo_mat_web(nome_mat + "_finestre")
    b.inputs['Roughness'].default_value = 0.85
    _immagine_su(nt, b, img, (1.0, 1.0))
    _FINESTRE[nome_mat] = w_
    return w_

# ----------------------------------------------------------------------
#  ALBERI -> IMPOSTORI
# ----------------------------------------------------------------------
def _max_filtro(a, r):
    """Massimo su un quadrato di lato 2r+1 (due passate separabili)."""
    o = a.copy()
    for d in range(1, r + 1):
        o[:, d:] = np.maximum(o[:, d:], a[:, :-d]); o[:, :-d] = np.maximum(o[:, :-d], a[:, d:])
    b = o.copy()
    for d in range(1, r + 1):
        o[d:, :] = np.maximum(o[d:, :], b[:-d, :]); o[:-d, :] = np.maximum(o[:-d, :], b[d:, :])
    return o

def _sfoca(a, r):
    """Media su un quadrato di lato 2r+1 (somme cumulative, bordi ripetuti)."""
    for ax in (0, 1):
        pad = [(r + 1, r) if i == ax else (0, 0) for i in range(a.ndim)]
        c = np.cumsum(np.pad(a, pad, mode='edge'), axis=ax)
        n = c.shape[ax]
        a = (np.take(c, range(2 * r + 1, n), axis=ax) - np.take(c, range(0, n - 2 * r - 1), axis=ax)) / (2 * r + 1)
    return a

def infittisci_chioma(path):
    """Impostore di una pianta: le foglie (pixel verdi) senza buchi - chiusura morfologica; i pixel aggiunti
    prendono il colore delle foglie vicine, piu' scuro come l'interno della chioma - e di un verde piu' vivo.
    Tronco e rami (grigi) restano com'erano. Restituisce quanti pixel sono stati riempiti."""
    im = bpy.data.images.load(path); w, h = im.size
    px = np.empty(w * h * 4, np.float32); im.pixels.foreach_get(px); px = px.reshape(h, w, 4)
    rgb, a = px[..., :3], px[..., 3]
    verde = (a > 0.3) & (rgb[..., 1] > rgb[..., 0] * 1.02) & (rgb[..., 1] > rgb[..., 2] * 1.05)
    r = max(4, w // 40)
    # un pixel vuoto si riempie dove le foglie attorno sono fitte (densita' locale) e dentro la chioma (densita'
    # su un raggio grande): niente direzioni privilegiate, la sagoma esterna resta frastagliata
    vf = verde.astype(np.float32)
    nuovi = (_sfoca(vf, r) > 0.3) & (_sfoca(vf, 3 * r) > 0.3) & (a < 0.5)
    # i pixel nuovi copiano foglie vere da posizioni vicine (piu' scure, come l'interno della chioma): resta la
    # grana delle foglie invece di una macchia uniforme
    rgb2 = rgb.copy(); da_fare = nuovi.copy()
    rng = np.random.default_rng(1)
    for _ in range(40):
        if not da_fare.any():
            break
        dy, dx = (rng.integers(-3 * r, 3 * r + 1) for _ in range(2))
        src_v = np.roll(verde, (dy, dx), axis=(0, 1)); src_c = np.roll(rgb, (dy, dx), axis=(0, 1))
        ok = da_fare & src_v
        rgb2[ok] = src_c[ok] * 0.7; da_fare &= ~ok
    nuovi &= ~da_fare
    a2 = a.copy(); a2[nuovi] = 1.0
    foglie = verde | nuovi
    lum = (rgb2 @ np.array([0.2126, 0.7152, 0.0722], np.float32))[..., None]
    vivo = (lum + (rgb2 - lum) * 1.5) * np.array([0.92, 1.06, 0.82], np.float32)
    rgb2[foglie] = np.clip(vivo[foglie], 0.0, 1.0)
    im.pixels.foreach_set(np.concatenate([rgb2, a2[..., None]], axis=2).astype(np.float32).ravel())
    im.save(); bpy.data.images.remove(im)
    return int(nuovi.sum())

def togli_metadati_png(path):
    """Toglie da un PNG i blocchi di testo e la data (tEXt, zTXt, iTXt, tIME): Blender ci scrive il percorso del .blend,
    la data e la durata del render. Le immagini pubblicate non devono contenere percorsi della macchina."""
    import struct
    b = open(path, 'rb').read(); i = 8; out = [b[:8]]
    while i < len(b):
        n, tp = struct.unpack('>I4s', b[i:i + 8])
        if tp not in (b'tEXt', b'zTXt', b'iTXt', b'tIME'):
            out.append(b[i:i + 12 + n])
        i += 12 + n
    open(path, 'wb').write(b''.join(out))

def impostori():
    """Un'immagine per variante (vista di lato, sfondo trasparente, chioma infittita) e la lista delle istanze."""
    istanze = [o for o in bpy.context.scene.objects if o.instance_type == 'COLLECTION' and o.instance_collection and not o.name.startswith('camp_')]
    varianti = sorted({o.instance_collection.name for o in istanze})
    info = {}
    sc = bpy.data.scenes.new("_impostori")
    sc.render.engine = 'BLENDER_EEVEE' if 'BLENDER_EEVEE' in [e.identifier for e in bpy.types.RenderSettings.bl_rna.properties['engine'].enum_items] else 'CYCLES'
    sc.render.film_transparent = True
    sc.render.resolution_x = sc.render.resolution_y = LATO_IMPOST
    sc.render.image_settings.file_format = 'PNG'; sc.render.image_settings.color_mode = 'RGBA'
    for p in sc.render.bl_rna.properties:      # niente metadati del render (percorso del .blend, data, ...)
        if p.identifier.startswith('use_stamp') and not p.is_readonly:
            setattr(sc.render, p.identifier, False)
    sc.view_settings.view_transform = 'Standard'
    w = bpy.data.worlds.new("_impostori"); w.use_nodes = True
    w.node_tree.nodes['Background'].inputs['Color'].default_value = (0.75, 0.82, 0.95, 1)
    w.node_tree.nodes['Background'].inputs['Strength'].default_value = 0.9
    sc.world = w
    sol = bpy.data.objects.new("sole", bpy.data.lights.new("sole", 'SUN')); sol.data.energy = 3.5
    sol.rotation_euler = (math.radians(50), 0, math.radians(30)); sc.collection.objects.link(sol)
    cd = bpy.data.cameras.new("cam"); cd.type = 'ORTHO'
    cam = bpy.data.objects.new("cam", cd); sc.collection.objects.link(cam); sc.camera = cam
    for v in varianti:
        col = bpy.data.collections[v]
        e = bpy.data.objects.new("ist", None); e.instance_type = 'COLLECTION'; e.instance_collection = col
        sc.collection.objects.link(e)
        pts = [o.matrix_world @ Vector(c) for o in col.all_objects if o.type == 'MESH' for c in o.bound_box]
        off = Vector(col.instance_offset)
        x0, x1 = min(p.x for p in pts) - off.x, max(p.x for p in pts) - off.x
        z0, z1 = max(0.0, min(p.z for p in pts)), max(p.z for p in pts)
        lato = max(x1 - x0, z1 - z0) * 1.04
        cd.ortho_scale = lato
        cam.location = ((x0 + x1) / 2, -50.0, z0 + lato / 2); cam.rotation_euler = (math.radians(90), 0, 0)
        sc.render.filepath = os.path.join(PUBBLICO, "impostori", v + ".png")
        bpy.ops.render.render(write_still=True, scene=sc.name)
        print("  impostore", v, "pixel di chioma riempiti:", infittisci_chioma(sc.render.filepath))
        togli_metadati_png(sc.render.filepath)
        info[v] = dict(file="impostori/" + v + ".png", lato=round(lato, 3), base=round(z0, 3),
                       cx=round((x0 + x1) / 2, 3))
        bpy.data.objects.remove(e)
    lista = []
    for o in istanze:
        loc, rot, sca = o.matrix_world.decompose()
        lista.append(dict(v=o.instance_collection.name, p=b2t(loc), r=round(rot.to_euler().z, 3),
                          s=[round(sca.x, 3), round(sca.z, 3)]))
    bpy.data.scenes.remove(sc)
    return info, lista

# ----------------------------------------------------------------------
#  CASE INTERNE SEMPLIFICATE
# ----------------------------------------------------------------------
TOGLI_SEMPRE = ('vetro', 'imposte_verdi', 'imposte_rosse', 'imposte_blu', 'interno_buio')
TOGLI_SE_PICCOLI = ('pietra_cornici', 'legno_travi', 'legno_grezzo', 'legno_corteccia', 'legno_anelli')

def semplifica_interno(ob):
    """Via finestre finte e minuterie, finestre dipinte sui muri (UV in celle di facciata)."""
    me = ob.data; bm = bmesh.new(); bm.from_mesh(me); bm.normal_update()
    nomi = [s.material.name if s.material else '' for s in ob.material_slots]
    via = set(f for f in bm.faces if nomi[f.material_index] in TOGLI_SEMPRE)
    visti = set()
    for f in bm.faces:   # isole piccole (davanzali, architravi, tronchetti)
        if f in visti or nomi[f.material_index] not in TOGLI_SE_PICCOLI:
            continue
        isola, coda = [], [f]; visti.add(f)
        while coda:
            g = coda.pop(); isola.append(g)
            for e in g.edges:
                for h in e.link_faces:
                    if h not in visti:
                        visti.add(h); coda.append(h)
        if sum(g.calc_area() for g in isola) < 1.0:
            via.update(isola)
    n0 = len(bm.faces)
    bmesh.ops.delete(bm, geom=list(via), context='FACES')
    uv = bm.loops.layers.uv.verify()
    nuovi = {}
    for f in bm.faces:
        nm = nomi[f.material_index]
        if nm in DA_DIPINGERE and abs(f.normal.z) < 0.2 and f.calc_area() > 1.0:
            t = Vector((-f.normal.y, f.normal.x, 0.0)).normalized()
            for l in f.loops:
                l[uv].uv = (l.vert.co.dot(t) / CELLA[0], (l.vert.co.z - 0.5) / CELLA[1])
            f.material_index = nuovi.setdefault(nm, len(nomi) + len(nuovi))
    bm.to_mesh(me); bm.free()
    for nm in sorted(nuovi, key=nuovi.get):
        me.materials.append(bpy.data.materials[nm])   # segnaposto: sostituito dopo con *_finestre
        ob['_dipinti'] = ob.get('_dipinti', '') + nm + ';'
    return n0, len(me.polygons), nuovi

# ----------------------------------------------------------------------
#  CORREZIONI DI SINGOLI OGGETTI (solo nella copia esportata: la scena non viene salvata)
# ----------------------------------------------------------------------
def _isole(bm, filtro):
    """Isole di facce collegate che passano il filtro (sulla faccia)."""
    visti, res = set(), []
    for f in bm.faces:
        if f in visti or not filtro(f):
            continue
        isola, coda = [], [f]; visti.add(f)
        while coda:
            g = coda.pop(); isola.append(g)
            for e in g.edges:
                for h in e.link_faces:
                    if h not in visti and filtro(h):
                        visti.add(h); coda.append(h)
        res.append(isola)
    return res

def _centro(facce):
    vs = {v for f in facce for v in f.verts}
    mn = Vector((min(v.co.x for v in vs), min(v.co.y for v in vs), min(v.co.z for v in vs)))
    mx = Vector((max(v.co.x for v in vs), max(v.co.y for v in vs), max(v.co.z for v in vs)))
    return (mn + mx) / 2, mx - mn

def _slot(ob, nome, crea=None):
    """Indice dello slot del materiale 'nome' (creato con crea() se manca)."""
    for i, s in enumerate(ob.material_slots):
        if s.material and s.material.name == nome:
            return i
    m = bpy.data.materials.get(nome) or crea(nome)
    ob.data.materials.append(m)
    return len(ob.material_slots) - 1

def _mat_semplice(nome, colore, rugo, metallo=0.0, emissione=None):
    m = bpy.data.materials.new(nome); m.use_nodes = True
    b = next(n for n in m.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')
    b.inputs['Base Color'].default_value = (*colore, 1); b.inputs['Roughness'].default_value = rugo
    b.inputs['Metallic'].default_value = metallo
    if emissione:
        b.inputs['Emission Color'].default_value = (*emissione[0], 1); b.inputs['Emission Strength'].default_value = emissione[1]
    return m

def _in_mondo(ob):
    bm = bmesh.new(); bm.from_mesh(ob.data); bm.transform(ob.matrix_world); bm.normal_update()
    return bm

def _salva_bm(ob, bm):
    bm.transform(ob.matrix_world.inverted()); bm.to_mesh(ob.data); bm.free()

def cilindro_liscio(bm, a, b, r0, r1, seg, mi):
    """Tronco da a a b (raggi r0, r1): facce lisce, UV cilindriche in metri (giro x lunghezza), tappi piani."""
    asse = (b - a); L = asse.length; asse.normalize()
    u = asse.orthogonal().normalized(); w = asse.cross(u)
    uv = bm.loops.layers.uv.verify()
    anelli = [[bm.verts.new(p + (u * math.cos(2 * math.pi * i / seg) + w * math.sin(2 * math.pi * i / seg)) * r)
               for i in range(seg)] for (p, r) in ((a, r0), (b, r1))]
    rm = (r0 + r1) / 2; nuove = []
    for i in range(seg):
        j = (i + 1) % seg
        f = bm.faces.new((anelli[0][i], anelli[0][j], anelli[1][j], anelli[1][i])); f.material_index = mi; f.smooth = True
        nuove.append(f)
        for l, (k, t) in zip(f.loops, ((i, 0), (i + 1, 0), (i + 1, L), (i, L))):
            l[uv].uv = (2 * math.pi * rm * k / seg, t)
    for anello, verso in ((anelli[0], -1), (anelli[1], 1)):
        f = bm.faces.new(anello if verso > 0 else anello[::-1]); f.material_index = mi; f.smooth = False; nuove.append(f)
        c = sum((v.co for v in anello), Vector()) / seg
        for l in f.loops:
            d = l.vert.co - c; l[uv].uv = (d.dot(u) + 0.5, d.dot(w) + 0.5)
    bmesh.ops.recalc_face_normals(bm, faces=nuove)

def correggi_forno(ob):
    """Cupola liscia (bocca, camera e brace le fa il generatore: Forno_bocca)."""
    bm = _in_mondo(ob)
    nomi = [s.material.name if s.material else '' for s in ob.material_slots]
    mat = lambda f: nomi[f.material_index]
    bocca = [f for f in bm.faces if mat(f) == 'interno_buio']
    for f in bm.faces:   # cupola: le UV sferiche ci sono gia' (_uv_cupola del generatore)
        if mat(f) == 'argilla_forno':
            f.smooth = True
    # bocca: bagliore del fuoco
    ib = _slot(ob, 'bocca_forno', lambda n: _mat_semplice(n, (0.05, 0.02, 0.01), 0.9, emissione=((1.0, 0.36, 0.09), 0.9)))
    for f in bocca:
        f.material_index = ib
    _salva_bm(ob, bm)

def correggi_falegname(ob):
    """Tronchi a 32 lati con UV cilindriche (a 12-14 lati e UV a scatola sembravano a scalini); la sega
    (un pannello di 2 cm piantato nel tronco) diventa una lama sottile appoggiata sul tronco."""
    bm = _in_mondo(ob)
    nomi = [s.material.name if s.material else '' for s in ob.material_slots]
    mat = lambda f: nomi[f.material_index]
    ilg = nomi.index('legno_grezzo')
    tronchi = []
    for isola in _isole(bm, lambda f: mat(f) == 'legno_grezzo'):
        vs = list({v for f in isola for v in f.verts})
        P = np.array([v.co[:] for v in vs]); m = P.mean(axis=0)
        val, vec = np.linalg.eigh(np.cov((P - m).T))
        asse = Vector(vec[:, 2]); t = (P - m) @ vec[:, 2]
        if t.max() - t.min() < 2.0:
            continue
        rad = np.linalg.norm((P - m) - np.outer(t, vec[:, 2]), axis=1)
        r0 = float(rad[t < t.min() + 0.02].mean()); r1 = float(rad[t > t.max() - 0.02].mean())
        a = Vector(m) + asse * float(t.min()); b = Vector(m) + asse * float(t.max())
        bmesh.ops.delete(bm, geom=isola, context='FACES')
        cilindro_liscio(bm, a, b, r0, r1, SEGMENTI_TRONCO, ilg)
        tronchi.append((a, b, r0, r1))
    bm.normal_update()
    print("  falegname: tronchi ricostruiti", len(tronchi))
    # la sega: lama di ferro e impugnatura sopra il tronco sui cavalletti (il piu' alto)
    a, b, r0, r1 = max(tronchi, key=lambda t: t[0].z)
    asse = (b - a).normalized()
    vecchie = []
    for isola in _isole(bm, lambda f: mat(f) in ('ferro', 'legno_travi')):
        c, dim = _centro(isola)
        tc = (c - a).dot(asse); dist = ((c - a) - asse * tc).length
        if 0 < tc < (b - a).length and dist < 0.75 and c.z > a.z + 0.05 and max(dim) < 0.7:
            vecchie += isola
    bmesh.ops.delete(bm, geom=vecchie, context='FACES')
    # lama appoggiata sul tronco, inclinata di 35 gradi verso est (il lato della strada), lungo l'asse
    th = math.radians(35); su = Vector((0, 0, 1))
    lato = su.cross(asse).normalized()
    if lato.x < 0:
        lato = -lato
    n = (su * math.cos(th) + lato * math.sin(th)).normalized(); giu = asse.cross(n).normalized()
    if giu.z > 0:
        giu = -giu
    L = (b - a).length; r = r0 + (r1 - r0) * 0.6
    base = a + asse * (0.6 * L) + n * (r + 0.004)
    il = _slot(ob, 'lama_sega', lambda nm: _mat_semplice(nm, (0.42, 0.43, 0.45), 0.35, metallo=0.85))
    ig = nomi.index('legno_travi')
    def lastra(pts, sp, mi):
        sotto = [bm.verts.new(p) for p in pts]; sopra = [bm.verts.new(p + n * sp) for p in pts]
        k = len(pts)
        fs = [bm.faces.new(sotto[::-1]), bm.faces.new(sopra)] + \
             [bm.faces.new((sotto[i], sotto[(i + 1) % k], sopra[(i + 1) % k], sopra[i])) for i in range(k)]
        for f in fs:
            f.material_index = mi
        bmesh.ops.recalc_face_normals(bm, faces=fs)
    # lama a trapezio: 0,62 m, alta 0,13 verso l'impugnatura e 0,07 in punta, 2 mm
    p0 = base - asse * 0.31
    lastra([p0 - giu * 0.02, p0 + asse * 0.62 - giu * 0.02, p0 + asse * 0.62 + giu * 0.05, p0 + giu * 0.11], 0.002, il)
    # impugnatura chiusa (anello di legno) all'estremita' larga
    h0 = p0 - asse * 0.13
    lastra([h0 - giu * 0.01, h0 + asse * 0.14 - giu * 0.01, h0 + asse * 0.14 + giu * 0.12, h0 + giu * 0.12], 0.028, ig)
    _salva_bm(ob, bm)

def correggi_festoni(oggetti):
    """La prima corda dei festoni (x -14 -> -9) finiva a nord nel Vicolo della Chiesa, nel vuoto: il capo nord
    va sulla facciata accanto (x -14), con un taglio lineare lungo la corda."""
    for ob in oggetti:
        bm = _in_mondo(ob); k = 0
        for v in bm.verts:
            if v.co.x < -6 and abs(v.co.y) < 13.2:
                t = min(1.0, max(0.0, (v.co.y + 12.0) / 24.0))
                v.co.x -= 5.0 * t; k += 1
        # bandierine: UV piane in metri (lungo la corda e in altezza) per la normale del tessuto (NORMALE_FESTONI);
        # il generatore non dava UV ai festoni
        mats = [sl.material.name if sl.material else '' for sl in ob.material_slots]; uvl = bm.loops.layers.uv.verify(); nu = 0
        for f in bm.faces:
            if f.material_index < len(mats) and mats[f.material_index].startswith('festone'):
                d_ = f.verts[1].co - f.verts[0].co; e1 = Vector((d_.x, d_.y, 0.0))
                e1 = e1.normalized() if e1.length > 1e-6 else Vector((1.0, 0.0, 0.0))
                for l in f.loops:
                    l[uvl].uv = (l.vert.co.dot(e1), l.vert.co.z)
                nu += 1
        _salva_bm(ob, bm)
        print("  festoni:", ob.name, k, "vertici spostati,", nu, "bandierine con UV in metri")

def _isole_di(facce):
    """Gruppi di facce collegate fra loro (per i vertici) dentro l'elenco dato."""
    resto = set(facce); per_vert = {}
    for f in facce:
        for v in f.verts:
            per_vert.setdefault(v, []).append(f)
    isole = []
    while resto:
        pila = [resto.pop()]; isola = []
        while pila:
            f = pila.pop(); isola.append(f)
            for v in f.verts:
                for g in per_vert[v]:
                    if g in resto:
                        resto.remove(g); pila.append(g)
        isole.append(isola)
    return isole

def dondolo(y):
    t = min(1.0, max(0.0, (y + 12.0) / 24.0))   # posizione lungo la corda dei festoni (capi a y = -12 e 12)
    return 4.0 * t * (1.0 - t)

def liberta_tele(scelti):
    """Vento (citta.js): per ogni vertice di tela salva 'liberta' (0 sul bordo fissato ad asta, trave o corda, 1 sul
    bordo libero), 'tela' (tipo: ampiezze e ritmo) e 'oscillo' (festoni: quanto la corda scende sotto la retta fra i
    capi, per il dondolio). Si leggono dalla geometria del generatore:
    - stendardi e banderuole (materiale stendardo, facce lisce; lo stemma della porta e' un prisma piatto e resta
      fermo): appesi alla traversa di ferro in alto, liberta' = discesa dalla cima / altezza. Sotto 1,2 m di
      altezza e' una banderuola in cima a un'asta (torretta del palazzo, porte);
    - teli delle bancarelle e tende delle botteghe: la falda sta sulle travi e resta ferma, si muove solo la balza
      che pende (facce verticali), dal bordo cucito alla falda (0) all'orlo (1);
    - festoni: ogni bandierina e' appesa alla corda per il lato in alto; corde e bandierine dondolano insieme
      attorno alla retta fra i due capi (le corde vanno da y = -12 a y = 12, freccia 1,1 m al centro).
      Solo nell'oggetto "Festoni": i materiali festone_* servono anche per cose rigide (stemma della Porta Sud,
      e la vecchia insegna della locanda, una tavola che il vento piegava come una tela);
    - insegne (INSEGNE): oggetto rigido, tutti i vertici di tipo 'insegna'; citta.js le fa dondolare a pendolo
      attorno al braccio (perno e asse in citta.json, vedi insegne_web)."""
    conta = {}; per_oggetto = {}
    for ob in scelti:
        if ob.type != 'MESH':
            continue
        nomi = [s.material.name if s.material else '' for s in ob.material_slots] or ['']
        festoni = ob.name == 'Festoni'
        tipi = [next((t for p, t in (('stendardo', 'stendardo'), ('telo_', 'telo'), ('tenda_bottega', 'tenda'),
                                      ('festone', 'festone')) if nm.startswith(p) and (t != 'festone' or festoni)), None)
                for nm in nomi]
        corda = ob.name.startswith('Festoni_corde')
        insegna = ob.name in INSEGNE
        if not corda and not insegna and not any(tipi):
            continue
        me = ob.data
        lib = np.zeros(len(me.vertices), np.float32); tela = np.zeros_like(lib); osc = np.zeros_like(lib)
        bm = bmesh.new(); bm.from_mesh(me); bm.transform(ob.matrix_world); bm.normal_update()
        bm.verts.ensure_lookup_table()
        if insegna:   # rigida: niente pieghe, solo il pendolo (lo stesso angolo per tutti i vertici)
            tela[:] = TELE['insegna']; lib[:] = 1.0
            tipi = [None] * len(tipi)
            conta['insegna'] = conta.get('insegna', 0) + 1
        if corda:
            for v in bm.verts:
                tela[v.index] = TELE['festone']; osc[v.index] = dondolo(v.co.y)
            conta['corde festoni'] = conta.get('corde festoni', 0) + 1
        facce = [f for f in bm.faces if tipi[min(f.material_index, len(tipi) - 1)]]
        for isola in _isole_di(facce):
            tipo = tipi[isola[0].material_index]
            vs = {v for f in isola for v in f.verts}
            if tipo in ('stendardo', 'festone'):
                if tipo == 'stendardo' and not all(f.smooth for f in isola):
                    continue
                zmax = max(v.co.z for v in vs); h = zmax - min(v.co.z for v in vs)
                if h < 0.05:
                    continue
                if tipo == 'stendardo' and h < 1.2:
                    tipo = 'banderuola'
                for v in vs:
                    lib[v.index] = (zmax - v.co.z) / h
            else:
                balza = [f for f in isola if abs(f.normal.z) < 0.35]
                if not balza:
                    continue
                fermi = {v for f in isola if abs(f.normal.z) >= 0.35 for v in f.verts}
                vb = {v for f in balza for v in f.verts}
                zmax = max(v.co.z for v in vb); h = zmax - min(v.co.z for v in vb)
                for v in vb - fermi:
                    lib[v.index] = (zmax - v.co.z) / max(h, 0.05)
            for v in vs:
                tela[v.index] = TELE[tipo]
                if tipo == 'festone':
                    osc[v.index] = dondolo(v.co.y)
            conta[tipo] = conta.get(tipo, 0) + 1
        bm.free()
        for nome, val in (('liberta', lib), ('tela', tela), ('oscillo', osc)):
            a = me.attributes.get(nome) or me.attributes.new(nome, 'FLOAT', 'POINT')
            a.data.foreach_set('value', val)
        codici, quanti = np.unique(tela[tela > 0], return_counts=True)
        nome_tipo = {v: k for k, v in TELE.items()}
        per_oggetto[ob.name] = {nome_tipo[int(c)]: int(q) for c, q in zip(codici, quanti)}
    print("Tele per il vento (isole):", conta)
    # controllo: quali oggetti si muovono col vento e con quanti vertici per tipo (rigidi presi per tele?)
    for nome, d in sorted(per_oggetto.items()):
        print("  vento:", nome, d)

def insegne_web(scelti):
    """Perno (origine) e asse del braccio (Y locale) di ogni insegna, in coordinate three, per citta.json."""
    out = []
    for ob in scelti:
        if ob.name in INSEGNE:
            M = ob.matrix_world
            out.append(dict(nome=ob.name, perno=[round(v, 4) for v in b2t(M.translation)],
                            asse=[round(v, 5) for v in b2t(M.col[1].xyz.normalized())]))
    print("Insegne:", out)
    return out

def correzioni(scelti):
    per_nome = {o.name: o for o in scelti}
    if 'Forno_dettagli' in per_nome:
        correggi_forno(per_nome['Forno_dettagli'])
    if 'Falegname_dettagli' in per_nome:
        correggi_falegname(per_nome['Falegname_dettagli'])
    correggi_festoni([o for n, o in per_nome.items() if n.startswith('Festoni')])

# ----------------------------------------------------------------------
#  PRINCIPALE
# ----------------------------------------------------------------------
def _seme(*k):
    """Numeri 0-1 che dipendono solo dalla chiave (niente RNG)."""
    h = hashlib.md5(repr(k).encode()).digest(); return [int.from_bytes(h[i:i + 4], 'big') / 2 ** 32 for i in (0, 4, 8)]

def uv_muri(ob):
    """Muri senza ripetizioni riconoscibili. Le facce complanari di uno stesso materiale fanno una parete; ogni edificio
    parte da un punto suo della texture e le pareti si dispiegano una dall'altra attorno agli spigoli: chi gira
    l'angolo (stipite di un arco, cantone di una casa) continua la pietra invece di specchiarla. Scrive anche 'gronda':
    1 sotto il bordo alto della parete (tetto o sporto), scende di 1 ogni GRONDA_MAX metri. La forma non cambia."""
    nomi = [s.material.name if s.material else '' for s in ob.material_slots]
    if not (set(nomi) & (set(MURI) | set(MURI_LEGNO))):
        return 0
    me = ob.data; bm = bmesh.new(); bm.from_mesh(me); bm.normal_update()
    uv = bm.loops.layers.uv.verify(); lg = bm.loops.layers.float.new('gronda'); fatto = bm.faces.layers.int.new('uv_muro')
    muro = [n in MURI or n in MURI_LEGNO for n in nomi]; casa = bool(set(nomi) & {'coppi', 'ardesia', 'paglia', 'coppi_vecchi'})
    molti = ob.name.startswith(('Interno_', 'Mura', 'Accessori', 'Locanda_dettagli'))   # tanti edifici in un oggetto
    di = {}; pareti = []
    for f0 in bm.faces:
        if f0 in di or not muro[f0.material_index]:
            continue
        g = len(pareti); fs = [f0]; di[f0] = g; k = 0; n = f0.normal.copy(); q = n.dot(f0.verts[0].co)
        while k < len(fs):
            for e in fs[k].edges:
                for h in e.link_faces:
                    if h not in di and h.material_index == f0.material_index and h.normal.dot(n) > 0.9998 and abs(n.dot(h.verts[0].co) - q) < 0.004:
                        di[h] = g; fs.append(h)
            k += 1
        pareti.append(dict(f=fs, n=n, q=q, a=sum(f.calc_area() for f in fs), v=abs(n.z) < 0.1, padre=None, lungo=max(e.calc_length() for f in fs for e in f.edges)))
    # confini fra pareti dello stesso materiale
    vicini = {g: [] for g in range(len(pareti))}
    for f, g in di.items():
        for l in f.loops:
            for h in l.edge.link_faces:
                if h is not f and h in di and di[h] != g and h.material_index == f.material_index:
                    vicini[g].append((l, h))
    # edifici: componenti collegate (il seme di ogni componente e' il nome dell'oggetto o, dove sono tanti, il posto)
    comp = {}
    for g0 in range(len(pareti)):
        if g0 in comp:
            continue
        pila = [g0]; comp[g0] = g0; tutti = []
        while pila:
            g = pila.pop(); tutti.append(g)
            for _, h in vicini[g]:
                if di[h] not in comp:
                    comp[di[h]] = g0; pila.append(di[h])
        if molti:
            vs = [v.co for g in tutti for f in pareti[g]['f'] for v in f.verts]
            ch = (ob.name, round((min(v.x for v in vs) + max(v.x for v in vs)) / 2, 1), round((min(v.y for v in vs) + max(v.y for v in vs)) / 2, 1))
        else:
            ch = (ob.name,)
        for g in tutti:
            pareti[g]['seme'] = ch
    messe = {}; coda = []; giro = 0
    def aggiungi(g):
        for l, h in vicini[g]:
            k = di[h]
            if k in messe:
                continue
            P, Q = pareti[g], pareti[k]; d = (l.link_loop_next.vert.co - l.vert.co); lun = d.length
            if lun < 1e-5:
                continue
            if Q['v'] and not (P['v'] and abs(d.z) / lun > 0.98):
                continue   # una parete verticale si aggancia solo lungo uno spigolo verticale
            if not Q['v'] and Q['lungo'] > VOLTA and lun < 0.5 * Q['lungo'] and abs(P['n'].dot(Q['n'])) < 0.2:
                continue   # volte profonde (portico): si srotolano dallo stipite, non a ventaglio dalla facciata
            heapq.heappush(coda, (0 if Q['v'] else 1, 0 if P['v'] else 1, -round(P['a'], 3), -round(lun, 4), k, l.index, l, h, g))
    def posa(k, funz, padre):
        for f in pareti[k]['f']:
            f[fatto] = 1
            for l in f.loops:
                l[uv].uv = funz(l.vert.co)
        messe[k] = padre; pareti[k]['padre'] = padre; aggiungi(k)
    bm.loops.layers.uv.verify(); i = 0
    for f in bm.faces:
        for l in f.loops:
            l.index = i; i += 1
    ordine = sorted((g for g in range(len(pareti)) if pareti[g]['v']), key=lambda g: (-round(pareti[g]['a'], 2), g))
    ordine += sorted((g for g in range(len(pareti)) if not pareti[g]['v']), key=lambda g: (-round(pareti[g]['a'], 2), g))
    def svuota(solo_verticali):
        resto = []
        while coda:
            x = heapq.heappop(coda); k, l, h, g = x[4], x[6], x[7], x[8]
            if k in messe:
                continue
            if solo_verticali and x[0] == 1:
                resto.append(x); continue
            a, b = l.vert.co, l.link_loop_next.vert.co; ua, ub = l[uv].uv.copy(), l.link_loop_next[uv].uv.copy()
            e = (b - a).normalized(); d = (ub - ua)
            if d.length < 1e-6:
                continue
            d.normalize(); fuori = Vector((d.y, -d.x)); m = -pareti[k]['n'].cross(e)
            a = a.copy(); pareti[k]['fuori'] = fuori; pareti[k]['bordo'] = (b - a).length
            posa(k, lambda p: ua + d * (p - a).dot(e) + fuori * (p - a).dot(m), g)
        for x in resto:
            heapq.heappush(coda, x)
    for verticali in (True, False):
        for g in ordine:
            if g in messe or pareti[g]['v'] != verticali:
                continue
            if not verticali:
                svuota(False)
                if g in messe:
                    continue
            P = pareti[g]; n = P['n']; nm = nomi[P['f'][0].material_index]
            s = _seme(P['seme'], nm); w = _seme(P['seme'], nm, round(n.x, 1) + 0.0, round(n.y, 1) + 0.0, round(n.z, 1) + 0.0, round(P['q'], 1) + 0.0)
            if nm in MURI_LEGNO and P['a'] < MURI_LEGNO[nm]:   # porte, casse: come prima
                messe[g] = None; continue
            if P['v']:
                t = Vector((-n.y, n.x, 0.0)).normalized(); su = Vector((0, 0, 1))
            else:
                t = Vector((1, 0, 0)) if abs(n.z) > 0.95 else Vector((-n.y, n.x, 0.0)).normalized(); su = n.cross(t)
            posa(g, lambda p: Vector((p.dot(t) + 12.0 * w[0], p.dot(su) + 6.0 * s[1])), None)
            svuota(True)
    svuota(False)
    # intradosso degli archi: dal filo della facciata i conci entrano a ventaglio. Verso il fondo i sassi si stringono senza
    # deformarsi (profondita' r(1 - e^(-s/r)): mappa conforme); all'imposta combaciano con lo stipite sul filo del muro
    gruppi = {}
    for k, P in enumerate(pareti):
        g = P['padre']
        if g is None or not pareti[g]['v'] or abs(P['n'].dot(pareti[g]['n'])) > 0.2:
            continue
        for f in P['f']:
            for l in f.loops:
                gruppi.setdefault((g, l.vert), []).append((k, l))
    for (g, v), ls in gruppi.items():
        F = pareti[g]; prof = abs(v.co.dot(F['n']) - F['q']); curvi = {k for k, _ in ls if not pareti[k]['v']}
        if prof < 1e-3 or not curvi:
            continue
        stip = [l for k, l in ls if pareti[k]['v'] and any(pareti[k]['n'].dot(pareti[c]['n']) > 0.75 for c in curvi)]
        cs = sorted(curvi)
        if len(cs) == 2 and pareti[cs[0]]['n'].dot(pareti[cs[1]]['n']) > 0.75:
            A, B = pareti[cs[0]], pareti[cs[1]]; r = (A['bordo'] + B['bordo']) / 2 / max(1e-3, A['n'].angle(B['n']))
        elif len(cs) == 1 and stip:   # all'imposta: la direzione e' quella dello stipite
            A = pareti[cs[0]]; r = A['bordo'] / 2 / max(1e-3, A['n'].angle(pareti[di[stip[0].face]]['n']))
        else:
            continue   # spigolo vero (architrave, davanzale) o faccia sola
        r = max(0.05, r); piede = Vector((0, 0)); fuori = Vector((0, 0)); m = 0
        for k, l in ls:
            if k in curvi:
                piede += l[uv].uv - pareti[k]['fuori'] * prof; fuori += pareti[k]['fuori']; m += 1
        if stip:
            fuori = pareti[di[stip[0].face]]['fuori'].copy()
        nuovo = piede / m + fuori.normalized() * r * (1 - math.exp(-prof / r))
        for k, l in ls:
            if k in curvi:
                l[uv].uv = nuovo
    # normali sfumate delle volte: all'imposta quella dello stipite (la curva parte tangente alla parete), fra un concio
    # e l'altro la media. Attributo 'nvolta' (nel mondo), diventa normale vera prima dell'esportazione (normali_volte)
    nv = bm.loops.layers.float_vector.new('nvolta'); R = ob.matrix_world.to_3x3()
    for f in di:
        if pareti[di[f]]['v'] and abs(f.normal.z) < 0.01:
            continue
        for l in f.loops:
            d = l.link_loop_next.vert.co - l.vert.co
            if d.length < 1e-5 or abs(d.z) > 0.1 * d.length:
                continue
            for h in l.edge.link_faces:
                if h is f or h not in di or h.material_index != f.material_index or not 0.77 < h.normal.dot(f.normal) < 0.9998:
                    continue
                m = (R @ (h.normal if abs(h.normal.z) < 0.01 else h.normal + f.normal)).normalized()
                l[nv] = m; l.link_loop_next[nv] = m
        if any(l[nv].length > 0.5 for l in f.loops):
            for l in f.loops:
                if l[nv].length < 0.5:
                    l[nv] = (R @ f.normal).normalized()
    # distanza dal bordo alto della parete: solo gli edifici col tetto (non merli e muretti)
    if casa:
        piani = {}
        for P in pareti:
            if P['v'] and P['a'] > 1.0:
                n = P['n']; piani.setdefault((round(n.x, 2) + 0.0, round(n.y, 2) + 0.0, round(P['q'] / 0.06)), []).append(P)
        for Ps in piani.values():
            n = Ps[0]['n']; t = Vector((-n.y, n.x, 0.0)); lati = {e for P in Ps for f in P['f'] for e in f.edges}
            A = np.array([(e.verts[0].co.dot(t), e.verts[0].co.z, e.verts[1].co.dot(t), e.verts[1].co.z) for e in lati])
            sc = A[:, 0] > A[:, 2]; A[sc] = A[sc][:, [2, 3, 0, 1]]; memo = {}
            for P in Ps:
                for f in P['f']:
                    for l in f.loops:
                        v = l.vert
                        if v not in memo:
                            u = v.co.dot(t); B = A[(A[:, 0] <= u + 1e-3) & (A[:, 2] >= u - 1e-3)]; dl = B[:, 2] - B[:, 0]
                            r = np.clip((u - B[:, 0]) / np.maximum(dl, 1e-6), 0, 1)
                            z = np.where(dl < 2e-3, np.maximum(B[:, 1], B[:, 3]), B[:, 1] + (B[:, 3] - B[:, 1]) * r)
                            memo[v] = max(0.0, 1.0 - max(0.0, float(z.max()) - v.co.z) / GRONDA_MAX)
                        l[lg] = memo[v]
    bm.to_mesh(me); bm.free()
    return len(pareti)

def _nvolta(me):
    a = me.attributes.get('nvolta')
    if a is None:
        return None
    v = np.empty(len(me.loops) * 3, np.float32); a.data.foreach_get('vector', v); v = v.reshape(-1, 3)
    L = np.linalg.norm(v, axis=1); s = L > 0.5; v[s] /= L[s][:, None]; v[~s] = 0
    return v if s.any() else None

def normali_volte(ob):
    """Normali sfumate delle volte (attributo 'nvolta' di uv_muri); le altre restano com'erano (vettore nullo)."""
    v = _nvolta(ob.data)
    if v is not None:
        ob.data.normals_split_custom_set(v.tolist())

def uv_pendii(ob):
    """Superfici inclinate (scarpa delle mura, fossato, gradini...): UV proiettate sul piano della faccia, in metri,
    invece della proiezione a scatola che le stira. I tetti hanno gia' le UV lungo la falda."""
    me = ob.data; bm = bmesh.new(); bm.from_mesh(me); bm.normal_update()
    uv = bm.loops.layers.uv.verify(); suo = bm.faces.layers.int.get('uv_muro')
    nomi = [s.material.name if s.material else '' for s in ob.material_slots]
    n = 0
    for f in bm.faces:
        if suo is not None and f[suo]:   # gia' dispiegate (uv_muri)
            continue
        nz = f.normal.z
        nm = nomi[f.material_index]
        # solo le facce grandi: su cupole, tronchi e teli a righe la proiezione faccia per faccia spezzava la texture
        if 0.15 < abs(nz) < 0.95 and nm not in TETTI_WEB and nm not in LEGNI_WEB and not nm.startswith(A_RIGHE) and f.calc_area() > AREA_PENDIO:
            t = Vector((-f.normal.y, f.normal.x, 0.0)).normalized(); b = f.normal.cross(t)
            for l in f.loops:
                l[uv].uv = (l.vert.co.dot(t), l.vert.co.dot(b))
            n += 1
    bm.to_mesh(me); bm.free()
    return n

def _estrai(me_src, maschera, nome):
    me = me_src.copy(); me.name = nome
    bm = bmesh.new(); bm.from_mesh(me); bm.faces.ensure_lookup_table()
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if not maschera[f.index]], context='FACES')
    bm.to_mesh(me); bm.free()
    return me

def _chiavi(me, lato):
    c = np.empty(len(me.polygons) * 3, np.float32); me.polygons.foreach_get('center', c); c = c.reshape(-1, 3)
    return np.floor(c[:, 0] / lato).astype(np.int64), np.floor(c[:, 1] / lato).astype(np.int64)

def dividi_in_riquadri(ob, lato, sc):
    """Un oggetto per riquadro di 'lato' m (per centro faccia) + uno per la campagna: ogni mesh resta piccola,
    quindi la quantizzazione delle posizioni e' precisa al millimetro e three puo' scartare cio' che non vede."""
    me = ob.data
    nomi = [s.material.name if s.material else '' for s in ob.material_slots]
    mi = np.empty(len(me.polygons), np.int64); me.polygons.foreach_get('material_index', mi)
    prato = np.array(['prato' in n for n in nomi], bool)[mi]
    kx, ky = _chiavi(me, lato)
    pezzi = []
    co = np.empty(len(me.vertices) * 3); me.vertices.foreach_get('co', co); co = co.reshape(-1, 3)
    ls = np.empty(len(me.polygons), np.int64); me.polygons.foreach_get('loop_start', ls)
    lv = np.empty(len(me.loops), np.int64); me.loops.foreach_get('vertex_index', lv)
    vicina = prato & (np.maximum.reduceat(np.hypot(co[lv, 0], co[lv, 1]), ls) <= CAMPAGNA_VICINA) if len(ls) else prato
    if (prato & ~vicina).any():
        pezzi.append(_estrai(me, prato & ~vicina, ob.name + "_campagna"))
    for r in np.unique(ky[vicina]):   # prato vicino: riquadri col nome 'campagna' (citta.js: quadrante 'c')
        for c in np.unique(kx[vicina & (ky == r)]):
            pezzi.append(_estrai(me, vicina & (ky == r) & (kx == c), "%s_campagna_%d_%d" % (ob.name, c, r)))
    for r in np.unique(ky[~prato]):
        riga = _estrai(me, (~prato) & (ky == r), ob.name + "_riga")
        kxr, _ = _chiavi(riga, lato)
        for c in np.unique(kxr):
            pezzi.append(_estrai(riga, kxr == c, "%s_%d_%d" % (ob.name, c, r)))
        bpy.data.meshes.remove(riga)
    oggetti = []
    for m in pezzi:
        if len(m.polygons) == 0:
            bpy.data.meshes.remove(m); continue
        o = bpy.data.objects.new(m.name, m); sc.collection.objects.link(o); oggetti.append(o)
    return oggetti

def _convesso(f):
    """Quadrilatero convesso: i prodotti vettoriali dei lati consecutivi vanno tutti nel verso della normale."""
    vs = [v.co for v in f.verts]; n = f.normal
    return all((vs[(i + 1) % 4] - vs[i]).cross(vs[(i + 2) % 4] - vs[(i + 1) % 4]).dot(n) > 1e-9 for i in range(4))

def suddividi(ob, lato):
    me = ob.data; bm = bmesh.new(); bm.from_mesh(me); bm.normal_update()
    nomi = [s.material.name if s.material else '' for s in ob.material_slots]
    # prima i triangoli per i poligoni e i quadrilateri concavi: i muri forati dal booleano sono concavi (a U attorno
    # alle finestre) e la suddivisione li riempiva con facce che attraversavano i fori (finestre ridotte a fessure)
    bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 4 or (len(f.verts) == 4 and not _convesso(f))],
                          quad_method='BEAUTY', ngon_method='EAR_CLIP')
    for _ in range(5):
        lunghi = [e for e in bm.edges if e.calc_length() > lato and
                  not any(nomi[f.material_index].startswith('prato') for f in e.link_faces)]
        if not lunghi:
            break
        bmesh.ops.subdivide_edges(bm, edges=lunghi, cuts=1, use_grid_fill=True)
    bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 4])
    bm.to_mesh(me); bm.free()

def _taglia(facce, co, no):
    """Taglia le facce convesse lungo un piano (come bisect_plane, che pero' a ogni chiamata ripassa tutta la mesh).
    Restituisce le facce nuove."""
    nuove = []; d = lambda v: (v.co - co).dot(no)
    for f in facce:
        for e in list(f.edges):
            a, b = e.verts; da, db = d(a), d(b)
            if min(da, db) < -1e-4 and max(da, db) > 1e-4:
                bmesh.utils.edge_split(e, a, da / (da - db))
        sopra = [v for v in f.verts if abs(d(v)) <= 1e-4]
        if len(sopra) == 2 and min(map(d, f.verts)) < -1e-4 and max(map(d, f.verts)) > 1e-4 \
                and not any(set(e.verts) == set(sopra) for e in f.edges):
            g, _ = bmesh.utils.face_split(f, sopra[0], sopra[1])
            nuove.append(g)
    return nuove

def colature_davanzali(ob):
    """Attributo 'davanzale' (per angolo di faccia) sugli intonaci: 1 subito sotto una finestra, 0 a COLATURE['alto'] m
    piu' in basso e ai lati. Il muro e' fatto di facce grandi: qui, nella copia esportata, si taglia lungo i bordi della
    colatura (la forma del muro non cambia). Le finestre sono i vetri verticali, il muro e' l'intonaco parallelo."""
    t0 = time.time(); me = ob.data; bm = bmesh.new(); bm.from_mesh(me); bm.normal_update()
    nomi = [s.material.name if s.material else '' for s in ob.material_slots]
    lay = bm.loops.layers.float.new('davanzale')
    muri = {}   # piano del muro (verso, distanza a passi di 5 cm) -> facce
    chiave = lambda n, d: (round(n.x, 1) + 0.0, round(n.y, 1) + 0.0, round(d / 0.05))
    vetri = [f for f in bm.faces if nomi[f.material_index].startswith('vetro') and abs(f.normal.z) < 0.1]
    for f in bm.faces:
        if nomi[f.material_index].startswith('intonaco') and abs(f.normal.z) < 0.1:
            muri.setdefault(chiave(f.normal, f.normal.dot(f.verts[0].co)), set()).add(f)
    n_f = 0
    for isola in _isole_di(vetri):
        f0 = max(isola, key=lambda f: f.calc_area()); vs = [v.co.copy() for f in isola for v in f.verts]
        z1 = min(v.z for v in vs); alto = max(v.z for v in vs) - z1
        if alto < 0.4 or z1 < 0.6:
            continue
        toccata = False
        for n in (f0.normal.copy(), -f0.normal):   # il vetro ha due facce: il muro puo' stare da una parte o dall'altra
            lu = Vector((-n.y, n.x, 0.0)).normalized(); us = [v.dot(lu) for v in vs]
            u0, u1 = min(us) - COLATURE['sbordo'], max(us) + COLATURE['sbordo']; z0 = z1 - COLATURE['alto']; sf = COLATURE['sfuma']
            if not 0.4 < u1 - u0 < 3.0:
                continue
            dv = n.dot(f0.calc_center_median())
            for k in range(round((dv - 0.03) / 0.05), round((dv + COLATURE['muro']) / 0.05) + 1):
                gruppi = {q for ax in (-0.1, 0.0, 0.1) for ay in (-0.1, 0.0, 0.1)
                          for q in [(round(round(n.x, 1) + ax, 1) + 0.0, round(round(n.y, 1) + ay, 1) + 0.0, k)] if q in muri}
                for q in gruppi:
                    def dentro(f):
                        if f.normal.dot(n) < 0.99:
                            return False
                        a = [v.co.dot(lu) for v in f.verts]; b = [v.co.z for v in f.verts]
                        return min(a) < u1 - 1e-4 and max(a) > u0 + 1e-4 and min(b) < z1 - 1e-4 and max(b) > z0 + 1e-4
                    for co, no in ((lu * u0, lu), (lu * u1, lu), (lu * (u0 + sf), lu), (lu * (u1 - sf), lu),
                                   (Vector((0, 0, z0)), Vector((0, 0, 1))), (Vector((0, 0, z1)), Vector((0, 0, 1)))):
                        sel = [f for f in muri[q] if dentro(f)]
                        if not sel:
                            break
                        muri[q].update(_taglia(sel, co, no))
                    for f in [f for f in muri[q] if dentro(f)]:
                        toccata = True
                        for l in f.loops:
                            u, z = l.vert.co.dot(lu), l.vert.co.z
                            lato = min(1.0, max(0.0, min(u - u0, u1 - u) / sf))
                            l[lay] = max(l[lay], lato * min(1.0, max(0.0, (z - z0) / (z1 - z0))))
        n_f += toccata
    bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 4])
    prima = len(me.polygons); bm.to_mesh(me); bm.free()
    print("  colature:", ob.name, n_f, "finestre su intonaco, facce", prima, "->", len(me.polygons), round(time.time() - t0, 1), "s")

def _var_materiale(nome):
    """Ampiezza della variazione per isola di variazione() nel materiale di Blender (0 se non c'e')."""
    m = bpy.data.materials.get(nome)
    if not m or not m.use_nodes:
        return 0.0
    hs = next((n for n in m.node_tree.nodes if n.type == 'HUE_SAT' and n.inputs['Value'].is_linked), None)
    if hs is None:
        return 0.0
    mr = hs.inputs['Value'].links[0].from_node
    try:
        return float(mr.inputs['To Max'].default_value) - 1.0
    except (KeyError, TypeError):
        return 0.0

def _indici_mat(me):
    mi = np.empty(len(me.polygons), np.int64); me.polygons.foreach_get('material_index', mi)
    return np.minimum(mi, max(0, len(me.materials) - 1))

def tono_per_pezzo(me, dati, mi, inizio, quanti, vi, co, nomi):
    """Tono variabile per pezzo (isola di facce collegate) sui materiali TONO_PEZZI, come 'Random Per Island' in
    Blender: valore 1 +- var, tinta +- var * 0,2 di giro, dallo stesso numero. Il numero viene dal centro dell'isola
    (stesso pezzo, stesso tono a ogni esportazione). Va nei canali G (tinta + 0,5) e A (valore / 2) dell'AO, liberi
    dove il canale B non porta una tela (citta.js li legge solo li')."""
    base = [n.split('.')[0].removesuffix('_web') for n in nomi]
    scelti = {i: _var_materiale(b) for i, b in enumerate(base) if b.startswith(TONO_PEZZI)}
    scelti = {i: v for i, v in scelti.items() if v > 0}
    if not scelti:
        return 0
    facce = np.nonzero(np.isin(np.minimum(mi, len(nomi) - 1), list(scelti)))[0]
    if not len(facce):
        return 0
    # isole: unione dei vertici delle facce scelte
    padre = {}
    def radice(a):
        while padre.get(a, a) != a:
            padre[a] = padre.get(padre[a], padre[a]); a = padre[a]
        return a
    for f in facce:
        vs = vi[inizio[f]:inizio[f] + quanti[f]]; r0 = radice(int(vs[0]))
        for v in vs[1:]:
            r = radice(int(v))
            if r != r0:
                padre[r] = r0
    P = co.reshape(-1, 3); isola = {}; suo = None
    if me.attributes.get('tono_pezzo'):
        suo = np.empty(len(me.polygons), np.float32); me.attributes['tono_pezzo'].data.foreach_get('value', suo)
    for f in facce:
        isola.setdefault(radice(int(vi[inizio[f]])), []).append(f)
    n = 0
    for facce_i in isola.values():
        vs = np.unique(np.concatenate([vi[inizio[f]:inizio[f] + quanti[f]] for f in facce_i]))
        c = P[vs].mean(0)
        r = (math.sin(float(c @ np.array([12.9898, 78.233, 37.719]))) * 43758.5453) % 1.0
        if suo is not None and suo[facce_i[0]] > 0:   # tono gia' deciso dal generatore (merce: uguale da vicino e da lontano)
            r = float(suo[facce_i[0]])
        for f in facce_i:
            k_ = int(min(mi[f], len(nomi) - 1)); var = scelti[k_]
            tinta = 0.0 if base[k_].startswith(TONO_SENZA_TINTA) else (-0.2 * var + 0.4 * var * r)
            for l in range(inizio[f], inizio[f] + quanti[f]):
                if dati[4 * l + 2] > 0.03:   # tela col vento: canali occupati
                    continue
                dati[4 * l + 1] = 0.5 + tinta
                dati[4 * l + 3] = (1.0 - var + 2.0 * var * r) / 2.0
        n += 1
    print("  tono per pezzo:", n, "isole")
    return n

def main():
    t0 = time.time(); sc = bpy.context.scene
    dg = bpy.context.evaluated_depsgraph_get()
    info_imp, alberi = impostori()
    print("Impostori:", len(info_imp), "varianti,", len(alberi), "alberi", round(time.time() - t0, 1), "s")
    camere = {}
    for o in sc.objects:
        if o.type == 'CAMERA':
            fwd = o.matrix_world.to_quaternion() @ Vector((0, 0, -1))
            vfov = 2 * math.atan((o.data.sensor_width * 9 / 16 / 2) / o.data.lens)
            camere[o.name] = dict(p=b2t(o.matrix_world.translation), m=b2t(o.matrix_world.translation + fwd * 10),
                                  fov=round(math.degrees(vfov), 3), shift=o.data.shift_y)
    # oggetti da esportare
    scelti = []
    for ob in list(sc.objects):
        if ob.type not in ('MESH', 'CURVE') or not ob.visible_get() or ob.name.startswith(('Foschia', 'Vegetazione', 'Campagna')):   # campagna: esporta_campagna.py
            continue
        for mo in [mo for mo in ob.modifiers if mo.type == 'BEVEL']:
            ob.modifiers.remove(mo)
        if ob.type == 'CURVE':
            me = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
            nuovo = bpy.data.objects.new(ob.name + "_mesh", me); sc.collection.objects.link(nuovo)
            nuovo.matrix_world = ob.matrix_world; ob.hide_render = True; ob = nuovo
        if ob.data.users > 1:
            ob.data = ob.data.copy()
        scelti.append(ob)
    # merce del mercato in due versioni (Merce_NN_pezzi e Merce_NN_lontano): il sito sceglie banco per banco (citta.js)
    bot = bpy.data.objects.get('Botteghe_merce'); c = list(bot.get('centri_botteghe', [])) if bot else []   # centro di ogni bottega di Via Maestra: la merce si disegna solo da vicino
    botteghe = [b2t(Vector((x, y, 0))) for x, y in zip(c[::2], c[1::2])]
    orti = []   # centro (x, z) di ogni pianta degli orti: il sito sceglie la versione da vicino o da lontano (citta.js)
    for o in scelti:
        c = list(o.get('centri', [])); orti += [[round(p[0], 2), round(p[2], 2)] for p in (b2t(Vector((x, y, 0))) for x, y in zip(c[::2], c[1::2]))]
    banchi = [b2t(o.matrix_world @ (sum((Vector(c) for c in o.bound_box), Vector()) / 8)) for o in scelti if o.name.startswith('Merce_') and o.name.endswith('_pezzi')]
    correzioni(scelti)
    t1 = time.time(); print('Muri dispiegati:', sum(uv_muri(o) for o in scelti), 'pareti', round(time.time() - t1, 1), 's')
    liberta_tele(scelti)
    insegne = insegne_web(scelti)
    tri0 = 0; tri1 = 0
    for ob in scelti:
        if SEMPLIFICA_INTERNI and ob.name.startswith('Interno_'):
            a, b, _ = semplifica_interno(ob); tri0 += a; tri1 += b
    print("Case interne: facce", tri0, "->", tri1, round(time.time() - t0, 1), "s")
    for ob in scelti:
        dip = set(ob.get('_dipinti', '').split(';')) - {''}
        originali = [t.material.name if t.material else '' for t in ob.material_slots]
        for i, s in enumerate(ob.material_slots):
            if not s.material:
                continue
            nm = originali[i]
            primo = originali.index(nm)
            w, d = materiale_web(s.material)
            if nm == 'selciato' and not ob.name.startswith(LASTRICATO_SPOSTATO):
                w = materiale_lastricato(w)
            if nm in dip and i != primo and d['diff'] is not None:   # lo slot aggiunto per i muri dipinti
                s.material = materiale_finestre(nm, d)
            else:
                s.material = w
    print("Materiali web:", len(_MAT_WEB), "+", len(_FINESTRE), "dipinti; immagini:", len(_IMMAGINI), round(time.time() - t0, 1), "s")
    # un solo oggetto, poi uno per zona
    for o in sc.objects:
        o.select_set(False)
    with bpy.context.temp_override(active_object=scelti[0], object=scelti[0], selected_objects=scelti,
                                   selected_editable_objects=scelti):
        bpy.ops.object.join()
    tutto = scelti[0]; tutto.name = "Citta"
    zone = {}
    for z in ZONE:
        me = tutto.data.copy(); ob = bpy.data.objects.new("Zona_" + z, me); sc.collection.objects.link(ob)
        ob.matrix_world = tutto.matrix_world
        bm = bmesh.new(); bm.from_mesh(me)
        nomi = [s.material.name if s.material else '' for s in ob.material_slots]
        via = [f for f in bm.faces if (('prato' in nomi[f.material_index]) and z != 'centro') or
               (not 'prato' in nomi[f.material_index] and zona_di(*(tutto.matrix_world @ f.calc_center_median()).xy) != z)]
        bmesh.ops.delete(bm, geom=via, context='FACES'); bm.to_mesh(me); bm.free()
        suddividi(ob, LATO_MAX_AO)
        colature_davanzali(ob)
        uv_pendii(ob)
        zone[z] = ob
    bpy.data.objects.remove(tutto)
    print("Zone:", {z: len(o.data.polygons) for z, o in zone.items()}, round(time.time() - t0, 1), "s")
    # occlusione ambientale cotta nei colori dei vertici (solo le zone e gli alberi fanno ombra)
    for o in sc.objects:
        if o.type in ('MESH', 'CURVE') and not o.name.startswith('Zona_'):
            o.hide_render = True
    sc.render.engine = 'CYCLES'; sc.cycles.samples = CAMPIONI_AO
    try:
        sc.cycles.device = 'GPU'
    except Exception:
        pass
    sc.world.light_settings.distance = DISTANZA_AO
    # terreno: facce girate verso l'alto (alcuni nastri erano rivolti in basso: in Cycles non si vede);
    # durante la cottura gli strati di suolo scendono tutti di 6 cm, cosi' la base dei muri (z = 0) non
    # resta sotto il selciato (z = 0,02) e l'ordine fra gli strati non cambia.
    # I fondi dei solidi di terreno appoggiati a terra (prati e aiuole rialzati, lastre: gruppi di facce rivolte in
    # basso sotto FONDO_QUOTA, con un materiale FONDO_MAT, senza bordi liberi e circondati solo da pareti) non si
    # vedono: si tolgono. Girati verso l'alto diventavano superfici di terreno a quota 0 sotto il prato e le aiuole
    # (sul web sovrapposizioni e toppe).
    giu = {}; fondi = {}; girate = {}
    for z, ob in zone.items():
        me = ob.data; bm = bmesh.new(); bm.from_mesh(me); bm.normal_update()
        mats = [m.name.split('.')[0] if m else '' for m in me.materials]
        di_terreno = lambda f: f.material_index < len(mats) and mats[f.material_index].removesuffix('_web') in FONDO_MAT
        basse = {f for f in bm.faces if f.normal.z < -0.9 and f.calc_center_median().z < 0.15}
        via = []; visti = set()
        for f0 in basse:
            if f0 in visti:
                continue
            gruppo = [f0]; visti.add(f0); chiuso = True; k = 0
            while k < len(gruppo):   # facce rivolte in basso collegate per i lati
                f = gruppo[k]; k += 1
                for e in f.edges:
                    if len(e.link_faces) != 2:
                        chiuso = False; continue
                    for g in e.link_faces:
                        if g is f:
                            continue
                        if g in basse:
                            if g not in visti:
                                visti.add(g); gruppo.append(g)
                        elif abs(g.normal.z) > 0.5:   # accanto c'e' una superficie, non una parete
                            chiuso = False
            if chiuso and max(v.co.z for f in gruppo for v in f.verts) < FONDO_QUOTA and all(di_terreno(f) for f in gruppo):
                via += gruppo
                for f in gruppo:
                    fondi[mats[f.material_index]] = fondi.get(mats[f.material_index], 0) + 1
            else:
                for f in gruppo:
                    f.normal_flip(); n_ = mats[f.material_index] if f.material_index < len(mats) else '?'
                    girate[n_] = girate.get(n_, 0) + 1
        if via:
            bmesh.ops.delete(bm, geom=via, context='FACES_ONLY')
        bm.normal_update()
        idx = {v.index for f in bm.faces if f.normal.z > 0.9 and f.calc_center_median().z < 0.06 for v in f.verts}
        bm.to_mesh(me); bm.free()
        giu[z] = sorted(idx)
        for i in giu[z]:
            me.vertices[i].co.z -= 0.06
    # la versione lontana della merce sta nello stesso posto di quella vicina: durante la cottura scende sottoterra (la
    # scurirebbe), poi prende l'occlusione dal vertice piu' vicino della versione da vicino
    lontani = {}
    for z, ob in zone.items():
        me = ob.data; nomi = [m.name if m else '' for m in me.materials]
        idx = {t: sorted({v for p in me.polygons if nomi[p.material_index].startswith(n_) and ('lontano' in nomi[p.material_index]) == ('lontano' in t) for v in p.vertices})
               for t, n_ in (('merci_vicino', ('merci_vicino', 'merci_orto')), ('merci_lontano', ('merci_lontano', 'merci_orto_lontano')))}
        lontani[z] = idx
        for i in idx['merci_lontano']:
            me.vertices[i].co.z -= 60.0
    print("Fondi a terra tolti (facce per materiale):", dict(sorted(fondi.items())))
    print("Facce basse rivolte in basso girate in su (per materiale):", dict(sorted(girate.items(), key=lambda t: -t[1])))
    for z, ob in zone.items():
        t1 = time.time()
        attr = ob.data.color_attributes.new("AO", 'FLOAT_COLOR', 'CORNER')   # float: resta lineare (byte = sRGB)
        ob.data.color_attributes.active_color = attr
        for o in sc.objects:
            o.select_set(False)
        ob.select_set(True); bpy.context.view_layer.objects.active = ob
        bpy.ops.object.bake(type='AO', target='VERTEX_COLORS', use_clear=True)
        print("  AO", z, round(time.time() - t1, 1), "s")
    for z, ob in zone.items():
        for i in giu[z]:
            ob.data.vertices[i].co.z += 0.06
        for i in lontani[z]['merci_lontano']:
            ob.data.vertices[i].co.z += 60.0
        # angoli chiusi dentro le minuterie (cornici, imposte): valgono 0 e anneriscono tutta la faccia;
        # se un angolo e' molto piu' scuro degli altri della stessa faccia prende la mediana della faccia
        me = ob.data; col = me.color_attributes['AO']
        dati = np.empty(len(me.loops) * 4, np.float32); col.data.foreach_get('color', dati)
        ao = dati[0::4].copy()
        inizio = np.empty(len(me.polygons), np.int64); me.polygons.foreach_get('loop_start', inizio)
        quanti = np.empty(len(me.polygons), np.int64); me.polygons.foreach_get('loop_total', quanti)
        corretti = 0
        for s, n in zip(inizio, quanti):
            v = ao[s:s + n]; m = float(np.median(v))
            if m > 0.08:
                basso = v < 0.5 * m
                if basso.any():
                    v[basso] = m; corretti += int(basso.sum())
        # muri: i vertici dei fori delle finestre stanno dentro davanzali e cornici, la cottura li annerisce;
        # sulle facce verticali l'occlusione viene dall'altezza (scura alla base, chiara da 3 m in su)
        nz = np.empty(len(me.polygons) * 3, np.float32); me.polygons.foreach_get('normal', nz); nz = nz[2::3]
        vi = np.empty(len(me.loops), np.int64); me.loops.foreach_get('vertex_index', vi)
        co = np.empty(len(me.vertices) * 3, np.float32); me.vertices.foreach_get('co', co); zv = co[2::3]
        verticali = np.repeat(np.abs(nz) < 0.3, quanti)
        t = np.clip(zv[vi] / 3.0, 0.0, 1.0); t = t * t * (3 - 2 * t)
        pezzi = np.repeat(np.array([n.startswith(('merci_vicino', 'merci_lontano', 'merci_pezzi', 'merci_orto', 'merci_botteghe')) for n in [m.name if m else '' for m in me.materials]] or [False])[_indici_mat(me)], quanti)
        verticali &= ~pezzi   # i pezzi di merce tengono l'occlusione cotta
        if lontani[z]['merci_lontano'] and lontani[z]['merci_vicino']:
            vic = np.array(lontani[z]['merci_vicino']); posto = np.full(len(me.vertices), -1); posto[vic] = np.arange(len(vic))
            q = posto[vi]; media = np.bincount(q[q >= 0], ao[q >= 0], len(vic)) / np.maximum(1, np.bincount(q[q >= 0], minlength=len(vic)))
            kd = KDTree(len(vic))
            for j, v in enumerate(vic): kd.insert(me.vertices[int(v)].co, j)
            kd.balance(); valore = np.zeros(len(me.vertices), np.float32)
            for v in lontani[z]['merci_lontano']: valore[v] = np.mean([media[j] for _, j, _ in kd.find_n(me.vertices[v].co, 3)])
            sel = np.isin(vi, lontani[z]['merci_lontano']); ao[sel] = valore[vi][sel]
        ao[verticali] = (0.55 + 0.45 * t)[verticali]
        # volte: all'imposta l'occlusione e' quella dello stipite, verso la chiave quella cotta (mai sotto VOLTA_AO)
        nv = _nvolta(me)
        if nv is not None:
            s = np.linalg.norm(nv, axis=1) > 0.5; k = np.clip(-nv[:, 2], 0, 1); k = k * k * (3 - 2 * k)
            ao[s] = ((0.55 + 0.45 * t) * (1 - k) + np.maximum(ao, VOLTA_AO) * k)[s]
        # fontana: vasca e getti dentro l'acqua, la cottura li annerisce. Solo dentro il bordo della vasca bassa
        # (faccia interna a 2,42 m dal centro, esterna da 2,75): fino a 4 m schiariva anche i due gradini della base
        # (3,25 e 3,6 m), alzate e pedate diventavano uguali e il gradino sembrava interrompersi negli angoli
        xv, yv = co[0::3][vi], co[1::3][vi]
        fontana = (np.hypot(xv, yv) < 2.6) & (zv[vi] < 3.8)
        ao[fontana] = np.maximum(ao[fontana], 0.9)
        # vetri (anche delle bifore, incassati 20 cm): l'AO cotta spegneva il riflesso del cielo, nero pieno
        mi = np.empty(len(me.polygons), np.int64); me.polygons.foreach_get('material_index', mi)
        nomi = [sl.material.name if sl.material else '' for sl in ob.material_slots] or ['']
        vetro = np.repeat(np.array([nm.startswith('vetro') for nm in nomi], bool)[np.minimum(mi, len(nomi) - 1)], quanti)
        ao[vetro] = np.maximum(ao[vetro], 0.9)
        # R = occlusione; G, B, A = vento (liberta', tipo di tela / 8, dondolio dei festoni)
        dati[0::4] = ao
        for k, nome, scala in ((1, 'liberta', 1.0), (2, 'tela', 1.0 / 8.0), (3, 'oscillo', 1.0)):
            a = me.attributes.get(nome)
            if a is None:
                dati[k::4] = 0.0; continue
            val = np.empty(len(me.vertices), np.float32); a.data.foreach_get('value', val)
            dati[k::4] = val[vi] * scala
        tono_per_pezzo(me, dati, mi, inizio, quanti, vi, co, nomi)
        a = me.attributes.get('penombra')
        if a is not None:
            val = np.empty(len(me.vertices), np.float32); a.data.foreach_get('value', val); k = val[vi]
            k = k * np.repeat(np.array([nm.startswith('merci_botteghe') for nm in nomi], bool)[np.minimum(mi, len(nomi) - 1)], quanti)
            fondo = np.repeat(np.array([nm.startswith('merci_botteghe') and 'vicino' not in nm for nm in nomi], bool)[np.minimum(mi, len(nomi) - 1)], quanti)
            dati[0::4] += (1 - np.minimum(dati[0::4], 1)) * np.where(fondo, INTERNI_BOTTEGHE['ao_fondo'], INTERNI_BOTTEGHE['ao']) * k
            s = k > 0; dati[3::4][s] = np.minimum(1.0, dati[3::4][s] * (1 + (np.where(fondo, INTERNI_BOTTEGHE['tono_fondo'], INTERNI_BOTTEGHE['tono']) * k)[s]))
        a = me.attributes.get('gronda')   # distanza dalla gronda: canale A dei muri (citta.js non ci legge il tono)
        if a is not None:
            val = np.empty(len(me.loops), np.float32); a.data.foreach_get('value', val)
            sel = np.repeat(np.array([nm.split('.')[0].removesuffix('_web') in MURI for nm in nomi], bool)[np.minimum(mi, len(nomi) - 1)], quanti)
            dati[3::4][sel] = val[sel]
        a = me.attributes.get('davanzale')   # colature sugli intonaci: canale G (B resta 0: niente tela)
        if a is not None:
            val = np.empty(len(me.loops), np.float32); a.data.foreach_get('value', val)
            dati[1::4] = np.where(val > 0, val, dati[1::4])
        col.data.foreach_set('color', dati)
        print("  AO", z, "angoli corretti:", corretti)
    # esportazione: una .gltf per zona, divisa in riquadri, texture esterne condivise
    voci = []
    for z, ob in zone.items():
        riquadri = dividi_in_riquadri(ob, LATO_RIQUADRO, sc)
        print("  riquadri", z, len(riquadri))
        for o in sc.objects:
            o.select_set(False)
        for o in riquadri:
            normali_volte(o); o.select_set(True)
        bpy.context.view_layer.objects.active = riquadri[0]
        d = os.path.join(ESPORT, z); os.makedirs(d, exist_ok=True)
        bpy.ops.export_scene.gltf(filepath=os.path.join(d, z + ".gltf"), export_format='GLTF_SEPARATE',
                                  export_texture_dir="tex", use_selection=True, export_image_format='AUTO',
                                  export_vertex_color='ACTIVE', export_cameras=False, export_lights=False, export_yup=True)
        pts = [ob.matrix_world @ Vector(c) for c in ob.bound_box]
        tri = sum(len(p.vertices) - 2 for p in ob.data.polygons)
        voci.append(dict(nome=z, file=z + ".gltf", triangoli=tri,
                         min=b2t((min(p.x for p in pts), max(p.y for p in pts), min(p.z for p in pts))),
                         max=b2t((max(p.x for p in pts), min(p.y for p in pts), max(p.z for p in pts)))))
    dati = dict(zone=voci, impostori=info_imp, alberi=alberi, camere=camere, insegne=insegne, banchi=banchi, orti=orti, botteghe=botteghe)
    with open(os.path.join(PUBBLICO, "citta.json"), "w", encoding="utf-8") as f:
        json.dump(dati, f, separators=(',', ':'))
    print("Triangoli per zona:", {v['nome']: v['triangoli'] for v in voci})
    print("Fatto in", round(time.time() - t0, 1), "s")

main()
