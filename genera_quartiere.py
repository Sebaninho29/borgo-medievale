# -*- coding: utf-8 -*-
"""
genera_quartiere.py  -  Quartiere medievale con piazza del mercato
Blender 5.x  -  Cycles  -  texture Poly Haven (CC0)

USO DAL PROMPT DEI COMANDI:
    "C:\\Program Files\\Blender Foundation\\Blender 5.2\\blender.exe" --python "D:\\Quartiere_Mercato\\genera_quartiere.py"

Oppure in Blender: Scripting > Apri > genera_quartiere.py > Esegui (Alt+P).
Modifica i PARAMETRI qui sotto e rilancia: la scena viene ricostruita da zero.
"""
import bpy, bmesh, math, random, os, time, heapq, contextlib
import numpy as np
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree
from mathutils import noise as mnoise

# ============================== PARAMETRI ==============================
SEED          = 11            # cambia per ottenere un quartiere diverso
CARTELLA      = r"D:\Quartiere_Mercato\Blender"   # scena .blend, textures/ e modelli/ insieme (//textures relativo)
TEXTURE       = os.path.join(CARTELLA, "textures")
MODELLI       = os.path.join(CARTELLA, "modelli")    # modelli Poly Haven (glTF) di alberi e cespugli
PIAZZA_X      = 17.0          # mezza larghezza della piazza (m)
PIAZZA_Y      = 13.0          # mezza profondita' della piazza (m)
CASE_STRADE   = True          # case lungo le strade del borgo (oltre la prima fila sulla piazza)
MARGINE_MURA  = 4.5           # distanza minima (m) delle case dall'asse delle mura
RIEMPI_ISOLATI = True         # case sul retro, cortili, rimesse e vicoli dentro gli isolati
FILE_INTERNE  = 3             # file di case sul retro, parallele a ogni strada
MURA_ALTEZZA  = 7.4           # quota del camminamento (con parapetto e merli le mura arrivano a ~9 m)
# stemma del borgo: torre merlata d'oro su blu scuro, la stessa delle guardie (texture: strumenti\\crea_texture_stemma.py)
# Via Maestra: lato (1 = nord, -1 = sud) e distanza in metri lungo la strada da (32; 0,6); teli perpendicolari al muro
STENDARDI_VIA = [(1, 15.0), (-1, 29.6), (-1, 40.6), (1, 53.7), (1, 65.2)]
STENDARDI_VIA_ASTA = 6.6      # quota dell'asta (m): il telo finisce a 4,5 m, sopra insegne, tende e lampade
FOSSATO       = True          # fossato fuori dalle mura, con ponti di legno davanti alle porte
FOSSATO_ACQUA = -0.9          # quota del pelo dell'acqua nel fossato (fondo a -1,4: 50 cm, si cammina) - None = asciutto
# sponde a tre fasce (erba in alto, terra, fango sopra l'acqua) e ciglio irregolare: quote delle fasce (m), ampiezza
# delle ondulazioni dei confini (m) e lunghezze d'onda (m) lungo il fossato; generatore casuale a parte (SEED + 41)
SPONDE = dict(erba=-0.36, erba_var=0.2, fango=0.3, fango_var=0.08, ciglio=0.32, ciglio_var=0.18,
              ciglio_z=-0.08, ciglio_z_var=0.04, onde=(31.0, 13.0, 5.5, 3.1), passo=1.5, stacco=0.12)
# canne lungo il bordo dell'acqua: ciuffi irregolari, piu' radi vicino ai ponti; generatore a parte (SEED + 43)
# canne del fossato: steli_totali divisi fra le sponde (esterna: quota_fuori, la si vede dalla campagna), raccolti in
# canneti di 'ciuffi' ciuffi a 'passo' m l'uno dall'altro lungo l'acqua, con tratti vuoti fra un canneto e l'altro
CANNE = dict(steli_totali=1560, quota_fuori=0.68, ciuffi=(5, 10), passo=(0.8, 2.0), steli=(10, 18),
             altezza=(1.2, 2.0), raggio=(0.3, 0.7), fuori=0.45, larghezza=(0.035, 0.05),
             libero_ponte=6.0, pieno_ponte=35.0, rado=0.3, spighe=0.12)
# campagna fuori dal fossato (generatore casuale proprio, SEED + 71..74). Metri, colori lineari
CAMPAGNA = dict(
    piano=30.0,                 # fino a tanti m dalle mura il terreno resta piatto, a quota 0 (dove si cammina non cambia nulla)
    onde=2.4,                   # ampiezza delle ondulazioni vicine (m)
    mezza_strada=4.2,           # mezza larghezza della fascia della strada (carreggiata + margini d'erba)
    # strade sterrate: dopo 58 m diritti dal ponte passano per questi punti
    strade={'Via_Maestra': [(236, 47), (288, 80), (342, 104), (400, 104), (455, 74), (520, 40), (600, 30)],
            'Via_Artigiani': [(-6, -205), (-34, -256), (-84, -300), (-146, -326), (-215, -330), (-290, -345)]},
    colline=[(352, 22, 62, 17), (-20, -365, 75, 15), (-330, -30, 90, 16), (40, 340, 95, 15), (250, 270, 80, 13), (-250, 250, 95, 18), (240, -260, 90, 15)],   # x, y, raggio, altezza
    # campi a strisce: centro, direzione dei solchi (gradi), lunghezza dei solchi, larghezza totale, colture in ordine
    campi=[(226, -34, 100, 92, 96, ('grano', 'stoppia', 'fave', 'maggese')), (218, 122, 20, 96, 88, ('grano', 'prato_falciato', 'stoppia', 'orzo')),
           (300, -150, 60, 110, 110, ('maggese', 'grano', 'fave', 'orzo')), (72, -196, 82, 100, 92, ('orzo', 'fave', 'stoppia', 'grano')),
           (-92, -196, 118, 92, 84, ('grano', 'maggese', 'prato_falciato', 'stoppia')), (-196, -70, 96, 110, 100, ('fave', 'grano', 'stoppia', 'orzo')),
           (-205, 96, 60, 100, 100, ('grano', 'maggese', 'fave', 'stoppia')), (-60, 214, 8, 116, 92, ('orzo', 'stoppia', 'fave', 'grano')),
           (120, 205, 150, 100, 88, ('fave', 'grano', 'maggese', 'stoppia')), (330, 190, 35, 120, 100, ('grano', 'fave', 'stoppia', 'maggese'))],
    casolari=[(262, 26, 231), (20, -262, 264)],   # poderi: centro dell'aia, verso (gradi; le facciate guardano verso -90)
    aia=(21.0, 44.0),           # raggio spianato attorno a ogni aia e raggio dove finisce il raccordo (m)
    prato=((0.60, 0.95, 1.6), (1.95, 1.62, 5.0)),   # tono fresco e tono secco, rispetto al colore medio della texture
    bosco=(0.022, 0.036, 0.011),   # colore dei boschi lontani
    boschi=[(196, -118, 30, 16, 0.1), (196, 74, 15, 7, 0.0), (352, 30, 44, 34, 0.0), (150, 128, 22, 11, 0.2), (150, -62, 12, 5, 0.0), (-30, -330, 46, 26, 0.1), (-152, -146, 20, 10, 0.2),
            (-160, 20, 18, 9, 0.0), (-150, 150, 28, 15, 0.1), (30, 160, 20, 10, 0.3), (-20, -150, 9, 4, 0.0), (430, 130, 46, 28, 0.1), (300, 90, 13, 6, 0.0), (120, -150, 20, 10, 0.2), (-128, -58, 9, 3, 0.0), (-104, -128, 7, 3, 0.5), (60, 122, 8, 3, 0.0), (-215, -345, 48, 28, 0.0), (430, -40, 50, 26, 0.0)],   # x, y, raggio, quanti, parte di pioppi
    pioppi=[(172, 52, 214, 74, 8), (285, -30, 292, -92, 9), (34, -132, 62, -138, 6), (-128, -150, -150, -96, 9), (-142, 70, -132, 118, 8), (70, 142, 118, 150, 8), (330, 62, 392, 82, 9)],   # filari: da, a, quanti
    frutteti=[(170, -28, 12, 5, 4, 6.5), (243, 52, 20, 5, 3, 6.5), (44, -238, 80, 5, 4, 6.5), (-26, 128, 0, 6, 3, 6.5)],   # x, y, verso, righe, file, passo
    ciuffi=1900, erba_fino=85.0)   # ciuffi d'erba e fiori per strada; fino a tanti m dal ponte
# colture del Trecento: colore, quanta texture d'erba, forza dei solchi
COLTURE = dict(grano=((0.36, 0.215, 0.040), 0.6, 0.20), orzo=((0.24, 0.195, 0.055), 0.6, 0.20), stoppia=((0.27, 0.19, 0.075), 0.7, 0.32), maggese=((0.135, 0.085, 0.05), 0.35, 0.5),
               fave=((0.070, 0.092, 0.018), 0.7, 0.55), prato_falciato=((0.13, 0.165, 0.035), 0.7, 0.0))
N_BANCARELLE  = 10
FESTONI       = True          # bandierine sopra il mercato
# insegna della Locanda del Cinghiale: scritta pirografata (primo carattere che esiste; se nessuno, quello di Blender)
INSEGNA_SCRITTA = ("LOCANDA DEL", "CINGHIALE")
INSEGNA_RUGGINE = 0.22       # saturazione della texture rusty_metal nel ferro dell'insegna (1 = ruggine piena)
INSEGNA_FONT  = [r"C:\Windows\Fonts\PERTIBD.TTF", r"C:\Windows\Fonts\CENTAUR.TTF", r"C:\Windows\Fonts\georgiab.ttf"]
SOLE_AZIMUT   = -15.0         # gradi: da dove arriva il sole (0=est, 90=nord, -90=sud); -15 = mattino, entra in Via Maestra
SOLE_EXTRA    = 1.4           # forza del sole aggiuntivo (ombre nette)
CIELO_FORZA   = 1.8           # forza dell'HDRI: luce diffusa che schiarisce le ombre
ESPOSIZIONE   = -0.3
FOSCHIA       = 0.0012        # foschia atmosferica (0 = disattivata)
CAMPIONI      = 160
RISOLUZIONE   = (1920, 1080)
SMUSSO        = True          # bordi leggermente arrotondati
CONTROLLA_APERTURE = True     # toglie finestre e porte oltre lo spigolo o contro un'altra casa
CANTONALI_REGOLA = True       # nessuna apertura a meno di CANTONALE_LARG + CANTONALE_MARGINE da uno spigolo con i
                              # cantonali: in costruzione si sposta verso il centro della facciata o si toglie (False =
                              # solo conteggio, per confrontare)
CANTONALE_LARG = 0.42         # concio piu' largo dei cantonali (m)
CANTONALE_MARGINE = 0.20      # distanza in piu' (m) fra il cantonale e la cornice, il davanzale, la soglia o la tenda
PORTA_MIN = 0.9               # porta d'ingresso troppo vicina ai cantonali anche al centro: si stringe fino a qui, poi
                              # si tolgono i cantonali dello spigolo piu' vicino
PORTA_BOTTEGA = 1.0           # porta d'ingresso accanto a una bottega che non starebbe fra cantonale e porta: si stringe
                              # a questa larghezza (dal lato della bottega) e la bottega si allarga fino a 10 cm dalla porta
BOTTEGA_MIN = 1.2             # bottega piu' stretta di cosi' (fra cantonale e vicina): si toglie
DAVANTI_REGOLA = True         # botti, casse, sacchi, vasi e altri oggetti fuori dallo spazio davanti a porte e botteghe:
                              # spostati di lato o tolti alla fine (False = solo conteggio)
DAVANTI_LIBERO = 1.0          # spazio libero (m) davanti a porte e banchi di bottega, largo quanto il vano
OGGETTI_MAX = 2.5             # oggetti piu' lunghi o alti di cosi' (tettoie, recinti, bancarelle): solo segnalati
PERCORSI      = True          # controllo di percorribilita': da ogni punto calpestabile si arriva alla piazza
SOVRAPPOSIZIONI = True        # nessuna superficie di terreno con un'altra sotto: si taglia quella sotto e si ricontrolla
PERCORSI_CORREGGI = True      # apre i passaggi chiusi accorciando o togliendo case, rimesse e orti dell'interno
LARGHEZZA_VICOLI = 2.5        # larghezza minima (m) dei vicoli percorribili
# Eccezioni al controllo dei percorsi (decise il 02/12/2026), ognuna con il suo motivo: il controllo le stampa a
# ogni generazione, con cio' che hanno fatto e la larghezza misurata dei passaggi accettati.
#   rett       = (x0, y0, x1, y1) m: le strozzature (spazi raggiungibili solo da passaggi piu' stretti di
#                LARGHEZZA_VICOLI) con il centro qui dentro non si contano e non si correggono
#   togli      = punti (x, y): l'elemento dell'interno (casa, rimessa, orto) con il centro entro 1,5 m si toglie
#                prima del controllo (il suo lotto diventa lastricato)
#   passaggio  = (x0, y0, x1, y1) m: riquadro in cui si misura il passaggio dal punto 'da' alla strada; deve
#                essere largo almeno 'larghezza' m (accettata, sotto LARGHEZZA_VICOLI)
ECCEZIONI_PERCORSI = [
    dict(nome="Vicolo 3, fra la Locanda e Casa_E_00", rett=(23.0, 4.0, 31.0, 20.0), togli=[(26.0, 6.0)],
         passaggio=(22.0, 3.0, 32.0, 10.5), da=(27.67, 9.22), larghezza=2.2,
         motivo="la rimessa di paglia chiudeva il vicolo a 4 m da Via Maestra: tolta, il vicolo unisce le stalle "
                "della Locanda a Via Maestra; fra Locanda e Casa_E_00 (edifici fissi) restano circa 2,2 m"),
    dict(nome="Cortile della Conceria", rett=(16.3, -72.0, 28.3, -63.5),
         motivo="cortile di lavoro fra vasche e rastrelliere, non un vicolo: si attraversa a piedi sull'asse "
                "nord-sud (varco fra le vasche, varco fra le rastrelliere, porta del laboratorio)"),
]
# porte aggiunte in fondo ai vicoli ciechi voluti (vicoli d'accesso): punto in fondo al vicolo, verso in cui il
# vicolo prosegue, motivo. La porta va sulla prima casa dell'interno che si incontra proseguendo dritti (entro 3 m),
# nel posto della facciata piu' vicino, al posto della finestra del piano terra
PORTE_VICOLI = [
    ((-69.58, 54.47), (1.0, 0.0), "vicolo 5 (nobili): finiva contro muri ciechi, ora e' l'accesso alla casa in fondo"),
]
SALVA         = True
RENDER        = False         # True = renderizza subito tutte le CAMERE_FINALI in CARTELLA_RENDER
try:
    CARTELLA_RENDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "render")   # accanto allo script
except NameError:
    CARTELLA_RENDER = os.path.join(CARTELLA, "render")
CARTELLA_PERCORSI = os.path.join(os.path.dirname(CARTELLA_RENDER), "anteprime", "percorsi")   # mappe del controllo
CAMERE_FINALI = ["Camera_Piazza", "Camera_Via_Maestra", "Camera_Chiesa", "Camera_Artigiani", "Camera_Nobili",
                 "Camera_Campagna", "Camera_Aerea"]
# =======================================================================

# ----------------------------------------------------------------------
#  PIANTA DEL BORGO (metri, ricavati da pianta_quartiere.png: origine nella fontana, nord = +Y)
# ----------------------------------------------------------------------
# vertici delle mura (torri rotonde)
MURA = [(-60.4, 82.9), (-10.1, 87.0), (40.4, 82.9), (85.8, 62.7), (109.1, 30.3), (111.1, -10.1),
        (101.0, -45.4), (70.7, -72.6), (20.2, -84.9), (-40.2, -80.6), (-75.7, -55.5), (-88.7, -10.1),
        (-85.8, 60.6)]
# strade: nome, larghezza, asse (polilinea), parametri delle case che vi si affacciano
STRADE = [
    ('Via_Maestra',     7.0, [(16.0, 0.0), (32.0, 0.6), (118.0, 16.6)],                 # verso Porta Est
     dict(piani=(2, 4), botteghe=0.5)),
    ('Via_Artigiani',   5.0, [(7.75, -12.0), (8.5, -26.0), (11.0, -40.0), (12.5, -55.0), (8.5, -92.0)],   # Porta Sud
     dict(piani=(2, 3), botteghe=0.3)),
    ('Vicolo_Chiesa',   4.0, [(-10.0, 12.0), (-10.0, 29.0)],
     dict(piani=(2, 3))),
    ('Via_Nobili',      5.0, [(-16.0, 10.5), (-27.8, 10.5), (-39.4, 13.2), (-61.7, 20.0), (-83.0, 22.9)],
     dict(piani=(2, 3), prof=(9.0, 11.0))),
    ('Via_Borgo',       4.5, [(46.0, 3.0), (49.9, -12.0), (51.8, -21.7), (61.6, -39.2), (79.0, -56.5)],
     dict(piani=(2, 2), prof=(6.0, 8.0))),
    ('Via_Sagrato',     4.0, [(7.0, 37.9), (61.6, 60.8)],
     dict(piani=(2, 3))),
    ('Stradella_Mura',  3.5, [(14.0, -53.0), (40.0, -61.0), (68.0, -67.5), (79.0, -56.5)],
     dict(piani=(2, 2), prof=(6.0, 8.0))),
]
# strade che escono dalle mura: nome della porta e stile (grande = merlata con beccatelli, sobria = a falde)
PORTE = {'Via_Maestra': ('Porta_Est', 'grande'), 'Via_Artigiani': ('Porta_Sud', 'sobria')}
SAGRATO          = (-22.1, 28.3, 8.2, 46.4)     # (x0, y0, x1, y1)
PIAZZETTA_POZZO  = (4.3, -46.4, 20.4, -36.5)
LOTTO_CHIESA      = (-18.1, 46.4, -1.9, 76.7)     # 3 Chiesa di San Michele
LOTTO_PALAZZETTO  = (-60.4, 22.5, -44.3, 36.8)    # 13 Palazzetto nobile (affacciato su Via dei Nobili)
LOTTO_TORRE_NOBILI = (-48.2, -6.0, -42.3, 3.5)    # 14 Torre dei Nobili (con la scala in pietra a nord)
SCALA_TORRE = (16, 0.24, 1.1, 7)  # scala a L della Torre dei Nobili: alzate fino alla soglia della porta (3,2 m: 16 da
                                  # 0,20 m), pedata e larghezza (m), alzate sotto il ripiano d'angolo (7: ripiano a
                                  # 1,4 m). Dalla porta: pianerottolo, rampa lungo la facciata nord verso est, ripiano,
                                  # rampa verso nord: il primo gradino guarda lo spiazzo, non la casa d'angolo di Via
                                  # dei Nobili (regola P_SCALA_LIBERO)
GIARDINI = [(-60.4, 36.8, -44.3, 60.6),           # giardino del palazzetto, dietro di esso
            (-78.6, 8.2, -62.5, 17.5), (-74.8, -16.1, -60.6, -4.1)]
ORTI = [(55.7, -52.4, 68.7, -40.4), (74.8, -46.4, 88.7, -36.5), (91.0, -38.4, 99.0, -28.3),
        (60.8, -66.4, 74.8, -58.6)]
# edifici con un ruolo (passo 4)
LOTTO_LOCANDA  = (28.5, 5.0, 42.5, 26.2)     # 5-6 Locanda del Cinghiale, cortile e stalle
LOTTO_MERCANTE = (55.7, 12.2, 68.7, 22.1)    # 7 Casa del mercante
LOTTO_FABBRO   = (14.4, -30.3, 24.3, -22.3)  # 8 Fabbro
LOTTO_FALEGNAME = (-3.9, -34.4, 6.2, -26.2)  # 9 Falegname
LOTTO_FORNO    = (-6.0, -50.5, 8.6, -42.3)   # 11 Forno e panetteria (fino al bordo di Via degli Artigiani)
LOTTO_CONCERIA = (16.3, -76.7, 28.3, -66.6)  # 12 Conceria
POZZO          = (17.0, -41.5)               # 10 Pozzo degli artigiani, nella piazzetta
# lotti da lasciare liberi per gli edifici con un ruolo, i giardini e gli orti
RISERVATI = [
    SAGRATO, PIAZZETTA_POZZO, LOTTO_CHIESA, LOTTO_PALAZZETTO, LOTTO_TORRE_NOBILI,
    LOTTO_LOCANDA, LOTTO_MERCANTE, LOTTO_FABBRO, LOTTO_FALEGNAME, LOTTO_FORNO, LOTTO_CONCERIA,
] + GIARDINI + ORTI
# zone della pianta: la prima che contiene il punto vince; fuori da tutte = stile misto (come la piazza)
ZONE = [
    ('chiesa',    [(-55.3, 80.8), (20.4, 80.8), (14.0, 24.3), (-45.2, 24.3)]),
    ('mercanti',  [(28.5, 29.7), (41.2, 40.4), (85.8, 62.7), (109.1, 30.3), (111.1, -10.1), (110.1, -21.7),
                   (40.2, -24.1), (28.5, -15.9)]),
    ('artigiani', [(-25.2, -26.0), (35.5, -26.0), (35.5, -84.9), (-40.2, -80.6), (-30.1, -55.7)]),
    ('borgo',     [(40.2, -24.1), (110.1, -21.7), (101.0, -45.4), (70.7, -72.6), (35.5, -84.0), (35.5, -26.0)]),
    ('nobili',    [(-85.8, 60.6), (-55.3, 80.8), (-45.2, 24.3), (-30.1, 24.3), (-30.1, -21.7), (-25.8, -26.0),
                   (-30.1, -55.7), (-40.2, -80.6), (-75.7, -55.5), (-88.7, -10.1)]),
]
# stile delle case per zona: stili (peso), tetto dominante (~80%), piani sul fronte e all'interno,
# botteghe, larghezza e profondita' dei lotti sul fronte, probabilita' di cortili/tettoie/orti all'interno
STILI_ZONA = {
    'mercanti':  dict(stili=(('intonaco', 0.5), ('graticcio', 0.35), ('pietra', 0.15)), tetto='coppi',
                      piani=(3, 4), piani_int=(2, 3), botteghe=0.75, larg=(5.2, 7.2), prof=(9.0, 11.0),
                      cortili=0.12),
    'artigiani': dict(stili=(('pietra', 0.5), ('graticcio', 0.5)), tetto='coppi_vecchi',
                      piani=(2, 2), piani_int=(1, 2), botteghe=0.35, larg=(5.0, 7.0), prof=(7.0, 9.0),
                      cortili=0.2, tettoie=0.45, rimesse=0.3),
    'borgo':     dict(stili=(('legno', 0.75), ('graticcio', 0.25)), tetto='paglia',
                      piani=(1, 2), piani_int=(1, 2), botteghe=0.0, larg=(4.4, 6.0), prof=(5.5, 7.0),
                      cortili=0.08, orti=0.3),
    'nobili':    dict(stili=(('pietra', 0.75), ('intonaco', 0.25)), tetto='ardesia',
                      piani=(3, 3), piani_int=(2, 3), botteghe=0.0, larg=(8.0, 11.0), prof=(10.0, 12.0),
                      cortili=0.4, palazzo=True),
    'chiesa':    dict(stili=(('intonaco', 0.55), ('pietra', 0.45)), tetto='coppi',
                      piani=(2, 3), piani_int=(2, 2), botteghe=0.1, larg=(5.5, 7.5), prof=(8.0, 10.0),
                      cortili=0.2),
}

# suolo: carta dei luoghi (piano del suolo, dicembre 2026). Ogni punto dentro le mura appartiene a un luogo; dove due
# luoghi si sovrappongono vince quello che viene prima in SUOLO_PRIORITA. Il materiale viene dalla tabella luogo x zona
# (approvata il 04/12/2026; '*' = ogni zona, 'misto' = fuori dalle zone): selciato, lastricato, terra (battuta), prato
SUOLO_PRIORITA = ('strada', 'ronda', 'orto', 'giardino', 'piazzale', 'ruolo', 'cortile', 'vicolo', 'isolato')
SUOLO_MATERIALE = {
    'strada':   {'*': 'selciato'},                       # strade e piazze, da facciata a facciata
    'ronda':    {'*': 'terra'},                          # strada di ronda: una sola fascia di terra battuta
    'orto':     {'*': 'terra'},                          # fondo di terra dell'orto, con le aiuole sopra
    'giardino': {'*': 'prato'},                          # prato e vialetti del giardino (li fa giardino())
    'piazzale': {'*': 'terra'},                          # piazzali di lavoro di fabbro, falegname e conceria
    'ruolo':    {'*': 'lastricato'},                     # lastricati di locanda, casa del mercante e forno
    'cortile':  {'*': 'lastricato', 'borgo': 'terra'},   # cortili e vicoli: la zona del loro rettangolo
    'vicolo':   {'*': 'lastricato', 'borgo': 'terra'},
    'isolato':  {'*': 'lastricato', 'borgo': 'terra'},   # il resto dentro la ronda (anche sotto le case): la zona del punto
}
SUOLO_QUOTA   = 0.015         # quota (m) di lastricato, terra battuta e fondo degli orti della carta
SUOLO_LATO    = 4.0           # lato massimo dei triangoli del suolo dei luoghi (m)
RONDA_DENTRO  = 5.0           # bordo interno della strada di ronda (m dall'asse delle mura): linea dritta, parallela
GIARDINO_MURO = 0.4           # spessore del muro dei giardini: il loro prato comincia qui dentro (m)
CESTA_AFFONDO = 0.005         # m: la frutta piu' bassa delle ceste affonda di tanto nel fondo interno
ARGANO_CASSA = (0.7, 0.5, 0.5, 4.55, 5.4, 0.12)   # cassa appesa all'argano della Casa del mercante: largh., prof., alt., quota fondo, quota anello, rotazione (rad)
SOGLIE_GIARDINI = True        # varchi dei giardini: soglia di cordolo centrata nel varco e nello spessore del muro,
                              # da pilastro a pilastro (False: il cordolo automatico sul bordo del prato)
CANCELLETTO = 0.65            # mezza luce del cancelletto degli orti (m): un palo per lato, le traverse finiscono sui pali
ORTI_PASSO, ORTI_MARGINE = 0.1, 0.1   # orti solo su suolo libero: griglia e distanza minima dagli altri luoghi (m); chi
                                      # sconfina si accorcia sul posto, sotto P_MIN['orto'] si toglie
# cordoli di pietra dove il suolo di pietra (CORDOLI_PIETRA) incontra terra battuta, orti o prati, fuori da muri,
# facciate e steccati (fra due suoli di pietra il confine non si segna):
#   larg = larghezza (m), centrata sul confine; strada = (verso la strada, verso l'altro lato) accanto al selciato: il
#   cordolo sta quasi tutto fuori e copre le irregolarita' del bordo del selciato; quote = base e cima (m): la cima sta
#   7-9 cm sopra il suolo; coperto = un punto del confine a meno di tanto da un muro e' coperto; minimo = tratti scoperti
#   piu' corti si ignorano; unisci = tratti separati da meno di tanto diventano uno; allunga = ogni tratto entra di
#   tanto sotto il muro; passo = campioni lungo il confine; griglia = lato delle celle dei muri (m);
#   pietre = lunghezze dei conci (m, a ciclo, riscalate perche' il tratto finisca con un concio intero); giunto = fuga
#   fra due conci (m); sbalzo = la cima sale o scende di tanto da un concio all'altro (m); smusso = spigoli (m);
#   tile = lato della texture (m): ogni concio prende l'interno di un blocco della texture (CORDOLI_BLOCCHI)
CORDOLI = dict(larg=0.25, strada=(0.05, 0.25), quote=(-0.02, 0.09), coperto=0.2, minimo=0.05, unisci=0.5,
               allunga=0.1, passo=0.05, griglia=0.05, pietre=(0.9, 0.7, 1.0, 0.8, 0.95, 0.75), giunto=0.008,
               sbalzo=0.004, smusso=0.012, tile=3.5)
CORDOLI_PIETRA = ('selciato', 'lastricato')   # materiali del suolo di pietra: fra due di questi niente cordolo
CORDOLI_BLOCCHI = ((0.424, 0.679, 0.617, 0.793), (0.757, 0.993, 0.617, 0.793), (0.233, 0.500, 0.497, 0.603),
                   (0.561, 0.826, 0.497, 0.603), (0.757, 0.990, 0.311, 0.490), (0.243, 0.507, 0.193, 0.300),
                   (0.569, 0.840, 0.193, 0.300), (0.421, 0.686, 0.079, 0.183))
                              # blocchi interi di large_sandstone_blocks (u0, u1, v0, v1 nella texture): niente fughe
                              # dipinte a meta' di un concio
SEPARATORI = ('pietra_blocchi', 'pietra_muro', 'intonaco_bianco', 'intonaco_giallo', 'intonaco_rosa', 'legno_travi',
              'mattoni', 'pietra_mura', 'tavole', 'pietra_chiesa', 'pietra_campanile', 'pietra_cornici', 'legno_grezzo', 'assi',
              'legno_corteccia', 'legno_anelli')
                              # materiali di muri, facciate e steccati: un confine sotto di loro non vuole cordolo
# base dei muri (punto 8): fascia di sporco e umidita' sulle facciate, terra e muschio fra le pietre della strada, pochi
# ciuffi, foglie e sassolini. Fasce e terra le disegna il sito (shader) seguendo la mappa fatta qui: R = vicinanza al muro
# (1 sul muro, 0 a 'raggio' m), G = quanto e' marcata. passo = lato della mappa (m); zone = forza per zona; vie = tetto
# nelle vie spazzate (una via che manca qui e' solo un po' piu' pulita dei vicoli); mura = fascia sotto le mura
# (dentro, fuori); porta = resta questa parte davanti a porte e botteghe; ciuffi, foglie, sassi = quanti per metro quadro di
# striscia lungo il muro dove la forza e' 1
BASE_MURI = dict(passo=0.25, raggio=1.5, zone=dict(borgo=1.0, artigiani=0.72, mercanti=0.5, chiesa=0.3, nobili=0.26, misto=0.6),
                 vie=dict(piazza=0.26, sagrato=0.12, Via_Maestra=0.28, Via_Nobili=0.16, Vicolo_Chiesa=0.42, Via_Sagrato=0.34),
                 mura=(0.95, 0.9), porta=0.3, ciuffi=2.7, foglie=0.9, sassi=0.7)
BASE_MATERIALI = ('pietra_blocchi', 'pietra_muro', 'intonaco_bianco', 'intonaco_giallo', 'intonaco_rosa', 'mattoni', 'pietra_mura',
                  'tavole', 'pietra_chiesa', 'pietra_campanile')   # muri e pareti alla cui base si raccoglie lo sporco
SEPARATORI_QUOTE = (0.3, 0.5) # quote (m) a cui si tagliano (le assi degli steccati degli orti stanno a 0,45)

RNG = random.Random(SEED)
RNG_D = random.Random(SEED + 1)   # solo per dettagli aggiunti dopo: non sposta la sequenza (e il borgo) di RNG
def rr(a, b): return RNG.uniform(a, b)
def rc(s): return RNG.choice(s)

def T(x, y, z): return Matrix.Translation((x, y, z))
def RZ(a): return Matrix.Rotation(a, 4, 'Z')
def RX(a): return Matrix.Rotation(a, 4, 'X')
def RY(a): return Matrix.Rotation(a, 4, 'Y')

# ----------------------------------------------------------------------
#  SCENA E COLLEZIONI
# ----------------------------------------------------------------------
def svuota_scena():
    if bpy.context.object and bpy.context.object.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    for c in list(bpy.data.collections):
        bpy.data.collections.remove(c)
    for blk in (bpy.data.meshes, bpy.data.curves, bpy.data.lights, bpy.data.cameras, bpy.data.materials):
        for b in list(blk):
            if b.users == 0:
                blk.remove(b)

def collezione(nome):
    c = bpy.data.collections.get(nome)
    if c is None:
        c = bpy.data.collections.new(nome)
        bpy.context.scene.collection.children.link(c)
    return c

# ----------------------------------------------------------------------
#  MATERIALI
# ----------------------------------------------------------------------
MAT = {}

def _n(nt, t, x, y):
    n = nt.nodes.new(t); n.location = (x, y); return n

def _in(node, name, kind=None):
    for s in node.inputs:
        if s.name == name and (kind is None or s.type == kind):
            return s
    raise KeyError(name)

def _out(node, name, kind=None):
    for s in node.outputs:
        if s.name == name and (kind is None or s.type == kind):
            return s
    raise KeyError(name)

def _mix(nt, x, y, blend='MULTIPLY'):
    m = _n(nt, 'ShaderNodeMix', x, y)
    m.data_type = 'RGBA'; m.blend_type = blend
    return m

def _tex(tex_id, chiave):
    if not tex_id or not os.path.isdir(TEXTURE):
        return None
    pref = tex_id + "_" + chiave + "_"
    for f in sorted(os.listdir(TEXTURE)):
        if f.startswith(pref):
            return os.path.join(TEXTURE, f)
    return None

def _img(nt, path, x, y, colore=True):
    n = _n(nt, 'ShaderNodeTexImage', x, y)
    n.image = bpy.data.images.load(path, check_existing=True)
    if not colore:
        n.image.colorspace_settings.name = 'Non-Color'
    return n

def nuovo_mat(nome):
    m = bpy.data.materials.get(nome) or bpy.data.materials.new(nome)
    try:
        m.use_nodes = True
    except Exception:
        pass
    nt = m.node_tree
    nt.nodes.clear()
    out = _n(nt, 'ShaderNodeOutputMaterial', 1500, 0)
    b = _n(nt, 'ShaderNodeBsdfPrincipled', 1150, 0)
    nt.links.new(b.outputs[0], out.inputs['Surface'])
    MAT[nome] = m
    return m, nt, b, out

def variazione(nt, col, var, isola, x=-650, y=300):
    """Leggera variazione di tono/luminosita' per oggetto o per isola."""
    L = nt.links
    if isola:
        g = _n(nt, 'ShaderNodeNewGeometry', x - 500, y + 300); rnd = _out(g, 'Random Per Island')
    else:
        g = _n(nt, 'ShaderNodeObjectInfo', x - 500, y + 300); rnd = _out(g, 'Random')
    mv = _n(nt, 'ShaderNodeMapRange', x - 250, y + 350)
    _in(mv, 'To Min', 'VALUE').default_value = 1 - var
    _in(mv, 'To Max', 'VALUE').default_value = 1 + var
    L.new(rnd, _in(mv, 'Value', 'VALUE'))
    mh = _n(nt, 'ShaderNodeMapRange', x - 250, y + 150)
    _in(mh, 'To Min', 'VALUE').default_value = 0.5 - var * 0.2
    _in(mh, 'To Max', 'VALUE').default_value = 0.5 + var * 0.2
    L.new(rnd, _in(mh, 'Value', 'VALUE'))
    hs = _n(nt, 'ShaderNodeHueSaturation', x, y)
    L.new(_out(mv, 'Result', 'VALUE'), hs.inputs['Value'])
    L.new(_out(mh, 'Result', 'VALUE'), hs.inputs['Hue'])
    L.new(col, hs.inputs['Color'])
    return hs.outputs['Color']

def pbr(nome, tex_id, tile=2.0, tinta=(1, 1, 1), var=0.08, sporco=0.35, rugo=0.0,
        metallo=0.0, normale=1.0, colore=(0.5, 0.5, 0.5), isola=False, rilievo=0.0, tex_nor=None):
    # tex_nor = texture da cui prendere la normale, se non e' quella del colore
    m, nt, b, out = nuovo_mat(nome)
    L = nt.links
    tc = _n(nt, 'ShaderNodeTexCoord', -1700, 0)
    mp = _n(nt, 'ShaderNodeMapping', -1500, 0)
    mp.inputs['Scale'].default_value = (1 / tile, 1 / tile, 1 / tile)
    L.new(tc.outputs['UV'], mp.inputs['Vector'])
    fd = _tex(tex_id, 'diff')
    if fd:
        d = _img(nt, fd, -1200, 300); L.new(mp.outputs[0], d.inputs['Vector']); col = d.outputs['Color']
    else:
        rgb = _n(nt, 'ShaderNodeRGB', -1200, 300); rgb.outputs[0].default_value = (*colore, 1); col = rgb.outputs[0]
    col = variazione(nt, col, var, isola)
    mt = _mix(nt, -400, 300); _in(mt, 'Factor', 'VALUE').default_value = 1.0
    L.new(col, _in(mt, 'A', 'RGBA')); _in(mt, 'B', 'RGBA').default_value = (*tinta, 1)
    col = _out(mt, 'Result', 'RGBA')
    # sporco a macchie larghe
    no = _n(nt, 'ShaderNodeTexNoise', -700, -350)
    _in(no, 'Scale').default_value = 0.35; _in(no, 'Detail').default_value = 6
    L.new(tc.outputs['Object'], no.inputs['Vector'])
    mg = _n(nt, 'ShaderNodeMapRange', -500, -350)
    _in(mg, 'From Min', 'VALUE').default_value = 0.45; _in(mg, 'From Max', 'VALUE').default_value = 0.7
    _in(mg, 'To Max', 'VALUE').default_value = 0.22
    L.new(no.outputs['Fac'], _in(mg, 'Value', 'VALUE'))
    m1 = _mix(nt, -200, 300)
    L.new(_out(mg, 'Result', 'VALUE'), _in(m1, 'Factor', 'VALUE'))
    L.new(col, _in(m1, 'A', 'RGBA')); _in(m1, 'B', 'RGBA').default_value = (0.55, 0.5, 0.42, 1)
    col = _out(m1, 'Result', 'RGBA')
    # sporco alla base dei muri
    if sporco > 0:
        ge = _n(nt, 'ShaderNodeNewGeometry', -900, -650)
        sx = _n(nt, 'ShaderNodeSeparateXYZ', -700, -650)
        L.new(ge.outputs['Position'], sx.inputs[0])
        mz = _n(nt, 'ShaderNodeMapRange', -500, -650)
        _in(mz, 'From Min', 'VALUE').default_value = 0.0; _in(mz, 'From Max', 'VALUE').default_value = 1.4
        _in(mz, 'To Min', 'VALUE').default_value = sporco; _in(mz, 'To Max', 'VALUE').default_value = 0.0
        L.new(sx.outputs['Z'], _in(mz, 'Value', 'VALUE'))
        m2 = _mix(nt, 0, 300)
        L.new(_out(mz, 'Result', 'VALUE'), _in(m2, 'Factor', 'VALUE'))
        L.new(col, _in(m2, 'A', 'RGBA')); _in(m2, 'B', 'RGBA').default_value = (0.3, 0.27, 0.22, 1)
        col = _out(m2, 'Result', 'RGBA')
    L.new(col, b.inputs['Base Color'])
    fr = _tex(tex_id, 'rough')
    if fr:
        r = _img(nt, fr, -1200, 0, False); L.new(mp.outputs[0], r.inputs['Vector'])
        ma = _n(nt, 'ShaderNodeMath', -400, 0); ma.operation = 'ADD'; ma.use_clamp = True
        L.new(r.outputs['Color'], ma.inputs[0]); ma.inputs[1].default_value = rugo
        L.new(ma.outputs[0], b.inputs['Roughness'])
    else:
        b.inputs['Roughness'].default_value = min(1.0, 0.75 + rugo)
    b.inputs['Metallic'].default_value = metallo
    fn = _tex(tex_nor or tex_id, 'nor_gl')
    nrm = None
    if fn:
        ni = _img(nt, fn, -1200, -300, False); L.new(mp.outputs[0], ni.inputs['Vector'])
        nm = _n(nt, 'ShaderNodeNormalMap', -400, -300); nm.inputs['Strength'].default_value = normale
        L.new(ni.outputs['Color'], nm.inputs['Color']); nrm = nm.outputs['Normal']
    fdp = _tex(tex_id, 'disp') if rilievo > 0 else None
    if fdp:
        di = _img(nt, fdp, -1200, -600, False); L.new(mp.outputs[0], di.inputs['Vector'])
        bu = _n(nt, 'ShaderNodeBump', -150, -450)
        bu.inputs['Strength'].default_value = rilievo; bu.inputs['Distance'].default_value = 0.06
        L.new(di.outputs['Color'], bu.inputs['Height'])
        if nrm is not None:
            L.new(nrm, bu.inputs['Normal'])
        nrm = bu.outputs['Normal']
    if nrm is not None:
        L.new(nrm, b.inputs['Normal'])
    return m

def semplice(nome, colore, rugo=0.5, isola=True, var=0.15, metallo=0.0):
    m, nt, b, out = nuovo_mat(nome)
    rgb = _n(nt, 'ShaderNodeRGB', -900, 300); rgb.outputs[0].default_value = (*colore, 1)
    col = variazione(nt, rgb.outputs[0], var, isola)
    nt.links.new(col, b.inputs['Base Color'])
    b.inputs['Roughness'].default_value = rugo
    b.inputs['Metallic'].default_value = metallo
    return m

def tessuto(nome, c1, c2=None, righe=0.22):
    m, nt, b, out = nuovo_mat(nome)
    L = nt.links
    if c2 is None:
        rgb = _n(nt, 'ShaderNodeRGB', -700, 300); rgb.outputs[0].default_value = (*c1, 1); col = rgb.outputs[0]
    else:
        tc = _n(nt, 'ShaderNodeTexCoord', -1500, 300)
        sx = _n(nt, 'ShaderNodeSeparateXYZ', -1300, 300); L.new(tc.outputs['Object'], sx.inputs[0])
        a = _n(nt, 'ShaderNodeMath', -1100, 300); a.operation = 'MULTIPLY'; a.inputs[1].default_value = 1.0 / righe
        L.new(sx.outputs['X'], a.inputs[0])
        bmod = _n(nt, 'ShaderNodeMath', -900, 300); bmod.operation = 'FLOORED_MODULO'; bmod.inputs[1].default_value = 2.0
        L.new(a.outputs[0], bmod.inputs[0])
        g = _n(nt, 'ShaderNodeMath', -700, 300); g.operation = 'GREATER_THAN'; g.inputs[1].default_value = 0.999
        L.new(bmod.outputs[0], g.inputs[0])
        mx = _mix(nt, -500, 300, 'MIX')
        L.new(g.outputs[0], _in(mx, 'Factor', 'VALUE'))
        _in(mx, 'A', 'RGBA').default_value = (*c1, 1); _in(mx, 'B', 'RGBA').default_value = (*c2, 1)
        col = _out(mx, 'Result', 'RGBA')
    col = variazione(nt, col, 0.06, False, -300, 300)
    L.new(col, b.inputs['Base Color'])
    b.inputs['Roughness'].default_value = 0.85
    try:
        b.inputs['Sheen Weight'].default_value = 0.5
    except KeyError:
        pass
    fn = _tex('fabric_pattern_05', 'nor_gl')
    if fn:
        tc2 = _n(nt, 'ShaderNodeTexCoord', -1500, -300)
        mp = _n(nt, 'ShaderNodeMapping', -1300, -300); mp.inputs['Scale'].default_value = (4, 4, 4)
        L.new(tc2.outputs['UV'], mp.inputs['Vector'])
        ni = _img(nt, fn, -1100, -300, False); L.new(mp.outputs[0], ni.inputs['Vector'])
        nm = _n(nt, 'ShaderNodeNormalMap', -800, -300); nm.inputs['Strength'].default_value = 0.6
        L.new(ni.outputs['Color'], nm.inputs['Color']); L.new(nm.outputs['Normal'], b.inputs['Normal'])
    # tessuto sottile: un po' di luce passa attraverso
    tr = _n(nt, 'ShaderNodeBsdfTranslucent', 1150, -300); L.new(col, tr.inputs['Color'])
    ms = _n(nt, 'ShaderNodeMixShader', 1350, 0); ms.inputs[0].default_value = 0.3
    L.new(b.outputs[0], ms.inputs[1]); L.new(tr.outputs[0], ms.inputs[2])
    L.new(ms.outputs[0], out.inputs['Surface'])
    return m

def tela_stemma(nome):
    """Tela blu con la torre d'oro (immagine con UV proprie: STEMMA_RIQUADRI); lascia passare un po' di luce come gli altri tessuti."""
    m, nt, b, out = nuovo_mat(nome); L = nt.links
    t = _img(nt, _tex('stemma_borgo', 'diff'), -700, 300); L.new(t.outputs['Color'], b.inputs['Base Color'])
    b.inputs['Roughness'].default_value = 0.9
    ni = _img(nt, _tex('stemma_borgo', 'nor_gl'), -1100, -300, False)
    nm = _n(nt, 'ShaderNodeNormalMap', -800, -300); nm.inputs['Strength'].default_value = 0.8
    L.new(ni.outputs['Color'], nm.inputs['Color']); L.new(nm.outputs['Normal'], b.inputs['Normal'])
    tr = _n(nt, 'ShaderNodeBsdfTranslucent', 1150, -300); L.new(t.outputs['Color'], tr.inputs['Color'])
    ms = _n(nt, 'ShaderNodeMixShader', 1350, 0); ms.inputs[0].default_value = 0.12
    L.new(b.outputs[0], ms.inputs[1]); L.new(tr.outputs[0], ms.inputs[2]); L.new(ms.outputs[0], out.inputs['Surface'])
    return m

def vetro():
    m, nt, b, out = nuovo_mat('vetro')
    b.inputs['Base Color'].default_value = (0.015, 0.02, 0.022, 1)
    b.inputs['Roughness'].default_value = 0.1
    no = _n(nt, 'ShaderNodeTexNoise', 500, -300); _in(no, 'Scale').default_value = 9
    bu = _n(nt, 'ShaderNodeBump', 800, -300); bu.inputs['Strength'].default_value = 0.12
    nt.links.new(no.outputs['Fac'], bu.inputs['Height']); nt.links.new(bu.outputs['Normal'], b.inputs['Normal'])

def acqua():
    m, nt, b, out = nuovo_mat('acqua')
    b.inputs['Base Color'].default_value = (0.05, 0.1, 0.09, 1)
    b.inputs['Roughness'].default_value = 0.02
    b.inputs['IOR'].default_value = 1.33
    try:
        b.inputs['Transmission Weight'].default_value = 0.85
    except KeyError:
        pass
    no = _n(nt, 'ShaderNodeTexNoise', 500, -300); _in(no, 'Scale').default_value = 4; _in(no, 'Detail').default_value = 3
    bu = _n(nt, 'ShaderNodeBump', 800, -300); bu.inputs['Strength'].default_value = 0.08
    nt.links.new(no.outputs['Fac'], bu.inputs['Height']); nt.links.new(bu.outputs['Normal'], b.inputs['Normal'])

def acqua_getto():
    """Getti della fontana: acqua trasparente, chiara solo ai bordi (dove la si guarda di striscio: Layer Weight)."""
    m, nt, b, out = nuovo_mat('acqua_getto')
    b.inputs['Base Color'].default_value = (0.86, 0.94, 0.97, 1)
    b.inputs['Roughness'].default_value = 0.03
    b.inputs['IOR'].default_value = 1.33
    try:
        b.inputs['Transmission Weight'].default_value = 0.9
    except KeyError:
        pass
    lw = _n(nt, 'ShaderNodeLayerWeight', 500, -400); lw.inputs['Blend'].default_value = 0.35
    nt.links.new(_intervallo(nt, lw.outputs['Facing'], 0.0, 1.0, 0.2, 0.95, 800, -400), b.inputs['Alpha'])

def acqua_fossato():
    """Acqua ferma del fossato: opaca, verde-bruna, lucida, appena increspata."""
    m, nt, b, out = nuovo_mat('acqua_fossato')
    b.inputs['Base Color'].default_value = (0.03, 0.042, 0.022, 1)
    b.inputs['Roughness'].default_value = 0.06
    b.inputs['IOR'].default_value = 1.33
    no = _n(nt, 'ShaderNodeTexNoise', 500, -300); _in(no, 'Scale').default_value = 0.8; _in(no, 'Detail').default_value = 4
    bu = _n(nt, 'ShaderNodeBump', 800, -300); bu.inputs['Strength'].default_value = 0.05
    nt.links.new(no.outputs['Fac'], bu.inputs['Height']); nt.links.new(bu.outputs['Normal'], b.inputs['Normal'])

def con_erba(m, quota=0.48):
    """Aggiunge chiazze d'erba (tinta verde sulla stessa texture) a un materiale fatto con pbr()."""
    nt = m.node_tree; L = nt.links
    b = next(n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED')
    src = b.inputs['Base Color'].links[0].from_socket
    tc = _n(nt, 'ShaderNodeTexCoord', -900, -900)
    no = _n(nt, 'ShaderNodeTexNoise', -700, -900)
    _in(no, 'Scale').default_value = 0.22; _in(no, 'Detail').default_value = 6
    L.new(tc.outputs['Object'], no.inputs['Vector'])
    mr = _n(nt, 'ShaderNodeMapRange', -500, -900)
    _in(mr, 'From Min', 'VALUE').default_value = quota - 0.04; _in(mr, 'From Max', 'VALUE').default_value = quota + 0.04
    L.new(no.outputs['Fac'], _in(mr, 'Value', 'VALUE'))
    verde = _mix(nt, 300, 500); _in(verde, 'Factor', 'VALUE').default_value = 1.0
    L.new(src, _in(verde, 'A', 'RGBA')); _in(verde, 'B', 'RGBA').default_value = (0.38, 0.62, 0.2, 1)
    mx = _mix(nt, 600, 400, 'MIX')
    L.new(_out(mr, 'Result', 'VALUE'), _in(mx, 'Factor', 'VALUE'))
    L.new(src, _in(mx, 'A', 'RGBA')); L.new(_out(verde, 'Result', 'RGBA'), _in(mx, 'B', 'RGBA'))
    L.new(_out(mx, 'Result', 'RGBA'), b.inputs['Base Color'])

def _base(m):
    """Albero dei nodi, BSDF e presa che oggi arriva al Base Color di un materiale fatto con pbr()."""
    nt = m.node_tree
    b = next(n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED')
    return nt, b, b.inputs['Base Color'].links[0].from_socket

def _intervallo(nt, val, a, b, c=0.0, d=1.0, x=0, y=0):
    mr = _n(nt, 'ShaderNodeMapRange', x, y)
    _in(mr, 'From Min', 'VALUE').default_value = a; _in(mr, 'From Max', 'VALUE').default_value = b
    _in(mr, 'To Min', 'VALUE').default_value = c; _in(mr, 'To Max', 'VALUE').default_value = d
    nt.links.new(val, _in(mr, 'Value', 'VALUE'))
    return _out(mr, 'Result', 'VALUE')

def macchie(m, scala, ca, cb):
    """Variazione di tono a grande scala: spezza la ripetizione della texture sulle superfici ampie."""
    nt, b, src = _base(m); L = nt.links
    tc = _n(nt, 'ShaderNodeTexCoord', -900, 900); no = _n(nt, 'ShaderNodeTexNoise', -700, 900)
    _in(no, 'Scale').default_value = scala; _in(no, 'Detail').default_value = 4
    L.new(tc.outputs['Object'], no.inputs['Vector'])
    cr = _n(nt, 'ShaderNodeValToRGB', -500, 900); el = cr.color_ramp.elements
    el[0].position = 0.35; el[0].color = (*ca, 1); el[1].position = 0.65; el[1].color = (*cb, 1)
    L.new(no.outputs['Fac'], cr.inputs['Fac'])
    mx = _mix(nt, 700, 600); _in(mx, 'Factor', 'VALUE').default_value = 1.0
    L.new(src, _in(mx, 'A', 'RGBA')); L.new(cr.outputs['Color'], _in(mx, 'B', 'RGBA'))
    L.new(_out(mx, 'Result', 'RGBA'), b.inputs['Base Color'])

def intonaco_vecchio(m):
    """Intonaco vissuto, in coordinate di mondo (il web fa lo stesso in citta.js): tono appena variato a grandi macchie,
    sporco e umidita' alla base con il bordo irregolare, colature sotto i davanzali, qualche crepa sottile."""
    nt, b, col = _base(m); L = nt.links
    pos = _n(nt, 'ShaderNodeNewGeometry', -1300, 2600).outputs['Position']
    def rumore(scala, det, x, y):
        no = _n(nt, 'ShaderNodeTexNoise', x, y)
        _in(no, 'Scale').default_value = scala; _in(no, 'Detail').default_value = det
        L.new(pos, no.inputs['Vector'])
        return no.outputs['Fac']
    def calcolo(op, a, bv, x, y):
        mt = _n(nt, 'ShaderNodeMath', x, y); mt.operation = op
        for i, v in enumerate((a, bv)):
            if isinstance(v, float): mt.inputs[i].default_value = v
            elif v is not None: L.new(v, mt.inputs[i])
        return mt.outputs[0]
    # tono: luminosita' e una punta di caldo/freddo a macchie di qualche metro
    hs = _n(nt, 'ShaderNodeHueSaturation', 300, 2600)
    L.new(_intervallo(nt, rumore(0.22, 3, -700, 2600), 0.35, 0.65, 0.92, 1.06, 0, 2600), hs.inputs['Value'])
    L.new(_intervallo(nt, rumore(0.11, 2, -700, 2800), 0.35, 0.65, 0.495, 0.505, 0, 2800), hs.inputs['Hue'])
    L.new(col, hs.inputs['Color']); col = hs.outputs['Color']
    # sporco alla base: fino a 0,8-1,5 m, piu' scuro in basso
    sx = _n(nt, 'ShaderNodeSeparateXYZ', -700, 3000); L.new(pos, sx.inputs[0])
    lim = calcolo('ADD', calcolo('MULTIPLY', rumore(1.3, 3, -700, 3200), 0.7, -500, 3200), 0.8, -300, 3200)
    sp = _intervallo(nt, calcolo('DIVIDE', sx.outputs['Z'], lim, -100, 3000), 0.25, 1.0, 0.6, 0.0, 100, 3000)
    mx = _mix(nt, 500, 2600, 'MIX'); L.new(sp, _in(mx, 'Factor', 'VALUE'))
    L.new(col, _in(mx, 'A', 'RGBA')); _in(mx, 'B', 'RGBA').default_value = (0.16, 0.135, 0.1, 1)
    col = _out(mx, 'Result', 'RGBA')
    # colature sotto i davanzali: occlusione guardando in su lungo il muro (muro libero ~0,5 o piu', sotto una sporgenza
    # molto meno), spezzata in strisce verticali
    ao = _n(nt, 'ShaderNodeAmbientOcclusion', -700, 4300); ao.samples = 6
    _in(ao, 'Distance').default_value = 0.7
    va = _n(nt, 'ShaderNodeVectorMath', -900, 4300); va.operation = 'ADD'; va.inputs[1].default_value = (0.0, 0.0, 2.0)
    L.new(_n(nt, 'ShaderNodeNewGeometry', -1300, 4300).outputs['Normal'], va.inputs[0])
    vn = _n(nt, 'ShaderNodeVectorMath', -800, 4300); vn.operation = 'NORMALIZE'; L.new(va.outputs[0], vn.inputs[0])
    L.new(vn.outputs[0], ao.inputs['Normal'])
    mp = _n(nt, 'ShaderNodeMapping', -900, 4500); mp.inputs['Scale'].default_value = (7.0, 7.0, 0.5)
    L.new(pos, mp.inputs['Vector']); st = _n(nt, 'ShaderNodeTexNoise', -700, 4500)
    _in(st, 'Scale').default_value = 1.0; _in(st, 'Detail').default_value = 3; L.new(mp.outputs[0], st.inputs['Vector'])
    cola = calcolo('MULTIPLY', _intervallo(nt, _out(ao, 'AO'), 0.5, 0.2, 0.0, 0.85, -500, 4300),
                   _intervallo(nt, st.outputs['Fac'], 0.35, 0.6, 0.25, 1.0, -500, 4500), -300, 4300)
    mx = _mix(nt, 600, 2800, 'MIX'); L.new(cola, _in(mx, 'Factor', 'VALUE'))
    L.new(col, _in(mx, 'A', 'RGBA')); _in(mx, 'B', 'RGBA').default_value = (0.2, 0.17, 0.125, 1)
    col = _out(mx, 'Result', 'RGBA')
    # crepe: linee di livello di un rumore, solo dove un secondo rumore lo permette
    linea = _intervallo(nt, calcolo('ABSOLUTE', calcolo('SUBTRACT', rumore(1.4, 2, -700, 3500), 0.5, -500, 3500),
                                    None, -300, 3500), 0.0, 0.012, 1.0, 0.0, -100, 3500)
    dove = _intervallo(nt, rumore(0.3, 2, -700, 3800), 0.6, 0.68, 0.0, 0.6, -100, 3800)
    mx = _mix(nt, 700, 2600); L.new(calcolo('MULTIPLY', linea, dove, 100, 3600), _in(mx, 'Factor', 'VALUE'))
    L.new(col, _in(mx, 'A', 'RGBA')); _in(mx, 'B', 'RGBA').default_value = (0.25, 0.22, 0.19, 1)
    L.new(_out(mx, 'Result', 'RGBA'), b.inputs['Base Color'])

def sporco_base(m):
    """Muri di pietra delle case: sporco e umidita' alla base fino a 0,8-1,5 m con il bordo irregolare (come
    l'intonaco; il web fa lo stesso in citta.js)."""
    nt, b, col = _base(m); L = nt.links
    pos = _n(nt, 'ShaderNodeNewGeometry', -1300, 3000).outputs['Position']
    no = _n(nt, 'ShaderNodeTexNoise', -700, 3200)
    _in(no, 'Scale').default_value = 1.3; _in(no, 'Detail').default_value = 3
    L.new(pos, no.inputs['Vector'])
    mu = _n(nt, 'ShaderNodeMath', -500, 3200); mu.operation = 'MULTIPLY'; mu.inputs[1].default_value = 0.7
    L.new(no.outputs['Fac'], mu.inputs[0])
    ad = _n(nt, 'ShaderNodeMath', -300, 3200); ad.operation = 'ADD'; ad.inputs[1].default_value = 0.8
    L.new(mu.outputs[0], ad.inputs[0])
    sx = _n(nt, 'ShaderNodeSeparateXYZ', -700, 3000); L.new(pos, sx.inputs[0])
    dv = _n(nt, 'ShaderNodeMath', -100, 3000); dv.operation = 'DIVIDE'
    L.new(sx.outputs['Z'], dv.inputs[0]); L.new(ad.outputs[0], dv.inputs[1])
    mx = _mix(nt, 500, 3000, 'MIX')
    L.new(_intervallo(nt, dv.outputs[0], 0.25, 1.0, 0.5, 0.0, 100, 3000), _in(mx, 'Factor', 'VALUE'))
    L.new(col, _in(mx, 'A', 'RGBA')); _in(mx, 'B', 'RGBA').default_value = (0.12, 0.105, 0.08, 1)
    L.new(_out(mx, 'Result', 'RGBA'), b.inputs['Base Color'])

def desatura(m, sat):
    """Riduce la saturazione del colore di base (es. mattoni troppo rossi)."""
    nt, b, src = _base(m)
    hs = _n(nt, 'ShaderNodeHueSaturation', 700, 800); hs.inputs['Saturation'].default_value = sat
    nt.links.new(src, hs.inputs['Color']); nt.links.new(hs.outputs['Color'], b.inputs['Base Color'])

def invecchia(m, fasce=True):
    """Pietra delle mura: fasce di tono orizzontali, colature verticali di pioggia, base scura e umida
    con muschio (coordinate di mondo: vale per mura, torri e porte)."""
    nt, b, col = _base(m); L = nt.links
    ge = _n(nt, 'ShaderNodeNewGeometry', -900, 1500)
    pos = ge.outputs['Position']
    def rumore(sc, scala, det, x, y):
        mp = _n(nt, 'ShaderNodeMapping', x - 200, y); mp.inputs['Scale'].default_value = sc
        L.new(pos, mp.inputs['Vector'])
        no = _n(nt, 'ShaderNodeTexNoise', x, y)
        _in(no, 'Scale').default_value = scala; _in(no, 'Detail').default_value = det
        L.new(mp.outputs[0], no.inputs['Vector'])
        return no.outputs['Fac']
    # fasce di tono: corsi di pietra di cava diversa
    if fasce:
        hs = _n(nt, 'ShaderNodeHueSaturation', 300, 1500)
        L.new(_intervallo(nt, rumore((0.03, 0.03, 0.6), 1.0, 2, -500, 1500), 0.3, 0.7, 0.72, 1.2, 0, 1500), hs.inputs['Value'])
        L.new(_intervallo(nt, rumore((0.05, 0.05, 0.35), 1.0, 2, -500, 1700), 0.3, 0.7, 0.85, 1.1, 0, 1700), hs.inputs['Saturation'])
        L.new(col, hs.inputs['Color']); col = hs.outputs['Color']
    # colature di pioggia: rumore molto allungato in verticale
    f = _intervallo(nt, rumore((1.2, 1.2, 0.05), 2.0, 4, -500, 1900), 0.5, 0.72, 0.0, 0.8, 0, 1900)
    mx = _mix(nt, 500, 1500); L.new(f, _in(mx, 'Factor', 'VALUE'))
    L.new(col, _in(mx, 'A', 'RGBA')); _in(mx, 'B', 'RGBA').default_value = (0.3, 0.28, 0.25, 1)
    col = _out(mx, 'Result', 'RGBA')
    # base umida e muschio
    sx = _n(nt, 'ShaderNodeSeparateXYZ', -500, 2100); L.new(pos, sx.inputs[0])
    umido = _intervallo(nt, sx.outputs['Z'], 0.2, 2.4, 1.0, 0.0, 0, 2100)
    mx = _mix(nt, 700, 1500, 'MIX'); fu = _n(nt, 'ShaderNodeMath', 300, 2100); fu.operation = 'MULTIPLY'
    L.new(umido, fu.inputs[0]); fu.inputs[1].default_value = 0.6
    L.new(fu.outputs[0], _in(mx, 'Factor', 'VALUE'))
    L.new(col, _in(mx, 'A', 'RGBA')); _in(mx, 'B', 'RGBA').default_value = (0.13, 0.12, 0.1, 1)
    col = _out(mx, 'Result', 'RGBA')
    mu = _n(nt, 'ShaderNodeMath', 300, 2300); mu.operation = 'MULTIPLY'
    L.new(umido, mu.inputs[0])
    L.new(_intervallo(nt, rumore((1, 1, 1), 1.6, 6, -500, 2300), 0.42, 0.62, 0.0, 0.9, 0, 2300), mu.inputs[1])
    mx = _mix(nt, 900, 1500, 'MIX'); L.new(mu.outputs[0], _in(mx, 'Factor', 'VALUE'))
    L.new(col, _in(mx, 'A', 'RGBA')); _in(mx, 'B', 'RGBA').default_value = (0.07, 0.1, 0.025, 1)
    L.new(_out(mx, 'Result', 'RGBA'), b.inputs['Base Color'])
    # la base umida e' un po' meno ruvida
    if b.inputs['Roughness'].links:
        r = b.inputs['Roughness'].links[0].from_socket
        sub = _n(nt, 'ShaderNodeMath', 900, 0); sub.operation = 'SUBTRACT'; sub.use_clamp = True
        L.new(r, sub.inputs[0]); L.new(fu.outputs[0], sub.inputs[1])
        L.new(sub.outputs[0], b.inputs['Roughness'])

def crea_materiali():
    pbr('selciato', 'cobblestone_floor_04', tile=2.6, var=0.0, sporco=0.0, rilievo=0.5, normale=1.3)
    # terra battuta: la texture ha albedo ~0,05; la tinta la porta a ~0,2 (ronda, fuori dalle mura)
    # e a ~0,28 per il suolo erboso dentro le mura
    pbr('terra', 'stony_dirt_path', tile=3.0, tinta=(4.3, 4.0, 3.6), var=0.0, sporco=0.0, rilievo=0.4)
    con_erba(pbr('terra_erbosa', 'stony_dirt_path', tile=3.0, tinta=(5.6, 5.6, 5.0), var=0.0, sporco=0.0, rilievo=0.3))
    con_erba(pbr('terra_fossato', 'stony_dirt_path', tile=3.0, tinta=(4.0, 4.0, 3.6), var=0.0, sporco=0.0, rilievo=0.3),
             0.42)
    m = semplice('fieno', (0.8, 0.64, 0.3), 0.9, True, 0.1)      # fieno: giallo paglia chiaro, fibroso
    nt = m.node_tree; b = next(n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED')
    tc = _n(nt, 'ShaderNodeTexCoord', 300, -400); mp = _n(nt, 'ShaderNodeMapping', 450, -400)
    mp.inputs['Scale'].default_value = (1.0, 1.0, 6.0); nt.links.new(tc.outputs['Object'], mp.inputs['Vector'])
    no = _n(nt, 'ShaderNodeTexNoise', 600, -400); _in(no, 'Scale').default_value = 30.0
    _in(no, 'Detail').default_value = 10; nt.links.new(mp.outputs[0], no.inputs['Vector'])
    bu = _n(nt, 'ShaderNodeBump', 800, -400); bu.inputs['Strength'].default_value = 0.7
    nt.links.new(no.outputs['Fac'], bu.inputs['Height']); nt.links.new(bu.outputs['Normal'], b.inputs['Normal'])
    macchie(pbr('prato', 'sparse_grass', tile=2.0, tinta=(0.81, 1.55, 0.6), var=0.0, sporco=0.0, rilievo=0.3),
            0.015, (0.85, 0.85, 0.6), (1.1, 1.25, 0.9))
    invecchia(pbr('pietra_mura', 'stone_wall', tile=2.2, var=0.0, sporco=0.0))
    pbr('coppi_vecchi', 'clay_roof_tiles_02', tile=2.0, tinta=(0.6, 0.48, 0.4), var=0.12, sporco=0.0)
    # pietra rosata: sassi della stessa taglia di stone_wall (~20 cm: 1,4 m per ripetizione) e meno satura
    m = pbr('pietra_blocchi', 'medieval_blocks_02', tile=1.4, tinta=(1.0, 0.95, 0.85))
    desatura(m, 0.62); sporco_base(m)
    sporco_base(pbr('pietra_muro', 'stone_wall', tile=2.2))
    # cantonali, architravi, davanzali e cornici: pietra a grana fine grigio-beige, senza giunti dipinti; ogni concio ha
    # un tono un po' diverso (white_plaster_rough_01 era verde oliva)
    pbr('pietra_cornici', 'granular_concrete', tile=2.0, tinta=(1.69, 1.45, 1.23), var=0.09, normale=0.8, isola=True)
    pbr('pietra_cordoli', 'large_sandstone_blocks', tile=CORDOLI['tile'], tinta=(2.1, 1.85, 1.45), var=0.06,
        sporco=0.15, isola=True)   # cordoli: arenaria da taglio, ogni concio un po' diverso; tinta = ~88%
                                     # del rapporto fra il colore medio del selciato e quello dei blocchi usati (caldo, chiaro)
    m = pbr('mattoni', 'castle_brick_07', tile=1.8, tinta=(0.92, 0.8, 0.7), sporco=0.5)   # bruni, sporchi
    desatura(m, 0.5); invecchia(m, fasce=False)
    # chiesa: conci squadrati di arenaria chiara, corsi di ~43 cm (large_sandstone_blocks aveva una modanatura e bande
    # nere dentro l'immagine, ripetute ogni 4 m); campanile: conci piu' grandi (56 cm) e piu' grigi
    invecchia(pbr('pietra_chiesa', 'sandstone_blocks_05', tile=3.0, tinta=(0.875, 0.84, 0.77), var=0.0,
                  sporco=0.0, rilievo=0.4), fasce=False)
    invecchia(pbr('pietra_campanile', 'medieval_blocks_03', tile=2.8, tinta=(1.06, 1.03, 1.0), var=0.0,
                  sporco=0.0, rilievo=0.4), fasce=False)
    # intonaci: calce, ocra gialla e terra rosa (terre naturali spente nella calce). Colore da una texture neutra e
    # pulita (white_plaster_rough_01 era verde di muffa e i tre colori si somigliavano), superficie tirata a mano da
    # grey_plaster_03 (solo la normale); lo sporco lo mette intonaco_vecchio, solo dove cola l'acqua
    for nome, t in (('intonaco_bianco', (1.08, 1.025, 0.89)), ('intonaco_giallo', (1.01, 0.73, 0.33)),
                    ('intonaco_rosa', (0.99, 0.55, 0.43))):
        intonaco_vecchio(pbr(nome, 'plastered_wall', tex_nor='grey_plaster_03', tile=2.0, tinta=t, sporco=0.0))
    # cupola del forno: argilla cruda con la fuliggine attorno alla bocca (immagine della cupola srotolata, creata da
    # strumenti/crea_texture_legna_forno.py; UV in _uv_cupola)
    pbr('argilla_forno', 'forno_argilla', tile=1.0, tinta=(1.5, 1.42, 1.38), var=0.0, sporco=0.0, rugo=0.15)
    # travi, pali e telai: legno segato vero, venatura lungo il pezzo (_uv_legno), tono diverso per pezzo
    pbr('legno_travi', 'rough_wood', tile=1.0, tinta=(0.72, 0.57, 0.46), var=0.2, isola=True)
    pbr('legno_grezzo', 'rough_wood', tile=1.0, var=0.14, isola=True)
    # legna da ardere (catasta): corteccia sui lati, anelli sulle teste (strumenti/crea_texture_legna_forno.py); _uv_legna
    pbr('legno_corteccia', 'bark_willow_02', tile=1.1, tinta=(0.95, 0.82, 0.7), var=0.16, sporco=0.0, isola=True)
    pbr('legno_anelli', 'legna_anelli', tile=1.0, var=0.12, sporco=0.0, isola=True)
    # insegna della locanda: stesso legno delle travi (rough_wood), piu' chiaro perche' si legga la scritta; pirografia scura e opaca;
    # ferro battuto dell'insegna (braccio, catene, bandelle): grigio scuro con la ruggine appena accennata (la texture
    # rusty_metal desaturata; il 'ferro' del borgo, piu' rugginoso, non cambia). Materiali propri: nel web oscilla
    pbr('insegna_legno', 'rough_wood', tile=1.0, tinta=(1.15, 0.91, 0.73), var=0.04, sporco=0.0)
    m = pbr('insegna_ferro', 'rusty_metal', tile=1.0, tinta=(0.24, 0.24, 0.25), metallo=0.75, sporco=0.0, var=0.03)
    next(n for n in m.node_tree.nodes if n.type == 'HUE_SAT').inputs['Saturation'].default_value = INSEGNA_RUGGINE
    m = semplice('insegna_bruciato', (0.03, 0.018, 0.011), 1.0, False, 0.04)   # legno carbonizzato: opaco
    b = next(n for n in m.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')
    try:
        b.inputs['Specular IOR Level'].default_value = 0.15
    except KeyError:
        pass
    pbr('assi', 'weathered_planks', tile=1.5, var=0.1)
    pbr('assi_fondo', 'weathered_planks', tile=1.5, tinta=(0.86, 0.6, 0.4), var=0.1, sporco=0.0)   # fondi delle botteghe: le stesse tavole, scurite dal fumo
    pbr('siepe', 'siepe_foglie', tile=1.0, var=0.06, sporco=0.0)   # nucleo delle siepi di bosso (immagine di strumenti\\crea_alberi.py)
    pbr('imposte_verdi', 'weathered_planks', tile=1.0, tinta=(0.35, 0.55, 0.38))
    pbr('imposte_rosse', 'weathered_planks', tile=1.0, tinta=(0.78, 0.3, 0.22))
    pbr('imposte_blu', 'weathered_planks', tile=1.0, tinta=(0.32, 0.45, 0.65))
    pbr('coppi', 'clay_roof_tiles_02', tile=2.0, var=0.1, sporco=0.0)
    pbr('ardesia', 'roof_slates_02', tile=2.0, tinta=(0.5, 0.53, 0.58), var=0.1, sporco=0.0)
    pbr('paglia', 'thatch_roof_angled', tile=2.5, tinta=(1.0, 0.82, 0.55), var=0.12, sporco=0.0)
    pbr('tavole', 'weathered_planks', tile=1.5, tinta=(0.8, 0.6, 0.42), var=0.15)   # case di legno del borgo
    pbr('ferro', 'rusty_metal', tile=1.0, tinta=(0.3, 0.28, 0.27), metallo=0.6, sporco=0.0)
    pbr('vimini', 'thatch_roof_angled', tile=0.4, tinta=(0.95, 0.78, 0.5), sporco=0.0)
    pbr('juta', 'juta_trama', tile=0.24, sporco=0.0, var=0.1, normale=1.6,
        tex_nor='fabric_pattern_05')   # tela di juta (strumenti/crea_texture_merci.py)
    pbr('terracotta', None, colore=(0.5, 0.2, 0.1), sporco=0.0)
    semplice('interno_buio', (0.012, 0.01, 0.008), 0.9, False, 0.0)
    m = semplice('foglie', (0.04, 0.1, 0.022), 0.7, True, 0.3)   # chiome: rilievo a ciuffi
    nt = m.node_tree; b = next(n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED')
    tc = _n(nt, 'ShaderNodeTexCoord', 300, -400); vo = _n(nt, 'ShaderNodeTexVoronoi', 500, -400)
    _in(vo, 'Scale').default_value = 9.0
    nt.links.new(tc.outputs['Object'], vo.inputs['Vector'])
    bu = _n(nt, 'ShaderNodeBump', 800, -400); bu.inputs['Strength'].default_value = 0.9
    bu.inputs['Distance'].default_value = 0.08
    nt.links.new(vo.outputs['Distance'], bu.inputs['Height']); nt.links.new(bu.outputs['Normal'], b.inputs['Normal'])
    semplice('fiori_rossi', (0.6, 0.02, 0.03), 0.5)
    semplice('fiori_viola', (0.28, 0.06, 0.42), 0.5)
    semplice('fiori_gialli', (0.85, 0.55, 0.04), 0.5)
    semplice('mela', (0.42, 0.02, 0.02), 0.35)
    semplice('arancia', (0.8, 0.28, 0.02), 0.5)
    semplice('limone', (0.8, 0.65, 0.05), 0.45)
    semplice('cavolo', (0.16, 0.32, 0.07), 0.6)
    semplice('pane', (0.42, 0.22, 0.08), 0.8)
    semplice('formaggio', (0.8, 0.58, 0.2), 0.6)
    semplice('zucca', (0.3, 0.38, 0.13), 0.6)   # zucche a fiasco (lagenarie) degli orti: verde chiaro
    semplice('uva', (0.12, 0.02, 0.1), 0.3)
    semplice('bronzo', (0.4, 0.24, 0.1), 0.35, False, 0.0, metallo=1.0)
    vetro(); acqua(); acqua_getto(); acqua_fossato()
    # fango delle sponde del fossato: la terra del fossato bagnata (sul web la stessa immagine, scurita: citta.js)
    pbr('fango', 'stony_dirt_path', tile=3.0, tinta=(1.7, 1.6, 1.4), var=0.0, sporco=0.0, rilievo=0.3)
    semplice('canne', (0.3, 0.34, 0.12), 0.6, True, 0.22)          # canne del fossato (tono per stelo)
    semplice('canne_spighe', (0.22, 0.12, 0.05), 0.85, True, 0.12)  # spighe a sigaro (tifa)
    # merci dei banchi, sacchi aperti e interno del forno: un'immagine sola a caselle (CELLE_MERCI), creata da
    # strumenti/crea_texture_merci.py; il tono cambia da pezzo a pezzo
    pbr('merci', 'merci_banchi', tile=1.0, var=0.07, sporco=0.0, isola=True)
    pbr('vite', 'vite', tile=1.0, var=0.12, sporco=0.0, isola=True)   # foglie e grappoli della pergola (vite_pergola)
    for n in ('merci_botteghe', 'merci_botteghe_vicino'):   # botteghe di Via Maestra: fondi e insegne / merce (sul sito solo da vicino)
        pbr(n, 'merci_botteghe', tile=1.0, var=0.1, sporco=0.0, isola=True)
    for n in ('merci_pezzi', 'merci_vicino', 'merci_lontano', 'merci_orto', 'merci_orto_lontano'):   # pezzi interi: sempre / solo da vicino / solo da lontano (sito) / piante degli orti (foglie a due facce)
        pbr(n, 'merci_pezzi', tile=1.0, var=0.14, sporco=0.0, isola=True, rugo=0.05)
    m = pbr('brace_forno', 'brace_forno', tile=1.0, var=0.0, sporco=0.0)   # brace del forno: le crepe fanno luce
    b = next(n for n in m.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')
    ti = next(n for n in m.node_tree.nodes if n.type == 'TEX_IMAGE')
    m.node_tree.links.new(ti.outputs['Color'], b.inputs['Emission Color']); b.inputs['Emission Strength'].default_value = 6.0
    m, nt, b, out = nuovo_mat('brace')   # brace della forgia: luce propria
    b.inputs['Base Color'].default_value = (0.9, 0.25, 0.03, 1)
    try:
        b.inputs['Emission Color'].default_value = (1.0, 0.32, 0.05, 1); b.inputs['Emission Strength'].default_value = 30.0
    except KeyError:
        pass
    semplice('cuoio', (0.3, 0.17, 0.08), 0.6, True, 0.2)
    semplice('calce', (0.72, 0.7, 0.62), 0.12, False, 0.03)        # vasche della conceria
    semplice('conciante', (0.16, 0.09, 0.04), 0.06, False, 0.05)
    semplice('tintura_rossa', (0.32, 0.05, 0.03), 0.06, False, 0.05)
    semplice('tintura_ocra', (0.5, 0.3, 0.06), 0.06, False, 0.05)
    tessuto('tenda_bottega', (0.45, 0.04, 0.03), (0.75, 0.68, 0.52))
    pbr('tenda_bottega_tinte', 'tende_botteghe', tile=1.0, var=0.05, sporco=0.0, rugo=0.12)   # tende fuori dalla piazza: un'immagine sola per tutte le tele
    tela_stemma('stendardo')   # teli e scudi con lo stemma del borgo
    tessuto('festone_rosso', (0.5, 0.03, 0.03)); tessuto('festone_ocra', (0.7, 0.45, 0.06))
    tessuto('festone_blu', (0.05, 0.12, 0.35)); tessuto('festone_crema', (0.8, 0.74, 0.6))
    # stemmi: tempera consumata sull'intonaco (la grana e lo sporco della texture), colori poco saturi
    for nome, c in (('stemma_azzurro', (0.24, 0.33, 0.45)), ('stemma_rosso', (0.52, 0.2, 0.15)),
                    ('stemma_oro', (0.68, 0.53, 0.27)), ('stemma_verde', (0.25, 0.35, 0.24)),
                    ('stemma_argento', (0.8, 0.78, 0.72)), ('stemma_nero', (0.13, 0.12, 0.11))):
        pbr(nome, 'white_plaster_rough_01', tile=0.8, tinta=c, sporco=0.5)

TELI = [((0.45, 0.04, 0.03), (0.75, 0.68, 0.52)), ((0.08, 0.22, 0.08), (0.75, 0.68, 0.52)),
        ((0.05, 0.1, 0.3), (0.6, 0.4, 0.08)), ((0.6, 0.38, 0.08), (0.75, 0.68, 0.52)),
        ((0.25, 0.03, 0.05), (0.75, 0.68, 0.52)),
        ((0.08, 0.22, 0.08), (0.6, 0.4, 0.08))]   # verde e ocra (prima crema tinta unita): l'unica coppia nuova in piazza

# ----------------------------------------------------------------------
#  GEOMETRIA DI BASE (bmesh)
# ----------------------------------------------------------------------
DET_ID = {}   # id(bmesh) -> numero progressivo: chiave delle facciate per il controllo delle aperture
def nuovo_bm():
    bm = bmesh.new(); bm.loops.layers.uv.verify(); DET_ID[id(bm)] = len(DET_ID); return bm

CM = [None]   # matrice di lavoro corrente (per costruire le facciate laterali)

def _tr(p, M):
    v = Vector(p)
    if M is None:
        M = CM[0]
    return v if M is None else M @ v

def _P(ax, u, a, v):
    if ax == 'y': return (u, a, v)
    if ax == 'x': return (a, u, v)
    return (u, v, a)

def prism(bm, pts, a0, a1, mi, ax='y', M=None):
    f0 = [bm.verts.new(_tr(_P(ax, u, a0, v), M)) for u, v in pts]
    f1 = [bm.verts.new(_tr(_P(ax, u, a1, v), M)) for u, v in pts]
    fs = [bm.faces.new(f0), bm.faces.new(f1[::-1])]
    n = len(pts)
    for i in range(n):
        j = (i + 1) % n
        fs.append(bm.faces.new((f0[i], f0[j], f1[j], f1[i])))
    for f in fs:
        f.material_index = mi
    return fs

def box(bm, a, b, mi, M=None):
    x0, x1 = sorted((a[0], b[0])); y0, y1 = sorted((a[1], b[1])); z0, z1 = sorted((a[2], b[2]))
    return prism(bm, [(x0, z0), (x1, z0), (x1, z1), (x0, z1)], y0, y1, mi, 'y', M)

def rett(x0, x1, z0, z1):
    return [(x0, z0), (x1, z0), (x1, z1), (x0, z1)]

def arco_pts(x0, x1, z0, z1, seg=12):
    r = (x1 - x0) / 2; xc = (x0 + x1) / 2; zs = z1 - r
    pts = [(x0, z0), (x1, z0), (x1, zs)]
    for i in range(1, seg):
        a = math.pi * i / seg
        pts.append((xc + r * math.cos(a), zs + r * math.sin(a)))
    pts.append((x0, zs))
    return pts

def lathe(bm, prof, seg=16, mi=0, M=None, cap0=True, cap1=True, chiuso=False, liscio=True, fase=0.0):
    anelli = []
    for (r, z) in prof:
        anelli.append([bm.verts.new(_tr((r * math.cos(fase + 2 * math.pi * i / seg),
                                          r * math.sin(fase + 2 * math.pi * i / seg), z), M))
                       for i in range(seg)])
    fs = []
    nr = len(anelli)
    coppie = [(k, k + 1) for k in range(nr - 1)]
    if chiuso:
        coppie.append((nr - 1, 0))
    for a, b in coppie:
        A, B = anelli[a], anelli[b]
        for i in range(seg):
            j = (i + 1) % seg
            fs.append(bm.faces.new((A[i], A[j], B[j], B[i])))
    if not chiuso:
        if cap0: fs.append(bm.faces.new(anelli[0][::-1]))
        if cap1: fs.append(bm.faces.new(anelli[-1]))
    for f in fs:
        f.material_index = mi; f.smooth = liscio
    return fs

def sfera(bm, c, r, mi, M=None, sc=(1, 1, 1), sub=2, rotz=0.0):
    Mm = Matrix.Translation(Vector(c)) @ RZ(rotz) @ Matrix.Diagonal((sc[0], sc[1], sc[2], 1.0))
    if M is None:
        M = CM[0]
    if M is not None:
        Mm = M @ Mm
    res = bmesh.ops.create_icosphere(bm, subdivisions=sub, radius=r, matrix=Mm, calc_uvs=False)
    fs = set()
    for v in res['verts']:
        fs.update(v.link_faces)
    for f in fs:
        f.material_index = mi; f.smooth = True

def oggetto(nome, bm, mats, coll, ricalcola=True):
    if ricalcola:
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    me = bpy.data.meshes.new(nome)
    bm.to_mesh(me); bm.free()
    for n in mats:
        me.materials.append(MAT[n])
    ob = bpy.data.objects.new(nome, me)
    coll.objects.link(ob)
    return ob

def fora(ob, tagli, coll):
    """Sottrae le aperture (finestre, porte, archi) con un booleano esatto."""
    if not tagli:
        return ob
    bmc = nuovo_bm()
    for t in tagli:
        pts, a0, a1, ax, mi = t[:5]
        prism(bmc, pts, a0, a1, mi, ax, t[5] if len(t) > 5 else None)
    bmesh.ops.recalc_face_normals(bmc, faces=bmc.faces[:])
    mc = bpy.data.meshes.new("_taglio"); bmc.to_mesh(mc); bmc.free()
    ct = bpy.data.objects.new("_taglio", mc); coll.objects.link(ct)
    ct.hide_render = True
    mod = ob.modifiers.new("fori", 'BOOLEAN')
    mod.operation = 'DIFFERENCE'; mod.object = ct
    mod.solver = 'EXACT'
    if len(set(t[3] for t in tagli)) > 1:
        mod.use_self = True
    try:
        mod.material_mode = 'INDEX'
    except Exception:
        pass
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
    vecchia = ob.data
    ob.modifiers.clear()
    ob.data = me
    if len(me.materials) == 0:
        for m in vecchia.materials:
            me.materials.append(m)
    bpy.data.meshes.remove(vecchia)
    bpy.data.objects.remove(ct, do_unlink=True); bpy.data.meshes.remove(mc)
    return ob

def unisci(objs, nome):
    objs = [o for o in objs if o is not None]
    if len(objs) > 1:
        with bpy.context.temp_override(active_object=objs[0], object=objs[0],
                                       selected_objects=objs, selected_editable_objects=objs):
            bpy.ops.object.join()
    ob = objs[0]; ob.name = nome; ob.data.name = nome
    return ob

TETTI = {'coppi', 'ardesia', 'paglia', 'coppi_vecchi'}

# legni con la venatura lungo il pezzo (_uv_legno): fascia della texture da usare (in larghezza, m) e larghezza massima
# del pezzo. rough_wood: la parte senza teste di chiodo ne' tacche, i pezzi piu' stretti ci stanno per intero;
# assi (weathered_planks): dentro una sola tavola, solo per i correnti sottili (traverse degli steccati)
LEGNI = {'legno_travi': (0.46, 0.98, 99.0), 'legno_grezzo': (0.46, 0.98, 99.0), 'assi': (0.6, 0.745, 0.13)}
LEGNO_LUNGO = 1.5             # un pezzo e' una trave se e' lungo almeno tanto rispetto alla sua larghezza

def _caso_da_posizione(c, k=0):
    """Numero 0-1 che dipende solo dalla posizione (niente RNG: la sequenza casuale del borgo non cambia)."""
    return math.sin(round(c.x, 2) * 12.9898 + round(c.y, 2) * 78.233 + round(c.z, 2) * 37.719 + k * 4.1414) * 43758.5453 % 1.0

def _uv_legno(bm, uv, nomi):
    """Venatura nel senso della lunghezza: ogni pezzo di legno (isola di facce collegate) ha le UV in metri con la v lungo
    il suo lato piu' lungo e la u di traverso, dentro la fascia di LEGNI; il punto di partenza dipende dalla posizione del
    pezzo. I pezzi tozzi (botti, ruote, ceppi) tengono la proiezione a scatola, spostata."""
    di_legno = [LEGNI.get(n) for n in nomi]
    visti = set()
    for f0 in bm.faces:
        fascia = di_legno[f0.material_index] if f0.material_index < len(di_legno) else None
        if fascia is None or f0 in visti:
            continue
        pezzo = [f0]; visti.add(f0); k = 0
        while k < len(pezzo):
            for v in pezzo[k].verts:
                for g in v.link_faces:
                    if g not in visti and g.material_index == f0.material_index:
                        visti.add(g); pezzo.append(g)
            k += 1
        vs = _in_ordine(v for f in pezzo for v in f.verts)
        c = sum((v.co for v in vs), Vector()) / len(vs)
        lato = max(_in_ordine(e for f in pezzo for e in f.edges), key=lambda e: round(e.calc_length(), 4))
        asse = (lato.verts[1].co - lato.verts[0].co).normalized()
        t = [(v.co - c).dot(asse) for v in vs]; lungo = max(t) - min(t)
        largo = 2 * max(((v.co - c) - asse * q).length for v, q in zip(vs, t))
        dv = _caso_da_posizione(c)
        if largo > fascia[2]:
            continue
        if lungo < LEGNO_LUNGO * largo:
            for f in pezzo:
                for l in f.loops:
                    l[uv].uv = (l[uv].uv.x + _caso_da_posizione(c, 1), l[uv].uv.y + dv)
            continue
        for q, f in enumerate(pezzo):
            tr = f.normal.cross(asse)
            if tr.length < 0.5:   # testata: il piano della faccia
                tr = asse.orthogonal().normalized(); lu = asse.cross(tr)
            else:
                tr.normalize(); lu = asse
            u = [(l.vert.co - c).dot(tr) for l in f.loops]
            libero = max(0.0, fascia[1] - fascia[0] - (max(u) - min(u)))
            u0 = fascia[0] + libero * _caso_da_posizione(c, 2 + q) - min(u)
            for l, x in zip(f.loops, u):
                l[uv].uv = (x + u0, (l.vert.co - c).dot(lu) + dv)

def _uv_legna(bm, uv, nomi):
    """Tronchi della catasta: corteccia avvolta attorno (v lungo il tronco), e su ogni testa uno dei quattro disegni di
    anelli, girato a caso. Tutto dalla posizione del pezzo."""
    nome = lambda f: nomi[f.material_index] if f.material_index < len(nomi) else ''
    visti = set()
    for f0 in bm.faces:
        nm = nome(f0)
        if nm == 'legno_anelli':
            c = f0.calc_center_median(); r = max((v.co - c).length for v in f0.verts)
            q = int(_caso_da_posizione(c) * 4) % 4; g = _caso_da_posizione(c, 1) * 2 * math.pi
            e1 = f0.normal.orthogonal().normalized(); e2 = f0.normal.cross(e1)
            for l in f0.loops:   # il disegno e' tondo e sta dentro l'esagono: negli angoli c'e' la corteccia
                d = l.vert.co - c; a = math.atan2(d.dot(e2), d.dot(e1)) + g; k = 0.245 * d.length / r
                l[uv].uv = (0.25 + 0.5 * (q % 2) + k * math.cos(a), 0.25 + 0.5 * (q // 2) + k * math.sin(a))
        elif nm == 'legno_corteccia' and f0 not in visti:
            pezzo = [f0]; visti.add(f0); k = 0
            while k < len(pezzo):
                for e in pezzo[k].edges:
                    for g in e.link_faces:
                        if g not in visti and g.material_index == f0.material_index:
                            visti.add(g); pezzo.append(g)
                k += 1
            vs = _in_ordine(v for f in pezzo for v in f.verts); c = sum((v.co for v in vs), Vector()) / len(vs)
            lato = max(_in_ordine(e for f in pezzo for e in f.edges), key=lambda e: round(e.calc_length(), 4))
            asse = (lato.verts[1].co - lato.verts[0].co).normalized()
            e1 = asse.orthogonal().normalized(); e2 = asse.cross(e1)
            raggio = sum(((v.co - c) - asse * (v.co - c).dot(asse)).length for v in vs) / len(vs)
            du, dv = _caso_da_posizione(c), _caso_da_posizione(c, 1)
            for f in pezzo:
                m = f.calc_center_median() - c; a0 = math.atan2(m.dot(e2), m.dot(e1))
                for l in f.loops:
                    d = l.vert.co - c; a = math.atan2(d.dot(e2), d.dot(e1))
                    a = a0 + (a - a0 + math.pi) % (2 * math.pi) - math.pi
                    l[uv].uv = (a * raggio + du, d.dot(asse) + dv)

def _uv_cupola(ob, M, raggio, alto):
    """UV della cupola del forno: u = giro (0,5 davanti alla bocca, verso -Y di M), v = dal basamento alla cima."""
    me = ob.data; bm = bmesh.new(); bm.from_mesh(me); uv = bm.loops.layers.uv.verify(); Mi = M.inverted()
    for f in bm.faces:
        if ob.material_slots[f.material_index].name != 'argilla_forno':
            continue
        c = Mi @ f.calc_center_median(); a0 = math.atan2(c.x, -c.y)
        for l in f.loops:
            p = Mi @ l.vert.co; giro = math.hypot(p.x, p.y)
            a = math.atan2(p.x, -p.y) if giro > 1e-4 else a0
            a = a0 + (a - a0 + math.pi) % (2 * math.pi) - math.pi   # niente salto dietro la cupola
            l[uv].uv = (0.5 + a / (2 * math.pi), math.atan2(max(0.0, p.z) / alto, giro / raggio) / (math.pi / 2))
    bm.to_mesh(me); bm.free()

LEGNI_VERI = ('assi', 'tavole', 'imposte_', 'legno_travi', 'legno_grezzo', 'interno_buio')   # facce piane di legno: UV in misura vera anche di sbieco

def uv_finale(ob):
    """UV in metri: proiezione a scatola, e lungo la falda per i tetti."""
    me = ob.data
    bm = bmesh.new(); bm.from_mesh(me); bm.normal_update()
    uv = bm.loops.layers.uv.verify()
    nomi = [(s.material.name if s.material else '') for s in ob.material_slots]
    sua = bm.faces.layers.int.get('uv_sua')   # facce con le UV gia' a posto (sacchi: classe Merce)
    for f in bm.faces:
        if sua is not None and f[sua]:
            continue
        n = f.normal
        nm = nomi[f.material_index] if f.material_index < len(nomi) else ''
        if nm in TETTI and 0.05 < abs(n.z) < 0.985:
            hl = math.hypot(n.x, n.y)
            h = Vector((n.x / hl, n.y / hl, 0))
            ridge = Vector((-h.y, h.x, 0))
            t = Vector((-n.z * h.x, -n.z * h.y, hl))
            for l in f.loops:
                co = l.vert.co; l[uv].uv = (co.dot(ridge), co.dot(t))
        else:
            ax = max(range(3), key=lambda i: abs(n[i]))
            # legni delle case oblique: la proiezione sugli assi li stirava fino al 41%. La faccia si gira sul suo asse
            # piu' vicino (rotazione minima) e poi si proietta: misure vere, venatura sempre dritta
            gira = None
            if abs(n[ax]) < 0.9995 and nm.startswith(LEGNI_VERI):
                e = Vector((0, 0, 0)); e[ax] = 1.0 if n[ax] > 0 else -1.0; gira = n.rotation_difference(e).to_matrix()
            for l in f.loops:
                co = l.vert.co if gira is None else gira @ l.vert.co
                if ax == 0: l[uv].uv = (co.y, co.z)
                elif ax == 1: l[uv].uv = (co.x, co.z)
                else: l[uv].uv = (co.x, co.y)
    if LEGNI.keys() & set(nomi):
        _uv_legno(bm, uv, nomi)
    if 'legno_corteccia' in nomi:
        _uv_legna(bm, uv, nomi)
    if sua is not None:
        bm.faces.layers.int.remove(sua)
    bm.to_mesh(me); bm.free()

def smussa(ob, w=0.015):
    if not SMUSSO:
        return
    m = ob.modifiers.new("smusso", 'BEVEL')
    m.width = w; m.segments = 2; m.limit_method = 'ANGLE'; m.angle_limit = math.radians(35)
    m.use_clamp_overlap = True

# ----------------------------------------------------------------------
#  OCCUPAZIONE DEL SUOLO (strade, lotti riservati, case gia' costruite, mura)
# ----------------------------------------------------------------------
OSTACOLI = []   # (xmin, ymin, xmax, ymax, poligono convesso) delle aree gia' occupate
GRIGLIA = {}    # indice spaziale: cella di CELLA metri -> indici in OSTACOLI
CELLA = 8.0

def _celle(x0, y0, x1, y1):
    for i in range(math.floor(x0 / CELLA), math.floor(x1 / CELLA) + 1):
        for j in range(math.floor(y0 / CELLA), math.floor(y1 / CELLA) + 1):
            yield (i, j)

def occupa(pol):
    xs = [p[0] for p in pol]; ys = [p[1] for p in pol]
    OSTACOLI.append((min(xs), min(ys), max(xs), max(ys), pol))
    for c in _celle(min(xs), min(ys), max(xs), max(ys)):
        GRIGLIA.setdefault(c, []).append(len(OSTACOLI) - 1)

def _vicini(x0, y0, x1, y1):
    visti = set()
    for c in _celle(x0, y0, x1, y1):
        for k in GRIGLIA.get(c, ()):
            if k not in visti:
                visti.add(k); yield OSTACOLI[k]

def occupato(p):
    x, y = p
    for (a0, b0, a1, b1, o) in _vicini(x, y, x, y):
        if a0 <= x <= a1 and b0 <= y <= b1:
            n = len(o)
            cr = [(o[(i + 1) % n][0] - o[i][0]) * (y - o[i][1]) - (o[(i + 1) % n][1] - o[i][1]) * (x - o[i][0])
                  for i in range(n)]
            if all(c >= 0 for c in cr) or all(c <= 0 for c in cr):
                return True
    return False

def rett_mondo(M, x0, y0, x1, y1):
    """Rettangolo in coordinate locali (x0..x1, y0..y1) portato in pianta con la matrice M."""
    return [tuple((M @ Vector((x, y, 0.0))).xy) for (x, y) in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]

def _separati(a, b):
    """Teorema dell'asse separatore per due poligoni convessi."""
    for pol in (a, b):
        n = len(pol)
        for i in range(n):
            (px, py), (qx, qy) = pol[i], pol[(i + 1) % n]
            ax, ay = qy - py, px - qx
            pa = [ax * x + ay * y for x, y in a]; pb = [ax * x + ay * y for x, y in b]
            if max(pa) <= min(pb) or max(pb) <= min(pa):
                return True
    return False

def dentro_poligono(p, pts):
    x, y = p; dentro = False; n = len(pts)
    for k in range(n):
        (x0, y0), (x1, y1) = pts[k], pts[(k + 1) % n]
        if (y0 > y) != (y1 > y) and x < x0 + (y - y0) * (x1 - x0) / (y1 - y0):
            dentro = not dentro
    return dentro

def dentro_mura(p, margine):
    x, y = p; dentro = False; n = len(MURA)
    for k in range(n):
        (x0, y0), (x1, y1) = MURA[k], MURA[(k + 1) % n]
        if (y0 > y) != (y1 > y) and x < x0 + (y - y0) * (x1 - x0) / (y1 - y0):
            dentro = not dentro
        dx, dy = x1 - x0, y1 - y0
        t = max(0.0, min(1.0, ((x - x0) * dx + (y - y0) * dy) / (dx * dx + dy * dy)))
        if math.hypot(x - x0 - t * dx, y - y0 - t * dy) < margine:
            return False
    return dentro

def libero(pol):
    xs = [p[0] for p in pol]; ys = [p[1] for p in pol]
    x0, y0, x1, y1 = min(xs), min(ys), max(xs), max(ys)
    for (a0, b0, a1, b1, o) in _vicini(x0, y0, x1, y1):
        if a0 < x1 and x0 < a1 and b0 < y1 and y0 < b1 and not _separati(pol, o):
            return False
    return all(dentro_mura(p, MARGINE_MURA) for p in pol)

def scosta(punti, d):
    """Polilinea parallela a distanza d sulla sinistra del verso di percorrenza (giunti a spigolo)."""
    P = [Vector((p[0], p[1])) for p in punti]
    perp = lambda v: Vector((-v.y, v.x)).normalized()
    out = []
    for k in range(len(P)):
        if k == 0:
            n = perp(P[1] - P[0])
        elif k == len(P) - 1:
            n = perp(P[-1] - P[-2])
        else:
            n1 = perp(P[k] - P[k - 1]); m = (n1 + perp(P[k + 1] - P[k])).normalized()
            n = m / max(0.5, m.dot(n1))
        out.append(tuple(P[k] + n * d))
    return out

def occupa_strada(punti, larg):
    """Il corridoio della strada (allungato di mezza larghezza ai capi per coprire i giunti)."""
    hw = larg / 2
    for a, b in zip(punti, punti[1:]):
        a = Vector(a); b = Vector(b); e = (b - a).normalized(); n = Vector((-e.y, e.x))
        p0, p1 = a - e * hw, b + e * hw
        occupa([tuple(p0 - n * hw), tuple(p1 - n * hw), tuple(p1 + n * hw), tuple(p0 + n * hw)])

def lotto_libero(M, W, D):
    """Il lotto W x D (coordinate locali della casa) non tocca strade, lotti riservati, case o mura."""
    return libero(rett_mondo(M, 0.15, 0.15, W - 0.15, D + 0.3))

def corsa(M, lim, D):
    """Larghezza massima (fino a lim) di un lotto libero profondo D che parte da M."""
    if lim < 4.2 or not lotto_libero(M, 4.2, D):
        return 0.0
    if lotto_libero(M, lim, D):
        return lim
    a, b = 4.2, lim
    while b - a > 0.1:
        c = (a + b) / 2
        if lotto_libero(M, c, D): a = c
        else: b = c
    return a

# ----------------------------------------------------------------------
#  EDIFICI
# ----------------------------------------------------------------------
MB = ['pietra_blocchi', 'pietra_muro', 'intonaco_bianco', 'intonaco_giallo', 'intonaco_rosa',
      'legno_travi', 'coppi', 'ardesia', 'paglia', 'vetro', 'assi', 'ferro', 'pietra_cornici',
      'imposte_verdi', 'imposte_rosse', 'imposte_blu', 'mattoni', 'foglie', 'fiori_rossi',
      'fiori_viola', 'fiori_gialli', 'interno_buio', 'tenda_bottega', 'stendardo', 'bronzo',
      'juta', 'legno_grezzo', 'pietra_mura', 'coppi_vecchi', 'festone_rosso', 'festone_crema', 'festone_blu',
      'cavolo', 'zucca', 'terra', 'prato', 'tavole', 'pietra_chiesa', 'vimini', 'pane', 'acqua', 'terracotta',
      'brace', 'cuoio', 'calce', 'conciante', 'tintura_rossa', 'tintura_ocra', 'fieno',
      'stemma_azzurro', 'stemma_rosso', 'stemma_oro', 'stemma_verde', 'stemma_argento', 'stemma_nero', 'pietra_campanile',
      'argilla_forno', 'legno_corteccia', 'legno_anelli', 'merci_pezzi', 'siepe']
I = {n: i for i, n in enumerate(MB)}
H0, HF = 3.3, 2.8
FACCIATE = []   # (matrice, larghezza, stile, bottega) per piazzare oggetti davanti alle case
APERTURE = []   # finestre e porte marcate per il controllo finale: (tipo, verso esterno, tassello, facciata)
PORTA_EDIFICIO = {}   # nome dell'edificio -> x della porta d'ingresso sulla facciata (sistema dell'edificio)
INFO_AP = {}    # numero apertura -> (oggetto, centro, verso esterno, z del centro, mezza altezza, mezza larghezza)
CANTONALI = {}  # nome dell'edificio -> colonne di cantonali (spigolo a terra, verso l'interno lungo la facciata, verso
                # esterno, z0, z1), in coordinate di mondo
VICINO_CANTONALE = []   # aperture troppo vicine a un cantonale (conteggio): (origine, tipo, edificio, centro, spostata di m o None se tolta)
ZONE_LIBERE = []        # davanti a porte e botteghe: (edificio, tipo, numero apertura o None, centro a terra sul filo del
                        # muro, verso lungo la facciata, verso esterno, mezza larghezza), in coordinate di mondo
INGRESSI = set()        # numeri (segna_apertura) delle porte d'ingresso: il controllo finale le segnala, non le toglie
INGRESSI_VICINI = {}    # numero -> (edificio, centro, distanza): porte d'ingresso che il controllo trova vicine a un cantonale

def registra_cantonali(nome, M, W, yface, verso, z0, z1, senza=()):
    """Le colonne di cantonali di una facciata (x = 0 e x = W nel sistema dell'edificio), per il controllo; 'senza' =
    spigoli senza cantonali ('sx' = x 0, 'dx' = x W)."""
    R = M.to_3x3(); n = (R @ Vector((0, verso, 0))).normalized(); zw = (M @ Vector((0, 0, 0))).z
    for x, dx in [c for c, lato in (((0.0, 1.0), 'sx'), ((W, -1.0), 'dx')) if lato not in senza]:
        CANTONALI.setdefault(nome, []).append((M @ Vector((x, yface, 0.0)), (R @ Vector((dx, 0, 0))).normalized(), n,
                                               zw + z0, zw + z1))

def ingombro(a, stile, k, verso):
    """Mezza larghezza di un'apertura di aperture() con quello che sporge ai lati sul muro: cornice e davanzale delle
    finestre, soglia (facciata) o architrave (retro) delle porte, tenda delle botteghe (vedi apertura())."""
    tipo, w = a[0], a[2]
    if tipo == 'finestra':
        dav = (stile != 'graticcio' or k == 0) and stile != 'legno'
        return w / 2 + (0.13 if stile == 'intonaco' and k >= 1 else 0.1 if dav else 0.0)
    return w / 2 + {'porta': 0.2 if verso < 0 else 0.15, 'bottega': 0.25}.get(tipo, 0.0)

def lontano_dai_cantonali(ap, W, stile, k, verso, ingresso=None, senza=()):
    """Aperture di una facciata coi cantonali a x = 0 e x = W: chi sta a meno di CANTONALE_LARG + CANTONALE_MARGINE
    da uno spigolo (col suo ingombro) si sposta verso il centro quanto basta; se non ci sta o finirebbe addosso alla
    vicina (10 cm), la bottega si stringe e le altre si tolgono. La porta d'ingresso (indice 'ingresso') non si toglie
    mai: se non ci sta nemmeno al centro si stringe fino a PORTA_MIN, e se non basta ancora si tolgono i cantonali dello
    spigolo piu' vicino. Una bottega che non starebbe fra il cantonale e la porta d'ingresso accanto si allarga verso la
    porta, che si stringe a PORTA_BOTTEGA. 'senza' = spigoli gia' senza cantonali (piani sotto): li' nessun limite.
    Niente numeri casuali: chi chiama costruisce lo stesso le aperture tolte in un bmesh da buttare, cosi' la sequenza
    resta quella di prima (porte e botteghe non estraggono numeri che dipendono dalla larghezza).
    Restituisce (aperture, indici delle tolte, {indice: spostamento in m}, {indice: distanza dallo spigolo prima},
    {indice: (larghezza prima, dopo)}, spigoli da lasciare senza cantonali)."""
    LIM = CANTONALE_LARG + CANTONALE_MARGINE
    lo = 0.05 if 'sx' in senza else LIM   # spigolo senza cantonali: basta non uscire dal muro
    hi = W - (0.05 if 'dx' in senza else LIM)
    out = [list(a) for a in ap]; via = set(); mosse = {}; dist = {}; strette = {}; togli_cant = set()
    x_prima = [a[1] for a in out]; strette_b = set()
    sporge = lambda a: ingombro(a, stile, k, verso) - a[2] / 2   # cornice, soglia o tenda oltre il vano
    for i, a in enumerate(out):
        e = ingombro(a, stile, k, verso)
        if a[1] - e >= lo - 1e-6 and a[1] + e <= hi + 1e-6:
            continue
        dist[i] = min(a[1] - e if 'sx' not in senza else 9.0, W - a[1] - e if 'dx' not in senza else 9.0)
        if a[0] == 'bottega':   # riempie la sua campata: si stringe dal lato del cantonale
            xl, xr = max(a[1] - e, lo), min(a[1] + e, hi); w = xr - xl - 2 * sporge(a)
            if w < BOTTEGA_MIN:
                via.add(i); strette_b.add(i)
            else:
                a[1], a[2] = (xl + xr) / 2, w
            continue
        if 2 * e > hi - lo:
            if i == ingresso:   # la porta d'ingresso non si toglie: si stringe, poi si tolgono i cantonali
                w0 = a[2]; w = max(PORTA_MIN, hi - lo - 2 * sporge(a)); a[2] = w; e = ingombro(a, stile, k, verso)
                if 2 * e <= hi - lo + 1e-6:
                    a[1] = W / 2
                else:   # lontana dallo spigolo opposto a quello piu' vicino; senza cantonali su quello vicino
                    vicino = 'sx' if a[1] < W / 2 else 'dx'
                    togli_cant.add(vicino)
                    a[1] = min(max(hi - e if vicino == 'sx' else lo + e, e + 0.05), W - e - 0.05)
                    if a[1] - e < LIM - 1e-6 and vicino == 'dx' or a[1] + e > W - LIM + 1e-6 and vicino == 'sx':
                        togli_cant.add('dx' if vicino == 'sx' else 'sx')   # facciata troppo stretta: tutti e due
                strette[i] = (w0, w)
            elif a[0] == 'porta':   # porta sul retro: al centro, come prima
                a[1] = W / 2
            else:
                via.add(i)
            continue
        a[1] = min(max(a[1], lo + e), hi - e)
    # bottega tolta perche' stretta e porta d'ingresso accanto: la porta cede spazio (PORTA_BOTTEGA) e la bottega
    # va dal cantonale fino a 10 cm dalla porta
    if ingresso is not None and out[ingresso][0] == 'porta' and out[ingresso][2] > PORTA_BOTTEGA:
        for i in sorted(strette_b):
            a, d_ = out[i], out[ingresso]
            sx = a[1] < d_[1]   # bottega a sinistra della porta
            ed = ingombro(d_, stile, k, verso); lontano = d_[1] + ed if sx else d_[1] - ed   # bordo della porta che resta
            dn = [d_[0], 0.0, PORTA_BOTTEGA] + list(d_[3:]); en = ingombro(dn, stile, k, verso)
            dn[1] = lontano - en if sx else lontano + en
            xl, xr = (lo, dn[1] - en - 0.11) if sx else (dn[1] + en + 0.11, hi)
            w = xr - xl - 2 * sporge(a)
            if w >= BOTTEGA_MIN:
                via.discard(i); a[1], a[2] = (xl + xr) / 2, w
                strette[ingresso] = (d_[2], PORTA_BOTTEGA); d_[1], d_[2] = dn[1], PORTA_BOTTEGA
                strette[i] = (ap[i][2], w)
    for i, a in enumerate(out):
        if abs(a[1] - x_prima[i]) > 1e-6:
            mosse[i] = a[1] - x_prima[i]
    vive = sorted((i for i in range(len(out)) if i not in via), key=lambda i: out[i][1])
    for i, j in zip(vive, vive[1:]):   # spostata addosso alla vicina: si toglie quella spostata (mai la porta)
        if out[j][1] - ingombro(out[j], stile, k, verso) < out[i][1] + ingombro(out[i], stile, k, verso) + 0.1:
            c = [x for x in (j, i) if out[x][0] != 'porta']
            if c:
                via.add(next((x for x in c if x in mosse), c[0]))
    for i in via:
        mosse.pop(i, None); strette.pop(i, None)
    return [tuple(a) for a in out], via, mosse, dist, strette, togli_cant

def segna_apertura(det, n0, tipo, fuori, tassello=None):
    """Le facce create da n0 in poi formano una finestra (o porta): le marca col suo numero per
    controlla_aperture(). 'fuori' = verso esterno nel sistema del lotto (matrice CM[0]); 'tassello' = foro
    scavato col booleano (punti, y del muro, y del fondo, asse, materiale del muro, matrice) da richiudere."""
    lay = det.faces.layers.int.get('apertura') or det.faces.layers.int.new('apertura')
    det.faces.ensure_lookup_table()
    Mc = CM[0] if CM[0] is not None else Matrix.Identity(4)
    fl = (Mc.to_3x3() @ Vector(fuori)).normalized()
    # facciata = stesso bmesh, stessa matrice di lavoro, stesso verso (tutte le finestre di un lato di una casa)
    chiave = (DET_ID.get(id(det)), tuple(round(v, 2) for r in Mc for v in r), tuple(round(c, 2) for c in fl))
    APERTURE.append((tipo, fl, tassello, chiave))
    for i in range(n0, len(det.faces)):
        det.faces[i][lay] = len(APERTURE)

def guscio(nome, costruisci, tagli, coll):
    bm = nuovo_bm(); costruisci(bm)
    ob = oggetto(nome, bm, MB, coll)
    return fora(ob, tagli, coll)

def fioriera(det, x0, x1, zA, Y):
    """Cassetta di fiori appoggiata al muro sotto il davanzale, su due mensole di ferro (prima stava 8 cm
    staccata dal muro, sospesa: dal basso, senza i fiori in vista, sembrava una trave che fluttuava)."""
    box(det, (x0 - 0.04, Y(-0.3), zA - 0.24), (x1 + 0.04, Y(0.0), zA - 0.03), I['assi'])
    for x in (x0 + 0.08, x1 - 0.08):   # mensole: braccio sotto la cassetta e saetta contro il muro
        box(det, (x - 0.015, Y(-0.28), zA - 0.27), (x + 0.015, Y(0.0), zA - 0.24), I['ferro'])
        prism(det, [(Y(0.0), zA - 0.27), (Y(0.0), zA - 0.5), (Y(-0.24), zA - 0.27)],
              x - 0.012, x + 0.012, I['ferro'], 'x')
    fiore = I[rc(['fiori_rossi', 'fiori_viola', 'fiori_gialli', 'fiori_rossi'])]
    cols = [I['foglie']] * 3 + [fiore] * 2
    for _ in range(int((x1 - x0) / 0.06) + 8):
        sfera(det, (rr(x0, x1), Y(rr(-0.28, -0.06)), zA - 0.02 + rr(0, 0.13)), rr(0.045, 0.075), rc(cols), sub=1)
    for _ in range(6):
        sfera(det, (rr(x0, x1), Y(-0.32), zA - 0.12 - rr(0, 0.3)), rr(0.04, 0.06), I['foglie'], sub=1)

def tenda(det, x0, x1, z, Y):
    v = [det.verts.new(p) for p in [(x0, Y(-0.02), z + 0.35), (x1, Y(-0.02), z + 0.35),
                                     (x1, Y(-1.1), z - 0.1), (x0, Y(-1.1), z - 0.1)]]
    f = det.faces.new(v); f.material_index = I['tenda_bottega']
    n = 14; top = []; bot = []
    for i in range(n + 1):
        u = i / n; x = x0 + (x1 - x0) * u
        top.append(det.verts.new((x, Y(-1.1), z - 0.1)))
        bot.append(det.verts.new((x, Y(-1.1), z - 0.3 - 0.06 * abs(math.sin(math.pi * u * 5)))))
    for i in range(n):
        f = det.faces.new((top[i], top[i + 1], bot[i + 1], bot[i])); f.material_index = I['tenda_bottega']
    for x in (x0 + 0.05, x1 - 0.05):
        box(det, (x - 0.015, Y(-0.02), z + 0.08), (x + 0.015, Y(-1.08), z + 0.11), I['ferro'])

def arco_rilievo(det, xc, zs, r0, r1, y0, y1, mi, n=10, M=None):
    """Ghiera ad arco in rilievo (centro xc, imposta zs) tra le profondita' y0 e y1."""
    for i in range(n):
        a0, a1 = math.pi * i / n, math.pi * (i + 1) / n
        prism(det, [(xc + r0 * math.cos(a0), zs + r0 * math.sin(a0)), (xc + r1 * math.cos(a0), zs + r1 * math.sin(a0)),
                    (xc + r1 * math.cos(a1), zs + r1 * math.sin(a1)), (xc + r0 * math.cos(a1), zs + r0 * math.sin(a1))],
              y0, y1, mi, 'y', M)

def bifora(det, tagli, xc, w, zA, zB, Y, mcut):
    """Bifora: due archetti con colonnina e capitello, ghiera esterna, stipiti e davanzale in rilievo."""
    pc = I['pietra_cornici']; x0, x1 = xc - w / 2, xc + w / 2
    r = (w / 2 - 0.15) / 2; zs = zB - r
    for (a, b) in ((x0 + 0.08, xc - 0.07), (xc + 0.07, x1 - 0.08)):
        tagli.append((arco_pts(a, b, zA, zB), Y(-0.4), Y(0.36), 'y', mcut, CM[0]))
        prism(det, arco_pts(a, b, zA, zB), Y(0.2), Y(0.22), I['vetro'])
    Mb = (CM[0] if CM[0] is not None else Matrix.Identity(4)) @ T(xc, Y(0.04), 0)
    lathe(det, [(0.075, zA), (0.055, zA + 0.1), (0.05, zs - 0.13), (0.11, zs - 0.04), (0.11, zs)], 10, pc, Mb)
    R = w / 2; zso = zB + 0.12 - R
    arco_rilievo(det, xc, zso, R, R + 0.14, Y(-0.08), Y(0.0), pc)
    box(det, (x0 - 0.14, Y(-0.08), zA), (x0, Y(0.0), zso), pc)
    box(det, (x1, Y(-0.08), zA), (x1 + 0.14, Y(0.0), zso), pc)
    box(det, (x0 - 0.2, Y(-0.14), zA - 0.14), (x1 + 0.2, Y(0.05), zA), pc)

# stemmi delle famiglie nobili: (disegno, campo, pezza) - uno diverso per palazzo, in ordine casuale (RNG_D)
ARMI = [('fascia', 'stemma_azzurro', 'stemma_argento'), ('partito', 'stemma_rosso', 'stemma_oro'),
        ('capriolo', 'stemma_verde', 'stemma_oro'), ('croce', 'stemma_rosso', 'stemma_argento'),
        ('palato', 'stemma_oro', 'stemma_nero'), ('capriolo', 'stemma_azzurro', 'stemma_argento'),
        ('fascia', 'stemma_nero', 'stemma_oro'), ('croce', 'stemma_verde', 'stemma_argento')]
ARME = [ARMI[0]]   # stemma del palazzo in costruzione
PALAZZI = []       # palazzetti gia' costruiti (per dare a ognuno il suo stemma)

def stemma_nobile(det, xc, zA, zB, Y, arme=None):
    """Stemma di famiglia: scudo dipinto a tempera (consumata) dentro una cornice di pietra a rilievo, pezza
    in leggero rilievo (2 cm), mensola sopra. Disegni: fascia, partito, capriolo, croce, palato."""
    disegno, campo, pezza = arme or ARME[0]
    pc = I['pietra_cornici']; zc = (zA + zB) / 2
    scudo = [(-0.42, zB), (0.42, zB), (0.42, zA + 0.45), (0.0, zA), (-0.42, zA + 0.45)]
    prism(det, [(xc + x * 1.25, zc + (z - zc) * 1.2) for x, z in scudo], Y(-0.1), Y(0.0), pc)   # cornice
    prism(det, [(xc + x, z) for x, z in scudo], Y(-0.13), Y(-0.1), I[campo])
    S = lambda pts: prism(det, [(xc + x, z) for x, z in pts], Y(-0.15), Y(-0.12), I[pezza])
    if disegno == 'fascia':
        S([(-0.42, zc - 0.05), (0.42, zc - 0.05), (0.42, zc + 0.15), (-0.42, zc + 0.15)])
    elif disegno == 'partito':
        S([(0.0, zB), (0.42, zB), (0.42, zA + 0.45), (0.0, zA)])
    elif disegno == 'capriolo':
        a = zc + 0.25
        S([(-0.36, a - 0.5), (0.0, a), (0.36, a - 0.5), (0.36, a - 0.3), (0.0, a + 0.2), (-0.36, a - 0.3)])
    elif disegno == 'croce':
        S([(-0.08, zA + 0.2), (0.08, zA + 0.2), (0.08, zB - 0.06), (-0.08, zB - 0.06)])
        for sg in (-1, 1):
            S([(sg * 0.08, zc + 0.02), (sg * 0.38, zc + 0.02), (sg * 0.38, zc + 0.18), (sg * 0.08, zc + 0.18)])
    elif disegno == 'palato':
        for x, zb0 in ((-0.26, zA + 0.42), (0.0, zA + 0.15), (0.26, zA + 0.42)):
            S([(x - 0.07, zb0), (x + 0.07, zb0), (x + 0.07, zB - 0.06), (x - 0.07, zB - 0.06)])
    box(det, (xc - 0.62, Y(-0.18), zB + 0.12), (xc + 0.62, Y(0.0), zB + 0.26), pc)

# piano del balcone e cima della porta-finestra sopra il pavimento del piano nobile: (normale, sotto il cornicione)
Z_BALCONE = {False: (0.45, 2.4), True: (0.15, 1.85)}
BALCONI = []       # centro di ogni balcone nel mondo (per le anteprime)

def portafinestra(det, tagli, xc, w, zA, zB, yface, verso, mcut):
    """Porta-finestra dietro il balcone: arco a tutto sesto dal pavimento del balcone (soglia di pietra, niente
    davanzale), due ante di legno con zoccolo pieno e vetri sopra, ghiera e stipiti in rilievo come le bifore."""
    Y = lambda d: yface - verso * d
    pc, lg = I['pietra_cornici'], I['legno_travi']
    x0, x1 = xc - w / 2, xc + w / 2; zs = zB - w / 2; zz = zA + 0.8   # imposta dell'arco, cima dello zoccolo
    tagli.append((arco_pts(x0, x1, zA, zB), Y(-0.4), Y(0.36), 'y', mcut, CM[0]))
    prism(det, arco_pts(x0, x1, zz, zB), Y(0.2), Y(0.22), I['vetro'])
    prism(det, rett(x0, x1, zA, zz), Y(0.18), Y(0.22), I['tavole'])
    for (a, b) in ((x0, x0 + 0.07), (xc - 0.035, xc + 0.035), (x1 - 0.07, x1)):   # montanti delle ante
        box(det, (a, Y(0.12), zA), (b, Y(0.2), zs if b < xc - 0.03 or a > xc else zB), lg)
    for z in (zz, zs):   # traversi
        box(det, (x0, Y(0.12), z - 0.035), (x1, Y(0.2), z + 0.035), lg)
    arco_rilievo(det, xc, zs, w / 2 - 0.07, w / 2, Y(0.12), Y(0.2), lg)
    box(det, (x0, Y(-0.02), zA), (x1, Y(0.22), zA + 0.03), pc)   # soglia
    arco_rilievo(det, xc, zs, w / 2, w / 2 + 0.14, Y(-0.08), Y(0.0), pc)
    box(det, (x0 - 0.14, Y(-0.08), zA), (x0, Y(0.0), zs), pc)
    box(det, (x1, Y(-0.08), zA), (x1 + 0.14, Y(0.0), zs), pc)

def balcone(det, xc, w, zp, yface, verso):
    """Balcone di legno del piano nobile, davanti alla porta-finestra: piano di tavole su tre mensole di pietra
    sagomate a gradoni, ringhiera di legno."""
    Y = lambda d: yface - verso * d
    lg, ass, pc = I['legno_travi'], I['assi'], I['pietra_cornici']
    x0, x1 = xc - w / 2 - 0.45, xc + w / 2 + 0.45; p = 0.9
    box(det, (x0, Y(-p), zp - 0.1), (x1, Y(0.0), zp), ass)
    for x in (x0 + 0.25, xc, x1 - 0.25):
        for (dp, za_, zb_) in ((p - 0.04, zp - 0.26, zp - 0.1), (p * 0.66, zp - 0.44, zp - 0.26),
                               (p * 0.36, zp - 0.62, zp - 0.44)):
            box(det, (x - 0.11, Y(-dp), za_), (x + 0.11, Y(0.0), zb_), pc)
    x = x0 + 0.05
    while x < x1 - 0.02:
        box(det, (x, Y(-p + 0.04), zp), (x + 0.05, Y(-p + 0.09), zp + 0.9), lg); x += 0.24
    for yy in (-p + 0.3, -p + 0.55, -p + 0.8):
        for xx in (x0 + 0.02, x1 - 0.07):
            box(det, (xx, Y(yy), zp), (xx + 0.05, Y(yy - 0.05), zp + 0.9), lg)
    box(det, (x0 - 0.03, Y(-p), zp + 0.9), (x1 + 0.03, Y(-p + 0.1), zp + 0.98), lg)
    for xx in (x0 - 0.03, x1 - 0.07):
        box(det, (xx, Y(-p), zp + 0.9), (xx + 0.1, Y(0.0), zp + 0.98), lg)

def aperture(k, W, nw, porta_i, bottega, stile, pal=False):
    xs = [W * (i + 0.5) / nw for i in range(nw)]
    slot = W / nw; res = []
    for i, x in enumerate(xs):
        if pal:   # palazzetto nobile (pal = varianti del palazzo): portale, stemma, bifore ai piani
            if k == 0:
                res.append(('porta', x, 1.8, 0.0, 3.0) if i == porta_i else ('finestra', x, 0.75, 1.3, 2.3))
            elif (k, i) == pal['stemma']:
                res.append(('stemma', x, 1.1, 0.35, 1.7))
            elif k == pal['ultimo']:   # sotto il cornicione (da z0 + 2,0): bifore piu' basse
                res.append(('bifora', x, 1.15, 0.6, 1.8))
            else:
                res.append(('bifora', x, pal['wbif'], 0.85, 2.4))
            continue
        if k == 0:
            if i == porta_i:
                res.append(('porta', x, 1.2, 0.0, 2.7 if stile == 'pietra' else 2.45))
            elif bottega:
                res.append(('bottega', x, min(2.4, slot - 0.7), 0.0, 2.75))
            else:
                res.append(('finestra', x, 0.95, 1.05, 2.25))
        else:
            if stile == 'pietra':
                res.append(('finestra', x, 0.9, 0.9, 2.3))
            else:
                res.append(('finestra', x, 0.82, 0.85, 2.1))
    return res

def apertura(det, tagli, a, z0, yface, verso, k, stile, imp, mcut):
    tipo, xc, w, za, zb = a
    x0, x1 = xc - w / 2, xc + w / 2
    zA, zB = z0 + za, z0 + zb
    Y = lambda d: yface - verso * d
    pc = I['pietra_cornici']; lg = I['legno_travi']
    if tipo == 'stemma':
        stemma_nobile(det, xc, zA, zB, Y, ARME[0]); return
    if tipo == 'bifora':
        bifora(det, tagli, xc, w, zA, zB, Y, mcut); return
    arco = stile == 'pietra' or tipo == 'bottega' or (tipo == 'porta' and stile == 'pietra')
    zbase = zA if zA > 0.01 else -0.2
    pts_t = arco_pts(x0, x1, zbase, zB) if arco else rett(x0, x1, zbase, zB)
    pts = arco_pts(x0, x1, zA, zB) if arco else rett(x0, x1, zA, zB)
    prof = {'finestra': 0.36, 'porta': 0.32, 'bottega': 1.3}[tipo]
    tagli.append((pts_t, Y(-0.4), Y(prof), 'y', mcut, CM[0]))
    if tipo == 'finestra':
        prism(det, pts, Y(0.2), Y(0.22), I['vetro'])
        tb = 0.06
        if not arco:
            box(det, (x0, Y(0.12), zA), (x0 + tb, Y(0.2), zB), lg)
            box(det, (x1 - tb, Y(0.12), zA), (x1, Y(0.2), zB), lg)
            box(det, (x0, Y(0.12), zA), (x1, Y(0.2), zA + tb), lg)
            box(det, (x0, Y(0.12), zB - tb), (x1, Y(0.2), zB), lg)
        box(det, (xc - 0.025, Y(0.15), zA), (xc + 0.025, Y(0.2), zB), lg)
        zs = zB - w / 2 if arco else zA + 0.6 * (zB - zA)
        box(det, (x0, Y(0.15), zs - 0.025), (x1, Y(0.2), zs + 0.025), lg)
        if (stile != 'graticcio' or k == 0) and stile != 'legno':
            box(det, (x0 - 0.1, Y(-0.09), zA - 0.09), (x1 + 0.1, Y(0.05), zA), pc)
        if stile == 'intonaco' and k >= 1:
            fw = 0.13
            box(det, (x0 - fw, Y(-0.03), zA), (x0, Y(0.0), zB + fw), pc)
            box(det, (x1, Y(-0.03), zA), (x1 + fw, Y(0.0), zB + fw), pc)
            box(det, (x0 - fw, Y(-0.03), zB), (x1 + fw, Y(0.0), zB + fw), pc)
        if k >= 1 and not arco:
            p = RNG.random()
            if p < 0.15:
                box(det, (x0, Y(0.02), zA), (xc - 0.005, Y(0.06), zB), I[imp])
                box(det, (xc + 0.005, Y(0.02), zA), (x1, Y(0.06), zB), I[imp])
            elif p < 0.85:
                yo0, yo1 = Y(-0.13), Y(-0.09)
                box(det, (x0 - w / 2 - 0.03, yo0, zA), (x0 - 0.03, yo1, zB), I[imp])
                box(det, (x1 + 0.03, yo0, zA), (x1 + w / 2 + 0.03, yo1, zB), I[imp])
            if p >= 0.15 and RNG.random() < 0.35:
                fioriera(det, x0, x1, zA, Y)
    elif tipo == 'porta':
        ma = rc(['assi', imp])
        if w > 1.6:
            ma = 'tavole'   # portone dei palazzi: legno bruno naturale, mai tinto come le imposte
        prism(det, pts, Y(0.2), Y(0.27), I[ma])
        for zz in (zA + 0.45, zA + 1.9):
            box(det, (x0 + 0.05, Y(0.16), zz), (x1 - 0.05, Y(0.2), zz + 0.07), I['ferro'])
        if verso < 0:
            box(det, (x0 - 0.2, Y(-0.45), 0.0), (x1 + 0.2, Y(0.05), 0.14), pc)
            if RNG.random() < 0.45:   # lanterna a muro
                lx = x1 + 0.35; fe = I['ferro']
                box(det, (lx - 0.02, Y(0.0), 2.95), (lx + 0.02, Y(-0.4), 2.99), fe)
                ML = T(lx, Y(-0.38), 0)
                lathe(det, [(0.06, 2.54), (0.1, 2.6)], 6, fe, ML, liscio=False)
                lathe(det, [(0.09, 2.6), (0.09, 2.8)], 6, I['vetro'], ML, liscio=False)
                lathe(det, [(0.13, 2.8), (0.03, 2.95)], 6, fe, ML, liscio=False)
        if not arco:
            box(det, (x0 - 0.15, Y(-0.05), zB), (x1 + 0.15, Y(0.05), zB + 0.22), pc)
        elif w > 1.6:   # portale nobile: doppia ghiera in rilievo e stipiti
            zs = zB - w / 2
            arco_rilievo(det, xc, zs, w / 2, w / 2 + 0.22, Y(-0.12), Y(0.0), pc)
            arco_rilievo(det, xc, zs, w / 2 + 0.22, w / 2 + 0.42, Y(-0.2), Y(0.0), pc)
            for (a, b) in ((x0 - 0.42, x0), (x1, x1 + 0.42)):
                box(det, (a, Y(-0.16), 0.0), (b, Y(0.0), zs), pc)
    else:  # bottega
        box(det, (x0 - 0.05, Y(1.2), zA), (x1 + 0.05, Y(1.26), zB), I['interno_buio'])
        # il banco entra nel muro da tutte e due le parti: con 8 cm di gioco si vedeva una fessura chiara
        box(det, (x0 - 0.03, Y(0.1), 0.0), (x1 + 0.03, Y(0.55), 0.92), I['assi'])
        box(det, (x0 - 0.03, Y(0.02), 0.92), (x1 + 0.03, Y(0.6), 0.98), lg)
        tenda(det, x0 - 0.25, x1 + 0.25, zB + 0.05, Y)

def montanti(det, L, nw, z0, h, Y):
    """Intonaco dei piani alti: montanti di legno in rilievo vero agli spigoli e fra le campate delle finestre,
    con la trave in testa al piano (prima erano travi dipinte nella texture dell'intonaco giallo)."""
    lg = I['legno_travi']
    for i in range(nw + 1):
        x = L * i / nw
        box(det, (max(0.0, x - 0.09), Y(-0.08), z0), (min(L, x + 0.09), Y(0.0), z0 + h), lg)
    box(det, (0.0, Y(-0.08), z0 + h - 0.18), (L, Y(0.0), z0 + h), lg)

def travi(det, W, z0, h, yface, verso, ap):
    Y = lambda d: yface - verso * d
    lg = I['legno_travi']; y0, y1 = Y(-0.08), Y(0.03)
    B = lambda xa, xb, za, zb: box(det, (xa, y0, za), (xb, y1, zb), lg)
    B(0, W, z0, z0 + 0.22); B(0, W, z0 + h - 0.2, z0 + h)
    B(0, 0.2, z0, z0 + h); B(W - 0.2, W, z0, z0 + h)
    posti = [(0, 0.2), (W - 0.2, W)]; vani = set()
    for (tipo, xc, w, za, zb) in ap:
        x0, x1 = xc - w / 2, xc + w / 2
        B(x0 - 0.16, x0, z0, z0 + h); B(x1, x1 + 0.16, z0, z0 + h)
        posti += [(x0 - 0.16, x0), (x1, x1 + 0.16)]; vani.add((x0, x1))
        B(x0 - 0.16, x1 + 0.16, z0 + za - 0.14, z0 + za)
        B(x0 - 0.16, x1 + 0.16, z0 + zb, z0 + zb + 0.14)
    posti.sort()
    zl, zh = z0 + 0.22, z0 + h - 0.2
    for (a, b), (c, d) in zip(posti, posti[1:]):
        gap = c - b
        if gap < 0.6:
            continue
        if gap > 1.9:
            m = (b + c) / 2
            B(m - 0.08, m + 0.08, zl, zh)
            campate = [(b, m - 0.08), (m + 0.08, c)]
        else:
            campate = [(b, c)]
        for (xa, xb) in campate:
            tb = 0.15
            verso_diag = RNG.random() < 0.5   # estratto anche per i vani: la sequenza casuale (e il borgo) non cambia
            if (xa, xb) in vani:
                continue   # campata fra i montanti di una finestra: niente diagonale davanti al vetro
            if verso_diag:
                pts = [(xa, zl), (xa + tb, zl), (xb, zh), (xb - tb, zh)]
            else:
                pts = [(xb - tb, zl), (xb, zl), (xa + tb, zh), (xa, zh)]
            prism(det, pts, y0, y1, lg)
            if xb - xa > 1.1:
                zm = (zl + zh) / 2
                B(xa, xb, zm - 0.07, zm + 0.07)

def tetto_lato(det, W, yf, D, zt, pend, mt, mw, cornice):
    tp = math.tan(pend); ov = 0.45; ovs = 0.3; th = 0.16; tv = th / math.cos(pend)
    ym = (yf + D) / 2; s = ym - yf; zr = zt + s * tp
    ye, ze = yf - ov, zt - ov * tp
    yb = D + ov
    prism(det, [(ye, ze), (ym, zr), (ym, zr + tv), (ye, ze + tv)], -ovs, W + ovs, I[mt], 'x')
    prism(det, [(ym, zr), (yb, ze), (yb, ze + tv), (ym, zr + tv)], -ovs, W + ovs, I[mt], 'x')
    cz = zr + tv - 0.03
    prism(det, [(ym + 0.12 * math.cos(math.pi * i / 8), cz + 0.12 * math.sin(math.pi * i / 8)) for i in range(9)],
          -ovs, W + ovs, I[mt], 'x')
    for (a0, a1) in ((0.0, 0.3), (W - 0.3, W)):
        prism(det, [(yf, zt), (D, zt), (ym, zr)], a0, a1, I[mw], 'x')
    if cornice:
        box(det, (-0.02, yf - 0.28, zt - 0.22), (W + 0.02, yf + 0.02, zt + 0.02), I['pietra_cornici'])
        box(det, (-0.02, D - 0.02, zt - 0.22), (W + 0.02, D + 0.28, zt + 0.02), I['pietra_cornici'])
    return zr, ym, s

def tetto_fronte(det, W, yf, D, zt, pend, mt, graticcio):
    tp = math.tan(pend); ov = 0.35; ovf = 0.55; th = 0.16; tv = th / math.cos(pend)
    xm = W / 2; zr = zt + xm * tp; ze = zt - ov * tp
    y0, y1 = yf - ovf, D + 0.35
    prism(det, [(-ov, ze), (xm, zr), (xm, zr + tv), (-ov, ze + tv)], y0, y1, I[mt], 'y')
    prism(det, [(xm, zr), (W + ov, ze), (W + ov, ze + tv), (xm, zr + tv)], y0, y1, I[mt], 'y')
    cz = zr + tv - 0.03
    prism(det, [(xm + 0.12 * math.cos(math.pi * i / 8), cz + 0.12 * math.sin(math.pi * i / 8)) for i in range(9)],
          y0, y1, I[mt], 'y')
    if graticcio:
        lg = I['legno_travi']
        prism(det, [(-ov, ze - 0.2), (xm, zr - 0.2), (xm, zr + tv), (-ov, ze + tv)], y0 - 0.04, y0 + 0.03, lg, 'y')
        prism(det, [(xm, zr - 0.2), (W + ov, ze - 0.2), (W + ov, ze + tv), (xm, zr + tv)], y0 - 0.04, y0 + 0.03, lg, 'y')
    return zr

def comignolo(det, x, y, z0, z1):
    box(det, (x - 0.3, y - 0.4, z0), (x + 0.3, y + 0.4, z1), I['mattoni'])
    box(det, (x - 0.38, y - 0.48, z1), (x + 0.38, y + 0.48, z1 + 0.1), I['pietra_cornici'])
    box(det, (x - 0.12, y - 0.12, z1 + 0.1), (x + 0.12, y + 0.12, z1 + 0.35), I['terracotta'] if 'terracotta' in I else I['mattoni'])

def zona_di(p):
    for nome, pts in ZONE:
        if dentro_poligono(p, pts):
            return nome
    return 'misto'

def materiali_casa(stile, Z=None):
    """Muro del piano terra, muro dei piani alti, tetto e pendenza per uno stile; con una zona Z il tetto
    e' quello dominante della zona nell'80% dei casi."""
    if stile == 'pietra':
        mt0 = rc(['pietra_blocchi', 'pietra_muro', 'mattoni']); ms = mt0
        mtet = rc(['coppi', 'ardesia']); pend = math.radians(rr(30, 38))
    elif stile == 'graticcio':
        mt0 = rc(['pietra_muro', 'pietra_blocchi']); ms = rc(['intonaco_bianco', 'intonaco_bianco', 'intonaco_giallo'])
        mtet = rc(['ardesia', 'ardesia', 'coppi', 'paglia']); pend = math.radians(rr(48, 56))
    elif stile == 'legno':
        mt0 = rc(['tavole', 'tavole', 'pietra_muro']); ms = 'tavole'
        mtet = 'paglia'; pend = math.radians(rr(46, 54))
    else:
        mt0 = rc(['pietra_blocchi', 'pietra_muro']); ms = rc(['intonaco_giallo', 'intonaco_rosa', 'intonaco_bianco'])
        mtet = 'coppi'; pend = math.radians(rr(24, 30))
    if Z is not None:
        if RNG.random() < 0.8:
            mtet = Z['tetto']
        else:
            mtet = rc([t for t in ('coppi', 'ardesia', 'coppi_vecchi') if t != Z['tetto']])
        if mtet == 'paglia':
            pend = max(pend, math.radians(46))
    return mt0, ms, mtet, pend

def edificio(nome, W, D, n, stile, tetto, M, coll, retro=True, bottega=False, lati=(False, False), Z=None, porta=None):
    # porta = posto della porta d'ingresso sulla facciata (0 = il primo); None = a caso
    mt0, ms, mtet, pend = materiali_casa(stile, Z)
    imp = rc(['imposte_verdi', 'imposte_rosse', 'imposte_blu', 'assi'])
    CANTONALI.pop(nome, None)   # rifatto da capo: valgono i cantonali di quest'ultima costruzione
    j = 0.32 if stile == 'graticcio' else 0.0
    det = nuovo_bm(); parti = []
    pal = bool(Z and Z.get('palazzo')) and stile == 'pietra'   # palazzetto nobile
    n_rng = n   # i numeri casuali si estraggono come prima (stesso borgo), le varianti vengono da RNG_D
    vp = None
    if pal:   # ogni palazzetto diverso dai vicini: piani, bifore, portale, stemma
        vp = dict(piano_in_piu=RNG_D.random() < 0.45, bifore=RNG_D.choice([-1, 0, 0, 1]),
                  centrale=RNG_D.random() < 0.5, posto_stemma=RNG_D.choice(['portale', 'alto', 'lato']),
                  wbif=round(RNG_D.uniform(1.25, 1.6), 2))
        if not PALAZZI:
            RNG_D.shuffle(ARMI)
        ARME[0] = ARMI[len(PALAZZI) % len(ARMI)]; PALAZZI.append(nome)
        if vp['piano_in_piu']:
            n += 1
    piani = []
    for k in range(n):
        z0 = 0.0 if k == 0 else H0 + (k - 1) * HF
        piani.append((k, z0, H0 if k == 0 else HF, -j * k))
    zt = piani[-1][1] + piani[-1][2]; yft = piani[-1][3]
    nw = max(1, int(W / 2.3))
    porta_i = RNG.randrange(nw)   # estratto anche con la porta fissata: la sequenza casuale non cambia
    if porta is not None:
        porta_i = min(porta, nw - 1)
    pc = I['pietra_cornici']
    balc = None
    if pal:
        tetto = 'lato'
        ib = None
        if n_rng > 1 and RNG.random() < 0.45:
            ib = RNG.randrange(nw)
            if ib != porta_i:
                RNG.randint(1, n_rng - 1)   # era il piano del balcone: ora sempre il piano nobile
            else:
                ib = None
        if vp['bifore'] < 0 and nw > 2 or vp['bifore'] > 0 and W / (nw + 1) >= 2.1:
            nw += vp['bifore']
        porta_i = nw // 2 if vp['centrale'] and nw % 2 == 1 else min(porta_i, nw - 1)
        vp['ultimo'] = n - 1
        vp['stemma'] = {'portale': (1, porta_i), 'alto': (n - 1, nw // 2),
                        'lato': (1, nw - 1 if porta_i < nw / 2 else 0)}[vp['posto_stemma']]
        if ib is not None:
            ib = min(ib, nw - 1)
            if ib != porta_i and (1, ib) != vp['stemma']:
                balc = (1, ib)
    PORTA_EDIFICIO[nome] = W * (porta_i + 0.5) / nw   # come in aperture(): per allinearci cortili e accessori
    senza_cant = {}   # verso della facciata -> spigoli senza cantonali (deciso al piano terra, vale per i piani sopra)
    for (k, z0, h, yf) in piani:
        mw = mt0 if k == 0 else ms
        mcut = pc if mw.startswith('intonaco') else I[mw]
        tagli = []
        facce = [(yf, -1)] + ([(D, 1)] if retro else [])
        for (yface, verso) in facce:
            ap = aperture(k, W, nw, porta_i if verso < 0 else (0 if k == 0 else -1), bottega and verso < 0, stile,
                          vp if pal and verso < 0 else None)
            via = set(); vicine = {}
            ingresso = next((i for i, a in enumerate(ap) if a[0] == 'porta'), None) if k == 0 and verso < 0 else None
            if (stile == 'intonaco') or (k == 0 and stile == 'graticcio'):   # facciata coi cantonali
                ap2, via_, mosse, dist, strette, togli_c = lontano_dai_cantonali(ap, W, stile, k, verso, ingresso,
                                                                               senza_cant.get(verso, set()))
                tocche = via_ | set(mosse) | set(strette)
                if CANTONALI_REGOLA:
                    def esito(i):
                        t = [f"spostata di {mosse[i]:+.2f} m"] if i in mosse else []
                        if i in strette:
                            t.append(f"larga {strette[i][0]:.2f} -> {strette[i][1]:.2f} m")
                        if i == ingresso and togli_c:
                            t.append("cantonali tolti a " + " e ".join(sorted(togli_c)))
                        return (", ".join(t) if i not in via_ else 'tolta') + (f" (era a {dist[i]:.2f} m)" if i in dist else
                                                                               " (fa posto alla bottega)")
                    vicine = {i: esito(i) for i in tocche}
                    ap, via = ap2, via_
                    if togli_c:
                        senza_cant.setdefault(verso, set()).update(togli_c)
                    if ingresso is not None:
                        PORTA_EDIFICIO[nome] = ap[ingresso][1]
                else:
                    vicine = {i: f"lasciata a {dist[i]:.2f} m" for i in tocche if i in dist}
            for ia, a in enumerate(ap):
                n0 = len(det.faces)
                centro = M @ Vector((a[1], yface, z0 + (a[3] + a[4]) / 2))
                if ia in via:   # troppo vicina a un cantonale: costruita a vuoto (stessi numeri casuali) e buttata
                    bm_ = bmesh.new(); bm_.loops.layers.uv.verify()
                    apertura(bm_, [], a, z0, yface, verso, k, stile, imp, mcut); bm_.free()
                    VICINO_CANTONALE.append(('facciata', 'ingresso' if ia == ingresso else a[0], nome, centro, vicine[ia], None))
                    continue
                if balc == (k, ia) and verso < 0 and a[0] == 'bifora':   # al posto della bifora
                    zp, zb = Z_BALCONE[k == vp['ultimo']]
                    portafinestra(det, tagli, a[1], min(a[2], 1.2), z0 + zp, z0 + zb, yface, verso, mcut)
                    balcone(det, a[1], a[2], z0 + zp, yface, verso)
                    BALCONI.append((M @ Vector((a[1], yface, z0 + zp)), M.to_3x3() @ Vector((0, verso, 0))))
                    continue
                apertura(det, tagli, a, z0, yface, verso, k, stile, imp, mcut)
                if a[0] in ('finestra', 'porta'):
                    pts, _, a1, ax, _, Mt = tagli[-1]
                    segna_apertura(det, n0, a[0], (0, verso, 0), (pts, yface, a1, ax, I[mw], Mt))
                    if ia == ingresso:
                        INGRESSI.add(len(APERTURE))
                if a[0] == 'bottega':
                    BOTTEGHE.append((nome, M.copy(), W, a[1], a[2], a[4], -j))
                if k == 0 and a[0] in ('porta', 'bottega'):   # spazio da lasciare libero davanti (liberi_davanti)
                    R3 = M.to_3x3()
                    ZONE_LIBERE.append((nome, a[0], len(APERTURE) if a[0] == 'porta' else None, M @ Vector((a[1], yface, 0.0)),
                                        (R3 @ Vector((1, 0, 0))).normalized(), (R3 @ Vector((0, verso, 0))).normalized(),
                                        a[2] / 2 + (0.1 if a[0] == 'porta' else 0.0)))
                if ia in vicine:
                    VICINO_CANTONALE.append(('facciata', 'ingresso' if ia == ingresso else a[0], nome, centro, vicine[ia],
                                             len(APERTURE) if a[0] in ('finestra', 'porta') else None))
            if stile == 'graticcio' and k >= 1:
                travi(det, W, z0, h, yface, verso, ap)
            Y = lambda d, yface=yface, verso=verso: yface - verso * d
            if stile in ('pietra', 'intonaco') and k >= 1:
                box(det, (-0.02, Y(-0.1), z0 - 0.06), (W + 0.02, Y(0.02), z0 + 0.12), pc)
            if stile == 'intonaco' and k >= 1:
                montanti(det, W, nw, z0, h, Y)
            if stile == 'legno':   # pali d'angolo e trave di piano
                for (xa, xb) in ((0.0, 0.18), (W - 0.18, W)):
                    box(det, (xa, Y(-0.06), z0), (xb, Y(0.0), z0 + h), I['legno_travi'])
                box(det, (0.0, Y(-0.06), z0 + h - 0.18), (W, Y(0.0), z0 + h), I['legno_travi'])
            if (stile == 'intonaco') or (k == 0 and stile == 'graticcio'):
                sz = senza_cant.get(verso, set()) if CANTONALI_REGOLA else set()
                registra_cantonali(nome, M, W, yface, verso, z0, z0 + h, sz)
                z = z0; alt = 0
                while z < z0 + h - 0.05:
                    wq = 0.42 if alt % 2 == 0 else 0.26
                    zz = min(z + 0.3, z0 + h)
                    if 'sx' not in sz:
                        box(det, (0, Y(-0.035), z), (wq, Y(0.0), zz), pc)
                    if 'dx' not in sz:
                        box(det, (W - wq, Y(-0.035), z), (W, Y(0.0), zz), pc)
                    z += 0.32; alt += 1
        # facciate laterali esposte (case d'angolo o accanto a un vicolo)
        for li, lato in enumerate(('sx', 'dx')):
            if not lati[li]:
                continue
            Ls = D - yf
            CM[0] = (RZ(-math.pi / 2) @ T(-D, 0, 0)) if lato == 'sx' else (T(W, 0, 0) @ RZ(math.pi / 2) @ T(yf, 0, 0))
            try:
                aps = aperture(k, Ls, max(1, int(Ls / 2.6)), -1, False, stile)
                for a in aps:
                    n0 = len(det.faces)
                    apertura(det, tagli, a, z0, 0.0, -1, k, stile, imp, mcut)
                    if a[0] in ('finestra', 'porta'):
                        pts, _, a1, ax, _, Mt = tagli[-1]
                        segna_apertura(det, n0, a[0], (0, -1, 0), (pts, 0.0, a1, ax, I[mw], Mt))
                if stile == 'graticcio' and k >= 1:
                    travi(det, Ls, z0, h, 0.0, -1, aps)
                if stile == 'intonaco' and k >= 1:
                    montanti(det, Ls, max(1, int(Ls / 2.6)), z0, h, lambda d: d)
            finally:
                CM[0] = None
        sh = guscio(f"{nome}_p{k}",
                    lambda bm, z0=z0, h=h, yf=yf, mw=mw: box(bm, (0, yf, z0), (W, D, z0 + h), I[mw]),
                    tagli, coll)
        parti.append(sh)
        if j > 0 and k >= 1:
            yprev = piani[k - 1][3]
            x = 0.35
            while x < W - 0.3:
                box(det, (x - 0.07, yf + 0.02, z0 - 0.16), (x + 0.07, yprev + 0.05, z0), I['legno_travi'])
                x += 0.55
    # --- tetto ---
    if tetto == 'lato':
        zr, ym, s = tetto_lato(det, W, yft, D, zt, pend, mtet, ms, stile in ('pietra', 'intonaco'))
        if pal:   # cornicione su mensole, davanti e dietro
            for (yy, v) in ((yft, -1), (D, 1)):
                x = 0.35
                while x < W - 0.2:
                    y0, y1 = sorted((yy, yy + v * 0.38))
                    box(det, (x - 0.09, y0, zt - 0.62), (x + 0.09, y1, zt - 0.22), pc); x += 0.7
                y0, y1 = sorted((yy, yy + v * 0.14))
                box(det, (-0.02, y0, zt - 0.8), (W + 0.02, y1, zt - 0.62), pc)
        if RNG.random() < 0.7:
            cx = rr(0.25, 0.75) * W; cy = ym + s * 0.35 * rc([-1, 1])
            comignolo(det, cx, cy, zt, zr + 0.9)
    else:
        zr = tetto_fronte(det, W, yft, D, zt, pend, mtet, stile in ('graticcio', 'legno'))
        xm = W / 2
        tg = []
        fin = (zr - zt) > 2.3
        if fin:
            ap = ('finestra', xm, 0.75, 0.7, 1.7)
            mcut = pc if ms.startswith('intonaco') else I[ms]
            n0 = len(det.faces)
            apertura(det, tg, ap, zt, yft, -1, 2, stile, imp, mcut)
            pts, _, a1, ax, _, Mt = tg[-1]
            segna_apertura(det, n0, 'finestra', (0, -1, 0), (pts, yft, a1, ax, I[ms], Mt))
        sh = guscio(f"{nome}_frontone",
                    lambda bm: prism(bm, [(0, zt), (W, zt), (xm, zr)], yft, yft + 0.3, I[ms], 'y'), tg, coll)
        parti.append(sh)
        prism(det, [(0, zt), (W, zt), (xm, zr)], D - 0.3, D, I[ms], 'y')
        if stile == 'graticcio':
            lg = I['legno_travi']; y0, y1 = yft - 0.05, yft + 0.03
            prism(det, [(0, zt), (0.3, zt), (xm, zr - 0.3), (xm, zr)], y0, y1, lg, 'y')
            prism(det, [(W - 0.3, zt), (W, zt), (xm, zr), (xm, zr - 0.3)], y0, y1, lg, 'y')
            if fin:
                box(det, (xm - 0.55, y0, zt), (xm - 0.39, y1, zt + 1.84), lg)
                box(det, (xm + 0.39, y0, zt), (xm + 0.55, y1, zt + 1.84), lg)
                box(det, (xm - 0.55, y0, zt + 1.7), (xm + 0.55, y1, zt + 1.84), lg)
                box(det, (xm - 0.55, y0, zt + 0.56), (xm + 0.55, y1, zt + 0.7), lg)
                if zr - 0.3 > zt + 1.9:
                    box(det, (xm - 0.08, y0, zt + 1.84), (xm + 0.08, y1, zr - 0.25), lg)
            else:
                box(det, (xm - 0.08, y0, zt), (xm + 0.08, y1, zr - 0.25), lg)
        if RNG.random() < 0.6:
            comignolo(det, xm + xm * 0.45 * rc([-1, 1]), rr(yft + 1.5, D - 1.5), zt, zr + 0.6)
    parti.append(oggetto(f"{nome}_det", det, MB, coll))
    ob = unisci(parti, nome)
    uv_finale(ob)
    ob.matrix_world = M
    smussa(ob)
    FACCIATE.append((M, W, stile, bottega, n))
    return ob

def scegli_stile(Z=None):
    p = RNG.random()
    if Z is None:
        if p < 0.5: return 'graticcio', ('fronte' if RNG.random() < 0.6 else 'lato')
        if p < 0.8: return 'intonaco', ('lato' if RNG.random() < 0.85 else 'fronte')
        return 'pietra', ('lato' if RNG.random() < 0.7 else 'fronte')
    for stile, w in Z['stili']:
        p -= w
        if p < 0:
            break
    if stile in ('graticcio', 'legno'): return stile, ('fronte' if RNG.random() < 0.6 else 'lato')
    if stile == 'intonaco': return stile, ('lato' if RNG.random() < 0.85 else 'fronte')
    return stile, ('lato' if RNG.random() < 0.7 else 'fronte')

def fila(prefisso, punti, coll, prof=(8.0, 10.0), piani=(2, 3), retro=True, botteghe=0.0, buchi=(),
         interno=None, vicolo=0.0, per_zona=False, fronte=0.0, accessori=None):
    """Case lungo una polilinea: facciata a destra del verso di percorrenza, profondita' a sinistra.
    I tratti occupati (strade, lotti riservati, altre case, fascia delle mura) restano liberi;
    'buchi' = intervalli di ascissa curvilinea da lasciare comunque vuoti.
    Con 'interno' (vedi Interno) costruisce case semplici e lastrica davanti un vicolo largo 'vicolo'.
    Con 'per_zona' larghezze, piani, botteghe, stili e tetti seguono STILI_ZONA della zona del lotto;
    'fronte' = spazio libero davanti alla facciata (per le tettoie, messe in 'accessori')."""
    i = 0; s0 = 0.0
    for a, b in zip(punti, punti[1:]):
        a = Vector((a[0], a[1], 0)); e = Vector((b[0], b[1], 0)) - a
        L = e.length; e.normalize()
        R = Matrix.Translation(a) @ RZ(math.atan2(e.y, e.x))
        s = 0.0; dopo_buco = True
        while L - s >= 4.2:
            dentro = [bc for bc in buchi if bc[0] - 0.01 <= s0 + s < bc[1]]
            if dentro:
                s = dentro[0][1] - s0; dopo_buco = True; continue
            M = R @ T(s, 0, 0)
            Z = STILI_ZONA.get(zona_di(tuple((M @ Vector((3.0, 4.0, 0.0))).xy))) if per_zona else None
            wmax = Z['larg'][1] + 1.0 if Z else 8.5
            cap = wmax + 3.5
            lim = min([L - s, cap] + [bc[0] - s0 - s for bc in buchi if bc[0] > s0 + s])
            spazio = corsa(M, lim, 5.0)
            if spazio < 4.2:
                s += 0.5; dopo_buco = True; continue
            W = rr(*Z['larg']) if Z else rr(5.2, 7.6)
            if spazio - W < 4.2:
                W = spazio if spazio <= wmax else spazio / 2
            fine = W > spazio - 0.05 and spazio < cap - 0.05
            pr = Z['prof'] if (Z and interno is None) else prof
            D = rr(pr[0], pr[1])
            if not lotto_libero(M, W, D):   # dietro c'e' qualcosa: casa meno profonda
                d0, d1 = 5.0, D
                while d1 - d0 > 0.1:
                    c = (d0 + d1) / 2
                    if lotto_libero(M, W, c): d0 = c
                    else: d1 = c
                D = d0
            lati = (dopo_buco, fine); dopo_buco = False
            if interno is None:
                stile, tetto = scegli_stile(Z)
                pi = Z['piani'] if Z else piani
                n = RNG.randint(pi[0], pi[1])
                edificio(f"{prefisso}_{i:02d}", W, D, n, stile, tetto, M, coll, retro=retro,
                         bottega=RNG.random() < (Z['botteghe'] if Z else botteghe), lati=lati, Z=Z)
                if Z and accessori and fronte >= 1.0 and RNG.random() < Z.get('tettoie', 0.0):
                    accessori.tettoia(W, min(1.5, fronte), M)
            else:
                pi = Z['piani_int'] if Z else piani
                interno.casa(W, D, RNG.randint(pi[0], pi[1]), M, vicolo, Z)
            occupa(rett_mondo(M, 0, 0, W, D))
            s += W; i += 1
        s0 += L

def linee_prima_fila():
    """Le quattro file che si affacciano sulla piazza: nome, polilinea, parametri."""
    PX, PY, EXT = PIAZZA_X, PIAZZA_Y, 9.0
    return [("Casa_S", [(PX + EXT, -PY), (-(PX + EXT), -PY)], dict(piani=(2, 3), botteghe=0.45)),
            ("Casa_N", [(-(PX + EXT), PY), (PX + EXT, PY)], dict(piani=(2, 4), botteghe=0.45)),
            ("Casa_E", [(PX, PY), (PX, -PY)], dict(piani=(2, 3), botteghe=0.45)),
            ("Casa_O", [(-PX, -PY), (-PX, PY)], dict(piani=(2, 3), botteghe=0.3))]

# ----------------------------------------------------------------------
#  INTERNO DEGLI ISOLATI (case sul retro, cortili, rimesse, vicoli)
#  Costruzioni semplici: aperture finte (niente booleani), raccolte in pochi oggetti.
# ----------------------------------------------------------------------
def facce_casa(W, D):
    """(lunghezza, matrice) delle quattro facciate: x lungo la facciata, -y verso l'esterno."""
    return [(W, Matrix.Identity(4)), (W, T(W, D, 0) @ RZ(math.pi)),
            (D, RZ(-math.pi / 2) @ T(-D, 0, 0)), (D, T(W, 0, 0) @ RZ(math.pi / 2))]

def finestra_finta(det, xc, w, zA, zB, imp, stile='pietra'):
    """Finestra delle case interne (muro pieno, senza booleano): mazzette e architrave in rilievo fanno da
    strombo, vetro scuro a filo del muro con telaio e croce di legno come quelle delle vie, davanzale;
    imposte aperte contro le mazzette."""
    x0, x1 = xc - w / 2, xc + w / 2
    lg = I['legno_travi']
    mz = lg if stile in ('graticcio', 'legno') else I['pietra_cornici']
    sp, lm = 0.11, 0.12   # sporgenza e larghezza di mazzette e architrave
    box(det, (x0 - lm, -sp, zA), (x0, 0.0, zB), mz)
    box(det, (x1, -sp, zA), (x1 + lm, 0.0, zB), mz)
    box(det, (x0 - lm, -sp, zB), (x1 + lm, 0.0, zB + 0.14), mz)
    box(det, (x0 - lm - 0.04, -sp - 0.06, zA - 0.09), (x1 + lm + 0.04, 0.0, zA), I['pietra_cornici'])
    box(det, (x0, -0.012, zA), (x1, -0.002, zB), I['vetro'])
    tb = 0.055
    for (a, b, c, d) in ((x0, x0 + tb, zA, zB), (x1 - tb, x1, zA, zB), (x0, x1, zA, zA + tb), (x0, x1, zB - tb, zB)):
        box(det, (a, -0.06, c), (b, -0.002, d), lg)
    box(det, (xc - 0.025, -0.045, zA), (xc + 0.025, -0.002, zB), lg)   # croce
    zs = zA + 0.6 * (zB - zA)
    box(det, (x0, -0.045, zs - 0.025), (x1, -0.002, zs + 0.025), lg)
    if imp:
        box(det, (x0 - lm - w / 2 - 0.02, -sp - 0.04, zA), (x0 - lm - 0.02, -sp, zB), I[imp])
        box(det, (x1 + lm + 0.02, -sp - 0.04, zA), (x1 + lm + w / 2 + 0.02, -sp, zB), I[imp])

def travi_interne(det, L, nw, n, zt):
    """Graticcio delle case interne in rilievo vero (10 cm): dormienti ai piani, montanti agli spigoli e ai lati
    delle finestre, saette (8 cm) nelle campate. Il verso delle saette viene da RNG_D: il borgo non cambia."""
    lg = I['legno_travi']; sp = 0.10
    B = lambda x0, x1, z0, z1, d=sp: box(det, (x0, -d, z0), (x1, 0.0, z1), lg)
    posti = [(-sp, 0.2), (L - 0.2, L)]   # il montante d'angolo sinistro copre lo spigolo
    for i in range(nw):
        xc = L * (i + 0.5) / nw
        posti += [(xc - 0.375 - 0.15, xc - 0.375 - 0.01), (xc + 0.375 + 0.01, xc + 0.375 + 0.15)]
    posti.sort()
    for (a, b) in posti:
        B(a, b, H0, zt)
    for k in range(1, n):
        z0 = H0 + (k - 1) * HF
        zh = (z0 + HF if k < n - 1 else zt) - 0.11
        B(-sp, L, z0 - 0.1, z0 + 0.12)
        zl = z0 + 0.12
        for (a, b), (c, d) in zip(posti, posti[1:]):
            gap = c - b
            if gap < 0.6 or any(abs(b - (L * (i + 0.5) / nw - 0.375 - 0.01)) < 1e-6 for i in range(nw)):
                continue   # campata della finestra
            campate = [(b, c)]
            if gap > 1.9:
                m = (b + c) / 2; B(m - 0.08, m + 0.08, zl, zh)
                campate = [(b, m - 0.08), (m + 0.08, c)]
            for (xa, xb) in campate:
                tb = 0.15
                if RNG_D.random() < 0.5:
                    pts = [(xa, zl), (xa + tb, zl), (xb, zh), (xb - tb, zh)]
                else:
                    pts = [(xb - tb, zl), (xb, zl), (xa + tb, zh), (xa, zh)]
                prism(det, pts, -0.08, 0.0, lg)
                if xb - xa > 1.1:
                    zm = (zl + zh) / 2; B(xa, xb, zm - 0.07, zm + 0.07, 0.08)
    B(-sp, L, zt - 0.22, zt)

def casa_semplice(det, W, D, n, M, Z=None, porta_extra=None):
    """Casa dell'interno: stesse masse e tetti delle case sulle strade, dettagli ridotti. porta_extra = (facciata,
    posto): una porta in piu' al piano terra al posto della finestra (PORTE_VICOLI), senza numeri casuali in piu'."""
    stile, tetto = scegli_stile(Z)
    mt0, ms, mtet, pend = materiali_casa(stile, Z)
    imp = rc(['imposte_verdi', 'imposte_rosse', 'imposte_blu', 'assi', None])
    if W > D * 1.1:
        tetto = 'lato'
    elif D > W * 1.1 and RNG.random() < 0.75:
        tetto = 'fronte'
    zt = H0 + (n - 1) * HF
    CM[0] = M
    try:
        box(det, (0, 0, 0), (W, D, H0), I[mt0])
        if n > 1:
            box(det, (0, 0, H0), (W, D, zt), I[ms])
        for f, (L, Mf) in enumerate(facce_casa(W, D)):
            CM[0] = M @ Mf
            nw = max(1, int(L / 2.6))
            porta_i = RNG.randrange(nw) if f == 0 else -1
            for k in range(n):
                z0 = 0.0 if k == 0 else H0 + (k - 1) * HF
                for i in range(nw):
                    xc = L * (i + 0.5) / nw; n0 = len(det.faces)
                    if k == 0 and (i == porta_i or (f, i) == porta_extra):
                        box(det, (xc - 0.55, -0.04, 0.0), (xc + 0.55, 0.0, 2.2), I['assi'])
                        box(det, (xc - 0.7, -0.1, 2.2), (xc + 0.7, 0.0, 2.38), I['pietra_cornici'])
                        segna_apertura(det, n0, 'porta', (0, -1, 0))
                    elif k == 0:
                        finestra_finta(det, xc, 0.7, 1.1, 2.0, None, stile)
                        segna_apertura(det, n0, 'finestra', (0, -1, 0))
                    else:
                        finestra_finta(det, xc, 0.75, z0 + 0.85, z0 + 2.0, imp if f < 2 else None, stile)
                        segna_apertura(det, n0, 'finestra', (0, -1, 0))
            if stile == 'graticcio' and n > 1:
                travi_interne(det, L, nw, n, zt)
            elif n > 1 and stile in ('pietra', 'intonaco'):
                box(det, (-0.02, -0.08, H0 - 0.05), (L + 0.02, 0.0, H0 + 0.1), I['pietra_cornici'])
                if stile == 'intonaco':
                    montanti(det, L, nw, H0, zt - H0, lambda d: d)
            elif stile == 'legno':
                for x in (0.0, L - 0.18):
                    box(det, (x, -0.05, 0.0), (x + 0.18, 0.0, zt), I['legno_travi'])
        CM[0] = M
        if tetto == 'lato':
            zr, ym, s = tetto_lato(det, W, 0.0, D, zt, pend, mtet, ms, stile in ('pietra', 'intonaco'))
            if RNG.random() < 0.5:
                comignolo(det, rr(0.25, 0.75) * W, ym + s * 0.35 * rc([-1, 1]), zt, zr + 0.9)
        else:
            zr = tetto_fronte(det, W, 0.0, D, zt, pend, mtet, stile in ('graticcio', 'legno'))
            for (y0, y1) in ((0.0, 0.3), (D - 0.3, D)):
                prism(det, [(0, zt), (W, zt), (W / 2, zr)], y0, y1, I[ms], 'y')
            if RNG.random() < 0.5:
                comignolo(det, W / 2 + W * 0.22 * rc([-1, 1]), rr(1.5, max(1.6, D - 1.5)), zt, zr + 0.6)
    finally:
        CM[0] = None

def catasta(det, x0, x1, y0, y1, h, M):
    """Catasta di tronchi distesi lungo x: corteccia sui lati, legno segato con gli anelli sulle due teste."""
    r = 0.09
    for riga in range(int(h / (2 * r))):
        for c in range(int((y1 - y0) / (2 * r))):
            y = y0 + r + c * 2 * r + (r if riga % 2 else 0) * 0.5
            fs = lathe(det, [(r * rr(0.8, 1.1), x0 + rr(0, 0.08)), (r, x1 - rr(0, 0.08))], 6, I['legno_corteccia'],
                       M @ T(0, y, r + riga * 2 * r * 0.9) @ RY(math.pi / 2), liscio=False)
            for f in fs[-2:]:
                f.material_index = I['legno_anelli']

RIMESSE = []   # (matrice, larghezza, profondita') delle rimesse, per controlli e punti di vista

SCALE = []     # scale del borgo (registra_scala): il controllo dei percorsi misura lo spazio davanti al primo gradino

def registra_scala(nome, M, piede, verso, larg):
    """Registra una scala per il controllo dei percorsi (Percorsi.controlla_scale). piede = punto medio dello spigolo
    esterno del primo gradino, verso = direzione di salita, entrambi nel sistema di M (None = mondo); larg = larghezza
    della rampa. Nessun numero casuale."""
    M = M if M is not None else Matrix.Identity(4)
    p = M @ Vector((piede[0], piede[1], 0.0)); v = M.to_3x3() @ Vector((verso[0], verso[1], 0.0)); v.z = 0.0
    v.normalize()
    SCALE.append(dict(nome=nome, piede=(p.x, p.y), verso=(v.x, v.y), larg=larg))

def porta_rimessa(det, L, h):
    """Porta di tavole (o portone, se il lato e' largo) al centro di un lato della rimessa, nel sistema della
    facciata (x lungo il lato, -y verso fuori): telaio di travi, bandelle di ferro."""
    wd, hd = (min(1.8, L - 0.8), min(2.1, h - 0.2)) if L >= 2.6 else (0.9, min(1.9, h - 0.2))
    x0, x1 = L / 2 - wd / 2, L / 2 + wd / 2; lg = I['legno_travi']
    box(det, (x0, -0.05, 0.0), (x1, 0.0, hd), I['tavole'])
    box(det, (x0 - 0.1, -0.08, 0.0), (x0, 0.0, hd), lg)
    box(det, (x1, -0.08, 0.0), (x1 + 0.1, 0.0, hd), lg)
    box(det, (x0 - 0.1, -0.08, hd), (x1 + 0.1, 0.0, hd + 0.12), lg)
    for z in (0.4, hd - 0.45):
        box(det, (x0 + 0.05, -0.065, z), (x1 - 0.05, -0.05, z + 0.06), I['ferro'])

def rimessa(det, W, D, M):
    """Rimessa a un piano: tetto di paglia spesso a una falda, portico davanti con il portone, una porta su
    ogni altro lato (quelle contro un'altra costruzione le toglie controlla_aperture), a volte la legna."""
    h = rr(2.3, 2.9); mw = rc(['assi', 'assi', 'pietra_muro', 'legno_travi'])
    rc(['coppi', 'paglia', 'assi', 'ardesia'])   # estratto comunque: la sequenza casuale non cambia
    t = math.tan(math.radians(rr(16, 24))); ov = 0.45; yp = min(0.8, D * 0.25); th = 0.35
    zf = h + (D - yp) * t
    zr = lambda y: h + (D - y) * t   # intradosso della falda
    RIMESSE.append((M, W, D))
    CM[0] = M
    try:
        box(det, (0, yp, 0), (W, D, h), I[mw])
        prism(det, [(yp, h), (D, h), (yp, zf)], 0, W, I[mw], 'x')
        # paglia con spessore vero: 35 cm, sporge di 45 cm sui lati e dietro, di 20 cm oltre il portico
        prism(det, [(-0.2, zr(-0.2)), (D + ov, zr(D + ov)), (D + ov, zr(D + ov) + th), (-0.2, zr(-0.2) + th)],
              -ov, W + ov, I['paglia'], 'x')
        for x in (0.05, W - 0.2):   # pali del portico
            box(det, (x, 0.0, 0), (x + 0.15, 0.15, zf + yp * t), I['legno_travi'])
        wp = min(2.4, W - 1.0); xc = W / 2
        n0 = len(det.faces)
        if wp > 1.0:
            box(det, (xc - wp / 2, yp - 0.02, 0), (xc + wp / 2, yp, 2.0), I['interno_buio'])
            box(det, (xc - wp / 2 - 0.12, yp - 0.1, 2.0), (xc + wp / 2 + 0.12, yp, 2.18), I['legno_travi'])
        else:
            CM[0] = M @ T(0, yp, 0); porta_rimessa(det, W, h); CM[0] = M
        segna_apertura(det, n0, 'porta', (0, -1, 0))
        # una porta su ogni altro lato
        for f, (L, Mf) in enumerate(facce_casa(W, D - yp)):
            if f == 0 or L < 1.5:
                continue
            CM[0] = M @ T(0, yp, 0) @ Mf
            n0 = len(det.faces)
            porta_rimessa(det, L, h)
            segna_apertura(det, n0, 'porta', (0, -1, 0))
        CM[0] = M
        if yp >= 0.6 and xc - wp / 2 > 1.0 and RNG.random() < 0.5:
            catasta(det, 0.3, xc - wp / 2 - 0.2, 0.15, yp - 0.05, rr(0.8, 1.3), M)
    finally:
        CM[0] = None

# piante dentro le mura: qui si segna solo il posto; specie, misura e verso li decide piante_borgo() alla fine, quando le
# case ci sono tutte. Il secondo valore = quante varianti aveva il vecchio modello (serve a estrarre gli stessi numeri)
PIANTE_BORGO = []    # (tipo, posizione, giro)
TIPI_PIANTE = {'island_tree_02': 1, 'jacaranda_tree': 1, 'shrub_02': 4}   # albero da cortile, da giardino o sagrato, rampicante

def istanza(tipo, M, scala):
    rc(range(TIPI_PIANTE[tipo]))   # estratto comunque: la sequenza casuale non cambia
    PIANTE_BORGO.append((tipo, M.translation.copy(), rr(0, 2 * math.pi)))

def albero(det, M, scala=1.0, tipo=None):
    """Segna il posto di un albero (vedi piante_borgo)."""
    tipo = tipo or ('island_tree_02' if RNG.random() < 0.7 else 'jacaranda_tree')
    istanza(tipo, M, rr(0.85, 1.15) * scala)

def tettoia(det, W, prof, M):
    """Tettoia di bottega artigiana davanti alla facciata: pali, falda di assi o coppi, catasta e banco."""
    mt = I[rc(['assi', 'coppi_vecchi'])]; lg = I['legno_travi']
    x0, x1 = rr(0.2, 0.8), W - rr(0.2, 0.8); yp = -prof
    t = 0.45 / prof
    for x in [x0, x1] + ([(x0 + x1) / 2] if x1 - x0 > 4.5 else []):
        box(det, (x - 0.07, yp, 0.0), (x + 0.07, yp + 0.14, 2.6), lg, M)
    box(det, (x0 - 0.1, yp - 0.02, 2.5), (x1 + 0.1, yp + 0.16, 2.65), lg, M)
    prism(det, [(0.0, 3.05), (yp - 0.25, 2.6 - 0.25 * t), (yp - 0.25, 2.7 - 0.25 * t), (0.0, 3.15)],
          x0 - 0.3, x1 + 0.3, mt, 'x', M)
    xm = (x0 + x1) / 2
    catasta(det, x0 + 0.2, xm - 0.2, yp + 0.25, -0.1, rr(0.8, 1.3), M)
    box(det, (xm + 0.2, yp + 0.3, 0.75), (x1 - 0.3, -0.25, 0.85), I['assi'], M)    # banco
    for x in (xm + 0.3, x1 - 0.45):
        box(det, (x, yp + 0.35, 0.0), (x + 0.1, yp + 0.45, 0.75), lg, M)
        box(det, (x, -0.45, 0.0), (x + 0.1, -0.35, 0.75), lg, M)

def orto(det, W, D, M):
    """Orto recintato: steccato con cancelletto, aiuole rialzate con cavoli, insalate e qualche zucca."""
    lg, ass = I['legno_grezzo'], I['assi']
    perimetro = [((0, 0), (W, 0)), ((W, 0), (W, D)), ((W, D), (0, D)), ((0, D), (0, 0))]
    for k, ((ax, ay), (bx, by)) in enumerate(perimetro):
        Lp = math.hypot(bx - ax, by - ay); n = max(1, int(Lp / 1.5))
        for i in range(n + 1):
            t = i / n
            if k == 0 and abs(t * Lp - W / 2) < CANCELLETTO + 0.55:   # cancelletto e suoi pali (niente pali doppi)
                continue
            x, y = ax + (bx - ax) * t, ay + (by - ay) * t
            box(det, (x - 0.05, y - 0.05, 0.0), (x + 0.05, y + 0.05, 1.05), lg, M)
        if k == 0:   # un palo per lato del cancelletto: la luce fra i pali resta 2 x CANCELLETTO (niente numeri casuali)
            for x in (W / 2 - CANCELLETTO - 0.05, W / 2 + CANCELLETTO + 0.05):
                box(det, (x - 0.05, -0.05, 0.0), (x + 0.05, 0.05, 1.05), lg, M)
        for z in (0.45, 0.9):
            if k == 0:   # le traverse arrivano al centro dei pali del cancelletto
                for (xa, xb) in ((0.0, W / 2 - CANCELLETTO - 0.05), (W / 2 + CANCELLETTO + 0.05, W)):
                    box(det, (xa, -0.02, z), (xb, 0.02, z + 0.08), ass, M)
            else:
                box(det, (min(ax, bx) - 0.02, min(ay, by) - 0.02, z), (max(ax, bx) + 0.02, max(ay, by) + 0.02, z + 0.08),
                    ass, M)
    y = 0.9; g = random.Random(repr((SEED, round(M.translation.x, 2), round(M.translation.y, 2)))); p = Pezzi(Merce(g, M=M)); p.centri = []   # g: generatore a parte
    while y < D - 0.6:
        box(det, (0.5, y - 0.3, 0.0), (W - 0.5, y + 0.3, 0.12), I['terra'], M); fila_ = []
        pianta = rc(['cavolo', 'cavolo', 'foglie', 'foglie', 'zucca'])
        x = 0.7
        while x < W - 0.6:
            r = rr(0.13, 0.2) if pianta != 'zucca' else rr(0.15, 0.22)
            qx, qy = x + rr(-0.05, 0.05), y + rr(-0.05, 0.05)
            fila_.append((qx, qy, r)); x += rr(0.42, 0.55)
        pianta_fila(det, p, pianta, fila_, y, M, W); y += 1.15
    return p   # le piante: due oggetti a parte (da vicino e da lontano), creati in Interno.chiudi

ORTO_VUOTI = 0.12   # quota di posti rimasti vuoti nelle file degli orti
def pianta_fila(det, p, pianta, posti, y, M, W):
    """Una fila dell'orto: cavoli con le foglie aperte, insalate a cespo o zucche a fiasco coi tralci. Le piante escono da un
    monticello di terra; misure e distanze irregolari (generatore a parte)."""
    g = p.m.rng; metti = lambda tipo, cella, Mp, q=1: p.metti(tipo, cella, Mp, q, False)
    if pianta != 'zucca':
        for x, yy, r in posti:
            x += g.uniform(-.06, .06); yy += g.uniform(-.06, .06); s = r * g.uniform(.72, 1.12); a = g.uniform(0, 6.28); vuoto = g.random() < ORTO_VUOTI; k = g.randrange(3)
            if vuoto: continue
            lathe(det, [(s * 1.15 + .05, .117), (s * .35, .16)], 7, I['terra'], M @ T(x, yy, 0) @ RZ(a), cap0=False, cap1=False)   # in cima c'e' la pianta
            p.centri.append((M @ Vector((x, yy, 0))).xy); Mp = T(x, yy, .125) @ RX(g.uniform(-.12, .12)) @ RY(g.uniform(-.12, .12)) @ RZ(a)
            if pianta == 'cavolo': metti(f'cavolo_orto_{k}', 'cavolo', Mp @ Matrix.Scale(s * .72, 4))
            else: metti(f'insalata_{k}', 'insalata', Mp @ Matrix.Diagonal((s, s, s * g.uniform(.85, 1.1), 1)))
        return
    # tralcio che serpeggia per tutta la fila, con le foglie sui piccioli e i frutti posati a terra
    n = max(4, round((W - 1.3) / .2)); f1, f2 = g.uniform(0, 6), g.uniform(0, 6)
    asse = [Vector((.65 + (W - 1.3) * k / n, y + .13 * math.sin(k * .9 + f1) + .05 * math.sin(k * 2.3 + f2), .128 + .012 * (k % 2))) for k in range(n + 1)]
    f, f0 = (Forma().filo(asse, [.009 - .004 * k / n for k in range(n + 1)], 'foglia', lati) for lati in (4, 3)); p.grezza(f, Matrix.Identity(4), False, f0)
    frutti = []
    for x, yy, r in posti:
        s = r * g.uniform(.46, .7); a = g.uniform(0, 6.28); vuoto = g.random() < ORTO_VUOTI * 1.6
        if vuoto: continue
        yy += g.uniform(-.08, .08); Mz = T(x, yy, .112 + s) @ RZ(a) @ RX(math.radians(g.uniform(82, 92))); frutti.append((x, yy, s)); p.centri.append((M @ Vector((x, yy, 0))).xy)
        metti('lagenaria', 'lagenaria', Mz @ Matrix.Scale(s, 4))
        capo = Mz @ Vector((0, 0, 1.52 * s)); q = min(asse, key=lambda v: (v - capo).length); meta = (capo + q) / 2; meta.z = max(capo.z, q.z) + .02
        p.grezza(Forma().filo([capo, meta, q], [.007, .006, .006], 'foglia', 4), Matrix.Identity(4), False, Forma().filo([capo, q], [.007, .006], 'foglia', 3))
    for k, c in enumerate(asse):   # foglie grandi, a destra e a sinistra del tralcio
        for lato in ((1, -1) if g.random() < .55 else (g.choice((1, -1)),)):
            r = g.uniform(.085, .15); d = lato * g.uniform(.07, .17); e = g.uniform(-.09, .09); cima = Vector((c.x + e, min(y + .36, max(y - .36, c.y + d)), g.uniform(.17, .25)))
            for x, yy, s in frutti:   # sopra il frutto, non dentro
                if math.hypot(cima.x - x, cima.y - yy) < s * 1.1: cima.z = max(cima.z, .13 + 2.05 * s)
            p.grezza(Forma().filo([c, (c + cima) / 2 + Vector((0, 0, .03)), cima], [.005, .004, .004], 'foglia', 3), Matrix.Identity(4), False, Forma().filo([c, cima], [.005, .004], 'foglia', 3))
            metti('foglia_zucca', 'foglia_zucca', T(*cima) @ RZ(math.atan2(d, e) + g.uniform(-.5, .5)) @ RY(g.uniform(.05, .5)) @ RX(g.uniform(-.3, .3)) @ T(.3 * r, 0, 0) @ Matrix.Scale(r, 4))

def varchi_giardini():
    """Varchi aperti da giardino() nei muri dei GIARDINI: (centro sul filo esterno del muro, verso lungo il muro,
    verso l'interno del giardino), in coordinate di mondo. Mezza luce LARGHEZZA_VICOLI / 2, muro spesso GIARDINO_MURO."""
    if not PERCORSI_CORREGGI:
        return []
    out = []
    for (x0, y0, x1, y1) in GIARDINI:
        xm, ym = (x0 + x1) / 2, (y0 + y1) / 2
        out += [((xm, y0), (1, 0), (0, 1)), ((xm, y1), (1, 0), (0, -1)), ((x0, ym), (0, 1), (1, 0)), ((x1, ym), (0, 1), (-1, 0))]
    return out

SIEPI = []   # moduli di foglie delle siepi: (matrice, lunghezza del modulo); li posa piante_borgo()
def siepe(det, a, b, M):
    """Siepe di bosso lungo x da a a b: un nucleo pieno, gonfio e irregolare, col fogliame fitto nell'immagine; attorno, le
    foglie vere a moduli di un metro (collezione siepe_0). Numeri casuali propri: la sequenza del borgo non cambia."""
    p = M @ Vector((a, 0, 0)); g = random.Random('siepe %.2f %.2f' % (p.x, p.y)); n = max(2, round((b - a) / 0.24)); prima = None
    for i in range(n + 1):
        x = a + 0.03 + (b - a - 0.06) * i / n; k = 0.82 if i in (0, n) else 1.0; h = (0.71 + g.uniform(-0.03, 0.03)) * (0.95 if k < 1 else 1.0); s, d = g.uniform(-0.018, 0.018), g.uniform(-0.018, 0.018)
        giro = [det.verts.new(M @ Vector((x, y * k + e, z))) for y, z, e in ((-0.2, -0.02, s), (-0.225, h * 0.45, s), (-0.2, h * 0.85, s), (-0.11, h, 0), (0.11, h, 0), (0.2, h * 0.85, d), (0.225, h * 0.45, d), (0.2, -0.02, d))]
        if prima:
            for j in range(7): f = det.faces.new((giro[j], giro[j + 1], prima[j + 1], prima[j])); f.material_index = I['siepe']; f.smooth = True
        if i in (0, n): f = det.faces.new(giro[::-1] if i else giro); f.material_index = I['siepe']
        prima = giro
    q = max(1, round(b - a)); SIEPI.extend((M @ T(a + (b - a) * i / q, 0, 0), (b - a) / q) for i in range(q))

def giardino(det, W, D, M):
    """Giardino nobile: muro basso con copertina, prato, vialetti a croce con siepi, alberi nei quadranti,
    vasca di pietra al centro."""
    pm, pc = I['pietra_muro'], I['pietra_cornici']
    muri = [((0, 0), (W, 0.4)), ((0, D - 0.4), (W, D)), ((0, 0), (0.4, D)), ((W - 0.4, 0), (W, D))]
    if PERCORSI_CORREGGI:   # varco largo LARGHEZZA_VICOLI al centro di ogni muro, in fondo ai vialetti
        g = LARGHEZZA_VICOLI / 2; xm, ym = W / 2, D / 2; tratti = []
        for (a, b) in muri:
            if b[0] - a[0] > b[1] - a[1]:
                tratti += [(a, (xm - g, b[1])), ((xm + g, a[1]), b)]
                for x in (xm - g - 0.25, xm + g + 0.25):   # pilastri del varco
                    box(det, (x - 0.25, a[1] - 0.05, 0.0), (x + 0.25, b[1] + 0.05, 2.1), pm, M)
                    box(det, (x - 0.3, a[1] - 0.1, 2.1), (x + 0.3, b[1] + 0.1, 2.25), pc, M)
            else:
                tratti += [(a, (b[0], ym - g)), ((a[0], ym + g), b)]
                for y in (ym - g - 0.25, ym + g + 0.25):
                    box(det, (a[0] - 0.05, y - 0.25, 0.0), (b[0] + 0.05, y + 0.25, 2.1), pm, M)
                    box(det, (a[0] - 0.1, y - 0.3, 2.1), (b[0] + 0.1, y + 0.3, 2.25), pc, M)
        muri = tratti
    for (a, b) in muri:
        box(det, (a[0], a[1], 0.0), (b[0], b[1], 1.6), pm, M)
        box(det, (a[0] - 0.05, a[1] - 0.05, 1.6), (b[0] + 0.05, b[1] + 0.05, 1.72), pc, M)
    box(det, (0.4, 0.4, 0.0), (W - 0.4, D - 0.4, 0.03), I['prato'], M)
    xm, ym = W / 2, D / 2
    box(det, (xm - 0.7, 0.4, 0.0), (xm + 0.7, D - 0.4, 0.05), I['terra'], M)
    box(det, (0.4, ym - 0.7, 0.0), (W - 0.4, ym + 0.7, 0.05), I['terra'], M)
    for sx in (-1, 1):   # siepi lungo i vialetti, interrotte attorno alla vasca
        for (a, b) in ((0.6, ym - 2.2), (ym + 2.2, D - 0.6)):
            x0, x1 = sorted((xm + sx * 0.75, xm + sx * 1.25))
            siepe(det, a, b, M @ T((x0 + x1) / 2, 0, 0) @ RZ(math.pi / 2))
        for (a, b) in ((0.6, xm - 2.2), (xm + 2.2, W - 0.6)):
            y0, y1 = sorted((ym + sx * 0.75, ym + sx * 1.25))
            siepe(det, a, b, M @ T(0, (y0 + y1) / 2, 0))
    lathe(det, [(1.4, 0.0), (1.4, 0.55), (1.2, 0.55), (1.2, 0.2), (0.0, 0.2)], 24, pc, M @ T(xm, ym, 0))
    lathe(det, [(0.18, 0.2), (0.12, 1.3), (0.35, 1.45), (0.0, 1.5)], 12, pc, M @ T(xm, ym, 0))
    for qx in (0.25, 0.75):
        for qy in (0.25, 0.75):
            albero(det, M @ T(W * qx + rr(-0.8, 0.8), D * qy + rr(-0.8, 0.8), 0), rr(0.6, 0.75), 'jacaranda_tree')
            if D > 14 and RNG.random() < 0.7:
                albero(det, M @ T(W * qx + rr(-1.5, 1.5), D * (qy + rr(-0.1, 0.1)) + 3.0, 0), rr(0.8, 1.0), 'island_tree_02')

LUOGHI = []   # luoghi pavimentati registrati (Interno.pavimenta): tipo, poligono, chi; il suolo in suolo_dei_luoghi()

class Interno:
    """Raccoglie le costruzioni dell'interno in oggetti da 'per_oggetto' elementi e registra i luoghi pavimentati
    (vicoli, cortili, lastricati dei ruoli) in LUOGHI. Gli oggetti nascono solo in chiudi(): prima il controllo dei percorsi
    (percorsi()) puo' accorciare o togliere case, rimesse e orti. Ogni elemento e' registrato in 'voci' con il
    suo lotto, i vertici che occupa nel suo blocco e lo stato del generatore casuale prima di costruirlo
    (ricostruito con lo stesso stato ha gli stessi colori e la stessa forma, e RNG del borgo non si sposta)."""
    def __init__(self, coll, per_oggetto=40, prefisso="Interno"):
        self.coll = coll; self.per = per_oggetto; self.n = 0; self.k = 0
        self.prefisso = prefisso
        self.blocchi = [nuovo_bm()]; self.det = self.blocchi[0]; self.voci = []

    def _conta(self):
        self.n += 1
        if self.n % self.per == 0:
            self._blocco()

    def _blocco(self):
        self.blocchi.append(nuovo_bm()); self.det = self.blocchi[-1]

    def _voce(self, tipo, W, D, M, **altro):
        return dict(tipo=tipo, W=W, D=D, M=M.copy(), stato=RNG.getstate(), stato_d=RNG_D.getstate(),
                    blocco=len(self.blocchi) - 1, v0=len(self.det.verts), **altro)

    def _registra(self, v):
        v['v1'] = len(self.det.verts); v['nuovo'] = None; v['tolto'] = False; self.voci.append(v)

    def pavimenta(self, M, x0, y0, x1, y1, tipo='vicolo'):
        """Registra un luogo pavimentato della carta del suolo ('vicolo', 'cortile', 'ruolo', 'piazzale'): il suolo
        vero si fa alla fine, per tutti i luoghi insieme, in suolo_dei_luoghi()."""
        LUOGHI.append(dict(tipo=tipo, pol=rett_mondo(M, x0, y0, x1, y1), chi=self.prefisso))

    def casa(self, W, D, n, M, vicolo=0.0, Z=None):
        v = self._voce('casa', W, D, M, n=n, Z=Z, riga=vicolo > 0)
        casa_semplice(self.det, W, D, n, M, Z); self._registra(v)
        if vicolo > 0:   # vicolo davanti e cortiletto fino alle case sulla strada
            self.pavimenta(M, 0, -vicolo - 2.0, W, 0)
        self._conta()

    def rimessa(self, W, D, M):
        v = self._voce('rimessa', W, D, M)
        rimessa(self.det, W, D, M); self._registra(v); self._conta()

    def cortile(self, W, D, M):
        self.pavimenta(M, 0, 0, W, D, 'cortile')
        for _ in range(RNG.randint(0, 3)):
            botte(self.det, rr(0.5, W - 0.5), rr(0.5, 1.2), I['legno_grezzo'], I['ferro'], M)
        for _ in range(RNG.randint(0, 2)):
            sacco(self.det, rr(0.5, W - 0.5), rr(D - 1.2, D - 0.5), I['juta'], M, rr(0, 3), I['merci_pezzi'])
        if RNG.random() < 0.65:
            albero(self.det, M @ T(rr(0.35, 0.65) * W, rr(0.35, 0.65) * D, 0), 1.0, 'island_tree_02')
        self._conta()

    def tettoia(self, W, prof, M):
        tettoia(self.det, W, prof, M); self._conta()

    def orto(self, W, D, M):
        v = self._voce('orto', W, D, M)
        v['pezzi'] = orto(self.det, W, D, M); self._registra(v); self._conta()

    def giardino(self, W, D, M):
        giardino(self.det, W, D, M); self._conta()

    def chiudi(self):
        """Toglie dai blocchi gli elementi tolti o cambiati dal controllo dei percorsi, ci aggiunge quelli
        ricostruiti e crea gli oggetti (stessi nomi e stessi gruppi di prima)."""
        for k, v in enumerate(v for v in self.voci if v.get('pezzi') and v['pezzi'].L and not v['tolto']):
            nome = f"Orto_{self.prefisso}_{k:02d}"; v['pezzi'].oggetti(nome, self.coll, Matrix.Identity(4), ('merci_orto',), ('merci_orto_lontano',))
            bpy.data.objects[nome + '_pezzi']['centri'] = [round(q, 3) for c in v['pezzi'].centri for q in c]   # letti da esporta_borgo.py
        for b, bm in enumerate(self.blocchi):
            cambiati = [v for v in self.voci if v['blocco'] == b and (v['tolto'] or v['nuovo'] is not None)]
            if cambiati:
                bm.verts.ensure_lookup_table()
                bmesh.ops.delete(bm, geom=[bm.verts[i] for v in cambiati for i in range(v['v0'], v['v1'])],
                                 context='VERTS')
                for v in cambiati:
                    if v['nuovo'] is not None and not v['tolto']:
                        me = bpy.data.meshes.new("_tmp"); v['nuovo'].to_mesh(me); bm.from_mesh(me)
                        bpy.data.meshes.remove(me)
            if len(bm.verts):
                uv_finale(oggetto(f"{self.prefisso}_{self.k:02d}", bm, MB, self.coll)); self.k += 1
            else:
                bm.free()
        for v in self.voci:
            if v['nuovo'] is not None:
                v['nuovo'].free(); v['nuovo'] = None
        self.blocchi = []

def _lotto(p, ang, sx, sy, W, D):
    """Matrice di un lotto W x D con un angolo in p, esteso nel quadrante (sx, sy) del sistema ruotato."""
    e = Vector((math.cos(ang), math.sin(ang))); nn = Vector((-e.y, e.x))
    o = Vector(p) - e * (W if sx < 0 else 0.0) - nn * (D if sy < 0 else 0.0)
    return Matrix.Translation((o.x, o.y, 0.0)) @ RZ(ang)

def _massimo(ok, a, b):
    """Il valore piu' grande in [a, b] per cui ok() e' vero (ok(a) gia' verificato)."""
    if ok(b):
        return b
    while b - a > 0.2:
        c = (a + b) / 2
        if ok(c): a = c
        else: b = c
    return a

def riempi_spazi(inn):
    """Scansione a griglia di 1 m: negli spazi liberi rimasti mette case, cortili, rimesse e orti (secondo
    la zona), allineati all'edificio o alla strada piu' vicini, cosi' gli isolati restano ordinati."""
    segs = [(a, b) for (_, _, P, _) in STRADE for a, b in zip(P, P[1:])]
    segs += [(P[0], P[1]) for (_, P, _) in linee_prima_fila()]
    def dist_seg(p, a, b):
        dx, dy = b[0] - a[0], b[1] - a[1]
        t = max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / (dx * dx + dy * dy)))
        return math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy)
    def angolo(p):
        # prima l'edificio (o strada, o lotto) piu' vicino entro 8 m: le case nuove si allineano ai vicini
        best = None
        for (a0, b0, a1, b1, o) in _vicini(p[0] - 8, p[1] - 8, p[0] + 8, p[1] + 8):
            d = min(dist_seg(p, o[i], o[(i + 1) % len(o)]) for i in range(len(o)))
            if d < 8.0 and (best is None or d < best[0]):
                best = (d, math.atan2(o[1][1] - o[0][1], o[1][0] - o[0][0]) % (math.pi / 2))
        if best:
            return best[1]
        return min((dist_seg(p, a, b), math.atan2(b[1] - a[1], b[0] - a[0]) % (math.pi / 2)) for a, b in segs)[1]
    libero_l = lambda p, ang, sx, sy, W, D: libero(rett_mondo(_lotto(p, ang, sx, sy, W, D), 0.1, 0.1, W - 0.1, D - 0.1))
    xs = [p[0] for p in MURA]; ys = [p[1] for p in MURA]
    y = min(ys) + 0.5
    while y < max(ys):
        x = min(xs) + 0.5
        while x < max(xs):
            p = (x, y); x += 1.0
            if not dentro_mura(p, MARGINE_MURA + 0.2) or occupato(p):
                continue
            zn = zona_di(p); Z = STILI_ZONA.get(zn)
            ang = angolo(p)
            if Z:
                Wt, Dt = rr(Z['larg'][0], Z['larg'][1] + 1.0), rr(6.0, 9.0) if zn != 'borgo' else rr(5.0, 7.0)
            else:
                Wt, Dt = rr(5.5, 8.0), rr(6.0, 9.0)
            scelta = None
            for sx in (1, -1):
                for sy in (1, -1):
                    if not libero_l(p, ang, sx, sy, 3.0, 3.0):
                        continue
                    W = _massimo(lambda w: libero_l(p, ang, sx, sy, w, 3.0), 3.0, Wt)
                    D = _massimo(lambda d: libero_l(p, ang, sx, sy, W, d), 3.0, Dt)
                    if scelta is None or W * D > scelta[0]:
                        scelta = (W * D, sx, sy, W, D)
            if scelta is None:
                continue
            _, sx, sy, W, D = scelta
            M = _lotto(p, ang, sx, sy, W, D)
            grande = min(W, D) >= 4.2 and W * D >= 24
            if Z and min(W, D) >= 4.5 and RNG.random() < Z.get('orti', 0.0):
                inn.orto(W, D, M)
            elif min(W, D) >= 5.5 and RNG.random() < (Z['cortili'] if Z else 0.15):
                inn.cortile(W, D, M)
            elif grande and not (Z and RNG.random() < Z.get('rimesse', 0.0)):
                pi = Z['piani_int'] if Z else (2, 3)
                inn.casa(W, D, 1 if W * D < 30 else RNG.randint(pi[0], pi[1]), M, 0.0, Z)
                # a volte un vicolo lungo il fianco, per spezzare i blocchi troppo compatti
                if RNG.random() < 0.3 and libero(rett_mondo(M, W + 0.1, 0.1, W + 2.3, D - 0.1)):
                    inn.pavimenta(M, W, 0, W + 2.4, D); occupa(rett_mondo(M, W, 0, W + 2.4, D))
            else:
                inn.rimessa(W, D, M)
            occupa(rett_mondo(M, 0, 0, W, D))
        y += 1.0

def isolati(coll):
    """Riempie l'interno degli isolati: prima file di case sul retro lungo vicoli paralleli alle strade
    (alla piazza), poi case, cortili, rimesse e orti negli spazi rimasti. Stili per zona."""
    inn = Interno(coll)
    fronti = [([a, b], 10.0) for (_, P, _) in linee_prima_fila() for a, b in zip(P, P[1:])]
    for (nome, larg, punti, par) in STRADE:
        pm = par.get('prof', (8.0, 10.0))[1]
        for P in (punti, punti[::-1]):
            Q = scosta(P, larg / 2)
            fronti += [([a, b], pm) for a, b in zip(Q, Q[1:])]
    dist = [pm for _, pm in fronti]
    for k in range(FILE_INTERNE):   # una fila alla volta per tutte le strade: ogni isolato cresce da ogni lato
        for i, (seg, pm) in enumerate(fronti):
            v = rr(2.0, 3.0); dist[i] += v
            fila("Interno", scosta(seg, dist[i]), coll, prof=(7.0, 8.5), piani=(2, 3), interno=inn, vicolo=v,
                 per_zona=True)
            dist[i] += 8.5
    n_file = inn.n
    riempi_spazi(inn)
    print("Interno degli isolati:", n_file, "case sul retro,", inn.n - n_file, "case/cortili/rimesse/orti negli spazi")
    return inn   # gli oggetti li crea inn.chiudi(), dopo il controllo dei percorsi

# ----------------------------------------------------------------------
#  PERCORSI: da ogni punto calpestabile si deve arrivare alla piazza camminando
#  Controllo sulla geometria vera (sezioni orizzontali ad altezza d'uomo su una griglia di P_PASSO m):
#  - zone isolate: spazi a cielo aperto dove una persona sta ma da cui non arriva alla piazza;
#  - strozzature: spazi larghi almeno LARGHEZZA_VICOLI raggiungibili solo da passaggi piu' stretti;
#  - vicoli ciechi: rami stretti della rete che finiscono contro una costruzione (lunghi almeno P_CIECO m).
#  Correzioni (PERCORSI_CORREGGI): si apre un passaggio largo LARGHEZZA_VICOLI accorciando o togliendo le case,
#  le rimesse e gli orti dell'interno degli isolati che lo chiudono (mai le case sulle vie ne' gli edifici con un
#  ruolo); il pezzo liberato si lastrica come i vicoli. Si ricontrolla finche' non resta nulla da aprire.
# ----------------------------------------------------------------------
P_PASSO = 0.25                        # lato delle celle (m)
P_QUOTE = (0.7, 0.95, 1.3, 1.75)      # quote delle sezioni: cio' che le taglia blocca il passo (sotto si scavalca)
P_SUOLO = ('Selciato', 'Suolo', 'Strada_di_ronda', 'Fossato', 'Campagna', 'Vicoli_e_cortili', 'Vicoli_terra', 'Orti_fondo',
           'Cordoli',
           'Foschia', 'Vegetazione')  # oggetti di terreno: non sono ostacoli
P_LIQUIDI = ('acqua', 'calce', 'conciante', 'tintura')   # materiali di acqua e vasche: non ci si cammina
P_CIECO = 6.0                         # lunghezza minima (m) di un ramo stretto senza uscita per dirlo vicolo cieco
P_STRETTO = 3.0                       # un ramo e' "stretto" (vicolo) se in media e' largo meno di 2 x P_STRETTO m
P_GIRI = 6                            # giri massimi di controllo + correzione
P_SCALA_LIBERO = 1.5                  # spazio libero (m) davanti al primo gradino di ogni scala, su tutta la larghezza
P_SCALA_QUOTE = (0.25, 0.7, 1.3, 1.9) # quote a cui si cercano ostacoli davanti alle scale (anche quelli bassi)
P_MIN = {'casa': (4.0, 4.0, 20.0), 'rimessa': (3.0, 3.0, 9.0), 'orto': (3.0, 3.0, 9.0)}   # lato, lato, area minimi
P_COSTO = {'casa': 15.0, 'rimessa': 6.0, 'orto': 6.0}   # costo di una cella del lotto nel cercare dove aprire
P_TERRENO = ('selciato', 'terra', 'prato')   # materiali delle superfici di terreno (il suolo erboso di base escluso)
P_TERRENO_QUOTA = (-0.05, 0.15)       # superfici di terreno: facce orizzontali rivolte in su fra queste quote (m)
P_TERRENO_TOLL = 1e-4                 # pari quota entro tanto: resta la faccia dell'oggetto venuto dopo (m)
P_TERRENO_RIQUADRO = 5.0              # riquadri della ricerca delle facce sovrapposte (m)
P_TERRENO_GRANDE = 1000.0             # facce piu' grandi (campagna): cercate coi vertici delle altre (m2)
P_TERRENO_SCHEGGIA = (1e-6, 1e-4)     # pezzi tagliati sotto quest'area (m2) o piu' sottili (m): scartati
P_CAMPAGNA_VICINA = 100.0             # anello della campagna oltre il fossato con facce piccole (strade, quantizzazione web) (m)
P_COLORI = dict(                      # colori della mappa dei percorsi (nessun verde: non e' erba)
    fondo=(0.80, 0.78, 0.72), fuori=(0.60, 0.60, 0.58), chiuso=(0.69, 0.69, 0.69), stretto=(0.86, 0.80, 0.93),
    rete=(0.98, 0.98, 0.97), strada=(0.99, 0.90, 0.55), costruzioni=(0.25, 0.22, 0.2), interno=(0.50, 0.33, 0.22),
    aperto=(0.2, 0.5, 0.95), isolata=(0.9, 0.15, 0.1), strozzata=(0.85, 0.3, 0.75), cieco=(1.0, 0.55, 0.0),
    eccezione=(0.45, 0.8, 0.8), scala_ok=(0.1, 0.1, 0.55), scala_corta=(0.75, 0.0, 0.0))

def _eccezione_di(p):
    """L'eccezione di ECCEZIONI_PERCORSI il cui riquadro contiene il punto p, o None."""
    for e in ECCEZIONI_PERCORSI:
        x0, y0, x1, y1 = e['rett']
        if x0 <= p[0] <= x1 and y0 <= p[1] <= y1:
            return e
    return None

class _Griglia:
    def __init__(self, margine=3.0, passo=None):
        self.passo = passo or P_PASSO
        xs = [p[0] for p in MURA]; ys = [p[1] for p in MURA]
        self.x0, self.y0 = min(xs) - margine, min(ys) - margine
        self.nx = int((max(xs) + margine - self.x0) / self.passo) + 1
        self.ny = int((max(ys) + margine - self.y0) / self.passo) + 1
        jj, ii = np.mgrid[0:self.ny, 0:self.nx]
        self.cx = self.x0 + (ii + 0.5) * self.passo; self.cy = self.y0 + (jj + 0.5) * self.passo

    def celle(self, x, y):
        i = np.floor((x - self.x0) / self.passo).astype(np.int64); j = np.floor((y - self.y0) / self.passo).astype(np.int64)
        ok = (i >= 0) & (j >= 0) & (i < self.nx) & (j < self.ny)
        return j[ok] * self.nx + i[ok], ok

    def triangoli(self, T3):
        """Celle con il CENTRO dentro almeno uno dei triangoli T3 (n, 3, 2): a differenza di _campiona non segna le
        celle toccate appena, cosi' anche le strisce piu' sottili di una cella restano vuote. A gruppi per grandezza."""
        p = self.passo; out = []
        lo = np.floor((T3.min(1) - (self.x0, self.y0)) / p - 0.5).astype(np.int64)
        k = (np.ceil((T3.max(1) - (self.x0, self.y0)) / p - 0.5).astype(np.int64) - lo + 1).max(1)
        k = 2 ** np.ceil(np.log2(np.maximum(k, 1))).astype(np.int64)
        for kk in np.unique(k):
            sel = np.nonzero(k == kk)[0]; u = np.arange(kk)
            for a in range(0, len(sel), max(1, 2000000 // (kk * kk))):
                q = sel[a:a + max(1, 2000000 // (kk * kk))]
                I = lo[q, 0][:, None, None] + u[None, None, :]; J = lo[q, 1][:, None, None] + u[None, :, None]
                X = self.x0 + (I + 0.5) * p; Y = self.y0 + (J + 0.5) * p
                (ax, ay), (bx, by), (cx_, cy_) = [(T3[q, v, 0][:, None, None], T3[q, v, 1][:, None, None]) for v in range(3)]
                d1 = (bx - ax) * (Y - ay) - (by - ay) * (X - ax)
                d2 = (cx_ - bx) * (Y - by) - (cy_ - by) * (X - bx)
                d3 = (ax - cx_) * (Y - cy_) - (ay - cy_) * (X - cx_)
                ins = (((d1 >= 0) & (d2 >= 0) & (d3 >= 0)) | ((d1 <= 0) & (d2 <= 0) & (d3 <= 0)))
                ins &= (I >= 0) & (J >= 0) & (I < self.nx) & (J < self.ny)
                out.append(np.unique((J * self.nx + I)[ins]))
        return np.unique(np.concatenate(out)) if out else np.zeros(0, np.int64)

    def poligono(self, pts):
        """Celle con il centro dentro il poligono (pari-dispari)."""
        P_PASSO = self.passo
        xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
        i0 = max(0, int((min(xs) - self.x0) / P_PASSO)); i1 = min(self.nx, int((max(xs) - self.x0) / P_PASSO) + 2)
        j0 = max(0, int((min(ys) - self.y0) / P_PASSO)); j1 = min(self.ny, int((max(ys) - self.y0) / P_PASSO) + 2)
        X = self.cx[j0:j1, i0:i1]; Y = self.cy[j0:j1, i0:i1]; dentro = np.zeros(X.shape, bool)
        for k in range(len(pts)):
            (xa, ya), (xb, yb) = pts[k], pts[(k + 1) % len(pts)]
            if ya == yb:
                continue
            c = ((ya > Y) != (yb > Y)) & (X < xa + (Y - ya) * (xb - xa) / (yb - ya))
            dentro ^= c
        jj, ii = np.nonzero(dentro)
        return (jj + j0) * self.nx + (ii + i0)

class _GrigliaLeggera(_Griglia):
    """Come _Griglia ma senza le matrici dei centri delle celle (cx, cy), che a passi fini peserebbero centinaia
    di MB: servono solo celle() e triangoli()."""
    def __init__(self, margine=3.0, passo=None):
        self.passo = passo or P_PASSO
        xs = [p[0] for p in MURA]; ys = [p[1] for p in MURA]
        self.x0, self.y0 = min(xs) - margine, min(ys) - margine
        self.nx = int((max(xs) + margine - self.x0) / self.passo) + 1
        self.ny = int((max(ys) + margine - self.y0) / self.passo) + 1

def _dati_mesh(me, Mw=None):
    """Vertici in coordinate di mondo e topologia delle facce di una mesh (veloce, con foreach_get)."""
    nv = len(me.vertices); co = np.empty(nv * 3, np.float64); me.vertices.foreach_get('co', co); V = co.reshape(-1, 3)
    if Mw is not None:
        A = np.array(Mw); V = V @ A[:3, :3].T + A[:3, 3]
    nf = len(me.polygons)
    ls = np.empty(nf, np.int64); me.polygons.foreach_get('loop_start', ls)
    lt = np.empty(nf, np.int64); me.polygons.foreach_get('loop_total', lt)
    lv = np.empty(len(me.loops), np.int64); me.loops.foreach_get('vertex_index', lv)
    return V, lv, ls, lt

def _dati_bm(bm):
    me = bpy.data.meshes.new("_tmp_percorsi"); bm.to_mesh(me)
    d = _dati_mesh(me); bpy.data.meshes.remove(me)
    return d

def _sezioni(V, lv, ls, lt, quote=None):
    """Segmenti (x0, y0, x1, y1) dove le facce tagliano le quote P_QUOTE (o "quote"), con la vertice di partenza del
    lato."""
    if len(ls) == 0:
        return np.zeros((0, 4)), np.zeros(0, np.int64)
    L = len(lv); nxt = np.arange(1, L + 1); nxt[ls + lt - 1] = ls
    faccia = np.repeat(np.arange(len(ls)), lt)
    A = V[lv]; B = V[lv[nxt]]; segs = []; vert = []
    for z in (P_QUOTE if quote is None else quote):
        s = (A[:, 2] - z) * (B[:, 2] - z) < 0
        if not s.any():
            continue
        a, b, f, va = A[s], B[s], faccia[s], lv[s]
        t = (z - a[:, 2]) / (b[:, 2] - a[:, 2]); p = a[:, :2] + (b[:, :2] - a[:, :2]) * t[:, None]
        n = len(f); inizio = np.r_[True, f[1:] != f[:-1]]
        rango = np.arange(n) - np.maximum.accumulate(np.where(inizio, np.arange(n), 0))
        k = np.nonzero((rango[:-1] % 2 == 0) & (f[:-1] == f[1:]))[0]
        segs.append(np.hstack([p[k], p[k + 1]])); vert.append(va[k])
    if not segs:
        return np.zeros((0, 4)), np.zeros(0, np.int64)
    return np.vstack(segs), np.concatenate(vert)

def _traccia(G, segs):
    """Celle attraversate dai segmenti (campioni ogni mezza cella) e segmento di ognuna."""
    if len(segs) == 0:
        return np.zeros(0, np.int64), np.zeros(0, np.int64)
    d = np.hypot(segs[:, 2] - segs[:, 0], segs[:, 3] - segs[:, 1])
    n = np.ceil(d / (P_PASSO * 0.5)).astype(np.int64) + 1
    rep = np.repeat(np.arange(len(segs)), n)
    t = (np.arange(n.sum()) - np.repeat(np.cumsum(n) - n, n)) / np.repeat(np.maximum(n - 1, 1), n)
    x = segs[rep, 0] + (segs[rep, 2] - segs[rep, 0]) * t; y = segs[rep, 1] + (segs[rep, 3] - segs[rep, 1]) * t
    c, ok = G.celle(x, y)
    return c, rep[ok]

def _coperture(G, V, lv, ls, lt):
    """Celle sotto una copertura (tetti, solai, logge, camminamento delle mura): facce non verticali tutte
    sopra 2,3 m, campionate."""
    if len(ls) == 0:
        return np.zeros(0, np.int64)
    zmin = np.minimum.reduceat(V[lv, 2], ls)
    a, b, c = V[lv[ls]], V[lv[ls + 1]], V[lv[ls + 2]]
    nz = np.abs(np.cross(b - a, c - a)[:, 2]) / (np.linalg.norm(np.cross(b - a, c - a), axis=1) + 1e-12)
    return _campiona(G, V, lv, ls, lt, np.nonzero((zmin > 2.3) & (nz > 0.25))[0])

def _campiona(G, V, lv, ls, lt, sel):
    """Celle coperte dalle facce 'sel' (in pianta), campionando i triangoli a ventaglio ogni 0,7 celle."""
    tri = []
    for k in range(1, int(lt.max()) - 1 if len(lt) else 0):   # triangoli a ventaglio
        q = sel[lt[sel] > k + 1]
        if len(q):
            tri.append(np.stack([V[lv[ls[q]], :2], V[lv[ls[q] + k], :2], V[lv[ls[q] + k + 1], :2]], 1))
    if not tri:
        return np.zeros(0, np.int64)
    T3 = np.concatenate(tri)
    lato = np.max(np.stack([np.linalg.norm(T3[:, 1] - T3[:, 0], axis=1), np.linalg.norm(T3[:, 2] - T3[:, 1], axis=1),
                            np.linalg.norm(T3[:, 0] - T3[:, 2], axis=1)], 1), axis=1)
    m = np.clip(np.ceil(lato / (P_PASSO * 0.7)), 1, 400).astype(np.int64)
    out = []
    for k in np.unique(m):
        u, v = np.mgrid[0:k + 1, 0:k + 1]; ok = u + v <= k; u = u[ok] / k; v = v[ok] / k
        tutti = T3[m == k]
        for i0 in range(0, len(tutti), max(1, 2000000 // len(u))):   # a pezzi: niente array enormi
            q = tutti[i0:i0 + max(1, 2000000 // len(u))]
            P = q[:, None, 0] + u[None, :, None] * (q[:, None, 1] - q[:, None, 0]) + v[None, :, None] * (q[:, None, 2] - q[:, None, 0])
            c, _ = G.celle(P[..., 0].ravel(), P[..., 1].ravel()); out.append(np.unique(c))
    return np.unique(np.concatenate(out))

def _dilata(m, r):
    """Dilatazione di una maschera (ny, nx) con un disco di raggio r celle."""
    out = m.copy(); R = int(math.floor(r)); ny, nx = m.shape
    for dj in range(-R, R + 1):
        for di in range(-R, R + 1):
            if (di == 0 and dj == 0) or di * di + dj * dj > r * r:
                continue
            out[max(0, dj):ny + min(0, dj), max(0, di):nx + min(0, di)] |= \
                m[max(0, -dj):ny + min(0, -dj), max(0, -di):nx + min(0, -di)]
    return out

def _componenti(mask, G):
    """Etichette delle componenti connesse (8 vicini) di una maschera piatta; -1 fuori."""
    lab = np.full(mask.size, -1, np.int64); nx = G.nx; n = 0
    m = mask.ravel()
    for s in np.nonzero(m)[0]:
        if lab[s] >= 0:
            continue
        lab[s] = n; coda = [s]
        while coda:
            c = coda.pop(); j, i = divmod(c, nx)
            for d, ok in ((c - 1, i > 0), (c + 1, i < nx - 1), (c - nx, j > 0), (c + nx, j < G.ny - 1),
                          (c - nx - 1, j > 0 and i > 0), (c - nx + 1, j > 0 and i < nx - 1),
                          (c + nx - 1, j < G.ny - 1 and i > 0), (c + nx + 1, j < G.ny - 1 and i < nx - 1)):
                if ok and m[d] and lab[d] < 0:
                    lab[d] = n; coda.append(d)
        n += 1
    return lab, n

def _assottiglia(m):
    """Scheletro (Zhang-Suen) di una maschera (ny, nx)."""
    m = np.pad(m.astype(np.uint8), 1)
    while True:
        cambi = 0
        for passo in (0, 1):
            P = [m[1:-1, 1:-1], m[:-2, 1:-1], m[:-2, 2:], m[1:-1, 2:], m[2:, 2:], m[2:, 1:-1], m[2:, :-2], m[1:-1, :-2], m[:-2, :-2]]
            B = sum(P[1:]).astype(np.int16)
            seq = P[1:] + [P[1]]
            A = sum(((seq[k] == 0) & (seq[k + 1] == 1)).astype(np.int16) for k in range(8))
            if passo == 0:
                c = (P[1] * P[3] * P[5] == 0) & (P[3] * P[5] * P[7] == 0)
            else:
                c = (P[1] * P[3] * P[7] == 0) & (P[1] * P[5] * P[7] == 0)
            via = (P[0] == 1) & (B >= 2) & (B <= 6) & (A == 1) & c
            cambi += int(via.sum()); m[1:-1, 1:-1][via] = 0
        if not cambi:
            return m[1:-1, 1:-1].astype(bool)

def _vicini8(sk):
    p = np.pad(sk.astype(np.int16), 1)
    return sum(p[1 + dj:p.shape[0] - 1 + dj, 1 + di:p.shape[1] - 1 + di]
               for dj in (-1, 0, 1) for di in (-1, 0, 1) if dj or di)

# carattere 5x7 per le scritte delle mappe (righe dall'alto, bit 16 = colonna di sinistra)
_FONT = {
    'A': (14, 17, 17, 31, 17, 17, 17), 'B': (30, 17, 17, 30, 17, 17, 30), 'C': (14, 17, 16, 16, 16, 17, 14),
    'D': (30, 17, 17, 17, 17, 17, 30), 'E': (31, 16, 16, 30, 16, 16, 31), 'F': (31, 16, 16, 30, 16, 16, 16),
    'G': (14, 17, 16, 23, 17, 17, 15), 'H': (17, 17, 17, 31, 17, 17, 17), 'I': (14, 4, 4, 4, 4, 4, 14),
    'J': (7, 2, 2, 2, 2, 18, 12), 'K': (17, 18, 20, 24, 20, 18, 17), 'L': (16, 16, 16, 16, 16, 16, 31),
    'M': (17, 27, 21, 21, 17, 17, 17), 'N': (17, 17, 25, 21, 19, 17, 17), 'O': (14, 17, 17, 17, 17, 17, 14),
    'P': (30, 17, 17, 30, 16, 16, 16), 'Q': (14, 17, 17, 17, 21, 18, 13), 'R': (30, 17, 17, 30, 20, 18, 17),
    'S': (15, 16, 16, 14, 1, 1, 30), 'T': (31, 4, 4, 4, 4, 4, 4), 'U': (17, 17, 17, 17, 17, 17, 14),
    'V': (17, 17, 17, 17, 17, 10, 4), 'W': (17, 17, 17, 21, 21, 21, 10), 'X': (17, 17, 10, 4, 10, 17, 17),
    'Y': (17, 17, 10, 4, 4, 4, 4), 'Z': (31, 1, 2, 4, 8, 16, 31),
    '0': (14, 17, 19, 21, 25, 17, 14), '1': (4, 12, 4, 4, 4, 4, 14), '2': (14, 17, 1, 2, 4, 8, 31),
    '3': (31, 2, 4, 2, 1, 17, 14), '4': (2, 6, 10, 18, 31, 2, 2), '5': (31, 16, 30, 1, 1, 17, 14),
    '6': (6, 8, 16, 30, 17, 17, 14), '7': (31, 1, 2, 4, 8, 8, 8), '8': (14, 17, 17, 14, 17, 17, 14),
    '9': (14, 17, 17, 15, 1, 2, 12), ' ': (0,) * 7, ',': (0, 0, 0, 0, 12, 4, 8), '.': (0, 0, 0, 0, 0, 12, 12),
    "'": (12, 4, 8, 0, 0, 0, 0), '(': (2, 4, 8, 8, 8, 4, 2), ')': (8, 4, 2, 2, 2, 4, 8), '-': (0, 0, 0, 31, 0, 0, 0),
    '<': (2, 4, 8, 16, 8, 4, 2), '>': (8, 4, 2, 1, 2, 4, 8), '=': (0, 0, 31, 0, 31, 0, 0), ':': (0, 12, 12, 0, 12, 12, 0),
    '/': (1, 1, 2, 4, 8, 16, 16)}

def _scrivi(im, x, y, testo, s=2, colore=(0.1, 0.1, 0.1)):
    """Scrive 'testo' (maiuscole) nell'immagine RGB im (righe dall'alto) con l'angolo in alto a sinistra in (x, y)."""
    for ch in testo.upper():
        righe = _FONT.get(ch, _FONT[' '])
        for r, bits in enumerate(righe):
            for c in range(5):
                if bits & (16 >> c):
                    im[y + r * s:y + (r + 1) * s, x + c * s:x + (c + 1) * s] = colore
        x += 6 * s
    return x

def _legenda(w, voci, titolo, scala_m=None):
    """Riquadro della legenda largo w px (righe dall'alto): titolo, barra della scala, voci (colore, testo) su due
    colonne."""
    s = 2; riga = 13 * s; righe = (len(voci) + 1) // 2
    h = 16 + riga * (righe + 1) + 10
    im = np.ones((h, w, 3), np.float32) * 0.96
    im[:2] = 0.3
    x = _scrivi(im, 12, 10, titolo, s)
    if scala_m:   # barra della scala: (metri, pixel)
        m, px = scala_m; x0 = x + 30
        im[10 + 3 * s:10 + 5 * s, x0:x0 + px] = 0.1; im[10:10 + 7 * s, x0:x0 + 2] = 0.1; im[10:10 + 7 * s, x0 + px - 2:x0 + px] = 0.1
        _scrivi(im, x0 + px + 10, 10, f"{m} M", s)
    col = w // 2
    for k, (colore, testo) in enumerate(voci):
        x0 = 12 + (k // righe) * col; y0 = 16 + riga * (1 + k % righe)
        im[y0 - 2:y0 + 7 * s + 2, x0 - 2:x0 + 30] = 0.2
        im[y0:y0 + 7 * s, x0:x0 + 28] = colore
        _scrivi(im, x0 + 40, y0, testo, s)
    return im

class Percorsi:
    """Raster degli ostacoli (fissi e degli elementi dell'interno, con il proprietario di ogni cella) e analisi."""
    def __init__(self, inn):
        self.inn = inn; G = self.G = _Griglia(); N = G.nx * G.ny
        self.dentro = np.zeros(N, bool); self.dentro[G.poligono(MURA)] = True
        # ostacoli e coperture fissi: tutte le mesh della scena tranne il terreno (gli elementi dell'interno non
        # sono ancora oggetti)
        self.fisso = np.zeros(N, bool); self.coperto_f = np.zeros(N, bool)
        self.chi_f = np.full(N, -1, np.int64)   # oggetto che blocca la cella (per riconoscere gli interni)
        vl = bpy.context.view_layer.objects
        self.nomi = [o.name for o in bpy.context.scene.objects]
        for oi, o in enumerate(bpy.context.scene.objects):
            if o.type != 'MESH' or o.name not in vl or o.hide_render or o.name.startswith(P_SUOLO) or not len(o.data.polygons):
                continue
            V, lv, ls, lt = _dati_mesh(o.data, o.matrix_world)
            c, _ = _traccia(G, _sezioni(V, lv, ls, lt)[0]); self.fisso[c] = True; self.chi_f[c] = oi
            self.coperto_f[_coperture(G, V, lv, ls, lt)] = True
            nomi = [sl.material.name if sl.material else '' for sl in o.material_slots]
            liq = np.array([n.startswith(P_LIQUIDI) for n in nomi] or [False])
            if liq.any():
                mi = np.empty(len(ls), np.int64); o.data.polygons.foreach_get('material_index', mi)
                self.fisso[_campiona(G, V, lv, ls, lt, np.nonzero(liq[np.minimum(mi, len(liq) - 1)])[0])] = True
        # strade, piazza, sagrato, piazzetta e strada di ronda: i capi della rete (un vicolo deve arrivarci)
        self.strada = np.zeros(N, bool)
        for (_, larg, punti, _) in STRADE:
            for a, b in zip(punti, punti[1:]):
                a = Vector(a); b = Vector(b); e = (b - a).normalized(); n = Vector((-e.y, e.x)) * larg / 2
                self.strada[G.poligono([tuple(a - n), tuple(b - n), tuple(b + n), tuple(a + n)])] = True
        for (x0, y0, x1, y1) in [(-PIAZZA_X, -PIAZZA_Y, PIAZZA_X, PIAZZA_Y), SAGRATO, PIAZZETTA_POZZO]:
            self.strada[G.poligono([(x0, y0), (x1, y0), (x1, y1), (x0, y1)])] = True
        anello = np.zeros(N, bool); anello[G.poligono([tuple(p) for p in scosta_chiusa(mura_orarie(), -(MARGINE_MURA - 0.5))])] = True
        self.strada |= self.dentro & ~anello
        self.piazza = np.zeros(N, bool)
        self.piazza[G.poligono([(-PIAZZA_X, -PIAZZA_Y), (PIAZZA_X, -PIAZZA_Y), (PIAZZA_X, PIAZZA_Y), (-PIAZZA_X, PIAZZA_Y)])] = True
        self.dati_blocchi = [_dati_bm(bm) for bm in inn.blocchi] if inn else []
        self.cache = {}   # elemento -> (versione, celle bloccate, celle coperte, celle del lotto)
        self.aperti = []   # passaggi aperti: (punti della linea, elementi toccati)
        self.diario = []   # passaggi aperti, per il riassunto e le viste prima/dopo

    # --- raster degli elementi dell'interno ---------------------------------------------------------
    def _geometria_voce(self, v):
        if v['tolto']:
            return None
        if v['nuovo'] is not None:
            return _dati_bm(v['nuovo'])
        V, lv, ls, lt = self.dati_blocchi[v['blocco']]
        # facce del blocco che usano i vertici dell'elemento (ogni costruzione crea vertici nuovi)
        fv = lv[ls]; sel = np.nonzero((fv >= v['v0']) & (fv < v['v1']))[0]
        if not len(sel):
            return None
        lt2 = lt[sel]; ls2 = np.cumsum(np.r_[0, lt2[:-1]])
        lv2 = np.concatenate([lv[a:a + b] for a, b in zip(ls[sel], lt2)])
        return V, lv2, ls2, lt2

    def rasterizza(self):
        G = self.G; N = G.nx * G.ny
        self.blocco = self.fisso.copy(); self.coperto = self.coperto_f.copy(); self.chi = self.chi_f.copy()
        self.padrone = np.full(N, -1, np.int64)       # cella -> elemento dell'interno il cui lotto la copre
        vuoto = np.zeros(0, np.int64)
        for k, v in enumerate(self.inn.voci if self.inn else []):
            if self.cache.get(k, (None,))[0] != v.get('versione', 0):   # celle dell'elemento: solo se e' cambiato
                g = self._geometria_voce(v)
                if g is None:
                    self.cache[k] = (v.get('versione', 0), vuoto, vuoto, vuoto)
                else:
                    lotto = G.poligono(rett_mondo(v['M'], -0.3, -0.3, v['W'] + 0.3, v['D'] + 0.3)) \
                        if v['tipo'] in P_MIN else vuoto   # lotto con 30 cm di margine (smussi e sporti a terra)
                    self.cache[k] = (v.get('versione', 0), _traccia(G, _sezioni(*g)[0])[0], _coperture(G, *g), lotto)
            _, c, cop, lotto = self.cache[k]
            self.blocco[c] = True; self.chi[c] = 1000000 + k; self.coperto[cop] = True; self.padrone[lotto] = k

    # --- analisi ---------------------------------------------------------------------------------------
    def _interno(self, c):
        """Una componente chiusa e' l'interno di un edificio se e' quasi tutta coperta e i muri attorno sono per lo
        piu' di un solo edificio (un vicolo sotto le gronde di due case e' coperto, ma ha due proprietari)."""
        cop = self.coperto[c].mean()
        if cop < 0.6:
            return False
        if cop > 0.9:   # tutto sotto un tetto: anche le case sulle vie, che hanno i muri in comune con le vicine
            return True
        pad = self.padrone[c]   # dentro il lotto di un solo elemento dell'interno (case a schiera: muri in comune)
        if (pad >= 0).mean() > 0.8 and np.unique(pad[pad >= 0], return_counts=True)[1].max() / len(c) > 0.8:
            return True
        G = self.G; j, i = np.divmod(c, G.nx)
        j0, j1, i0, i1 = max(0, j.min() - 2), min(G.ny, j.max() + 3), max(0, i.min() - 2), min(G.nx, i.max() + 3)
        m = np.zeros((j1 - j0, i1 - i0), bool); m[j - j0, i - i0] = True
        bordo = _dilata(m, 2.0) & ~m
        chi = self.chi.reshape(G.ny, G.nx)[j0:j1, i0:i1][bordo]; chi = chi[chi >= 0]
        if not len(chi):
            return True
        _, n = np.unique(chi, return_counts=True)
        return n.max() / len(chi) >= 0.6

    def analizza(self):
        G = self.G; shape = (G.ny, G.nx)
        libero = (~self.blocco) & self.dentro
        bl2 = (~libero).reshape(shape)
        self.persona = ~_dilata(bl2, 1.0).ravel() & libero                       # passaggi da ~0,75 m
        self.largo = ~_dilata(bl2, (LARGHEZZA_VICOLI / 2 - 0.15) / P_PASSO).ravel() & libero   # da LARGHEZZA_VICOLI
        lab, n = _componenti(self.persona, G)
        cont = np.bincount(lab[self.piazza & (lab >= 0)], minlength=n)
        self.principale = lab == int(np.argmax(cont))
        self.isolate = []
        for k in range(n):
            if k == int(np.argmax(cont)):
                continue
            c = np.nonzero(lab == k)[0]
            area = len(c) * P_PASSO ** 2
            if area < 1.5 or self._interno(c):   # briciole e interni delle case
                continue
            self.isolate.append(dict(celle=c, area=area, centro=(float(G.cx.ravel()[c].mean()), float(G.cy.ravel()[c].mean()))))
        # rete larga: componenti non collegate alla piazza da passaggi larghi LARGHEZZA_VICOLI
        labw, nw = _componenti(self.largo, G)
        contw = np.bincount(labw[self.piazza & (labw >= 0)], minlength=nw); kw = int(np.argmax(contw))
        self.rete = labw == kw
        self.strozzate = []
        for k in range(nw):
            if k == kw:
                continue
            c = np.nonzero(labw == k)[0]
            area = len(c) * P_PASSO ** 2
            if area < 2.0 or self._interno(c):
                continue
            self.strozzate.append(dict(celle=c, area=area, centro=(float(G.cx.ravel()[c].mean()), float(G.cy.ravel()[c].mean()))))
        # eccezioni (ECCEZIONI_PERCORSI): strozzature accettate, ne' contate ne' corrette
        self.escluse = []
        for z in list(self.strozzate):
            e = _eccezione_di(z['centro'])
            if e is not None:
                z['eccezione'] = e['nome']; self.escluse.append(z); self.strozzate.remove(z)
        self.ciechi = self._ciechi(self.principale)
        self._costi = None
        return len(self.isolate), len(self.strozzate), len(self.ciechi)

    def _ciechi(self, rete):
        """Rami stretti senza uscita della rete in cui si cammina: si accorcia lo scheletro dai capi liberi (non
        sulle strade) finche' si puo'; i rami tolti piu' lunghi di P_CIECO m e stretti sono vicoli ciechi."""
        G = self.G; shape = (G.ny, G.nx)
        sk = _assottiglia(rete.reshape(shape)); fermo = self.strada.reshape(shape)
        tolto = np.full(shape, 0, np.int32); it = 0
        while True:
            it += 1
            capi = sk & (_vicini8(sk) <= 1) & ~fermo
            if not capi.any():
                break
            tolto[capi] = it; sk = sk & ~capi
        # rami: componenti delle celle tolte; lunghezza = passi di accorciamento; larghezza media dalla dilatazione
        largo2 = ~_dilata((~((~self.blocco) & self.dentro)).reshape(shape), P_STRETTO / P_PASSO).ravel()
        lab, n = _componenti((tolto > 0).ravel(), G)
        rami = []
        tf = tolto.ravel()
        for k in range(n):
            c = np.nonzero(lab == k)[0]
            lung = (tf[c].max() - tf[c].min() + 1) * P_PASSO
            if lung < P_CIECO or largo2[c].mean() > 0.3:
                continue
            punta = c[np.argmin(tf[c])]
            rami.append(dict(celle=c, lung=float(lung), punta=int(punta),
                             centro=(float(G.cx.ravel()[punta]), float(G.cy.ravel()[punta]))))
        return rami

    # --- correzioni --------------------------------------------------------------------------------------
    def _cammino(self, sorgenti, bersaglio, finestra=60.0, rilassato=False):
        t = time.time()
        try:
            return self._cammino_(sorgenti, bersaglio, finestra, rilassato)
        finally:
            self.t_cammino += time.time() - t

    def _cammino_(self, sorgenti, bersaglio, finestra=60.0, rilassato=False):
        """Percorso di costo minimo dalle celle 'sorgenti' a una cella 'bersaglio' (maschera piatta): libero largo
        1, libero stretto 4, lotto di un elemento dell'interno P_COSTO, ostacolo fisso o fuori dalle mura impossibile."""
        G = self.G; nx = G.nx
        cx = G.cx.ravel()[sorgenti]; cy = G.cy.ravel()[sorgenti]
        x0, x1, y0, y1 = cx.min() - finestra, cx.max() + finestra, cy.min() - finestra, cy.max() + finestra
        if self._costi is None:
            shape = (G.ny, G.nx); r = (LARGHEZZA_VICOLI / 2 - 0.15) / P_PASSO
            tipi = np.array([P_COSTO.get(v['tipo'], 0.0) for v in self.inn.voci] + [0.0])
            dentro_lotto = self.padrone >= 0
            vicino_lotto = _dilata(dentro_lotto.reshape(shape), r).ravel()
            costo = np.where(self.largo, 1.0, np.where(vicino_lotto, 4.0 + 0.5 * P_COSTO['rimessa'], 4.0))
            costo[dentro_lotto] = np.maximum(costo[dentro_lotto], tipi[self.padrone[dentro_lotto]])
            # ostacoli fissi (e la fascia dove un corridoio largo LARGHEZZA_VICOLI li toccherebbe), ostacoli fuori
            # dai lotti dell'interno e fuori dalle mura: non si passa
            fissi = self.fisso | (self.blocco & ~dentro_lotto) | ~self.dentro
            vietato = _dilata(fissi.reshape(shape), r).ravel() | ~self.dentro
            vietato &= ~self.largo   # dove gia' e' largo si passa comunque
            self._costi = (costo, vietato, fissi)
        costo, vietato, fissi = self._costi
        # rilassato (solo per le zone isolate in fessure fra edifici fissi): si evitano solo gli ostacoli fissi
        vietato = fissi.copy() if rilassato else vietato.copy(); vietato[sorgenti] = False
        # finestra attorno alle sorgenti, in liste piatte (molto piu' veloce di dizionari e array numpy cella per cella)
        a0 = max(0, int((x0 - G.x0) / P_PASSO)); a1 = min(nx - 1, int((x1 - G.x0) / P_PASSO))
        b0 = max(0, int((y0 - G.y0) / P_PASSO)); b1 = min(G.ny - 1, int((y1 - G.y0) / P_PASSO))
        wn = a1 - a0 + 1; wm = b1 - b0 + 1
        sel = (np.arange(b0, b1 + 1)[:, None] * nx + np.arange(a0, a1 + 1)[None, :]).ravel()
        cw = np.where(vietato[sel], -1.0, costo[sel]).tolist(); bw = bersaglio[sel].tolist()
        inf = 1e18; dist = [inf] * (wn * wm); da = [-1] * (wn * wm); h = []
        for g in sorgenti:
            jj, ii = divmod(int(g), nx)
            if a0 <= ii <= a1 and b0 <= jj <= b1:
                l = (jj - b0) * wn + (ii - a0); dist[l] = 0.0; h.append((0.0, l))
        heapq.heapify(h)
        passi = ((1, 0, 1.0), (-1, 0, 1.0), (0, 1, 1.0), (0, -1, 1.0),
                 (1, 1, 1.414), (1, -1, 1.414), (-1, 1, 1.414), (-1, -1, 1.414))
        pop, push = heapq.heappop, heapq.heappush
        while h:
            d, l = pop(h)
            if d > dist[l]:
                continue
            if bw[l]:
                cam = [l]
                while da[cam[-1]] >= 0:
                    cam.append(da[cam[-1]])
                return [(b0 + q // wn) * nx + a0 + q % wn for q in cam[::-1]], d
            j, i = divmod(l, wn)
            for di, dj, w in passi:
                i2 = i + di; j2 = j + dj
                if i2 < 0 or j2 < 0 or i2 >= wn or j2 >= wm:
                    continue
                l2 = j2 * wn + i2; c = cw[l2]
                if c < 0:
                    continue
                d2 = d + w * c
                if d2 < dist[l2]:
                    dist[l2] = d2; da[l2] = l; push(h, (d2, l2))
        return None, None

    def apri(self, cam):
        t = time.time()
        try:
            return self._apri(cam)
        finally:
            self.t_apri += time.time() - t

    def _apri(self, cam):
        """Corridoio largo LARGHEZZA_VICOLI attorno al percorso: gli elementi dell'interno che ci entrano si
        accorciano (si tiene la parte piu' grande fuori dal corridoio) o si tolgono. Restituisce gli elementi toccati."""
        G = self.G; r = LARGHEZZA_VICOLI / 2 + 0.1
        cam = np.asarray(cam); cam = cam[~self.largo[cam]]   # dove e' gia' largo non serve toccare nulla
        if not len(cam):
            return []
        px = G.cx.ravel()[cam]; py = G.cy.ravel()[cam]
        toccati = []
        for k, v in enumerate(self.inn.voci):
            if v['tolto'] or v['tipo'] not in P_MIN:
                continue
            W, D = v['W'], v['D']
            A = np.array(v['M']); c0 = A[:2, 3]; R2 = A[:2, :2]
            raggio_lotto = math.hypot(W, D)
            vic = np.hypot(px - c0[0], py - c0[1]) < raggio_lotto + r
            if not vic.any():
                continue
            q = (np.stack([px[vic], py[vic]], 1) - c0) @ R2   # coordinate del lotto (rotazione pura)
            dx = np.maximum(np.maximum(-q[:, 0], q[:, 0] - W), 0); dy = np.maximum(np.maximum(-q[:, 1], q[:, 1] - D), 0)
            q = q[np.hypot(dx, dy) < r]
            if not len(q):
                continue
            a0, b0, w, d = _taglio(q, W, D, r, P_MIN[v['tipo']])
            if w is None:   # troppo piccolo quel che resta: si toglie e il lotto diventa lastricato
                self.inn.pavimenta(v['M'], 0, 0, W, D); v['tolto'] = True; v['esito'] = 'tolto'
            else:
                # il resto del lotto diventa lastricato di vicolo (fino a quattro strisce attorno al pezzo tenuto)
                for (x0, y0, x1, y1) in ((0, 0, a0, D), (a0 + w, 0, W, D), (a0, 0, a0 + w, b0), (a0, b0 + d, a0 + w, D)):
                    if x1 - x0 > 0.01 and y1 - y0 > 0.01:
                        self.inn.pavimenta(v['M'], x0, y0, x1, y1)
                v['M'] = v['M'] @ T(a0, b0, 0); v['W'], v['D'] = w, d; v['esito'] = 'accorciato'
                ricostruisci(v)
            v['versione'] = v.get('versione', 0) + 1
            toccati.append(k)
        return toccati

    def correggi(self):
        """Un giro di correzioni: zone isolate, strozzature e vicoli ciechi. Restituisce i passaggi aperti."""
        aperti = 0; self.t_cammino = 0.0; self.t_apri = 0.0
        bersaglio = self.rete.copy()
        for isolata, z in [(True, z) for z in self.isolate] + [(False, z) for z in self.strozzate]:
            cam, costo = self._cammino(z['celle'], bersaglio)
            if cam is None and isolata:   # fessura fra edifici fissi: si apre almeno il fondo
                cam, costo = self._cammino(z['celle'], self.principale, rilassato=True)
            if cam is None:
                z['esito'] = 'impossibile'; continue
            tocc = self.apri(cam)
            z['esito'] = f'aperto ({len(tocc)} elementi)' if tocc else 'gia\' aperto: ' + self._chi_stringe(cam)
            self.aperti.append((cam, tocc)); aperti += bool(tocc)
            if tocc:
                self.diario.append(dict(zona=z['centro'], area=z['area'], tipo='isolata' if isolata else 'stretta',
                                        da=self._xy(cam[0]), a=self._xy(cam[-1]), elementi=len(tocc),
                                        linea=[self._xy(c) for c in cam[::4]]))
        for rm in self.ciechi:
            # oltre la punta: una parte della rete lontana dal ramo (lungo la rete almeno 3 volte il ramo)
            G = self.G
            vic = np.zeros_like(self.rete)
            vic[self._dintorni(rm['punta'], 3 * rm['lung'] + 6.0)] = True
            ber = self.rete & ~vic
            cam, costo = self._cammino(np.array([rm['punta']]), ber, finestra=25.0)
            if cam is None or costo > 700:
                rm['esito'] = 'lasciato'; continue
            tocc = self.apri(np.concatenate([rm['celle'], cam]))   # il ramo si allarga e prosegue fino alla rete
            if tocc:
                self.diario.append(dict(zona=rm['centro'], area=rm['lung'], tipo='cieco', da=self._xy(cam[0]),
                                        a=self._xy(cam[-1]), elementi=len(tocc)))
            rm['esito'] = f'aperto ({len(tocc)} elementi)' if tocc else 'lasciato'
            if tocc:
                self.aperti.append((cam, tocc)); aperti += 1
        return aperti

    def mura_fessura(self, z):
        """Zona isolata che nessun taglio apre (una fessura fra case sulle vie): si chiude con un muro di
        riempimento in pietra alto come un piano, orientato come la fessura (assi principali delle sue celle)."""
        G = self.G; x = G.cx.ravel()[z['celle']]; y = G.cy.ravel()[z['celle']]
        c = np.array([x.mean(), y.mean()]); P = np.stack([x, y], 1) - c
        _, vec = np.linalg.eigh(P.T @ P); e = vec[:, 1]; a = math.atan2(e[1], e[0])
        u = P @ np.array([math.cos(a), math.sin(a)]); w = P @ np.array([-math.sin(a), math.cos(a)])
        m = 0.35   # mezza cella e un po' di muro dentro le case accanto
        M = T(c[0], c[1], 0) @ RZ(a)
        inn = self.inn; v = inn._voce('chiusura', u.max() - u.min() + 2 * m, w.max() - w.min() + 2 * m, M)
        box(inn.det, (u.min() - m, w.min() - m, 0.0), (u.max() + m, w.max() + m, 3.1), I['pietra_muro'], M)
        box(inn.det, (u.min() - m - 0.05, w.min() - m - 0.05, 3.1), (u.max() + m + 0.05, w.max() + m + 0.05, 3.25),
            I['pietra_cornici'], M)
        inn._registra(v); v['esito'] = 'murata'
        self.dati_blocchi[v['blocco']] = _dati_bm(inn.det)   # il blocco ha facce nuove: si rilegge
        z['esito'] = 'murata'

    def applica_eccezioni(self):
        """Prima del controllo: toglie gli elementi dell'interno indicati in ECCEZIONI_PERCORSI ('togli'); il loro
        lotto diventa lastricato. Nessun numero casuale. Annota in e['tolti'] cosa ha tolto (o cosa manca)."""
        self.tolti_eccezioni = {}
        for e in ECCEZIONI_PERCORSI:
            fatti = []
            for p in e.get('togli', ()):
                vicine = []
                for v in self.inn.voci:
                    if v['tolto'] or v['tipo'] not in P_MIN:
                        continue
                    c = v['M'] @ Vector((v['W'] / 2, v['D'] / 2, 0))
                    d = math.hypot(c.x - p[0], c.y - p[1])
                    if d <= 1.5:
                        vicine.append((d, v, c))
                if not vicine:
                    fatti.append(f"NESSUN elemento dell'interno entro 1,5 m da {p}: da ricontrollare")
                    continue
                _, v, c = min(vicine, key=lambda t: t[0])
                self.inn.pavimenta(v['M'], 0, 0, v['W'], v['D'])
                v['tolto'] = True; v['esito'] = 'tolto (eccezione)'; v['versione'] = v.get('versione', 0) + 1
                fatti.append(f"tolta {v['tipo']} ({c.x:.1f}; {c.y:.1f}) {v['W']:.1f} x {v['D']:.1f} m")
            self.tolti_eccezioni[e['nome']] = fatti

    def larghezza_passaggio(self, da, rett, passo=0.05):
        """Larghezza del passaggio piu' largo dal punto 'da' a una strada dentro il riquadro 'rett': la piu' grande
        w per cui le celle libere a piu' di w/2 dagli ostacoli (come per la rete larga) collegano 'da' alla strada."""
        G = self.G; x0, y0, x1, y1 = rett
        i0, i1 = max(0, int((x0 - G.x0) / P_PASSO)), min(G.nx, int((x1 - G.x0) / P_PASSO) + 1)
        j0, j1 = max(0, int((y0 - G.y0) / P_PASSO)), min(G.ny, int((y1 - G.y0) / P_PASSO) + 1)
        sh = (G.ny, G.nx)
        libero = ((~self.blocco) & self.dentro).reshape(sh)[j0:j1, i0:i1]
        strada = self.strada.reshape(sh)[j0:j1, i0:i1]
        cx = G.cx[j0:j1, i0:i1]; cy = G.cy[j0:j1, i0:i1]
        vicino_da = np.hypot(cx - da[0], cy - da[1]) <= 1.0
        for w in np.arange(2 * LARGHEZZA_VICOLI, 0.75 - 1e-6, -passo):
            ok = ~_dilata(~libero, max(0.0, (w / 2 - 0.15) / P_PASSO)) & libero
            seme = np.argwhere(ok & vicino_da)
            if not len(seme):
                continue
            visto = np.zeros_like(ok); coda = [tuple(s) for s in seme]
            for s in coda:
                visto[s] = True
            while coda:   # riempimento a 4 vicini dentro il riquadro
                a, b = coda.pop()
                if strada[a, b]:
                    return round(float(w), 2)
                for aa, bb in ((a + 1, b), (a - 1, b), (a, b + 1), (a, b - 1)):
                    if 0 <= aa < ok.shape[0] and 0 <= bb < ok.shape[1] and ok[aa, bb] and not visto[aa, bb]:
                        visto[aa, bb] = True; coda.append((aa, bb))
        return None

    def stampa_eccezioni(self):
        """Elenco delle eccezioni con il motivo, cosa hanno fatto in questa generazione e, per i passaggi
        accettati sotto LARGHEZZA_VICOLI, la larghezza misurata sulla scena finale."""
        print(f"Eccezioni al controllo dei percorsi (ECCEZIONI_PERCORSI): {len(ECCEZIONI_PERCORSI)}")
        for e in ECCEZIONI_PERCORSI:
            print(f"  - {e['nome']}: {e['motivo']}")
            for f in getattr(self, 'tolti_eccezioni', {}).get(e['nome'], []):
                print("      ", f)
            if 'passaggio' in e:
                w = self.larghezza_passaggio(e['da'], e['passaggio'])
                esito = ("NON COLLEGATO alla strada" if w is None else
                         f"largo circa {w:.2f} m (accettato da {e['larghezza']:.2f} m)" +
                         ("" if w + 1e-6 >= e['larghezza'] else " SOTTO LA LARGHEZZA ACCETTATA"))
                print(f"       passaggio da {e['da']} alla strada: {esito}")
            esc = [z for z in getattr(self, 'escluse', []) if z['eccezione'] == e['nome']]
            print(f"       strozzature escluse dal controllo dei {LARGHEZZA_VICOLI:g} m: {len(esc)}",
                  ", ".join(f"({z['centro'][0]:.1f}; {z['centro'][1]:.1f}) {z['area']:.1f} m2" for z in esc))

    def _xy(self, c):
        return (round(float(self.G.cx.ravel()[c]), 2), round(float(self.G.cy.ravel()[c]), 2))

    def _chi_stringe(self, cam):
        """Diagnosi: chi blocca le celle entro 1,25 m dai punti stretti del percorso (nomi degli oggetti o tipi)."""
        G = self.G; cam = np.asarray(cam); cam = cam[~self.largo[cam]]
        m = np.zeros(G.nx * G.ny, bool); m[cam] = True
        m = _dilata(m.reshape(G.ny, G.nx), LARGHEZZA_VICOLI / 2 / P_PASSO).ravel() & (self.blocco | ~self.dentro)
        chi = {}
        for c in np.nonzero(m)[0]:
            k = int(self.chi[c])
            n = 'fuori dalle mura' if not self.dentro[c] else (self.inn.voci[k - 1000000]['tipo'] if k >= 1000000 else
                                                                 (self.nomi[k] if k >= 0 else '?'))
            chi[n] = chi.get(n, 0) + 1
        return str(sorted(chi.items(), key=lambda x: -x[1])[:4])

    def _dintorni(self, s, lim):
        """Celle della rete di chi cammina entro 'lim' m di cammino dalla cella s."""
        G = self.G; nx = G.nx; dist = {s: 0.0}; coda = [s]; h = 0
        while h < len(coda):
            c = coda[h]; h += 1; j, i = divmod(c, nx)
            for d in (c - 1, c + 1, c - nx, c + nx):
                if 0 <= d < self.principale.size and self.principale[d] and d not in dist and dist[c] + P_PASSO <= lim:
                    dist[d] = dist[c] + P_PASSO; coda.append(d)
        return np.array(list(dist.keys()), np.int64)

    def controlla_scale(self):
        """Regola delle scale (SCALE, registra_scala): davanti al primo gradino, su tutta la larghezza della rampa,
        almeno P_SCALA_LIBERO m senza ostacoli. Misura sulla geometria (sezioni a P_SCALA_QUOTE di oggetti ed
        elementi dell'interno vicini), non sulla griglia; segnala soltanto, non corregge."""
        t = time.time(); esiti = []
        for sc in SCALE:
            px, py = sc['piede']; vx, vy = sc['verso']; h = sc['larg'] / 2 - 0.02   # i muri ai fianchi non contano
            ux, uy = -vx, -vy; nx_, ny_ = -vy, vx                                    # davanti (fuori) e di traverso
            angoli = [(px + ux * u + nx_ * w, py + uy * u + ny_ * w) for u in (0.0, P_SCALA_LIBERO) for w in (-h, h)]
            x0 = min(a[0] for a in angoli) - 0.5; x1 = max(a[0] for a in angoli) + 0.5
            y0 = min(a[1] for a in angoli) - 0.5; y1 = max(a[1] for a in angoli) + 0.5
            fonti = []
            for o in bpy.context.scene.objects:
                if o.type != 'MESH' or o.hide_render or o.name.startswith(P_SUOLO) or not len(o.data.polygons):
                    continue
                bb = [o.matrix_world @ Vector(c) for c in o.bound_box]
                if max(v.x for v in bb) < x0 or min(v.x for v in bb) > x1 or max(v.y for v in bb) < y0 or min(v.y for v in bb) > y1:
                    continue
                fonti.append((o.name, _dati_mesh(o.data, o.matrix_world)))
            for k, v in enumerate(self.inn.voci if self.inn else []):
                r = rett_mondo(v['M'], 0, 0, v['W'], v['D'])
                if max(q[0] for q in r) < x0 or min(q[0] for q in r) > x1 or max(q[1] for q in r) < y0 or min(q[1] for q in r) > y1:
                    continue
                g = self._geometria_voce(v)
                if g is not None:
                    cx = sum(q[0] for q in r) / 4; cy = sum(q[1] for q in r) / 4
                    fonti.append((f"{v['tipo']} dell'interno ({cx:.1f}; {cy:.1f})", g))
            libero, chi = P_SCALA_LIBERO, None
            for nome, g in fonti:
                S_ = _sezioni(*g, quote=P_SCALA_QUOTE)[0]
                if not len(S_):
                    continue
                # coordinate della scala: u = distanza davanti al gradino, w = di traverso; tratto di segmento con
                # |w| <= h e u >= 0,02 (dietro lo spigolo c'e' la scala stessa); il minimo di u e' a un estremo
                u0 = (S_[:, 0] - px) * ux + (S_[:, 1] - py) * uy; u1 = (S_[:, 2] - px) * ux + (S_[:, 3] - py) * uy
                w0 = (S_[:, 0] - px) * nx_ + (S_[:, 1] - py) * ny_; w1 = (S_[:, 2] - px) * nx_ + (S_[:, 3] - py) * ny_
                lo = np.zeros(len(S_)); hi = np.ones(len(S_))
                for a0, a1, lim, segno in ((w0, w1, h, 1), (w0, w1, -h, -1), (u0, u1, 0.02, -1)):
                    # vincolo segno * (a(s) - lim) <= 0 con a(s) = a0 + (a1 - a0) s
                    d = segno * (a1 - a0); c = segno * (a0 - lim)   # c + d s <= 0
                    with np.errstate(divide='ignore', invalid='ignore'):
                        s_ = -c / d
                    lo = np.where(d < 0, np.maximum(lo, s_), lo); hi = np.where(d > 0, np.minimum(hi, s_), hi)
                    lo = np.where((d == 0) & (c > 0), 2.0, lo)
                ok = lo <= hi
                if not ok.any():
                    continue
                um = np.minimum(u0 + (u1 - u0) * lo, u0 + (u1 - u0) * hi)[ok]
                i = int(np.argmin(um))
                if um[i] < libero:
                    libero, chi = float(um[i]), nome
            esiti.append(dict(nome=sc['nome'], piede=(round(px, 2), round(py, 2)), libero=round(libero, 2), chi=chi,
                              davanti=[(px + ux * u + nx_ * w, py + uy * u + ny_ * w) for u, w in
                                       ((0.0, -h), (P_SCALA_LIBERO, -h), (P_SCALA_LIBERO, h), (0.0, h))]))
        self.scale = esiti
        corte = [e for e in esiti if e['libero'] < P_SCALA_LIBERO]
        print(f"Scale: {len(esiti)}, con meno di {P_SCALA_LIBERO} m liberi davanti al primo gradino: {len(corte)}",
              round(time.time() - t, 1), "s")
        for e in corte:
            print(f"   ATTENZIONE {e['nome']} (piede {e['piede'][0]}; {e['piede'][1]}): {e['libero']:.2f} m liberi, "
                  f"poi {e['chi']}")
        return corte

    def mappa(self, percorso_file, scala=2):
        """Pianta dall'alto: ostacoli, rete larga (verde), passaggi stretti, zone isolate (rosso), vicoli ciechi
        (arancio) e passaggi aperti (azzurro). PNG con il nord in alto."""
        G = self.G; img = np.zeros((G.ny * G.nx, 3), np.float32); C = P_COLORI
        img[:] = C['fondo']                                 # dentro le mura ma troppo stretto per passare
        img[~self.dentro] = C['fuori']
        img[self.persona] = C['chiuso']                     # interni delle case e spazi chiusi coperti
        img[self.principale] = C['stretto']                 # dove si arriva camminando dalla piazza
        img[self.rete] = C['rete']                          # ... con passaggi larghi almeno LARGHEZZA_VICOLI
        img[self.strada & self.dentro & ~self.blocco] = C['strada']
        img[self.blocco] = C['costruzioni']
        img[(self.padrone >= 0) & self.blocco] = C['interno']
        for z in self.isolate: img[z['celle']] = C['isolata']
        for z in self.strozzate: img[z['celle']] = C['strozzata']
        for z in getattr(self, 'escluse', []): img[z['celle']] = C['eccezione']
        for rm in self.ciechi: img[rm['celle']] = C['cieco']
        for cam, _ in self.aperti:
            m = np.zeros(G.nx * G.ny, bool); m[cam] = True
            m = _dilata(m.reshape(G.ny, G.nx), 2.0).ravel(); img[m] = C['aperto']
        cx, cy = G.cx.ravel(), G.cy.ravel()
        for e in getattr(self, 'scale', []):   # scale: spazio davanti al primo gradino e un anello per trovarle
            col = C['scala_ok'] if e['libero'] >= P_SCALA_LIBERO else C['scala_corta']
            img[G.poligono(e['davanti'])] = col
            r = np.hypot(cx - e['piede'][0], cy - e['piede'][1]); img[(r > 2.6) & (r < 3.0)] = col
        im = img.reshape(G.ny, G.nx, 3).repeat(scala, 0).repeat(scala, 1)   # riga 0 = sud: in basso nel PNG
        lv = f"{LARGHEZZA_VICOLI:g}".replace('.', ',')
        voci = [(C['rete'], f"CALPESTABILE, PASSAGGI DA {lv} M IN SU"), (C['stretto'], "CALPESTABILE SOLO DA PASSAGGI PIU' STRETTI"),
                (C['strada'], "STRADE, PIAZZA, SAGRATO, STRADA DI RONDA"), (C['fondo'], "TROPPO STRETTO PER PASSARE (< 75 CM)"),
                (C['chiuso'], "SPAZI CHIUSI (INTERNI DELLE CASE)"), (C['fuori'], "FUORI DALLE MURA"),
                (C['costruzioni'], "OSTACOLI: MURI, MURA, OGGETTI"), (C['interno'], "CASE, RIMESSE, ORTI DELL'INTERNO"),
                (C['aperto'], "PASSAGGI APERTI DALLE CORREZIONI"), (C['isolata'], "ZONE ISOLATE"),
                (C['strozzata'], f"STROZZATURE (ACCESSI < {lv} M)"), (C['cieco'], "VICOLI CIECHI"),
                (C['eccezione'], "STROZZATURE ACCETTATE (ECCEZIONI)"),
                (C['scala_ok'], f"SCALE: DAVANTI AL PRIMO GRADINO {P_SCALA_LIBERO:g} M LIBERI (CERCHIO)".replace('.', ',')),
                (C['scala_corta'], f"SCALE CON MENO DI {P_SCALA_LIBERO:g} M LIBERI (SEGNALATE)".replace('.', ','))]
        leg = _legenda(im.shape[1], voci, "MAPPA DEI PERCORSI - NORD IN ALTO", (10, int(round(10 / P_PASSO * scala))))
        im = np.concatenate([leg[::-1], im], 0)             # legenda sotto la pianta
        h, w = im.shape[:2]
        rgba = np.concatenate([im, np.ones((h, w, 1), np.float32)], 2)
        bi = bpy.data.images.new("mappa_percorsi", w, h, alpha=False)
        bi.pixels.foreach_set(rgba.ravel()); bi.filepath_raw = percorso_file; bi.file_format = 'PNG'; bi.save()
        bpy.data.images.remove(bi)

def _taglio(q, W, D, r, minimi, passo=0.25):
    """Il rettangolo piu' grande dentro il lotto W x D, attaccato a un lato o a un angolo, lontano almeno r da tutti
    i punti q (coordinate del lotto). Restituisce (x0, y0, larghezza, profondita') o (0, 0, None, None)."""
    lw, ld, la = minimi
    xs = np.arange(0.0, W + 1e-6, passo); ys = np.arange(0.0, D + 1e-6, passo)
    xs = np.append(xs, W) if xs[-1] < W - 1e-6 else xs; ys = np.append(ys, D) if ys[-1] < D - 1e-6 else ys
    meglio = (0.0, 0, 0, None, None)
    # candidati: [x0, x1] x [y0, y1] con x0 = 0 o x1 = W e y0 = 0 o y1 = D (lati e angoli), un taglio per asse
    for x0s, x1s in ((np.zeros(1), xs), (xs, np.full(1, W))):
        for y0s, y1s in ((np.zeros(1), ys), (ys, np.full(1, D))):
            X0, X1, Y0, Y1 = np.meshgrid(x0s, x1s, y0s, y1s, indexing='ij')
            X0, X1, Y0, Y1 = X0.ravel(), X1.ravel(), Y0.ravel(), Y1.ravel()
            w, d = X1 - X0, Y1 - Y0
            ok = (w >= lw) & (d >= ld) & (w * d >= la)
            if not ok.any():
                continue
            X0, X1, Y0, Y1, w, d = X0[ok], X1[ok], Y0[ok], Y1[ok], w[ok], d[ok]
            ddx = np.maximum(np.maximum(X0[:, None] - q[None, :, 0], q[None, :, 0] - X1[:, None]), 0)
            ddy = np.maximum(np.maximum(Y0[:, None] - q[None, :, 1], q[None, :, 1] - Y1[:, None]), 0)
            libero = (np.hypot(ddx, ddy) >= r).all(axis=1)
            if libero.any():
                i = np.argmax(np.where(libero, w * d, -1))
                if w[i] * d[i] > meglio[0]:
                    meglio = (w[i] * d[i], float(X0[i]), float(Y0[i]), float(w[i]), float(d[i]))
    return meglio[1:]

def ricostruisci(v):
    """Rifa' un elemento dell'interno con le misure nuove e lo stesso stato dei generatori casuali (stessi stile,
    colori e tetto da RNG, stesso verso delle saette da RNG_D); RNG e RNG_D del borgo restano dov'erano, cosi' il
    risultato non dipende dall'ordine in cui le correzioni ricostruiscono le case."""
    global RNG, RNG_D
    vecchio = RNG; RNG = random.Random(); RNG.setstate(v['stato'])
    vecchio_d = RNG_D; RNG_D = random.Random(); RNG_D.setstate(v['stato_d'])
    try:
        if v['nuovo'] is not None:
            v['nuovo'].free()
        bm = nuovo_bm()
        if v['tipo'] == 'casa':
            casa_semplice(bm, v['W'], v['D'], v['n'], v['M'], v['Z'], v.get('porta_extra'))
        elif v['tipo'] == 'rimessa':
            rimessa(bm, v['W'], v['D'], v['M'])
        else:
            v['pezzi'] = orto(bm, v['W'], v['D'], v['M'])
        v['nuovo'] = bm
    finally:
        RNG = vecchio; RNG_D = vecchio_d

def porte_vicoli(inn):
    """PORTE_VICOLI: in fondo ai vicoli ciechi voluti, una porta sulla prima casa dell'interno che si incontra
    proseguendo dritti dal fondo del vicolo, nel posto della facciata piu' vicino (al posto della finestra del
    piano terra). La casa si rifa' con lo stesso stato del generatore casuale: la sequenza del borgo non cambia."""
    for p, verso, motivo in PORTE_VICOLI:
        meglio = None
        for v in inn.voci:
            if v['tolto'] or v['tipo'] != 'casa':
                continue
            Mi = v['M'].inverted()
            q = Mi @ Vector((p[0], p[1], 0)); dq = Mi.to_3x3() @ Vector((verso[0], verso[1], 0)).normalized()
            for f, (L, Mf) in enumerate(facce_casa(v['W'], v['D'])):
                Fi = Mf.inverted(); qf = Fi @ q; df = Fi.to_3x3() @ dq   # x lungo la facciata, -y verso fuori
                if qf.y >= 0 or df.y < 0.3:   # punto dietro la facciata, o si va di sbieco o all'indietro
                    continue
                t = -qf.y / df.y; x = qf.x + t * df.x   # dove il raggio dal fondo del vicolo tocca il muro
                if 0.0 <= x <= L and (meglio is None or t < meglio[0]):
                    meglio = (t, v, f, L, x)
        if meglio is None or meglio[0] > 3.0:
            print(f"Porta in fondo al vicolo {p}: NESSUNA casa dell'interno entro 3 m ({motivo})")
            continue
        d, v, f, L, x = meglio
        nw = max(1, int(L / 2.6)); i = min(nw - 1, max(0, int(x / L * nw)))
        v['porta_extra'] = (f, i); ricostruisci(v); v['versione'] = v.get('versione', 0) + 1
        c = v['M'] @ Vector((v['W'] / 2, v['D'] / 2, 0))
        print(f"Porta in fondo al vicolo {p}: casa ({c.x:.1f}; {c.y:.1f}) {v['W']:.1f} x {v['D']:.1f} m, facciata {f}, "
              f"posto {i + 1} di {nw}, a {d:.1f} m dal fondo del vicolo - {motivo}")

def _dentro_poligoni(Q, polys):
    """Matrice (poligoni x punti): il punto Q[j] sta dentro il poligono polys[i] (regola pari-dispari), tutto insieme."""
    M = np.zeros((len(polys), len(Q)), bool)
    if not len(Q) or not polys:
        return M
    T = np.concatenate(polys); n = np.array([len(P) for P in polys]); fine = np.cumsum(n); inizio = fine - n
    succ = np.arange(1, len(T) + 1); succ[fine - 1] = inizio   # vertice seguente nello stesso poligono
    xa, ya = T[:, 0], T[:, 1]; xb, yb = xa[succ], ya[succ]
    pend = ((xb - xa) / np.where(yb == ya, 1.0, yb - ya))[:, None]
    passo = max(1, int(2e6 // len(xa)))
    for s in range(0, len(Q), passo):
        qx = Q[s:s + passo, 0][None, :]; qy = Q[s:s + passo, 1][None, :]
        c = ((ya[:, None] > qy) != (yb[:, None] > qy)) & (qx < xa[:, None] + (qy - ya[:, None]) * pend)
        M[:, s:s + passo] = np.logical_xor.reduceat(c, inizio, axis=0)
    return M


def _triangola_lati(polys):
    """Triangolazione vincolata di tutti i lati dei poligoni (n, 2): vertici, triangoli (m, 3), baricentri, aree.
    A quale poligono appartiene un triangolo si calcola a parte (baricentro dentro il poligono): l'indicazione della
    triangolazione stessa sbaglia con le facce quasi degeneri."""
    from mathutils.geometry import delaunay_2d_cdt
    vco = []; lati = []
    for P in polys:
        n0 = len(vco); n = len(P); vco += [Vector(p) for p in P]
        lati += [(n0 + e, n0 + (e + 1) % n) for e in range(n)]
    ov, _, of, *_ = delaunay_2d_cdt(vco, lati, [], 0, 1e-7)
    V = np.array([(v.x, v.y) for v in ov]); T = np.array([t for t in of if len(t) == 3], np.int64).reshape(-1, 3)
    a, b, c = V[T[:, 0]], V[T[:, 1]], V[T[:, 2]]
    A = np.abs((b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0])) / 2
    return V, T, (a + b + c) / 3, A


def sovrapposizioni_terreno(taglia=False):
    """Regola: nessuna superficie di terreno ne ha un'altra sotto. Superfici di terreno: facce orizzontali rivolte in
    su, con un materiale P_TERRENO, fra le quote P_TERRENO_QUOTA (selciato, lastricato, terra battuta, ronda, prato,
    vialetti, orti; il suolo erboso di base no: sta sotto tutto e chiude le fessure).
    1) Coppie: in riquadri da P_TERRENO_RIQUADRO m una triangolazione vincolata di tutti i lati; due facce sono
       compagne se il baricentro di un triangolo sta in entrambe (le facce oltre P_TERRENO_GRANDE m2, la campagna:
       compagne delle facce che hanno un vertice dentro).
    2) Per ogni faccia con compagne la triangolazione con le compagne: in ogni triangolo vince la piu' alta (a pari
       quota, entro P_TERRENO_TOLL, l'oggetto venuto dopo nella scena e poi la faccia con indice maggiore).
    Con 'taglia' le facce che perdono qualcosa si rifanno coi soli triangoli dove vincono (vertici originali riusati,
    quota sul piano della faccia, UV dalla mappa affine della faccia, stesso materiale), senza le schegge
    P_TERRENO_SCHEGGIA. Restituisce l'area coperta per coppia (oggetto sotto, oggetto sopra) in m2 e le facce
    tagliate. Nessun numero casuale."""
    t0 = time.time()
    fonti = []; Fk, Fi, Fp, Fpiano, Farea, Fbb = [], [], [], [], [], []
    for o in bpy.context.scene.objects:
        if o.type != 'MESH' or o.hide_render or not len(o.data.polygons):
            continue
        nomi = [s.material.name if s.material else '' for s in o.material_slots]
        if not any(n in P_TERRENO for n in nomi):
            continue
        if min((o.matrix_world @ Vector(c)).z for c in o.bound_box) > P_TERRENO_QUOTA[1]:
            continue
        me = o.data; npo = len(me.polygons); mw = np.array(o.matrix_world); R = mw[:3, :3]
        mi = np.empty(npo, np.int64); me.polygons.foreach_get('material_index', mi)
        sel = np.array([n in P_TERRENO for n in nomi])[np.minimum(mi, len(nomi) - 1)]
        co = np.empty(len(me.vertices) * 3); me.vertices.foreach_get('co', co); co = co.reshape(-1, 3) @ R.T + mw[:3, 3]
        ls = np.empty(npo, np.int64); me.polygons.foreach_get('loop_start', ls)
        lt = np.empty(npo, np.int64); me.polygons.foreach_get('loop_total', lt)
        lv = np.empty(len(me.loops), np.int64); me.loops.foreach_get('vertex_index', lv)
        nr = np.empty(npo * 3); me.polygons.foreach_get('normal', nr); nr = nr.reshape(-1, 3) @ np.linalg.inv(R)
        nr /= np.linalg.norm(nr, axis=1, keepdims=True) + 1e-30
        ar = np.empty(npo); me.polygons.foreach_get('area', ar); ar *= abs(np.linalg.det(R))
        L3 = co[lv]
        zmin = np.minimum.reduceat(L3[:, 2], ls); zmax = np.maximum.reduceat(L3[:, 2], ls)
        sel &= (nr[:, 2] >= 0.99) & (zmin >= P_TERRENO_QUOTA[0]) & (zmax <= P_TERRENO_QUOTA[1]) & (ar >= P_TERRENO_SCHEGGIA[0])
        idx = np.nonzero(sel)[0]
        if not len(idx):
            continue
        k = len(fonti); fonti.append(o)
        p0 = L3[ls[idx]]; a_ = -nr[idx, 0] / nr[idx, 2]; b_ = -nr[idx, 1] / nr[idx, 2]
        Fpiano.append(np.c_[a_, b_, p0[:, 2] - a_ * p0[:, 0] - b_ * p0[:, 1]])
        Fbb.append(np.c_[np.minimum.reduceat(L3[:, 0], ls)[idx], np.minimum.reduceat(L3[:, 1], ls)[idx],
                         np.maximum.reduceat(L3[:, 0], ls)[idx], np.maximum.reduceat(L3[:, 1], ls)[idx]])
        Fk.append(np.full(len(idx), k)); Fi.append(idx); Farea.append(ar[idx])
        Fp += [L3[s:s + n, :2] for s, n in zip(ls[idx], lt[idx])]
    t1 = time.time()
    coppie = {}; tagliate = 0
    if not Fp:
        return coppie, tagliate
    Fk, Fi, Fpiano, Farea, Fbb = (np.concatenate(x) for x in (Fk, Fi, Fpiano, Farea, Fbb))
    # 1) coppie
    compagne = {}
    piccole = np.nonzero(Farea <= P_TERRENO_GRANDE)[0]
    if len(piccole):
        bb = Fbb[piccole]
        L = P_TERRENO_RIQUADRO; X0, Y0 = bb[:, 0].min(), bb[:, 1].min()
        ti0 = np.floor((bb[:, 0] - X0) / L).astype(np.int64); ti1 = np.floor((bb[:, 2] - X0) / L).astype(np.int64)
        tj0 = np.floor((bb[:, 1] - Y0) / L).astype(np.int64); tj1 = np.floor((bb[:, 3] - Y0) / L).astype(np.int64)
        wi = ti1 - ti0 + 1; n = wi * (tj1 - tj0 + 1)
        r = np.repeat(np.arange(len(piccole)), n); q = np.arange(n.sum()) - np.repeat(np.cumsum(n) - n, n)
        chiave = (tj0[r] + q // wi[r]) * 100000 + ti0[r] + q % wi[r]
        o_ = np.argsort(chiave, kind='stable'); chiave, r = chiave[o_], r[o_]
        inizio = np.r_[0, np.nonzero(chiave[1:] != chiave[:-1])[0] + 1, len(chiave)]
        for a_, b_ in zip(inizio[:-1], inizio[1:]):
            if b_ - a_ < 2:
                continue
            tj, ti = divmod(int(chiave[a_]), 100000); x0, y0 = X0 + ti * L, Y0 + tj * L
            ids = piccole[r[a_:b_]]
            _, _, G, A = _triangola_lati([Fp[i] for i in ids])
            G = G[(A > 1e-8) & (G[:, 0] >= x0) & (G[:, 0] < x0 + L) & (G[:, 1] >= y0) & (G[:, 1] < y0 + L)]
            M = _dentro_poligoni(G, [Fp[i] for i in ids])
            M = M[:, M.sum(0) >= 2].astype(np.int32)
            if not M.shape[1]:
                continue
            for x, y in zip(*np.nonzero(np.triu(M @ M.T, 1))):
                compagne.setdefault(int(ids[x]), {int(ids[x])}).add(int(ids[y]))
                compagne.setdefault(int(ids[y]), {int(ids[y])}).add(int(ids[x]))
    grandi = np.nonzero(Farea > P_TERRENO_GRANDE)[0]
    if len(grandi) and len(piccole):
        VV = np.concatenate([Fp[i] for i in piccole]); VF = np.repeat(piccole, [len(Fp[i]) for i in piccole])
        for g in grandi.tolist():
            for f in set(VF[_dentro_poligoni(VV, [Fp[g]])[0]].tolist()):
                compagne.setdefault(g, {g}).add(f); compagne.setdefault(f, {f}).add(g)
    t2 = time.time()
    # 2) per faccia: triangoli dove vince
    nuove = []
    for f in sorted(compagne):
        tutte = [f] + sorted(compagne[f] - {f})
        polys = [Fp[i] for i in tutte]
        V, T, G, A = _triangola_lati(polys)
        D = _dentro_poligoni(G, polys)
        s_ = D[0] & (A > 0)
        T, G, A, D = T[s_], G[s_], A[s_], D[:, s_]
        if not len(T):
            continue
        pi = Fpiano[tutte]
        Z = pi[:, 0:1] * G[:, 0] + pi[:, 1:2] * G[:, 1] + pi[:, 2:3]
        punti = np.round(Z / P_TERRENO_TOLL) * 1e9 + Fk[tutte][:, None] * 1e7 + Fi[tutte][:, None]
        top = np.where(D, punti, -np.inf).argmax(0)
        perso = top != 0
        if not perso.any():
            continue
        tagliate += 1
        for x in np.unique(top[perso]).tolist():
            kk = (fonti[Fk[f]].name, fonti[Fk[tutte[x]]].name)
            coppie[kk] = coppie.get(kk, 0.0) + float(A[top == x].sum())
        if taglia:
            a, b, c = V[T[:, 0]], V[T[:, 1]], V[T[:, 2]]
            lato = np.max([np.hypot(*(a - b).T), np.hypot(*(b - c).T), np.hypot(*(c - a).T)], 0)
            tieni = ~perso & (A >= P_TERRENO_SCHEGGIA[0]) & (2 * A / np.maximum(lato, 1e-12) >= P_TERRENO_SCHEGGIA[1])
            nuove.append((f, V, T[tieni]))
    t3 = time.time()
    if taglia and nuove:
        bms = {}
        for f, _, _ in nuove:
            k = int(Fk[f])
            if k not in bms:
                bm = bmesh.new(); bm.from_mesh(fonti[k].data); bm.faces.ensure_lookup_table(); bms[k] = bm
        dati = []
        for f, V, T in nuove:
            k = int(Fk[f]); bm = bms[k]; bf = bm.faces[int(Fi[f])]; Pf = Fp[f]
            A_ = np.c_[Pf, np.ones(len(Pf))]
            mappe = [(lay, np.linalg.lstsq(A_, np.array([tuple(l[lay].uv) for l in bf.loops]), rcond=None)[0])
                     for lay in bm.loops.layers.uv.values()]
            esistenti = {(round(p[0], 6), round(p[1], 6)): v for p, v in zip(Pf, bf.verts)}
            dati.append((f, V, T, bf, mappe, esistenti, bf.material_index, bf.smooth))
        per_bm = {}; sciolti = {}
        for f, _, _, bf, *_ in dati:
            per_bm.setdefault(int(Fk[f]), []).append(bf)
            sciolti.setdefault(int(Fk[f]), {}).update(dict.fromkeys(bf.edges))
        for k, fs in per_bm.items():
            bmesh.ops.delete(bms[k], geom=fs, context='FACES_ONLY')
        nvs = {}   # vertici nuovi per oggetto (posizione al micron): condivisi fra le facce rifatte accanto
        for f, V, T, _, mappe, esistenti, mat, liscia in dati:
            k = int(Fk[f]); piano = Fpiano[f]
            o = fonti[k]; bm = bms[k]; mw = o.matrix_world; inv = mw.inverted(); mn = mw.to_3x3()
            nv = nvs.setdefault(k, {})
            def vert(i):
                x, y = V[i]; key = (round(x, 6), round(y, 6))
                if key in esistenti and esistenti[key].is_valid:
                    return esistenti[key]
                z = piano[0] * x + piano[1] * y + piano[2]; k3 = key + (round(z, 5),)
                if k3 not in nv or not nv[k3].is_valid:
                    nv[k3] = bm.verts.new(inv @ Vector((x, y, z)))
                return nv[k3]
            for t in T:
                vs = [vert(i) for i in t]
                if len(set(vs)) < 3:
                    continue
                try:
                    nf = bm.faces.new(vs)
                except ValueError:   # faccia gia' presente
                    continue
                nf.material_index = mat; nf.smooth = liscia; nf.normal_update()
                if (mn @ nf.normal).z < 0:
                    nf.normal_flip()
                for lay, M in mappe:
                    for l in nf.loops:
                        p = (mw @ l.vert.co).xy
                        l[lay].uv = (M[0, 0] * p.x + M[1, 0] * p.y + M[2, 0], M[0, 1] * p.x + M[1, 1] * p.y + M[2, 1])
        for k, bm in bms.items():   # lati e vertici delle facce tolte rimasti senza facce
            el = [e for e in sciolti.get(k, ()) if e.is_valid and not e.link_faces]
            vl = _in_ordine(v for e in el for v in e.verts)
            bmesh.ops.delete(bm, geom=el, context='EDGES')
            bmesh.ops.delete(bm, geom=[v for v in vl if v.is_valid and not v.link_edges], context='VERTS')
            bm.to_mesh(fonti[k].data); fonti[k].data.update(); bm.free()
    print(f"   ({len(Fp)} facce di terreno in {len(fonti)} oggetti, {len(compagne)} con altre sopra o sotto; lettura "
          f"{t1 - t0:.1f} s, coppie {t2 - t1:.1f} s, confronto {t3 - t2:.1f} s, taglio {time.time() - t3:.1f} s)")
    return coppie, tagliate


def riassunto_sovrapposizioni(coppie, titolo):
    """Riepilogo nel log: area totale e per coppia di oggetti (sotto / sopra)."""
    tot = sum(coppie.values())
    print(f"  {titolo}: {tot:.2f} m2" + (" (obiettivo 0)" if tot >= 0.005 else ""))
    for (a, b), v in sorted(coppie.items(), key=lambda x: -x[1]):
        if v >= 0.005:
            print(f"      {a} sotto {b}: {v:.2f} m2")


def riassunto_percorsi(P, inn):
    """Stampa cosa ha trovato il controllo (prima delle correzioni e alla fine) e cosa e' cambiato."""
    def elenco(titolo, voci, chiave):
        print(f"  {titolo}: {len(voci)}")
        for z in voci:
            print("     ", tuple(round(c, 1) for c in z['centro']), f"{z[chiave]:.1f}", "m2" if chiave == 'area' else "m",
                  z.get('esito', ''))
    if getattr(P, 'prima', None):
        print("Percorsi PRIMA delle correzioni:")
        elenco("zone isolate", P.prima[0], 'area'); elenco("strozzature (passaggi < {} m)".format(LARGHEZZA_VICOLI), P.prima[1], 'area')
        elenco("vicoli ciechi", P.prima[2], 'lung')
    if getattr(P, 'ultimo', None):
        print("Percorsi, esito dell'ultimo giro di correzioni:")
        elenco("zone isolate", P.ultimo[0], 'area'); elenco("strozzature", P.ultimo[1], 'area'); elenco("vicoli ciechi", P.ultimo[2], 'lung')
    if getattr(P, 'murate', None):
        elenco("fessure murate (chiuse fra case sulle vie)", P.murate, 'area')
    print("Percorsi ALLA FINE:")
    elenco("zone isolate", P.isolate, 'area'); elenco("strozzature", P.strozzate, 'area'); elenco("vicoli ciechi", P.ciechi, 'lung')
    P.stampa_eccezioni()
    cambi = {}
    for v in inn.voci:
        if v.get('esito'):
            cambi.setdefault((v['tipo'], v['esito']), []).append(v)
    tot = {}
    for v in inn.voci:
        tot[v['tipo']] = tot.get(v['tipo'], 0) + 1
    print("Elementi dell'interno per tipo:", tot)
    print("Elementi dell'interno cambiati:", sum(len(l) for l in cambi.values()), "su", len(inn.voci),
          {f"{t} {e}": len(l) for (t, e), l in sorted(cambi.items())})
    for (t, e), l in sorted(cambi.items()):
        for v in l:
            c = v['M'] @ Vector((v['W'] / 2, v['D'] / 2, 0))
            print("     ", t, e, tuple(round(x, 1) for x in c.xy), f"{v['W']:.1f} x {v['D']:.1f} m")

# ----------------------------------------------------------------------
#  SUOLO: CARTA DEI LUOGHI (piano del suolo, dicembre 2026)
#  Al posto delle regole a toppe: ogni luogo (strade e piazze, strada di ronda, orti, giardini, piazzali e lastricati
#  dei ruoli, cortili, vicoli e il resto dello spazio dentro la ronda) e' un poligono; una triangolazione vincolata
#  di tutti i bordi divide il suolo in triangoli, in ogni triangolo vince il luogo che viene prima in SUOLO_PRIORITA e
#  il materiale viene dalla tabella SUOLO_MATERIALE (luogo x zona). Nessuna sovrapposizione, nessun numero casuale.
# ----------------------------------------------------------------------
def strade_poligoni():
    """Strade e piazze da facciata a facciata: il corridoio di ogni strada (fino alle mura e 3 m oltre, come il
    selciato) e i rettangoli di piazza (col mezzo metro del selciato sotto le facciate), sagrato e piazzetta."""
    out = []
    for (_, larg, punti, _) in STRADE:
        P = fino_alle_mura(punti, 3.0)
        out.append(scosta(P, larg / 2) + scosta(P, -larg / 2)[::-1])
    for (x0, y0, x1, y1) in [(-PIAZZA_X - 0.5, -PIAZZA_Y - 0.5, PIAZZA_X + 0.5, PIAZZA_Y + 0.5), SAGRATO, PIAZZETTA_POZZO]:
        out.append([(x0, y0), (x1, y0), (x1, y1), (x0, y1)])
    return [np.asarray(P, float) for P in out]

def _facce_xy(prefisso):
    """Poligoni in pianta (n, 2) delle facce degli oggetti il cui nome comincia con 'prefisso'."""
    out = []
    for o in bpy.context.scene.objects:
        if o.type == 'MESH' and o.name.startswith(prefisso) and len(o.data.polygons):
            V, lv, ls, lt = _dati_mesh(o.data, o.matrix_world)
            out += [V[lv[s:s + n], :2] for s, n in zip(ls, lt)]
    return out

def _rettangolo_libero(libero):
    """Rettangolo di area massima di celle libere della maschera (ny, nx): (i0, i1, j0, j1), i colonne e j righe,
    estremi esclusi; None se non c'e' nessuna cella libera."""
    ny, nx = libero.shape; h = np.zeros(nx, np.int64); best = (0, None)
    for j in range(ny):
        h = np.where(libero[j], h + 1, 0); pila = []
        for i in range(nx + 1):
            hi = h[i] if i < nx else 0; inizio = i
            while pila and pila[-1][1] >= hi:
                s, hs = pila.pop()
                if hs * (i - s) > best[0]:
                    best = (hs * (i - s), (s, i, j - hs + 1, j + 1))
                inizio = s
            pila.append((inizio, hi))
    return best[1]

def accorcia_orti(*interni):
    """Orti solo su suolo libero: un orto che sconfina su strade e piazze, sulla strada di ronda o sui luoghi pavimentati
    gia' registrati (vicoli, cortili, lastricati e piazzali dei ruoli) si accorcia sul posto: resta il rettangolo libero
    piu' grande dentro il suo lotto, a ORTI_MARGINE dal resto, senza spostarlo; sotto P_MIN['orto'] si toglie (il suo
    lotto torna allo spazio dell'isolato). L'orto si ricostruisce con lo stato casuale salvato (ricostruisci): la
    sequenza del borgo non cambia. Va chiamata prima di chiudere gli Interno che contengono gli orti."""
    t = time.time(); p = ORTI_PASSO
    dentro = np.array([tuple(q) for q in scosta_chiusa(mura_orarie(), -RONDA_DENTRO)])
    ostacoli = [('strada', P) for P in strade_poligoni() + _facce_xy('Selciato')]
    ostacoli += [(l['tipo'], np.asarray(l['pol'], float)) for l in LUOGHI]
    if DAVANTI_REGOLA:   # DAVANTI_LIBERO m davanti a porte e botteghe (anche di case che il controllo potra' chiudere)
        for (_, tipo, _, P0, t_, n_, hw) in ZONE_LIBERE:
            ostacoli.append(('davanti a ' + tipo, np.array([tuple((P0 + t_ * s_ + n_ * d_).xy) for s_, d_ in
                                                            ((-hw, 0.0), (hw, 0.0), (hw, DAVANTI_LIBERO), (-hw, DAVANTI_LIBERO))])))
    bb = np.array([[P[:, 0].min(), P[:, 1].min(), P[:, 0].max(), P[:, 1].max()] for _, P in ostacoli])
    esiti = []
    for inn in interni:
        for v in (inn.voci if inn is not None else []):
            if v['tipo'] != 'orto' or v['tolto']:
                continue
            W, D, M = v['W'], v['D'], v['M']
            U, V_ = np.meshgrid(np.arange(p / 2, W, p), np.arange(p / 2, D, p))
            A = np.array(M); Q = np.c_[U.ravel(), V_.ravel()] @ A[:2, :2].T + A[:2, 3]
            occ = ~_dentro_poligoni(Q, [dentro])[0]; motivi = {}
            if occ.any():
                motivi['ronda'] = occ.sum() * p * p
            lo = Q.min(0) - 1.0; hi = Q.max(0) + 1.0
            vic = np.nonzero((bb[:, 0] < hi[0]) & (bb[:, 2] > lo[0]) & (bb[:, 1] < hi[1]) & (bb[:, 3] > lo[1]))[0]
            if len(vic):
                Mx = _dentro_poligoni(Q, [ostacoli[k][1] for k in vic]); per = {}
                for k, m in zip(vic, Mx):
                    per[ostacoli[k][0]] = per.get(ostacoli[k][0], False) | m
                motivi.update({k: m.sum() * p * p for k, m in per.items() if m.any()})
                occ |= Mx.any(0)
            if not occ.any():
                continue
            r = _rettangolo_libero(~_dilata(occ.reshape(U.shape), ORTI_MARGINE / p))
            if r is not None:
                x0, x1, y0, y1 = r[0] * p, min(r[1] * p, W), r[2] * p, min(r[3] * p, D)
                if x1 - x0 > W - 0.15 and y1 - y0 > D - 0.15:   # tocca solo l'orlo: resta com'e'
                    continue
            c = tuple((M @ Vector((W / 2, D / 2, 0))).xy); mn = P_MIN['orto']
            if r is None or min(x1 - x0, y1 - y0) < mn[0] or (x1 - x0) * (y1 - y0) < mn[2]:
                v['tolto'] = True; v['esito'] = 'tolto'; dopo = None
            else:
                v['M'] = M @ T(x0, y0, 0); v['W'], v['D'] = x1 - x0, y1 - y0; v['esito'] = 'accorciato'
                ricostruisci(v); dopo = (v['W'], v['D'])
            esiti.append((c, (W, D), dopo, motivi))
    print(f"Orti su suolo libero: {sum(e[2] is not None for e in esiti)} accorciati, {sum(e[2] is None for e in esiti)} tolti",
          round(time.time() - t, 1), "s")
    for c, (W, D), dopo, motivi in esiti:
        print(f"   orto in ({c[0]:.1f}; {c[1]:.1f}): {W:.1f} x {D:.1f} m ->", f"{dopo[0]:.1f} x {dopo[1]:.1f} m" if dopo
              else "tolto", "- sconfinava su:", ", ".join(f"{k} {a:.1f} m2" for k, a in sorted(motivi.items())))
    return esiti

def _separatori(G, materiali=None, quote=None):
    """Celle della griglia G attraversate a SEPARATORI_QUOTE da facce con un materiale SEPARATORI (muri, facciate,
    steccati) di tutti gli oggetti della scena tranne il terreno: li' un cambio di materiale del suolo sta sotto un
    elemento fisico e non serve il cordolo. Con 'materiali' e 'quote' si scelgono altri materiali e altre quote."""
    materiali = materiali or SEPARATORI; quote = quote or SEPARATORI_QUOTE
    m = np.zeros(G.nx * G.ny, bool); vl = bpy.context.view_layer.objects; passo = G.passo
    for o in bpy.context.scene.objects:
        if o.type != 'MESH' or o.name not in vl or o.hide_render or o.name.startswith(P_SUOLO) or not len(o.data.polygons):
            continue
        nomi = [sl.material.name if sl.material else '' for sl in o.material_slots]
        ok = np.array([n in materiali for n in nomi] or [False])
        if not ok.any() or min((o.matrix_world @ Vector(c)).z for c in o.bound_box) > max(quote):
            continue
        V, lv, ls, lt = _dati_mesh(o.data, o.matrix_world)
        mi = np.empty(len(ls), np.int64); o.data.polygons.foreach_get('material_index', mi)
        q = np.nonzero(ok[np.minimum(mi, len(ok) - 1)])[0]
        if not len(q):
            continue
        lt2 = lt[q]; ls2 = np.cumsum(np.r_[0, lt2[:-1]]); lv2 = np.concatenate([lv[a:a + b] for a, b in zip(ls[q], lt2)])
        segs, _ = _sezioni(V, lv2, ls2, lt2, quote=quote)
        if not len(segs):
            continue
        d = np.hypot(segs[:, 2] - segs[:, 0], segs[:, 3] - segs[:, 1]); n = np.ceil(d / (passo * 0.4)).astype(np.int64) + 1
        rep = np.repeat(np.arange(len(segs)), n)
        t = (np.arange(n.sum()) - np.repeat(np.cumsum(n) - n, n)) / np.repeat(np.maximum(n - 1, 1), n)
        c, _ = G.celle(segs[rep, 0] + (segs[rep, 2] - segs[rep, 0]) * t, segs[rep, 1] + (segs[rep, 3] - segs[rep, 1]) * t)
        m[c] = True
    return m

def _conci(a, b, k0):
    """Divide il tratto [a, b] (ascisse lungo il confine) in conci di lunghezza CORDOLI['pietre'] a ciclo da k0,
    riscalate perche' finisca con un concio intero; fra due conci la fuga CORDOLI['giunto'] (i capi restano dove sono)."""
    P = CORDOLI['pietre']; n = max(1, round((b - a) / (sum(P) / len(P))))
    w = [P[(k0 + i) % len(P)] for i in range(n)]; f = (b - a) / sum(w); g = CORDOLI['giunto'] / 2
    out = []; s = a
    for i, x in enumerate(w):
        e = b if i == n - 1 else s + x * f
        out.append((s + (g if i else 0.0), e - (g if i < n - 1 else 0.0)))
        s = e
    return out

def _cordolo(bm, Q, wl, wr, z0, z1, mi, k=0):
    """Concio di cordolo lungo la polilinea Q: largo wl a sinistra e wr a destra del verso di percorrenza (giunti a
    spigolo), dalla quota z0 alla z1; cima, fianchi e testate (il fondo sta sotto il suolo). UV in metri dentro il
    blocco CORDOLI_BLOCCHI scelto da k (lungo il concio sulla u, di traverso e in altezza sulla v): ogni concio sembra
    una pietra a se'. Niente numeri casuali."""
    L = scosta(Q, wl); R = scosta(Q, -wr)
    lt = [bm.verts.new((x, y, z1)) for x, y in L]; rt = [bm.verts.new((x, y, z1)) for x, y in R]
    lb = [bm.verts.new((x, y, z0)) for x, y in L]; rb = [bm.verts.new((x, y, z0)) for x, y in R]
    uvl = bm.loops.layers.uv.verify(); T = CORDOLI['tile']; m = 0.015
    s = [0.0]
    for q0, q1 in zip(Q, Q[1:]):
        s.append(s[-1] + math.hypot(q1[0] - q0[0], q1[1] - q0[1]))
    Lc = s[-1]; W = wl + wr; H = z1 - z0
    u0, u1, v0, v1 = CORDOLI_BLOCCHI[(k * 3) % len(CORDOLI_BLOCCHI)]
    su = min(1.0, (u1 - u0 - 2 * m) * T / max(Lc, 1e-6)); sv = min(1.0, (v1 - v0 - 2 * m) * T / max(W, H))
    if (k // len(CORDOLI_BLOCCHI)) % 2:   # un giro si' e uno no il blocco si legge al rovescio
        s = [Lc - x for x in s]
    def faccia(vs, xy, lungo=True):
        f = bm.faces.new(vs); f.material_index = mi
        for l, (x, y) in zip(f.loops, xy):
            l[uvl].uv = ((u0 + m) * T + x * (su if lungo else 1.0), (v0 + m) * T + y * sv)
    for j in range(len(Q) - 1):
        a, b = s[j], s[j + 1]
        faccia((rt[j], rt[j + 1], lt[j + 1], lt[j]), ((a, 0), (b, 0), (b, W), (a, W)))
        faccia((lt[j], lt[j + 1], lb[j + 1], lb[j]), ((a, 0), (b, 0), (b, H), (a, H)))
        faccia((rb[j], rb[j + 1], rt[j + 1], rt[j]), ((a, H), (b, H), (b, 0), (a, 0)))
    faccia((lt[0], lb[0], rb[0], rt[0]), ((W, 0), (W, H), (0, H), (0, 0)), False)
    faccia((rt[-1], rb[-1], lb[-1], lt[-1]), ((0, 0), (0, H), (W, H), (W, 0)), False)

def suolo_dei_luoghi(coll, *interni):
    """La carta dei luoghi e il suolo che ne viene, a scena costruita (muri e steccati sono gia' oggetti):
    1) poligoni dei luoghi: strade e piazze (strade_poligoni), strada di ronda (fra l'asse delle mura e la linea dritta
       a RONDA_DENTRO), orti (gia' accorciati), giardini (dentro il muro), i luoghi registrati con Interno.pavimenta
       (piazzali e lastricati dei ruoli, cortili, vicoli) e lo spazio dell'isolato (dentro la ronda); in piu' i bordi
       delle zone e le facce del selciato, che servono solo a tagliare;
    2) triangolazione vincolata di tutti i bordi; il luogo di un triangolo e' quello col baricentro dentro che viene
       prima in SUOLO_PRIORITA (a pari luogo l'ultimo registrato); la zona: per cortili e vicoli quella del loro
       rettangolo (non si dividono mai), per il resto quella del baricentro (il confine cade sul bordo della zona);
    3) materiale dalla tabella SUOLO_MATERIALE; si costruiscono a SUOLO_QUOTA i luoghi che non hanno gia' il loro suolo
       (strade: Selciato; ronda: Strada_di_ronda; giardini: prato e vialetti di giardino()): Vicoli_e_cortili (lastricato),
       Vicoli_terra (terra battuta), Orti_fondo, e Selciato_bordi dove il corridoio della strada non e' coperto dal
       selciato (il suo bordo e' irregolare);
    4) cordoli: ogni confine fra un suolo di pietra (CORDOLI_PIETRA) e terra battuta, orti o prati che non sta sotto
       un muro, una facciata o uno steccato (_separatori) prende un cordolo di conci di pietra (CORDOLI); fra due
       suoli di pietra (selciato e lastricato) niente cordolo.
    Nessun numero casuale. Restituisce le aree per luogo e per materiale e la lunghezza dei cordoli."""
    t0 = time.time(); TIPI = SUOLO_PRIORITA
    MC = mura_orarie()
    asse = np.array([tuple(q) for q in MC]); dentro = np.array([tuple(q) for q in scosta_chiusa(MC, -RONDA_DENTRO)])
    strade = strade_poligoni(); selciato = _facce_xy('Selciato')
    orti = [np.array(rett_mondo(v['M'], 0, 0, v['W'], v['D'])) for inn in interni if inn is not None
            for v in inn.voci if v['tipo'] == 'orto' and not v['tolto']]
    g = GIARDINO_MURO
    giardini = [np.array([(x0 + g, y0 + g), (x1 - g, y0 + g), (x1 - g, y1 - g), (x0 + g, y1 - g)]) for (x0, y0, x1, y1) in GIARDINI]
    luoghi = [np.asarray(l['pol'], float) for l in LUOGHI]
    zone = [np.asarray(P, float) for _, P in ZONE]
    V, Tr, C, A = _triangola_lati(strade + [asse, dentro] + orti + giardini + luoghi + zone + selciato)
    nT = len(Tr); t1 = time.time()
    # 2) luogo e zona di ogni triangolo: dal luogo meno importante al piu' importante, l'ultimo segnato vince
    cod = np.full(nT, -1, np.int64); quale = np.full(nT, -1, np.int64)
    in_dentro = _dentro_poligoni(C, [dentro])[0]
    in_luoghi = _dentro_poligoni(C, luoghi) if luoghi else np.zeros((0, nT), bool)
    for t in reversed(TIPI):
        if t == 'isolato':
            sel = [(in_dentro, -1)]
        elif t == 'ronda':
            sel = [(_dentro_poligoni(C, [asse])[0] & ~in_dentro, -1)]
        elif t in ('strada', 'orto', 'giardino'):
            P = dict(strada=strade, orto=orti, giardino=giardini)[t]
            sel = [(_dentro_poligoni(C, P).any(0), -1)] if P else []
        else:
            sel = [(in_luoghi[k], k) for k, l in enumerate(LUOGHI) if l['tipo'] == t]
        for m, k in sel:
            cod[m] = TIPI.index(t); quale[m] = k
    in_zone = _dentro_poligoni(C, zone); zona = np.full(nT, 'misto', object)
    for k in range(len(ZONE) - 1, -1, -1):   # la prima zona che contiene il punto vince (come zona_di)
        zona[in_zone[k]] = ZONE[k][0]
    zona_luogo = [zona_di(tuple(np.mean(P, 0))) for P in luoghi]
    for k in np.nonzero(quale >= 0)[0]:
        if TIPI[cod[k]] in ('cortile', 'vicolo'):
            zona[k] = zona_luogo[quale[k]]
    mat = np.full(nT, '', object)
    for k in np.nonzero(cod >= 0)[0]:
        tab = SUOLO_MATERIALE[TIPI[cod[k]]]; mat[k] = tab.get(zona[k], tab['*'])
    # 3) superfici: i luoghi che non hanno gia' un loro suolo
    def emetti(nome, sel, mb, z):
        if not sel.any():
            return None
        bm = nuovo_bm(); vv = {}
        for tri in Tr[sel]:
            vs = []
            for i in tri:
                if i not in vv:
                    vv[i] = bm.verts.new((float(V[i, 0]), float(V[i, 1]), z))
                vs.append(vv[i])
            try:
                bm.faces.new(vs)
            except ValueError:
                pass
        # niente triangoli lunghi: il sito divide il suolo in riquadri secondo il centro delle facce (un triangolo
        # di 60 m sparirebbe col suo riquadro); un lato comune a due superfici si divide uguale in tutte e due
        for _ in range(8):
            lunghi = [e for e in bm.edges if e.calc_length() > SUOLO_LATO]
            if not lunghi:
                break
            bmesh.ops.subdivide_edges(bm, edges=lunghi, cuts=1, use_grid_fill=True)
        bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 3])
        in_su(bm); ob = oggetto(nome, _ordine_fisso(bm), [mb], coll, ricalcola=False); uv_finale(ob)
        return ob
    proprio = np.isin(cod, [TIPI.index(t) for t in TIPI if t not in ('strada', 'ronda', 'giardino')])
    orto = cod == TIPI.index('orto')
    emetti("Vicoli_e_cortili", proprio & ~orto & (mat == 'lastricato'), 'selciato', SUOLO_QUOTA)
    emetti("Vicoli_terra", proprio & ~orto & (mat == 'terra'), 'terra', SUOLO_QUOTA)
    emetti("Orti_fondo", orto, 'terra', SUOLO_QUOTA)
    s = np.nonzero(cod == TIPI.index('strada'))[0]; bordi = np.zeros(nT, bool)
    if len(s):
        bordi[s[~_dentro_poligoni(C[s], selciato).any(0)]] = True
    emetti("Selciato_bordi", bordi, 'selciato', 0.02)
    t2 = time.time()
    # 4) confini fra materiali diversi (lati comuni a due triangoli), messi in fila per coppia di materiali con a
    #    sinistra il materiale che viene prima in ordine alfabetico
    E = np.concatenate([Tr[:, [0, 1]], Tr[:, [1, 2]], Tr[:, [2, 0]]]); own = np.tile(np.arange(nT), 3)
    terzo = np.concatenate([Tr[:, 2], Tr[:, 0], Tr[:, 1]])
    ks = np.sort(E, 1); o = np.lexsort((ks[:, 1], ks[:, 0])); ks = ks[o]
    pari = np.nonzero((ks[1:] == ks[:-1]).all(1))[0]; ha, hb = o[pari], o[pari + 1]
    ta, tb = own[ha], own[hb]
    bordo = (cod[ta] >= 0) & (cod[tb] >= 0) & (mat[ta] != mat[tb])
    catene = {}
    for h, a_, b_ in zip(ha[bordo], ta[bordo], tb[bordo]):
        u, v = E[h]; w = terzo[h]
        sx = (V[v, 0] - V[u, 0]) * (V[w, 1] - V[u, 1]) - (V[v, 1] - V[u, 1]) * (V[w, 0] - V[u, 0]) > 0   # a_ a sinistra
        ms, md = (mat[a_], mat[b_]) if sx else (mat[b_], mat[a_])
        if ms > md:
            u, v, ms, md = v, u, md, ms
        catene.setdefault((ms, md), []).append((int(u), int(v)))
    Gs = _GrigliaLeggera(margine=8.0, passo=CORDOLI['griglia'])
    sep = _dilata(_separatori(Gs).reshape(Gs.ny, Gs.nx), CORDOLI['coperto'] / Gs.passo).ravel()
    t3 = time.time()
    bm = nuovo_bm(); lung = {}; confine = {}; pezzi = 0; nconci = 0; z0, z1 = CORDOLI['quote']
    for (ms, md), lati in sorted(catene.items()):
        segna = (ms in CORDOLI_PIETRA) != (md in CORDOLI_PIETRA)   # pietra contro terra, orto o prato
        succ = {}; entra = {}
        for u, v in lati:
            succ.setdefault(u, []).append(v); entra[v] = entra.get(v, 0) + 1
        passante = lambda u: len(succ.get(u, ())) == 1 and entra.get(u, 0) == 1
        usati = set(); file = []
        def segui(u, v):
            f = [u, v]; usati.add((u, v))
            while passante(v) and v != f[0]:
                w = succ[v][0]
                if (v, w) in usati:
                    break
                usati.add((v, w)); f.append(w); v = w
            return f
        for u in list(succ):   # prima le file che partono da un incrocio o da un capo, poi gli anelli chiusi
            if not passante(u):
                for v in succ[u]:
                    if (u, v) not in usati:
                        file.append(segui(u, v))
        for u, v in lati:
            if (u, v) not in usati:
                file.append(segui(u, v))
        if ms == 'selciato':
            wl, wr = CORDOLI['strada']
        elif md == 'selciato':
            wr, wl = CORDOLI['strada']
        else:
            wl = wr = CORDOLI['larg'] / 2
        for f in file:
            P = V[f]; d = np.hypot(*np.diff(P, axis=0).T); sc = np.r_[0.0, np.cumsum(d)]; Lt = sc[-1]
            if Lt < 1e-6:
                continue
            n = max(2, int(math.ceil(Lt / CORDOLI['passo'])) + 1); s = np.linspace(0.0, Lt, n)
            x = np.interp(s, sc, P[:, 0]); y = np.interp(s, sc, P[:, 1])
            c, ok = Gs.celle(x, y); cop = np.ones(n, bool); cop[ok] = sep[c]
            if SOGLIE_GIARDINI:   # nei varchi dei giardini la soglia si fa a parte (sotto), centrata nel varco
                for (vc, vt, vn) in varchi_giardini():
                    sv = (x - vc[0]) * vt[0] + (y - vc[1]) * vt[1]; dv = (x - vc[0]) * vn[0] + (y - vc[1]) * vn[1]
                    cop |= (np.abs(sv) < LARGHEZZA_VICOLI / 2 + 0.6) & (dv > -0.6) & (dv < GIARDINO_MURO + 0.6)
            confine[(ms, md)] = confine.get((ms, md), 0.0) + Lt
            if not segna:
                continue
            scop = np.flatnonzero(np.diff(np.r_[0, (~cop).astype(np.int8), 0]))
            tratti = [[s[a], s[b - 1]] for a, b in zip(scop[::2], scop[1::2])]
            uniti = []
            for tr in tratti:
                if uniti and tr[0] - uniti[-1][1] < CORDOLI['unisci']:
                    uniti[-1][1] = tr[1]
                else:
                    uniti.append(tr)
            for a, b in uniti:
                if b - a < CORDOLI['minimo']:
                    continue
                a = max(0.0, a - CORDOLI['allunga']); b = min(Lt, b + CORDOLI['allunga'])
                for ca, cb in _conci(a, b, nconci):
                    dentro_ = (sc > ca + 1e-4) & (sc < cb - 1e-4)
                    Q = [(float(np.interp(ca, sc, P[:, 0])), float(np.interp(ca, sc, P[:, 1])))]
                    Q += [tuple(q) for q in P[dentro_]]
                    Q.append((float(np.interp(cb, sc, P[:, 0])), float(np.interp(cb, sc, P[:, 1]))))
                    Q = [q for k, q in enumerate(Q) if k == 0 or math.hypot(q[0] - Q[k - 1][0], q[1] - Q[k - 1][1]) > 1e-4]
                    if len(Q) < 2:
                        continue
                    _cordolo(bm, Q, wl, wr, z0, z1 + CORDOLI['sbalzo'] * ((nconci * 5) % 3 - 1), 0, nconci)
                    nconci += 1
                pezzi += 1
                lung[(ms, md)] = lung.get((ms, md), 0.0) + (b - a)
    if SOGLIE_GIARDINI:   # soglie dei varchi dei giardini: larghe quanto il muro, da pilastro a pilastro, in conci
        g, dm = LARGHEZZA_VICOLI / 2, GIARDINO_MURO / 2
        for (vc, vt, vn) in varchi_giardini():
            a0 = (vc[0] + vn[0] * dm - vt[0] * g, vc[1] + vn[1] * dm - vt[1] * g)
            for ca, cb in _conci(0.0, 2 * g, nconci):
                Q = [(a0[0] + vt[0] * ca, a0[1] + vt[1] * ca), (a0[0] + vt[0] * cb, a0[1] + vt[1] * cb)]
                _cordolo(bm, Q, dm, dm, z0, z1 + CORDOLI['sbalzo'] * ((nconci * 5) % 3 - 1), 0, nconci)
                nconci += 1
            pezzi += 1
            lung[('soglia', 'giardino')] = lung.get(('soglia', 'giardino'), 0.0) + 2 * g
    if len(bm.faces):
        ob = oggetto("Cordoli", bm, ['pietra_cordoli'], coll, ricalcola=False); smussa(ob, CORDOLI['smusso'])   # UV da _cordolo
    else:
        bm.free()
    # riassunto
    aree_l = {t: float(A[cod == k].sum()) for k, t in enumerate(TIPI)}
    aree_m = {}
    for m_ in set(mat[cod >= 0]):
        aree_m[m_] = float(A[(cod >= 0) & (mat == m_)].sum())
    print(f"Suolo dei luoghi: {len(LUOGHI)} luoghi registrati, {nT} triangoli (carta {t1 - t0:.1f} s, superfici {t2 - t1:.1f} s, "
          f"muri {t3 - t2:.1f} s, cordoli {time.time() - t3:.1f} s)")
    print("   aree per luogo (m2):", {k: round(v) for k, v in aree_l.items()})
    print("   aree per materiale (m2):", {k: round(v) for k, v in sorted(aree_m.items())},
          f"- bordi del selciato rifatti: {A[bordi].sum():.1f} m2")
    print(f"   confini fra materiali: {sum(confine.values()):.0f} m, di cui scoperti con cordolo {sum(lung.values()):.0f} m "
          f"in {pezzi} pezzi ({nconci} conci; fra due suoli di pietra niente cordolo):", {f"{a}/{b}": f"{lung.get((a, b), 0):.0f} su {confine[(a, b)]:.0f} m" for (a, b) in sorted(confine)},
          f"- soglie dei varchi dei giardini {lung.get(('soglia', 'giardino'), 0.0):.1f} m")
    return dict(luoghi=aree_l, materiali=aree_m, confini=confine, cordoli=lung, pezzi=pezzi)

def percorsi(inn, correggi=True, cartella=None):
    """Controllo di percorribilita' (e correzioni): restituisce l'ultima analisi e il riassunto dei giri."""
    t = time.time(); P = Percorsi(inn); giri = []; aggiornata = True   # l'ultima analisi vale per la scena attuale
    if inn is not None:
        P.applica_eccezioni()   # ECCEZIONI_PERCORSI: elementi da togliere prima del controllo
    for g in range(P_GIRI if correggi else 1):
        P.rasterizza(); ni, ns, nc = P.analizza()
        giri.append((ni, ns, nc))
        print(f"Percorsi, giro {g + 1}: zone isolate {ni}, strozzature {ns}, vicoli ciechi {nc}", round(time.time() - t, 1), "s")
        if g == 0 and cartella:
            P.mappa(os.path.join(cartella, "mappa_prima.png"))
            np.savez_compressed(os.path.join(cartella, "analisi_prima.npz"), principale=P.principale, strada=P.strada,
                                blocco=P.blocco, dentro=P.dentro, padrone=P.padrone, coperto=P.coperto, fisso=P.fisso,
                                griglia=np.array([P.G.x0, P.G.y0, P.G.nx, P.G.ny]))
            P.prima = (list(P.isolate), list(P.strozzate), list(P.ciechi))
        if not correggi or (g > 0 and giri[-1] >= giri[-2]):
            break
        aperti = P.correggi()
        print(f"   correzioni: percorsi {P.t_cammino:.1f} s, tagli {P.t_apri:.1f} s")
        P.ultimo = (list(P.isolate), list(P.strozzate), list(P.ciechi))
        aggiornata = not aperti
        if not aperti:
            break
    if correggi:
        if not aggiornata:
            P.rasterizza(); giri.append(P.analizza())
        if P.isolate:   # quel che resta e' chiuso fra edifici fissi: si mura
            for z in P.isolate:
                P.mura_fessura(z)
            P.murate = list(P.isolate)
            P.rasterizza(); giri.append(P.analizza())
        print("Percorsi, finale: zone isolate {}, strozzature {}, vicoli ciechi {}".format(*giri[-1]), round(time.time() - t, 1), "s")
    P.controlla_scale()   # regola generale: spazio libero davanti al primo gradino di ogni scala (solo segnalazione)
    if cartella:
        P.mappa(os.path.join(cartella, "mappa_dopo.png" if correggi else "mappa_prima.png"))
        np.savez_compressed(os.path.join(cartella, "analisi_dopo.npz"), principale=P.principale, persona=P.persona,
                            largo=P.largo, rete=P.rete, blocco=P.blocco, fisso=P.fisso, padrone=P.padrone, chi=P.chi,
                            dentro=P.dentro, griglia=np.array([P.G.x0, P.G.y0, P.G.nx, P.G.ny]))
        if correggi:
            import json
            with open(os.path.join(cartella, "passaggi_aperti.json"), "w", encoding="utf-8") as f:
                json.dump(P.diario, f, indent=1)
    return P, giri

# ----------------------------------------------------------------------
#  CONTROLLO DI FINESTRE E PORTE (a scena costruita: le case nascono una dopo l'altra e una casa
#  costruita dopo puo' coprire le finestre di una gia' fatta)
# ----------------------------------------------------------------------
# materiali che chiudono la vista davanti a una finestra: muri, tetti, infissi e imposte di altre case
CHIUDONO = {'pietra_blocchi', 'pietra_muro', 'intonaco_bianco', 'intonaco_giallo', 'intonaco_rosa', 'legno_travi',
            'coppi', 'ardesia', 'paglia', 'vetro', 'assi', 'pietra_cornici', 'imposte_verdi', 'imposte_rosse',
            'imposte_blu', 'mattoni', 'interno_buio', 'pietra_mura', 'coppi_vecchi', 'tavole', 'pietra_chiesa',
            'pietra_campanile'}

MANCA = object()   # segnaposto: oggetto non ancora letto nella memoria del controllo delle aperture

def _muri_oggetto(o):
    """Dati di un oggetto per il controllo delle aperture (vertici in coordinate di mondo, poligoni come
    inizio/numero/vertici degli angoli, facce marcate), o None se non ha ne' muri che chiudono la vista ne'
    aperture: allora non entra ne' nel BVH ne' nel controllo e non serve leggerne la geometria."""
    me = o.data; npo = len(me.polygons)
    nomi = [s.material.name if s.material else '' for s in o.material_slots] or ['']
    chiude_m = np.array([n in CHIUDONO for n in nomi], bool)
    if not chiude_m.any() and not me.attributes.get('apertura'):
        return None
    mi = np.empty(npo, np.int64); me.polygons.foreach_get('material_index', mi)
    mi = np.minimum(mi, max(0, len(o.material_slots) - 1))
    nz = np.empty(npo * 3); me.polygons.foreach_get('normal', nz)
    ch = chiude_m[mi] & (np.abs(nz[2::3]) < 0.95)
    a = np.zeros(npo, np.int64)
    if me.attributes.get('apertura'):
        me.attributes['apertura'].data.foreach_get('value', a)
    if not (ch & (a == 0)).any() and not a.any():
        return None
    nv = len(me.vertices)
    co = np.empty(nv * 3, np.float64); me.vertices.foreach_get('co', co)
    Mw = np.array(o.matrix_world)
    ls = np.empty(npo, np.int64); me.polygons.foreach_get('loop_start', ls)
    lt = np.empty(npo, np.int64); me.polygons.foreach_get('loop_total', lt)
    lv = np.empty(len(me.loops), np.int64); me.loops.foreach_get('vertex_index', lv)
    return {'V': co.reshape(-1, 3) @ Mw[:3, :3].T + Mw[:3, 3], 'ls': ls, 'lt': lt, 'lv': lv, 'A': a, 'CH': ch,
            'VE': np.array([n == 'vetro' for n in nomi], bool)[mi],
            'AN': np.array([n in ('assi', 'tavole') or n.startswith('imposte') for n in nomi], bool)[mi]
                  & (np.abs(nz[2::3]) < 0.3),
            'TE': np.array([n in ('pietra_cornici', 'legno_travi') for n in nomi], bool)[mi],   # cornice e telaio
            'conta': (nv, npo, len(me.loops))}

def _poligoni(LV, LS, LT, sel):
    """Liste dei vertici dei poligoni 'sel', nell'ordine dato, costruite per numero di lati (niente ciclo
    per poligono su numpy)."""
    k_sel = LT[sel]; ks = np.unique(k_sel)
    if len(ks) == 1:
        return LV[LS[sel][:, None] + np.arange(ks[0])].tolist()
    out = [None] * len(sel)
    for k in ks.tolist():
        j = np.nonzero(k_sel == k)[0]
        for jj, r in zip(j.tolist(), LV[LS[sel[j]][:, None] + np.arange(k)].tolist()):
            out[jj] = r
    return out

def _scena_muri(memoria=None):
    """Le mesh della scena che hanno muri o aperture, in coordinate di mondo, con le facce marcate (aperture,
    muri che chiudono la vista, vetri, ante) e un BVH dei soli muri e tetti. 'memoria' (dizionario nome ->
    dati) evita di rileggere gli oggetti non cambiati fra un giro e l'altro del controllo; chi modifica un
    oggetto lo toglie dalla memoria. I poligoni tornano come (vertici degli angoli, inizio, numero di lati)."""
    obs, dati = [], []
    for o in bpy.context.scene.objects:
        if o.type != 'MESH' or o.hide_render or not len(o.data.polygons):
            continue
        d = memoria.get(o.name, MANCA) if memoria is not None else MANCA
        if d is not MANCA and d is not None and d['conta'] != (len(o.data.vertices), len(o.data.polygons), len(o.data.loops)):
            d = MANCA
        if d is MANCA:
            d = _muri_oggetto(o)
            if memoria is not None:
                memoria[o.name] = d
        if d is not None:
            obs.append(o); dati.append(d)
    nv = np.cumsum([0] + [len(d['V']) for d in dati]); nl = np.cumsum([0] + [len(d['lv']) for d in dati])
    V = np.concatenate([d['V'] for d in dati])
    LV = np.concatenate([d['lv'] + nv[i] for i, d in enumerate(dati)])
    LS = np.concatenate([d['ls'] + nl[i] for i, d in enumerate(dati)])
    LT = np.concatenate([d['lt'] for d in dati])
    A = np.concatenate([d['A'] for d in dati]); CH = np.concatenate([d['CH'] for d in dati])
    VE = np.concatenate([d['VE'] for d in dati]); AN = np.concatenate([d['AN'] for d in dati])
    TE = np.concatenate([d['TE'] for d in dati])
    OB = np.concatenate([np.full(len(d['A']), oi) for oi, d in enumerate(dati)])
    inizio = np.cumsum([0] + [len(d['A']) for d in dati])
    # i raggi vedono solo muri e tetti (niente aperture: il davanzale ha il retro sul piano del muro)
    bvh = BVHTree.FromPolygons(V.tolist(), _poligoni(LV, LS, LT, np.nonzero(CH & (A == 0))[0]),
                               all_triangles=False, epsilon=0.0)

    return obs, V, (LV, LS, LT), A, CH, VE, AN, TE, OB, inizio, bvh

def vicino_cantonale(nome, p, n, e, zA, zB):
    """Un'apertura con il centro in p (mondo), larga 2e col suo ingombro, alta da zA a zB, sulla facciata che guarda
    verso n, sta a meno di CANTONALE_LARG + CANTONALE_MARGINE da una colonna di cantonali dell'edificio 'nome'?
    Restituisce la distanza (m) fra l'ingombro e lo spigolo piu' vicino, o None se e' abbastanza lontana."""
    vicina = None
    for (c0, tq, nq, za, zb) in CANTONALI.get(nome, ()):
        if n.dot(nq) < 0.9 or abs((p - c0).dot(nq)) > 0.6 or zB < za or zA > zb:
            continue
        d = (p - c0).dot(tq) - e
        if d < CANTONALE_LARG + CANTONALE_MARGINE - 0.01 and (vicina is None or d < vicina):
            vicina = d
    return vicina

BVH_MURI = [None]   # BVH dei muri dell'ultimo controllo, se dopo non e' cambiato nulla (lo riusa riapri_facciate)

def controlla_aperture(togli=True, davanti=0.6, memoria=None):
    """Ogni finestra o porta marcata con segna_apertura() deve avere il muro dietro a tutta la sua sagoma
    (imposte e davanzale compresi: niente finestre oltre lo spigolo o sospese) e almeno 'davanti' m liberi
    davanti al vetro (niente finestre contro un'altra casa). Quelle che non passano si tolgono; se l'apertura
    era scavata col booleano il foro si richiude con un tassello di muro. Restituisce l'elenco delle sbagliate:
    (tipo, motivo, oggetto, centro, verso esterno, distanza dell'ostacolo, numero dell'apertura).
    'memoria': vedi _scena_muri (gli oggetti corretti qui ne escono)."""
    obs, V, (LV, LS, LT), A, CH, VE, AN, TE, OB, inizio, bvh = _scena_muri(memoria)

    def primo(o, d, dist, mia):
        """Distanza del primo muro o tetto lungo il raggio, o None."""
        return bvh.ray_cast(o, d, dist)[3]

    # facce di ogni apertura in ordine crescente; aperture nell'ordine della loro prima faccia
    ia = np.nonzero(A)[0]; ka = A[ia]; ordine = np.argsort(ka, kind='stable')
    chiavi, prima_f, quante = np.unique(ka, return_index=True, return_counts=True)
    da = np.cumsum(quante) - quante
    gruppi = {int(chiavi[c]): ia[ordine[da[c]:da[c] + quante[c]]].tolist() for c in np.argsort(prima_f, kind='stable')}
    sbagliate = []; per_oggetto = {}
    for k, idx in gruppi.items():
        tipo, fuori_loc, tassello = APERTURE[k - 1][:3]
        oi = int(OB[idx[0]]); o = obs[oi]
        n = (o.matrix_world.to_3x3() @ fuori_loc); n.z = 0; n.normalize()
        t = Vector((-n.y, n.x, 0))
        def sagoma(ii):
            P = V[np.concatenate([LV[LS[i]:LS[i] + LT[i]] for i in ii])]
            s_, z_ = P @ np.array(t), P[:, 2]
            return (s_.min() + s_.max()) / 2, (z_.min() + z_.max()) / 2, (s_.max() - s_.min()) / 2,                    (z_.max() - z_.min()) / 2, P @ np.array(n)
        cs, cz, hs, hz, d_ = sagoma(idx)
        fronte = d_.max() + 0.01
        punto = lambda s, z, d: t * s + Vector((0, 0, z)) + n * d
        # pannello: il vetro della finestra o l'anta della porta
        vv = [i for i in idx if (VE[i] if tipo == 'finestra' else AN[i])]
        vs, vz, vhs, vhz, vd = sagoma(vv) if vv else (cs, cz, hs, hz, d_)
        INFO_AP[k] = (o.name, punto(cs, cz, d_.max()), n.copy(), cz, hz, hs)
        motivo = None
        # 1) muro dietro a tutta la sagoma (angoli rientrati di 4 cm). Il raggio parte 30 cm davanti: le ante
        #    incassate stanno dentro il foro e negli angoli di un arco si partirebbe dentro il muro pieno.
        #    Un angolo che cade sul pannello e' retto dall'apertura stessa (il frontone e' forato da parte a parte)
        for fs in (-1, 1):
            for fz in (-1, 1):
                s0, z0 = cs + fs * (hs - 0.04), cz + fz * (hz - 0.04)
                if vv and abs(s0 - vs) < vhs + 0.02 and abs(z0 - vz) < vhz + 0.02:
                    continue
                if primo(punto(s0, z0, fronte + 0.3), -n, fronte + 0.3 - d_.min() + 0.5, k) is None:
                    motivo = 'fuori dal muro'
        # 2) spazio libero davanti al pannello, centro e verso gli angoli
        if motivo is None:
            for (fs, fz) in ((0, 0), (-0.35, -0.35), (0.35, -0.35), (-0.35, 0.35), (0.35, 0.35)):
                dist = primo(punto(vs + fs * vhs, vz + fz * vhz, vd.max() + 0.003), n, davanti, k)
                if dist is not None:
                    motivo = 'contro un muro'; break
        # 3) lontano dai cantonali (CANTONALI_REGOLA): conta l'ingombro di cornice, davanzale, soglia e telaio, non le
        #    imposte aperte ne' la lanterna. In costruzione le aperture si spostano gia' (lontano_dai_cantonali): qui
        #    restano solo i casi sfuggiti, che si tolgono
        if motivo is None and CANTONALI_REGOLA and o.name in CANTONALI:
            ff = [i for i in idx if TE[i]] or idx
            ts, tz, ths, thz, td = sagoma(ff)
            dv = vicino_cantonale(o.name, punto(ts, tz, float(td.mean())), n, ths, tz - thz, tz + thz)
            if dv is not None and k in INGRESSI:   # la porta d'ingresso non si toglie: si segnala
                INGRESSI_VICINI[k] = (o.name, punto(cs, cz, fronte), dv)
            elif dv is not None:
                motivo = 'vicino a un cantonale'
        if motivo:
            sbagliate.append((tipo, motivo, o.name, punto(cs, cz, fronte), n, dist if motivo == 'contro un muro' else None, k))
            per_oggetto.setdefault(oi, []).append((k, [i - inizio[oi] for i in idx], tassello))
    if togli:
        for oi, lista in per_oggetto.items():
            o = obs[oi]; bm = bmesh.new(); bm.from_mesh(o.data); bm.faces.ensure_lookup_table()
            if memoria is not None:
                memoria.pop(o.name, None)
            via = [bm.faces[i] for (_, ii, _) in lista for i in ii]
            for (_, _, tas) in lista:
                if tas:   # foro scavato: tassello di muro dal filo della facciata al fondo del foro
                    pts, y0, y1, ax, mi, Mt = tas
                    prism(bm, pts, y0, y1, mi, ax, Mt if Mt is not None else Matrix.Identity(4))
            bmesh.ops.delete(bm, geom=via, context='FACES')
            bm.to_mesh(o.data); bm.free()
            if any(tas for (_, _, tas) in lista):
                uv_finale(o)
    BVH_MURI[0] = None if sbagliate and togli else bvh
    return sbagliate

def riapri_facciate(tolte, passo=0.2, interasse=1.8):
    """Facciate che hanno perso tutte le aperture (tolte = numeri delle aperture tolte): dove guardano (via o
    piazza = davanti c'e' il selciato; vicolo o cortile; altro). Su quelle che danno su una via, una piazza, un
    vicolo o un cortile rimette finestre (come quelle delle case interne, senza booleano) dove il muro e' pieno dietro a tutta la
    cornice e ci sono 0,6 m liberi davanti. Restituisce (elenco delle facciate cieche, finestre aggiunte)."""
    bvh = None   # BVH dei muri: si costruisce solo se c'e' davvero una facciata da riaprire
    sc = bpy.context.scene; dg = bpy.context.evaluated_depsgraph_get()
    facciate = {}
    for k, ap in enumerate(APERTURE, 1):
        facciate.setdefault(ap[3], []).append(k)
    cieche = []; nuove = {}; aggiunte = 0
    for chiave, ks in facciate.items():
        if not all(k in tolte for k in ks):
            continue
        info = [INFO_AP[k] for k in ks if k in INFO_AP]
        if not info:
            continue
        nome, n = info[0][0], info[0][2]
        t = Vector((-n.y, n.x, 0))
        c = sum((i[1] for i in info), Vector()) / len(info)
        p = c + n * 2.5
        hit, loc, _, _, ob, _ = sc.ray_cast(dg, Vector((p.x, p.y, 1.0)), Vector((0, 0, -1)))
        davanti_muro = sc.ray_cast(dg, Vector((c.x, c.y, 1.5)) + n * 0.3, n, distance=2.2)[0]
        if hit and ob.name.startswith('Selciato') and not davanti_muro:
            luogo = 'via o piazza'
        elif hit and (ob.name.startswith(('Vicoli', 'Lastricati')) or   # anche se al piano terra c'e' un vicino
                      (ob.name.startswith('Suolo') and _dentro_poligoni(np.array([[p.x, p.y]]), [MURA])[0, 0])):
            luogo = 'vicolo o cortile'   # il suolo di base dentro le mura diventera' lastricato o terra (suolo_dei_luoghi)
        else:
            luogo = 'altro'
        posti = []
        if luogo in ('via o piazza', 'vicolo o cortile'):
            if bvh is None:
                bvh = BVH_MURI[0] or _scena_muri()[-1]
            dws = [h[0].dot(n) for h in (bvh.ray_cast(i[1] + n * 0.6, -n, 1.5) for i in info) if h[0] is not None]
            if dws:
                dw = sorted(dws)[len(dws) // 2]
                P = lambda s_, z_, d_: t * s_ + Vector((0, 0, z_)) + n * d_
                ss = [i[1].dot(t) for i in info]
                rimaste = [(i[1], i[5]) for k2, i in INFO_AP.items() if k2 not in tolte
                           and i[2].dot(n) > 0.9 and abs(i[1].dot(n) - dw) < 0.6]
                def libera(s0, zA, zB, w):
                    """Profondita' del muro dove la finestra ci sta, o None. La profondita' si misura sul posto:
                    nelle case a graticcio ogni piano sporge di 32 cm su quello sotto."""
                    h = bvh.ray_cast(P(s0, (zA + zB) / 2, dw + 1.2), -n, 2.4)[0]
                    if h is None:
                        return None
                    d = h.dot(n)
                    if CANTONALI_REGOLA and vicino_cantonale(nome, P(s0, (zA + zB) / 2, d), n, w / 2 + 0.16, zA, zB) is not None:
                        return None   # mazzette e davanzale di finestra_finta: 0,16 m oltre il vano per lato
                    for (fs, z_) in ((-1, zA - 0.08), (1, zA - 0.08), (-1, zB + 0.13), (1, zB + 0.13)):
                        h = bvh.ray_cast(P(s0 + fs * (w / 2 + 0.11), z_, d + 0.3), -n, 0.45)
                        if h[0] is None or abs(h[0].dot(n) - d) > 0.06:
                            return None
                    for (fs, fz) in ((0, 0.5), (-0.35, 0.2), (0.35, 0.2), (-0.35, 0.8), (0.35, 0.8)):
                        if bvh.ray_cast(P(s0 + fs * w, zA + fz * (zB - zA), d + 0.18), n, 0.6)[0] is not None:
                            return None
                    # cielo libero davanti alla finestra, alla sua altezza: non dentro una casa vicina addossata
                    # (nei vicoli interni le case sono spesso a contatto) e non sotto il tetto di un'altra costruzione
                    for fs in (-0.5, 0.5):
                        if sc.ray_cast(dg, P(s0 + fs * w, zA - 0.1, d + 0.7), Vector((0, 0, 1)), distance=40.0)[0]:
                            return None
                    if all(abs(c2.dot(t) - s0) > w / 2 + hs2 + 0.4 or abs(c2.z - (zA + zB) / 2) > 1.2
                           for (c2, hs2) in rimaste):
                        return d
                fatte = set()   # due piani col centro sotto i 3 m davano la stessa fila due volte (finestre doppie)
                for cz in sorted({round(i[3], 1) for i in info}):
                    zA, zB = (1.1, 2.0) if cz < 3.0 else (cz - 0.55, cz + 0.6)
                    w = 0.7 if cz < 3.0 else 0.75
                    if (round(zA, 2), round(zB, 2)) in fatte:
                        continue
                    fatte.add((round(zA, 2), round(zB, 2)))
                    s0 = min(ss) - 1.5; riga = []
                    while s0 <= max(ss) + 1.5:
                        if all(abs(s0 - q[0]) >= interasse for q in riga):
                            d = libera(s0, zA, zB, w)
                            if d is not None:
                                riga.append((s0, d))
                        s0 += passo
                    posti += [(q, zA, zB, w, d) for (q, d) in riga]
                for (q, zA, zB, w, d) in posti:   # conteggio (con la regola non ce ne sono)
                    pc_ = P(q, (zA + zB) / 2, d)
                    dv = vicino_cantonale(nome, pc_, n, w / 2 + 0.16, zA, zB)
                    if dv is not None:
                        VICINO_CANTONALE.append(('riaperta', 'finestra', nome, pc_, f"lasciata a {dv:.2f} m", None))
                if posti:
                    bm = nuove.setdefault(nome, nuovo_bm())
                    try:
                        for (q, zA, zB, w, d) in posti:
                            CM[0] = Matrix(((t.x, -n.x, 0, n.x * d), (t.y, -n.y, 0, n.y * d), (0, 0, 1, 0), (0, 0, 0, 1)))
                            finestra_finta(bm, q, w, zA, zB, None, 'pietra')
                    finally:
                        CM[0] = None
                    aggiunte += len(posti)
        cieche.append((nome, luogo, c, n, len(posti)))
    for nome, bm in nuove.items():   # le finestre nuove entrano nell'oggetto della casa
        ob = bpy.data.objects[nome]
        bm.transform(ob.matrix_world.inverted())
        tmp = oggetto("_finestre_riaperte", bm, MB, ob.users_collection[0])
        tmp.matrix_world = ob.matrix_world
        uv_finale(tmp)
        unisci([ob, tmp], nome)
    return cieche, aggiunte

# ----------------------------------------------------------------------
#  PALAZZO COMUNALE E TORRE
# ----------------------------------------------------------------------
def piramide(det, x0, y0, x1, y1, z, h, mi):
    a = [det.verts.new(p) for p in [(x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z)]]
    ap = det.verts.new(((x0 + x1) / 2, (y0 + y1) / 2, z + h))
    det.faces.new(a[::-1]).material_index = mi
    for i in range(4):
        det.faces.new((a[i], a[(i + 1) % 4], ap)).material_index = mi
    return Vector(((x0 + x1) / 2, (y0 + y1) / 2, z + h))

def campana(det, cx, cy, ztop):
    prof = [(0.06, ztop), (0.3, ztop - 0.05), (0.4, ztop - 0.5), (0.48, ztop - 0.95),
            (0.62, ztop - 1.15), (0.6, ztop - 1.2)]
    lathe(det, [(r, z) for r, z in prof], 20, I['bronzo'], T(cx, cy, 0))

STENDARDI = []; SCUDI = []   # messi in lista mentre si fanno gli edifici, costruiti alla fine (stendardi_borgo, scudi_borgo)
# riquadri dell'immagine stemma_borgo (2048 px, y dall'alto): x, y, px al metro, larghezza, altezza e punta in metri (crea_texture_stemma.py)
STEMMA_RIQUADRI = dict(lungo=(16, 16, 472, 0.95, 3.40, 0.36), corto=(496, 16, 472, 0.80, 2.10, 0.30),
                       scudo=(496, 1040, 300, 1.60, 2.10, 0.0), bandiera=(496, 1700, 440, 1.15, 0.73, 0.14))

def stendardo(M, xb, yb, ztop, larg=1.0, alt=3.0, muro=None, verso=-1, tipo='lungo', albero=None):
    """Telo con lo stemma: M = matrice dell'edificio, asta in alto lungo x, dritto verso y * verso, muro = y della parete
    (due bracci di ferro), albero = x dell'asta verticale (banderuole in cima alle torri)."""
    STENDARDI.append((M @ T(xb, yb, ztop) @ (RZ(math.pi) if verso > 0 else T(0, 0, 0)), larg, alt, tipo,
                      None if muro is None else abs(muro - yb), None if albero is None else (albero - xb) * -verso))

def _telo_stemma(bm, uv, sua, M, larg, alt, tipo, distanza, albero, taglio=False):
    """Telo appeso: guaina attorno all'asta, pieghe che nascono all'asta e si aprono verso il basso, orlo a punta. Il
    dritto guarda -y. Le pieghe cambiano da un telo all'altro (numeri casuali dalla posizione). Una sola faccia: il sito
    mette il retro (fodera) leggendo il verso della faccia."""
    c = M.translation; g = random.Random('stemma %.1f %.1f %.1f' % tuple(c)); st, fe = I['stendardo'], I['ferro']
    px, py, k, w0, h0, p0 = STEMMA_RIQUADRI[tipo]; punta = p0 * alt / h0; piccolo = alt < 1.2
    nu, nv = (12, 8) if piccolo else (18, 22); ra = 0.018 if piccolo else 0.024
    f1, f2, f3 = (g.uniform(0, 6.28) for _ in range(3)); n1 = g.uniform(1.6, 2.2); n2 = g.uniform(3.2, 4.2)
    amp = (0.026 if piccolo else 0.050) * g.uniform(0.85, 1.15); storto = g.uniform(-0.012, 0.012); Q = []
    for j in range(-4, nv + 1):
        riga = []
        for i in range(nu + 1):
            u = i / nu; x = (u - 0.5) * larg; orlo = alt - punta * abs(2 * u - 1)
            if j < 0:   # guaina: da dietro, sopra l'asta, fin davanti
                a = math.pi * (0.5 - (j + 4) / 4 * 0.95); y = ra * 1.35 * math.sin(a); z = ra * 1.35 * math.cos(a) + (0.0 if j > -4 else -0.05)
                v = max(0.0, -z) if j == -4 else 0.0
            else:
                t = j / nv; v = orlo * t; q = min(1.0, v / 0.5) * (0.45 + 0.55 * t)
                y = -ra * 1.35 + amp * q * (math.sin(6.283 * n1 * (u + 0.05 * t) + f1) + 0.45 * math.sin(6.283 * n2 * u + f2 + 1.2 * t)) \
                    + 0.018 * t * math.sin(3.1 * v + f3) - 0.02 * abs(2 * u - 1) ** 3 * t   # gli orli laterali girano appena
                x = x * (1 - 0.022 * math.sin(math.pi * min(1.0, t * 1.1))) + storto * t; z = -ra * 0.3 - v
            riga.append((bm.verts.new(M @ Vector((x, y, z))), ((px + u * w0 * k) / 2048, 1 - (py + min(1.0, v / alt) * h0 * k) / 2048)))
        Q.append(riga)
    for A, B in zip(Q, Q[1:]):
        for i in range(nu):
            q = (B[i], B[i + 1], A[i + 1], A[i]); f = bm.faces.new([p[0] for p in q]); f.material_index = st; f.smooth = True; f[sua] = 1
            for l, p in zip(f.loops, q): l[uv].uv = p[1]
    def tubo(a, b, r, seg=8):
        d = b - a; lathe(bm, [(r, 0), (r, d.length)], seg, fe, M @ Matrix.Translation(a) @ d.to_track_quat('Z', 'Y').to_matrix().to_4x4())
    if taglio:   # telo perpendicolare al muro: il muro e' a x = -distanza; asta che ne esce, piastra e saetta
        xm = -distanza; tubo(Vector((xm - 0.12, 0, 0)), Vector((larg / 2 + 0.10, 0, 0)), ra); sfera(bm, M @ Vector((larg / 2 + 0.12, 0, 0)), 0.042, fe)
        box(bm, (xm - 0.10, -0.06, -0.10), (xm + 0.014, 0.06, 0.30), fe, M)
        tubo(Vector((xm - 0.04, 0, 0.26)), Vector((larg * 0.18, 0, 0.0)), 0.011, 6)   # tirante sopra l'asta: il telo resta libero
        return
    for sx in (-1, 1):
        if albero is None: sfera(bm, M @ Vector((sx * (larg / 2 + 0.12), 0, 0)), 0.042, fe)
    if albero is None:
        tubo(Vector((-larg / 2 - 0.10, 0, 0)), Vector((larg / 2 + 0.10, 0, 0)), ra)
        for sx in (-1, 1):   # bracci dal muro, fuori dal telo
            x = sx * (larg / 2 + 0.055); tubo(Vector((x, 0, 0)), Vector((x, distanza + 0.1, 0)), 0.016, 6); box(bm, (x - 0.04, distanza - 0.012, -0.07), (x + 0.04, distanza + 0.1, 0.07), fe, M)
    else:
        s = 1 if albero > 0 else -1; tubo(Vector((albero, 0, 0)), Vector((-s * (larg / 2 + 0.08), 0, 0)), ra); sfera(bm, M @ Vector((-s * (larg / 2 + 0.10), 0, 0)), 0.034, fe)

def _muro_via(dg, lato, s, z):
    """Punto del muro di Via Maestra alla distanza s, alla quota z, con un raggio dal centro della strada."""
    A = Vector((*STRADE[0][2][1], 0)); d = (Vector((*STRADE[0][2][2], 0)) - A).normalized(); n = Vector((-d.y, d.x, 0)) * lato
    o = A + d * s + Vector((0, 0, z)); ok, p, nn, _, ob, _ = bpy.context.scene.ray_cast(dg, o, n, distance=6.0)
    if not ok: raise RuntimeError(f'stendardo di Via Maestra senza muro: lato {lato}, {s} m')
    return p, n, d, ob.name

def stendardi_borgo(coll, dg):
    """Tutti gli stendardi con lo stemma in un oggetto solo: palazzo, Torre dei Nobili, porte (registrati da stendardo())
    e Via Maestra. Da chiamare alla fine: non usa ne' RNG ne' RNG_D e non sposta niente."""
    bm = nuovo_bm(); uv = bm.loops.layers.uv.verify(); sua = bm.faces.layers.int.new('uv_sua')
    for M, larg, alt, tipo, dist, alb in STENDARDI: _telo_stemma(bm, uv, sua, M, larg, alt, tipo, dist, alb)
    larg, alt = 0.8, 2.1
    for lato, s in STENDARDI_VIA:
        z = STENDARDI_VIA_ASTA; p, n, d, chi = _muro_via(dg, lato, s, z); via = -n   # via = dal muro verso la strada
        sporge = max((p - _muro_via(dg, lato, s, h)[0]).dot(via) * -1 for h in (z - 0.4, z - 0.9, z - 1.4, z - 1.9))   # piani e marcapiani sotto l'asta
        dist = larg / 2 + 0.22 + max(0.0, sporge); c = p + via * dist
        # x del telo = verso la strada; il dritto (-y) guarda la piazza sul lato nord e la Porta Est sul lato sud
        y = Vector((0, 0, 1)).cross(via); M = Matrix(((via.x, y.x, 0, c.x), (via.y, y.y, 0, c.y), (0, 0, 1, z), (0, 0, 0, 1)))
        _telo_stemma(bm, uv, sua, M, larg, alt, 'corto', dist, None, taglio=True)
        print(f"    stendardo di Via Maestra: {chi}, lato {'nord' if lato > 0 else 'sud'}, {s} m, punta a {z - alt:.1f} m, sporge {dist + larg / 2:.2f} m")
    ob = oggetto('Stendardi_del_borgo', bm, MB, coll, ricalcola=False); uv_finale(ob)
    print(f"Stendardi con lo stemma: {len(STENDARDI)} su palazzo, torre e porte, {len(STENDARDI_VIA)} in Via Maestra")
    return ob

def scudi_borgo(coll):
    """Scudi di legno dipinto sopra le porte, appena bombati, nella cornice di pietra fatta con la porta."""
    bm = nuovo_bm(); uv = bm.loops.layers.uv.verify(); sua = bm.faces.layers.int.new('uv_sua'); px, py, k, w0, h0, _ = STEMMA_RIQUADRI['scudo']
    for M, xc, y0, zalto, larg in SCUDI:
        alt = larg * h0 / w0; Q = []; nu, nv = 12, 22
        for j in range(nv + 1):
            t = j / nv; hw = max(0.004, larg / 2 * scudo_semi(t)); riga = []
            for i in range(nu + 1):
                e = 2 * i / nu - 1; x = e * hw; y = 0.05 + 0.075 * (1 - (2 * x / larg) ** 2) * (1 - 0.35 * t)
                riga.append((bm.verts.new(M @ Vector((xc - x, y0 + y, zalto - alt * t))), ((px + (0.5 + x / larg) * w0 * k) / 2048, 1 - (py + t * h0 * k) / 2048)))
            Q.append(riga)
        def faccia(q, liscia):
            f = bm.faces.new([p[0] for p in q]); f.material_index = I['stendardo']; f.smooth = liscia; f[sua] = 1
            for l, p in zip(f.loops, q): l[uv].uv = p[1]
        for A, B in zip(Q, Q[1:]):
            for i in range(nu): faccia((B[i], B[i + 1], A[i + 1], A[i]), True)
        giro = Q[0] + [r[-1] for r in Q[1:]] + Q[-1][-2::-1] + [r[0] for r in Q[-2:0:-1]]   # bordo: spessore del legno fino alla cornice
        dietro = [(bm.verts.new(p.co - M.to_3x3() @ Vector((0, (M.inverted() @ p.co).y - y0, 0))), c) for p, c in giro]; fronte = [(bm.verts.new(p.co), c) for p, c in giro]
        for i in range(len(giro)): j = (i + 1) % len(giro); faccia((fronte[i], fronte[j], dietro[j], dietro[i]), False)
    ob = oggetto('Scudi_del_borgo', bm, MB, coll, ricalcola=False); uv_finale(ob); return ob

def scudo_semi(t):
    """Mezza larghezza dello scudo (1 = intera) alla frazione t dall'alto: la stessa curva di crea_texture_stemma.py."""
    return 1 - min(1.0, max(0.0, (t - 0.45) / 0.55)) ** 2.2

def scudo_porta(det, M, y0, zalto, larg):
    """Cornice di pietra attorno allo scudo (nella porta) e posto dello scudo dipinto."""
    alt = larg * 2.10 / 1.60; b = 0.13; lati = [(larg / 2 * scudo_semi(i / 14) + b * (1 - 0.35 * max(0.0, i / 14 - 0.45)), zalto - alt * i / 14) for i in range(14)]
    prism(det, [(x, z) for x, z in [(lati[0][0], zalto + b)] + lati + [(0.0, zalto - alt - b * 1.25)]] + [(-x, z) for x, z in reversed([(lati[0][0], zalto + b)] + lati)],
          y0, y0 + 0.07, I['pietra_cornici'], 'y')
    SCUDI.append((M.copy(), 0.0, y0 + 0.05, zalto, larg))

def finestre_laterali_palazzo(det, tg, W, D, z0, k, pb):
    for lato in ('sx', 'dx'):
        CM[0] = (RZ(-math.pi / 2) @ T(-D, 0, 0)) if lato == 'sx' else (T(W, 0, 0) @ RZ(math.pi / 2))
        try:
            for i in range(3):
                xc = D * (i + 0.5) / 3
                apertura(det, tg, ('finestra', xc, 1.0, 0.95, 2.45), z0, 0.0, -1, k, 'pietra', 'assi', pb)
        finally:
            CM[0] = None

def palazzo(M, coll):
    W, D = 16.0, 11.0; hg, hf = 4.6, 3.4
    pb, pc = I['pietra_blocchi'], I['pietra_cornici']
    det = nuovo_bm(); parti = []
    # piano terra: loggia ad archi
    tg = []; na = 4; span = W / na
    for i in range(na):
        xc = span * (i + 0.5); w = span - 1.1
        tg.append((arco_pts(xc - w / 2, xc + w / 2, -0.2, 3.9), -0.4, 3.6, 'y', pb))
        if i in (1, 2):
            prism(det, arco_pts(xc - 0.7, xc + 0.7, 0.0, 2.8), 3.52, 3.6, I['assi'])
            box(det, (xc - 0.9, 3.45, 2.8), (xc + 0.9, 3.6, 3.0), pc)
        else:
            prism(det, arco_pts(xc - 0.45, xc + 0.45, 1.2, 2.6), 3.56, 3.6, I['vetro'])
    for i in range(na + 1):
        x = span * i
        box(det, (max(-0.05, x - 0.62), -0.08, 0), (min(W + 0.05, x + 0.62), 0.0, 0.35), pc)
        box(det, (max(-0.05, x - 0.62), -0.1, 2.75), (min(W + 0.05, x + 0.62), 0.0, 2.95), pc)
    parti.append(guscio("Palazzo_p0", lambda bm: box(bm, (0, 0, 0), (W, D, hg), pb), tg, coll))
    box(det, (-0.1, -0.15, hg - 0.25), (W + 0.1, 0.05, hg + 0.05), pc)
    # primo piano: bifore
    tg = []; nb = 5; z0 = hg
    for i in range(nb):
        xc = W * (i + 0.5) / nb; w = 1.3
        apertura(det, tg, ('finestra', xc, w, 0.95, 2.75), z0, 0.0, -1, 1, 'pietra', 'assi', pb)
        lathe(det, [(0.07, z0 + 0.95), (0.06, z0 + 2.1), (0.1, z0 + 2.15)], 10, pc, T(xc, 0.1, 0))
        apertura(det, tg, ('finestra', xc, 1.0, 0.95, 2.4), z0, D, 1, 1, 'pietra', 'assi', pb)
    finestre_laterali_palazzo(det, tg, W, D, z0, 1, pb)
    parti.append(guscio("Palazzo_p1", lambda bm: box(bm, (0, 0, z0), (W, D, z0 + hf), pb), tg, coll))
    box(det, (-0.1, -0.15, z0 + hf - 0.1), (W + 0.1, 0.05, z0 + hf + 0.12), pc)
    # secondo piano
    tg = []; z1 = hg + hf
    for i in range(nb):
        xc = W * (i + 0.5) / nb
        apertura(det, tg, ('finestra', xc, 1.0, 0.9, 2.5), z1, 0.0, -1, 2, 'intonaco', 'imposte_verdi', pb)
        apertura(det, tg, ('finestra', xc, 1.0, 0.9, 2.4), z1, D, 1, 2, 'pietra', 'assi', pb)
    finestre_laterali_palazzo(det, tg, W, D, z1, 2, pb)
    parti.append(guscio("Palazzo_p2", lambda bm: box(bm, (0, 0, z1), (W, D, z1 + hf), pb), tg, coll))
    zt = hg + 2 * hf
    # beccatelli, parapetto e merli
    x = 0.3
    while x < W - 0.2:
        box(det, (x - 0.12, -0.4, zt - 0.45), (x + 0.12, 0.02, zt), pc); x += 0.6
    for (a, b) in [((-0.4, -0.4), (W + 0.4, 0.15)), ((-0.4, D - 0.15), (W + 0.4, D + 0.4)),
                   ((-0.4, -0.4), (0.15, D + 0.4)), ((W - 0.15, -0.4), (W + 0.4, D + 0.4))]:
        box(det, (a[0], a[1], zt), (b[0], b[1], zt + 0.6), pb)
    # tetto a padiglione in coppi dietro i merli
    zb = zt + 0.05; a0, a1, b0, b1 = 0.15, W - 0.15, 0.15, D - 0.15
    hd = (b1 - b0) / 2; hr = hd * math.tan(math.radians(24)); ym = (b0 + b1) / 2
    vb = [det.verts.new(p) for p in [(a0, b0, zb), (a1, b0, zb), (a1, b1, zb), (a0, b1, zb)]]
    r0 = det.verts.new((a0 + hd, ym, zb + hr)); r1 = det.verts.new((a1 - hd, ym, zb + hr))
    for fv in [(vb[0], vb[1], r1, r0), (vb[2], vb[3], r0, r1), (vb[1], vb[2], r1), (vb[3], vb[0], r0),
               (vb[3], vb[2], vb[1], vb[0])]:
        det.faces.new(fv).material_index = I['coppi']
    x = -0.4
    while x < W + 0.3:
        x0, x1 = x, min(x + 0.6, W + 0.4)
        prism(det, [(x0, zt + 0.6), (x1, zt + 0.6), (x1, zt + 1.6), ((x0 + x1) / 2, zt + 1.25), (x0, zt + 1.6)],
              -0.4, 0.15, pb, 'y')
        x += 1.1
    # torretta campanaria
    tx0, tx1, ty0, ty1 = W / 2 - 1.5, W / 2 + 1.5, D - 4.5, D - 1.5
    tg = [(arco_pts(W / 2 - 0.7, W / 2 + 0.7, zt + 2.2, zt + 4.0), ty0 - 0.5, ty1 + 0.5, 'y', I['mattoni']),
          (arco_pts(ty0 + 0.8, ty1 - 0.8, zt + 2.2, zt + 4.0), tx0 - 0.5, tx1 + 0.5, 'x', I['mattoni'])]
    parti.append(guscio("Palazzo_torretta", lambda bm: box(bm, (tx0, ty0, zt), (tx1, ty1, zt + 4.6), I['mattoni']), tg, coll))
    campana(det, W / 2, (ty0 + ty1) / 2, zt + 3.9)
    box(det, (tx0 - 0.2, ty0 - 0.2, zt + 4.6), (tx1 + 0.2, ty1 + 0.2, zt + 4.85), pc)
    ap = piramide(det, tx0 - 0.3, ty0 - 0.3, tx1 + 0.3, ty1 + 0.3, zt + 4.85, 2.6, I['ardesia'])
    lathe(det, [(0.03, ap.z - 0.2), (0.03, ap.z + 2.2)], 8, I['ferro'], T(ap.x, ap.y, 0))
    sfera(det, (ap.x, ap.y, ap.z + 0.5), 0.12, I['ferro'])
    stendardo(M, ap.x + 0.6, ap.y, ap.z + 2.15, larg=1.1, alt=0.7, tipo='bandiera', albero=ap.x)
    # stendardi in facciata
    for xb in (W * 0.4, W * 0.6):
        stendardo(M, xb, -0.55, zt - 0.75, larg=0.95, alt=3.4, muro=0.0)
    parti.append(oggetto("Palazzo_det", det, MB, coll))
    ob = unisci(parti, "Palazzo_Comunale")
    uv_finale(ob); ob.matrix_world = M; smussa(ob)
    occupa(rett_mondo(M, 0, 0, W, D))
    return ob

def torre(M, coll, pietra='pietra_campanile'):
    S, H, hb = 6.0, 24.0, 5.2
    pb = I[pietra]; pc = I['pietra_chiesa']   # campanile: pietra sua, cornici e orologio nell'arenaria della chiesa
    det = nuovo_bm(); parti = []
    tg = []
    for z in (6.0, 11.5, 17.0):
        p = rett(S / 2 - 0.16, S / 2 + 0.16, z, z + 1.2)
        tg += [(p, -0.3, 0.5, 'y', pb), (p, S - 0.5, S + 0.3, 'y', pb),
               (p, -0.3, 0.5, 'x', pb), (p, S - 0.5, S + 0.3, 'x', pb)]
        box(det, (S / 2 - 0.2, 0.44, z - 0.05), (S / 2 + 0.2, 0.48, z + 1.25), I['interno_buio'])
    tg.append((arco_pts(S / 2 - 0.7, S / 2 + 0.7, -0.2, 2.7), -0.3, 0.45, 'y', pb))
    prism(det, arco_pts(S / 2 - 0.7, S / 2 + 0.7, 0.0, 2.7), 0.3, 0.38, I['assi'])
    parti.append(guscio("Torre_fusto", lambda bm: box(bm, (0, 0, 0), (S, S, H), pb), tg, coll))
    for (cx, cy) in ((0, 0), (S - 0.55, 0), (0, S - 0.55), (S - 0.55, S - 0.55)):
        box(det, (cx - 0.08 if cx == 0 else cx, cy - 0.08 if cy == 0 else cy, 0),
            (cx + 0.55 if cx == 0 else S + 0.08, cy + 0.55 if cy == 0 else S + 0.08, H), pb)
    box(det, (-0.25, -0.25, H - 0.3), (S + 0.25, S + 0.25, H + 0.15), pc)
    tg = [(arco_pts(S / 2 - 1.3, S / 2 + 1.3, H + 0.9, H + 4.4), -0.5, S + 0.5, 'y', pb),
          (arco_pts(S / 2 - 1.3, S / 2 + 1.3, H + 0.9, H + 4.4), -0.5, S + 0.5, 'x', pb)]
    parti.append(guscio("Torre_cella", lambda bm: box(bm, (0, 0, H), (S, S, H + hb), pb), tg, coll))
    campana(det, S / 2, S / 2, H + 4.1)
    box(det, (0.2, S / 2 - 0.12, H + 4.1), (S - 0.2, S / 2 + 0.12, H + 4.3), I['legno_travi'])
    box(det, (-0.3, -0.3, H + hb), (S + 0.3, S + 0.3, H + hb + 0.35), pc)
    ap = piramide(det, -0.35, -0.35, S + 0.35, S + 0.35, H + hb + 0.35, 6.5, I['ardesia'])
    lathe(det, [(0.04, ap.z - 0.3), (0.04, ap.z + 1.8)], 8, I['ferro'], T(ap.x, ap.y, 0))
    sfera(det, (ap.x, ap.y, ap.z + 0.9), 0.14, I['ferro'])
    # orologio
    zc = H - 2.4
    Mc = T(S / 2, 0.0, zc) @ RX(math.radians(90))
    lathe(det, [(1.15, -0.02), (1.15, 0.1)], 32, pc, Mc, liscio=False)
    lathe(det, [(0.97, 0.1), (0.97, 0.13)], 32, I['intonaco_bianco'], Mc, liscio=False)
    for h12 in range(12):
        a = 2 * math.pi * h12 / 12
        box(det, (S / 2 + 0.82 * math.sin(a) - 0.035, -0.17, zc + 0.82 * math.cos(a) - 0.06),
            (S / 2 + 0.82 * math.sin(a) + 0.035, -0.13, zc + 0.82 * math.cos(a) + 0.06), I['ferro'])
    box(det, (S / 2 - 0.03, -0.2, zc - 0.05), (S / 2 + 0.03, -0.16, zc + 0.72), I['ferro'])
    prism(det, [(S / 2, zc - 0.04), (S / 2 + 0.5, zc + 0.25), (S / 2 + 0.47, zc + 0.3), (S / 2 - 0.03, zc + 0.01)],
          -0.21, -0.17, I['ferro'], 'y')
    parti.append(oggetto("Torre_det", det, MB, coll))
    ob = unisci(parti, "Torre_Campanaria")
    uv_finale(ob); ob.matrix_world = M; smussa(ob)
    occupa(rett_mondo(M, 0, 0, S, S))
    return ob

# ----------------------------------------------------------------------
#  EDIFICI DELLE ZONE: CHIESA, TORRE DEI NOBILI, PALAZZETTO
# ----------------------------------------------------------------------
def cornice_sagomata(det, x0, x1, y, z, verso, mi, sporto=0.4, alto=0.45, M=None):
    """Cornice in rilievo a tre gradoni (listello, gola, gocciolatoio) lungo x sulla faccia y;
    verso = -1 se la faccia guarda verso -y."""
    for (a, b, s) in ((0.0, 0.27, 0.3), (0.27, 0.55, 0.62), (0.55, 1.0, 1.0)):
        y1 = y + verso * sporto * s
        box(det, (x0 - sporto * s, min(y, y1), z + alto * a), (x1 + sporto * s, max(y, y1), z + alto * b), mi, M)

def lesena(det, x, y, z1, verso, mi, larg=0.7, sp=0.25, M=None):
    """Lesena in rilievo con zoccolo e capitello, sulla faccia y (verso = -1 verso -y)."""
    for (za, zb, dl, ds) in ((0.0, 0.7, 0.14, 0.12), (0.7, z1 - 0.45, 0.0, 0.0), (z1 - 0.45, z1, 0.12, 0.1)):
        y1 = y + verso * (sp + ds)
        box(det, (x - larg / 2 - dl, min(y, y1), za), (x + larg / 2 + dl, max(y, y1), zb), mi, M)

def chiesa(M, coll):
    """Chiesa di San Michele in arenaria a conci grandi: facciata a capanna con lesene e cornici in rilievo,
    rosone e portale strombato; fianchi con monofore, lesene e archetti pensili; abside semicircolare;
    tetto a capanna in coppi. Facciata a y=0 verso -y (il sagrato)."""
    B, L, H, F = 6.5, 24.0, 11.0, 7.0      # mezza larghezza navata, lunghezza, altezza, mezza facciata
    pend = math.atan(4.5 / B)
    pb = pc = I['pietra_chiesa']; fe = I['ferro']
    det = nuovo_bm(); parti = []
    zf = H + 0.3 + F * math.tan(pend)       # colmo della facciata (piu' alto del tetto: la nasconde)
    zro, rro = 11.9, 1.6                    # rosone
    cerchio = [(rro * math.cos(2 * math.pi * i / 32), zro + rro * math.sin(2 * math.pi * i / 32)) for i in range(32)]
    portale = arco_pts(-1.4, 1.4, -0.3, 5.2)
    tg = [(portale, -0.9, 0.95, 'y', pc), (cerchio, -0.9, 0.7, 'y', pc)]
    parti.append(guscio("Chiesa_facciata", lambda bm: prism(bm, [(-F, 0), (F, 0), (F, H + 0.3), (0, zf), (-F, H + 0.3)],
                                                             -0.5, 0.25, pb, 'y'), tg, coll))
    # navata con monofore sui fianchi
    tg = [(portale, -0.9, 0.95, 'y', pb), (cerchio, -0.9, 0.7, 'y', pb)]
    finestre = [4.0 + 4.5 * i for i in range(5)]
    for yc in finestre:
        a = arco_pts(yc - 0.45, yc + 0.45, 5.8, 9.4)
        tg += [(a, -B - 0.5, -B + 0.6, 'x', pb), (a, B - 0.6, B + 0.5, 'x', pb)]
        for xg in (-B + 0.55, B - 0.57):
            prism(det, arco_pts(yc - 0.45, yc + 0.45, 5.8, 9.4), xg, xg + 0.02, I['vetro'], 'x')
        for sx in (-1, 1):   # davanzale e ghiera della monofora, in rilievo
            x0, x1 = sorted((sx * B, sx * (B + 0.14)))
            box(det, (x0, yc - 0.65, 5.6), (x1, yc + 0.65, 5.8), pc)
            for i in range(8):
                a0, a1 = math.pi * i / 8, math.pi * (i + 1) / 8
                prism(det, [(yc + 0.45 * math.cos(a0), 9.0 + 0.45 * math.sin(a0)), (yc + 0.68 * math.cos(a0), 9.0 + 0.68 * math.sin(a0)),
                            (yc + 0.68 * math.cos(a1), 9.0 + 0.68 * math.sin(a1)), (yc + 0.45 * math.cos(a1), 9.0 + 0.45 * math.sin(a1))],
                      x0, x1, pc, 'x')
    parti.append(guscio("Chiesa_navata", lambda bm: box(bm, (-B, 0.2, 0), (B, L, H), pb), tg, coll))
    # facciata: zoccolo, lesene con base e capitello, cornice marcapiano e cornici rampanti a due ordini, croce
    cornice_sagomata(det, -F, F, -0.5, 0.0, -1, pc, sporto=0.25, alto=0.6)
    for x in (-F + 0.35, -3.2, 3.2, F - 0.35):
        lesena(det, x, -0.5, 9.3, -1, pc)
    cornice_sagomata(det, -F - 0.1, F + 0.1, -0.5, 9.25, -1, pc, sporto=0.45, alto=0.5)
    for s in (-1, 1):
        prism(det, [(s * (F + 0.15), H + 0.15), (0, zf - 0.05), (0, zf + 0.3), (s * (F + 0.15), H + 0.5)], -0.75, -0.4, pc, 'y')
        prism(det, [(s * (F + 0.3), H + 0.4), (0, zf + 0.2), (0, zf + 0.5), (s * (F + 0.3), H + 0.7)], -0.95, -0.4, pc, 'y')
        for i in range(10):   # archetti pensili sotto la cornice rampante
            t0 = (i + 0.5) / 10.5
            xa = s * (F - 0.4) * (1 - t0); za = H + 0.3 + (F - 0.4) * t0 * math.tan(pend) - 0.15
            box(det, (xa - 0.08, -0.62, za - 0.45), (xa + 0.08, -0.5, za), pc)
    box(det, (-0.07, -0.65, zf + 0.45), (0.07, -0.5, zf + 1.8), fe)
    box(det, (-0.42, -0.65, zf + 1.25), (0.42, -0.5, zf + 1.38), fe)
    # portale strombato: tre ghiere a gradoni, battenti, gradini
    for k in range(3):
        ghiera(det, 1.4 + 0.3 * k, 5.2 + 0.3 * k, -0.5 - 0.1 * k, -1, 0.3, pc)
    prism(det, portale, 0.85, 0.95, I['assi'], 'y')
    for z in (1.0, 2.6, 4.0):
        box(det, (-1.35, 0.8, z), (1.35, 0.85, z + 0.08), fe)
    box(det, (-0.03, 0.8, 0.0), (0.03, 0.85, 5.0), I['legno_travi'])
    for i in range(3):
        box(det, (-3.0 + 0.3 * i, -1.8 + 0.4 * i, 0.0), (3.0 - 0.3 * i, -0.5, 0.16 * (i + 1)), pc)
    # terra portata dalla pioggia sotto lo zoccolo sporgente: senza, le pietre chiare del selciato tagliate dal muro in
    # ombra facevano una riga bianca lunga tutta la facciata
    gt = random.Random('terra sotto lo zoccolo'); bt = nuovo_bm()
    for xa, xb in ((-F - 0.05, -2.9), (2.9, F + 0.05)):
        n = 40; R3 = []
        for i in range(n + 1):
            x = xa + (xb - xa) * i / n; l = 0.12 + 0.035 * math.sin(x * 2.9) + gt.uniform(-.025, .03)
            R3.append([bt.verts.new(M @ Vector(v)) for v in ((x, -0.5, 0.062 + gt.uniform(-.006, .006)), (x, -0.575 - l * .45, 0.042 + gt.uniform(-.004, .004)), (x, -0.575 - l, 0.012))])
        for a, b in zip(R3, R3[1:]):
            for j in range(2): bt.faces.new((a[j], a[j + 1], b[j + 1], b[j])).smooth = True
    in_su(bt); uv_finale(oggetto("Chiesa_terriccio", bt, ['fango'], coll, ricalcola=False))
    registra_scala("Gradini della chiesa", M, (0.0, -1.8), (0.0, 1.0), 6.0)
    # soglia del portale a filo dello zoccolo (60 cm, uno scalino di 12 cm sopra l'ultimo gradino): senza, il vano
    # strombato restava a terra, 60 cm sotto lo zoccolo, e nel sito il giocatore ci cadeva senza poter risalire
    box(det, (-1.42, -0.52, 0.0), (1.42, 0.86, 0.6), pc)
    # rosone: vetro, ghiera a due anelli, mozzo, raggi e anello intermedio
    Mr = lambda y: T(0, y, zro) @ RX(math.radians(90))
    lathe(det, [(rro, 0.0), (rro, 0.02)], 32, I['vetro'], Mr(0.55))
    lathe(det, [(rro, 0.0), (rro + 0.3, 0.0), (rro + 0.3, 0.16), (rro, 0.16)], 32, pc, Mr(-0.5), chiuso=True)
    lathe(det, [(rro + 0.3, 0.0), (rro + 0.55, 0.0), (rro + 0.55, 0.3), (rro + 0.3, 0.3)], 32, pc, Mr(-0.5), chiuso=True)
    lathe(det, [(0.4, -0.06), (0.55, -0.06), (0.55, 0.06), (0.4, 0.06)], 20, pc, Mr(0.0), chiuso=True)
    for i in range(12):
        box(det, (0.5, -0.06, -0.05), (rro + 0.05, 0.06, 0.05), pc, T(0, 0.0, zro) @ RY(2 * math.pi * i / 12))
    lathe(det, [(rro * 0.72, -0.05), (rro * 0.78, -0.05), (rro * 0.78, 0.05), (rro * 0.72, 0.05)], 28, pc, Mr(0.0),
          chiuso=True)
    # fianchi: zoccolo, lesene, archetti pensili e cornice di gronda a gradoni
    for sx in (-1, 1):
        Mf = T(sx * B, 0, 0) @ RZ(sx * math.pi / 2)    # -y locale verso l'esterno del fianco
        xl = lambda y, sx=sx: y if sx > 0 else -y      # ascissa locale del punto y della navata
        x0, x1 = sorted((xl(0.25), xl(L)))
        cornice_sagomata(det, x0, x1, 0.0, 0.0, -1, pc, sporto=0.22, alto=0.55, M=Mf)
        for yc in [2.0] + [y + 2.25 for y in finestre[:-1]] + [L - 0.3]:
            lesena(det, xl(yc), 0.0, H - 0.75, -1, pc, larg=0.6, sp=0.22, M=Mf)
        y = 0.7
        while y < L - 0.5:   # archetti pensili
            xc = xl(y + 0.4); zs = H - 1.05
            for i in range(6):
                a0, a1 = math.pi * i / 6, math.pi * (i + 1) / 6
                prism(det, [(xc + 0.3 * math.cos(a0), zs + 0.3 * math.sin(a0)), (xc + 0.4 * math.cos(a0), zs + 0.4 * math.sin(a0)),
                            (xc + 0.4 * math.cos(a1), zs + 0.4 * math.sin(a1)), (xc + 0.3 * math.cos(a1), zs + 0.3 * math.sin(a1))],
                      -0.14, 0.0, pc, 'y', Mf)
            box(det, (xl(y) - 0.06, -0.14, zs - 0.25), (xl(y) + 0.06, 0.0, zs + 0.05), pc, Mf)
            y += 0.8
        cornice_sagomata(det, x0, x1, 0.0, H - 0.6, -1, pc, sporto=0.4, alto=0.6, M=Mf)
    # tetto a capanna (dietro la facciata) e timpano posteriore
    CM[0] = T(-B, 0, 0)
    try:
        zr = tetto_fronte(det, 2 * B, 0.85, L, H, pend, 'coppi', False)
        prism(det, [(0, H), (2 * B, H), (B, zr)], L - 0.3, L, pb, 'y')
    finally:
        CM[0] = None
    # abside semicircolare con lesene, monofore, cornice a gradoni e tetto a cono
    Ma = T(0, L, 0)
    lathe(det, [(5.0, 0.0), (5.0, 8.0)], 32, pb, Ma)
    for (r, z0, z1) in ((5.22, 0.0, 0.5), (5.15, 7.4, 7.6), (5.3, 7.6, 7.8), (5.45, 7.8, 8.05)):
        lathe(det, [(5.0, z0), (r, z0), (r, z1), (5.0, z1)], 32, pc, Ma, chiuso=True)
    for a in (20, 55, 90, 125, 160):
        box(det, (4.95, -0.28, 0.5), (5.2, 0.28, 7.4), pc, Ma @ RZ(math.radians(a)))
    lathe(det, [(5.55, 8.0), (0.3, 11.4)], 32, I['coppi'], Ma, cap0=False, liscio=False)
    for a in (72, 108):
        box(det, (4.97, -0.22, 3.6), (5.04, 0.22, 6.2), I['vetro'], Ma @ RZ(math.radians(a)))
    parti.append(oggetto("Chiesa_det", det, MB, coll))
    ob = unisci(parti, "Chiesa_San_Michele")
    uv_finale(ob); ob.matrix_world = M; smussa(ob)
    return ob

def _uv_scala_torre(ob, S, alz):
    """UV della scala della Torre dei Nobili, dopo uv_finale. Le lastre delle pedate (pietra_chiesa) prendono ognuna
    un pezzo diverso della texture (spostamento fisso per gradino: la proiezione a scatola dava a pedate vicine un
    disegno continuo, e dall'alto la scala sembrava una rampa liscia); le sommita' inclinate dei parapetti hanno le
    UV sul piano della faccia, in metri (la proiezione a scatola le stirava fino al 12%). Nessun numero casuale."""
    me = ob.data; bm = bmesh.new(); bm.from_mesh(me); bm.normal_update()
    uv = bm.loops.layers.uv.verify()
    nomi = [(sl.material.name if sl.material else '') for sl in ob.material_slots]
    for f in bm.faces:
        nm = nomi[f.material_index] if f.material_index < len(nomi) else ''
        c = f.calc_center_median()
        if c.y < S - 0.25 or c.z > 4.5:          # solo la scala, a nord della facciata
            continue
        if nm == 'pietra_chiesa':
            k = round((c.z + 0.03) / alz)          # gradino della lastra (piano a k * alz)
            du, dv = (k * 0.618) % 1.0 * 4.0, (k * 0.382) % 1.0 * 4.0   # 4 m: lato della texture (tile)
            for l in f.loops:
                l[uv].uv = (l[uv].uv.x + du, l[uv].uv.y + dv)
        elif nm == 'pietra_blocchi' and 0.15 < abs(f.normal.z) < 0.95:
            t = Vector((-f.normal.y, f.normal.x, 0.0)).normalized(); b = f.normal.cross(t)
            for l in f.loops:
                l[uv].uv = (l.vert.co.dot(t), l.vert.co.dot(b))
    bm.to_mesh(me); bm.free()

def torre_nobili(M, coll):
    """Torre gentilizia alta e stretta: buche pontaie, poche finestre ad arco, porta rialzata, merli."""
    S, H = 5.8, 27.0
    pb = I['pietra_blocchi']
    det = nuovo_bm(); tg = []
    for z in (9.0, 15.0, 21.0):
        a = arco_pts(S / 2 - 0.4, S / 2 + 0.4, z, z + 1.6)
        tg += [(a, -0.3, 0.5, 'y', pb), (a, S - 0.5, S + 0.3, 'y', pb), (a, -0.3, 0.5, 'x', pb), (a, S - 0.5, S + 0.3, 'x', pb)]
    porta_r = arco_pts(S / 2 - 0.55, S / 2 + 0.55, 3.2, 5.6)   # porta rialzata, con scala di legno
    tg.append((porta_r, S - 0.5, S + 0.3, 'y', pb))
    corpo = guscio("Torre_Nobili_corpo", lambda bm: box(bm, (0, 0, 0), (S, S, H), pb), tg, coll)
    for z in (9.0, 15.0, 21.0):   # vetri sui quattro lati
        a = arco_pts(S / 2 - 0.4, S / 2 + 0.4, z, z + 1.6)
        prism(det, a, 0.45, 0.47, I['vetro'], 'y'); prism(det, a, S - 0.47, S - 0.45, I['vetro'], 'y')
        prism(det, a, 0.45, 0.47, I['vetro'], 'x'); prism(det, a, S - 0.47, S - 0.45, I['vetro'], 'x')
    prism(det, porta_r, S - 0.46, S - 0.42, I['assi'], 'y')
    # scala a L in pietra addossata alla facciata nord (SCALA_TORRE): pianerottolo davanti alla porta rialzata,
    # (pedate in lastre di arenaria, ognuna con un pezzo diverso della texture: _uv_scala_torre)
    # rampa verso est, ripiano d'angolo oltre lo spigolo della torre e rampa verso nord, cosi' il primo gradino
    # guarda lo spiazzo aperto (regola P_SCALA_LIBERO del controllo dei percorsi). Gradini pieni fino a terra con
    # la lastra di copertina che sporge 3 cm sul gradino di sotto; parapetti pieni (sp) lungo la rampa est, sui
    # lati del ripiano verso la casa d'angolo e verso lo spiazzo a sud-est e lungo la parte alta della rampa nord
    # (fino al terzo gradino). Nessun numero casuale.
    n, ped, lg, m = SCALA_TORRE; alz = 3.2 / n; pt = I['pietra_chiesa']; sp = 0.2   # pedate: lastre di arenaria
    xa, xb = S / 2 - 0.65, S / 2 + 0.65            # pianerottolo: la porta (1,1 m) e 0,1 m per parte
    box(det, (xa, S, 0.0), (xb, S + lg, 3.2 - 0.06), pb)
    box(det, (xa, S, 3.2 - 0.06), (xb, S + lg, 3.2), pt)
    for k in range(m + 1, n):                       # rampa est: gradino k (piano a k * alz), piu' basso verso est
        x0 = xb + (n - 1 - k) * ped; x1 = x0 + ped; z = k * alz
        box(det, (x0, S, 0.0), (x1, S + lg, z - 0.06), pb)
        box(det, (x0, S, z - 0.06), (x1 + 0.03, S + lg, z), pt)
    xr0 = xb + (n - 1 - m) * ped; xr1 = xr0 + lg; zr = m * alz   # ripiano d'angolo
    box(det, (xr0, S, 0.0), (xr1, S + lg, zr - 0.06), pb)
    box(det, (xr0, S, zr - 0.06), (xr1, S + lg + 0.03, zr), pt)
    for k in range(1, m):                           # rampa nord: gradino k, piu' basso verso nord
        y0 = S + lg + (m - 1 - k) * ped; y1 = y0 + ped; z = k * alz
        box(det, (xr0, y0, 0.0), (xr1, y1, z - 0.06), pb)
        box(det, (xr0 - 0.03, y0, z - 0.06), (xr1, y1 + 0.03, z), pt)
    # parapetti: lungo la rampa est (fino al ripiano), sul lato est del ripiano e della rampa nord, a sud del ripiano
    prism(det, [(xa, 0.0), (xr0, 0.0), (xr0, zr + 0.9), (xb, 3.2 + 0.9), (xa, 3.2 + 0.9)], S + lg, S + lg + sp, pb, 'y')
    ye = S + lg + (m - 3) * ped; ze = zr - (ye - S - lg) * alz / ped
    prism(det, [(S - sp, 0.0), (ye, 0.0), (ye, ze + 0.9), (S + lg, zr + 0.9), (S - sp, zr + 0.9)], xr1, xr1 + sp, pb, 'x')
    box(det, (S, S - sp, 0.0), (xr1, S, zr + 0.9), pb)
    box(det, (xa - 0.25, S, 0.0), (xa, S + lg + sp, 3.2 + 0.9), pb)   # testata del pianerottolo
    registra_scala("Scala della Torre dei Nobili", M, ((xr0 + xr1) / 2, S + lg + (m - 1) * ped + 0.03), (0.0, -1.0), lg)
    z = 2.0
    while z < H - 2.0:   # buche pontaie
        sopra_aperture = any(zw - 0.3 <= z <= zw + 1.9 for zw in (3.2, 9.0, 15.0, 21.0))
        for f, Mf in enumerate(facce_casa(S, S)):
            for x in ((1.0, S - 1.0) if sopra_aperture else (1.0, S / 2, S - 1.0)):
                box(det, (x - 0.08, -0.03, z), (x + 0.08, 0.0, z + 0.16), I['interno_buio'], Mf[1])
        z += 1.7
    coronamento(det, 0, 0, S, S, H, pb)
    stendardo(M, S / 2, -0.55, H - 1.0, larg=1.0, alt=3.6, muro=0.0)
    ob = unisci([corpo, oggetto("Torre_Nobili_det", det, MB, coll)], "Torre_dei_Nobili")
    uv_finale(ob); _uv_scala_torre(ob, S, 3.2 / SCALA_TORRE[0]); ob.matrix_world = M; smussa(ob)
    return ob

def edifici_zone(coll, acc):
    """Chiesa, torre e palazzetto dei nobili, giardini, orti del borgo, alberi sul sagrato."""
    x0, y0, x1, y1 = LOTTO_CHIESA
    chiesa(T((x0 + x1) / 2, y0 + 0.6, 0), coll)
    x0, y0, x1, y1 = LOTTO_TORRE_NOBILI
    torre_nobili(T(x0 + 0.05, y0 + 0.1, 0), coll)
    x0, y0, x1, y1 = LOTTO_PALAZZETTO   # palazzetto con cortiletto davanti, verso Via dei Nobili
    Mp = T(x0 + 0.2, y0 + 2.2, 0)
    edificio("Palazzetto_Nobile", x1 - x0 - 0.4, y1 - y0 - 2.4, 3, 'pietra', 'lato', Mp, coll, lati=(True, True),
             Z=STILI_ZONA['nobili'])
    acc.pavimenta(Mp, 0, -2.2, x1 - x0 - 0.4, 0, 'cortile')
    for (x0, y0, x1, y1) in GIARDINI:
        acc.giardino(x1 - x0, y1 - y0, T(x0, y0, 0))
    for (x0, y0, x1, y1) in ORTI:
        acc.orto(x1 - x0, y1 - y0, T(x0, y0, 0))
    x0, y0, x1, y1 = SAGRATO
    for (x, y) in ((x0 + 2.0, y0 + 2.5), (x0 + 2.0, y1 - 2.5), (x1 - 2.0, y1 - 2.5)):
        albero(acc.det, T(x, y, 0), 0.8, 'jacaranda_tree')

# ----------------------------------------------------------------------
#  EDIFICI CON UN RUOLO (passo 4)
#  Ogni lotto ha un sistema locale: facciata principale a y=0 verso -y (la strada), x da 0 a W, profondita' D.
# ----------------------------------------------------------------------

def lotto(rett, fronte):
    """Matrice, larghezza e profondita' del lotto con la facciata verso 'S', 'N', 'E' o 'O'."""
    x0, y0, x1, y1 = rett
    if fronte == 'S': return T(x0, y0, 0), x1 - x0, y1 - y0
    if fronte == 'N': return T(x1, y1, 0) @ RZ(math.pi), x1 - x0, y1 - y0
    if fronte == 'O': return T(x0, y1, 0) @ RZ(-math.pi / 2), y1 - y0, x1 - x0
    return T(x1, y0, 0) @ RZ(math.pi / 2), y1 - y0, x1 - x0

def luce_calda(nome, pos, watt, coll):
    """Luce puntiforme arancio (brace della forgia, bocca del forno)."""
    ld = bpy.data.lights.new(nome, 'POINT'); ld.energy = watt; ld.color = (1.0, 0.45, 0.15)
    ld.shadow_soft_size = 0.25
    ob = bpy.data.objects.new(nome, ld); ob.location = pos; coll.objects.link(ob)

def _bx(det, M, a, b, mat):
    box(det, a, b, I[mat], M)

def tavolo(det, M, lungo=1.8):
    """Tavolo d'osteria con due panche, una brocca e due boccali."""
    h = lungo / 2
    _bx(det, M, (-h, -0.4, 0.72), (h, 0.4, 0.78), 'assi')
    for (lx, ly) in ((-h + 0.1, -0.3), (h - 0.18, -0.3), (-h + 0.1, 0.22), (h - 0.18, 0.22)):
        _bx(det, M, (lx, ly, 0), (lx + 0.08, ly + 0.08, 0.72), 'legno_travi')
    for by in (-0.78, 0.63):
        _bx(det, M, (-h, by, 0.42), (h, by + 0.15, 0.46), 'assi')
        for lx in (-h + 0.1, h - 0.17):
            _bx(det, M, (lx, by + 0.03, 0), (lx + 0.07, by + 0.12, 0.42), 'legno_travi')
    lathe(det, [(0.07, 0.78), (0.09, 0.86), (0.06, 0.98), (0.05, 1.02)], 10, I['terracotta'], M @ T(rr(-0.3, 0.3), 0.05, 0))
    for x in (-0.5, 0.45):
        lathe(det, [(0.04, 0.78), (0.045, 0.9)], 8, I['legno_grezzo'], M @ T(x, rr(-0.2, 0.2), 0), cap1=False)

def cassa(det, M, w=0.7, d=0.5, h=0.5):
    _bx(det, M, (0, 0, 0), (w, d, h), 'legno_grezzo')
    for z in (0.04, h - 0.08):   # assi di rinforzo
        _bx(det, M, (-0.015, -0.015, z), (w + 0.015, d + 0.015, z + 0.06), 'legno_travi')

def fune(det, M, p, q, r=0.012, mat='juta'):
    """Tratto di fune dritto da p a q (cilindro a 6 lati)."""
    p, q = Vector(p), Vector(q); d = q - p
    R = d.to_track_quat('Z', 'Y').to_matrix().to_4x4()
    lathe(det, [(r, 0.0), (r, d.length)], 6, I[mat], M @ Matrix.Translation(p) @ R)

def cassa_appesa(det, M, x, y, dim, zfune):
    """Cassa issata dall'argano: due funi la cingono (sopra, sotto e ai lati), quattro bracci salgono dagli
    spigoli delle legature a un anello di ferro, e la fune dell'argano sale dall'anello alla carrucola (zfune)."""
    w, d, h, z0, zanello, rot = dim
    Mc = M @ T(x, y, z0) @ RZ(rot)
    cassa(det, Mc @ T(-w / 2, -d / 2, 0), w, d, h)
    e, lb = 0.022, 0.04   # spessore e larghezza delle legature
    for bx in (-w * 0.3, w * 0.3):   # due legature attorno alla cassa, in piani perpendicolari al lato lungo
        x0, x1 = bx - lb / 2, bx + lb / 2
        _bx(det, Mc, (x0, -d / 2 - 0.016 - e, h + 0.015), (x1, d / 2 + 0.016 + e, h + 0.015 + e), 'juta')   # sopra
        _bx(det, Mc, (x0, -d / 2 - 0.016 - e, -e), (x1, d / 2 + 0.016 + e, 0.0), 'juta')                    # sotto
        for sy in (-1, 1):   # ai lati, fuori dalle assi di rinforzo
            y0, y1 = sorted((sy * (d / 2 + 0.016), sy * (d / 2 + 0.016 + e)))
            _bx(det, Mc, (x0, y0, -e), (x1, y1, h + 0.015 + e), 'juta')
    anello = Vector((0.0, 0.0, zanello - z0))
    for bx in (-w * 0.3, w * 0.3):   # bracci: dagli spigoli superiori delle legature all'anello
        for sy in (-1, 1):
            fune(det, Mc, (bx, sy * (d / 2 + 0.02), h + 0.03), anello, 0.011)
    lathe(det, [(0.05, -0.012), (0.062, 0.0), (0.05, 0.012), (0.038, 0.0)], 12, I['ferro'],
          Mc @ T(0, 0, zanello - z0 + 0.05) @ RX(math.pi / 2), chiuso=True)
    fune(det, M, (x, y, zanello + 0.1), (x, y, zfune), 0.012)
    for _ in range(113):   # il sacco che c'era prima usava 113 numeri di RNG: la sequenza (e il borgo) non cambia
        rr(0.0, 1.0)

def carretto(det, M):
    """Carretto a due ruote con stanghe."""
    _bx(det, M, (-1.1, -0.6, 0.62), (1.1, 0.6, 0.7), 'assi')
    for (a, b) in (((-1.1, -0.6), (1.1, -0.56)), ((-1.1, 0.56), (1.1, 0.6)), ((-1.1, -0.6), (-1.06, 0.6)), ((1.06, -0.6), (1.1, 0.6))):
        _bx(det, M, (a[0], a[1], 0.7), (b[0], b[1], 1.0), 'assi')
    for sy in (-0.72, 0.72):
        Mw = M @ T(0.1, sy, 0.55) @ RX(math.radians(90))
        lathe(det, [(0.55, -0.04), (0.55, 0.04), (0.48, 0.04), (0.48, -0.04)], 24, I['legno_travi'], Mw, chiuso=True)
        lathe(det, [(0.1, -0.07), (0.1, 0.07)], 10, I['legno_travi'], Mw)
        for s in range(8):
            box(det, (0.08, -0.02, -0.02), (0.5, 0.02, 0.02), I['legno_travi'], Mw @ RZ(s * math.pi / 4))
    for sy in (-0.5, 0.5):
        prism(det, [(1.1, 0.62), (2.6, 0.05), (2.6, 0.13), (1.1, 0.7)], sy - 0.03, sy + 0.03, I['legno_travi'], 'y', M)

# --- insegna della locanda ---------------------------------------------------------------------------------
# La parte appesa (catene + tavola) e' un oggetto a parte, "Insegna_Cinghiale", con l'origine sull'asse del braccio:
# Y locale = braccio (dal muro verso la strada), X = normale della tavola, Z in alto. Nel web oscilla rigida attorno
# a quell'asse (esporta_borgo.py la riconosce dal nome, citta.js la fa dondolare con le raffiche del vento);
# il braccio di ferro battuto resta nei dettagli della locanda.
# legno: rough_wood come le travi, venatura lungo l'asse; ogni asse prende una striscia diversa della parte senza chiodi
# (INS_LEGNO_U = dove comincia, in m; la fascia pulita e' quella di LEGNI)
INS_LEGNO_U = (0.47, 0.70, 0.56)
INS_VENA, INS_FASCE = 1.6, 3           # INS_VENA: ampiezza dello scarto casuale lungo l'asse; INS_FASCE: tagli orizzontali
INS_T, INS_R = 0.04, 0.009             # spessore delle assi, raggio dei bordi arrotondati
INS_MEZZA, INS_CATENE = 0.58, 0.53     # mezza larghezza della tavola, posizione delle catene (y)
INS_FRECCIA, INS_ASSE_H, INS_FESSURA = 0.06, 0.236, 0.004   # freccia dell'arco in alto, altezza di un'asse, fessura
INS_BRACCIO = (-0.80, 0.62)            # braccio: dal muro (y locale) alla punta
# sagoma del cinghiale rivolto a destra (u verso la testa, v in alto, zampe a v = 0) e parti chiare al suo interno:
# groppa bassa e spiovente, spalle alte con la criniera irta lungo tutta la schiena, testa grande a cuneo con la fronte
# dritta che scende fino al grugno, zanne a falce, zampe corte e robuste (la prima versione sembrava un maiale)
def _sagoma_cinghiale():
    def dorso(u):   # schiena senza le setole: dalla groppa sale alle spalle, poi il collo scende verso l'orecchio
        t = min(1.0, max(0.0, (u - 0.08) / 0.5))
        return 0.37 + 0.2 * math.sin(t * math.pi / 2) - 0.03 * max(0.0, (u - 0.6) / 0.1)
    p = [(0.075, 0.33), (0.088, 0.365)]
    u, k = 0.095, 0
    while u < 0.67:   # setole: punte inclinate all'indietro, irregolari, piu' alte sulle spalle e sul collo
        h = 0.02 + 0.05 * min(1.0, max(0.0, (u - 0.08) / 0.45)) * (0.75 + 0.25 * ((k * 7) % 3) / 2)
        p += [(u, dorso(u)), (u - 0.004, dorso(u) + h), (u + 0.014, dorso(u + 0.014))]
        u += 0.022; k += 1
    p += [(0.70, 0.545), (0.705, 0.6), (0.712, 0.645), (0.73, 0.595), (0.745, 0.545),                    # orecchio
          (0.80, 0.49), (0.86, 0.42), (0.92, 0.35), (0.965, 0.3), (0.99, 0.285),                          # fronte dritta
          (1.0, 0.27), (1.0, 0.18), (0.99, 0.165),                                                        # grugno
          (0.95, 0.16), (0.9, 0.15), (0.85, 0.14), (0.8, 0.13), (0.755, 0.12),                            # mascella, gola
          (0.745, 0.075), (0.748, 0.03), (0.756, 0.0), (0.716, 0.0), (0.71, 0.04), (0.705, 0.085),        # zampe davanti
          (0.694, 0.09), (0.69, 0.045), (0.693, 0.008), (0.656, 0.008), (0.654, 0.05), (0.648, 0.105),
          (0.58, 0.115), (0.48, 0.12), (0.39, 0.13), (0.33, 0.125),                                      # ventre che risale
          (0.322, 0.075), (0.325, 0.03), (0.332, 0.0), (0.294, 0.0), (0.288, 0.04), (0.282, 0.085),       # zampe dietro
          (0.272, 0.088), (0.266, 0.045), (0.268, 0.008), (0.232, 0.008), (0.228, 0.05), (0.218, 0.12),
          (0.17, 0.17), (0.125, 0.22), (0.09, 0.28),                                                      # coscia
          (0.085, 0.292), (0.066, 0.278), (0.055, 0.252), (0.05, 0.222), (0.042, 0.212),                  # coda
          (0.034, 0.228), (0.041, 0.258), (0.054, 0.292), (0.075, 0.308)]
    return p
SAGOMA_CINGHIALE = _sagoma_cinghiale()
BUCHI_CINGHIALE = [
    [(0.828, 0.395), (0.842, 0.404), (0.856, 0.395), (0.842, 0.386)],                                     # occhio
    [(0.905, 0.17), (0.935, 0.178), (0.96, 0.196), (0.976, 0.225), (0.98, 0.255), (0.972, 0.28),          # zanna a falce
     (0.962, 0.262), (0.962, 0.24), (0.952, 0.218), (0.935, 0.203), (0.915, 0.196), (0.9, 0.192)],
    [(0.85, 0.158), (0.868, 0.166), (0.882, 0.184), (0.886, 0.21), (0.877, 0.216), (0.873, 0.194),        # zanna di la'
     (0.86, 0.178), (0.845, 0.172)],
    [(0.992, 0.19), (0.995, 0.19), (0.995, 0.262), (0.992, 0.262)],                                       # disco del grugno
    [(0.64, 0.47), (0.66, 0.39), (0.665, 0.29), (0.65, 0.2), (0.659, 0.2), (0.676, 0.29),
     (0.671, 0.39), (0.649, 0.47)],                                                                       # spalla
    [(0.2, 0.36), (0.235, 0.3), (0.25, 0.23), (0.24, 0.17), (0.249, 0.17), (0.26, 0.23),
     (0.246, 0.305), (0.208, 0.365)],                                                                     # coscia
]

def _pulisci(pts, d=0.001):
    out = []
    for p in pts:
        if not out or (p - out[-1]).length > d:
            out.append(p)
    if len(out) > 2 and (out[0] - out[-1]).length <= d:
        out.pop()
    return out

def _sposta(pts, d):
    """Contorno chiuso (antiorario) spostato verso l'interno di d (d < 0: verso l'esterno), spigoli a mitra."""
    n = len(pts); out = []
    for i in range(n):
        a, b, c = pts[i - 1], pts[i], pts[(i + 1) % n]
        e1 = (b - a).normalized(); e2 = (c - b).normalized()
        n1 = Vector((e1.y, -e1.x)); n2 = Vector((e2.y, -e2.x))   # normali esterne
        m = n1 + n2
        m = m.normalized() if m.length > 1e-6 else n1
        out.append(b - m * (d / max(0.5, m.dot(n1))))
    return out

def _bordo_alto(y, z_alto):
    """Lato alto della tavola: arco leggero, z_alto ai lati, z_alto + freccia al centro."""
    return z_alto + INS_FRECCIA * (1.0 - (y / INS_MEZZA) ** 2)

def _contorno_asse(y0, y1, z0, z1, raggi, z_alto=None, passo=0.03):
    """Contorno (y, z) antiorario di un'asse con gli angoli arrotondati (basso-sx, basso-dx, alto-dx, alto-sx);
    con z_alto il lato di sopra segue l'arco della tavola."""
    alto = (lambda y: _bordo_alto(y, z_alto)) if z_alto is not None else (lambda y: z1)
    rb, rd, rt, rs = raggi
    pts = []
    def lato(a, b):
        n = max(1, int((b - a).length / passo))
        pts.extend(a.lerp(b, i / n) for i in range(n))
    def angolo(c, r, a0):
        for i in range(4):
            a = math.radians(a0 + 22.5 * i)
            pts.append(Vector((c.x + r * math.cos(a), c.y + r * math.sin(a))))
    V = lambda y, z: Vector((y, z))
    lato(V(y0 + rb, z0), V(y1 - rd, z0)); angolo(V(y1 - rd, z0 + rd), rd, -90)
    lato(V(y1, z0 + rd), V(y1, alto(y1) - rt)); angolo(V(y1 - rt, alto(y1) - rt), rt, 0)
    n = max(2, int((y1 - y0) / passo))
    for i in range(n):
        y = (y1 - rt) + ((y0 + rs) - (y1 - rt)) * i / n
        pts.append(V(y, alto(y)))
    angolo(V(y0 + rs, alto(y0) - rs), rs, 90)
    lato(V(y0, alto(y0) - rs), V(y0, z0 + rb)); angolo(V(y0 + rb, z0 + rb), rb, 180)
    return _pulisci(pts)

def _consuma(pts, rng):
    """Usura del bordo: rientra di 0-2,5 mm, con due o tre scheggiature di 5-8 mm."""
    n = len(pts); d = [rng.uniform(0.0, 0.0025) for _ in range(n)]
    for _ in range(rng.randint(2, 3)):
        c = rng.randrange(n); prof = rng.uniform(0.005, 0.008)
        for k, f in ((-2, 0.3), (-1, 0.75), (0, 1.0), (1, 0.7), (2, 0.25)):
            d[(c + k) % n] += prof * f
    out = []
    for i in range(n):
        a, b = pts[i - 1], pts[(i + 1) % n]
        t = (b - a).normalized(); out.append(pts[i] - Vector((t.y, -t.x)) * d[i])
    return out

def _asse_tonda(bm, pts, t, r, mi, uvf, S=3):
    """Asse con i bordi arrotondati: contorno (y, z) estruso lungo x da -t/2 a t/2 (quarti di cerchio in S passi)."""
    prof = [(r * (1 - math.cos(math.pi / 2 * k / S)), -(t / 2 - r) - r * math.sin(math.pi / 2 * k / S))
            for k in range(S, -1, -1)]
    prof += [(r * (1 - math.cos(math.pi / 2 * k / S)), (t / 2 - r) + r * math.sin(math.pi / 2 * k / S))
             for k in range(S + 1)]
    anelli = [[bm.verts.new((x, p.x, p.y)) for p in (_sposta(pts, d) if d > 1e-6 else pts)] for (d, x) in prof]
    uv = bm.loops.layers.uv.verify(); fs = []
    for A, B in zip(anelli, anelli[1:]):
        for i in range(len(A)):
            j = (i + 1) % len(A)
            f = bm.faces.new((A[i], A[j], B[j], B[i])); f.smooth = True; fs.append(f)
    fs += [bm.faces.new(anelli[0][::-1]), bm.faces.new(anelli[-1])]
    for f in fs:
        f.material_index = mi
        if uvf:
            for l in f.loops:
                l[uv].uv = uvf(l.vert.co)
    return fs

def _anello(bm, c, a, b, R1, R2, r, mi, nu=14, nv=6):
    """Anello o maglia ovale di ferro: centro c, semiassi R1 lungo a e R2 lungo b (versori), filo di raggio r."""
    no = a.cross(b); giri = []
    for i in range(nu):
        t = 2 * math.pi * i / nu
        p = c + a * (R1 * math.cos(t)) + b * (R2 * math.sin(t))
        q = (a * (math.cos(t) / R1) + b * (math.sin(t) / R2)).normalized()
        giri.append([bm.verts.new(p + q * (r * math.cos(2 * math.pi * k / nv)) + no * (r * math.sin(2 * math.pi * k / nv)))
                     for k in range(nv)])
    fs = []
    for i in range(nu):
        A, B = giri[i], giri[(i + 1) % nu]
        for k in range(nv):
            f = bm.faces.new((A[k], A[(k + 1) % nv], B[(k + 1) % nv], B[k])); f.material_index = mi; f.smooth = True
            fs.append(f)
    return fs

def _nastro(bm, pts, larg, spess, mi, M):
    """Ferro piatto lungo la polilinea (y, z): larghezza 'larg' in x, spessore 'spess' nel piano."""
    n = len(pts); sez = []
    for i, p in enumerate(pts):
        t = (pts[min(n - 1, i + 1)] - pts[max(0, i - 1)]).normalized(); o = Vector((-t.y, t.x)) * (spess / 2)
        sez.append([bm.verts.new(_tr((x, q.x, q.y), M)) for (x, q) in
                    ((-larg / 2, p + o), (larg / 2, p + o), (larg / 2, p - o), (-larg / 2, p - o))])
    fs = []
    for A, B in zip(sez, sez[1:]):
        for k in range(4):
            fs.append(bm.faces.new((A[k], A[(k + 1) % 4], B[(k + 1) % 4], B[k])))
    fs += [bm.faces.new(sez[0][::-1]), bm.faces.new(sez[-1])]
    for f in fs:
        f.material_index = mi
    return fs

def _spirale(c, r0, r1, a0, giri, verso=1, n=48):
    """Ricciolo: spirale da raggio r0 (angolo a0, gradi) a r1 in 'giri' giri."""
    return [Vector((c[0] + (r0 + (r1 - r0) * s) * math.cos(math.radians(a0) + verso * 2 * math.pi * giri * s),
                    c[1] + (r0 + (r1 - r0) * s) * math.sin(math.radians(a0) + verso * 2 * math.pi * giri * s)))
            for s in (i / n for i in range(n + 1))]

def _in_ordine(elementi):
    """Senza doppioni, nell'ordine in cui arrivano. Un insieme {...} di vertici o lati segue gli indirizzi di memoria, che
    cambiano a ogni avvio: bisect_plane e remove_doubles numeravano i vertici dell'insegna ogni volta in modo diverso."""
    return list(dict.fromkeys(elementi))

def _ordine_fisso(bm):
    """Copia del suolo coi punti e le facce in ordine di posizione: subdivide_edges e triangulate a volte (una generazione
    su venti) numeravano i punti nuovi del fondo degli orti in modo diverso, a parita' di forma."""
    posto = lambda v: (round(v.co.x, 5), round(v.co.y, 5), round(v.co.z, 5)); nuovo = nuovo_bm()
    punti = {v: nuovo.verts.new(v.co) for v in sorted(bm.verts, key=posto)}; numero = {v: i for i, v in enumerate(punti)}; facce = []
    for f in bm.faces:
        n = [numero[v] for v in f.verts]; k = n.index(min(n)); facce.append((n[k:] + n[:k], f.material_index, f.smooth))
    lista = list(punti.values())
    for n, m, liscia in sorted(facce):
        try:
            g = nuovo.faces.new([lista[i] for i in n]); g.material_index = m; g.smooth = liscia
        except ValueError:   # faccia doppia (stessi punti): ne basta una
            pass
    bm.free(); return nuovo

def _font_insegna():
    for p in INSEGNA_FONT:
        if os.path.isfile(p):
            try:
                return bpy.data.fonts.load(p, check_existing=True)
            except Exception:
                pass
    return None

def _curva_2d(nome, testo=None, contorni=None, font=None):
    """Riempimento di una scritta o di contorni chiusi (i contorni interni fanno da buco) -> lista di poligoni (u, v)."""
    if testo is not None:
        cu = bpy.data.curves.new(nome, 'FONT'); cu.body = testo; cu.size = 1.0
        if font:
            cu.font = font
        cu.align_x = 'CENTER'; cu.align_y = 'BOTTOM_BASELINE'
    else:
        cu = bpy.data.curves.new(nome, 'CURVE'); cu.dimensions = '2D'
        for c in contorni:
            sp = cu.splines.new('POLY'); sp.points.add(len(c) - 1)
            for p, (u, v) in zip(sp.points, c):
                p.co = (u, v, 0.0, 1.0)
            sp.use_cyclic_u = True
    cu.fill_mode = 'BOTH'
    ob = bpy.data.objects.new(nome, cu); bpy.context.scene.collection.objects.link(ob)
    me = bpy.data.meshes.new_from_object(ob.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    poli = [[tuple(me.vertices[i].co[:2]) for i in p.vertices] for p in me.polygons]
    bpy.data.objects.remove(ob); bpy.data.curves.remove(cu); bpy.data.meshes.remove(me)
    return poli

def _scala_poli(poli, larg, alto, u0=None):
    """Fattore di scala perche' i poligoni stiano in larg x alto, e centro orizzontale."""
    us = [u for p in poli for u, v in p]; vs = [v for p in poli for u, v in p]
    s = min(larg / (max(us) - min(us)), alto / (max(vs) - min(0.0, min(vs))))
    return s, (max(us) + min(us)) / 2

def insegna_cinghiale(det, M, x, y_muro, z, coll):
    """Insegna a bandiera della locanda (M = matrice del lotto). Oggetto fermo "Insegna_Braccio": braccio di ferro
    battuto murato a (x, y_muro) alla quota z, con tirante e riccioli. Oggetto "Insegna_Cinghiale": due catene di anelli e
    una tavola di tre assi (4 cm, bordi arrotondati e consumati, lato alto ad arco) con bandelle di ferro, il
    cinghiale e la scritta pirografati su entrambe le facce."""
    rng = random.Random(SEED + 7)   # usura propria: non sposta le sequenze RNG e RNG_D del borgo
    y0b, y1b = INS_BRACCIO
    Ms = M @ T(x, y_muro + y0b, z) @ RZ(math.pi)   # origine sull'asse del braccio, a meta' fra le catene
    # --- braccio (fermo, oggetto a parte "Insegna_Braccio" con il ferro dell'insegna): piastra al muro, barra quadra,
    #     tirante dall'alto, due riccioli, ricciolo in punta
    bb = nuovo_bm()
    box(bb, (-0.03, y0b, -0.10), (0.03, y0b + 0.012, 0.50), 0, Ms)
    for zb in (-0.05, 0.2, 0.45):
        sfera(bb, (0.0, y0b + 0.014, zb), 0.011, 0, Ms, sc=(1.0, 0.45, 1.0), sub=1)
    box(bb, (-0.016, y0b, -0.016), (0.016, y1b, 0.016), 0, Ms)
    _nastro(bb, [Vector((y0b + 0.014, 0.45)), Vector((0.2, 0.016))], 0.026, 0.012, 0, Ms)
    box(bb, (-0.02, 0.17, -0.02), (0.02, 0.23, 0.02), 0, Ms)                       # fascetta del tirante
    _nastro(bb, _spirale((-0.628, 0.188), 0.16, 0.022, -90, 1.55, 1), 0.02, 0.01, 0, Ms)
    _nastro(bb, _spirale((-0.15, 0.085), 0.062, 0.014, -90, 1.4, -1), 0.02, 0.01, 0, Ms)
    _nastro(bb, _spirale((y1b, 0.05), 0.05, 0.012, -90, 1.3, 1), 0.032, 0.01, 0, Ms)

    ob_b = oggetto("Insegna_Braccio", bb, ['insegna_ferro'], coll)
    uv_finale(ob_b)
    # --- parte appesa (oggetto a parte, coordinate locali)
    MI = ['insegna_legno', 'insegna_ferro', 'insegna_bruciato']
    LG, FE, BR = range(3)
    bm = nuovo_bm(); chiusi = []
    X, Y, Z = Vector((1, 0, 0)), Vector((0, 1, 0)), Vector((0, 0, 1))
    # catene: un anello tondo attorno al braccio, poi sei maglie ovali a piani alterni, l'ultima nell'occhiello
    rf, Lm, Wm = 0.0042, 0.062, 0.036
    for yc in (-INS_CATENE, INS_CATENE):
        zc = 0.016 - 0.0215                        # l'anello poggia sulla barra (raggio interno 21,5 mm)
        chiusi += _anello(bm, Vector((0, yc, zc)), Z, X, 0.026, 0.026, 0.0045, FE, nu=16)
        zfondo = zc - 0.026
        for i in range(6):
            zm = zfondo - Lm / 2 + 2 * rf - i * (Lm - 4 * rf)
            chiusi += _anello(bm, Vector((0, yc, zm)), Z, (Y if i % 2 == 0 else X), Lm / 2 - rf, Wm / 2 - rf, rf, FE)
        zfondo = zm - (Lm / 2 - rf)
        ze = zfondo + rf + 0.005 - 0.018            # occhiello piatto, nel piano della tavola
        chiusi += _anello(bm, Vector((0, yc, ze)), Z, Y, 0.018, 0.018, 0.005, FE, nu=12)
        z_occhio = ze - 0.023
    z_alto = z_occhio - 0.004 - INS_FRECCIA * (1.0 - (INS_CATENE / INS_MEZZA) ** 2)   # bordo alto ai lati
    z_basso = z_alto - 3 * INS_ASSE_H - 2 * INS_FESSURA
    # tre assi: ognuna con una tavola intera della texture (venatura lungo l'asse), un po' sfalsate e consumate
    fessure = []; assi = []
    for k in range(3):
        za = z_basso + k * (INS_ASSE_H + INS_FESSURA); zb = za + INS_ASSE_H
        dy = rng.uniform(-0.004, 0.004)
        raggi = (0.035 if k == 0 else 0.006, 0.035 if k == 0 else 0.006, 0.028 if k == 2 else 0.006,
                 0.028 if k == 2 else 0.006)
        pts = _contorno_asse(-INS_MEZZA + dy, INS_MEZZA + dy, za, zb, raggi, z_alto if k == 2 else None)
        pts = _consuma(pts, rng)
        chiusi += _asse_tonda(bm, pts, INS_T, INS_R, LG, None)
        assi.append((za, INS_LEGNO_U[k], rng.uniform(0.0, INS_VENA)))
        if k < 2:
            fessure.append((zb, zb + INS_FESSURA))
    # assi divise in fasce (la geometria e' quella di sempre); UV in metri: u in altezza, v lungo l'asse
    hb = INS_ASSE_H / INS_FASCE
    for k, (za, _, _) in enumerate(assi):
        for i in range(1, INS_FASCE + (1 if k == 2 else 0)):
            lg = [f for f in bm.faces if f.material_index == LG]
            geom = _in_ordine(v for f in lg for v in f.verts) + _in_ordine(e for f in lg for e in f.edges) + lg
            bmesh.ops.bisect_plane(bm, geom=geom, plane_co=(0, 0, za + i * hb), plane_no=(0, 0, 1))
    uvl = bm.loops.layers.uv.verify()
    for f in bm.faces:
        if f.material_index != LG:
            continue
        zc = f.calc_center_median().z
        za, u0, off = next((a for a in reversed(assi) if zc >= a[0] - 0.002), assi[0])
        for l in f.loops:
            l[uvl].uv = (u0 + l.vert.co.z - za, l.vert.co.y + off)
    # bandelle di ferro alle estremita' (girano sotto la tavola e sopra, fino all'occhiello), con i chiodi
    h, s = INS_T / 2, 0.003
    for yc in (-INS_CATENE, INS_CATENE):
        zt = _bordo_alto(yc, z_alto)
        for sx in (-1, 1):
            chiusi += box(bm, (sx * h, yc - 0.0175, z_basso - s), (sx * (h + s), yc + 0.0175, zt + s), FE)
            for zc in (z_basso + 0.12, z_basso + 0.36, z_basso + 0.6):
                sfera(bm, (sx * (h + s + 0.0015), yc, zc), 0.0075, FE, sc=(0.4, 1.0, 1.0), sub=1)
        chiusi += box(bm, (-h - s, yc - 0.0175, z_basso - s), (h + s, yc + 0.0175, z_basso), FE)
        chiusi += box(bm, (-h - s, yc - 0.0175, zt), (h + s, yc + 0.0175, zt + s), FE)
        chiusi += box(bm, (-0.005, yc - 0.007, zt), (0.005, yc + 0.007, z_occhio + 0.006), FE)   # gambo dell'occhiello
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])   # solo parti chiuse fin qui (assi, catene, bandelle)

    # --- pirografia (a 1 mm dalla faccia): cornice, scritta ad arco, cinghiale, scritta, due losanghe
    font = _font_insegna()
    zc_alto = _bordo_alto(0.0, z_alto)
    R_arco = INS_MEZZA ** 2 / (2 * INS_FRECCIA) - 0.12            # scritta in alto parallela all'arco
    disegni = []   # (poligoni, funzione (u, v) -> (y, z), specchiare sul retro: le scritte si leggono dai due lati)
    s1 = None
    if INSEGNA_SCRITTA[0]:
        p = _curva_2d("_scritta1", testo=INSEGNA_SCRITTA[0], font=font)
        s1, c1 = _scala_poli(p, 0.80, 0.072)
        zb1 = zc_alto - 0.062 - 0.072
        f1 = lambda u, v, s=s1, c=c1, zb=zb1: (
            (R_arco + v * s) * math.sin((u - c) * s / R_arco), zb - R_arco + (R_arco + v * s) * math.cos((u - c) * s / R_arco))
        disegni.append((p, f1, True))
    if INSEGNA_SCRITTA[1]:
        p = _curva_2d("_scritta2", testo=INSEGNA_SCRITTA[1], font=font)
        s2, c2 = _scala_poli(p, 0.78, 0.088)
        zb2 = z_basso + 0.062
        f2 = lambda u, v, s=s2, c=c2, zb=zb2: ((u - c) * s, zb + v * s)
        disegni.append((p, f2, True))
        lw = max((u - c2) * s2 for q in p for u, v in q)
        for sy in (-1, 1):   # losanghe ai lati della scritta
            cy, cz = sy * (lw + 0.045), zb2 + 0.044
            disegni.append(([[(cy, cz - 0.02), (cy + 0.012, cz), (cy, cz + 0.02), (cy - 0.012, cz)]], lambda u, v: (u, v),
                            True))
    sb = _curva_2d("_cinghiale", contorni=[SAGOMA_CINGHIALE] + BUCHI_CINGHIALE)
    zt_c = (zb1 - 0.04) if s1 else zc_alto - 0.08
    zb_c = z_basso + 0.062 + 0.088 + 0.065
    sc, cc = _scala_poli(sb, 0.62, zt_c - zb_c)
    fc = lambda u, v, s=sc, c=cc, zb=zb_c: ((u - c) * s, zb + v * s)
    disegni.append((sb, fc, False))
    # cornice bruciata a 3 cm dal bordo (fra le bandelle e l'estremita' della tavola sui lati)
    bordo = _contorno_asse(-INS_MEZZA, INS_MEZZA, z_basso, 0.0, (0.035, 0.035, 0.028, 0.028), z_alto, passo=0.02)
    def striscia(d0, d1):
        a, b = _sposta(bordo, d0), _sposta(bordo, d1); n = len(a)
        return [[tuple(a[i]), tuple(a[(i + 1) % n]), tuple(b[(i + 1) % n]), tuple(b[i])] for i in range(n)]
    disegni.append((striscia(0.027, 0.033), lambda u, v: (u, v), True))
    uv = bm.loops.layers.uv.verify()
    for sx in (-1, 1):
        for (poli, f, testo) in disegni:
            for pol in poli:
                vs = []
                for (u, v) in pol:
                    yy, zz = f(u, v)
                    vs.append(bm.verts.new((sx * (h + 0.001), (yy if sx > 0 or not testo else -yy), zz)))
                try:
                    fa = bm.faces.new(vs)
                except ValueError:
                    continue
                fa.material_index = BR; fa.normal_update()
                if fa.normal.x * sx < 0:
                    fa.normal_flip()
    dec = [f for f in bm.faces if f.material_index == BR]
    bmesh.ops.remove_doubles(bm, verts=_in_ordine(v for f in dec for v in f.verts), dist=1e-5)
    # la pirografia non attraversa le fessure fra le assi
    for (za, zb) in fessure:
        for zz in (za, zb):
            dec = [f for f in bm.faces if f.material_index == BR]
            geom = _in_ordine(v for f in dec for v in f.verts) + _in_ordine(e for f in dec for e in f.edges) + dec
            bmesh.ops.bisect_plane(bm, geom=geom, plane_co=(0, 0, zz), plane_no=(0, 0, 1))
        via = [f for f in bm.faces if f.material_index == BR and za < f.calc_center_median().z < zb]
        bmesh.ops.delete(bm, geom=via, context='FACES')
    # UV a scatola per ferro e pirografia (le assi le hanno gia')
    bm.normal_update()
    for f in bm.faces:
        if f.material_index == LG:
            continue
        ax = max(range(3), key=lambda i: abs(f.normal[i]))
        for l in f.loops:
            co = l.vert.co
            l[uv].uv = (co.y, co.z) if ax == 0 else ((co.x, co.z) if ax == 1 else (co.x, co.y))
    ob = oggetto("Insegna_Cinghiale", bm, MI, coll, ricalcola=False)
    ob.matrix_world = Ms
    return ob

VITE = dict(foglia=(0.105, 0.17), tralci=0.27, lungo=(0.7, 1.45), nodo=0.085, grappoli=11)   # lato della foglia (m), passo e lunghezza dei tralci, passo delle foglie

def vite_pergola(M, yb, coll):
    """Vite sul pergolato della Locanda: due ceppi ai pali d'angolo, cordoni lungo le travi, tralci con foglie a cinque
    lobi (geometria vera, piegata sulla nervatura) e grappoli ancora verdi. Texture: strumenti\\crea_vite.py. Generatore proprio."""
    g = random.Random('vite della pergola'); bm = nuovo_bm(); uv = bm.loops.layers.uv.verify(); conta = [0, 0]
    def faccia(vs, q, mi):
        f = bm.faces.new(vs); f.material_index = mi; f.smooth = True
        for l, c in zip(f.loops, q): l[uv].uv = c
    def ramo(P, r0, r1, lati):
        u = None; prima = None; v = g.random()
        for k, p in enumerate(P):
            a = (P[min(k + 1, len(P) - 1)] - P[max(k - 1, 0)]).normalized(); u = a.orthogonal() if u is None else u - a * u.dot(a); u.normalize(); w = a.cross(u)
            r_ = (r0 + (r1 - r0) * k / (len(P) - 1)) * (1 + (0.16 * math.sin(k * 2.3 + r0 * 900) if r0 > 0.02 else 0))
            giro = [bm.verts.new(M @ (p + (u * math.cos(b) + w * math.sin(b)) * r_)) for b in (2 * math.pi * i / lati for i in range(lati))]
            if k: v += (p - P[k - 1]).length
            if prima:
                for i in range(lati):
                    j = (i + 1) % lati; faccia((prima[0][i], prima[0][j], giro[j], giro[i]), [(i / lati * 0.3, prima[1]), ((i + 1) / lati * 0.3, prima[1]), ((i + 1) / lati * 0.3, v), (i / lati * 0.3, v)], 0)
            prima = (giro, v)
    # contorno della foglia: x di traverso, y dal picciolo (0) alla punta (1)
    D_ = [(.14, -.13), (.31, -.17), (.46, -.02), (.57, .17), (.45, .25), (.36, .35), (.47, .47), (.48, .67), (.3, .7), (.17, .79)]
    F = [(0, 0)] + D_ + [(0, 1)] + [(-x, y) for x, y in reversed(D_)]
    def foglia(p, verso, su, lato):
        n = su.normalized(); t = (verso - n * verso.dot(n)).normalized(); b = t.cross(n); k = g.randrange(3); piega = g.uniform(.12, .5); arco = g.uniform(.05, .35); c = (k % 2 * .5 + .25, .5 - k // 2 * .5 + .2)
        vs = [bm.verts.new(M @ (p + (b * x + t * y - n * (abs(x) * piega + y * y * arco)) * lato)) for x, y in F]; q = [(c[0] + x * .4, c[1] + y * .27) for x, y in F]
        for i in range(1, len(F) - 1): faccia((vs[0], vs[i], vs[i + 1]), (q[0], q[i], q[i + 1]), 1)
        conta[0] += 1
    def grappolo(p):
        for i in range(17):
            z = i / 17; a = i * 2.4; r_ = .034 * (1 - z) ** .7 + .004; c = p + Vector((r_ * math.cos(a), r_ * math.sin(a), -.03 - .13 * z)); h = bmesh.ops.create_icosphere(bm, subdivisions=1, radius=g.uniform(.0105, .0135), matrix=M @ Matrix.Translation(c))
            for f in {f for v in h['verts'] for f in v.link_faces}:
                f.material_index = 1; f.smooth = True
                for l in f.loops: l[uv].uv = (.75 + (l.vert.co.x - (M @ c).x) * 9, .25 + (l.vert.co.z - (M @ c).z) * 9)
        conta[1] += 1
    Z = 2.93; cordoni = []
    for x0, s in ((0.5, 1), (10.4, -1)):   # ceppi: salgono attorno al palo, poi un cordone per fila verso il mezzo
        T_ = [Vector((x0 + s * (.13 + .05 * math.sin(k * .8 + x0)), .56 + .06 * math.sin(k * .55 + 1), -.05 + k * .19)) for k in range(16)]
        ramo(T_, .052, .031, 8); ramo([p + Vector((.05 * math.cos(k * .9), .05 * math.sin(k * .9), 0)) for k, p in enumerate(T_)], .021, .014, 5)
        for y in (0.9, yb - 0.9):
            P = [T_[-1].copy()]; n = 26; y1 = P[0].y
            for k in range(1, n):
                t = min(1, k / (3 if y < 1 else 8)); P.append(Vector((T_[-1].x + s * k * .19, y1 + (y - y1) * t * t * (3 - 2 * t) + .09 * math.sin(k * .7 + y), Z + .02 * math.sin(k * 1.1) + .012)))
            ramo(P, .027, .009, 6); cordoni.append(P)
    for P in cordoni:
        d = 0.0
        for a, b in zip(P, P[1:]):
            d += (b - a).length
            while d > VITE['tralci']:
                d -= VITE['tralci'] * g.uniform(.75, 1.25); s = 1 if g.random() < .5 else -1; p = b.copy(); an = g.uniform(-.85, .85); v = Vector((math.sin(an), s * math.cos(an), .12)); T_ = [p.copy()]
                for k in range(int(g.uniform(*VITE['lungo']) / VITE['nodo'])):
                    v = (v + Vector((g.gauss(0, .13), g.gauss(0, .13), g.gauss(0, .06) - (.0 if p.z < Z + .05 else .05)))).normalized(); q = p + v * VITE['nodo']
                    if q.y > yb - .2: v.y = -abs(v.y); q = p + v * VITE['nodo']
                    if q.y < .12 or not .1 < q.x < 10.8: v.z -= .3; v.x *= .8; v.y *= .75   # oltre le travi il tralcio pende
                    elif q.z < Z - .02: q.z = Z - .02; v.z = abs(v.z)
                    if q.z > Z + .16: q.z = Z + .16
                    if q.z < 2.35: break
                    p = q; T_.append(p.copy()); lato = Vector((-v.y, v.x, 0)) * (1 if k % 2 else -1)
                    for e in range(2 if g.random() < .72 else 1):
                        o = lato * (1 if e == 0 else -1) * g.uniform(.03, .085) + Vector((0, 0, g.uniform(-.04, .05))); foglia(p + o, o.normalized() + v * g.uniform(-.2, .7) + Vector((0, 0, g.uniform(-.5, 0))), Vector((g.gauss(0, .38), g.gauss(0, .38) - .12, 1)), g.uniform(*VITE['foglia']) * (1 - .4 * (k / 17) ** 2))
                if len(T_) > 2: ramo(T_, .007, .003, 3)
    for i in range(VITE['grappoli']):
        P = cordoni[i % 4]; p = P[4 + (i * 7) % (len(P) - 6)]; grappolo(Vector((p.x + g.uniform(-.1, .1), p.y + g.uniform(-.12, .12), 2.79)))
    ob = oggetto("Locanda_vite", bm, ['legno_corteccia', 'vite'], coll, ricalcola=False)   # UV gia' messe
    print("Vite della pergola:", conta[0], "foglie,", conta[1], "grappoli, triangoli", sum(len(f.vertices) - 2 for f in ob.data.polygons)); return ob

def locanda(coll, pav):
    M, W, D = lotto(LOTTO_LOCANDA, 'S')
    det = nuovo_bm()
    yb = 3.4; Wb = 10.6
    edificio("Locanda_del_Cinghiale", Wb, 9.0, 3, 'graticcio', 'lato', M @ T(0.3, yb, 0), coll,
             bottega=True, lati=(True, True))
    # terrazza con pergolato, tavoli e insegna
    vite_pergola(M, yb, coll)
    pav.pavimenta(M, 0.0, 0.0, Wb + 0.6, yb, 'ruolo')
    for x in (0.5, 3.8, 7.1, 10.4):
        _bx(det, M, (x - 0.08, 0.3, 0), (x + 0.08, 0.46, 2.7), 'legno_travi')
    _bx(det, M, (0.3, 0.3, 2.62), (10.6, 0.46, 2.78), 'legno_travi')
    x = 0.45
    while x < 10.6:
        _bx(det, M, (x, 0.2, 2.78), (x + 0.1, yb + 0.1, 2.88), 'legno_travi'); x += 0.75
    x = 0.6
    while x < 10.4:   # vite sul pergolato: la fa vite_pergola(), qui solo le estrazioni di prima
        for y in (0.9, yb - 0.9):
            istanza('shrub_02', M @ T(x + rr(-0.3, 0.3), y + rr(-0.3, 0.3), 2.82) @ Matrix.Diagonal((1, 1, 0.5, 1)),
                    rr(0.8, 1.0))
        x += rr(0.8, 1.1)
    for x in (0.5, 10.4):
        istanza('shrub_02', M @ T(x, 0.6, 0), rr(0.4, 0.5))
    for (x, y) in ((2.1, 1.5), (5.4, 1.6), (8.7, 1.5)):
        tavolo(det, M @ T(x, y, 0))
    botte(det, 10.0, 2.6, I['legno_grezzo'], I['ferro'], M); botte(det, 10.0, 2.0, I['legno_grezzo'], I['ferro'], M)
    insegna_cinghiale(det, M, 0.75, yb - 0.32, 4.9, coll)   # muro del primo piano (graticcio: sporge 32 cm)
    # passo carraio verso il cortile, cortile con abbeveratoio e carro
    xp0, xp1 = Wb + 0.6, W - 0.2
    for x in (xp0 + 0.1, xp1 - 0.25):
        _bx(det, M, (x, yb - 0.15, 0), (x + 0.25, yb + 0.15, 3.4), 'legno_travi')
    _bx(det, M, (xp0, yb - 0.25, 3.4), (xp1, yb + 0.25, 3.65), 'legno_travi')
    prism(det, [(yb - 0.6, 3.6), (yb, 4.2), (yb + 0.6, 3.6), (yb + 0.6, 3.75), (yb, 4.35), (yb - 0.6, 3.75)],
          xp0 - 0.2, xp1 + 0.2, I['coppi'], 'x', M)
    pav.pavimenta(M, xp0, 0.0, W, D - 5.2, 'ruolo'); pav.pavimenta(M, 0.0, yb + 9.0, W, D - 5.2, 'ruolo')
    _bx(det, M, (1.0, 13.4, 0), (3.6, 14.2, 0.7), 'pietra_muro')
    _bx(det, M, (1.12, 13.52, 0.45), (3.48, 14.08, 0.6), 'acqua')
    carretto(det, M @ T(7.5, 14.0, 0) @ RZ(math.radians(-20)))
    for i in range(5):   # balle di fieno
        _bx(det, M, (4.5 + i * 0.95, 15.3, 0), (5.35 + i * 0.95, 15.8, 0.45), 'fieno')
    _bx(det, M, (5.0, 15.35, 0.45), (6.7, 15.75, 0.9), 'fieno')
    # stalle: muro di fondo e fianchi in pietra, poste aperte verso il cortile, tetto a una falda
    ys, Ds, hs = D - 5.2, 5.0, 3.0
    _bx(det, M, (0.2, ys + Ds - 0.5, 0), (W - 0.2, ys + Ds, hs + 0.8), 'pietra_muro')
    for x in (0.2, W - 0.7):
        prism(det, [(ys, 0), (ys + Ds, 0), (ys + Ds, hs + 0.8), (ys, hs)], x, x + 0.5, I['pietra_muro'], 'x', M)
    prism(det, [(ys - 0.5, hs - 0.1), (ys + Ds + 0.3, hs + 0.9), (ys + Ds + 0.3, hs + 1.02), (ys - 0.5, hs + 0.02)],
          0.0, W, I['coppi_vecchi'], 'x', M)
    nst = 5; passo = (W - 1.4) / nst
    for i in range(nst + 1):
        x = 0.7 + i * passo
        _bx(det, M, (x - 0.1, ys, 0), (x + 0.1, ys + 0.2, hs), 'legno_travi')
        if 0 < i < nst:
            _bx(det, M, (x - 0.04, ys + 0.2, 0), (x + 0.04, ys + Ds - 0.5, 1.6), 'assi')
    _bx(det, M, (0.2, ys - 0.1, hs - 0.25), (W - 0.2, ys + 0.2, hs), 'legno_travi')
    for i in range(nst):
        x0 = 0.7 + i * passo + 0.15
        _bx(det, M, (x0, ys + 0.02, 0), (x0 + passo * 0.42, ys + 0.08, 1.25), 'assi')   # mezze porte
        _bx(det, M, (x0, ys + Ds - 1.6, 0), (x0 + passo - 0.4, ys + Ds - 0.5, 0.35), 'fieno')
        _bx(det, M, (x0 + 0.2, ys + 0.3, 0.0), (x0 + passo - 0.6, ys + Ds - 0.6, 0.06), 'fieno')
    ob = oggetto("Locanda_dettagli", det, MB, coll); uv_finale(ob); smussa(ob, 0.008)

def casa_mercante(coll, pav):
    M, W, D = lotto(LOTTO_MERCANTE, 'S')
    det = nuovo_bm()
    Wb, Db, yb, xb = 9.0, 8.4, 1.4, 0.5
    edificio("Casa_del_Mercante", Wb, Db, 4, 'intonaco', 'fronte', M @ T(xb, yb, 0), coll, bottega=True, lati=(True, True))
    pav.pavimenta(M, 0.0, -3.0, W, yb, 'ruolo')   # fino alla Via Maestra
    Mb = M @ T(xb, yb, 0); xc = Wb / 2; zt = H0 + 3 * HF
    for k in (1, 2, 3):   # porte di carico sovrapposte, con le ante aperte
        z0 = H0 + (k - 1) * HF
        _bx(det, Mb, (xc - 0.7, -0.03, z0 + 0.15), (xc + 0.7, 0.0, z0 + 2.35), 'interno_buio')
        _bx(det, Mb, (xc - 0.85, -0.12, z0 + 0.05), (xc + 0.85, 0.0, z0 + 0.15), 'legno_travi')
        for sx in (-1, 1):
            xa = xc + sx * 0.7
            x0, x1 = sorted((xa, xa + sx * 0.06))
            _bx(det, Mb, (x0, -0.72, z0 + 0.15), (x1, -0.02, z0 + 2.3), 'assi')
    # argano: trave sporgente sotto il colmo, carrucola, fune e cassa legata appesa
    za = zt + 1.65
    _bx(det, Mb, (xc - 0.12, -1.7, za), (xc + 0.12, 0.6, za + 0.22), 'legno_travi')
    prism(det, [(-1.0, za + 0.22), (-0.2, za + 0.2), (-0.2, za + 0.32)], xc - 0.06, xc + 0.06, I['legno_travi'], 'x', Mb)
    for sx in (-1, 1):
        _bx(det, Mb, (xc + sx * 0.25 - 0.2, -1.8, za + 0.42), (xc + sx * 0.25 + 0.2, 0.1, za + 0.5), 'coppi')
    lathe(det, [(0.2, -0.03), (0.2, 0.03)], 16, I['legno_grezzo'], Mb @ T(xc, -1.5, za - 0.12) @ RY(math.pi / 2))
    cassa_appesa(det, Mb, xc + 0.2, -1.5, ARGANO_CASSA, za - 0.12)
    # merci: casse, sacchi e botti davanti e di lato
    for i in range(4):
        cassa(det, M @ T(0.4 + i * 0.8, -0.1, 0) @ RZ(rr(-0.08, 0.08)))
        if i % 2 == 0:
            cassa(det, M @ T(0.5 + i * 0.8, 0.0, 0.5) @ RZ(rr(-0.1, 0.1)), 0.6, 0.45, 0.45)
    for i in range(5):
        sacco(det, 4.2 + i * 0.55 + rr(-0.1, 0.1), 0.35 + rr(-0.1, 0.1), I['juta'], M, rr(0, 3), largo=0.8)   # legati: ci poggia la seconda fila
    for i in range(3):
        sacco(det, 4.5 + i * 0.6, 0.55, I['juta'], M @ T(0, 0, 0.45), rr(0, 3), largo=0.8)
    xl = xb + Wb + 0.3
    pav.pavimenta(M, xl, yb, W, D, 'ruolo')
    for i in range(3):
        botte(det, xl + 0.5 + i * 0.65, yb + 0.6, I['legno_grezzo'], I['ferro'], M)
        botte(det, xl + 0.5 + i * 0.65, yb + 1.25, I['legno_grezzo'], I['ferro'], M, sdraiata=(i == 1))
    for i in range(3):
        for j in range(2):
            cassa(det, M @ T(xl + 0.2 + i * 0.8, yb + 2.4, j * 0.5))
    carretto(det, M @ T(xl + 1.6, yb + 5.0, 0) @ RZ(math.radians(95)))
    ob = oggetto("Casa_del_Mercante_dettagli", det, MB, coll); uv_finale(ob); smussa(ob, 0.008)

def incudine(det, M):
    lathe(det, [(0.32, 0.0), (0.3, 0.55), (0.28, 0.6)], 14, I['legno_grezzo'], M)
    _bx(det, M, (-0.22, -0.12, 0.6), (0.22, 0.12, 0.7), 'ferro')
    _bx(det, M, (-0.12, -0.08, 0.7), (0.12, 0.08, 0.82), 'ferro')
    _bx(det, M, (-0.3, -0.11, 0.82), (0.25, 0.11, 0.95), 'ferro')
    lathe(det, [(0.1, 0.0), (0.01, 0.32)], 10, I['ferro'], M @ T(0.25, 0, 0.88) @ RY(math.pi / 2), liscio=False)

def fabbro(coll, pav):
    M, W, D = lotto(LOTTO_FABBRO, 'O')
    det = nuovo_bm()
    yb = 4.2
    edificio("Fabbro", W - 0.4, D - yb - 0.2, 2, 'pietra', 'lato', M @ T(0.2, yb, 0), coll, lati=(True, True))
    pav.pavimenta(M, 0.0, 0.0, W, yb, 'piazzale')
    # tettoia grande sul cortile
    for x in (0.3, W / 2, W - 0.45):
        _bx(det, M, (x, 0.3, 0), (x + 0.16, 0.46, 2.6), 'legno_travi')
    _bx(det, M, (0.2, 0.25, 2.5), (W - 0.2, 0.5, 2.68), 'legno_travi')
    prism(det, [(0.0, 2.62), (yb, 3.25), (yb, 3.37), (0.0, 2.74)], 0.0, W, I['coppi_vecchi'], 'x', M)
    # forgia: focolare in pietra con la brace, cappa e camino
    fx0, fx1, fy0, fy1 = 0.8, 2.4, yb - 1.1, yb
    _bx(det, M, (fx0, fy0, 0), (fx1, fy1, 0.85), 'pietra_muro')
    _bx(det, M, (fx0 + 0.25, fy0 + 0.2, 0.8), (fx1 - 0.25, fy1 - 0.2, 0.9), 'brace')
    luce_calda("Luce_forgia", M @ Vector(((fx0 + fx1) / 2, (fy0 + fy1) / 2, 1.25)), 300.0, coll)
    for _ in range(18):
        sfera(det, (rr(fx0 + 0.3, fx1 - 0.3), rr(fy0 + 0.25, fy1 - 0.25), 0.9), rr(0.03, 0.06), I['brace'], M, sub=1)
    prism(det, [(fx0 - 0.1, fy0 - 0.15), (fx1 + 0.1, fy0 - 0.15), (fx1 - 0.25, fy0 + 0.35), (fx0 + 0.25, fy0 + 0.35)],
          1.9, 2.45, I['mattoni'], 'z', M)
    _bx(det, M, (fx0 + 0.25, fy0 + 0.1, 2.45), (fx1 - 0.25, fy1, 7.4), 'mattoni')
    _bx(det, M, (fx0 + 0.15, fy0, 7.4), (fx1 - 0.15, fy1 + 0.1, 7.6), 'pietra_cornici')
    # mantice di cuoio accanto al focolare
    prism(det, [(fy0 + 0.1, 0.9), (fy1 - 0.1, 0.9), (fy1 - 0.1, 1.25), (fy0 + 0.1, 0.95)], fx1, fx1 + 0.5, I['cuoio'], 'x', M)
    _bx(det, M, (fx1, fy0 + 0.05, 0.85), (fx1 + 0.55, fy1 - 0.05, 0.9), 'legno_travi')
    _bx(det, M, (fx1 + 0.1, fy0 + 0.3, 0), (fx1 + 0.18, fy0 + 0.38, 0.88), 'legno_travi')
    incudine(det, M @ T(3.4, 2.0, 0) @ RZ(0.3))
    botte(det, 4.6, 2.6, I['legno_grezzo'], I['ferro'], M, h=0.7)
    _bx(det, M, (4.38, 2.38, 0.62), (4.82, 2.82, 0.64), 'acqua')
    for i in range(3):   # cerchioni da ruota appoggiati al muro
        Mr = M @ T(5.6 + i * 0.35, yb - 0.25, 0.62) @ RX(math.radians(80))
        lathe(det, [(0.6, -0.025), (0.6, 0.025), (0.56, 0.025), (0.56, -0.025)], 28, I['ferro'], Mr, chiuso=True)
    _bx(det, M, (W - 1.6, yb - 0.4, 0.9), (W - 0.4, yb - 0.05, 1.0), 'legno_travi')   # rastrelliera attrezzi
    for i in range(5):
        _bx(det, M, (W - 1.5 + i * 0.22, yb - 0.25, 0.4), (W - 1.47 + i * 0.22, yb - 0.2, 1.3), 'ferro')
    catasta(det, 0.4, 2.2, 0.6, 1.4, 0.7, M)
    ob = oggetto("Fabbro_dettagli", det, MB, coll); uv_finale(ob); smussa(ob, 0.008)

def falegname(coll, pav):
    M, W, D = lotto(LOTTO_FALEGNAME, 'E')
    det = nuovo_bm()
    yb = 4.0
    edificio("Falegname", W - 0.4, D - yb - 0.2, 2, 'graticcio', 'fronte', M @ T(0.2, yb, 0), coll, lati=(True, True))
    pav.pavimenta(M, 0.0, 0.0, W, yb, 'piazzale')
    # cavalletti con un tronco a meta' segato
    for (x, y) in ((1.2, 1.4), (3.0, 1.4)):
        for sx in (-1, 1):
            prism(det, [(y - 0.45 * sx - 0.05, 0), (y - 0.45 * sx + 0.05, 0), (y + 0.05, 0.8), (y - 0.05, 0.8)],
                  x - 0.35, x - 0.28, I['legno_travi'], 'x', M)
            prism(det, [(y - 0.45 * sx - 0.05, 0), (y - 0.45 * sx + 0.05, 0), (y + 0.05, 0.8), (y - 0.05, 0.8)],
                  x + 0.28, x + 0.35, I['legno_travi'], 'x', M)
        _bx(det, M, (x - 0.4, y - 0.06, 0.8), (x + 0.4, y + 0.06, 0.88), 'legno_travi')
    lathe(det, [(0.22, 0.0), (0.2, 3.4)], 14, I['legno_grezzo'], M @ T(0.4, 1.4, 1.1) @ RY(math.pi / 2))
    _bx(det, M, (2.0, 1.15, 1.1), (2.02, 1.65, 1.75), 'ferro')   # sega
    _bx(det, M, (1.98, 1.2, 1.7), (2.04, 1.6, 1.78), 'legno_travi')
    # banco da lavoro
    _bx(det, M, (4.4, yb - 1.0, 0.8), (6.8, yb - 0.3, 0.9), 'assi')
    for x in (4.5, 6.6):
        for y in (yb - 0.95, yb - 0.45):
            _bx(det, M, (x, y, 0), (x + 0.1, y + 0.1, 0.8), 'legno_travi')
    _bx(det, M, (4.9, yb - 0.85, 0.9), (5.6, yb - 0.55, 0.96), 'legno_grezzo')
    # cataste di tavole con i distanziali, tavole appoggiate al muro
    for p in range(2):
        x0 = 4.3 + p * 1.9
        for k in range(7):
            z = k * 0.07
            if k % 3 == 0:
                for yy in (0.4, 1.4, 2.4):
                    _bx(det, M, (x0, yy, z), (x0 + 1.6, yy + 0.06, z + 0.03), 'legno_travi')
                continue
            for t in range(5):
                _bx(det, M, (x0 + t * 0.32, 0.2, z), (x0 + t * 0.32 + 0.29, 2.6, z + 0.04), 'assi')
    for i in range(6):
        prism(det, [(yb - 0.05, 0.0), (yb - 0.02, 0.0), (yb - 0.02, 2.4), (yb - 0.35, 2.4)],
              0.3 + i * 0.32, 0.58 + i * 0.32, I['assi'], 'x', M)
    for (y, z) in ((2.45, 0.24), (2.95, 0.24), (2.7, 0.68)):   # tronchi da squadrare
        lathe(det, [(0.24, 0.0), (0.22, 3.0)], 12, I['legno_grezzo'], M @ T(0.5, y, z) @ RY(math.pi / 2))
    ob = oggetto("Falegname_dettagli", det, MB, coll); uv_finale(ob); smussa(ob, 0.008)

def bocca_forno(M, coll):
    """Interno del forno (origine al centro della cupola, bocca verso -Y): imbocco ad arco, camera a volta di mattoni
    affumicati, brace sul fondo e pane che cuoce. Facce rivolte in dentro: oggetto a parte, senza ricalcolo."""
    m = Merce(random.Random(SEED + 47)); g = m.rng; m.M = M
    arco = [(0.355, 0.955)] + [(0.355 * math.cos(math.pi * i / 10), 1.2 + 0.355 * math.sin(math.pi * i / 10)) for i in range(11)] + [(-0.355, 0.955)]
    alti = [0.0] + [0.2 + 0.5 * math.sin(math.pi * i / 10) for i in range(11)] + [0.0]
    m.griglia([[(x, y, z) for x, z in arco] for y in (-1.29, -1.0, -0.68)], 'mattoni', chiusa=False, uvf=lambda k, i: (k * 0.3, alti[i]))
    a0, a1 = math.radians(-64), math.radians(244)   # camera: aperta verso l'imbocco
    m.griglia([[(0.8 * math.cos(b) * math.cos(a), 0.8 * math.cos(b) * math.sin(a), 0.955 + 0.64 * math.sin(b))
                for a in (a0 + (a1 - a0) * i / 20 for i in range(21))] for b in (math.pi / 2 * k / 6 for k in range(7))], 'mattoni', chiusa=False,
              uvf=lambda k, i: ((i % 21) % 5 / 5 if i % 5 or not i else 1.0, 0.25 + 0.75 * k / 6))
    for (x0, y0, x1, y1) in ((-0.36, -1.3, 0.36, -0.74), (-0.8, -0.74, 0.8, 0.1), (-0.8, 0.1, 0.8, 0.8)):   # piano di cottura
        m.faccia([m.bm.verts.new(M @ Vector(p)) for p in ((x0, y0, 0.958), (x1, y0, 0.958), (x1, y1, 0.958), (x0, y1, 0.958))], 'mattoni',
                 ((0, 0), (1, 0), (1, 0.3), (0, 0.3)))
    p = m.pezzi = Pezzi(m)
    for (x, y) in ((-0.17, -0.86), (0.1, -0.72), (-0.24, -0.52), (0.02, -0.36)):
        _pane(p, T(x, y, 1.005), g.uniform(0.105, 0.125), g)
    p.in_bm(2); p.L = []
    for (x, y, rx, ry, alto) in ((0.26, 0.24, 0.42, 0.32, 0.15), (-0.42, 0.26, 0.24, 0.26, 0.1), (0.47, -0.22, 0.15, 0.22, 0.08)):   # brace: carboni veri, impilati
        for (c, r_) in impila(g, [g.uniform(0.03, 0.052) for _ in range(170)], rx, ry, lambda h: alto * (1 - 0.75 * h * h), contatto=0.9):
            f = forma_pezzo('carbone', g.choice('abcdef'), 2); k = Forma(); k.V, k.F = f.V, f.F; Rc = _caso(g); u0 = g.random()
            P = f.V @ np.array(Rc)[:3, :3].T; st = np.stack([u0 + 0.2 * P[:, 0], 0.5 + 0.46 * np.clip(P[:, 2], -1, 1)], -1)   # sopra la cenere, sotto il fuoco
            k.UV = st[np.where(f.F < 0, 0, f.F)]
            p.grezza(k, T(x + c[0], y + c[1], 0.955 + c[2]) @ Rc @ Matrix.Diagonal((r_ * g.uniform(0.9, 1.25), r_, r_ * g.uniform(0.85, 1.1), 1)))
    p.in_bm(1)
    ob = oggetto("Forno_bocca", m.bm, ['merci', 'brace_forno', 'merci_pezzi'], coll, ricalcola=False)
    return ob

def forno(coll, pav):
    M, W, D = lotto(LOTTO_FORNO, 'E')
    det = nuovo_bm()
    yb = 4.3
    edificio("Forno", W - 0.4, D - yb - 0.2, 2, 'intonaco', 'lato', M @ T(0.2, yb, 0), coll, bottega=True,
             lati=(True, True))
    pav.pavimenta(M, 0.0, 0.0, W, yb, 'ruolo')
    # forno esterno a cupola su basamento, bocca ad arco con la brace, comignolo. DAVANTI_REGOLA: arretrato verso la
    # strada quanto basta a lasciare DAVANTI_LIBERO m davanti alle botteghe e alla porta (y 1,85: il ripiano della bocca
    # resta 10 cm dentro il lotto)
    cx, cy = W - 2.0, (min(2.2, yb - DAVANTI_LIBERO - 1.45) if DAVANTI_REGOLA else 2.2)
    _bx(det, M, (cx - 1.4, cy - 1.4, 0), (cx + 1.4, cy + 1.4, 0.95), 'pietra_muro')
    Mc = M @ T(cx, cy, 0.95)
    lathe(det, [(1.25, 0.0)] + [(1.25 * math.cos(a), 1.15 * math.sin(a)) for a in [math.pi / 2 * i / 8 for i in range(1, 9)]],
          24, I['argilla_forno'], Mc, cap0=False)
    # bocca: fronte di mattoni con l'arco, passante; la cupola dietro si apre e dentro c'e' la camera (bocca_forno)
    Mi = Mc.inverted(); buco = []
    for f in det.faces:
        if f.material_index == I['argilla_forno']:
            c = Mi @ f.calc_center_median()
            if abs(c.x) < 0.5 and c.y < 0 and c.z < 0.66:
                buco.append(f)
    bmesh.ops.delete(det, geom=buco, context='FACES')
    arco_rilievo(det, cx, 1.2, 0.36, 0.68, cy - 1.32, cy - 0.7, I['mattoni'], n=12, M=M)
    for q in (-0.52, 0.52):
        _bx(det, M, (cx + q - 0.16, cy - 1.32, 0.95), (cx + q + 0.16, cy - 0.7, 1.2), 'mattoni')
    bocca_forno(M @ T(cx, cy, 0), coll)
    for _ in range(30):   # i numeri della vecchia brace: la sequenza casuale del borgo non cambia
        RNG.random()
    _bx(det, M, (cx - 0.55, cy - 1.75, 0.85), (cx + 0.55, cy - 1.3, 0.95), 'pietra_cornici')
    luce_calda("Luce_forno", M @ Vector((cx, cy - 1.45, 1.15)), 40.0, coll)
    _bx(det, M, (cx - 0.15, cy - 0.95, 1.6), (cx + 0.15, cy - 0.65, 2.6), 'mattoni')
    if DAVANTI_REGOLA:   # legna sul lato sud del cortile, di traverso (dietro al forno stava contro le botteghe)
        catasta(det, -1.3, 1.3, -0.25, 0.25, 0.9, M @ T(0.3, 1.9, 0) @ RZ(math.pi / 2))
    else:
        catasta(det, cx - 1.3, cx + 1.3, cy + 1.45, cy + 1.95, 0.9, M)
    # pala da forno appoggiata, tavolo con il pane, ceste
    prism(det, [(cy - 1.5, 0.0), (cy - 1.45, 0.0), (cy - 0.6, 2.3), (cy - 0.65, 2.3)], cx + 1.45, cx + 1.5, I['legno_travi'], 'x', M)
    _bx(det, M, (cx + 1.42, cy - 1.75, 0.0), (cx + 1.52, cy - 1.35, 0.5), 'assi')
    _bx(det, M, (0.6, 1.2, 0.8), (2.8, 2.0, 0.86), 'assi')
    for x in (0.7, 2.6):
        for y in (1.25, 1.85):
            _bx(det, M, (x, y, 0), (x + 0.08, y + 0.08, 0.8), 'legno_travi')
    for i in range(7):
        sfera(det, (0.85 + i * 0.3, 1.6 + rr(-0.1, 0.1), 0.92), 0.08, I['pane'], M, sc=(1.6, 0.9, 0.7), rotz=rr(-0.3, 0.3))
    for (x, y) in ((0.9, 0.5), (1.6, 0.45), (3.2, 1.6)):
        cesta(det, x, y, 'pane', I, M)
    ob = oggetto("Forno_dettagli", det, MB, coll); uv_finale(ob); _uv_cupola(ob, Mc, 1.25, 1.15); smussa(ob, 0.008)

def conceria(coll, pav):
    M, W, D = lotto(LOTTO_CONCERIA, 'N')
    det = nuovo_bm()
    yb = 5.4
    # porta del laboratorio al terzo posto della facciata (x 7,4 m del lotto, era il secondo): l'asse del cortile
    # cade dove stava gia' il varco fra le vasche e ci stanno tutte e 10 le vasche
    edificio("Conceria", W - 0.6, D - yb - 0.2, 2, 'pietra', 'lato', M @ T(0.3, yb, 0), coll, lati=(True, True), porta=2)
    pav.pavimenta(M, 0.0, 0.0, W, yb, 'piazzale')
    # cortile sull'asse nord-sud della porta del laboratorio (x del lotto): varco fra le vasche, varco fra le
    # rastrelliere e porta allineati (prima il varco delle rastrelliere era 1 m a lato e copriva meta' porta)
    xp = 0.3 + PORTA_EDIFICIO["Conceria"]
    varco_vasche, passo, rv = 2.5, 1.75, 0.78   # varco fra i bordi, passo delle colonne (come fra le file), raggio
    varco_rastr = 1.6                           # varco fra le rastrelliere (porta larga 1,2 m)
    # vasche rotonde in pietra con calce, concia e tinture: 3 colonne a est dell'asse e 2 a ovest, su due file
    liquidi = ['calce', 'conciante', 'conciante', 'tintura_rossa', 'tintura_ocra', 'calce']
    xa, xb = xp - varco_vasche / 2 - rv, xp + varco_vasche / 2 + rv   # prima colonna a est e a ovest del varco
    colonne = [(0, xa - 2 * passo), (1, xa - passo), (2, xa), (4, xb), (5, xb + passo)]   # (colonna di prima, x)
    if colonne[0][1] - rv < 0.0 or colonne[-1][1] + rv > W + 0.01:
        print("ATTENZIONE: le vasche della conceria escono dal lotto", [round(x, 2) for _, x in colonne])
    for r_ in range(2):
        for c, x in colonne:
            y = 0.95 + r_ * 1.75
            Mv = M @ T(x, y, 0)
            lathe(det, [(rv, 0.0), (rv, 0.45), (0.62, 0.45), (0.62, 0.05)], 20, I['pietra_muro'], Mv, chiuso=True)
            lathe(det, [(0.63, 0.25), (0.63, 0.32)], 20, I[liquidi[(c + 2 * r_) % len(liquidi)]], Mv)
    # rastrelliere con le pelli stese ad asciugare
    pelle = [(0.0, 0.1), (0.25, 0.0), (0.6, 0.05), (0.95, 0.0), (1.2, 0.12), (1.15, 0.5), (1.25, 0.85), (0.9, 0.95),
             (0.55, 0.88), (0.2, 0.95), (-0.05, 0.8), (0.05, 0.45)]
    # le 6 misure delle pelli si estraggono come prima (stessi numeri casuali, stesso ordine): 4 pelli sulla
    # rastrelliera lunga a est del varco, 2 su quella a ovest
    misure = [rr(0.85, 1.05) for _ in range(6)]
    yr = yb - 0.8
    for (n0, n1), pelli in (((0.4, xp - varco_rastr / 2), misure[:4]), ((xp + varco_rastr / 2, W - 0.4), misure[4:])):
        for x in (n0, n1):
            _bx(det, M, (x - 0.06, yr - 0.06, 0), (x + 0.06, yr + 0.06, 2.3), 'legno_travi')
        _bx(det, M, (n0, yr - 0.05, 2.2), (n1, yr + 0.05, 2.3), 'legno_travi')
        tratto = (n1 - n0 - 0.3) / len(pelli)   # ogni pelle centrata nel suo tratto di trave
        for k, s in enumerate(pelli):
            xd = n0 + 0.15 + k * tratto + (tratto - 1.25 * s) / 2
            prism(det, [(xd + u * s, 2.2 - v * 1.6 * s) for u, v in pelle], yr + 0.06, yr + 0.08, I['cuoio'], 'y', M)
    ob = oggetto("Conceria_dettagli", det, MB, coll); uv_finale(ob); smussa(ob, 0.008)

def pozzo(coll):
    """Pozzo degli artigiani: gradino ottagonale, vera in pietra con l'acqua, castello di legno con tettuccio,
    verricello con manovella, secchio; accanto un abbeveratoio e una panca."""
    det = nuovo_bm(); vera_e_castello(det, T(POZZO[0], POZZO[1], 0))
    ob = oggetto("Pozzo_degli_Artigiani", det, MB, coll); uv_finale(ob); smussa(ob, 0.008)

def vera_e_castello(det, M, vasca=False):
    """Pozzo con abbeveratoio (a +x) e panca (a -x): degli artigiani e del podere sud (vasca = abbeveratoio cavo, con l'acqua)."""
    f8 = math.pi / 8
    pc, lg = I['pietra_cornici'], I['legno_travi']
    lathe(det, [(1.6, 0.0), (1.6, 0.18), (1.25, 0.18)], 8, pc, M, liscio=False, fase=f8)
    lathe(det, [(1.0, 0.18), (1.0, 1.0), (1.08, 1.05), (1.08, 1.15), (0.78, 1.15), (0.78, 0.25)], 20, pc, M, chiuso=False)
    lathe(det, [(0.79, 0.55), (0.79, 0.6)], 20, I['acqua'], M)
    for sx in (-1, 1):
        _bx(det, M, (sx * 1.0 - 0.1, -0.1, 1.0), (sx * 1.0 + 0.1, 0.1, 3.0), 'legno_travi')
    _bx(det, M, (-1.2, -0.12, 3.0), (1.2, 0.12, 3.15), 'legno_travi')
    for sy in (-1, 1):   # tettuccio a due falde, colmo lungo la trave
        prism(det, [(sy * 0.9, 2.95), (0.0, 3.6), (0.0, 3.72), (sy * 0.9, 3.07)], -1.45, 1.45, I['coppi'], 'x', M)
    lathe(det, [(0.13, -0.9), (0.13, 0.9)], 14, I['legno_grezzo'], M @ T(0, 0, 2.45) @ RY(math.pi / 2))
    _bx(det, M, (1.0, -0.03, 2.42), (1.25, 0.03, 2.48), 'ferro')
    _bx(det, M, (1.22, -0.03, 2.2), (1.28, 0.03, 2.48), 'ferro')
    _bx(det, M, (-0.01, -0.01, 1.55), (0.01, 0.01, 2.33), 'juta')
    lathe(det, [(0.13, 1.25), (0.16, 1.55), (0.17, 1.57)], 12, I['legno_grezzo'], M, cap1=False)
    if vasca:
        for p, q in (((1.9, -1.2, 0), (2.02, 0.9, 0.65)), ((2.38, -1.2, 0), (2.5, 0.9, 0.65)), ((2.02, -1.2, 0), (2.38, -1.08, 0.65)), ((2.02, 0.78, 0), (2.38, 0.9, 0.65))): _bx(det, M, p, q, 'pietra_cornici')
    else: _bx(det, M, (1.9, -1.2, 0), (2.5, 0.9, 0.65), 'pietra_muro')
    _bx(det, M, (2.0, -1.1, 0.45), (2.4, 0.8, 0.58), 'acqua')
    _bx(det, M, (-2.6, -1.0, 0.42), (-2.25, 1.0, 0.5), 'pietra_cornici')
    for y in (-0.8, 0.7):
        _bx(det, M, (-2.55, y, 0), (-2.3, y + 0.12, 0.42), 'pietra_cornici')

def edifici_ruolo(coll):
    """Passo 4: gli edifici con un ruolo sui lotti riservati della pianta."""
    pav = Interno(coll, 999, "Ruoli")
    locanda(coll, pav); casa_mercante(coll, pav); fabbro(coll, pav)
    falegname(coll, pav); forno(coll, pav); conceria(coll, pav); pozzo(coll)
    pav.chiudi()

# ----------------------------------------------------------------------
#  MURA, TORRI E PORTE
#  Sistema locale di ogni tratto: x lungo le mura, +y verso l'esterno (mura in senso orario).
# ----------------------------------------------------------------------
def mura_orarie():
    a = sum(MURA[i][0] * MURA[(i + 1) % len(MURA)][1] - MURA[(i + 1) % len(MURA)][0] * MURA[i][1]
            for i in range(len(MURA)))
    return [Vector(p) for p in (MURA if a < 0 else MURA[::-1])]

def scosta_chiusa(pts, d):
    """Poligono chiuso parallelo a distanza d (sulle mura orarie: d > 0 fuori, d < 0 dentro)."""
    P = [Vector((p[0], p[1])) for p in pts]; n = len(P); out = []
    perp = lambda v: Vector((-v.y, v.x)).normalized()
    for k in range(n):
        n1 = perp(P[k] - P[k - 1]); m = (n1 + perp(P[(k + 1) % n] - P[k])).normalized()
        out.append(P[k] + m * (d / max(0.5, m.dot(n1))))
    return out

def _incrocio(p, q, a, b):
    """Parametri (t su pq, u su ab) dell'incrocio tra due segmenti, o None."""
    r = q - p; s = b - a; den = r.x * s.y - r.y * s.x
    if abs(den) < 1e-9:
        return None
    t = ((a.x - p.x) * s.y - (a.y - p.y) * s.x) / den
    u = ((a.x - p.x) * r.y - (a.y - p.y) * r.x) / den
    return (t, u) if 0 <= t <= 1 and 0 <= u <= 1 else None

def calcola_porte():
    """Dove le strade di PORTE attraversano le mura: nome, punto, tratto, ascissa, angolo, verso della strada."""
    MC = mura_orarie(); n = len(MC); res = []
    for (nome, larg, punti, _) in STRADE:
        if nome not in PORTE:
            continue
        P = [Vector(p) for p in punti]
        for p, q in zip(P, P[1:]):
            trovata = None
            for k in range(n):
                tu = _incrocio(p, q, MC[k], MC[(k + 1) % n])
                if tu:
                    trovata = (k, tu); break
            if trovata:
                k, (t, u) = trovata
                A, B = MC[k], MC[(k + 1) % n]
                res.append(dict(nome=PORTE[nome][0], stile=PORTE[nome][1], X=4.6 if PORTE[nome][1] == 'grande' else 3.6,
                                strada=nome, punto=p.lerp(q, t), k=k, s=u * (B - A).length,
                                ang=math.atan2(B.y - A.y, B.x - A.x), dir=(q - p).normalized()))
                break
    return res

def torre_angolo(det, c):
    """Torre rotonda a un vertice delle mura: scarpa, beccatelli, parapetto merlato, feritoie."""
    M = T(c.x, c.y, 0); R = 3.4; H = MURA_ALTEZZA + 3.4
    pb, pc = I['pietra_mura'], I['pietra_cornici']
    lathe(det, [(R + 0.7, -1.6), (R, 2.6), (R, H)], 28, pb, M, cap0=False)
    lathe(det, [(R + 0.36, H - 0.1), (R + 0.36, H + 0.25)], 28, pc, M)
    lathe(det, [(R + 0.3, H + 0.25), (R + 0.3, H + 1.0), (R - 0.3, H + 1.0), (R - 0.3, H + 0.25)], 28, pb, M,
          chiuso=True)
    for i in range(14):
        box(det, (R - 0.3, -0.42, H + 1.0), (R + 0.3, 0.42, H + 1.9), pb, M @ RZ(2 * math.pi * i / 14))
    for i in range(28):
        box(det, (R - 0.1, -0.12, H - 0.65), (R + 0.32, 0.12, H - 0.1), pc, M @ RZ(2 * math.pi * (i + 0.5) / 28))
    for i in range(6):   # feritoie (finte)
        for z in (3.4, 6.8):
            box(det, (R - 0.05, -0.06, z), (R + 0.02, 0.06, z + 1.1), I['interno_buio'],
                M @ RZ(2 * math.pi * i / 6 + 0.3 + z * 0.1))

def scala_mura(det, x0, M):
    """Scala addossata al lato interno delle mura, dalla strada di ronda al camminamento."""
    n = 25; h = MURA_ALTEZZA / n
    for i in range(n):
        box(det, (x0 + i * 0.42, -2.5, 0.0), (x0 + (i + 1) * 0.42, -1.2, (i + 1) * h), I['pietra_mura'], M)
    registra_scala("Scala delle mura", M, (x0, -1.85), (1.0, 0.0), 1.3)

def mura(coll, porte):
    """Cortina con scarpa, cornice, parapetto merlato e camminamento; torri ai vertici; varchi per le porte."""
    MC = mura_orarie(); n = len(MC); Z = MURA_ALTEZZA
    pm, pc = I['pietra_mura'], I['pietra_cornici']
    det = nuovo_bm()
    corpo = [(-1.2, -1.6), (2.1, -1.6), (1.3, 2.4), (1.3, Z), (-1.2, Z)]
    for k in range(n):
        A, B = MC[k], MC[(k + 1) % n]; L = (B - A).length
        M = T(A.x, A.y, 0) @ RZ(math.atan2(B.y - A.y, B.x - A.x))
        tratti = [(0.0, L)]
        for g in porte:
            if g['k'] == k:
                tratti = [(0.0, g['s'] - g['X']), (g['s'] + g['X'], L)]
        for (a, b) in tratti:
            prism(det, corpo, a, b, pm, 'x', M)
            prism(det, [(1.3, Z - 0.25), (1.5, Z - 0.25), (1.5, Z), (1.3, Z)], a, b, pc, 'x', M)
            prism(det, [(0.8, Z), (1.3, Z), (1.3, Z + 0.9), (0.8, Z + 0.9)], a, b, pm, 'x', M)
            x = a + 0.3
            while x + 0.9 < b - 0.3:   # merli guelfi
                box(det, (x, 0.8, Z + 0.9), (x + 0.9, 1.3, Z + 1.7), pm, M); x += 1.5
        if L > 30 and k % 2 == 0 and not any(g['k'] == k for g in porte):
            scala_mura(det, L / 2 - 5.0, M)
        torre_angolo(det, A)
    ob = oggetto("Mura", det, MB, coll); uv_finale(ob); smussa(ob)
    return ob

def ghiera(det, xa, zc, yf, verso, larg=0.5, mi=None):
    """Conci dell'arco e stipiti in pietra sulla facciata yf (verso = +1 fuori, -1 dentro)."""
    pc = I['pietra_cornici'] if mi is None else mi; zs = zc - xa; y1 = yf + verso * 0.15
    for i in range(12):
        a0, a1 = math.pi * i / 12, math.pi * (i + 1) / 12
        r1 = xa + larg + (0.12 if i in (5, 6) else 0.0)   # chiave di volta
        prism(det, [(xa * math.cos(a0), zs + xa * math.sin(a0)), (r1 * math.cos(a0), zs + r1 * math.sin(a0)),
                    (r1 * math.cos(a1), zs + r1 * math.sin(a1)), (xa * math.cos(a1), zs + xa * math.sin(a1))],
              yf, y1, pc, 'y')
    for sx in (-1, 1):
        box(det, (sx * xa, yf, 0.0), (sx * (xa + larg), y1, zs), pc)

def coronamento(det, x0, y0, x1, y1, H, mi):
    """Beccatelli, parapetto aggettante e merli guelfi sopra un corpo rettangolare alto H."""
    pc = I['pietra_cornici']; zb = H - 0.6
    for i in range(int((x1 - x0 - 0.4) / 0.6) + 1):
        xx = x0 + 0.3 + 0.6 * i
        box(det, (xx - 0.12, y1 - 0.02, zb), (xx + 0.12, y1 + 0.4, H), pc)
        box(det, (xx - 0.12, y0 - 0.4, zb), (xx + 0.12, y0 + 0.02, H), pc)
    for i in range(int((y1 - y0 - 0.4) / 0.6) + 1):
        yy = y0 + 0.3 + 0.6 * i
        box(det, (x1 - 0.02, yy - 0.12, zb), (x1 + 0.4, yy + 0.12, H), pc)
        box(det, (x0 - 0.4, yy - 0.12, zb), (x0 + 0.02, yy + 0.12, H), pc)
    for (a, b) in [((x0 - 0.45, y0 - 0.45), (x1 + 0.45, y0 + 0.1)), ((x0 - 0.45, y1 - 0.1), (x1 + 0.45, y1 + 0.45)),
                   ((x0 - 0.45, y0 - 0.45), (x0 + 0.1, y1 + 0.45)), ((x1 - 0.1, y0 - 0.45), (x1 + 0.45, y1 + 0.45))]:
        box(det, (a[0], a[1], H), (b[0], b[1], H + 0.8), mi)
    x = x0 - 0.45
    while x < x1 + 0.4:
        xb = min(x + 0.85, x1 + 0.45)
        box(det, (x, y1 - 0.1, H + 0.8), (xb, y1 + 0.45, H + 1.7), mi)
        box(det, (x, y0 - 0.45, H + 0.8), (xb, y0 + 0.1, H + 1.7), mi)
        x += 1.4
    y = y0 - 0.45 + 1.4
    while y < y1 - 0.5:
        for (xa, xb) in ((x1 - 0.1, x1 + 0.45), (x0 - 0.45, x0 + 0.1)):
            box(det, (xa, y, H + 0.8), (xb, min(y + 0.85, y1 - 0.1), H + 1.7), mi)
        y += 1.4

def porta(g, coll):
    """Torre-porta. 'grande': alta, beccatelli e merli, stemma del borgo e stendardi, padiglione dentro i merli.
    'sobria': piu' bassa e stretta, tetto a falde in coppi, stemma del borgo. Entrambe con portone aperto,
    saracinesca sollevata e ponte di legno sul fossato."""
    G = g['punto']; M = T(G.x, G.y, 0) @ RZ(g['ang'])
    pm, pc, fe, lg = I['pietra_mura'], I['pietra_cornici'], I['ferro'], I['legno_travi']
    grande = g['stile'] == 'grande'
    X = g['X']
    Y0, Y1, H = (-3.2, 3.6, 13.5) if grande else (-2.6, 3.0, 10.4)
    xa, zc = (2.3, 6.4) if grande else (1.9, 5.4)
    det = nuovo_bm(); parti = []
    tg = [(arco_pts(-xa, xa, -0.3, zc), Y0 - 0.5, Y1 + 0.5, 'y', pm)]
    parti.append(guscio(g['nome'] + "_corpo", lambda bm: box(bm, (-X, Y0, -1.6), (X, Y1, H), pm), tg, coll))
    for (yf, verso) in ((Y1, 1), (Y0, -1)):
        ghiera(det, xa, zc, yf, verso, 0.5 if grande else 0.4)
    box(det, (-X - 0.15, Y0 - 0.15, MURA_ALTEZZA - 0.25), (X + 0.15, Y1 + 0.15, MURA_ALTEZZA), pc)
    # saracinesca sollevata: si vedono le punte sotto la volta
    yp = Y1 - (0.9 if grande else 0.8); zp = zc - 1.5
    x = -xa + 0.15
    while x < xa:
        box(det, (x - 0.045, yp - 0.045, zp), (x + 0.045, yp + 0.045, zp + 4.1), fe)
        lathe(det, [(0.05, zp), (0.006, zp - 0.35)], 4, fe, T(x, yp, 0), liscio=False)
        x += 0.38
    for k in range(4):
        z = zp + 0.25 + 0.5 * k
        box(det, (-xa - 0.1, yp - 0.05, z), (xa + 0.1, yp + 0.05, z + 0.08), fe)
    for sx in (-1, 1):   # gargami della saracinesca
        xs = sorted((sx * xa, sx * (xa - 0.03)))
        box(det, (xs[0], yp - 0.12, 0.0), (xs[1], yp + 0.12, zp), I['interno_buio'])
    # portone a due battenti, aperto verso l'interno contro le pareti del passaggio
    yc = yp - 0.4; hb = zc - xa - 0.1; lb = xa - 0.05
    for sx in (-1, 1):
        x0, x1 = sorted((sx * (xa - 0.04), sx * (xa - 0.16)))
        box(det, (x0, yc - lb, 0.02), (x1, yc, hb), I['assi'])
        xi0, xi1 = sorted((sx * (xa - 0.16), sx * (xa - 0.2)))
        for z in (0.6, hb / 2, hb - 0.6):
            box(det, (xi0, yc - lb + 0.05, z), (xi1, yc - 0.05, z + 0.1), fe)
    if grande:
        coronamento(det, -X, Y0, X, Y1, H, pm)
        ap = piramide(det, -X + 0.15, Y0 + 0.15, X - 0.15, Y1 - 0.15, H + 0.05, 3.2, I['coppi'])
        lathe(det, [(0.04, ap.z - 0.3), (0.04, ap.z + 2.4)], 8, fe, T(ap.x, ap.y, 0))
        stendardo(M, ap.x + 0.65, ap.y, ap.z + 2.35, larg=1.2, alt=0.75, verso=1, tipo='bandiera', albero=ap.x)
        # stemma del borgo sopra l'arco, due stendardi verso il ponte e due verso Via Maestra
        scudo_porta(det, M, Y1, 10.4, 1.6)
        box(det, (-1.2, Y1, 10.75), (1.2, Y1 + 0.28, 10.95), pc)
        for xb in (-2.7, 2.7): stendardo(M, xb, Y1 + 0.55, 12.4, larg=0.9, alt=3.2, muro=Y1, verso=1)
        for xb in (-0.75, 0.75): stendardo(M, xb, Y0 - 0.34, 12.72, larg=0.8, alt=2.1, muro=Y0, tipo='corto')   # al centro, sopra le finestre: oltre 1 m quello a nord finisce dietro il tetto della casa accanto
        fuori = [(3.4, 0.22, 8.0, 9.4), (-3.4, 0.22, 8.0, 9.4)]
        dentro = [(1.8, 0.8, 9.0, 10.4), (-1.8, 0.8, 9.0, 10.4)]
    else:
        # gronda e tetto a due falde in coppi, col timpano verso la campagna
        box(det, (-X - 0.2, Y0 - 0.2, H - 0.22), (X + 0.2, Y1 + 0.2, H), pc)
        CM[0] = T(-X, 0, 0)
        try:
            zr = tetto_fronte(det, 2 * X, Y0 + 0.2, Y1 - 0.2, H, math.radians(33), 'coppi', False)
            for (y0, y1) in ((Y0, Y0 + 0.3), (Y1 - 0.3, Y1)):
                prism(det, [(0, H), (2 * X, H), (X, zr)], y0, y1, pm, 'y')
        finally:
            CM[0] = None
        # stemma del borgo fra il marcapiano e la gronda; due stendardi verso Via degli Artigiani, ai lati della finestra
        scudo_porta(det, M, Y1, 9.72, 1.42)
        for xb in (-1.55, 1.55): stendardo(M, xb, Y0 - 0.34, 9.75, larg=0.8, alt=2.1, muro=Y0, tipo='corto')
        fuori = [(2.5, 0.2, 7.2, 8.3), (-2.5, 0.2, 7.2, 8.3)]
        dentro = [(0.0, 0.7, 7.3, 8.5)]
    # feritoie verso fuori, finestre verso il borgo
    for (Mf, aperture_) in ((T(0, Y1, 0) @ RZ(math.pi), fuori), (T(0, Y0, 0), dentro)):
        CM[0] = Mf
        try:
            for (xc, w, zA, zB) in aperture_:
                finestra_finta(det, xc, w, zA, zB, 'assi' if w > 0.5 else None)
        finally:
            CM[0] = None
    if FOSSATO:   # ponte di legno sul fossato
        bw = 2.5 if grande else 2.0; bt = bw - 0.7
        y = Y1
        while y < 14.2:
            box(det, (-bw, y, 0.0), (bw, y + 0.28, 0.12 + rr(-0.012, 0.012)), I['assi']); y += 0.3
        for sx in (-1, 1):
            box(det, (sx * bt - 0.15, Y1, -0.45), (sx * bt + 0.15, 14.2, 0.0), lg)
            for yy in (6.2, 8.7, 11.2):
                box(det, (sx * bt - 0.15, yy - 0.15, -1.7), (sx * bt + 0.15, yy + 0.15, -0.45), lg)
            for yy in (Y1 + 0.4, 6.2, 8.7, 11.2, 13.9):
                box(det, (sx * (bw - 0.08) - 0.07, yy - 0.07, 0.12), (sx * (bw - 0.08) + 0.07, yy + 0.07, 1.1), lg)
            box(det, (sx * (bw - 0.08) - 0.06, Y1 + 0.3, 1.0), (sx * (bw - 0.08) + 0.06, 14.0, 1.12), lg)
    parti.append(oggetto(g['nome'] + "_det", det, MB, coll))
    ob = unisci(parti, g['nome'])
    uv_finale(ob); ob.matrix_world = M; smussa(ob)
    return ob

def dist_mura(p):
    MC = mura_orarie(); best = 1e9
    for k in range(len(MC)):
        a, b = MC[k], MC[(k + 1) % len(MC)]; ab = b - a
        t = max(0.0, min(1.0, (Vector(p) - a).dot(ab) / ab.length_squared))
        best = min(best, (Vector(p) - a - ab * t).length)
    return best

PRATO_MEDIO = (0.0645, 0.0743, 0.0046)   # colore medio (lineare) del prato: i toni della campagna sono rapporti con questo
_CAMP = {}                               # dati calcolati da prepara_campagna

def _passo_liscio(a, b, x):
    t = max(0.0, min(1.0, (x - a) / (b - a))); return t * t * (3 - 2 * t)

def _rumore(x, y, onda, seme=0.0):
    """Rumore liscio, circa in [-1, 1], con lunghezza d'onda in metri."""
    return mnoise.noise(Vector((x / onda + 17.3 + seme, y / onda - 5.1 + seme * 1.7, seme)))

def _curva(P, passo):
    """Catmull-Rom attraverso i punti, campionata ogni 'passo' m."""
    P = [Vector(p) for p in P]; P = [2 * P[0] - P[1]] + P + [2 * P[-1] - P[-2]]; out = []
    for a, b, c, d in zip(P, P[1:], P[2:], P[3:]):
        n = max(1, round((c - b).length / passo))
        for i in range(n):
            t = i / n
            out.append(0.5 * ((2 * b) + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t + (3 * b - a - 3 * c + d) * t ** 3))
    return out + [P[-2]]

def _vicino_strade(x, y):
    """(scostamento laterale con segno, indice del punto, strada) della strada sterrata piu' vicina."""
    best = (1e9, 0, None)
    for S in _CAMP['strade']:
        _, i, _ = S['kd'].find((x, y, 0.0)); A = S['asse']; j = max(0, min(len(A) - 2, i - 1 if i else 0)); p = Vector((x, y))
        for k in (j, min(len(A) - 2, j + 1)):
            a, b = A[k], A[k + 1]; ab = b - a; t = max(0.0, min(1.0, (p - a).dot(ab) / ab.length_squared)); q = p - a - ab * t; d = q.length
            if d < abs(best[0]):
                best = (d if q.dot(Vector((-ab.y, ab.x))) >= 0 else -d, k + t, S)
    return best

def _quota_libera(x, y):
    d = dist_mura((x, y)); C = CAMPAGNA
    if d <= C['piano']:
        return 0.0
    z = _passo_liscio(C['piano'], C['piano'] + 70, d) * (C['onde'] * (_rumore(x, y, 85) + 0.45 * _rumore(x, y, 38, 3)) + 0.25)
    c = _CAMP['centro']; r = math.hypot(x - c.x, y - c.y)
    z += _passo_liscio(180, 420, r) * 13.0 * max(0.0, _rumore(x, y, 240, 7) + 0.25)
    az = math.atan2(y - c.y, x - c.x)   # colline all'orizzonte: due creste sfalsate, mai alla stessa altezza
    cr = lambda k, s: mnoise.noise(Vector((math.cos(az) * k + s, math.sin(az) * k, s)))
    z += _passo_liscio(430, 820, r) * (1 - 0.35 * _passo_liscio(900, 1150, r)) * (30 + 34 * cr(2.3, 4.0))
    z += _passo_liscio(1050, 1700, r) * (52 + 46 * cr(3.1, 9.0) + 14 * cr(8.0, 2.0))
    for (hx, hy, rg, alt) in C['colline']:
        q = ((x - hx) ** 2 + (y - hy) ** 2) / rg ** 2
        if q < 9: z += alt * math.exp(-q)
    for A in _CAMP.get('aie', ()):   # aia piana sotto gli edifici, raccordo morbido
        k = _passo_liscio(*C['aia'], math.hypot(x - A['c'].x, y - A['c'].y)); z = A['z'] + (z - A['z']) * k
    return max(z, -0.9)   # mai sotto il piano di fondo del sito (-1,6 m)

# disposizione dei due poderi, nel riferimento dell'aia (ingresso da sud, y negative): casa e stalla (larghezza, profondita',
# piani, x, y, giro, lati con finestre, porta), fienile (x, y, giro), legnaia, rami di terra battuta, pagliai, staccionate
PODERI = (dict(case=(('casa', 9.4, 6.8, 2, -9.0, 5.0, 0, (True, False), 1), ('stalla', 5.2, 5.4, 1, 0.4, 6.0, 0, (False, False), 0)), fienile=(10.4, 5.6, -90), legnaia=(5.6, 6.2),
               rami=((10.2, 1.4),), pagliai=((14.5, -13.0), (19.5, -9.5)),
               steccati=(((-9.6, 9.0), (-15.0, 8.0), (-15.5, -3.0), (-10.0, -8.5), (-3.2, -9.3)), ((3.4, -9.3), (9.0, -8.6), (15.5, -4.6)))),
          dict(case=(('casa', 7.8, 7.2, 2, 8.6, 5.0, -90, (True, True), 2), ('stalla', 6.0, 5.4, 1, -1.2, 6.6, 0, (False, False), 1)), fienile=(-10.0, 6.0, 0), legnaia=(4.8, 6.8),
               rami=((-5.8, 5.6), (8.0, 0.5)), pagliai=((-16.5, 10.0), (-18.8, 4.2)),
               steccati=(((-10.6, 7.5), (-14.2, 5.0), (-14.8, -3.0), (-10.5, -8.6), (-3.4, -9.4)), ((3.6, -9.4), (9.5, -8.2), (12.0, -3.2)))))

def quota_campagna(x, y):
    """Quota del terreno fuori dalle mura: piatto (come prima) fino a CAMPAGNA['piano'] m dalle mura, poi ondulato; le
    strade sterrate stanno su un nastro senza pendenza trasversale."""
    z = _quota_libera(x, y); lat, k, S = _vicino_strade(x, y)
    if S and abs(lat) < 26:
        i = min(len(S['z']) - 2, int(k)); zs = S['z'][i] + (S['z'][i + 1] - S['z'][i]) * (k - i)
        z = zs + (z - zs) * _passo_liscio(5.0, 26.0, abs(lat))
    return z

def prepara_campagna(porte):
    """Assi delle strade sterrate (dal ponte in poi) con il loro profilo, e le strisce dei campi."""
    MC = mura_orarie(); _CAMP.clear(); _CAMP['centro'] = sum(MC, Vector((0, 0))) / len(MC); _CAMP['strade'] = []; aie = []
    for (x, y, ang) in CAMPAGNA['casolari']:   # quota media del terreno sotto gli edifici
        q = [_quota_libera(x + math.cos(a) * r_, y + math.sin(a) * r_) for r_ in (0, 7, 14) for a in (0, 1.05, 2.09, 3.14, 4.19, 5.24)]; aie.append(dict(c=Vector((x, y)), ang=ang, z=sum(q) / len(q)))
    _CAMP['aie'] = aie
    for g in porte:
        n = Vector((-math.sin(g['ang']), math.cos(g['ang']))); p0 = g['punto'] + n * 14.0
        A = _curva([p0, p0 + g['dir'] * 30.0, p0 + g['dir'] * 58.0] + [Vector(p) for p in CAMPAGNA['strade'][g['strada']]], 3.0)
        kd = KDTree(len(A))
        for i, p in enumerate(A): kd.insert((p.x, p.y, 0.0), i)
        kd.balance(); z = [_quota_libera(p.x, p.y) for p in A]
        for _ in range(30):   # profilo dolce: niente gobbe sulla carreggiata
            z = [z[0]] + [0.25 * a + 0.5 * b + 0.25 * c for a, b, c in zip(z, z[1:], z[2:])] + [z[-1]]
        z = [0.0 if dist_mura(tuple(p)) <= CAMPAGNA['piano'] else v for p, v in zip(A, z)]
        _CAMP['strade'].append(dict(asse=A, kd=kd, z=z, punto=g['punto'], n=n, dir=g['dir'], s0=p0))
    rng = random.Random(SEED + 71); campi = []
    for (cx, cy, ang, W, D, tipi) in CAMPAGNA['campi']:   # W = lunghezza dei solchi, D = larghezza di tutte le strisce
        a = math.radians(ang); u = Vector((math.cos(a), math.sin(a))); v = Vector((-u.y, u.x)); c = Vector((cx, cy)); y = -D / 2; k = 0
        while y < D / 2 - 5:
            l = min(D / 2 - y, rng.uniform(9, 17)); s0, s1 = -W / 2 + rng.uniform(-5, 5), W / 2 + rng.uniform(-5, 5); sg = rng.uniform(-3, 3)
            P = [c + u * s0 + v * y, c + u * s1 + v * y, c + u * (s1 + sg) + v * (y + l - 0.9), c + u * (s0 + sg) + v * (y + l - 0.9)]
            if min((c + u * a + v * b - A['c']).length for A in aie for a in (s0, 0, s1) for b in (y, y + l)) > 27 and all(abs(_vicino_strade(p.x + (q.x - p.x) * t, p.y + (q.y - p.y) * t)[0]) > 8 and dist_mura((p.x + (q.x - p.x) * t, p.y + (q.y - p.y) * t)) > CAMPAGNA['piano'] - 6
                   for p, q in zip(P, P[1:] + P[:1]) for t in (0, .125, .25, .375, .5, .625, .75, .875)):
                tp = tipi[k % len(tipi)]; tono = rng.uniform(0.88, 1.12); campi.append(dict(P=P, v=v, tipo=tp, tono=tono, u=u, W=W))
            y += l; k += 1
    _CAMP['campi'] = campi
    for A, D_ in zip(aie, PODERI):   # sentiero di terra dalla strada all'aia (solo colore, il terreno resta com'e')
        p = A['c'] + Vector((math.sin(math.radians(A['ang'])), -math.cos(math.radians(A['ang'])))) * 8.0; S = min(_CAMP['strade'], key=lambda S: S['kd'].find((*p, 0))[2]); q = S['asse'][S['kd'].find((*p, 0))[1]]
        A['pianta'] = D_; A['rami'] = [(T(*A['c'], 0) @ RZ(math.radians(A['ang'])) @ Vector((*p_, 0))).xy for p_ in D_['rami']]
        A['sentiero'] = _curva([q, q.lerp(p, 0.5) + (p - q).normalized().orthogonal() * 4.0, p, A['c'] - (A['c'] - p) * 0.2], 2.5)

def _scosto_terra(x, y):
    """|scostamento| dalla carreggiata piu' vicina: strade, sentieri dei poderi e aie (terra battuta anche li')."""
    best = abs(_vicino_strade(x, y)[0]); p = Vector((x, y))
    for A in _CAMP['aie']:
        if (p - A['c']).length > 70: continue
        best = min(best, max(0.95, (p - A['c']).length - 6.5 + 1.5 * _rumore(x, y, 6, 41)))
        for a, b in [*zip(A['sentiero'], A['sentiero'][1:]), *((A['c'], r_) for r_ in A['rami'])]:
            ab = b - a; best = min(best, (p - a - ab * max(0.0, min(1.0, (p - a).dot(ab) / ab.length_squared))).length * 1.25)
        if (p - A['c']).length < 12.5: best = max(best, 1.15)   # nell'aia niente solchi ne' erba in mezzo
    return best

def suolo_c(x, y):
    """Quota del terreno DISEGNATO (i triangoli), non della formula: e' quella su cui appoggiano alberi, pagliai ed erba."""
    h = _CAMP['bvh'].ray_cast(Vector((x, y, 500.0)), Vector((0, 0, -1)))[0]
    return h.z if h else quota_campagna(x, y)

def base_c(x, y, r, sotto):
    """Quota di posa: il punto piu' basso del terreno sotto un piede di raggio r, meno 'sotto' m (tronchi interrati)."""
    return min(suolo_c(x + a * r, y + b * r) for a, b in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1), (.7, .7), (-.7, .7), (.7, -.7), (-.7, -.7))) - sotto

def _tono_prato(x, y, d):
    """Tono del prato (rapporto col colore medio della texture): verde fresco, verde secco, chiazze; 1 sul ciglio."""
    a = _rumore(x, y, 46, 11); b = _rumore(x, y, 17, 13); c = _rumore(x, y, 150, 15)
    t = max(0.0, min(1.0, 0.42 + 0.8 * a + 0.5 * b + 0.35 * c)); fresco, secco = CAMPAGNA['prato']
    m = [f + (s - f) * t for f, s in zip(fresco, secco)]; k = _passo_liscio(13.5, 21.0, d)
    return [1 + (v - 1) * k for v in m]

def materiale_campagna():
    """Blender: colore della texture del prato (o fondo piatto dei campi) per il tono dei vertici 'Tinta' (alfa = quanta
    texture), solchi da 'solco', carreggiata in terra battuta da 'strada' (scostamento laterale in m)."""
    m = pbr('campagna', 'sparse_grass', tile=2.0, tinta=(0.81, 1.55, 0.6), var=0.0, sporco=0.0, rilievo=0.3)
    nt, b, src = _base(m); L = nt.links; X = 1800
    def mat(op, a, c, **k):
        n = _n(nt, 'ShaderNodeMath', X, -300); n.operation = op
        for i, v in enumerate((a, c)):
            if v is None: continue
            if isinstance(v, (int, float)): n.inputs[i].default_value = v
            else: L.new(v, n.inputs[i])
        return n.outputs[0]
    def mix(f, a, c, tipo='MIX'):
        n = _mix(nt, X, 300); n.blend_type = tipo
        for nome, s, v in (('Factor', 'VALUE', f), ('A', 'RGBA', a), ('B', 'RGBA', c)):
            k = _in(n, nome, s)
            if isinstance(v, (int, float)): k.default_value = v
            elif isinstance(v, tuple): k.default_value = (*v, 1)
            else: L.new(v, k)
        return _out(n, 'Result', 'RGBA')
    at = _n(nt, 'ShaderNodeAttribute', 1500, 500); at.attribute_name = 'Tinta'
    so = _n(nt, 'ShaderNodeAttribute', 1500, 100); so.attribute_name = 'solco'
    st = _n(nt, 'ShaderNodeAttribute', 1500, -100); st.attribute_name = 'strada'
    ca = _n(nt, 'ShaderNodeAttribute', 1500, 300); ca.attribute_name = 'campo'
    col = mix(ca.outputs['Alpha'], mix(1.0, src, at.outputs['Color'], 'MULTIPLY'), ca.outputs['Color'])
    sep = _n(nt, 'ShaderNodeSeparateXYZ', 1600, 100); L.new(so.outputs['Vector'], sep.inputs[0])   # solchi: righe chiare e scure
    onda = mat('MULTIPLY', mat('ADD', mat('SINE', mat('MULTIPLY', sep.outputs[0], 2 * math.pi / 0.9), None), 1.0), mat('MULTIPLY', sep.outputs[1], 0.5))
    col = mix(onda, col, (0.02, 0.015, 0.008))
    no = _n(nt, 'ShaderNodeTexNoise', 1500, -400); _in(no, 'Scale').default_value = 0.9
    gc = _n(nt, 'ShaderNodeNewGeometry', 1300, -400); L.new(gc.outputs['Position'], no.inputs['Vector'])
    lat = mat('ADD', mat('ABSOLUTE', st.outputs['Fac'], None), mat('MULTIPLY', mat('SUBTRACT', no.outputs['Fac'], 0.5), 1.6))
    mr = _n(nt, 'ShaderNodeMapRange', 1700, -400); mr.inputs['From Min'].default_value = 2.1; mr.inputs['From Max'].default_value = 2.7
    mr.inputs['To Min'].default_value = 1.0; mr.inputs['To Max'].default_value = 0.0; L.new(lat, mr.inputs['Value'])
    sol = _n(nt, 'ShaderNodeMapRange', 1700, -600); L.new(mat('ABSOLUTE', mat('SUBTRACT', mat('ABSOLUTE', st.outputs['Fac'], None), 0.75), None), sol.inputs['Value'])
    sol.inputs['From Min'].default_value = 0.1; sol.inputs['From Max'].default_value = 0.38
    terra = mix(sol.outputs[0], (0.13, 0.085, 0.05), (0.25, 0.17, 0.10))
    L.new(mix(mr.outputs[0], col, terra), b.inputs['Base Color'])
    return m

def campagna(coll, porte):
    """Terreno fuori dal fossato in un solo oggetto: anelli sempre piu' larghi fino alle colline dell'orizzonte, tagliato
    lungo le strade e le strisce dei campi. Attributi per il sito e per Blender: Tinta, solco, strada."""
    from mathutils.geometry import delaunay_2d_cdt
    prepara_campagna(porte); materiale_campagna(); rng = random.Random(SEED + 72); MC = mura_orarie()
    bordo = scosta_chiusa(MC, 13.5 if FOSSATO else 5.0); c = _CAMP['centro']; pts = [tuple(p) for p in bordo]; lati = [(i, (i + 1) % len(bordo)) for i in range(len(bordo))]
    def bordo_a(a):
        r = c + Vector((math.cos(a), math.sin(a))) * 900
        for k in range(len(bordo)):
            tu = _incrocio(c, r, bordo[k], bordo[(k + 1) % len(bordo)])
            if tu: return tu[0] * 900
        return 100.0
    linee = []   # bordi delle strade
    SEMI = CAMPAGNA['mezza_strada']
    for S in _CAMP['strade']:
        A = S['asse']; no = [(A[min(i + 1, len(A) - 1)] - A[max(i - 1, 0)]).normalized() for i in range(len(A))]
        passi = [i for i in range(len(A)) if i % 2 == 0 or i == len(A) - 1]
        S['fino'] = [A[i] for i in passi]
        for s in (-1, 1):
            linee.append(([tuple(A[i] + Vector((-no[i].y, no[i].x)) * s * SEMI) for i in passi], False))
        linee.append(([tuple(A[i]) for i in passi], False))
    for f in _CAMP['campi']:
        P = f['P']; Q = []
        for p, q in zip(P, P[1:] + P[:1]):
            n = max(1, round((q - p).length / 22)); Q += [tuple(p.lerp(q, i / n)) for i in range(n)]
        f['Q'] = Q; linee.append((Q, True)); cc = sum(P, Vector((0, 0))) / 4; J = []   # contorno interno: fra i due il campo sfuma nel prato
        for a, b, c_ in zip(P[-1:] + P[:-1], P, P[1:] + P[:1]):
            n1, n2 = [(lambda e: Vector((-e.y, e.x)) if Vector((-e.y, e.x)).dot(cc - b) > 0 else Vector((e.y, -e.x)))((q - p).normalized()) for p, q in ((a, b), (b, c_))]; J.append(b + (n1 + n2) / (1 + n1.dot(n2)) * 1.9)
        f['J'] = [tuple(p.lerp(q, i / n)) for p, q in zip(J, J[1:] + J[:1]) for n in [max(1, round((q - p).length / 22))] for i in range(n)]; linee.append((f['J'], True))
    for A in _CAMP['aie']:   # maglia fitta sotto gli edifici e lungo i sentieri
        no = [(b - a).normalized() for a, b in zip(A['sentiero'], A['sentiero'][1:])]
        pts += [tuple(p + Vector((-n.y, n.x)) * s) for p, n in zip(A['sentiero'], no) for s in (-3.2, -1.5, 0.0, 1.5, 3.2) if (p - A['c']).length > 12]
        pts += [(A['c'].x + math.cos(6.2832 * i / n + d) * d, A['c'].y + math.sin(6.2832 * i / n + d) * d) for d, n in ((0, 1), (4, 6), (8, 12), (12, 18), (16.5, 22), (21, 26), (26, 26), (31, 26), (37, 26), (44, 26)) for i in range(n) if abs(_vicino_strade(A['c'].x + math.cos(6.2832 * i / n + d) * d, A['c'].y + math.sin(6.2832 * i / n + d) * d)[0]) > SEMI + 1.2]
    for Q, chiusa in linee:
        b0 = len(pts); pts += Q; lati += [(b0 + i, b0 + i + 1) for i in range(len(Q) - 1)] + ([(b0 + len(Q) - 1, b0)] if chiusa else [])
    kd = KDTree(len(pts))
    for i, p in enumerate(pts): kd.insert((*p, 0.0), i)
    kd.balance()
    for d in (3, 8, 14, 21, 29, 38, 47, 57, 68, 80, 93, 108, 124, 142, 162, 184, 208, 235, 265, 298, 335, 376, 422, 474, 532, 598, 672, 756, 850, 960, 1090, 1240, 1420, 1650, 1950, 2400):
        passo = max(6.0, d * 0.13); R = 105 + d; n = max(24, int(2 * math.pi * R / passo)); f0 = rng.random()
        for i in range(n):
            a = 2 * math.pi * (i + f0) / n; fine = d >= 2400; r = bordo_a(a) + d * (1 if fine else rng.uniform(0.98, 1.02)); p = c + Vector((math.cos(a), math.sin(a))) * r
            if kd.find((p.x, p.y, 0.0))[2] > min(passo * 0.45, 9.0) and abs(_vicino_strade(p.x, p.y)[0]) > SEMI + 1.2:
                pts.append(tuple(p))
    vco, _, facce, *_ = delaunay_2d_cdt([Vector(p) for p in pts], lati, [], 0, 1e-5)
    bm = nuovo_bm(); V = [bm.verts.new((v.x, v.y, quota_campagna(v.x, v.y))) for v in vco]
    tin = bm.loops.layers.float_color.new('Tinta'); cam = bm.loops.layers.float_color.new('campo'); sol = bm.loops.layers.float_vector.new('solco'); stl = bm.loops.layers.float.new('strada'); uv = bm.loops.layers.uv.verify()
    memo = {}
    campi = [(min(p.x for p in f['P']), max(p.x for p in f['P']), min(p.y for p in f['P']), max(p.y for p in f['P']), f) for f in _CAMP['campi']]
    for t in facce:
        q = sum((vco[i] for i in t), Vector((0, 0))) / len(t)
        if dentro_poligono(tuple(q), [tuple(p) for p in bordo]):
            continue
        f = bm.faces.new([V[i] for i in t]); f.smooth = True
        campo = next((k for (x0, x1, y0, y1, k) in campi if x0 <= q.x <= x1 and y0 <= q.y <= y1 and dentro_poligono(tuple(q), [tuple(p) for p in k['P']])), None)
        for l in f.loops:
            v = l.vert
            if v not in memo:
                x, y = v.co.xy; d = dist_mura((x, y)); lat = _scosto_terra(x, y); tono = _tono_prato(x, y, d)
                bosco = _passo_liscio(0.05, 0.32, _rumore(x, y, 210, 21) + 0.0009 * max(0, d - 300)) * _passo_liscio(260, 430, d)   # boschi lontani
                tono = [a + (b / m - a) * bosco * 0.85 for a, b, m in zip(tono, CAMPAGNA['bosco'], PRATO_MEDIO)]
                memo[v] = (tono, min(9.0, abs(lat)))   # senza segno: fra due strade non passa per lo zero
            tono, lat = memo[v]; l[uv].uv = v.co.xy; l[stl] = lat if campo is None else 9.0; l[tin] = (*tono, 1.0); l[sol] = (0.0, 0.0, 0.0); l[cam] = (0.0, 0.0, 0.0, 0.0)
            if campo is not None:
                a, tex, forza = COLTURE[campo['tipo']]; P = campo['P']; dl = min(abs((v.co.xy - p).cross(q - p)) / (q - p).length for p, q in zip(P, P[1:] + P[:1]))
                l[cam] = (*[k * campo['tono'] for k in a], min(1.0, dl / 1.85)); l[sol] = (v.co.xy.dot(campo['v']), forza, 0.0)
    for v in [v for v in bm.verts if not v.link_faces]: bm.verts.remove(v)
    in_su(bm)
    _CAMP['bvh'] = BVHTree.FromBMesh(bm); ob = oggetto("Campagna", bm, ['campagna'], coll, ricalcola=False)
    print("Campagna: facce", len(ob.data.polygons), "strisce coltivate", len(_CAMP['campi']))
    return ob

def _contesto_isolato(seme):
    """Per usare fuori dalle mura le funzioni delle case del borgo senza toccarlo: numeri casuali propri e registri
    (aperture, cantonali, zone libere...) rimessi com'erano alla fine. Restituisce la funzione che ripristina."""
    st, sd = RNG.getstate(), RNG_D.getstate(); RNG.seed(seme); RNG_D.seed(seme + 1)
    reg = [APERTURE, INFO_AP, CANTONALI, VICINO_CANTONALE, ZONE_LIBERE, INGRESSI, INGRESSI_VICINI, FACCIATE, BOTTEGHE, PORTA_EDIFICIO, PALAZZI, BALCONI]
    copie = [type(r)(r) for r in reg]
    def ripristina():
        for r, c in zip(reg, copie):
            r.clear(); r.extend(c) if isinstance(r, list) else r.update(c)
        RNG.setstate(st); RNG_D.setstate(sd)
    return ripristina

def fienile(det, W, D, H, M):
    """Fienile di campagna: zoccolo e pilastri in pietra, pareti di tavole, portone a due ante, apertura del fieno nel
    timpano, tetto di paglia come nel borgo. Facciata a y = 0 verso -y. Restituisce la mezza larghezza del portone."""
    pm, tv, lg = I['pietra_muro'], I['tavole'], I['legno_travi']; xm = W / 2; a = 1.35; hp = 2.75; n0 = len(det.verts)
    for (L, F) in facce_casa(W, D):
        fr = F == facce_casa(W, D)[0][1]
        for (x0, x1) in (((0.0, xm - a - 0.18), (xm + a + 0.18, L)) if fr else ((0.0, L),)):
            box(det, (x0, 0.0, 0.0), (x1, 0.38, 0.95), pm, F); box(det, (x0, 0.08, 0.95), (x1, 0.2, H), tv, F)
            box(det, (x0, -0.03, 0.95), (x1, 0.3, 1.03), I['pietra_cornici'], F)
        if fr: box(det, (xm - a - 0.18, 0.08, hp + 0.2), (xm + a + 0.18, 0.2, H), tv, F)
        n = max(2, round(L / 1.7))
        for i in range(1, n):   # montanti
            x = L * i / n
            if not (fr and abs(x - xm) < a + 0.4): box(det, (x - 0.08, 0.0, 1.03), (x + 0.08, 0.09, H), lg, F)
        box(det, (0.0, -0.02, H - 0.2), (L, 0.1, H), lg, F)
    for x, y in ((0, 0), (W, 0), (0, D), (W, D)):   # pilastri d'angolo
        box(det, (x - 0.32, y - 0.32, 0.0), (x + 0.32, y + 0.32, H - 0.2), pm)
    zr = tetto_fronte(det, W, 0.0, D, H, math.radians(47), 'paglia', True)
    for y0, y1 in ((0.05, 0.17), (D - 0.17, D - 0.05)):   # timpani di tavole
        prism(det, [(0, H), (W, H), (xm, zr)], y0, y1, tv, 'y')
    zf = H + 0.55; hf = min(1.5, (zr - H) * 0.42)   # apertura del fieno: telaio e fieno che la riempie
    for (x0, x1, z0, z1) in ((xm - 0.85, xm - 0.7, zf - 0.12, zf + hf), (xm + 0.7, xm + 0.85, zf - 0.12, zf + hf), (xm - 0.95, xm + 0.95, zf + hf, zf + hf + 0.15), (xm - 0.95, xm + 0.95, zf - 0.26, zf - 0.12)):
        box(det, (x0, -0.12, z0), (x1, 0.06, z1), lg)
    box(det, (xm - 0.7, 0.02, zf - 0.12), (xm + 0.7, 0.045, zf + hf), I['interno_buio'])
    box(det, (xm - a, 0.1, 0.0), (xm + a, 0.13, hp + 0.1), I['interno_buio'])   # dietro le ante: niente fessure sul prato
    for s in (-1, 1):   # due ante di assi con bandelle, telaio
        x0, x1 = sorted((xm + s * 0.015, xm + s * a)); box(det, (x0, 0.02, 0.03), (x1, 0.09, hp), I['assi'])
        for z in (0.45, 1.35, 2.25): box(det, (x0 + 0.04, -0.03, z), (x1 - 0.04, 0.02, z + 0.13), I['assi'])
        for z in (0.49, 2.29): box(det, (min(xm + s * 0.45, xm + s * a), -0.045, z), (max(xm + s * 0.45, xm + s * a), -0.03, z + 0.05), I['ferro'])
        x0, x1 = sorted((xm + s * a, xm + s * (a + 0.18))); box(det, (x0, -0.06, 0.0), (x1, 0.2, hp + 0.2), lg)
    box(det, (xm - a - 0.18, -0.06, hp), (xm + a + 0.18, 0.2, hp + 0.2), lg)
    det.verts.ensure_lookup_table(); bmesh.ops.transform(det, matrix=M, verts=det.verts[n0:])
    return a

def steccato_c(det, punti, rng, M):
    """Staccionata di pali spaccati e due stanghe, un po' irregolare."""
    for a, b in zip(punti, punti[1:]):
        a, b = Vector((*a, 0)), Vector((*b, 0)); L = (b - a).length; n = max(1, round(L / 1.9)); R = M @ T(*a) @ RZ(math.atan2(b.y - a.y, b.x - a.x))
        for i in range(n + 1):
            x = L * i / n; box(det, (x - 0.06, -0.055, -0.35), (x + 0.06, 0.055, 1.12 + rng.uniform(-0.06, 0.1)), I['legno_grezzo'], R @ T(0, rng.uniform(-.03, .03), 0) @ RY(rng.uniform(-.03, .03)))
        for z in (0.48, 0.92):
            for i in range(n):
                z0, z1 = z + rng.uniform(-.04, .04), z + rng.uniform(-.04, .04); x0, x1 = L * i / n - 0.12, L * (i + 1) / n + 0.12
                prism(det, [(x0, z0), (x1, z1), (x1, z1 + 0.09), (x0, z0 + 0.09)], 0.05, 0.1, I['legno_grezzo'], 'y', R)

def base_muri(coll):
    """Punto 8, la base dei muri: mappa per il sito (BASE_MURI) e pochi oggetti veri - ciuffi d'erba negli angoli, nei vicoli
    e dietro le case, foglie secche, sassolini - in un oggetto solo, 'Campagna_base_muri'. Quasi niente nelle vie, niente
    davanti alle porte. Numeri casuali propri, da chiamare per ultima: il borgo non cambia."""
    B = BASE_MURI; p = B['passo']; G = _GrigliaLeggera(margine=9.0, passo=p); ny, nx = G.ny, G.nx; R = int(B['raggio'] / p) + 1
    muro = _separatori(G, BASE_MATERIALI, (0.12, 0.35)).reshape(ny, nx); chiuso = muro | _separatori(G).reshape(ny, nx)
    # le porte del borgo: la facciata tagliata cosi' in basso risulta chiusa, si riapre l'arco (mezza larghezza come in porta())
    for g in calcola_porte():
        X, Y = np.meshgrid(G.x0 + (np.arange(nx) + 0.5) * p - g['punto'].x, G.y0 + (np.arange(ny) + 0.5) * p - g['punto'].y); a = g['ang']
        s, e = X * math.cos(a) + Y * math.sin(a), Y * math.cos(a) - X * math.sin(a); m = (abs(s) < (2.3 if g['stile'] == 'grande' else 1.9) - 0.1) & (abs(e) < 5.0); muro[m] = False; chiuso[m] = False
    # distanza dal muro piu' vicino e verso (in celle)
    d = np.full((ny, nx), 99.0, np.float32); ox = np.zeros((ny, nx), np.int8); oy = np.zeros((ny, nx), np.int8)
    for q, i, j in sorted((math.hypot(i, j), i, j) for i in range(-R, R + 1) for j in range(-R, R + 1)):
        if q * p > B['raggio'] + p: break
        a = np.zeros_like(muro); a[max(0, j):ny + min(0, j), max(0, i):nx + min(0, i)] = muro[max(0, -j):ny + min(0, -j), max(0, -i):nx + min(0, -i)]
        n_ = a & (d > 90); d[n_] = q * p; ox[n_] = -i; oy[n_] = -j
    # all'aperto: tutto quello che si raggiunge dalla piazza senza passare muri, porte e facciate
    fuori = np.zeros((ny, nx), bool); fuori[int((-6.0 - G.y0) / p), int((0.0 - G.x0) / p)] = True; fuori[2, 2] = True; prima = 0   # le porte del borgo sono chiuse: si parte anche da fuori
    seg = [np.cumsum(np.c_[np.ones((n, 1), bool), m[:, 1:] != m[:, :-1]].ravel()).reshape(m.shape) for m, n in ((chiuso, ny), (chiuso.T, nx))]
    while fuori.sum() != prima:
        prima = fuori.sum()
        for asse in (0, 1):
            f, s, c = (fuori, seg[0], chiuso) if asse == 0 else (fuori.T, seg[1], chiuso.T)
            t = np.zeros(s.max() + 1, bool); t[s[f]] = True; r = t[s] & ~c; fuori = r if asse == 0 else r.T
    # forza: zona, vie, mura, porte
    X, Y = np.meshgrid(G.x0 + (np.arange(nx) + 0.5) * p, G.y0 + (np.arange(ny) + 0.5) * p); Q = np.c_[X.ravel(), Y.ravel()]
    dentro = lambda P: _dentro_poligoni(Q, [np.asarray(P, float)])[0].reshape(ny, nx)
    F = np.full((ny, nx), B['zone']['misto'], np.float32); luogo = np.full((ny, nx), 'vicoli e retro', object)
    for nome, P in ZONE[::-1]: F[dentro(P)] = B['zone'][nome]
    F = np.minimum(1.0, F * 1.15)
    for nome, larg, punti, _ in STRADE:
        P = fino_alle_mura(punti, 3.0); m = dentro(scosta(P, larg / 2 + 0.5) + scosta(P, -larg / 2 - 0.5)[::-1]); F[m] = np.minimum(F[m] * 0.72, B['vie'].get(nome, 1.0)); luogo[m] = nome
    for nome, (x0, y0, x1, y1) in (('piazza', (-PIAZZA_X - 1, -PIAZZA_Y - 1, PIAZZA_X + 1, PIAZZA_Y + 1)), ('sagrato', tuple(a + b for a, b in zip(SAGRATO, (-0.5, -0.5, 0.5, 0.8))))):
        m = dentro([(x0, y0), (x1, y0), (x1, y1), (x0, y1)]); F[m] = B['vie'][nome]; luogo[m] = nome
    MC = mura_orarie(); asse_ = dentro([tuple(q) for q in MC]); interno = dentro([tuple(q) for q in scosta_chiusa(MC, -3.2)]); esterno = ~dentro([tuple(q) for q in scosta_chiusa(MC, 4.0)])
    vie = np.isin(luogo, [s[0] for s in STRADE] + ['piazza', 'sagrato'])
    m = asse_ & ~interno; F[m] = B['mura'][0]; luogo[m & ~vie] = 'sotto le mura'; F[~asse_] = B['mura'][1]; luogo[~asse_] = 'fuori'
    for asse in (0, 1):   # passaggi sfumati fra una zona e l'altra (media su 1,75 m)
        c = np.cumsum(np.pad(F, [(4, 3) if a == asse else (0, 0) for a in (0, 1)], 'edge'), axis=asse, dtype=np.float64); n = F.shape[asse]
        F = ((np.take(c, range(7, n + 7), asse) - np.take(c, range(0, n), asse)) / 7).astype(np.float32)
    porta = np.zeros((ny, nx), bool)
    for (_, _, _, P0, t_, n_, hw) in ZONE_LIBERE:
        i0, i1, j0, j1 = [int(v) for v in ((P0.x - 3 - G.x0) / p, (P0.x + 3 - G.x0) / p, (P0.y - 3 - G.y0) / p, (P0.y + 3 - G.y0) / p)]; w = (slice(max(0, j0), j1), slice(max(0, i0), i1))
        s = (X[w] - P0.x) * t_.x + (Y[w] - P0.y) * t_.y; e = (X[w] - P0.x) * n_.x + (Y[w] - P0.y) * n_.y; porta[w] |= (abs(s) < hw + 0.3) & (e > -0.3) & (e < 1.7)
    F = np.where(porta, F * B['porta'], F)
    F = np.where(_dilata(fuori, 2.3), F, 0)   # nelle stanze niente fascia
    # oggetti: solo all'aperto, dentro le mura, a filo del muro (ne' orti ne' giardini, che hanno le loro piante)
    V, T_ = [], []
    for o in bpy.context.scene.objects:
        if o.type == 'MESH' and o.name.startswith(('Selciato', 'Strada_di_ronda', 'Vicoli_e_cortili', 'Vicoli_terra', 'Cordoli')):
            n0 = len(V); Mw = o.matrix_world; V += [Mw @ v.co for v in o.data.vertices]; T_ += [tuple(n0 + i for i in f.vertices) for f in o.data.polygons]
    terra = BVHTree.FromPolygons(V, T_); rng = random.Random(SEED + 77); posti = []; conta = {}
    battenti = _dilata(_separatori(G, ('assi', 'imposte_rosse', 'imposte_verdi', 'imposte_blu'), (0.12, 0.35)).reshape(ny, nx), 0.7 / p)   # anche rimesse e porte sul retro: li' si passa
    J, I_ = np.nonzero(fuori & asse_ & ~porta & ~battenti & (d > 0.05) & (d < 0.8) & (F > 0.1))
    for j, i in zip(J.tolist(), I_.tolist()):
        dm = float(d[j, i]); f = float(F[j, i]); lu = luogo[j, i]; via = bool(vie[j, i]); u = (ox[j, i] * p / dm, oy[j, i] * p / dm); x, y = float(X[j, i]), float(Y[j, i])
        # angolo rientrante: c'e' un muro anche di lato
        ang = any(muro[min(ny - 1, max(0, round(j + s * u[0] * k))), min(nx - 1, max(0, round(i - s * u[1] * k)))] for s in (-1, 1) for k in (1, 2, 3))
        # a macchie irregolari, non in fila lungo il muro
        mac = max(0.0, 0.2 + 1.6 * _rumore(x, y, 3.0, 51)) * max(0.0, 0.35 + 2.6 * _rumore(x, y, 0.9, 53)) * (2.1 if ang else 0.75) * f ** 1.4 * p * p
        for tipo, q, dmax in (('ciuffo', B['ciuffi'] * (0.1 if via else 1.0), 0.42), ('foglie', B['foglie'] * (0.14 if via else 1.0), 0.7), ('sassi', B['sassi'] * (0.12 if via else 1.0), 0.8)):
            r1, r2, r3, r4, r5, r6 = [rng.random() for _ in range(6)]
            if dm > dmax or r1 > mac * q * (3.0 if tipo == 'ciuffo' else 2.0): continue
            avanti = dm - (0.06 + 0.26 * r2 ** 1.5 if tipo == 'ciuffo' else 0.32 + 0.3 * r2); xx, yy = x + u[0] * avanti + (r3 - .5) * p * abs(u[1]), y + u[1] * avanti + (r3 - .5) * p * abs(u[0])
            h = terra.ray_cast(Vector((xx, yy, 0.6)), Vector((0, 0, -1)))[0]
            if h is None: continue
            t = _tono_prato(xx, yy, 40.0)
            if tipo == 'ciuffo': r4 *= r4 ** 0.7; s = 0.13 + 0.36 * r4 * (1.2 if ang else 0.9); posti.append((xx, yy, h.z - 0.01, r5 * 6.283, s, (0.07 + 0.2 * r4 + 0.09 * r6) * (1.15 if ang else 0.9), 0 if r4 < 0.6 else 1, *[c * k for c, k in zip(t, (0.98, 0.8, 0.8))]))
            else: s = 0.34 + 0.3 * r4; posti.append((xx, yy, h.z + 0.006, r5 * 6.283, s, 1.0, (2 if tipo == 'foglie' else 4) + int(r6 * 2), *(0.8 + 0.3 * r3,) * 3))
            k_ = conta.setdefault(lu, {}); k_[tipo] = k_.get(tipo, 0) + 1
    # in Blender: tre piani incrociati per ciuffo, tre chiazze a terra girate per foglie e sassi (come nel sito)
    bm = nuovo_bm(); uv = bm.loops.layers.uv.verify(); tex = os.path.join(MODELLI, 'campagna', 'textures'); nomi = []
    for m_, file in (('base_ciuffo_0', 'ciuffo_0'), ('base_ciuffo_1', 'ciuffo_1'), ('base_foglie', 'base_foglie')):
        nomi.append(m_)
        if m_ in MAT: continue
        _, nt, b, _ = nuovo_mat(m_); t = _n(nt, 'ShaderNodeTexImage', 300, 0); t.image = bpy.data.images.load(os.path.join(tex, file + '.png')); nt.links.new(t.outputs['Color'], b.inputs['Base Color']); nt.links.new(t.outputs['Alpha'], b.inputs['Alpha']); b.inputs['Roughness'].default_value = 0.95
    for (x, y, z, rot, s, h, k, *_c) in posti:
        for a in range(3):
            if k < 2: c_, s_ = math.cos(rot + a * math.pi / 3) * s / 2, math.sin(rot + a * math.pi / 3) * s / 2; P = [(x - c_, y - s_, z), (x + c_, y + s_, z), (x + c_, y + s_, z + h), (x - c_, y - s_, z + h)]; U = [(0, 0), (1, 0), (1, 1), (0, 1)]
            else:
                g_ = rot + a * 2.1; e = (math.cos(g_) * s / 2, math.sin(g_) * s / 2); c = (x + math.cos(g_ * 1.7) * s * 0.3 * (a > 0), y + math.sin(g_ * 1.7) * s * 0.3 * (a > 0), z + 0.002 * a); u0, v0 = ((k - 2) % 2) * .5, ((k - 2) // 2) * .5
                P = [(c[0] + e[0] * q[0] - e[1] * q[1], c[1] + e[1] * q[0] + e[0] * q[1], c[2]) for q in ((-1, -1), (1, -1), (1, 1), (-1, 1))]; U = [(u0, v0), (u0 + .5, v0), (u0 + .5, v0 + .5), (u0, v0 + .5)]
            f = bm.faces.new([bm.verts.new(q) for q in P]); f.material_index = min(k, 2)
            for l, q in zip(f.loops, U): l[uv].uv = q
    ob = oggetto("Campagna_base_muri", bm, nomi, coll, ricalcola=False)
    ob['posti'] = [float(v) for q in posti for v in q]; ob['davanti'] = [float(v) for z in ZONE_LIBERE for v in (z[3].x, z[3].y, z[4].x, z[4].y, z[5].x, z[5].y, z[6])]
    px = np.zeros((ny, nx, 4), np.float32); px[..., 0] = np.clip(1 - d / B['raggio'], 0, 1); px[..., 1] = F; px[..., 3] = 1
    im = bpy.data.images.new('base_muri_mappa', nx, ny, alpha=False); im.colorspace_settings.name = 'Non-Color'; im.pixels.foreach_set(px.ravel()); im.pack(); im.use_fake_user = True
    ob['mappa'] = [G.x0, G.y0, nx * p, ny * p]
    print("Base dei muri: mappa", nx, "x", ny, "-", len(posti), "fra ciuffi, foglie e sassi:", {k: v for k, v in sorted(conta.items())}); return ob

def casali(coll):
    """I due poderi fuori dalle porte, con le stesse funzioni e gli stessi materiali delle case del borgo: casa, stalla,
    fienile, legnaia e staccionata attorno a un'aia spianata, disposti come in PODERI. A est carretto e abbeveratoio, a sud
    il pozzo, le botti e il ceppo per la legna. Da chiamare per ultima."""
    fine = _contesto_isolato(SEED + 73); rng = random.Random(SEED + 75)
    try:
        for k, (A, stile, muri) in enumerate(zip(_CAMP['aie'], ('intonaco', 'intonaco'), (dict(tetto='coppi'), dict(tetto='coppi_vecchi')))):
            RNG.seed(SEED + (73, 91)[k])
            C = T(A['c'].x, A['c'].y, A['z']) @ RZ(math.radians(A['ang'])); parti = []; ZONE_LIBERE.clear(); porte = []; impronta = []
            for nome, W, D, n, x, y, giro, lati, porta in A['pianta']['case']:
                st = stile if nome == 'casa' else 'pietra'
                RNG.seed(SEED + 73 + 18 * k + (9 if nome == 'stalla' else 0)); M = C @ T(x, y, 0) @ RZ(math.radians(giro)); parti.append(edificio(f"Casale_{k}_{nome}", W, D, n, st, 'lato', M, coll, lati=lati, Z=dict(muri, palazzo=False), porta=porta))
                impronta += [M @ Vector((a, b, 0)) for a in (0, W / 2, W) for b in (0, D / 2, D)]
            porte = [[*z[3], z[6]] for z in ZONE_LIBERE if z[1] == 'porta']
            det = nuovo_bm(); xf, yf, gf = A['pianta']['fienile']; MF = C @ T(xf, yf, 0) @ RZ(math.radians(gf)); a = fienile(det, 8.4, 6.6, 3.3, MF)
            impronta += [MF @ Vector((p, q, 0)) for p in (0, 4.2, 8.4) for q in (0, 3.3, 6.6)]; porte.append([*(MF @ Vector((4.2, 0, 0))), a])
            tettoia(det, 5.0, 1.9, C @ T(*A['pianta']['legnaia'], 0) @ RZ(math.pi / 2))      # legnaia contro il fianco della stalla
            if k:
                vera_e_castello(det, C @ T(-7.2, -2.2, 0) @ RZ(0.35), vasca=True)
                for x, y in ((-0.75, 6.12), (-0.05, 6.05)): botte(det, x, y, I['legno_grezzo'], I['ferro'], C)
                lathe(det, [(0.34, -0.05), (0.31, 0.12), (0.3, 0.5)], 14, I['legno_grezzo'], C @ T(5.5, 5.7, 0))   # ceppo e legna spaccata
                for i in range(7): prism(det, [(-0.08, 0.0), (0.09, 0.0), (0.0, 0.13)], -0.2, 0.2, I['legno_grezzo'], 'x', C @ T(5.4 + rng.uniform(-0.6, 0.5), 4.9 + rng.uniform(-0.35, 0.2), 0) @ RZ(rng.uniform(0, 3.1)))
            else: carretto(det, C @ T(-6.6, -2.6, 0) @ RZ(0.5))
            Ma = C @ T(7.9, 4.4, 0) @ RZ(0.12)                                            # abbeveratoio di pietra
            for (p, q) in () if k else (((-0.9, -0.35, 0), (0.9, -0.23, 0.55)), ((-0.9, 0.23, 0), (0.9, 0.35, 0.55)), ((-0.9, -0.23, 0), (-0.78, 0.23, 0.55)), ((0.78, -0.23, 0), (0.9, 0.23, 0.55))): box(det, p, q, I['pietra_cornici'], Ma)
            if not k: box(det, (-0.78, -0.23, 0.3), (0.78, 0.23, 0.44), I['acqua'], Ma)
            for st_ in A['pianta']['steccati']: steccato_c(det, st_, rng, C)
            d = oggetto(f"Casale_{k}_det", det, MB, coll); uv_finale(d); parti.append(d)
            for o in parti:
                for mo in list(o.modifiers): o.modifiers.remove(mo)
                o.data.transform(o.matrix_world); o.matrix_world = Matrix.Identity(4)
            ob = unisci(parti, f"Campagna_casale_{k}"); S = min(_CAMP['strade'], key=lambda S: (S['kd'].find((*A['c'], 0))[2])); fin = S['kd'].find((*A['sentiero'][0], 0))[1]
            via = [S['punto'] - S['dir'] * 6.0] + [p for p in S['asse'][:fin + 1:3]] + A['sentiero'] + [A['c']]; ob['percorso'] = [v for p in via for v in p]; ob['centro'] = [A['c'].x, A['c'].y, float(A['ang'])]   # per il controllo a piedi
            ob['porte'] = [v for p in porte for v in p]; ob['impronta'] = [v for p in impronta for v in p]
            print(f"Casale {k}: facce {len(ob.data.polygons)}, porte {len(porte)}, quota {A['z']:.2f}")
    finally:
        fine()

def pagliai(coll):
    """Pagliai tondi attorno allo stollo: fianco che si gonfia e ricade, contorno irregolare, ciocche di paglia che
    sporgono (pagliaio_fili, con trasparenza) e paglia sparsa alla base, appoggiata al terreno vero."""
    rng = random.Random(SEED + 76); bm = nuovo_bm(); uv = bm.loops.layers.uv.verify(); tex = os.path.join(MODELLI, 'campagna', 'textures')
    for m in ('pagliaio', 'pagliaio_fili'):
        if m in MAT: continue
        _, nt, b, _ = nuovo_mat(m); t = _n(nt, 'ShaderNodeTexImage', 300, 0); t.image = bpy.data.images.load(os.path.join(tex, m + '_diff.png')); nt.links.new(t.outputs['Color'], b.inputs['Base Color']); b.inputs['Roughness'].default_value = 0.9
        if m.endswith('fili'): nt.links.new(t.outputs['Alpha'], b.inputs['Alpha'])
    def quad(P, Q, mi):
        f = bm.faces.new([bm.verts.new(p) for p in P]); f.material_index = mi; f.smooth = True
        for l, q in zip(f.loops, Q): l[uv].uv = q
    posti = []
    for f in _CAMP['campi']:
        if f['tipo'] == 'stoppia':
            c = sum(f['P'], Vector((0, 0))) / 4
            for s in (-0.32, 0.02, 0.34):
                if rng.random() < 0.6: posti.append(c + f['u'] * f['W'] * (s + rng.uniform(-0.08, 0.08)))
                else: rng.random()
    for A in _CAMP['aie']:
        M = T(A['c'].x, A['c'].y, 0) @ RZ(math.radians(A['ang'])); posti += [(M @ Vector(p)).xy for p in [(*p_, 0) for p_ in A['pianta']['pagliai']]]
    dati = []; _CAMP['pagliai'] = posti
    for q in posti:
        h = rng.uniform(2.9, 3.9); r = h * rng.uniform(0.43, 0.5); N = 26; s = rng.uniform(0, 99); terra = [suolo_c(q.x + math.cos(a) * r, q.y + math.sin(a) * r) for a in [i * math.pi / 8 for i in range(16)]]; z = min(terra) - 0.06
        prof = [(0.90, 0.0), (0.97, 0.08), (1.0, 0.2), (0.97, 0.34), (0.87, 0.49), (0.71, 0.64), (0.50, 0.78), (0.28, 0.9), (0.12, 0.98), (0.03, 1.03)]
        def P(j, i, out=0.0, dz=0.0):
            R_, H_ = prof[j]; a = 2 * math.pi * (i % N) / N
            g = 1 + 0.07 * mnoise.noise(Vector((math.cos(a) * 1.6 + s, math.sin(a) * 1.6, H_ * 2.2))) + 0.045 * mnoise.noise(Vector((math.cos(a) * 5 + s, math.sin(a) * 5, H_ * 6)))
            rr_ = R_ * r * g + out; return Vector((q.x + math.cos(a) * rr_, q.y + math.sin(a) * rr_, z + H_ * h * (1 + 0.025 * math.sin(a * 2 + s)) + dz))
        V = [[bm.verts.new(P(j, i)) for i in range(N)] for j in range(len(prof))]; giro = max(2, round(2 * math.pi * r / 2.0)); al = [0.0]
        for j in range(1, len(prof)): al.append(al[-1] + math.hypot((prof[j][0] - prof[j - 1][0]) * r, (prof[j][1] - prof[j - 1][1]) * h) / 2.0)
        for j in range(len(prof) - 1):
            for i in range(N):
                f = bm.faces.new((V[j][i], V[j][(i + 1) % N], V[j + 1][(i + 1) % N], V[j + 1][i])); f.smooth = True
                for l, (a, b) in zip(f.loops, ((i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1))): l[uv].uv = (a / N * giro, al[b])
        for _ in range(64):   # ciocche infilate nel fianco: escono, ricadono e nascondono l'attaccatura
            j = rng.randrange(1, 8); i = rng.randrange(N); t = rng.random(); k = rng.uniform(0.3, 0.6); w = 2 if j < 5 else 3 if j < 7 else 5
            a, b = [P(j, i_, -0.05).lerp(P(j + 1, i_, -0.05), t) for i_ in (i, i + w)]; g = Vector((a.x + b.x - 2 * q.x, a.y + b.y - 2 * q.y, 0)).normalized(); o = rng.choice((0, .125, .25, .375)); st_ = rng.uniform(-0.12, 0.12)
            pend_ = max(0.0, (prof[j][0] - prof[j + 1][0]) * r / ((prof[j + 1][1] - prof[j][1]) * h)); giu = g * (k * min(1.2, pend_) + rng.uniform(0.1, 0.2)) - Vector((0, 0, k)) + Vector((-g.y, g.x, 0)) * st_
            if min(a.z, b.z) - k > z + 0.04: quad([a + giu, b + giu, b, a], [(o, 0), (o + .125, 0), (o + .125, 1), (o, 1)], 1)
        for i in range(5):    # ciuffo in cima attorno allo stollo
            a = i * 1.257; e = Vector((math.cos(a), math.sin(a), 0)); w = Vector((-e.y, e.x, 0)) * 0.22; c = Vector((q.x, q.y, z + h * 1.07)); quad([c + e * 0.42 - w - Vector((0, 0, .42)), c + e * 0.42 + w - Vector((0, 0, .42)), c + w * .5, c - w * .5], [(0, 0), (.125, 0), (.125, 1), (0, 1)], 1)
        cu = [(rng.uniform(0, 6.283), rng.uniform(0.35, 0.9)) for _ in range(4)]   # mucchietti: dove la paglia caduta e' piu' fitta e arriva piu' lontano
        for k_ in range(36):   # paglia caduta a terra: chiazze di fili sciolti girate a caso, fitte contro il pagliaio e sempre piu' rade
            if k_ < 18: a = 6.283 * (k_ + rng.random()) / 18; d = rng.uniform(-0.25, 0.12)
            else: a0, am = cu[k_ % 4]; a = a0 + rng.gauss(0, 0.45) if k_ % 3 else rng.uniform(0, 6.283); d = min(1.5, rng.expovariate(1 / 0.4) * (0.6 + am))
            g = rng.uniform(0, 6.283); l = rng.uniform(0.32, 0.5); u = Vector((math.cos(g), math.sin(g))) * l; v = Vector((-u.y, u.x)); c = q + Vector((math.cos(a), math.sin(a))) * (r * 0.95 + d); t0 = rng.choice((0, 0.5))
            Q = [Vector((*p, suolo_c(*p))) for p in (c - u - v, c + u - v, c + u + v, c - u + v)]; su = 0.0   # dove il terreno fa una piega la chiazza piatta si alza quanto basta per non esserne tagliata
            for a_ in (0, .25, .5, .75, 1):
                for b_ in (0, .25, .5, .75, 1):
                    p = Q[0] + (Q[1] - Q[0]) * a_ + (Q[2] - Q[1]) * b_ if b_ <= a_ else Q[0] + (Q[3] - Q[0]) * b_ + (Q[2] - Q[3]) * a_; su = max(su, suolo_c(p.x, p.y) - p.z)
            quad([p + Vector((0, 0, su + 0.008 + 0.0007 * k_)) for p in Q], [(.5, t0), (1, t0), (1, t0 + .5), (.5, t0 + .5)], 1)
        for i in range(6):    # lo stollo
            a, b = i * math.pi / 3, (i + 1) * math.pi / 3; quad([Vector((q.x + math.cos(t) * .045, q.y + math.sin(t) * .045, z + zz)) for t, zz in ((a, h * .95), (b, h * .95), (b, h + .75), (a, h + .75))], [(0, 0), (.1, 0), (.1, 1), (0, 1)], 2)
        dati += [q.x, q.y, r * 0.9, z, h]
    for A in _CAMP['aie']:   # fieno che trabocca dall'apertura del fienile (casali, fienile)
        M = T(A['c'].x, A['c'].y, A['z']) @ RZ(math.radians(A['ang'])) @ T(*A['pianta']['fienile'][:2], 0) @ RZ(math.radians(A['pianta']['fienile'][2])) @ T(4.2, 0.02, 3.3 + 0.43); G = []
        for j in range(6):   # cumulo: mezza cupola appoggiata alla parete
            t = j / 5; G.append([bm.verts.new(M @ Vector((-0.7 + 1.4 * i / 10, -(0.2 + 0.05 * math.sin(i * 2.1)) * math.sin(math.pi * min(1, 0.25 + 0.75 * t)) if j < 5 else 0.0, (0.78 - 0.5 * abs(i / 5 - 1) ** 2.2 + 0.05 * math.sin(i * 1.7)) * t))) for i in range(11)])
        for j in range(5):
            for i in range(10):
                f = bm.faces.new((G[j][i], G[j][i + 1], G[j + 1][i + 1], G[j + 1][i])); f.smooth = True
                for l, (a, b) in zip(f.loops, ((i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1))): l[uv].uv = (a * 0.07, b * 0.08)
        for i in range(12):
            x = -0.62 + 1.24 * i / 11; z0 = rng.uniform(0.1, 0.5) if i % 3 else 0.06; k = rng.uniform(0.3, 0.5); o = (i % 4) * .125
            quad([M @ Vector(p) for p in ((x - 0.17, -0.32, z0 - k), (x + 0.17, -0.32, z0 - k), (x + 0.13, -0.14, z0), (x - 0.13, -0.14, z0))], [(o, 0), (o + .125, 0), (o + .125, 1), (o, 1)], 1)
    ob = oggetto("Campagna_pagliai", bm, ['pagliaio', 'pagliaio_fili', 'legno_grezzo'], coll, ricalcola=False); ob['pagliai'] = dati
    print("Pagliai:", len(posti), "facce", len(ob.data.polygons)); return ob

def carica_alberi_campagna():
    """Collezioni degli alberi creati da strumenti\\crea_alberi.py (e i ciuffi d'erba), fuori dalla vista della scena."""
    f = os.path.join(MODELLI, 'campagna', 'campagna_cache.blend')
    if not os.path.isfile(f):
        print("Alberi della campagna mancanti: eseguire strumenti\\crea_alberi.py"); return {}
    with bpy.data.libraries.load(f) as (src, dst):
        dst.collections = list(src.collections)
    base = collezione("_Modelli_campagna"); out = {}
    for c in dst.collections:
        base.children.link(c); out[c.name] = c
    lc = bpy.context.view_layer.layer_collection.children.get(base.name)
    if lc: lc.exclude = True
    return out

# alberi dentro le mura: specie, scale provate (dalla piu' grande) e distanza minima fra chioma e case (m)
ALBERI_BORGO = dict(querciab=dict(scale=(1.12, 1.06, 1.0, 0.94, 0.88, 0.82, 0.76, 0.7), aria=0.3), melob=dict(scale=(1.2, 1.13, 1.06, 0.99, 0.92, 0.85, 0.78, 0.7), aria=0.2),
                    biancospino=dict(scale=(1.2, 1.1, 1.0, 0.9, 0.8), aria=0.1))
AIUOLA = dict(querciab=0.95, melob=0.62, biancospino=0.6, passo=1.0)   # raggio (m) dell'aiuola; passo = quanto resta libero fino al muro
def aiuola(bt, bs, p, sp, s, alb, z, coll):
    """Aiuola di terra attorno a un tronco che sta sul selciato: terra un po' a monte, bordo di pietre irregolari basse
    (si scavalcano camminando) e qualche ciuffo d'erba. Niente sull'erba dei giardini."""
    sc = bpy.context.scene; dg = _DG_PIANTE[0]; g = random.Random('aiuola %.2f %.2f' % (p.x, p.y))
    def suolo(x, y):
        o = Vector((x, y, z + 0.5))
        for _ in range(6):
            ok, h, n, i, ob, _m = sc.ray_cast(dg, o, Vector((0, 0, -1)), distance=1.2)
            if not ok: return None, ''
            if ob.name.startswith(P_SUOLO): me = ob.evaluated_get(dg).data; return h.z, ob.material_slots[me.polygons[i].material_index].material.name
            o = h - Vector((0, 0, 0.002))
        return None, ''
    sotto = [suolo(p.x + 0.45 * math.cos(k * 0.785), p.y + 0.45 * math.sin(k * 0.785)) for k in range(8)]
    if sum(m.startswith(('selciato', 'lastricato', 'pietra')) for _, m in sotto) < 5: return None
    libero = min((alb.ray_cast(Vector((p.x, p.y, z + h)), Vector((math.cos(k * 0.3927), math.sin(k * 0.3927), 0)), 4.0)[3] or 4.0) for k in range(16) for h in (0.15, 0.5))
    r = max(0.42, min(AIUOLA[sp] * (0.9 + 0.1 * s) * g.uniform(0.94, 1.06), libero - AIUOLA['passo'])); n = max(9, round(2 * math.pi * r / 0.21)); f1, f2 = g.uniform(0, 6.28), g.uniform(0, 6.28)
    R = lambda a: r * (1 + 0.07 * math.sin(2 * a + f1) + 0.05 * math.sin(3 * a + f2))
    q = lambda a, k: Vector((p.x + R(a) * k * math.cos(a), p.y + R(a) * k * math.sin(a), 0))
    H = lambda v: (lambda t: z if t is None else t)(suolo(v.x, v.y)[0])
    # terra: tre giri, piu' alta verso il tronco, mossa
    c = bt.verts.new((p.x, p.y, z + 0.10)); prima = None; m = 20
    for k, su in ((0.45, 0.085), (0.75, 0.06), (0.99, 0.03)):
        giro = []
        for i in range(m): v = q(i * 2 * math.pi / m, k); v.z = H(v) + su + g.uniform(-0.012, 0.012); giro.append(bt.verts.new(v))
        for i in range(m): j = (i + 1) % m; f = bt.faces.new((c, giro[i], giro[j]) if prima is None else (prima[i], giro[i], giro[j], prima[j])); f.smooth = True
        prima = giro
    # pietre: lunghezze diverse, facce storte, qualcuna affondata; una su dodici manca
    larg = [g.uniform(0.7, 1.35) for _ in range(n)]; tot = sum(larg); a = g.uniform(0, 6.28)
    for w in larg:
        da = 2 * math.pi * w / tot; am = a + da / 2; a += da
        if g.random() < 0.08: continue
        v = q(am, 1.0); b = H(v); L = R(am) * da * 0.5 * g.uniform(0.86, 0.97); D = g.uniform(0.055, 0.085); h = g.uniform(0.055, 0.115); Mp = T(v.x, v.y, b) @ RZ(am + math.pi / 2 + g.uniform(-0.1, 0.1)) @ RX(g.uniform(-0.09, 0.09)); P = []
        for x, y in ((-1, -.5), (-.55, -1), (.5, -1), (1, -.45), (1, .5), (.55, 1), (-.5, 1), (-1, .55)): P.append((x * L * g.uniform(0.9, 1.0), y * D * g.uniform(0.85, 1.1)))
        A = [bs.verts.new(Mp @ Vector((x, y, -0.05))) for x, y in P]; B = [bs.verts.new(Mp @ Vector((x * 1.02, y * 1.02, h * g.uniform(0.6, 0.75)))) for x, y in P]; C = [bs.verts.new(Mp @ Vector((x * 0.8, y * 0.72, h * g.uniform(0.95, 1.05)))) for x, y in P]
        for lo, hi in ((A, B), (B, C)):
            for i in range(8): j = (i + 1) % 8; f = bs.faces.new((lo[i], lo[j], hi[j], hi[i])); f.smooth = lo is B
        cima = bs.verts.new(Mp @ Vector((0, 0, h * 1.06)))
        for i in range(8): f = bs.faces.new((C[i], C[(i + 1) % 8], cima)); f.smooth = True
    for k in range(g.randint(5, 8)):
        v = q(g.uniform(0, 6.28), g.uniform(0.5, 0.9)); e = bpy.data.objects.new('camp_ciuffo', None); nome = 'ciuffo_%d' % g.choice((0, 1, 0, 1, 3)); e.instance_type = 'COLLECTION'; e.instance_collection = _MODELLI_CAMP[nome]; s_ = g.uniform(0.2, 0.36)
        e.matrix_world = T(v.x, v.y, H(v) + 0.02) @ RZ(g.uniform(0, 6.28)) @ Matrix.Diagonal((s_, s_, s_, 1.0)); e.color = (0.85, 0.9, 0.8, 1.0); coll.objects.link(e)
    return r

def piante_borgo(coll):
    """Alberi dentro le mura con le specie della campagna, nei posti segnati da albero(): querce sul sagrato, alberi da
    frutto in giardini e cortili. Per ognuno la scala piu' grande (e il verso, dal suo in poi) con cui nessuna foglia
    tocca una casa: raggi dal tronco alle foglie, su tutta la geometria vicina. La stessa prova con la sagoma che il sito
    disegna da lontano, girata in tutte le direzioni. Nessun numero casuale."""
    x0, y0, x1, y1 = SAGRATO; posti = [(t, p, a) for t, p, a in PIANTE_BORGO if t != 'shrub_02']; n_q = 0; R_ = 7.5
    pezzi = []   # triangoli della scena vicini a un albero, senza i suoli
    for o in bpy.context.scene.objects:
        if o.type != 'MESH' or not len(o.data.polygons) or o.name.startswith(P_SUOLO): continue
        n = len(o.data.vertices); V = np.empty(n * 3, np.float32); o.data.vertices.foreach_get('co', V); Mw = np.array(o.matrix_world); V = V.reshape(-1, 3) @ Mw[:3, :3].T + Mw[:3, 3]; a, b = V.min(0), V.max(0); pezzi.append((o, V, a, b))
    esiti = []; bt, bs = nuovo_bm(), nuovo_bm(); aiuole = []
    for t, p, giro in posti:
        q = np.array(p); vs = []
        for o, V, a, b in pezzi:
            if (q[:2] + R_ < a[:2]).any() or (q[:2] - R_ > b[:2]).any(): continue
            me = o.data; me.calc_loop_triangles(); T3 = np.empty(len(me.loop_triangles) * 3, np.int32); me.loop_triangles.foreach_get('vertices', T3); T3 = T3.reshape(-1, 3); P3 = V[T3]
            ok = (P3[:, :, 0].min(1) < q[0] + R_) & (P3[:, :, 0].max(1) > q[0] - R_) & (P3[:, :, 1].min(1) < q[1] + R_) & (P3[:, :, 1].max(1) > q[1] - R_)
            vs.append(P3[ok].reshape(-1, 3))
        A = np.concatenate(vs) if vs else np.zeros((0, 3)); alb = BVHTree.FromPolygons([Vector(v) for v in A.tolist()], [(i, i + 1, i + 2) for i in range(0, len(A), 3)])
        sagrato = x0 - 1 < p.x < x1 + 1 and y0 - 1 < p.y < y1 + 1; caso = _caso_da_posizione(p)
        cespo = t == 'island_tree_02' and any(a <= p.x <= c and b <= p.y <= d for a, b, c, d in GIARDINI)   # nei giardini stava a 1,7 m da un altro albero: cespuglio
        sp = 'querciab' if sagrato else 'biancospino' if cespo else 'melob'; nome = sp + '_%d' % (n_q % 2); n_q += 1; E = ALBERI_BORGO[sp]
        scale = [v for v in E['scale'] if v <= E['scale'][0] * (0.8 + 0.2 * caso) + 1e-6 or sagrato]   # taglie diverse
        me = next(o for o in _MODELLI_CAMP[nome].objects if 'foglie' in o.name).data; F_ = np.empty(len(me.vertices) * 3, np.float32); me.vertices.foreach_get('co', F_); F_ = F_.reshape(-1, 3); F_ = F_[::max(1, len(F_) // 1400)]
        # suolo sotto il tronco: il punto piu' basso attorno al piede
        r_ = 0.6 if sp == 'querciab' else 0.4; suolo = []
        for k in range(9):
            o_ = Vector((p.x + (r_ * math.cos(k * .785) if k else 0), p.y + (r_ * math.sin(k * .785) if k else 0), 0.45)); h = bpy.context.scene.ray_cast(_DG_PIANTE[0], o_, Vector((0, 0, -1)), distance=1.0)
            if h[0]: suolo.append(h[1].z)
        z = min(suolo) if suolo else 0.0; scelta = None
        def tocca(Q, aria):
            c = 0
            for x, y, h in Q:
                d = Vector((x, y, 0)); L = d.length
                if L > .2 and alb.ray_cast(Vector((p.x, p.y, z + h)), d / L, L + aria)[0]: c += 1
            return c
        for s in scale:
            for k in range(12):
                a = giro + k * math.pi / 6; ca, sa = math.cos(a) * s, math.sin(a) * s
                if tocca([(x * ca - y * sa, x * sa + y * ca, h * s) for x, y, h in F_.tolist()], E['aria']) == 0: scelta = (s, a); break
            if scelta:   # anche la sagoma lontana deve restare fuori dalle case
                S_ = [(x * s, h * s) for x, _, h in F_[::2].tolist()]
                lontano = max(tocca([(x * math.cos(b), x * math.sin(b), h) for x, h in S_], 0.0) for b in (k * math.pi / 10 for k in range(20))) / len(S_)
                if lontano <= 0.002 or s == scale[-1]: break
                scelta = None
        lontano = lontano if scelta else 0
        s, a = scelta or (E['scale'][-1], giro)
        e = bpy.data.objects.new('camp_' + nome, None); e.instance_type = 'COLLECTION'; e.instance_collection = _MODELLI_CAMP[nome]; e['borgo'] = 1
        e.matrix_world = T(p.x, p.y, z - 0.06) @ RZ(a) @ Matrix.Diagonal((s, s, s, 1.0)); coll.objects.link(e); esiti.append((nome, s)); r_a = aiuola(bt, bs, p, sp, s, alb, z, coll)
        if r_a: aiuole.append(r_a)
        print(f"    albero {nome} ({p.x:.1f}; {p.y:.1f}) scala {s:.2f}, suolo {z:.3f}{'' if scelta else ' - CHIOMA NELLE CASE'}, sagoma lontana nelle case {100 * lontano:.0f}%{f', aiuola {r_a:.2f} m' if r_a else ''}")
    uv_finale(oggetto('Aiuole_terra', bt, ['fango'], coll, ricalcola=False)); uv_finale(oggetto('Aiuole_bordi', bs, ['pietra_cornici'], coll, ricalcola=False))
    for M, l in SIEPI:   # foglie vere attorno al nucleo delle siepi
        e = bpy.data.objects.new('camp_siepe_0', None); e.instance_type = 'COLLECTION'; e.instance_collection = _MODELLI_CAMP['siepe_0']; e['borgo'] = 1; e.matrix_world = M @ Matrix.Diagonal((l, 1, 1, 1)); coll.objects.link(e)
    print('Aiuole:', len(aiuole), 'raggi', [round(r, 2) for r in aiuole], '- siepi: moduli', len(SIEPI), 'metri', round(sum(l for _, l in SIEPI), 1)); SIEPI.clear()
    print("Alberi dentro le mura:", len(esiti), {k: sum(1 for n, _ in esiti if n == k) for k in sorted({n for n, _ in esiti})}); PIANTE_BORGO.clear()

_MODELLI_CAMP = {}; _DG_PIANTE = [None]
def alberi_campagna(coll):
    """Alberi a gruppi: boschetti di querce, filari e macchie di pioppi lungo le bassure, frutteti presso i casolari,
    siepi di biancospino fra i campi; ciuffi d'erba e fiori solo lungo le strade e presso i ponti. Davanti a ogni porta
    resta un cono libero, le carreggiate anche."""
    modelli = carica_alberi_campagna(); _MODELLI_CAMP.clear(); _MODELLI_CAMP.update(modelli); rng = random.Random(SEED + 74); messi = []; conta = {}
    griglia = {}; campi = [[tuple(p) for p in f['P']] for f in _CAMP['campi']]
    if not modelli: return
    def libero(p, dist, raggio, nei_campi=False):
        x, y = p; d = dist_mura(p)
        if d < dist or dentro_poligono(p, [tuple(q) for q in mura_orarie()]): return False
        if abs(_vicino_strade(x, y)[0]) < 3.6 + raggio * 0.55: return False
        for S in _CAMP['strade']:   # cono di vista della porta
            v = Vector(p) - S['punto']; lu = v.dot(S['n'])
            if raggio > 1.6 and 0 < lu < 105 and abs(v.dot(Vector((-S['n'].y, S['n'].x)))) < 8.0 + raggio + lu * 0.36: return False
        if not nei_campi and any(dentro_poligono(p, P) for P in campi): return False
        if any((Vector(p) - Vector(c[:2])).length < 23 + raggio for c in CAMPAGNA['casolari']): return False
        if any((Vector(p) - q).length < 3 + raggio for q in _CAMP['pagliai']): return False
        kx, ky = int(x // 12), int(y // 12)
        return all((q - Vector(p)).length > (raggio + r) * 0.62 for i in (-1, 0, 1) for j in (-1, 0, 1) for q, r in griglia.get((kx + i, ky + j), ()))
    PIEDE = dict(quercia=0.75, pioppo=0.5, melo=0.3, biancospino=0.55, ciuffo=0.12)   # raggio di posa (m)
    def metti(nome, p, s, sz=None, raggio=0.0, giu=0.05, tinta=None):
        e = bpy.data.objects.new('camp_' + nome, None); e.instance_type = 'COLLECTION'; e.instance_collection = modelli[nome]
        e.matrix_world = T(p[0], p[1], base_c(p[0], p[1], PIEDE[nome.split('_')[0]] * s, giu)) @ RZ(rng.uniform(0, 2 * math.pi)) @ Matrix.Diagonal((s, s, sz or s, 1.0)); coll.objects.link(e)
        if tinta: e.color = (*tinta, 1.0)
        conta[nome] = conta.get(nome, 0) + 1
        if raggio: griglia.setdefault((int(p[0] // 12), int(p[1] // 12)), []).append((Vector(p), raggio))
    RAGGI = dict(quercia=6.0, pioppo=2.9, melo=2.2, biancospino=1.5)
    def albero_c(sp, p, s, dist=19.0, nei_campi=False):
        r = RAGGI[sp] * s
        if not libero(p, dist + r * 0.5, r, nei_campi): return False
        metti(sp + ('_%d' % rng.randrange(2) if sp != 'melo' else '_0'), p, s, s * rng.uniform(0.92, 1.1), r, 0.08); return True
    for (x, y, rag, n, misto) in CAMPAGNA['boschi']:   # boschetti: piu' fitti al centro, cespugli al margine
        fatti = 0
        for _ in range(n * 6):
            if fatti >= n: break
            a, k = rng.uniform(0, 6.283), rng.random() ** 0.6; p = (x + math.cos(a) * rag * k * 1.25, y + math.sin(a) * rag * k)
            sp = 'pioppo' if rng.random() < misto else 'quercia'; fatti += albero_c(sp, p, rng.uniform(0.72, 1.18))
        for _ in range(n // 2):
            a = rng.uniform(0, 6.283); albero_c('biancospino', (x + math.cos(a) * rag * 1.4, y + math.sin(a) * rag * 1.12), rng.uniform(0.7, 1.3))
    for (x0, y0, x1, y1, n) in CAMPAGNA['pioppi']:   # filari
        for i in range(n):
            t = (i + rng.uniform(-0.25, 0.25)) / max(1, n - 1); albero_c('pioppo', (x0 + (x1 - x0) * t + rng.uniform(-1, 1), y0 + (y1 - y0) * t + rng.uniform(-1, 1)), rng.uniform(0.75, 1.12))
    for (x, y, ang, a, b, passo) in CAMPAGNA['frutteti']:
        u = Vector((math.cos(math.radians(ang)), math.sin(math.radians(ang)))); v = Vector((-u.y, u.x))
        for i in range(a):
            for j in range(b):
                if rng.random() < 0.9: albero_c('melo', tuple(Vector((x, y)) + u * ((i - a / 2) * passo + rng.uniform(-.5, .5)) + v * ((j - b / 2) * passo + rng.uniform(-.5, .5))), rng.uniform(0.82, 1.15))
    for f in _CAMP['campi']:   # siepi: lungo i lati corti e ogni tanto fra una striscia e l'altra, con varchi
        P = f['P']
        for a, b, q in ((P[1], P[2], 0.75), (P[3], P[0], 0.75), (P[2], P[3], 0.3)):
            if rng.random() > q: continue
            L_ = (b - a).length; n = int(L_ / 1.9); t0 = rng.uniform(0, 0.2); t1 = rng.uniform(0.75, 1.0) if L_ > 30 else 1.0; fu = Vector(((b - a).y, -(b - a).x)).normalized() * (1.3 if q > .5 else 0.4)
            for i in range(n):
                t = (i + rng.random() * 0.5) / max(1, n)
                if t0 < t < t1: 
                    p = tuple(a.lerp(b, t) + fu + Vector((rng.uniform(-.4, .4), rng.uniform(-.4, .4))))
                    if libero(p, 40, 0.4, True): metti('biancospino_%d' % rng.randrange(2), p, rng.uniform(0.75, 1.15), None, 0.6, 0.06)
                    if rng.random() < 0.035: albero_c('quercia', p, rng.uniform(0.6, 0.9), 40, True)
    # erba alta e fiori: ai bordi delle carreggiate nei primi 'erba_fino' m e attorno alla testa dei ponti
    for S in _CAMP['strade']:
        A = S['asse']; dmax = CAMPAGNA['erba_fino']
        for _ in range(CAMPAGNA['ciuffi']):
            q = rng.random() ** 1.35 * dmax; i = min(len(A) - 2, int(q / 3.0)); d = (A[i + 1] - A[i]).normalized(); lato = rng.choice((-1, 1))
            off = 2.05 + (rng.expovariate(1 / 0.55) if rng.random() < 0.72 else rng.expovariate(1 / 2.6)) + (rng.uniform(0, 5) if q < 10 and rng.random() < 0.3 else 0)   # fitti sul bordo, radi allontanandosi
            p = A[i].lerp(A[i + 1], rng.random()) + Vector((-d.y, d.x)) * lato * off; fi = _rumore(p.x, p.y, 7, 31); gr = _rumore(p.x, p.y, 3.2, 33)
            if dist_mura(tuple(p)) < 14.3 or gr < -0.28: continue
            fiore = off > 2.6 and rng.random() < 0.34; nome = 'ciuffo_%d' % ((2 if fi < 0.0 else 3 if fi < 0.3 else 4) if fiore else rng.randrange(2)); s = rng.uniform(0.22, 0.46) * (1.0 if off < 4 else 0.8)
            t = _tono_prato(p.x, p.y, dist_mura(tuple(p))); metti(nome, tuple(p), s * 1.5, s * rng.uniform(0.75, 1.1), 0.0, 0.015, t)
    print("Alberi della campagna:", dict(sorted(conta.items())))

# ----------------------------------------------------------------------
#  PIAZZA, FONTANA, MERCATO, OGGETTI
# ----------------------------------------------------------------------
def nastro(bm, punti, hw, z, rng):
    """Striscia lastricata lungo una polilinea, con i bordi leggermente irregolari."""
    sx = [Vector(p) for p in scosta(punti, hw)]; dx = [Vector(p) for p in scosta(punti, -hw)]
    prec = None
    for k in range(len(punti) - 1):
        n = max(1, int((Vector(punti[k + 1]) - Vector(punti[k])).length / 1.2))
        for i in range(0 if k == 0 else 1, n + 1):
            t = i / n
            a = sx[k].lerp(sx[k + 1], t); b = dx[k].lerp(dx[k + 1], t)
            u = (a - b).normalized()
            a = a + u * rng.uniform(-0.08, 0.2); b = b - u * rng.uniform(-0.08, 0.2)
            cur = (bm.verts.new((a.x, a.y, z)), bm.verts.new((b.x, b.y, z)))
            if prec:
                bm.faces.new((prec[1], cur[1], cur[0], prec[0]))
            prec = cur

def anello(bm, A, B, zA, zB, rng=None, jit=0.0, passo=None):
    """Striscia chiusa tra due poligoni con lo stesso numero di vertici; bordo A irregolare se rng."""
    n = len(A); prec = primo = None
    for k in range(n):
        a0, a1, b0, b1 = A[k], A[(k + 1) % n], B[k], B[(k + 1) % n]
        m = max(1, int((a1 - a0).length / passo)) if passo else 1
        for i in range(m):
            a = a0.lerp(a1, i / m); b = b0.lerp(b1, i / m)
            if rng:
                a = a + (a - b).normalized() * rng.uniform(-0.4 * jit, jit)
            cur = (bm.verts.new((a.x, a.y, zA)), bm.verts.new((b.x, b.y, zB)))
            if prec:
                bm.faces.new((prec[0], prec[1], cur[1], cur[0]))
            else:
                primo = cur
            prec = cur
    bm.faces.new((prec[0], prec[1], primo[1], primo[0]))

def in_su(bm):
    for f in bm.faces:
        f.normal_update()
        if f.normal.z < 0:
            f.normal_flip()

def fino_alle_mura(punti, oltre):
    """La polilinea fino al punto in cui attraversa le mura, piu' 'oltre' metri."""
    MC = mura_orarie(); P = [Vector(p) for p in punti]; out = [P[0]]
    for p, q in zip(P, P[1:]):
        for k in range(len(MC)):
            tu = _incrocio(p, q, MC[k], MC[(k + 1) % len(MC)])
            if tu:
                out.append(p.lerp(q, tu[0]) + (q - p).normalized() * oltre)
                return [tuple(v) for v in out]
        out.append(q)
    return [tuple(v) for v in out]

def terreno(coll, porte):
    """Selciato su piazza, sagrato, piazzetta e strade; suolo erboso dentro le mura con la strada di ronda
    in terra battuta; fuori una fascia di terra e il fossato (la campagna la fa campagna())."""
    rng = random.Random(SEED + 1)    # generatore a parte: non altera la sequenza delle case
    MC = mura_orarie()
    bm = nuovo_bm()
    for (x0, y0, x1, y1) in [(-PIAZZA_X - 0.5, -PIAZZA_Y - 0.5, PIAZZA_X + 0.5, PIAZZA_Y + 0.5),
                             SAGRATO[:3] + (SAGRATO[3] + 0.1,), PIAZZETTA_POZZO]:   # sagrato: fin sotto la facciata, che comincia 2,5 cm dentro il lotto (restava una fessura con un altro lastricato)
        bm.faces.new([bm.verts.new((x, y, 0.02)) for (x, y) in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))])
    for k, (nome, larg, punti, _) in enumerate(STRADE):
        nastro(bm, fino_alle_mura(punti, 3.0), larg / 2, 0.021 + 0.001 * k, rng)
    ob = oggetto("Selciato", bm, ['selciato'], coll, ricalcola=False)
    uv_finale(ob)
    # suolo dentro le mura
    bm = nuovo_bm()
    bm.faces.new([bm.verts.new((p.x, p.y, 0.0)) for p in scosta_chiusa(MC, -3.0)])
    in_su(bm); uv_finale(oggetto("Suolo", bm, ['terra_erbosa'], coll, ricalcola=False))
    # strada di ronda (bordo interno dritto, a RONDA_DENTRO dall'asse: linea della carta dei luoghi), sotto le mura e
    # fascia esterna di 1-2 m; rng si consuma come quando il bordo era irregolare (jit 0): strade sterrate invariate
    bm = nuovo_bm()
    est = 3.4 if FOSSATO else 5.0
    anello(bm, scosta_chiusa(MC, -RONDA_DENTRO), scosta_chiusa(MC, est), 0.008, 0.008, rng, 0.0, 1.0)
    in_su(bm); uv_finale(oggetto("Strada_di_ronda", bm, ['terra'], coll, ricalcola=False))
    # fossato (con l'acqua, le sponde a fasce e le canne)
    if FOSSATO:
        fossato(coll, MC, porte, est)
    return ob

def fossato(coll, MC, porte, est):
    """Fossato fuori dalle mura: profilo a trapezio (da est a 6 m scende a -1,4, fondo fino a 11 m, risale a 13,5 m),
    sponde a fasce (erba in alto con il ciglio irregolare, terra, fango negli ultimi SPONDE['fango'] m sopra
    l'acqua e sott'acqua), acqua ferma a FOSSATO_ACQUA (anello piatto, i bordi restano sotto le sponde) e ciuffi di
    canne lungo il bordo dell'acqua. Numeri casuali da generatori propri: la sequenza del borgo non cambia."""
    rng = random.Random(SEED + 41)
    # punti lungo il fossato: per ogni campione j, punto = Q[j] + E[j] * d (d = distanza dall'asse delle mura;
    # scosta_chiusa e' lineare in d, cosi' tutti gli anelli hanno gli stessi campioni)
    P0, P1 = scosta_chiusa(MC, 0.0), scosta_chiusa(MC, 1.0); n = len(P0)
    D = [b - a for a, b in zip(P0, P1)]; base = scosta_chiusa(MC, 8.5)
    Q, E, S, s = [], [], [], 0.0
    for k in range(n):
        lk = (base[(k + 1) % n] - base[k]).length; m = max(1, round(lk / SPONDE['passo']))
        for i in range(m):
            t = i / m
            Q.append(P0[k].lerp(P0[(k + 1) % n], t)); E.append(D[k].lerp(D[(k + 1) % n], t)); S.append(s + lk * t)
        s += lk
    L = s; nc = len(Q)
    def onda():   # rumore liscio e chiuso sul giro (onde con un numero intero di periodi), in [-1, 1]
        ondes = [(L / max(1, round(L / w)), rng.uniform(0, 2 * math.pi), a)
                 for w, a in zip(SPONDE['onde'], (1.0, 0.7, 0.45, 0.3))]
        tot = sum(a for _, _, a in ondes)
        return [sum(a * math.sin(2 * math.pi * sj / w + f) for w, f, a in ondes) / tot for sj in S]
    liv = FOSSATO_ACQUA if FOSSATO_ACQUA is not None else -1.4
    dentro = lambda z: est + (6.0 - est) * (-z) / 1.4      # sponda interna: d alla quota z
    fuori = lambda z: 11.0 + 2.5 * (z + 1.4) / 1.4          # sponda esterna
    E_, F_ = SPONDE['erba'], SPONDE['fango']
    profili = []   # per campione: [(d, z)] dagli anelli interni a quelli esterni
    o = [onda() for _ in range(8)]
    for j in range(nc):
        ze_i = E_ + SPONDE['erba_var'] * o[0][j]; ze_o = E_ + SPONDE['erba_var'] * o[1][j]
        zf_i = liv + F_ + SPONDE['fango_var'] * o[2][j]; zf_o = liv + F_ + SPONDE['fango_var'] * o[3][j]
        ci = (est + SPONDE['ciglio'] + SPONDE['ciglio_var'] * o[4][j], SPONDE['ciglio_z'] + SPONDE['ciglio_z_var'] * o[5][j])
        co = (13.5 - SPONDE['ciglio'] - SPONDE['ciglio_var'] * o[6][j], SPONDE['ciglio_z'] + SPONDE['ciglio_z_var'] * o[7][j])
        # anelli in ordine lungo il profilo, almeno 'stacco' m l'uno dall'altro (con le ondulazioni grandi un confine
        # poteva passare oltre il successivo e la sponda si ripiegava)
        st = SPONDE['stacco']
        de = max(dentro(ze_i), ci[0] + st); df = max(dentro(zf_i), de + st)
        ge = min(fuori(ze_o), co[0] - st); gf = min(fuori(zf_o), ge - st)
        z_d = lambda d: -(d - est) / (6.0 - est) * 1.4; z_f = lambda d: (d - 11.0) / 2.5 * 1.4 - 1.4
        profili.append([(est, 0.0), ci, (de, z_d(de)), (df, z_d(df)), (6.0, -1.4),
                        (11.0, -1.4), (gf, z_f(gf)), (ge, z_f(ge)), co, (13.5, 0.0)])
    fasce = [1, 1, 0, 2, 2, 2, 0, 1, 1]   # materiale fra un anello e il successivo: 0 terra, 1 erba (prato), 2 fango
    bm = nuovo_bm()
    V = [[bm.verts.new((*(Q[j] + E[j] * d), z)) for (d, z) in profili[j]] for j in range(nc)]
    for j in range(nc):
        a, b = V[j], V[(j + 1) % nc]
        for r, mi in enumerate(fasce):
            f = bm.faces.new((a[r], b[r], b[r + 1], a[r + 1])); f.material_index = mi
    in_su(bm)
    uv_finale(oggetto("Fossato", bm, ['terra_fossato', 'prato', 'fango'], coll, ricalcola=False))
    if FOSSATO_ACQUA is None:
        return
    # acqua: anello piatto un po' piu' largo del pelo (i bordi finiscono sotto le sponde)
    bm = nuovo_bm(); d0, d1 = dentro(liv) - 0.15, fuori(liv) + 0.15
    A = [(bm.verts.new((*(Q[j] + E[j] * d0), liv)), bm.verts.new((*(Q[j] + E[j] * d1), liv))) for j in range(nc)]
    for j in range(nc):
        a, b = A[j], A[(j + 1) % nc]; bm.faces.new((a[0], b[0], b[1], a[1]))
    in_su(bm)
    uv_finale(oggetto("Fossato_acqua", bm, ['acqua_fossato'], coll, ricalcola=False))
    canne(coll, porte, Q, E, S, L, liv, dentro, fuori)

def canne(coll, porte, Q, E, S, L, liv, dentro, fuori):
    """Canneti sul bordo dell'acqua delle due sponde: CANNE['steli_totali'] steli, per quota_fuori sulla sponda esterna.
    Ogni sponda ha un numero di canneti calcolato dagli steli medi; i centri cadono uno per tratto uguale del giro, in un
    punto a caso del tratto (cosi' i vuoti fra i canneti sono irregolari), scartando con probabilita' 1 - densita' i
    punti vicini ai ponti (densita' 0 entro CANNE['libero_ponte'] m dall'asse del ponte, piena oltre pieno_ponte).
    Un canneto e' una fila di 5-10 ciuffi lungo l'acqua, piu' grandi verso il centro; i ciuffi entro libero_ponte dal
    ponte si saltano. Ogni stelo e' una foglia piatta e curva (due tratti e la punta); alcuni hanno la spiga a sigaro."""
    rng = random.Random(SEED + 43); C = CANNE
    ponti = []
    for g in porte:
        nv = Vector((-math.sin(g['ang']), math.cos(g['ang'])))
        ponti.append((Vector(g['punto']), Vector(g['punto']) + nv * 14.2))
    def dist_ponte(p):
        best = 1e9
        for a, b in ponti:
            ab = b - a; t = max(0.0, min(1.0, (p - a).dot(ab) / ab.length_squared)); best = min(best, (p - a - ab * t).length)
        return best
    def punto(sj, d):   # punto alla distanza d dalle mura, all'ascissa sj lungo il fossato
        j = max(0, min(len(S) - 2, next((i for i in range(len(S) - 1) if S[i + 1] > sj), len(S) - 2)))
        t = (sj - S[j]) / max(1e-6, S[j + 1] - S[j])
        return Q[j].lerp(Q[j + 1], t) + E[j].lerp(E[j + 1], t) * d
    sponda_z = lambda d: -(d - dentro(0.0)) / (dentro(-1.4) - dentro(0.0)) * 1.4 if d < 8.5 else (d - fuori(0.0)) / (fuori(0.0) - fuori(-1.4)) * 1.4
    densita = lambda dp: 0.0 if dp < C['libero_ponte'] else C['rado'] + (1 - C['rado']) * min(1.0, (dp - C['libero_ponte']) / (C['pieno_ponte'] - C['libero_ponte']))
    # steli medi di un canneto: ciuffi medi x steli medi x 0,925 (i ciuffi ai capi hanno meno steli: fattore medio
    # di 0,75 + 0,35 x centro, con centro medio 0,5)
    medi = (C['ciuffi'][0] + C['ciuffi'][1]) / 2 * (C['steli'][0] + C['steli'][1]) / 2 * 0.925
    bm = nuovo_bm(); ciuffi = steli = canneti = 0
    for lato, dw, quota in (('fuori', fuori(liv), C['quota_fuori']), ('dentro', dentro(liv), 1 - C['quota_fuori'])):
        resto = round(C['steli_totali'] * quota) if lato == 'fuori' else C['steli_totali'] - steli
        n = max(1, round(resto / medi)); tratto = L / n; s0 = rng.uniform(0, tratto); fila = []
        for i in range(n):   # centri dei canneti: uno per tratto, lontano dai ponti
            for _ in range(12):
                sc = (s0 + tratto * (i + rng.uniform(0.1, 0.9))) % L
                if rng.random() < densita(dist_ponte(punto(sc, dw))):
                    break
            fila.append(sc)
        for k, sc in enumerate(fila):
            nc = rng.randint(*C['ciuffi']); passi = [rng.uniform(*C['passo']) for _ in range(nc - 1)]
            pos = [0.0]
            for d_ in passi:
                pos.append(pos[-1] + d_)
            pos = [sc + q - pos[-1] / 2 for q in pos]   # canneto centrato su sc
            canneti += 1
            for ic, sj in enumerate(pos):
                if steli >= C['steli_totali'] * (quota if lato == 'fuori' else 1.0) and k == len(fila) - 1:
                    break   # ultimo canneto della sponda: si ferma al totale
                sj %= L
                c0 = punto(sj, dw)
                if dist_ponte(c0) < C['libero_ponte']:
                    continue
                verso = 1.0 if lato == 'dentro' else -1.0   # verso il centro del fossato
                dc = dw + verso * rng.uniform(-C['fuori'], C['fuori'])
                centro = 1.0 - abs(ic - (nc - 1) / 2) / max(1.0, (nc - 1) / 2)   # 1 al centro del canneto, 0 ai capi
                R = rng.uniform(*C['raggio']) * (0.7 + 0.3 * centro)
                ns = max(C['steli'][0] - 3, round(rng.randint(*C['steli']) * (0.75 + 0.35 * centro))); ciuffi += 1
                c = punto(sj, dc)
                for _ in range(ns):
                    a = rng.uniform(0, 2 * math.pi); r = R * math.sqrt(rng.random())
                    p = c + Vector((math.cos(a), math.sin(a))) * r
                    dpp = dw + (p - c0).dot((punto(sj, dw + 1.0) - c0).normalized())
                    z0 = max(liv, sponda_z(dpp)) - 0.05
                    h = rng.uniform(*C['altezza']) * (1.0 - 0.35 * r / max(R, 1e-3))   # al bordo del ciuffo piu' bassi
                    yaw = rng.uniform(0, math.pi); tilt = rng.uniform(0.03, 0.22); az = rng.uniform(0, 2 * math.pi)
                    larg = rng.uniform(*C['larghezza']); spiga = rng.random() < C['spighe']
                    w = Vector((math.cos(yaw), math.sin(yaw), 0.0)) * (larg / 2)
                    lean = Vector((math.cos(az), math.sin(az), 0.0))
                    pts = []
                    for k, (fz, fw) in enumerate(((0.0, 1.0), (0.55, 0.7), (1.0, 0.0))):   # due tratti e la punta
                        off = lean * (h * math.sin(tilt * (1 + 1.6 * fz)) * fz)
                        pts.append((Vector((p.x, p.y, z0)) + off + Vector((0, 0, h * fz)), fw))
                    vs = [(bm.verts.new(c_ - w * fw), bm.verts.new(c_ + w * fw)) for c_, fw in pts[:-1]]
                    cima = bm.verts.new(pts[-1][0])
                    for (a0, a1), (b0, b1) in zip(vs, vs[1:]):
                        f = bm.faces.new((a0, a1, b1, b0)); f.material_index = 0; f.smooth = True
                    f = bm.faces.new((vs[-1][0], vs[-1][1], cima)); f.material_index = 0; f.smooth = True
                    if spiga:   # spiga a sigaro poco sotto la cima
                        cs = pts[1][0].lerp(pts[2][0], 0.45); asse = (pts[2][0] - pts[1][0]).normalized()
                        Ms = Matrix.Translation(cs) @ asse.to_track_quat('Z', 'Y').to_matrix().to_4x4()
                        for f in lathe(bm, [(0.004, -0.1), (0.022, -0.06), (0.022, 0.05), (0.004, 0.09)], 4, 1, Ms,
                                       cap0=False, cap1=False):   # 16 vertici: le punte quasi chiuse non si vedono aperte
                            f.smooth = True
                    steli += 1
        print("  canne, sponda %s: %d canneti" % (lato, len(fila)))
    print("Canne del fossato: %d canneti, %d ciuffi, %d steli" % (canneti, ciuffi, steli))
    uv_finale(oggetto("Fossato_canne", bm, ['canne', 'canne_spighe'], coll, ricalcola=False))

def curva(nome, tratti, raggio, mat, coll, tappi=False):
    """Tubi lungo polilinee. Un punto (x, y, z, k) ha raggio raggio * k; tappi: estremita' chiuse (gocce)."""
    cu = bpy.data.curves.new(nome, 'CURVE'); cu.dimensions = '3D'
    cu.bevel_depth = raggio; cu.bevel_resolution = 2; cu.use_fill_caps = tappi
    for pts in tratti:
        sp = cu.splines.new('POLY'); sp.points.add(len(pts) - 1)
        for p, c in zip(sp.points, pts):
            p.co = (c[0], c[1], c[2], 1.0)
            if len(c) > 3:
                p.radius = c[3]
    cu.materials.append(MAT[mat])
    ob = bpy.data.objects.new(nome, cu); coll.objects.link(ob)
    return ob

# getti della fontana: (velocita' d'uscita m/s, alzo in gradi sopra l'orizzontale). Gli impatti (stampati nel log)
# vanno copiati in web/src/fontana.js (ALTO.r, BASSO.r): increspature e schizzi partono da li'
GETTI_FONTANA = {'alti': (1.15, 10.0), 'bassi_a': (1.35, 10.0), 'bassi_b': (1.15, 8.0)}
FINE_GETTO = 0.04      # il getto resta continuo fino a tanti m sopra il pelo dell'acqua
GOCCIA_GETTO = (0.018, 0.012, 0.6)   # goccia sotto il getto (un getto su tre): quota del centro sopra il pelo (m),
                                     # altezza della goccia (m), raggio relativo a quello del getto li'
GRAVITA = 9.81

def getto(p0, ang, v, alzo, z_acqua, k=0, n=20):
    """Getto balistico da p0 (x, y, z) in direzione orizzontale ang (rad), velocita' v (m/s), alzo in gradi, fino al
    pelo dell'acqua z_acqua. Punti a tempi uguali; raggio relativo sqrt(v / velocita' nel punto): la portata e'
    costante, l'acqua accelera cadendo e il getto si assottiglia. Continuo fino a FINE_GETTO sopra il pelo, con la
    punta arrotondata; sotto, un getto su tre (scelto con k, niente RNG) ha una goccia piccola sulla stessa
    traiettoria (GOCCIA_GETTO). Restituisce (tratti, distanza orizzontale dell'impatto sul pelo dell'acqua)."""
    vx, vz = v * math.cos(math.radians(alzo)), v * math.sin(math.radians(alzo))
    def volo(z1):
        return (vz + math.sqrt(vz * vz + 2 * GRAVITA * (p0[2] - z1))) / GRAVITA
    c, s = math.cos(ang), math.sin(ang)
    def punto(t, kr=1.0):
        d = vx * t; vel = math.hypot(vx, vz - GRAVITA * t)
        return (p0[0] + c * d, p0[1] + s * d, p0[2] + vz * t - GRAVITA * t * t / 2, kr * math.sqrt(v / vel))
    tf = volo(z_acqua + FINE_GETTO)
    continuo = [punto(tf * i / n) for i in range(n)] + [punto(tf, 0.6)]
    tratti = [continuo]
    if k % 3 == 0:
        h, lg, kr = GOCCIA_GETTO
        t1, t2 = volo(z_acqua + h + lg / 2), volo(z_acqua + h - lg / 2)
        tratti.append([punto(t1, 0.35 * kr), punto((t1 + t2) / 2, kr), punto(t2, 0.5 * kr)])
    return tratti, vx * volo(z_acqua)

def fontana(coll):
    mats = ['pietra_cornici', 'pietra_blocchi', 'acqua', 'ferro']
    bm = nuovo_bm(); f8 = math.pi / 8
    lathe(bm, [(3.6, -0.05), (3.6, 0.14), (3.25, 0.14), (3.25, 0.28)], 8, 0, liscio=False, fase=f8)
    lathe(bm, [(2.75, 0.27), (2.8, 0.75), (2.92, 0.8), (2.92, 0.92), (2.42, 0.92), (2.42, 0.8),
               (2.48, 0.75), (2.45, 0.27)], 8, 0, chiuso=True, liscio=False, fase=f8)
    # acqua: solo il pelo (una faccia rivolta in su), niente fondo ne' fascia: sul web l'acqua e' trasparente e una
    # lastra chiusa mostrava il fondo attraverso il pelo a tratti (riquadri chiari dai bordi netti)
    lathe(bm, [(2.47, 0.66)], 8, 2, cap0=False, liscio=False, fase=f8)
    lathe(bm, [(0.6, 0.27), (0.6, 0.45), (0.45, 0.55), (0.32, 0.7), (0.26, 0.9), (0.24, 1.7), (0.3, 1.8),
               (0.5, 1.9), (0.9, 2.05), (1.15, 2.15), (1.18, 2.25), (1.1, 2.27), (1.05, 2.27)], 32, 0)
    lathe(bm, [(1.07, 2.29)], 32, 2, cap0=False)
    lathe(bm, [(0.22, 2.27), (0.16, 2.4), (0.14, 2.9), (0.2, 3.0), (0.26, 3.05), (0.14, 3.12), (0.1, 3.3)], 24, 0)
    sfera(bm, (0, 0, 3.42), 0.16, 0)
    tratti = []
    for i in range(4):
        a = math.pi / 4 + i * math.pi / 2
        c, s = math.cos(a), math.sin(a)
        box(bm, (0, -0.025, 2.82), (0.38, 0.025, 2.87), 3, RZ(a))
        tr, d = getto((0.38 * c, 0.38 * s, 2.84), a, *GETTI_FONTANA['alti'], 2.29, i)
        tratti += tr; impatti = [0.38 + d]
    for i in range(8):
        a = i * math.pi / 4
        c, s = math.cos(a), math.sin(a)
        tr, d = getto((1.18 * c, 1.18 * s, 2.24), a, *GETTI_FONTANA['bassi_a'], 0.66, 2 * i)
        tratti += tr; ra = 1.18 + d
        a2 = a + math.pi / 8; c2, s2 = math.cos(a2), math.sin(a2)
        tr, d = getto((1.17 * c2, 1.17 * s2, 2.24), a2, *GETTI_FONTANA['bassi_b'], 0.66, 2 * i + 1)
        tratti += tr; rb = 1.17 + d
    impatti += [ra, rb]
    print("Fontana: impatti dei getti a r = %.2f (vasca alta), %.2f / %.2f (vasca bassa)" % tuple(impatti))
    ob = oggetto("Fontana", bm, mats, coll); uv_finale(ob); smussa(ob, 0.01)
    for p in ob.data.polygons:             # il pelo dell'acqua e' una faccia sola: rivolta in su
        if p.material_index == 2 and p.normal.z < 0:
            p.flip()
    curva("Fontana_getti", tratti, 0.014, 'acqua_getto', coll, tappi=True)
    return ob

def cassetta(bm, w, d, h, mi, M):
    t = 0.02
    box(bm, (0, 0, 0), (w, d, t), mi, M)
    box(bm, (0, 0, 0), (w, t, h), mi, M); box(bm, (0, d - t, 0), (w, d, h), mi, M)
    box(bm, (0, 0, 0), (t, d, h), mi, M); box(bm, (w - t, 0, 0), (w, d, h), mi, M)

RAGGI = {'mela': 0.042, 'arancia': 0.046, 'limone': 0.04, 'cavolo': 0.085, 'pane': 0.07,
         'zucca': 0.1, 'uva': 0.03, 'formaggio': 0.13}

def riempi(bm, w, d, prod, mi, M):
    if prod == 'formaggio':
        for k in range(2):
            for xx in (w * 0.27, w * 0.73):
                lathe(bm, [(0.12, 0.02 + k * 0.09), (0.12, 0.1 + k * 0.09)], 20, mi, M @ T(xx, d / 2, 0))
        return
    r = RAGGI[prod]
    nx = max(1, int((w - 0.04) / (2 * r))); ny = max(1, int((d - 0.04) / (2 * r)))
    for layer in range(2):
        for ix in range(nx - layer):
            for iy in range(ny - layer):
                if layer and RNG.random() < 0.35:
                    continue
                x = 0.02 + r + ix * 2 * r + layer * r + rr(-0.15, 0.15) * r
                y = 0.02 + r + iy * 2 * r + layer * r + rr(-0.15, 0.15) * r
                z = 0.02 + r * 0.9 + layer * r * 1.45
                if prod == 'pane':
                    sfera(bm, (x, y, z), r, mi, M, sc=(1.6, 0.85, 0.7), rotz=rr(-0.4, 0.4))
                elif prod == 'cavolo':
                    sfera(bm, (x, y, z), r, mi, M, sc=(1, 1, 0.85))
                else:
                    sfera(bm, (x, y, z), r, mi, M, sc=(1, 1, rr(0.88, 1.0)))

CESTA_PROFILO = [(0.16, 0.0), (0.21, 0.12), (0.24, 0.22), (0.25, 0.24)]   # (raggio, quota) della parete di vimini

def _raggio_profilo(prof, z):
    """Raggio di un profilo da tornio (r, z con z crescente) alla quota z."""
    for (r0, z0), (r1, z1) in zip(prof, prof[1:]):
        if z <= z1:
            return r0 + (r1 - r0) * (z - z0) / (z1 - z0)
    return prof[-1][0]

def cesta(bm, x, y, prod, Il, M=None):
    """Cesta di vimini con la frutta. Il fondo interno sta sotto la frutta piu' bassa (centri a 0,17-0,22 m): prima
    l'unico fondo era il tappo a quota 0, sotto il selciato o nel piano del tavolo, e la frutta sembrava sospesa."""
    Mb = T(x, y, 0) if M is None else M @ T(x, y, 0)
    lathe(bm, CESTA_PROFILO, 18, Il['vimini'], Mb, cap0=False, cap1=False)
    r = RAGGI.get(prod, 0.045)
    zf = 0.17 - r + CESTA_AFFONDO   # la frutta piu' bassa ci appoggia (affonda di qualche mm: nessuna fessura di luce)
    rf = _raggio_profilo(CESTA_PROFILO, zf - 0.01) - 0.002
    # fondo spesso 1 cm, solido chiuso: oggetto() ricalcola le normali e un disco aperto finiva a caso rivolto in giu'
    lathe(bm, [(rf, zf - 0.01), (rf, zf)], 18, Il['vimini'], Mb)
    for _ in range(int(0.1 / (r * r)) // 3 + 4):
        a = rr(0, 2 * math.pi); d = rr(0, 0.2 - r)
        sfera(bm, (d * math.cos(a), d * math.sin(a), 0.17 + rr(0, 0.05)), r, Il[prod], Mb)

def botte(bm, x, y, mi_l, mi_f, M=None, h=0.9, sdraiata=False):
    Mb = T(x, y, 0)
    if sdraiata:
        Mb = Mb @ T(0, 0, 0.31) @ RY(math.pi / 2) @ T(0, 0, -h / 2)
    if M is not None:
        Mb = M @ Mb
    prof = [(0.26 + 0.045 * math.sin(math.pi * k / 8), h * k / 8) for k in range(9)]
    lathe(bm, prof, 20, mi_l, Mb)
    for zz in (0.1, 0.28, h - 0.33, h - 0.15):
        r = 0.26 + 0.045 * math.sin(math.pi * zz / h)
        lathe(bm, [(r + 0.004, zz), (r + 0.014, zz), (r + 0.014, zz + 0.05), (r + 0.004, zz + 0.05)],
              20, mi_f, Mb, chiuso=True)

def sacco(bm, x, y, mi, M=None, rot=0.0, mg=None, largo=1.0, raccolta=None):
    """Sacco di juta pieno: base schiacciata dal peso, pancia bassa, pieghe che si stringono verso la bocca, legata con
    lo spago oppure (solo con mg = slot delle 'merci') aperta e arrotolata sul contenuto. UV in metri lungo il sacco. raccolta = lista a cui dare i pezzi del contenuto
    (banchi del mercato: due versioni, vedi Pezzi) invece di metterli qui."""
    h = rr(0.5, 0.65)
    for _ in range(112):   # i numeri del vecchio sacco: la sequenza casuale del borgo non cambia
        RNG.random()
    g = random.Random(h)   # generatore a parte, dal solo numero di questo sacco
    Mb = T(x, y, 0) @ RZ(rot) @ Matrix.Diagonal((largo, largo * g.uniform(0.8, 0.92), 1.0, 1.0))
    if M is not None:
        Mb = M @ Mb
    elif CM[0] is not None:
        Mb = CM[0] @ Mb
    m = Merce(g, bm, mi, Mb); seg = 24; aperto = mg is not None and g.random() < 0.55
    # (raggio, quota, forza delle pieghe)
    if aperto:
        h *= 0.86
        prof = [(0.2, 0.0, 0), (0.262, 0.012, 0.02), (0.297, 0.07, 0.03), (0.3, 0.16, 0.03), (0.276, 0.5 * h, 0.035), (0.245, 0.8 * h, 0.05),
                (0.262, 0.85 * h, 0.05), (0.272, 0.93 * h, 0.05), (0.25, 0.985 * h, 0.05), (0.222, 0.95 * h, 0.05), (0.212, 0.86 * h, 0.04)]
    else:
        prof = [(0.2, 0.0, 0), (0.262, 0.012, 0.02), (0.297, 0.07, 0.03), (0.3, 0.16, 0.035), (0.283, 0.42 * h, 0.045), (0.235, 0.62 * h, 0.09),
                (0.15, 0.77 * h, 0.17), (0.058, 0.85 * h, 0.2), (0.05, 0.875 * h, 0.2), (0.085, 0.94 * h, 0.24), (0.105, 1.0 * h, 0.26), (0.05, 0.95 * h, 0.2)]
    f1, f2, f3 = (g.uniform(0, 6.28) for _ in range(3)); px, py = g.uniform(-0.05, 0.05), g.uniform(-0.05, 0.05); pieghe = g.choice((7, 8, 9))
    def punto(r, z, k, i):
        a = 2 * math.pi * i / seg; q = z / h
        r *= 1 + 0.045 * math.sin(2 * a + f1) + 0.03 * math.sin(3 * a + f2 + 5 * z) + k * math.sin(pieghe * a + f3 + 1.5 * z)
        z += 0.02 * math.sin(2 * a + f2) * min(1.0, q * 1.5)   # stoffa che cede da una parte
        return (r * math.cos(a) + px * q * q, r * math.sin(a) + py * q * q, max(0.0, z))
    lung = [0.0]
    for (r0, z0, _), (r1, z1, _) in zip(prof, prof[1:]):
        lung.append(lung[-1] + math.hypot(r1 - r0, z1 - z0))
    m.griglia([[punto(r, z, k, i) for i in range(seg)] for r, z, k in prof], None, uvf=lambda k, i: (1.8 * i / seg + f1, lung[k] + f2))
    if aperto:
        cella = g.choice(('grano', 'grano', 'farina', 'legumi', 'castagna')); p = m.pezzi = Pezzi(m)
        if cella == 'castagna':   # castagne vere, impilate sopra un fondo di paglia in ombra
            riempi_vero(p, T(px * .8, py * .8, .72 * h), 'castagna', ('castagna', 'castagna', 'castagna_b'), .0195, .222, .222, .3 * h, q=1, n=260)
        else:   # superficie coi chicchi in rilievo; chicchi veri solo in cima (la farina e' una polvere)
            f = Forma(); P = np.array([[punto(q * (1 + .02 * math.sin(3 * i)), z * h, 0, i) for i in range(seg)] for q, z in ((.226, .9), (.2, .935), (.15, .975), (.08, 1.01))] + [[punto(0, 1.02 * h, 0, 0)] * seg])
            f.rete(P, cella, alto=True); p.grezza(f, Matrix.Identity(4), False)
            for _ in range(0 if cella == 'farina' else 70):
                q = .2 * math.sqrt(g.random()); a = g.uniform(0, 6.28); z = np.interp(q, (0, .08, .15, .2), (1.02, 1.01, .975, .935)) * h; r_ = g.uniform(.0075, .0095) if cella == 'legumi' else g.uniform(.006, .0075)
                p.metti('granello', cella, T(*punto(q, z + .002, 0, a * seg / 6.2832)) @ _caso(g, .5) @ RX(math.pi / 2) @ Matrix.Diagonal((r_ * (1.5 if cella == 'legumi' else .85), r_ * 1.2, r_ * 1.25, 1)), 0, False, soloqui=True)
        if raccolta is None: p.in_bm(mg)
        else: raccolta += p.L
    else:   # spago: due giri attorno al collo e un capo che pende
        for dz in (0.0, 0.014):
            m.tubo([(px * 0.72 + 0.066 * math.cos(a), py * 0.72 + 0.066 * math.sin(a), 0.855 * h + dz) for a in (2 * math.pi * i / 10 for i in range(11))],
                   0.008, None, 4, uvf=lambda k, i: (0.02 * k, 0.01 * i))

# ----------------------------------------------------------------------
#  MERCI DEI BANCHI (Trecento: niente piante venute dalle Americhe)
# ----------------------------------------------------------------------
# caselle dell'immagine delle merci (colonna, riga, larghezza, altezza) su una griglia 8 x 8, prima riga in alto;
# la disegna strumenti/crea_texture_merci.py, che legge questa tabella
CELLE_MERCI = {
    'pane': (0, 0, 2, 2), 'intreccio': (2, 0, 2, 2), 'crosta': (4, 0, 1, 1), 'tela_grezza': (5, 0, 1, 1), 'pasta': (4, 1, 1, 1),
    'lardo': (5, 1, 1, 1), 'mattoni': (6, 0, 2, 2), 'pesce': (0, 2, 2, 1), 'salume': (0, 3, 1, 1), 'cotenna': (1, 3, 1, 1),
    'carne': (2, 2, 2, 2), 'cavolo': (4, 2, 2, 2), 'legno': (6, 2, 2, 2),
    'stoffa_rossa': (0, 4, 1, 1), 'stoffa_blu': (1, 4, 1, 1), 'stoffa_ocra': (2, 4, 1, 1), 'stoffa_verde': (3, 4, 1, 1),
    'stoffa_panna': (4, 4, 1, 1), 'stoffa_vino': (5, 4, 1, 1), 'terracotta': (6, 4, 1, 1), 'terracotta_scura': (7, 4, 1, 1),
    'invetriata': (0, 5, 1, 1), 'maiolica': (1, 5, 1, 1), 'mela_rossa': (2, 5, 1, 1), 'mela_verde': (3, 5, 1, 1),
    'pera': (4, 5, 1, 1), 'uva_nera': (5, 5, 1, 1), 'uva_bianca': (6, 5, 1, 1), 'cedro': (7, 5, 1, 1),
    'porro': (0, 6, 1, 1), 'rapa': (1, 6, 1, 1), 'cipolla': (2, 6, 1, 1), 'carota': (3, 6, 1, 1), 'lagenaria': (4, 6, 1, 1),
    'castagna': (5, 6, 1, 1), 'aglio': (6, 6, 1, 1), 'erbe': (7, 6, 1, 1),
    'zafferano': (0, 7, 1, 1), 'cannella': (1, 7, 1, 1), 'pepe': (2, 7, 1, 1), 'zenzero': (3, 7, 1, 1), 'robbia': (4, 7, 1, 1),
    'grano': (5, 7, 1, 1), 'farina': (6, 7, 1, 1), 'legumi': (7, 7, 1, 1),
}
MARGINE_CELLA = 0.06          # bordo di ogni casella lasciato libero (in caselle): da lontano i colori vicini non si mescolano
# i pezzi interi impilati (frutta, pane, carne, chicchi in rilievo) hanno un'immagine loro, stessa griglia
CELLE_PEZZI = {
    'pane': (0, 0, 2, 2), 'filone': (2, 0, 2, 1), 'cavolo': (4, 0, 2, 2), 'mela_a': (6, 0, 1, 1), 'mela_b': (7, 0, 1, 1),
    'mela_verde_b': (2, 1, 1, 1), 'pera': (3, 1, 1, 1), 'mela_c': (6, 1, 1, 1), 'mela_verde': (7, 1, 1, 1),
    'carne': (0, 2, 2, 2), 'grano': (2, 2, 2, 2), 'legumi': (4, 2, 2, 2), 'cotenna': (6, 2, 1, 2), 'crosta': (7, 2, 1, 1), 'provola': (7, 3, 1, 1),
    'pera_b': (0, 4, 1, 1), 'cedro': (1, 4, 1, 1), 'castagna': (2, 4, 1, 1), 'castagna_b': (3, 4, 1, 1),
    'uva_nera': (4, 4, 1, 1), 'uva_nera_b': (5, 4, 1, 1), 'uva_bianca': (6, 4, 1, 1), 'uva_bianca_b': (7, 4, 1, 1),
    'rapa': (0, 5, 1, 1), 'cipolla': (1, 5, 1, 1), 'cipolla_b': (2, 5, 1, 1), 'aglio': (3, 5, 1, 1), 'grasso': (4, 5, 1, 1), 'osso': (5, 5, 1, 1),
    'paglia': (6, 5, 2, 1), 'picciolo': (0, 6, 1, 1), 'foglia': (1, 6, 1, 1), 'ombra': (2, 6, 1, 1), 'formaggio_fresco': (3, 6, 1, 1),
    'lagenaria': (4, 6, 1, 1), 'farina': (5, 6, 1, 1), 'lardo': (6, 6, 2, 1), 'salume': (0, 7, 1, 1), 'pasta': (1, 7, 1, 1),
    'insalata': (2, 7, 1, 1), 'foglia_zucca': (3, 7, 1, 1), 'pane_b': (4, 7, 2, 1), 'pane_c': (6, 7, 1, 1), 'cotenna_lardo': (7, 7, 1, 1),
}
# botteghe di Via Maestra (merce, fondi e insegne): un'immagine loro, griglia 10 x 10; le caselle p_... sono copie di
# quelle dei pezzi interi (pane, formaggi, uva), cosi' tutta la bottega sta in un materiale solo
CELLE_BOTTEGHE = {
    'p_pane': (8, 0, 2, 2), 'p_filone': (8, 2, 2, 1), 'p_pane_b': (8, 3, 2, 1), 'p_cotenna': (8, 4, 1, 2), 'p_pane_c': (9, 4, 1, 1), 'p_crosta': (9, 5, 1, 1),
    'p_provola': (8, 6, 1, 1), 'p_uva_nera': (9, 6, 1, 1), 'p_uva_nera_b': (8, 7, 1, 1), 'p_uva_bianca': (9, 7, 1, 1), 'p_uva_bianca_b': (0, 8, 1, 1),
    'p_formaggio_fresco': (1, 8, 1, 1), 'p_salume': (2, 8, 1, 1), 'p_pasta': (3, 8, 1, 1),
    'legno_vecchio': (0, 0, 2, 2), 'intreccio': (2, 0, 2, 1), 'buio': (2, 1, 2, 1), 'legno': (4, 0, 2, 1), 'legno_scuro': (6, 0, 1, 1), 'legno_chiaro': (7, 0, 1, 1),
    'ins_rosso': (4, 1, 1, 1), 'ins_verde': (5, 1, 1, 1), 'ins_ocra': (6, 1, 1, 1), 'ins_blu': (7, 1, 1, 1), 'ins_panna': (0, 2, 1, 1), 'ins_viola': (1, 2, 1, 1),
    'ins_bruno': (2, 2, 1, 1), 'ferro': (3, 2, 1, 1), 'acciaio': (4, 2, 1, 1), 'ottone': (5, 2, 1, 1), 'rame': (6, 2, 1, 1), 'rame_scuro': (7, 2, 1, 1),
    'peltro': (0, 3, 1, 1), 'cuoio': (1, 3, 1, 1), 'cuoio_scuro': (2, 3, 1, 1), 'cuoio_rosso': (3, 3, 1, 1), 'cuoio_nero': (4, 3, 1, 1), 'cera': (5, 3, 1, 1),
    'cera_gialla': (6, 3, 1, 1), 'vetro_verde': (7, 3, 1, 1), 'vetro_ambra': (0, 4, 1, 1), 'pagine': (1, 4, 1, 1), 'corda': (2, 4, 1, 1), 'doghe': (3, 4, 1, 1),
    'fondo_buio': (4, 4, 1, 1), 'feltro_grigio': (5, 4, 1, 1), 'feltro_verde': (6, 4, 1, 1), 'feltro_rosso': (7, 4, 1, 1), 'feltro_nero': (0, 5, 1, 1), 'erbe': (1, 5, 1, 1),
    'fiori_secchi': (2, 5, 1, 1), 'grano': (3, 5, 1, 1), 'legumi': (4, 5, 1, 1), 'segale': (5, 5, 1, 1), 'lana': (6, 5, 1, 1), 'tela_grezza': (7, 5, 1, 1),
    'terracotta': (0, 6, 1, 1), 'terracotta_scura': (1, 6, 1, 1), 'invetriata': (2, 6, 1, 1), 'maiolica': (3, 6, 1, 1), 'stoffa_rossa': (4, 6, 1, 1), 'stoffa_blu': (5, 6, 1, 1),
    'stoffa_ocra': (6, 6, 1, 1), 'stoffa_verde': (7, 6, 1, 1), 'stoffa_panna': (0, 7, 1, 1), 'stoffa_vino': (1, 7, 1, 1), 'zafferano': (2, 7, 1, 1), 'cannella': (3, 7, 1, 1),
    'pepe': (4, 7, 1, 1), 'robbia': (5, 7, 1, 1), 'farina': (6, 7, 1, 1), 'paglia_int': (7, 7, 1, 1), 'feltro_bruno': (4, 8, 1, 1), 'feltro_blu': (5, 8, 1, 1), 'tela_sacco': (6, 8, 1, 1), 'feltro_robbia': (7, 8, 1, 1), 'feltro_oliva': (0, 9, 1, 1),
}
# tele delle tende di bottega fuori dalla piazza (tende_vie): colonna e riga nell'immagine tende_botteghe, griglia 2 x 5
CELLE_TENDE = {
    'robbia': (0, 0), 'guado': (1, 0), 'ocra': (0, 1), 'oliva': (1, 1), 'lino': (0, 2),
    'guado_righe': (1, 2), 'robbia_righe': (0, 3), 'oliva_righe': (1, 3), 'ocra_righe': (0, 4), 'lino_bordo': (1, 4),
}
# merce di ogni banco, da Bancarella_00 in poi (il giro parte dal banco a est e va in senso antiorario)
MERCE_BANCHI = ('frutta', 'terrecotte', 'spezie', 'formaggi', 'stoffe', 'verdura', 'ceste', 'pane', 'pesce', 'carne')

def _uv_merce(cella, s, t):
    c, r, w, h = CELLE_MERCI[cella]; m = MARGINE_CELLA
    return ((c + m + s * (w - 2 * m)) / 8, 1 - (r + h - m - t * (h - 2 * m)) / 8)

class Merce:
    """Geometria con le UV gia' nelle caselle dell'immagine delle merci. M = matrice di lavoro; rng = generatore casuale
    separato (RNG non si tocca: il resto del borgo resta uguale). Le facce si fanno gia' col verso giusto."""
    def __init__(self, rng, bm=None, mi=0, M=None):
        self.rng = rng; self.bm = bm if bm is not None else bmesh.new(); self.mi = mi; self.M = M or Matrix.Identity(4)
        L = self.bm.faces.layers.int; self.sua = (L.get('uv_sua') or L.new('uv_sua')) if bm is not None else None   # vedi uv_finale
        self.uv = self.bm.loops.layers.uv.verify(); self.uv0 = (0.0, 0.0, 1.0)   # senza casella: spostamento e scala delle UV

    uv_di = staticmethod(_uv_merce)   # le botteghe hanno un'altra immagine (classe Bottega)
    def faccia(self, vs, cella, st, liscio=True):
        f = self.bm.faces.new(vs); f.material_index = self.mi; f.smooth = liscio
        if self.sua is not None: f[self.sua] = 1
        for l, (s, t) in zip(f.loops, st):
            l[self.uv].uv = self.uv_di(cella, s, t) if cella else (self.uv0[0] + s * self.uv0[2], self.uv0[1] + t * self.uv0[2])
        return f

    def griglia(self, anelli, cella, giro=1, chiusa=True, t=None, uvf=None, liscio=True):
        """Anelli di punti uniti fra loro (un anello di un punto solo = una punta). giro = quante volte la casella si
        ripete attorno (deve dividere il numero di punti); t = quota nella casella di ogni anello."""
        n = max(len(a) for a in anelli); K = len(anelli); t = t or [k / (K - 1) for k in range(K)]
        V = [[self.bm.verts.new(self.M @ Vector(p)) for p in a] for a in anelli]
        for k in range(K - 1):
            A, B = V[k], V[k + 1]
            for i in range(n if chiusa else n - 1):
                j = (i + 1) % n; s0 = (i * giro / n) % 1; s1 = s0 + giro / n
                if uvf: q = [uvf(k, i), uvf(k, i + 1), uvf(k + 1, i + 1), uvf(k + 1, i)]
                else: q = [(s0, t[k]), (s1, t[k]), (s1, t[k + 1]), (s0, t[k + 1])]
                if len(A) == 1: self.faccia((A[0], B[j], B[i]), cella, (q[0], q[2], q[3]), liscio)
                elif len(B) == 1: self.faccia((A[i], A[j], B[0]), cella, (q[0], q[1], q[2]), liscio)
                else: self.faccia((A[i], A[j], B[j], B[i]), cella, q, liscio)

    def tornio(self, prof, cella, c=(0, 0, 0), seg=12, giro=1, R=None, sc=(1, 1), storto=0.0, alto=False):
        """Solido di rotazione attorno all'asse z di (c, R): prof = (raggio, quota); raggio 0 = punta; alto = casella
        vista da sopra (mucchi di chicchi e polveri)."""
        Mb = T(*c) @ (R or Matrix.Identity(4)); L = [0.0]
        for (r0, z0), (r1, z1) in zip(prof, prof[1:]): L.append(L[-1] + math.hypot(r1 - r0, z1 - z0))
        an = []; f = self.rng.uniform(0, 6.28)
        for r, z in prof:
            an.append([Mb @ Vector((0, 0, z))] if r <= 0 else
                      [Mb @ Vector((sc[0] * r * (1 + storto * math.sin(3 * a + f)) * math.cos(a), sc[1] * r * math.sin(a), z))
                       for a in (2 * math.pi * i / seg for i in range(seg))])
        rm = max(r for r, _ in prof)
        self.griglia(an, cella, giro, t=[x / L[-1] for x in L], uvf=(lambda k, i: (
            0.5 + 0.5 * prof[k][0] / rm * math.cos(2 * math.pi * i / seg), 0.5 + 0.5 * prof[k][0] / rm * math.sin(2 * math.pi * i / seg))) if alto else None)

    def palla(self, c, r, cella, sc=(1, 1, 1), R=None, seg=8, an=5, piana=False):
        """Sfera leggera (64 triangoli); piana = casella vista da sopra (pagnotte)."""
        Mb = T(*c) @ (R or Matrix.Identity(4)); g = []
        for k in range(an + 1):
            b = -math.pi / 2 + math.pi * k / an; rr_, z = r * math.cos(b), r * math.sin(b)
            g.append([Mb @ Vector((0, 0, z * sc[2]))] if k in (0, an) else
                     [Mb @ Vector((sc[0] * rr_ * math.cos(2 * math.pi * i / seg), sc[1] * rr_ * math.sin(2 * math.pi * i / seg), sc[2] * z))
                      for i in range(seg)])
        def dall_alto(k, i):
            b = math.pi * k / an; q = 0.5 * math.sin(b) if k > an / 2 else 0.5
            return (0.5 + q * math.cos(2 * math.pi * i / seg), 0.5 + q * math.sin(2 * math.pi * i / seg)) if 0 < k < an else (0.5, 0.5 if k else 0.02)
        self.griglia(g, cella, uvf=dall_alto if piana else None)

    def tubo(self, pts, raggi, cella, seg=6, sc=1.0, lungo=False, uvf=None):
        """Tubo lungo una linea di punti; lungo = la quota della casella segue il tubo (sempre), sc = schiacciato."""
        pts = [Vector(p) for p in pts]; g = []; u = None
        if not hasattr(raggi, '__len__'): raggi = [raggi] * len(pts)
        for k, (p, r) in enumerate(zip(pts, raggi)):
            a = (pts[min(k + 1, len(pts) - 1)] - pts[max(k - 1, 0)]).normalized()
            u = a.orthogonal() if u is None else u - a * u.dot(a)
            u.normalize(); w = a.cross(u)
            g.append([p] if r <= 0 else [p + (u * math.cos(b) + w * (sc * math.sin(b))) * r for b in (2 * math.pi * i / seg for i in range(seg))])
        if raggi[0] > 0: g.insert(0, [pts[0]])
        if raggi[-1] > 0: g.append([pts[-1]])
        self.griglia(g, cella, uvf=uvf)

    def scatola(self, a, b, cella, R=None):
        x0, y0, z0 = a; x1, y1, z1 = b; R = R or Matrix.Identity(4)
        P = [self.M @ (R @ Vector(p)) for p in ((x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0), (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1))]
        for q in ((0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7), (4, 5, 6, 7), (3, 2, 1, 0)):
            la = min(1, (P[q[0]] - P[q[1]]).length / 0.5); lb = min(1, (P[q[1]] - P[q[2]]).length / 0.5)
            self.faccia([self.bm.verts.new(P[i]) for i in q], cella, ((0, 0), (la, 0), (la, lb), (0, lb)), False)

    # --- contenitori e mucchi ---
    def cesta(self, c, r, h, manico=False, R=None, fondo=0.3):
        """Cesta di vimini aperta (dentro si vede), con o senza manico ad arco."""
        self.tornio([(0, 0), (r * 0.76, 0), (r * 0.95, h * 0.55), (r, h), (r * 1.06, h * 1.03), (r * 0.94, h * 1.03), (r * 0.86, h * 0.55),
                     (r * 0.7, h * fondo), (0, h * fondo)], 'intreccio', c, 24, 2, R)
        if manico:
            Mb = T(*c) @ (R or Matrix.Identity(4))
            self.tubo([Mb @ Vector((r * math.cos(a), 0, h + r * 0.95 * math.sin(a))) for a in (math.pi * k / 14 for k in range(15))], 0.013, 'intreccio', 8)
    def cassa(self, c, w, d, h, rot=0.0):
        R = T(*c) @ RZ(rot); s = 0.018; w /= 2; d /= 2
        self.scatola((-w, -d, 0), (w, d, s), 'legno', R)
        for a, b in (((-w, -d, 0), (w, -d + s, h)), ((-w, d - s, 0), (w, d, h)), ((-w, -d, 0), (-w + s, d, h)), ((w - s, -d, 0), (w, d, h))):
            self.scatola(a, b, 'legno', R)
    def piano(self, x0, x1, fondo=0.94, gradi=15.0, z=0.9):
        """Matrice di lavoro del piano inclinato verso il cliente: le tavole sono del banco (bancarella), stesso legno."""
        for _ in range(max(1, round((x1 - x0) / 0.3))):
            self.rng.uniform(-0.004, 0.004)   # numeri delle vecchie tavole: spezie e pesce restano come approvati
        self.M = self.M @ T(0, 0.04, z + 0.027) @ RX(math.radians(gradi))
    def spago(self, a, b): self.tubo([a, b], 0.004, 'tela_grezza', 3)
    def telo_appeso(self, x0, x1, y, z1, z0, cella, onde=3, fuori=0.0):
        """Panno appeso o steso: pieghe verticali, doppia faccia."""
        n = onde * 6; f = self.rng.uniform(0, 6)
        def riga(q, dy):
            return [(x0 + (x1 - x0) * i / n, y + dy - fuori * math.sin(q * math.pi / 2) + (0.012 + 0.022 * q) * math.sin(2 * math.pi * onde * i / n + f + q),
                     z1 + (z0 - z1) * q + 0.012 * q * math.sin(i * 1.7 + f)) for i in range(n + 1)]
        quote = (1.0, 0.66, 0.33, 0.0); uvf = lambda k, i: ((i % (n + 1)) / n, k / 3)
        self.griglia([riga(q, -0.003) for q in quote], cella, chiusa=False, uvf=uvf)
        self.griglia([riga(q, 0.003)[::-1] for q in quote], cella, chiusa=False, uvf=uvf)

# --- pezzi interi (frutta, pane, chicchi...): forme lisce, impilate davvero, senza cupole sotto ---
def _uv_pezzo(cella, st):
    c, r, w, h = CELLE_PEZZI[cella]; m = MARGINE_CELLA
    return np.stack([(c + m + st[..., 0] * (w - 2 * m)) / 8, 1 - (r + h - m - st[..., 1] * (h - 2 * m)) / 8], -1)

def _liscia(prof, k):
    """Profilo (raggio, quota) reso morbido (Catmull-Rom) e ricampionato in k anelli."""
    P = np.array([prof[0]] + list(prof) + [prof[-1]], float); q = np.linspace(0, len(prof) - 1 - 1e-9, k); i = q.astype(int); u = (q - i)[:, None]
    a, b, c, d = P[i], P[i + 1], P[i + 2], P[i + 3]
    R = 0.5 * (2 * b + (c - a) * u + (2 * a - 5 * b + 4 * c - d) * u ** 2 + (3 * b - a - 3 * c + d) * u ** 3); R[:, 0] = np.maximum(R[:, 0], 0); R[0], R[-1] = prof[0], prof[-1]
    return R

class Forma:
    """Forma modello: punti, facce (quattro indici; tre se l'ultimo e' -1), UV di ogni angolo e casella di ogni faccia."""
    def __init__(self): self.V = np.zeros((0, 3)); self.F = np.zeros((0, 4), int); self.UV = np.zeros((0, 4, 2))
    def rete(self, P, cella, alto=False, giri=1, chiusa=True):
        """Anelli P (k, seg, 3) uniti; il primo e l'ultimo, se ridotti a un punto, diventano una punta. cella None = UV 0-1."""
        k, n = P.shape[:2]; b = len(self.V); punta = [np.ptp(P[j], axis=0).max() < 1e-7 for j in (0, -1)]
        self.V = np.vstack([self.V, P.reshape(-1, 3)]); F = []; UV = []
        e = np.abs(P[..., :2]).max((0, 1)) + 1e-9; lung = np.r_[0, np.cumsum(np.linalg.norm(np.diff(P[:, 0], axis=0), axis=1))]; lung = lung / max(lung[-1], 1e-9)
        for j in range(k - 1):
            for i in range(n if chiusa else n - 1):
                i2 = (i + 1) % n; q = [(j, i, i), (j, i2, i + 1), (j + 1, i2, i + 1), (j + 1, i, i)]
                if j == 0 and punta[0]: q = [(0, 0, i + .5), q[2], q[3]]
                elif j == k - 2 and punta[1]: q = [q[0], q[1], (k - 1, 0, i + .5)]
                st = [(.5 + .5 * P[a, c, 0] / e[0], .5 + .5 * P[a, c, 1] / e[1]) if alto else ((s * giri / n) % 1 if s < n / giri * (1 + int(i * giri / n)) else 1.0, lung[a]) for a, c, s in q]
                F.append([b + a * n + c for a, c, _ in q] + [-1] * (4 - len(q))); UV.append(st + [(0, 0)] * (4 - len(q)))
        UV = np.array(UV, float); self.F = np.vstack([self.F, F]); self.UV = np.concatenate([self.UV, _uv_pezzo(cella, UV) if cella else UV]); return self
    def giro(self, prof, cella, seg, k, lobi=None, sc=(1, 1), alto=False, giri=1):
        R = _liscia(prof, k); a = np.arange(seg) * 2 * math.pi / seg; f = lobi(a[None, :], R[:, 1:2]) if lobi else 1.0
        r = R[:, :1] * f; return self.rete(np.stack([r * np.cos(a) * sc[0], r * np.sin(a) * sc[1], np.broadcast_to(R[:, 1:2], (k, seg))], -1), cella, alto, giri)
    def filo(self, pts, raggi, cella, seg=5):
        pts = [Vector(p) for p in pts]; an = []; u = None
        for j, p in enumerate(pts):
            d = (pts[min(j + 1, len(pts) - 1)] - pts[max(j - 1, 0)]).normalized(); u = d.orthogonal() if u is None else u - d * u.dot(d); u.normalize(); w = d.cross(u)
            an.append([tuple(p + (u * math.cos(b) + w * math.sin(b)) * raggi[j]) for b in (2 * math.pi * i / seg for i in range(seg))])
        an = [[tuple(pts[0])] * seg] + an + [[tuple(pts[-1])] * seg]; return self.rete(np.array(an), cella)

PROFILI = {   # (raggio, quota) dal basso in alto, misura 1 = raggio del pezzo
    'pera': [(0, -.92), (.42, -.97), (.82, -.72), (.95, -.3), (.84, .12), (.58, .5), (.43, .85), (.33, 1.12), (.14, 1.22), (0, 1.17)],
    'cedro': [(0, -1.12), (.3, -1.05), (.68, -.75), (.9, -.25), (.88, .25), (.66, .7), (.34, 1.0), (.17, 1.14), (.1, 1.26), (0, 1.3)],
    'castagna': [(0, -.52), (.55, -.52), (.95, -.25), (1.02, .08), (.82, .45), (.45, .75), (.16, .95), (.05, 1.1), (0, 1.12)],
    'acino': [(0, -1.08), (.55, -.9), (.95, -.4), (1, .1), (.82, .62), (.42, .97), (0, 1.08)],
    'rapa': [(0, -1.75), (.05, -1.35), (.16, -1.02), (.6, -.78), (.96, -.3), (1, .1), (.78, .5), (.36, .66), (0, .62)],
    'cipolla': [(0, -.88), (.3, -.86), (.78, -.6), (1.0, -.08), (.86, .4), (.46, .74), (.17, .98), (.11, 1.25), (.13, 1.45), (0, 1.48)],
    'aglio': [(0, -.72), (.5, -.72), (.95, -.38), (.98, .02), (.62, .5), (.22, .85), (.12, 1.2), (.1, 1.6), (0, 1.62)],
    'pane': [(0, -.5), (.72, -.5), (.95, -.4), (1.03, -.12), (.94, .16), (.68, .4), (.34, .52), (0, .55)],
    'formaggetta': [(0, -.42), (.7, -.42), (.93, -.33), (1.0, 0), (.93, .33), (.7, .42), (0, .44)],
    'provola': [(0, -1.32), (.36, -1.26), (.76, -.92), (.92, -.42), (.84, .1), (.56, .6), (.3, .92), (.3, 1.05), (.42, 1.22), (.4, 1.42), (0, 1.52)],
    'prosciutto': [(0, -1.5), (.36, -1.45), (.66, -1.12), (.78, -.6), (.72, -.1), (.52, .35), (.33, .72), (.21, 1.0), (.18, 1.15), (.23, 1.28), (.16, 1.38), (0, 1.4)],
    'salsiccia': [(0, -1.02), (.24, -1.0), (.8, -.78), (1, -.35), (1, .35), (.8, .78), (.24, 1.0), (0, 1.02)],
    'granello': [(0, -1), (.8, -.5), (.8, .5), (0, 1)],
    'fiasca': [(0, -1.42), (.46, -1.44), (.84, -1.2), (1.03, -.72), (.97, -.22), (.66, .16), (.36, .44), (.27, .78), (.31, 1.12), (.37, 1.42), (.33, 1.68), (.17, 1.84), (0, 1.86)],   # la stessa zucca sul banco: ventre, strozzatura, collo lungo
    'lagenaria': [(0, -1.5), (.5, -1.42), (.95, -.95), (1.02, -.45), (.78, .02), (.42, .38), (.36, .62), (.5, .95), (.44, 1.25), (.2, 1.42), (.1, 1.55), (0, 1.56)],
}
_FORME = {}
def _foglia(f, cella, a, via, largo, nu, nv, coppa=.2, onda=.06, fase=0.0):
    """Foglia aperta (una faccia sola, il dritto in alto): via = tre punti (distanza, quota) della costa, largo = mezza larghezza."""
    P = np.zeros((nv, nu, 3)); (r0, z0), (r1, z1), (r2, z2) = via
    for j in range(nv):
        t = j / (nv - 1); R = (1 - t) ** 2 * r0 + 2 * t * (1 - t) * r1 + t * t * r2; Z = (1 - t) ** 2 * z0 + 2 * t * (1 - t) * z1 + t * t * z2
        dr, dz = (1 - t) * (r1 - r0) + t * (r2 - r1), (1 - t) * (z1 - z0) + t * (z2 - z1); l = math.hypot(dr, dz) + 1e-9; w = largo * math.sin(math.pi * (.1 + .74 * t)) ** .7
        for h in range(nu):
            u = h / (nu - 1) * 2 - 1; su = coppa * u * u * w + onda * abs(u) * math.sin(5.1 * h + 2.7 * j + fase) + (.5 * onda * math.sin(3 * h + fase) if j == nv - 1 else 0)
            x, y, z = R - su * dz / l - .3 * largo * u * u * t * t, u * w, Z + su * dr / l; P[j, h] = (x * math.cos(a) - y * math.sin(a), x * math.sin(a) + y * math.cos(a), z)
    b = len(f.V); f.V = np.vstack([f.V, P.reshape(-1, 3)]); giro_ = ((0, 0), (1, 0), (1, 1), (0, 1)); celle = [(j, h) for j in range(nv - 1) for h in range(nu - 1)]
    f.F = np.vstack([f.F, [[b + (j + dj) * nu + h + dh for dj, dh in giro_] for j, h in celle]])
    f.UV = np.concatenate([f.UV, _uv_pezzo(cella, np.array([[((h + dh) / (nu - 1), (j + dj) / (nv - 1)) for dj, dh in giro_] for j, h in celle], float))])

# pagnotte: (casella, larghezza, profondita', altezza, storture); i tagli stanno negli stessi punti dell'immagine della crosta
PAGNOTTE = {'pagnotta_0': ('pane', 1, .96, 1, .03), 'pagnotta_1': ('pane_b', 1.16, .8, .95, .035), 'pagnotta_2': ('pane_c', 1.02, .9, 1.22, .05), 'pagnotta_3': ('pane_b', 1.02, .97, .72, .045), 'pagnotta_4': ('pane_c', 1.24, .74, .98, .04)}
def _taglio_crosta(cella, s, t):
    """Distanza (0-1 dentro il taglio) dai tagli della crosta nel punto (s, t) della casella."""
    x, y = s - .5, t - .5
    if cella == 'pane': return np.where(np.hypot(x, y) < .32, np.minimum(np.abs(x), np.abs(y)), 9)
    if cella == 'pane_b': return np.where(np.abs(y) < .27, np.min([np.abs(x + .25 * y - c) for c in (-.2, 0, .2)], 0), 9)
    return np.where(np.abs(x) < .34, np.abs(y - .25 * x * x), 9)
def forma_pezzo(tipo, cella, q):
    """Modello di un pezzo: q = 2 da vicino, 1 pezzi piccoli o in secondo piano, 0 da lontano."""
    k = (tipo, cella, q)
    if k in _FORME: return _FORME[k]
    f = Forma(); r = random.Random(repr((tipo, cella)))
    onde = lambda n, forza: (lambda a, z: 1 + forza * np.cos(n * a))
    if tipo == 'mela':
        seg, t = ((14, [0, .09, .2, .34, .5, .65, .78, .88, .95, 1]) if q == 2 else (10, [0, .1, .25, .45, .65, .82, .93, 1]) if q else (6, [0, .28, .58, .85, 1]))
        fi = math.pi * (1 - np.array(t)); d = 1 - .46 * np.exp(-(fi / .4) ** 2) - .16 * np.exp(-((math.pi - fi) / .35) ** 2)
        a = np.arange(seg) * 2 * math.pi / seg; R = (d * np.sin(fi))[:, None] * (1 + .025 * np.cos(5 * a) * np.clip(-np.cos(fi), 0, 1)[:, None] + .03 * np.cos(a)); R[0] = R[-1] = 0
        f.rete(np.stack([R * np.cos(a), R * np.sin(a), np.repeat((.93 * d * np.cos(fi))[:, None], seg, 1)], -1), cella)
        if q: f.filo([(0, 0, .45), (.02, .02, .8), (.12, .03, 1.12)], [.045, .035, .06], 'picciolo', 4)
    elif tipo in ('pera', 'cedro'):
        f.giro(PROFILI[tipo], cella, *((14, 11) if q == 2 else (6, 6)), lobi=lambda a, z: 1 + .035 * np.cos(2 * a + z))
        if q and tipo == 'pera': f.filo([(0, 0, 1.1), (.05, 0, 1.4), (.2, .05, 1.65)], [.05, .04, .06], 'picciolo', 4)
    elif tipo == 'castagna': f.giro(PROFILI[tipo], cella, *((8, 7) if q else (4, 4)), sc=(1, .72))
    elif tipo == 'acino': f.giro(PROFILI[tipo], cella, *((8, 5) if q == 2 else (4, 3)))
    elif tipo in ('cipolla', 'aglio', 'rapa'):
        f.giro(PROFILI[tipo], cella, *((14, 11) if q == 2 else (10, 9) if q else (6, 6)), lobi=onde(8, .05) if tipo == 'aglio' and q else onde(3, .025))
        if tipo == 'rapa':
            for i in range(4 if q else 2): a = i * 1.7; f.filo([(.1 * math.cos(a), .1 * math.sin(a), .55), (.22 * math.cos(a), .22 * math.sin(a), .95), (.5 * math.cos(a), .5 * math.sin(a), 1.3)], [.07, .05, .02], 'foglia', 4 if q else 3)
    elif tipo in PAGNOTTE:   # pagnotte tutte diverse: storte, coi tagli che si aprono sulla crosta
        _, lx, ly, lz, st = PAGNOTTE[tipo]; f1, f2, f3 = (r.uniform(0, 6) for _ in range(3))
        f.giro(PROFILI['pane'], cella, *((24, 12) if q else (9, 6)), lobi=lambda a, z: 1 + st * np.cos(2 * a + f1) + st * np.cos(3 * a + f2) + .6 * st * np.cos(5 * a + f3), sc=(lx, ly), alto=True)
        e = np.abs(f.V[:, :2]).max(0); d = _taglio_crosta(cella, .5 + .5 * f.V[:, 0] / e[0], .5 + .5 * f.V[:, 1] / e[1]); alto_ = f.V[:, 2] > .1
        f.V[:, 2] = f.V[:, 2] * lz * (1 + .1 * np.cos(np.arctan2(f.V[:, 1], f.V[:, 0]) + f3) * np.hypot(f.V[:, 0], f.V[:, 1])) + (np.where(alto_, .045 * np.exp(-((d - .085) / .04) ** 2) - .025 * np.exp(-(d / .035) ** 2), 0) if q else 0)
    elif tipo.startswith('cavolo_orto'):   # la palla di quello del banco, con le foglie esterne aperte fino a terra
        b_ = forma_pezzo('cavolo', 'cavolo', 1) if q else Forma().giro([(0, -.6), (.8, -.45), (1.0, .1), (.72, .66), (0, .95)], 'cavolo', 8, 5, alto=True); f.V = b_.V + (0, 0, .78); f.F = b_.F; f.UV = b_.UV; n = 7 + int(tipo[-1]) % 2
        for i in range(n):
            a = 2 * math.pi * i / n + r.uniform(-.2, .2); L = r.uniform(1.75, 2.35); su = r.uniform(.55, 1.15)
            _foglia(f, 'cavolo', a, ((.3, .12), (L * .62, su * 1.25), (L, su * (.35 if i % 2 else .8))), r.uniform(.72, .95), *((5, 5) if q else (3, 3)), .3, .07 if q else .03, r.uniform(0, 6))
    elif tipo.startswith('insalata'):   # cespo: foglie piccole dritte al centro, larghe e arricciate fuori
        for quante, via, largo in ((5, ((.03, 0), (.46, .55), (-.02, .84)), .36), (6, ((.06, 0), (.55, .5), (.62, .9)), .44), (8, ((.08, .03), (.75, .55), (1.22, .3)), .5)):
            quante -= 0 if q else 2; largo *= 1 if q else 1.3
            for i in range(quante):
                k = r.uniform(.86, 1.14); _foglia(f, 'insalata', 2 * math.pi * i / quante + quante + r.uniform(-.2, .2), [(a * k, b * r.uniform(.85, 1.12)) for a, b in via], largo * r.uniform(.9, 1.1), *((5, 5) if q else (3, 3)), .25, .075 if q else .03, r.uniform(0, 6))
    elif tipo == 'foglia_zucca':   # grande foglia a cinque lobi larghi, incavata al picciolo (x = -0,3)
        lati = 25 if q else 10; a = np.arange(lati) * 2 * math.pi / lati; R = 1 + .1 * np.cos(5 * a) - .5 * np.exp(-((a - math.pi) / .3) ** 2); an = [[(-.3, 0, 0)] * lati]
        for q_ in (.5, 1) if q else (1,): an.append(np.stack([-.3 * (1 - q_) + q_ * R * np.cos(a), q_ * R * np.sin(a), .16 * q_ * np.cos(5 * a) * .6 + (.14 if q_ < 1 else -.05) + .05 * np.sin(3 * a)], -1).tolist())
        f.rete(np.array(an), cella, alto=True)
    elif tipo in ('pane', 'filone', 'panino'):
        f.giro(PROFILI['pane'], cella, *((22, 12) if q == 2 else (9, 6)), lobi=lambda a, z: 1 + .025 * np.cos(2 * a + 1) + .02 * np.cos(3 * a + 5 * z), alto=True)
        if tipo == 'filone': f.V = np.stack([f.V[:, 0] * 3.4, f.V[:, 1] * (1 - .25 * f.V[:, 0] ** 2), f.V[:, 2] * 1.3 * (1 - .3 * f.V[:, 0] ** 2)], -1)
    elif tipo == 'formaggetta': f.giro(PROFILI[tipo], cella, *((20, 11) if q == 2 else (8, 5)))
    elif tipo in ('provola', 'prosciutto'):
        f.giro(PROFILI[tipo], cella, *((22, 20) if q else (9, 9)), sc=(1, .66) if tipo == 'prosciutto' else (1, 1), lobi=(lambda a, z: 1 + .07 * np.cos(a + .8 * z) + .03 * np.cos(3 * a + 2 * z)) if tipo == 'prosciutto' else onde(4, .02))
    elif tipo == 'salsiccia': f.giro([(a, b * 1.7) for a, b in PROFILI[tipo]], cella, *((16, 15) if q else (6, 5)))
    elif tipo == 'granello': f.giro([(a * .62, b) for a, b in PROFILI[tipo]], cella, 5, 4)
    elif tipo == 'lagenaria': f.giro(PROFILI[tipo], cella, *((18, 18) if q == 2 else (14, 11) if q else (8, 9)))
    elif tipo == 'fiasca':   # zucca a fiasco in piedi: ventre a spicchi appena segnati, collo piegato da un lato, picciolo secco
        piega = lambda z: .30 * max(0.0, z + .1) ** 1.7 * .42; b = len(f.V)
        f.giro(PROFILI[tipo], cella, *((20, 20) if q == 2 else (9, 10)), lobi=lambda a, z: 1 + (.022 * np.cos(5 * a + .4) + .02 * np.cos(2 * a + 1)) * np.clip(.6 - z, 0, 1))
        f.V[b:, 0] += [piega(z) for z in f.V[b:, 2]]; x = piega(1.84)
        f.filo([(x - .02, 0, 1.76), (x + .02, 0, 1.98), (x + .11, .03, 2.2), (x + .26, .06, 2.34)], [.15, .085, .07, .095], 'picciolo', 6 if q == 2 else 3)
    elif tipo == 'ciambella':
        A, B = (20, 10) if q else (9, 5); a = np.arange(A) * 2 * math.pi / A; b = np.arange(B + 1) * 2 * math.pi / B - math.pi / 2
        R = .72 + .3 * np.cos(b)[:, None]; f.rete(np.stack([R * np.cos(a), R * np.sin(a), np.repeat(.3 * np.sin(b)[:, None], A, 1)], -1), cella, alto=True)
    elif tipo == 'carbone':
        n = 9; a = np.arange(n) * 2 * math.pi / n; b = np.linspace(-math.pi / 2, math.pi / 2, 7); R = np.array([[r.uniform(.82, 1.06) for _ in a] for _ in b])
        R[0] = R[-1] = .85; C = np.cos(b)[:, None]; C[0] = C[-1] = 0; f.rete(np.stack([R * C * np.cos(a), R * C * np.sin(a), R * np.sin(b)[:, None] * .8], -1), None)
    elif tipo == 'cavolo':
        s = 18 if q == 2 else 12 if q else 8; f.giro([(0, -.8), (.5, -.7), (.8, -.2), (.82, .2), (.6, .6), (.3, .78), (0, .84)], 'cavolo', s, 9 if q == 2 else 6 if q else 5, alto=True, lobi=onde(5, .03))
        for strato, (quante, raggio, su, apre) in enumerate(((4, .88, 1.45, .0), (4, .95, 1.05, .08), (5, 1.02, .5, .35)) if q == 2 else ((4, .9, 1.3, .03), (4, .98, .8, .2)) if q else ((4, .92, .95, .1),)):
            nu, nv = (9, 8) if q == 2 else (6, 5) if q else (4, 3)   # foglie avvolte: dal torso in su, bordo ondulato che si stacca
            for i in range(quante):
                a0 = 2 * math.pi * i / quante + strato * .6 + r.uniform(-.15, .15); P = np.zeros((nv, nu, 3)); f0 = r.uniform(0, 6)
                for j in range(nv):
                    t = j / (nv - 1); el = -1.25 + t * (1.25 + su)
                    for h in range(nu):
                        u = h / (nu - 1) * 2 - 1; largo = 1.3 * math.sin(math.pi * (.14 + .66 * t)) ** .6
                        bordo = max(abs(u) ** 3, max(0, t - .7) / .3); R = raggio + apre * t ** 3 * .5 + .07 * bordo + .035 * bordo * math.sin(u * 7 + t * 6 + f0)
                        az = a0 + u * largo / max(.45, math.cos(el)); P[j, h] = (R * math.cos(el) * math.cos(az), R * math.cos(el) * math.sin(az), R * math.sin(el))
                b = len(f.V); f.V = np.vstack([f.V, P.reshape(-1, 3)])
                F = [[b + j * nu + h, b + j * nu + h + 1, b + (j + 1) * nu + h + 1, b + (j + 1) * nu + h] for j in range(nv - 1) for h in range(nu - 1)]
                UV = [[(h2 / (nu - 1), j2 / (nv - 1)) for j2, h2 in ((j, h), (j, h + 1), (j + 1, h + 1), (j + 1, h))] for j in range(nv - 1) for h in range(nu - 1)]
                f.F = np.vstack([f.F, F]); f.UV = np.concatenate([f.UV, _uv_pezzo('cavolo', np.array(UV, float))])
    else: raise KeyError(tipo)
    _FORME[k] = f; return f

PEZZI_CONTI = False   # True = stampa i triangoli per tipo di pezzo
DIREZIONI_VISTA = np.array([(math.cos(e) * math.cos(a), math.cos(e) * math.sin(a), math.sin(e)) for e in (math.radians(5), math.radians(22), math.radians(45), math.radians(68))
                            for a in (math.pi * (k + .5 * (e > .5)) / 5 for k in range(10))] + [(0, 0, 1)])
class Pezzi:
    """Raccoglie i pezzi di un banco. Ogni pezzo ha una forma da vicino e una semplice da lontano (stesso posto, stessa
    casella); nei mucchi si tolgono i triangoli che nessuno puo' vedere: da ogni faccia si guarda verso l'esterno in 41
    direzioni e se sono tutte chiuse (o tutte meno una) da altri pezzi (o dal contenitore) la faccia sparisce."""
    def __init__(self, m): self.m = m; self.L = []
    def metti(self, tipo, cella, M, q=2, mucchio=True, sempre=False, soloqui=False):   # soloqui = da lontano non c'e'
        self.L.append((tipo, cella, np.array(self.m.M @ M), q, mucchio, sempre, None, soloqui))
    def grezza(self, f, M, mucchio=True, semplice=None):   # senza versione semplice si disegna sempre
        self.L.append((f, None, np.array(self.m.M @ M), 2, mucchio, semplice is None, semplice, False))
    def _monta(self, lontano, ostacolo):
        V, F, UV, S, Q, K, B = [], [], [], [], [], [], []; b = 0
        for tipo, cella, M, q, mucchio, sempre, sempl, soloqui in self.L:
            if lontano and (sempre or soloqui): continue
            f = (sempl if lontano else tipo) if isinstance(tipo, Forma) else forma_pezzo(tipo, cella, 0 if lontano else q)
            V.append(f.V @ M[:3, :3].T + M[:3, 3]); F.append(np.where(f.F < 0, -1, f.F + b)); UV.append(f.UV); b += len(f.V)
            K.append(np.full(len(f.F), (math.sin(float(M[:3, 3] @ (12.9898, 78.233, 37.719))) * 43758.5453) % 1 * .98 + .01))   # tono del pezzo: uguale da vicino e da lontano
            B.append(np.full(len(f.F), tipo in ('pane', 'filone', 'ciambella', 'cavolo', 'formaggetta') or tipo in PAGNOTTE if isinstance(tipo, str) else False))
            S.append(np.full(len(f.F), sempre)); Q.append(np.full(len(f.F), mucchio))
        if not V: return None
        V, F, UV, S, Q, K = np.vstack(V), np.vstack(F), np.concatenate(UV), np.concatenate(S), np.concatenate(Q), np.concatenate(K)
        lista = [f[:3] if f[3] < 0 else f for f in F.tolist()]; tre = F[:, 3] < 0
        P2 = np.where(tre, F[:, 2], F[:, 3]); N = np.cross(V[F[:, 2]] - V[F[:, 0]], V[P2] - V[F[:, 1]]); N /= np.linalg.norm(N, axis=1)[:, None] + 1e-12
        C = (V[F[:, 0]] + V[F[:, 1]] + V[F[:, 2]] + np.where(tre[:, None], 0, V[P2])) / np.where(tre, 3, 4)[:, None]
        alberi = [BVHTree.FromPolygons(V.tolist(), lista, all_triangles=False, epsilon=0.0)] + ([ostacolo] if ostacolo else [])
        D = N @ DIREZIONI_VISTA.T; ordine = np.argsort(-D, axis=1); dirs = [Vector(d) for d in DIREZIONI_VISTA]; tieni = np.ones(len(F), bool)
        area = np.linalg.norm(np.cross(V[F[:, 2]] - V[F[:, 0]], V[P2] - V[F[:, 1]]), axis=1) / 2; Q &= area < 6e-4   # le facce grandi restano: basta un angolo in vista
        for i in np.nonzero(Q)[0].tolist():
            o = Vector(C[i] + N[i] * .0006); vista = 0
            for k in ordine[i].tolist():
                if D[i, k] < .02: break
                if all(t.ray_cast(o, dirs[k], .7)[0] is None for t in alberi):
                    vista += 1
                    if vista == 2: break
            tieni[i] = vista == 2
        largo = np.concatenate(B); acceso = np.zeros(len(V), bool); acceso[F[tieni][F[tieni] >= 0]] = True   # pezzi grandi: anche le facce accanto a quelle in vista (niente buchini)
        tieni |= largo & np.where(F < 0, False, acceso[F]).any(1)
        if PEZZI_CONTI:   # triangoli rimasti per tipo di pezzo
            T_ = np.concatenate([np.full(len(((q[6] if lontano else q[0]) if isinstance(q[0], Forma) else forma_pezzo(q[0], q[1], 0 if lontano else q[3])).F), k) for k, q in enumerate(self.L) if not (lontano and (q[5] or q[7]))])
            per = {}
            for k in T_[tieni].tolist(): n = self.L[k][0]; n = n if isinstance(n, str) else 'altro'; per[n] = per.get(n, 0) + 1
            print('   facce', 'lontano' if lontano else 'vicino', per, 'pezzi visti', len(set(T_[tieni].tolist())), 'su', len(self.L))
        F, UV, S = F[tieni], UV[tieni], S[tieni]; usati, inv = np.unique(F[F >= 0], return_inverse=True); G = F.copy(); G[F >= 0] = inv
        return V[usati], G, UV, S, K[tieni]
    def oggetti(self, nome, coll, Mw, vicino=('merci_vicino', 'merci_pezzi'), lontano_=('merci_lontano',)):
        """Due oggetti: NOME_pezzi (da vicino) e NOME_lontano (non si vede nei render; il sito sceglie quale disegnare)."""
        if not self.L: return
        ost = BVHTree.FromBMesh(self.m.bm) if len(self.m.bm.faces) else None; conta = []
        for lontano in (False, True):
            r = self._monta(lontano, ost)
            if r is None: continue
            V, F, UV, S, K = r; me = bpy.data.meshes.new(nome + ('_lontano' if lontano else '_pezzi'))
            me.from_pydata(V.tolist(), [], [f[:3] if f[3] < 0 else f for f in F.tolist()])
            me.uv_layers.new(name='Float2').data.foreach_set('uv', UV[F >= 0].astype(np.float32).ravel())
            for n in (lontano_ if lontano else vicino): me.materials.append(MAT[n])
            me.attributes.new('tono_pezzo', 'FLOAT', 'FACE').data.foreach_set('value', K.astype(np.float32))   # letto da esporta_borgo.py
            me.polygons.foreach_set('material_index', (S & (not lontano)).astype(np.int32)); me.polygons.foreach_set('use_smooth', np.ones(len(F), bool)); me.update()
            ob = bpy.data.objects.new(me.name, me); coll.objects.link(ob); ob.matrix_world = Mw; ob.hide_render = lontano
            conta.append(int((F >= 0).sum() - 2 * len(F)))
        print(f"  {nome}: {len(self.L)} pezzi, triangoli da vicino {conta[0]}, da lontano {conta[1] if len(conta) > 1 else 0}")
    def in_bm(self, mi):
        """Tutto dentro la geometria del sacco o del forno (una sola versione)."""
        r = self._monta(False, None)
        if r is None: return
        V, F, UV, _, K = r; bm = self.m.bm; tono = bm.faces.layers.float.get('tono_pezzo') or bm.faces.layers.float.new('tono_pezzo'); self.m.uv = bm.loops.layers.uv.verify()
        if self.m.sua is not None: self.m.sua = bm.faces.layers.int.get('uv_sua')
        vs = [bm.verts.new(v) for v in V.tolist()]; uv = self.m.uv; sua = self.m.sua
        for f, st, k in zip(F.tolist(), UV.tolist(), K.tolist()):
            fa = bm.faces.new([vs[i] for i in f if i >= 0]); fa[tono] = k; fa.material_index = mi; fa.smooth = True
            if sua is not None: fa[sua] = 1
            for l, c in zip(fa.loops, st): l[uv].uv = c

def impila(g, raggi, rx, ry, colmo, tondo=True, contatto=0.95, prove=260):
    """Posa i pezzi uno alla volta nel punto piu' basso che trova: ognuno tocca il fondo o quelli gia' posati. rx, ry =
    mezze misure del contenitore, colmo(rho) = quota massima dei centri (rho 0 al centro, 1 al bordo). Si ferma quando non
    ci sta piu' niente. Restituisce [(centro, raggio)] (fondo a quota 0)."""
    C = np.zeros((0, 4)); fuori = []
    for r in raggi:
        u = np.array([g.random() for _ in range(2 * prove)]).reshape(2, -1)
        if tondo: q = np.sqrt(u[0]); X = np.stack([(rx - r) * q * np.cos(6.2832 * u[1]), (ry - r) * q * np.sin(6.2832 * u[1])], -1)
        else: X = (u.T * 2 - 1) * (max(rx - r, 1e-4), max(ry - r, 1e-4))
        z = np.full(prove, r)
        if len(C):
            d2 = ((X[:, None, :] - C[None, :, :2]) ** 2).sum(-1); s = (C[None, :, 3] + r) * contatto
            z = np.maximum(z, np.where(d2 < s * s, C[None, :, 2] + np.sqrt(np.maximum(0, s * s - d2)), 0).max(1))
        rho = np.hypot(X[:, 0] / rx, X[:, 1] / ry) if tondo else np.maximum(np.abs(X[:, 0]) / rx, np.abs(X[:, 1]) / ry)
        ok = z <= colmo(rho) + r
        if not ok.any(): break
        i = int(np.argmin(np.where(ok, z, 9))); C = np.vstack([C, (X[i, 0], X[i, 1], z[i], r)]); fuori.append(((X[i, 0], X[i, 1], z[i]), r))
    return fuori

def _caso(g, forte=3.1): return RZ(g.uniform(0, 6.28)) @ RX(g.uniform(-forte, forte)) @ RZ(g.uniform(0, 6.28))
def _misura(g, r): return Matrix.Diagonal((r * g.uniform(.94, 1.06), r * g.uniform(.94, 1.06), r * g.uniform(.92, 1.06), 1))
def riempi_vero(p, M, tipo, celle, r, rx, ry, alto, tondo=True, forte=3.1, q=2, n=400, varia=.12, fondo=True, sc=1.0, sempre=False):
    """Riempie un contenitore (M = centro del fondo interno) con pezzi veri: alto = quota del colmo sopra il fondo."""
    g = p.m.rng; sc *= {'pera': .92, 'cedro': .9, 'cipolla': .92, 'rapa': .92}.get(tipo, 1.0)   # forme piu' lunghe della sfera d'ingombro
    if fondo:   # paglia scura in basso: chiude i vuoti fra i pezzi
        f = Forma(); a = np.arange(14) * 2 * math.pi / 14 if tondo else np.array([.25, .75, 1.25, 1.75]) * math.pi; k = 1.0 if tondo else 1.41
        f.rete(np.array([[(0, 0, .004)] * len(a), [(rx * k * math.cos(b), ry * k * math.sin(b), .004) for b in a]])[::-1], 'paglia', alto=True); p.grezza(f, M)
    for (c, r_) in impila(g, [r * g.uniform(1 - varia, 1 + varia) for _ in range(n)], rx, ry, lambda h: alto * (1 - .8 * np.minimum(1, h) ** 2.2), tondo):
        p.metti(tipo, g.choice(celle), M @ T(*c) @ _caso(g, forte) @ _misura(g, r_ * sc), q, sempre=sempre)

MELE_ROSSE, MELE_VERDI = ('mela_a', 'mela_a', 'mela_b', 'mela_c'), ('mela_verde', 'mela_verde', 'mela_verde_b')
def grappolo(p, M, celle, L=0.17, R=0.052, r=0.0135):
    """Grappolo coricato lungo x: acini fitti attorno al raspo (nucleo scuro sottile), picciolo che esce in testa."""
    g = p.m.rng; k = 0; quota = 0.0; f = Forma()
    largo = lambda u: R * (math.sin(math.pi * min(1, .16 + .5 * u)) if u < .5 else math.cos((u - .5) * 2.7)) * (1 if u < .97 else .7)
    f.giro([(0, -.02), (.5 * R, .02 * L), (.72 * R, .3 * L), (.45 * R, .7 * L), (0, .92 * L)], 'ombra', 7, 5); p.grezza(f, M @ RY(math.pi / 2))
    f = Forma(); f.filo([(0, 0, 0), (-.03, .006, .004), (-.055, .002, .014)], [.004, .003, .0045], 'picciolo', 5); p.grezza(f, M)
    while quota < 1:
        rr_ = max(.006, largo(quota)); a = k * 2.39996; q = r * g.uniform(.86, 1.1); d = rr_ * g.uniform(.9, 1.04)
        p.metti('acino', g.choice(celle), M @ T(quota * L, d * math.cos(a), d * math.sin(a)) @ _caso(g) @ Matrix.Scale(q, 4)); k += 1
        quota += (3.3 * r * r) / (2 * math.pi * rr_ * L)
def grappoli(p, M, celle, rx, ry, alto):
    g = p.m.rng; riempi_vero(p, M, 'acino', celle, .012, rx, ry, .001, n=0)
    for i, (c, r_) in enumerate(impila(g, [.052] * 14, rx * 1.02, ry * 1.02, lambda h: alto * (1 - .6 * h * h), contatto=.98)):
        a = g.uniform(0, 6.28); grappolo(p, M @ T(c[0], c[1], c[2] - .004) @ RZ(a) @ RY(g.uniform(-.1, .28)) @ T(-.075, 0, 0), celle)

# --- un banco per ogni merce: x 0-2,6 lungo il banco, y 0 (cliente) - 1,05, piano a quota 0,9 ---
def banco_frutta(m):
    g = m.rng; p = m.pezzi; m.piano(0.12, 2.48)
    for (x, y, dove, tipo, celle, r) in ((0.42, 0.27, 'cassa', 'mela', MELE_ROSSE, 0.04), (1.0, 0.25, 'cesta', 'uva', ('uva_nera', 'uva_nera', 'uva_nera_b'), 0), (1.58, 0.28, 'cassa', 'pera', ('pera', 'pera', 'pera_b'), 0.036),
                                         (2.17, 0.25, 'cesta', 'mela', MELE_VERDI, 0.04), (0.5, 0.7, 'cesta', 'cedro', ('cedro',), 0.044), (1.07, 0.71, 'cassa', 'castagna', ('castagna', 'castagna', 'castagna_b'), 0.021),
                                         (1.66, 0.71, 'cesta', 'uva', ('uva_bianca', 'uva_bianca', 'uva_bianca_b'), 0), (2.2, 0.7, 'cassa', 'mela', MELE_ROSSE[::-1] + ('mela_b',), 0.042)):
        x += g.uniform(-0.03, 0.03); y += g.uniform(-0.02, 0.02); rot = 0
        if dove == 'cesta': m.cesta((x, y, 0), 0.23, 0.13); rx = ry = 0.2; z = 0.045
        else: w = g.uniform(0.48, 0.54); rot = g.uniform(-0.09, 0.09); m.cassa((x, y, 0), w, 0.38, 0.12, rot); rx, ry = w / 2 - 0.02, 0.17; z = 0.02
        Mc = T(x, y, z) @ RZ(rot)
        if tipo == 'uva': grappoli(p, Mc, celle, rx, ry, 0.15)
        else: riempi_vero(p, Mc, tipo, celle, r, rx, ry, {'castagna': .125, 'mela': .165}.get(tipo, .155), dove == 'cesta', sc=.98)
    for i in range(3): p.metti('mela', g.choice(MELE_ROSSE), T(0.68 + .55 * i + g.uniform(-.05, .05), g.uniform(0.02, 0.04), 0.036) @ _caso(g, .9) @ _misura(g, .038))

def banco_verdura(m):
    g = m.rng; p = m.pezzi; m.piano(0.12, 2.48)
    for (c, r_) in impila(g, [g.uniform(.1, .122) for _ in range(40)], .38, .42, lambda h: .24 * (1 - .75 * h * h), False):
        p.metti('cavolo', 'cavolo', T(.52 + c[0], .46 + c[1], c[2] - .012) @ RZ(g.uniform(0, 6.28)) @ RX(g.uniform(-.6, .6)) @ Matrix.Scale(r_ * .98, 4))
    for i in range(16):   # porri a mazzi
        x = 1.0 + 0.045 * (i % 6) + g.uniform(-0.01, 0.01); z = 0.025 + 0.04 * (i // 6)
        m.tubo([(x, 0.05, z), (x + g.uniform(-0.02, 0.02), 0.34, z), (x + g.uniform(-0.05, 0.05), 0.62, z + 0.02), (x + g.uniform(-0.1, 0.1), 0.86, z + 0.03)], [0.017, 0.016, 0.024, 0.036], 'porro', 9, 0.7)
    m.cesta((1.55, 0.26, 0), 0.23, 0.12); riempi_vero(p, T(1.55, .26, .04), 'rapa', ('rapa',), .043, .2, .2, .15, forte=1.9)
    m.cassa((2.14, 0.27, 0), 0.52, 0.4, 0.12, 0.06); riempi_vero(p, T(2.14, .27, .02) @ RZ(.06), 'cipolla', ('cipolla', 'cipolla', 'cipolla_b'), .036, .24, .18, .15, False)
    for i in range(14):   # carote viola con i ciuffi
        x = 1.42 + 0.036 * (i % 9) + g.uniform(-0.01, 0.01); z = 0.03 + 0.03 * (i // 9)
        m.tubo([(x, 0.84, z), (x + g.uniform(-.01, .01), 0.74, z), (x + g.uniform(-.02, .02), 0.62, z), (x, 0.52, 0.02)], [0.021, 0.019, 0.012, 0], 'carota', 10)
        for k in range(4): m.tubo([(x, .835, z), (x + g.uniform(-.02, .02), .89, z + .02), (x + g.uniform(-.045, .045), .95, z + g.uniform(-.01, .03))], [.003, .006, .001], 'erbe', 4)
    for i in range(4):    # zucche a fiasco (lagenarie) in piedi, il collo piegato ognuna da una parte
        dy, storta, s = g.uniform(-.03, .03), g.uniform(-.25, .25), g.uniform(.068, .08)   # stessi tre numeri di prima, nello stesso ordine
        p.metti('fiasca', 'lagenaria', T(1.92 + .155 * i, .72 + dy, 1.42 * s) @ RY(storta * .3) @ RZ((.5, 2.7, -.4, 3.5)[i] + storta) @ Matrix.Scale(s, 4))
    m.M = m.base
    for x in (0.34, 0.5, 1.1, 1.95, 2.2):   # trecce di cipolle e d'aglio
        tipo = g.choice(('cipolla', 'aglio')); n = g.randint(8, 11); m.spago((x, 0.04, 2.06), (x, 0.04, 2.04 - 0.04 * n))
        for k in range(n): a = k * 2.2; p.metti(tipo, tipo, T(x + 0.03 * math.cos(a), 0.04 + 0.03 * math.sin(a), 2.0 - 0.036 * k) @ RZ(a) @ RY(-.9 + g.uniform(-.2, .2)) @ _misura(g, .031), 1, False)

def _pane(p, M, r, g, cella='pane', q=2): p.metti('pane', cella, M @ RZ(g.uniform(0, 6.28)) @ Matrix.Diagonal((r * g.uniform(.94, 1.08), r * g.uniform(.9, 1.0), r * g.uniform(.76, .92), 1)), q)
def pani_impilati(p, M, r, rx, ry, alto, tondo=True, n=60):
    """Pagnotte di forme e misure diverse, posate davvero una sull'altra: ogni pane, dove sta in equilibrio, scende dall'alto sulla superficie di
    quelli gia' posati (mappa delle quote, passo 6 mm) e s'inclina finche' il suo centro non puo' scendere di piu'."""
    g = p.m.rng; passo = .006; nx, ny = (int(2 * (e + .1) / passo) for e in (rx, ry)); H = np.zeros((nx, ny)); w = (np.arange(4) + .5) / 4
    def quota(P, x, y):
        i = np.clip(((P[:, 0] + x + rx + .1) / passo).astype(int), 0, nx - 1); k = np.clip(((P[:, 1] + y + ry + .1) / passo).astype(int), 0, ny - 1); return float((H[i, k] - P[:, 2]).max()), i, k
    for _ in range(n):
        tipo = g.choice(('pagnotta_0', 'pagnotta_1', 'pagnotta_1', 'pagnotta_2', 'pagnotta_3', 'pagnotta_4')); cella = PAGNOTTE[tipo][0]; r_ = r * g.uniform(.74, 1.12)
        S = np.array(RZ(g.uniform(0, 6.28)) @ Matrix.Diagonal((r_, r_ * g.uniform(.94, 1.04), r_ * g.uniform(.92, 1.08), 1))); f = forma_pezzo(tipo, cella, 2); V = f.V @ S[:3, :3].T
        Q = V[np.where(f.F < 0, f.F[:, [2]], f.F)]; a, b = np.meshgrid(w, w); a, b = a.ravel()[None, :, None], b.ravel()[None, :, None]   # punti fitti sulla crosta
        P = ((1 - a) * (1 - b) * Q[:, None, 0] + a * (1 - b) * Q[:, None, 1] + a * b * Q[:, None, 2] + (1 - a) * b * Q[:, None, 3]).reshape(-1, 3); posti = []
        for _ in range(70):
            u, v = g.random(), g.random(); x, y = ((rx - r_) * math.sqrt(u) * math.cos(6.2832 * v), (ry - r_) * math.sqrt(u) * math.sin(6.2832 * v)) if tondo else ((2 * u - 1) * (rx - r_), (2 * v - 1) * (ry - r_))
            z = quota(P, x, y)[0]; h = math.hypot(x / rx, y / ry) if tondo else max(abs(x) / rx, abs(y) / ry)
            if z <= alto * (1 - .7 * h * h) + .5 * r_: posti.append((z, x, y))
        meglio = None
        for z, x, y in sorted(posti)[:9]:
            tx = ty = 0.0; giro_ = .16
            while giro_ > .015:   # il centro scende finche' puo': allora poggia su almeno tre punti
                z1, a1, b1 = min((quota(P @ np.array((RX(tx + da) @ RY(ty + db)).to_3x3()).T, x, y)[0], tx + da, ty + db) for da, db in ((giro_, 0), (-giro_, 0), (0, giro_), (0, -giro_)))
                if z1 < z - 1e-5 and max(abs(a1), abs(b1)) < .6: z, tx, ty = z1, a1, b1
                else: giro_ /= 2
            if meglio is not None and z >= meglio[0]: continue
            Pr = P @ np.array((RX(tx) @ RY(ty)).to_3x3()).T; _, i, k = quota(Pr, x, y); tocca = Pr[z + Pr[:, 2] - H[i, k] < .005]
            giri = np.sort(np.arctan2(tocca[:, 1], tocca[:, 0]))   # in equilibrio solo se gli appoggi stanno tutt'intorno al centro
            if len(giri) > 5 and np.diff(np.r_[giri, giri[0] + 2 * math.pi]).max() < 2.95: meglio = (z, x, y, tx, ty)
        if meglio is None: break
        z, x, y, tx, ty = meglio; R = RX(tx) @ RY(ty); P = P @ np.array(R.to_3x3()).T; _, i, k = quota(P, x, y); z -= .003   # crosta che cede appena
        np.maximum.at(H, (i, k), P[:, 2] + z); p.metti(tipo, cella, M @ T(x, y, z) @ R @ Matrix(S.tolist()), 2)
def banco_pane(m):
    g = m.rng; p = m.pezzi; m.piano(0.12, 2.48)
    pani_impilati(p, T(.52, .47, 0), .125, .37, .42, .17, False)
    for i in range(18):   # filoni accatastati, tre strati
        z, k = ((0, i) if i < 7 else (1, i - 7) if i < 13 else (2, i - 13)); x = 1.03 + .112 * k + .056 * z
        p.metti('filone', 'filone', T(x + g.uniform(-.008, .008), .29 + g.uniform(-.03, .03), .035 + .058 * z) @ RZ(math.pi / 2 + g.uniform(-.06, .06)) @ Matrix.Diagonal((.056 * g.uniform(.92, 1.05), .056, .056 * g.uniform(.95, 1.1), 1)))
    for i in range(17):    # ciambelle una sull'altra
        z, k = ((0, i) if i < 9 else (1, i - 9) if i < 14 else (2, i - 14)); x = 1.0 + .1 * (k if z == 0 else k * 1.9 + .8 if z == 1 else k * 2.6 + 1.6); y = (.68, .84)[k % 2] if z == 0 else .76
        p.metti('ciambella', 'pane', T(x + g.uniform(-.012, .012), y + g.uniform(-.012, .012), .03 + .05 * z) @ RX(g.uniform(-.12, .12) * (z > 0)) @ RY(g.uniform(-.12, .12) * (z > 0)) @ RZ(g.uniform(0, 6)) @ Matrix.Scale(g.uniform(.086, .096), 4))
    m.cesta((2.14, 0.3, 0), 0.25, 0.16); riempi_vero(p, T(2.14, .3, .05), 'pane', ('pane',), .07, .2, .2, .001, n=0); pani_impilati(p, T(2.14, .3, .055), .068, .215, .215, .15)
    pani_impilati(p, T(2.17, .76, 0), .115, .27, .15, .13, False)

def _forma(m, c, r, h, a0=0.0, a1=2 * math.pi, R=None):
    """Forma di formaggio intera o tagliata (settore da a0 ad a1: si vede la pasta), spigoli tondi e scalzo un po' gonfio."""
    p = m.pezzi; intera = a1 - a0 > 6.28; Mb = T(*c) @ (R or Matrix.Identity(4)); b = min(0.022, h / 4)
    prof = [(1e-9 if intera else 0, 0), (r - b, 0), (r - .3 * b, .3 * b), (r, b), (r + .004, h / 2), (r, h - b), (r - .3 * b, h - .3 * b), (r - b, h), (1e-9 if intera else 0, h)]
    def scalzo(passo, pr):
        n = max(3, round((a1 - a0) / passo)); a = np.array([a0 + (a1 - a0) * i / n for i in range(n if intera else n + 1)])
        return Forma().rete(np.array([[(q * math.cos(x), q * math.sin(x), z) for x in a] for q, z in pr]), 'crosta', chiusa=intera)
    p.grezza(scalzo(.175, prof), Mb, semplice=scalzo(.45, [prof[k] for k in (0, 1, 3, 5, 7, 8)]))
    if not intera:
        for x, verso in ((a0, 1), (a1, -1)):   # facce del taglio: fascia d'angolo a ventaglio dal centro
            Q = np.array([(q * math.cos(x), q * math.sin(x), z) for q, z in prof]); st = np.array([(q / r, .1 + .8 * z / h) for q, z in prof]); f = Forma(); f.V = np.vstack([Q, [(0, 0, h / 2)]])
            F = [[len(Q), i, i + 1, -1][::1] if verso > 0 else [len(Q), i + 1, i, -1] for i in range(len(Q) - 1)]
            f.F = np.array(F); s2 = np.vstack([st, [(0, .5)]]); f.UV = _uv_pezzo('pasta', np.array([[s2[i] for i in t[:3]] + [(0, 0)] for t in F])); p.grezza(f, Mb)
def banco_formaggi(m):
    g = m.rng; p = m.pezzi
    for (x, y, r, n) in ((0.4, 0.62, 0.24, 3), (0.98, 0.72, 0.21, 2), (2.18, 0.64, 0.25, 3)):   # pile di forme
        z = 0.905
        for k in range(n): h = g.uniform(0.1, 0.13); _forma(m, (x + g.uniform(-.025, .025), y + g.uniform(-.025, .025), z), r * g.uniform(0.92, 1), h); z += h + 0.002
    a = -math.pi / 2; _forma(m, (1.56, 0.5, 0.905), 0.25, 0.15, a + 0.55, a + 5.75); _forma(m, (1.56, 0.36, 0.905), 0.24, 0.15, a - 0.3, a + 0.35)
    _forma(m, (1.56, 0.62, 1.057), 0.18, 0.1, a + 0.9, a + 6.0)
    def caciotta(x, y, z, r, cella): p.metti('formaggetta', cella, T(x, y, z + .42 * r) @ RZ(g.uniform(0, 6)) @ Matrix.Scale(r, 4))
    for (c, r_) in impila(g, [g.uniform(.05, .06) for _ in range(26)], .52, .12, lambda h: .085, False, .97):   # caciotte davanti, a due strati
        caciotta(.62 + c[0], .19 + c[1], .905 + max(0, c[2] - r_) * .52, r_, g.choice(('formaggio_fresco', 'crosta', 'provola')))
    m.cesta((2.02, 0.23, 0.905), 0.19, 0.1); riempi_vero(p, T(2.02, .23, .938), 'formaggetta', ('formaggio_fresco',), .043, .16, .16, .09, forte=.5)
    for i in range(3): _forma(m, (2.36 - 0.05 * i, 0.2 + 0.02 * i, 0.905 + 0.055 * i), 0.09, 0.055)
    for i, x in enumerate((0.4, 0.55, 0.95, 1.12, 1.6, 1.78, 2.2)):   # caciocavalli a coppie, appesi
        y = 1.42; z = g.uniform(1.68, 1.8); m.spago((x, y, 2.43), (x, y, z + 0.1)); p.metti('provola', 'provola', T(x, y, z) @ RZ(g.uniform(0, 6)) @ RX(g.uniform(-.06, .06)) @ _misura(g, .09), 2, False)

COLORI_STOFFE = ('stoffa_rossa', 'stoffa_blu', 'stoffa_ocra', 'stoffa_verde', 'stoffa_panna', 'stoffa_vino')
def _rotolo(m, a, b, r, cella):
    a, b = Vector(a), Vector(b); d = (b - a).normalized()
    m.tubo([a + d * 0.004, a, b, b - d * 0.004], [r * 0.93, r, r, r * 0.93], cella, 14)
    for p, v in ((a, -1), (b, 1)): m.tubo([p - d * v * 0.01, p + d * v * 0.012], r * 0.2, 'legno', 6)   # l'anima di legno
def banco_stoffe(m):
    g = m.rng; C = list(COLORI_STOFFE); g.shuffle(C); n = 0
    for (y0, z0, file) in ((0.68, 0.985, 3), (0.76, 1.13, 2), (0.84, 1.275, 1)):   # catasta di rotoli lungo il banco
        for k in range(file):
            q = g.uniform(-0.06, 0.06); _rotolo(m, (0.14 + q, y0 + 0.155 * k, z0), (1.3 + q + g.uniform(-.1, .06), y0 + 0.155 * k + g.uniform(-.015, .015), z0), g.uniform(0.07, 0.078), C[n % 6]); n += 1
    for k, x in enumerate((1.5, 1.68, 1.87, 2.05, 2.25, 2.41)):   # rotoli di testa verso il cliente
        _rotolo(m, (x, 0.12 + g.uniform(-.04, .05), 0.985), (x + g.uniform(-.03, .03), 0.95, 0.985), 0.08, C[(k + 2) % 6])
    for k, x in enumerate((1.6, 1.79, 1.98, 2.17)): _rotolo(m, (x, 0.22 + g.uniform(-.05, .06), 1.125), (x + g.uniform(-.03, .03), 0.98, 1.125), 0.074, C[(k + 5) % 6])
    for x, c in ((0.3, 0), (0.72, 3), (1.08, 4)):   # panni piegati a pile
        z = 0.905
        for k in range(g.randint(3, 5)):
            h = g.uniform(0.035, 0.05); q = g.uniform(-.012, .012); m.scatola((-0.17 + q, -0.13, 0), (0.17 + q, 0.13, h), C[(c + k) % 6], T(x, 0.3, z) @ RZ(g.uniform(-.08, .08))); z += h + 0.003
    for x0, x1, c, z in ((0.5, 0.98, 1, 0.42), (1.36, 1.72, 2, 0.5)):   # teli che scendono sul davanti
        m.scatola((x0, -0.03, 0.9), (x1, 0.42, 0.908), C[c]); m.telo_appeso(x0, x1, -0.05, 0.906, z, C[c], 2)
    for x0, x1, c in ((0.16, 0.78, 3), (0.92, 1.5, 0), (1.72, 2.42, 1)): m.telo_appeso(x0, x1, 1.4, 2.44, g.uniform(1.42, 1.55), C[c], 4)

def _vaso(m, c, s, tipo, cella):
    P = {'brocca': [(0, 0), (0.065, 0), (0.1, 0.08), (0.095, 0.15), (0.05, 0.22), (0.055, 0.27), (0.046, 0.27), (0.04, 0.22), (0, 0.18)],
         'orcio': [(0, 0), (0.08, 0), (0.15, 0.14), (0.155, 0.24), (0.09, 0.34), (0.105, 0.37), (0.085, 0.37), (0.07, 0.33), (0, 0.28)],
         'pentola': [(0, 0), (0.09, 0), (0.135, 0.07), (0.115, 0.15), (0.13, 0.17), (0.11, 0.17), (0.1, 0.14), (0, 0.05)],
         'scodella': [(0, 0), (0.045, 0), (0.05, 0.015), (0.105, 0.065), (0.098, 0.065), (0.04, 0.022), (0, 0.02)],
         'piatto': [(0, 0), (0.07, 0), (0.15, 0.03), (0.145, 0.036), (0.07, 0.01), (0, 0.01)]}[tipo]
    a = m.rng.uniform(0, 6.28); m.tornio([(r * s, z * s) for r, z in P], cella, c, 14)
    if tipo in ('brocca', 'pentola'):
        z0, z1, r0, r1 = (0.09, 0.25, 0.095, 0.05) if tipo == 'brocca' else (0.07, 0.15, 0.13, 0.118)
        m.tubo([(c[0] + r * s * math.cos(a), c[1] + r * s * math.sin(a), c[2] + z * s) for r, z in ((r0, z0), (r0 + 0.045, z0 + (z1 - z0) * .45), (r1 + 0.05, z1 - 0.01), (r1 - .005, z1))], 0.011 * s, cella, 5)
def banco_terrecotte(m):
    g = m.rng; K = ('terracotta', 'terracotta_scura', 'invetriata', 'maiolica', 'terracotta')
    for x in (0.3, 0.72, 1.2, 1.66, 2.24): _vaso(m, (x + g.uniform(-.04, .04), 0.82 + g.uniform(-.05, .05), 0.902), g.uniform(1.0, 1.3), 'orcio', g.choice(('terracotta', 'terracotta_scura', 'invetriata')))
    for i, x in enumerate((0.2, 0.47, 0.8, 1.05, 1.36, 1.6, 1.95, 2.35)): _vaso(m, (x + g.uniform(-.03, .03), 0.49 + g.uniform(-.06, .06), 0.902), g.uniform(0.85, 1.2), 'brocca' if i % 3 else 'pentola', K[(i * 2 + 1) % 5])
    for i, x in enumerate((0.28, 0.6, 0.98, 1.4, 1.75, 2.1, 2.38)):   # pile di scodelle e piatti davanti
        tipo, passo = (('scodella', 0.024), ('piatto', 0.016))[i % 2]; y = 0.17 + g.uniform(-.04, .06); s = g.uniform(0.85, 1.05)
        for k in range(g.randint(3, 7)): _vaso(m, (x + g.uniform(-.006, .006), y, 0.902 + passo * k), s, tipo, K[(i + k // 3 + 2) % 5])
    for x in (0.45, 1.0, 1.8, 2.2):   # brocche appese al traverso
        m.spago((x, 1.4, 2.43), (x, 1.4, 1.84)); _vaso(m, (x, 1.4, 1.58), 1.0, 'brocca', g.choice(K))
    for x in (0.85, 1.52): m.tornio([(0, 0), (0.09, 0), (0.17, 0.03), (0.165, 0.037), (0.09, 0.01), (0, 0.01)], 'maiolica', (x, 0.96, 1.07), 16, R=RX(math.radians(75)))

def _sacchetto(m, c, r, h, cella, R=None):
    """Sacchetto di tela aperto, bocca arrotolata e spezia a mucchio."""
    g = m.rng; m.tornio([(0, 0), (r * 0.88, 0), (r * 1.05, h * 0.25), (r, h * 0.7), (r * 0.93, h * 0.92), (r * 1.08, h * 0.9), (r * 1.1, h), (r * 0.95, h * 1.06), (r * 0.86, h * 0.95)], 'tela_grezza', c, 14, 2, R, storto=0.05)
    m.tornio([(r * 0.92, h * 0.93), (r * 0.6, h + r * 0.28), (r * 0.25, h + r * g.uniform(0.5, 0.62)), (0, h + r * 0.62)], cella, c, 12, 1, R, storto=0.07, alto=True)
def banco_spezie(m):
    g = m.rng; m.piano(0.12, 2.48, gradi=13)
    for (x, y, r, c) in ((0.36, 0.2, .15, 'zafferano'), (0.72, 0.17, .13, 'pepe'), (1.08, 0.21, .155, 'robbia'), (1.46, 0.18, .135, 'zenzero'), (1.83, 0.2, .15, 'cannella'), (2.22, 0.19, .15, 'farina'),
                         (0.5, 0.55, .15, 'cannella'), (0.9, 0.56, .16, 'legumi'), (1.3, 0.55, .14, 'erbe'), (1.68, 0.55, .15, 'zafferano'), (2.06, 0.57, .15, 'pepe')):
        _sacchetto(m, (x + g.uniform(-.025, .025), y + g.uniform(-.02, .02), 0), r, g.uniform(0.13, 0.19), c)
    for i, x in enumerate((0.26, 0.45, 0.66, 1.0, 1.2, 1.72, 1.95, 2.35)):   # albarelli con il coperchio di tela
        s = g.uniform(0.85, 1.2); y = 0.84 + g.uniform(-.02, .02); c = ('maiolica', 'invetriata', 'maiolica', 'terracotta')[i % 4]
        m.tornio([(0, 0), (0.06 * s, 0), (0.066 * s, 0.03), (0.055 * s, 0.1 * s), (0.066 * s, 0.18 * s), (0.05 * s, 0.2 * s)], c, (x, y, 0), 12)
        m.tornio([(0.06 * s, 0.185 * s), (0.056 * s, 0.215 * s), (0, 0.225 * s)], 'stoffa_panna', (x, y, 0), 10)
    m.M = m.base
    for x in (0.3, 0.52, 0.86, 1.3, 1.62, 2.02, 2.3):   # mazzi d'erbe secche appesi a testa in giu'
        l = g.uniform(0.2, 0.3); m.spago((x, 0.045, 2.06), (x, 0.045, 1.98))
        for k in range(6):
            a = k * 1.05 + g.uniform(-.2, .2); d = 0.055 if k else 0
            m.tubo([(x, 0.045, 2.0), (x + d * .5 * math.cos(a), 0.045 + d * .5 * math.sin(a), 1.95 - l * .4), (x + d * math.cos(a), 0.045 + d * math.sin(a), 1.98 - l)], [0.01, 0.028, 0], g.choice(('erbe', 'erbe', 'uva_nera')) if x > 1 else 'erbe', 5)

def banco_ceste(m):
    g = m.rng
    for (x, y, r, h, n) in ((0.36, 0.62, 0.27, 0.24, 3), (1.0, 0.7, 0.22, 0.2, 4), (2.2, 0.66, 0.27, 0.26, 2)):   # pile una dentro l'altra
        for k in range(n): m.cesta((x + g.uniform(-.012, .012), y, 0.902 + 0.075 * k), r * (1 - 0.02 * k), h)
    m.cesta((1.62, 0.68, 0.902), 0.24, 0.2, True); m.cesta((0.92, 0.25, 0.902), 0.17, 0.13, True); m.cesta((2.24, 0.2, 0.902), 0.15, 0.12, True)
    m.cesta((0.36, 0.2, 1.06), 0.16, 0.2, R=RX(math.radians(78))); m.cesta((1.52, 0.2, 1.1), 0.19, 0.22, R=RZ(0.4) @ RX(math.radians(80)))   # coricate: si vede dentro
    m.tornio([(0, 0), (0.2, 0.01), (0.23, 0.045), (0.215, 0.045), (0.19, 0.022), (0, 0.015)], 'intreccio', (1.92, 0.24, 0.902), 14, 2)   # vaglio
    for x, r, y in ((0.36, 0.16, 1.4), (0.86, 0.19, 1.4), (1.4, 0.15, 1.4), (1.86, 0.2, 1.4), (2.26, 0.14, 1.4), (0.6, 0.11, 0.045), (2.0, 0.12, 0.045)):
        z = 2.12 if y > 1 else 2.05; h = r * 0.9; m.spago((x, y, z), (x, y, z + 0.3 * (y > 1) + 0.01)); m.cesta((x, y, z - h - r * 0.95 - 0.02), r, h, True, RZ(g.uniform(-.7, .7)))

def _pesce(m, c, l, rot, spesso=0.32, cella='pesce', R=None):
    """Pesce coricato: corpo schiacciato con la coda; lato disegnato nella casella."""
    Mb = T(*c) @ RZ(rot) @ (R or Matrix.Identity(4)); K = ((0, .012), (.06, .07), (.2, .125), (.42, .135), (.66, .085), (.84, .032), (.92, .07), (1, .115)); g = []
    curva_ = m.rng.uniform(-.05, .05)
    for q, h in K:
        sp = spesso if q < .8 else 0.08
        g.append([Mb @ Vector(((q - .5) * l, (h * math.cos(a) + curva_ * math.sin(q * 3.1)) * l, h * l * sp * math.sin(a) + 0.02)) for a in (2 * math.pi * i / 8 for i in range(8))])
    m.griglia(g[::-1], cella, uvf=lambda k, i: (K[7 - k][0], 0.5 + 3.2 * K[7 - k][1] * math.cos(2 * math.pi * i / 8)))
def banco_pesce(m):
    g = m.rng; m.piano(0.12, 2.48, gradi=17)
    for i in range(34): m.palla((g.uniform(0.2, 1.75), g.uniform(0.06, 0.9), 0.004), g.uniform(0.08, 0.13), 'erbe', (1, 0.6, 0.07), RZ(g.uniform(0, 6)), 7, 2)   # letto di foglie bagnate
    for i in range(27):   # a mucchi irregolari, qualcuno sopra gli altri
        f = i % 3; m_x = 0.3 + 0.165 * (i // 3) + g.uniform(-.06, .06) + 0.05 * f
        _pesce(m, (m_x, 0.18 + 0.28 * f + g.uniform(-.06, .06), 0.015 + 0.02 * (i % 2)), g.uniform(0.26, 0.42), math.pi / 2 + g.uniform(-.75, .75))
    for p, l, a in (((2.08, 0.72, 0.02), 0.72, 0.12), ((2.1, 0.5, 0.02), 0.6, -0.1)): _pesce(m, p, l, a)   # due grossi; il resto del ripiano e' gia' venduto
    m.cesta((2.18, 0.2, 0), 0.2, 0.1)
    for k in range(9): _pesce(m, (2.18 + g.uniform(-.06, .06), 0.2 + g.uniform(-.06, .06), 0.07 + 0.012 * k), g.uniform(0.2, 0.26), g.uniform(0, 6.28))
    m.M = m.base
    for x in (0.35, 0.55, 0.78, 1.7, 1.92, 2.2):   # stoccafisso appeso per la coda
        m.spago((x, 1.42, 2.43), (x, 1.42, 2.1)); _pesce(m, (x, 1.42, 1.84), 0.52, 0, 0.22, 'lardo', RY(-math.pi / 2) @ RX(g.uniform(-.5, .5)))

def _taglio_carne(m, M, l, w, h, grasso=1.4):
    """Taglio di carne irregolare: contorno mosso, bordi arrotondati, una fascia di grasso avorio solo da un lato."""
    g = m.rng; fasi = [g.uniform(0, 6.28) for _ in range(4)]; ag = g.uniform(0, 6.28); s0, t0 = g.uniform(.05, .45), g.uniform(.05, .45)
    gonfio = g.random(); m.pezzi.grezza(_forma_taglio(22, l, w, h, grasso, fasi, ag, s0, t0, gonfio), M, semplice=_forma_taglio(8, l, w, h, grasso, fasi, ag, s0, t0, gonfio))
def _forma_taglio(n, l, w, h, grasso, fasi, ag, s0, t0, gonfio):
    f = Forma(); a = np.arange(n) * 2 * math.pi / n; bordo = 1 + .13 * np.cos(2 * a + fasi[0]) + .1 * np.cos(3 * a + fasi[1]) + .06 * np.cos(5 * a + fasi[2]) + .03 * np.cos(8 * a + fasi[3])
    an = [(0, 0), (.9, 0), (1, .25), (1.01, .6), (.95, .9), (.86, 1.0), (.55, .97 + .06 * gonfio), (0, 1.0)]
    P = np.array([[(l * q * b * math.cos(x), w * q * b * math.sin(x), h * z + .1 * h * q * math.sin(2 * x + fasi[0]) * (z > .5)) for x, b in zip(a, bordo)] for q, z in an]); f.rete(P, None)
    grassa = np.abs((a + math.pi / n - ag + math.pi) % (2 * math.pi) - math.pi) < grasso / 2; C = f.UV.copy()
    for i in range(len(f.F)):
        anello, k = divmod(i, n); V = f.V[[j if j >= 0 else f.F[i][0] for j in f.F[i]]]; st = np.stack([s0 + .5 * (V[:, 0] / l * .5 + .5), t0 + .5 * (V[:, 1] / w * .5 + .5)], -1)
        C[i] = _uv_pezzo('carne', st)
        if grassa[k] and 1 <= anello <= 5:   # striscia di grasso: la casella sfuma nel magro sui quattro lati
            u = [(((a[k] + e * 2 * math.pi / n - ag + math.pi) % (2 * math.pi) - math.pi) / (grasso + .5) + .5, (anello - 1 + v) / 5) for v, e in ((0, 0), (0, 1), (1, 1), (1, 0))]
            C[i] = _uv_pezzo('grasso', np.clip(np.array(u), 0, 1))
    f.UV = C; return f
def _pezzo_lardo(m, M, l, w, h):
    """Lardo: un trancio solo, irregolare, cotenna in alto (sporge un poco), grasso avorio con la vena di magro sui tagli."""
    g = m.rng; n, k = 20, 11; f = Forma(); u = [g.uniform(0, 6) for _ in range(5)]; e = lambda v: math.copysign(abs(v) ** .42, v); P = []
    for j in range(k):
        q = j / (k - 1) * 2 - 1; c = (1 - abs(q) ** 7) ** .3 if abs(q) < 1 else .8; largo = w * (1 + .1 * math.sin(2.1 * q + u[0]) + .05 * math.sin(5 * q + u[1])) * (.9 + .1 * c); alto_ = h * (1 - .2 * (q + 1) / 2 + .07 * math.sin(3 * q + u[2])); an = []
        for i in range(n):
            a = 2 * math.pi * (i + .5) / n; y, z = e(math.cos(a)), .5 + .5 * e(math.sin(a)); taglio = -.42 * w * (1 - z) if y < 0 else 0   # davanti il taglio e' in pendenza
            lx = l * q * (1 + .05 * math.sin(2 * a + u[3]) - .05 * z * (q > 0)) + .012 * math.sin(3 * y + u[4]) * q
            an.append((lx, largo * y * (1 + .05 * (z > .9)) + taglio + .01 * math.sin(3 * q + u[4]), alto_ * z * (.96 + .04 * c) + .004 * math.sin(4 * q + 2 * y + u[1]) * z))
        P.append(an)
    P = [[tuple(np.mean(P[0], 0))] * n] + P + [[tuple(np.mean(P[-1], 0))] * n]; f.rete(np.array(P), None)
    V = f.V[np.where(f.F < 0, f.F[:, [2]], f.F)]; N = np.cross(V[:, 2] - V[:, 0], V[:, 3] - V[:, 1]); N /= np.linalg.norm(N, axis=1)[:, None] + 1e-12; su = np.sin(2 * math.pi * (np.arange(len(f.F)) % n + 1) / n) > .8; capo = np.abs(N[:, 0]) > .7
    fianco = np.stack([np.where(capo[:, None], .5 + .3 * V[..., 1] / w, .5 + .48 * V[..., 0] / l), V[..., 2] / (h * (1 - .1 * (V[..., 0] / l + 1)))], -1); sopra = np.stack([.5 + .46 * V[..., 0] / l, .5 + .42 * V[..., 1] / w], -1)
    f.UV = np.where(su[:, None, None], _uv_pezzo('cotenna_lardo', np.clip(sopra, 0, 1)), _uv_pezzo('lardo', np.clip(fianco, 0, 1))); m.pezzi.grezza(f, M)
def banco_carne(m):
    g = m.rng; p = m.pezzi
    for x, s in ((0.3, 1.0), (0.68, 1.12), (1.5, 1.05), (1.94, 0.95), (2.3, 1.1)):   # prosciutti appesi
        z = 1.78; m.spago((x, 1.4, 2.43), (x, 1.4, z + 0.2 * s)); p.metti('prosciutto', 'cotenna', T(x, 1.4, z) @ RZ(g.uniform(0, 6)) @ RX(g.uniform(-.08, .08)) @ Matrix.Scale(.185 * s, 4), 2, False)
    for x0, x1 in ((0.2, 0.8), (0.9, 1.45), (1.75, 2.4)):   # filze di salsicce sul traverso davanti
        n = round((x1 - x0) / 0.075) + 5
        P = [Vector((x0 + (x1 - x0) * k / n, 0.04, 2.04 - 0.4 * math.sin(math.pi * k / n))) for k in range(n + 1)]
        for a, b in zip(P, P[1:]):
            d = b - a; l = d.length / 2; m.spago(a - d * .06, a + d * .06)
            p.metti('salsiccia', 'salume', T(*((a + b) / 2)) @ d.to_track_quat('Z', 'Y').to_matrix().to_4x4() @ Matrix.Diagonal((.023 * g.uniform(.9, 1.1), .023, l / 1.76, 1)), 2, False)
    # tagli piccoli, su due taglieri e un letto d'erbe: spezzatino, fettine, braciole
    m.scatola((-.3, -.2, 0), (.3, .2, .028), 'legno', T(.5, .3, .902) @ RZ(.05)); m.scatola((-.2, -.16, 0), (.2, .16, .025), 'legno', T(1.13, .27, .902) @ RZ(-.08))
    for (x, y, k, l, w) in ((.3, .2, 0, .085, .055), (.42, .38, 0, .08, .058), (.33, .3, 1, .09, .055), (.56, .22, 0, .075, .05), (.52, .31, 1, .085, .06), (.7, .36, 0, .08, .055), (.68, .22, 1, .07, .05), (.6, .4, 1, .075, .05)):
        _taglio_carne(m, T(x + g.uniform(-.01, .01), y, .932 + .02 * k) @ RZ(g.uniform(0, 6.28)) @ RX(.1 * k), l * g.uniform(.9, 1.1), w * g.uniform(.9, 1.1), g.uniform(.022, .032))
    for (c, r_) in impila(g, [g.uniform(.022, .032) for _ in range(60)], .16, .12, lambda h: .07 * (1 - .8 * h * h), contatto=.9):   # spezzatino a mucchio
        _taglio_carne(m, T(1.13 + c[0], .27 + c[1], .927 + c[2] - r_ * .8) @ RZ(g.uniform(0, 6.28)) @ RX(g.uniform(-.4, .4)), r_ * g.uniform(1.0, 1.3), r_ * g.uniform(.75, 1), r_ * 1.5, g.choice((0, 0, 1.2)))
    m.scatola((-.24, -.2, 0), (.24, .2, 0.1), 'legno', T(1.92, 0.34, 0.902) @ RZ(.1))   # ceppo con un cosciotto e la sua fetta
    L = [(0, -1), (.5, -.98), (.82, -.78), (.95, -.35), (.86, .15), (.58, .62), (.34, .95), (.2, 1.2), (0, 1.24)]; f = Forma().giro(L, 'carne', 24, 18, sc=(1, .74), lobi=lambda a, z: 1 + .07 * np.cos(2 * a + z) + .04 * np.cos(3 * a - 2 * z))
    for i in range(24, len(f.F) - 24):   # grasso solo su un lato, sfumato
        j, k = divmod(i, 24)
        if 14 <= k < 20: f.UV[i] = _uv_pezzo('grasso', np.array([((k - 14 + e) / 6, (j - 1 + v) / 15) for v, e in ((0, 0), (0, 1), (1, 1), (1, 0))]))
    f.filo([(0, 0, 1.1), (0, .01, 1.4), (.01, 0, 1.68)], [.13, .1, .15], 'osso', 9); p.grezza(f, T(1.88, .35, 1.075) @ RZ(.12) @ RY(math.radians(86)) @ RZ(.4) @ Matrix.Scale(.122, 4))
    _pezzo_lardo(m, T(.95, .73, .903) @ RZ(.1), .175, .115, .12)
    for i in range(9):   # salami
        z = i // 5; x = 1.36 + .08 * (i % 5) + .04 * z
        p.metti('salsiccia', 'salume', T(x, .73, .94 + .064 * z) @ RZ(g.uniform(-.04, .04)) @ RX(math.pi / 2) @ Matrix.Diagonal((.037, .036, .165 / 1.73, 1)))
    m.cesta((2.32, 0.76, 0.902), 0.18, 0.12); riempi_vero(p, T(2.32, .76, .94), 'aglio', ('aglio',), .031, .155, .155, .11, forte=1.6)

SACCHI_BANCO = {}   # contenuto dei sacchi aperti di ogni bancarella, in attesa di merce_banco
PIANI_INCLINATI = {'frutta': 15.0, 'spezie': 13.0, 'verdura': 15.0, 'pane': 15.0, 'pesce': 17.0}   # gradi del piano verso il cliente
def merce_banco(i, M, coll, botte_y):
    """La merce del banco i (oggetti Merce_NN, _pezzi, _lontano, senza smusso) e due cose a terra di lato: il metro
    davanti resta libero."""
    tipo = MERCE_BANCHI[i % len(MERCE_BANCHI)]; m = Merce(random.Random(SEED + 470 + i)); g = m.rng; m.base = m.M.copy(); p = m.pezzi = Pezzi(m)
    globals()['banco_' + tipo](m); m.M = m.base; p.L += SACCHI_BANCO.pop(f"Bancarella_{i:02d}", [])
    # a sinistra del banco, prima o dopo la botte
    posti = [y for y in (0.38, 1.02) if botte_y is None or abs(y - botte_y) > 0.58]
    for y in posti[:2]:
        c = (-0.42 + g.uniform(-.03, .03), y, 0.0)
        if tipo == 'terrecotte': _vaso(m, c, g.uniform(1.5, 1.8), 'orcio', g.choice(('terracotta', 'terracotta_scura')))
        elif tipo == 'stoffe':
            m.cesta(c, 0.24, 0.42)
            for k in range(4): a = k * 1.6 + .4; _rotolo(m, (c[0] + .06 * math.cos(a), c[1] + .06 * math.sin(a), .14), (c[0] + .15 * math.cos(a), c[1] + .15 * math.sin(a), g.uniform(.8, 1.0)), .055, COLORI_STOFFE[(k + 2) % 6])
        elif tipo == 'ceste':
            for k in range(3): m.cesta((c[0], c[1], .09 * k), .27, .3)
        else:
            m.cesta(c, 0.27, 0.27, fondo=0.45); q = T(c[0], c[1], .125)
            if tipo == 'pesce':
                for k in range(8): _pesce(m, (c[0], c[1], .2 + .014 * k), .34, g.uniform(0, 6.28))
            elif tipo == 'pane': riempi_vero(p, q, 'pane', ('pane',), .085, .23, .23, .001, n=0); pani_impilati(p, q, .085, .245, .245, .2)
            else:
                t, celle, r, alto = {'frutta': ('mela', MELE_VERDI, .041, .2), 'spezie': ('castagna', ('castagna', 'castagna', 'castagna_b'), .022, .17), 'formaggi': ('pera', ('pera', 'pera_b', 'pera_b'), .037, .2),
                                     'carne': ('cipolla', ('cipolla', 'cipolla_b'), .038, .2), 'verdura': ('cavolo', ('cavolo',), .1, .2)}[tipo]
                riempi_vero(p, q, t, celle, r, .24, .24, alto, forte=.7 if t == 'cavolo' else 3.1)
    p.oggetti(f"Merce_{i:02d}", coll, M)
    ob = oggetto(f"Merce_{i:02d}", m.bm, ['merci'], coll, ricalcola=False); ob.matrix_world = M
    return ob

def bancarella(nome, M, telo, coll, gradi=0.0):
    L, P = 2.6, 1.5
    prodotti = ['mela', 'arancia', 'limone', 'cavolo', 'pane', 'zucca', 'uva', 'formaggio']
    mats = ['assi', 'legno_travi', 'legno_grezzo', telo, 'ferro', 'juta', 'merci_pezzi']
    Il = {n: i for i, n in enumerate(mats)}
    bm = nuovo_bm(); lt = Il['legno_travi']
    for (x, y, h) in [(0, 0, 2.15), (L - 0.09, 0, 2.15), (0, P - 0.09, 2.5), (L - 0.09, P - 0.09, 2.5)]:
        box(bm, (x, y, 0), (x + 0.09, y + 0.09, h), lt)
    box(bm, (0, 0, 2.05), (L, 0.09, 2.15), lt); box(bm, (0, P - 0.09, 2.42), (L, P, 2.5), lt)
    box(bm, (0.05, 0.0, 0.84), (L - 0.05, 1.05, 0.9), Il['assi'])
    box(bm, (0.05, -0.02, 0.25), (L - 0.05, 0.02, 0.84), Il['assi'])
    box(bm, (0.05, 0.9, 0.3), (L - 0.05, 0.95, 0.84), Il['assi'])
    if gradi:   # piano inclinato verso il cliente, dello stesso legno del banco
        al = 0.94 * math.tan(math.radians(gradi))
        prism(bm, [(0.04, 0.895), (0.98, 0.895), (0.98, 0.925 + al), (0.04, 0.925)], 0.12, 2.48, Il['assi'], 'x')
    # la vecchia merce si calcola a vuoto: consuma gli stessi numeri e la sequenza casuale del borgo non cambia
    vuoto = bmesh.new(); I0 = dict.fromkeys(mats + prodotti + ['vimini'], 0)
    scelta = RNG.sample(prodotti, 3)
    for c in range(4):
        riempi(vuoto, 0.56, 0.42, scelta[c % 3], 0, Matrix.Identity(4))
    # telo
    nu, nv = 16, 6; zb, zf = 2.62, 2.12; yb, yf = P + 0.2, -0.55
    grid = []
    for i in range(nu + 1):
        u = i / nu; x = -0.15 + u * (L + 0.3); col = []
        for jv in range(nv + 1):
            v = jv / nv; y = yb + (yf - yb) * v
            z = zb + (zf - zb) * v - 0.07 * math.sin(math.pi * u) * (0.4 + 0.6 * math.sin(math.pi * v))
            col.append(bm.verts.new((x, y, z)))
        grid.append(col)
    for i in range(nu):
        for jv in range(nv):
            f = bm.faces.new((grid[i][jv], grid[i + 1][jv], grid[i + 1][jv + 1], grid[i][jv + 1]))
            f.material_index = Il[telo]; f.smooth = True
    basso = []
    for i in range(nu + 1):
        u = i / nu; t = grid[i][nv].co
        basso.append(bm.verts.new((t.x, t.y, t.z - 0.2 - 0.06 * abs(math.sin(math.pi * u * 7)))))
    for i in range(nu):
        f = bm.faces.new((grid[i][nv], grid[i + 1][nv], basso[i + 1], basso[i]))
        f.material_index = Il[telo]; f.smooth = True
    # a terra solo di lato: davanti al banco resta libero almeno 1 m
    cesta(vuoto, rr(0.3, 0.7), -0.45, rc(['mela', 'arancia', 'limone', 'cavolo']), I0)
    if RNG.random() < 0.6:
        cesta(vuoto, rr(1.8, 2.3), -0.5, rc(['mela', 'arancia', 'pane']), I0)
    for k in range(RNG.randint(1, 3)):
        dx = rr(L + 0.25, L + 0.5); rr(0.2, 1.2)
        sacco(bm, dx + 0.06 + 0.1 * (k % 2), 0.36 + 0.6 * k, Il['juta'], rot=rr(0, 3), mg=Il['merci_pezzi'], raccolta=SACCHI_BANCO.setdefault(nome, []))
    botte_y = None
    if RNG.random() < 0.6:
        botte_y = rr(0.4, 1.1)
        botte(bm, -0.4, botte_y, Il['legno_grezzo'], Il['ferro'])
    if 'zucca' in scelta:
        for _ in range(8):
            RNG.random()
    vuoto.free()
    ob = oggetto(nome, bm, mats, coll)
    uv_finale(ob); ob.matrix_world = M; smussa(ob, 0.008)
    return botte_y

# >>> botteghe
# ---------------------------------------------------------------- botteghe di Via Maestra
# Sistema locale di ogni bottega: x lungo la facciata (0 = mezzo dell'arco), y verso l'interno (0 = filo del muro), z in su.
# Merce, fondo e insegna stanno tutti in un oggetto solo (Botteghe_merce), con numeri casuali propri (RNG non si tocca).
LEGNI_BOTTEGHE = ['assi', 'imposte_verdi', 'assi_fondo']   # fondi e ante delle botteghe: materiali delle case
class Bottega(Merce):
    """Come Merce, con le caselle dell'immagine delle botteghe. h = mezza larghezza utile del banco, zb = cima dell'arco."""
    uv_di = staticmethod(lambda cella, s, t: _uv_in(CELLE_BOTTEGHE[cella], s, t))
    def __init__(self, rng, bm, M, w, zb):
        super().__init__(rng, bm, 1, M); self.w = w;   # 0 = fondo e insegne (sempre), 1 = merce (il sito la disegna solo da vicino)
        self.legni = None   # secondo oggetto, con i materiali veri delle case (LEGNI_BOTTEGHE)
        self.h = w / 2 - 0.07; self.zb = zb; self.pezzi = Pezzi(self); self.q = self.q0 = 0.8   # q = finezza dei tondi (scaffali: meno lati)
    def tornio(self, prof, cella, c=(0, 0, 0), seg=12, giro=1, *a, **k):
        super().tornio(prof, cella, c, max(6, 2 * round(seg * self.q / 2)), giro, *a, **k)
    def tubo(self, pts, raggi, cella, seg=6, *a, **k):
        super().tubo(pts, raggi, cella, max(3, round(seg * self.q)), *a, **k)
    @contextlib.contextmanager
    def legno_vero(self, materiale):
        """Dentro il blocco la geometria va nell'oggetto dei legni, con le UV in metri di uv_finale."""
        prima = self.bm, self.uv, self.sua, self.mi; self.bm = self.legni; self.uv = self.bm.loops.layers.uv.verify(); self.sua = None; self.mi = LEGNI_BOTTEGHE.index(materiale)
        try: yield
        finally: self.bm, self.uv, self.sua, self.mi = prima
    def mezzo_arco(self, z, bordo=0.0):
        """Mezza larghezza dell'arco alla quota z."""
        r = self.w / 2; zs = self.zb - r; return (r if z <= zs else math.sqrt(max(0, r * r - (z - zs) ** 2))) - bordo
    def posti(self, n, a=None, b=None, scarto=0.18):
        """n posti lungo il banco, a distanze irregolari."""
        a = -self.h if a is None else a; b = self.h if b is None else b; q = (b - a) / n
        return [a + q * (i + .5 + self.rng.uniform(-scarto, scarto)) for i in range(n)]
    def in_(self, M, f, *a, **k):
        """Esegue f con la matrice di lavoro spostata di M."""
        prima = self.M; self.M = prima @ M
        try: return f(*a, **k)
        finally: self.M = prima
    def sagoma(self, P, cella, sp, M=None, smusso=0.006):
        """Figura piatta a spigoli smussati: P = contorno (u, v) in senso antiorario, nel piano xz di M, spessa sp."""
        M = M or Matrix.Identity(4); P = [Vector((p[0], p[1])) for p in P]; n = len(P); D = []
        for i in range(n):
            a, b = (P[i] - P[i - 1]), (P[(i + 1) % n] - P[i]); a = a.normalized() if a.length else b.normalized(); b = b.normalized() if b.length else a
            t = (a + b); t = t.normalized() if t.length > 1e-4 else a; D.append(Vector((-t.y, t.x)))
        u0 = min(p.x for p in P); v0 = min(p.y for p in P); L = max(max(p.x for p in P) - u0, max(p.y for p in P) - v0, .12)
        st = [((p.x - u0) / L, (p.y - v0) / L) for p in P]; Q = [p + d * smusso for p, d in zip(P, D)]; h = sp / 2; k = min(smusso, h * .8)
        V = [[self.bm.verts.new(self.M @ (M @ Vector((p.x, y, p.y)))) for p in A] for A, y in ((Q, h), (P, h - k), (P, k - h), (Q, -h))]
        for A, B in zip(V, V[1:]):
            for i in range(n): j = (i + 1) % n; self.faccia((A[i], A[j], B[j], B[i]), cella, (st[i], st[j], st[j], st[i]), False)
        self.faccia(V[3], cella, st, False); self.faccia(V[0][::-1], cella, st[::-1], False)
    def anello(self, c, r, spesso, cella, M=None, seg=20, lati=6, da=0.0, a=2 * math.pi):
        """Cerchio (o arco) di tondino nel piano xz."""
        M = M or Matrix.Identity(4); n = max(7, round(seg * self.q)); f = [da + (a - da) * i / n for i in range(n + 1)]
        self.tubo([M @ Vector((c[0] + r * math.cos(x), c[1], c[2] + r * math.sin(x))) for x in f], spesso, cella, lati)
    def catena(self, a, b, maglia=0.045):
        """Catena: maglie ovali girate una si' e una no."""
        a, b = Vector(a), Vector(b); d = b - a; n = max(1, round(d.length / (maglia * .74))); d = d / n; z = d.normalized(); x = z.orthogonal().normalized(); y = z.cross(x)
        for i in range(n):
            m = a + d * (i + .5); s = x if i % 2 else y; q = maglia / 2
            self.tubo([m + s * (q * .55 * math.cos(t)) + z * (q * math.sin(t)) for t in (2 * math.pi * k / 7 for k in range(8))], .0046, 'ferro', 3)

def _uv_in(casella, s, t):
    c, r, w, h = casella; m = MARGINE_CELLA
    return ((c + m + s * (w - 2 * m)) / 10, 1 - (r + h - m - t * (h - 2 * m)) / 10)

def _pezzi_nella_bottega(m):
    """Pezzi interi dentro la geometria della bottega: le UV passano dalla casella dei pezzi alla sua copia p_..."""
    n = len(m.bm.faces); m.pezzi.in_bm(1); m.bm.faces.ensure_lookup_table(); uv = m.uv
    for f in m.bm.faces[n:]:
        x = sum(l[uv].uv.x for l in f.loops) / len(f.loops) * 8; y = (1 - sum(l[uv].uv.y for l in f.loops) / len(f.loops)) * 8
        nome, (c, r, w, h) = next((k, q) for k, q in CELLE_PEZZI.items() if q[0] <= x < q[0] + q[2] and q[1] <= y < q[1] + q[3]); C, R_, _, _ = CELLE_BOTTEGHE['p_' + nome]
        for l in f.loops: u, v = l[uv].uv; l[uv].uv = ((C + u * 8 - c) / 10, 1 - (R_ + (1 - v) * 8 - r) / 10)

def curva_bot(P, passi=5):
    """Contorno chiuso morbido (Catmull-Rom); i punti con un terzo valore vero sono spigoli."""
    n = len(P); R = []
    for i in range(n):
        p1, p2 = P[i], P[(i + 1) % n]; s1, s2 = len(p1) > 2, len(p2) > 2; p0 = p1 if s1 else P[i - 1]; p3 = p2 if s2 else P[(i + 2) % n]
        if s1 and s2: R.append(p1[:2]); continue
        for k in range(passi):
            t = k / passi; R.append(tuple(.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t + (3 * b - a - 3 * c + d) * t ** 3) for a, b, c, d in zip(p0[:2], p1[:2], p2[:2], p3[:2])))
    return R
def cerchio(r, n=28, c=(0, 0), sy=1.0): return [(c[0] + r * math.cos(2 * math.pi * i / n), c[1] + sy * r * math.sin(2 * math.pi * i / n)) for i in range(n)]
ZBANCO = 0.982                 # piano dei banchi delle botteghe

# --- oggetti di mestiere ---
def _scarpa(m, c, rot, s, cella, alto=0.3, R=None):
    """Stivale o scarpa di cuoio: fette che girano dal gambale alla punta, suola e tacco."""
    Mb = T(*c) @ RZ(rot) @ (R or Matrix.Identity(4)) @ Matrix.Scale(s, 4); an = [[Mb @ Vector((0, 0, max(.03, alto - .09)))]]
    F = [(0, alto - .008, 0, .044, .05), (0, alto, 0, .053, .06)] + ([(0, alto * .62, 0, .049, .056)] if alto > .2 else []) + [(.002, .125, 0, .041, .05), (0, .09, 25, .042, .062), (-.002, .062, 48, .043, .074),
         (.045, .05, 72, .045, .05), (.105, .042, 84, .05, .036), (.165, .034, 90, .047, .026), (.205, .027, 90, .027, .015)]
    n = 12 if m.q > .6 else 7
    for x, z, a, larga, alta in F:
        a = math.radians(a); an.append([Mb @ Vector((x + alta * math.cos(f) * math.cos(a), -larga * math.sin(f), max(.013, z + alta * math.cos(f) * math.sin(a)))) for f in (2 * math.pi * i / n for i in range(n))])
    an.append([Mb @ Vector((.222, 0, .022))]); m.griglia(an, cella)
    S = curva_bot([(-.062, 0), (-.045, -.036), (.03, -.034), (.11, -.05), (.18, -.042), (.232, 0), (.18, .042), (.11, .05), (.03, .034), (-.045, .036)], 2)
    if m.q < .6: return
    m.sagoma(S, 'cuoio_nero', .014, Mb @ T(0, 0, .007) @ RX(math.pi / 2), .002); m.scatola((-.055, -.03, -.016), (0, .03, .002), 'cuoio_nero', Mb)
def _libro(m, M, w, d, h, cella):
    """Libro coricato: piatti di cuoio, dorso tondo con le nervature, fogli."""
    m.scatola((-w / 2, -d / 2, 0), (w / 2, d / 2, .006), cella, M); m.scatola((-w / 2, -d / 2, h - .006), (w / 2, d / 2, h), cella, M)
    m.scatola((-w / 2 + .006, -d / 2 + .008, .006), (w / 2 - .008, d / 2 - .008, h - .006), 'pagine', M)
    m.tubo([M @ Vector((-w / 2, y, h / 2)) for y in (-d / 2, d / 2)], h / 2, cella, 8, .5)
    for y in (-.3, 0, .3) if m.q > .6 else (): m.tubo([M @ Vector((-w / 2 - .001, y * d + q, h / 2)) for q in (-.004, .004)], h / 2 + .003, cella, 8, .5)
def _candela(m, c, h, r, cella='cera', R=None):
    m.tornio([(0, 0), (r, 0), (r * 1.02, h * .5), (r * .95, h - r * .5), (r * .5, h), (0, h)], cella, c, 8, 1, R); Mb = T(*c) @ (R or Matrix.Identity(4))
    m.tubo([Mb @ Vector((0, 0, h - .002)), Mb @ Vector((.002, 0, h + .018))], .0022, 'cuoio_nero', 3)
def _botticella(m, M, l, r):
    """Botte coricata (asse lungo y di M) coi cerchi di ferro."""
    B = M @ T(0, -l / 2, 0) @ RX(-math.pi / 2); prof = [(0, .012), (r * .8, .012), (r * .8, 0), (r * .86, 0), (r * .95, l * .2), (r, l * .5), (r * .95, l * .8), (r * .86, l), (r * .8, l), (r * .8, l - .012), (0, l - .012)]
    m.tornio(prof, 'doghe', (0, 0, 0), 18, 1, B)
    for q, k in ((.06, .885), (.24, .97), (.76, .97), (.94, .885)): m.tornio([(r * k - .004, l * q - .012), (r * k + .005, l * q - .012), (r * k + .005, l * q + .012), (r * k - .004, l * q + .012)], 'ferro', (0, 0, 0), 18, 1, B)
def _cappello(m, c, tipo, cella, s=1.0, R=None):
    """Copricapi del Trecento: feltro a tesa larga, paglia, berretta (il cappuccio e' _cappuccio)."""
    P = {'largo': [(0, .02), (.09, .02), (.1, .012), (.19, 0), (.198, .006), (.19, .014), (.105, .026), (.1, .08), (.082, .118), (.04, .135), (0, .132)],
         'paglia': [(0, .018), (.09, .018), (.1, .008), (.215, -.014), (.23, -.012), (.215, -.004), (.104, .024), (.1, .07), (.082, .104), (.042, .124), (0, .128)],
         'berretta': [(0, .008), (.088, .008), (.095, 0), (.101, .006), (.101, .034), (.096, .04), (.124, .058), (.136, .078), (.124, .1), (.08, .114), (0, .11)]}[tipo]
    m.tornio([(r * s, z * s) for r, z in P], cella, c, 30, 1, R, (1, .93), .05 if tipo == 'berretta' else .025); B = T(*c) @ (R or Matrix.Identity(4))
    if tipo == 'berretta': m.tubo([B @ Vector((0, 0, z * s)) for z in (.108, .118, .128)], [.011 * s, .008 * s, .004 * s], cella, 5)
    elif m.q > .6 and tipo != 'paglia': m.tornio([(r * s, z * s) for r, z in ((.103, .028), (.108, .03), (.106, .046), (.1, .048))], 'cuoio_scuro', c, 30, 1, R, (1, .93), .025)   # cordone (la paglia non ne ha)
def _cappuccio(m, c, cella, rot=0.0, s=1.0, coda=1):
    """Cappuccio con mantellina e coda (becchetto), infilato su una testa di legno; il viso guarda verso -y."""
    B = T(*c) @ RZ(rot) @ Matrix.Scale(s, 4); n = 18; an = []; orlo = [[], []]
    for z, r, ap in ((0, .185, 0), (.045, .165, 0), (.095, .118, 0), (.135, .088, 3), (.165, .092, 24), (.215, .108, 44), (.27, .113, 47), (.32, .102, 36), (.357, .076, 12), (.38, .036, 4)):
        ap = math.radians(ap); a0 = -math.pi / 2 + ap; R_ = []
        for i in range(n + 1):
            a = a0 + (2 * math.pi - 2 * ap) * i / n; R_.append(B @ Vector((r * math.cos(a), r * 1.08 * math.sin(a) + .02 * (z > .3), z + (.016 * abs(math.sin(4.5 * a)) if z == 0 else 0))))
        an.append(R_)
        if ap > .04: orlo[0].append(R_[0]); orlo[1].append(R_[-1])
    m.griglia(an, cella, chiusa=False); m.tornio([(.037, .379), (.018, .388), (0, .39)], cella, (0, 0, 0), 12, 1, B @ T(0, .02, 0))
    m.tubo(orlo[0] + orlo[1][::-1] + orlo[0][:1], .008 * s, cella, 5); m.palla(B @ Vector((0, .012, .25)), .098 * s, 'legno_chiaro', (.95, .95, 1.12), None, 12, 8)
    m.tubo([B @ Vector((x * coda, y, z)) for x, y, z in ((.02, .06, .355), (.07, .115, .33), (.125, .1, .24), (.15, .03, .13), (.165, -.03, .04), (.168, -.04, -.03))], [.045 * s, .036 * s, .026 * s, .021 * s, .018 * s, .012 * s], cella, 8, .7)
def _ferro_cavallo(r=.07):
    """Contorno di un ferro di cavallo aperto in basso."""
    A = [math.radians(-58 + 296 * i / 16) for i in range(17)]; sc = lambda k, i: (1 - .1 * abs(i - 8) / 8) * k
    return [(sc(r, i) * math.cos(a), r * 1.12 * math.sin(a)) for i, a in enumerate(A)] + [(sc(r * .66, i) * math.cos(a), r * .76 * math.sin(a)) for i, a in list(enumerate(A))[::-1]]
def _lama(l, w): return curva_bot([(0, -w * .32, 1), (l * .12, -w * .5), (l * .62, -w * .5), (l, w * .42, 1), (l * .5, w * .5), (0, w * .4, 1)], 4)
def _coltello(m, M, l, manico='legno_scuro', w=None):
    """Coltello coricato nel piano xz di M, punta verso +x."""
    w = w or l * .16; m.sagoma(_lama(l * .64, w), 'acciaio', .004, M, .0015); m.sagoma([(-.008, -w * .62), (.004, -w * .62), (.004, w * .6), (-.008, w * .6)], 'ottone', .02, M, .002)
    m.tubo([M @ Vector((x * l, 0, z * w)) for x, z in ((-.012, 0), (-.1, .06), (-.22, 0), (-.33, -.1), (-.36, -.12))], [w * .34, w * .42, w * .34, w * .46, w * .3], manico, 8, .62)
def _forbici(m, M, l, cella='acciaio', giro='ferro', apre=16):
    """Forbici aperte: due lame incrociate e gli anelli, nel piano xz di M, punte in basso."""
    for v in (1, -1):
        Mv = M @ T(0, .004 * v * l / .3, 0) @ RY(math.radians(v * apre)); k = v
        P = [(-.03 * k, .02), (-.034 * k, -.2), (0, -.58), (.022 * k, -.2), (.03 * k, .02)]; P = P if k > 0 else P[::-1]
        m.sagoma([(a * l, b * l) for a, b in curva_bot([(p[0], p[1], 1) if i in (0, 2, 4) else p for i, p in enumerate(P)], 3)], cella, .013 * l / .3, Mv, .003 * l / .3)
        m.tubo([Mv @ Vector((x * k * l, 0, z * l)) for x, z in ((0, .0), (.005, .1), (.03, .19))], .024 * l, giro, 7); m.anello((.055 * k * l, 0, .285 * l), .1 * l, .02 * l, giro, Mv, 18, 6)
    m.tubo([M @ Vector((0, y * l, 0)) for y in (-.05, .05)], .024 * l, 'ottone', 8)
def _mestolo(m, x, y, z, l, cella):
    """Mestolo appeso per il manico."""
    m.tubo([(x, y, z), (x, y + .012, z - .02), (x, y, z - .03), (x, y - .004, z - l)], .0055, cella, 5); r = .045
    m.tornio([(0, 0), (r * .6, .008), (r, .035), (r * .97, .036), (r * .55, .012), (0, .005)], cella, (x, y - r, z - l - .034), 12)
def _paiolo(m, c, r, cella='rame', manico=True, su=True):
    m.tornio([(0, 0), (r * .55, .01 * r), (r * .9, r * .28), (r, r * .62), (r * .94, r * .98), (r * 1.05, r * 1.06), (r * 1.03, r * 1.1), (r * .9, r * 1.0), (r * .93, r * .62), (r * .8, r * .3), (0, r * .08)], cella, c, 20)
    if manico: m.tubo([(c[0] + r * 1.0 * math.cos(a), c[1], c[2] + r * 1.02 + r * (1.0 if su else .25) * math.sin(a)) for a in (math.pi * k / 12 for k in range(13))], .007, 'ferro', 5)
def _mortaio(m, c, r, cella='ottone', pestello='ottone', M=None):
    R = M or Matrix.Identity(4)
    m.tornio([(0, 0), (r * .8, 0), (r * .84, r * .14), (r * .55, r * .26), (r * .52, r * .38), (r * .78, r * .62), (r * .9, r * 1.2), (r * 1.08, r * 1.5), (r * 1.06, r * 1.58), (r * .92, r * 1.5), (r * .72, r * .75), (0, r * .6)], cella, c, 20, 1, R)
    a, b = Vector((-.1 * r, 0, .72 * r)), Vector((1.15 * r, .1 * r, 2.55 * r)); Mb = R @ T(*c)
    m.tubo([Mb @ a.lerp(b, t) for t in (0, .1, .22, .5, .82, .88, .97, 1)], [r * k for k in (.16, .24, .15, .1, .12, .2, .2, .1)], pestello, 10)
def _bilancia(m, c, h, l, r):
    """Bilancia da banco: colonna, giogo un poco inclinato, due piatti appesi."""
    x, y, z = c; m.tornio([(0, 0), (.075, 0), (.08, .012), (.03, .03), (.014, .06), (.011, h * .5), (.018, h * .52), (.011, h * .55), (.01, h - .02), (.02, h), (0, h + .035)], 'ottone', c, 12); k = .05
    m.tubo([(x - l, y, z + h - .02 - k * l), (x - l * .4, y, z + h - .012), (x, y, z + h - .01), (x + l * .4, y, z + h - .004), (x + l, y, z + h - .02 + k * l)], [.005, .008, .012, .008, .005], 'ottone', 6)
    for s in (-1, 1):
        zz = z + h - .02 + s * k * l; zp = zz - h * .62
        for a in (.5, 2.6, 4.7): m.tubo([(x + s * l, y, zz), (x + s * l + r * math.cos(a), y + r * math.sin(a), zp + .018)], .0018, 'ferro', 3)
        m.tornio([(0, 0), (r * .6, .004), (r, .02), (r * .98, .022), (r * .55, .008), (0, .004)], 'ottone', (x + s * l, y, zp), 16)
def _fiasco(m, c, s, cella, tappo=True):
    m.tornio([(r * s, z * s) for r, z in [(0, 0), (.05, 0), (.062, .02), (.06, .075), (.035, .11), (.017, .135), (.016, .185), (.022, .19), (.02, .198), (0, .198)]], cella, c, 12)
    if tappo: m.tornio([(0, .19 * s), (.012 * s, .19 * s), (.014 * s, .215 * s), (0, .218 * s)], 'legno_chiaro', c, 7)
def _albarello(m, c, s, cella='maiolica'):
    m.tornio([(r * s, z * s) for r, z in [(0, 0), (.048, 0), (.055, .012), (.045, .035), (.042, .09), (.046, .14), (.055, .16), (.04, .175), (.044, .19), (.036, .19), (0, .186)]], cella, c, 14)
    m.tornio([(r * s, z * s) for r, z in [(0, .186), (.05, .186), (.048, .2), (.02, .208), (0, .21)]], 'tela_grezza', c, 10)
def _mazzo(m, x, y, z, l, cella, r=.05):
    """Mazzo di erbe appeso a testa in giu': gambi legati e ciuffi storti."""
    g = m.rng; m.tubo([(x, y, z), (x, y, z - l * .3)], .011, 'corda', 6)
    for i in range(9):
        a = i * 2.4 + g.uniform(-.3, .3); q = r * (.35 + .65 * (i % 3) / 2); X = [(x, y, z - l * .22), (x + q * .5 * math.cos(a), y + q * .5 * math.sin(a), z - l * .5), (x + q * math.cos(a), y + q * math.sin(a), z - l * g.uniform(.8, 1.0))]
        m.tubo(X + [(X[-1][0] + .004, X[-1][1], X[-1][2] - .03)], [.004, .016, .02, .004], cella, 5)
def _corda_matassa(m, c, r, cella='corda'):
    for k in range(3): m.tubo([(c[0] + (r - .006 * k) * math.cos(a), c[1] + (r - .006 * k) * math.sin(a), c[2] + .012 + .02 * k + .004 * math.sin(3 * a + k)) for a in (2 * math.pi * i / 18 for i in range(19))], .012, cella, 6)
def _cinghia(m, x, y, z, l, w, cella):
    """Cintura appesa a un gancio, piegata in due, con la fibbia di ottone."""
    P = [(x - w, y, z - l), (x - w * .9, y, z - l * .5), (x - w * .55, y, z - .03), (x, y, z), (x + w * .55, y, z - .03), (x + w * .9, y, z - l * .45), (x + w * 1.05, y, z - l * .86)]; an = []
    for i, p in enumerate(P): an.append([(p[0] + a * .5, p[1] + b, p[2] - abs(a) * .2) for a, b in ((-.004, -.017), (.004, -.017), (.004, .017), (-.004, .017))])
    m.griglia([[P[0]] * 4] + an + [[P[-1]] * 4], cella, liscio=False); m.anello((x - w, y, z - l - .02), .021, .0045, 'ottone', T(x - w, y, 0) @ RZ(math.pi / 2) @ T(-x + w, -y, 0), 10, 5)
def _bicchiere(m, c, s, cella): m.tornio([(r * s, z * s) for r, z in [(0, 0), (.032, 0), (.034, .006), (.03, .012), (.036, .095), (.033, .095), (.027, .02), (0, .016)]], cella, c, 12)
def _moneta(m, c, n, r, cella):
    g = m.rng; z = c[2]
    for _ in range(n): m.tornio([(0, 0), (r, 0), (r, .0045), (0, .0045)], cella, (c[0] + g.uniform(-.002, .002), c[1] + g.uniform(-.002, .002), z), 9); z += .0048
def _tunica(m, M, cella, bordo):
    """Tunica appesa a una stampella: corpo svasato con le pieghe, maniche, scollo."""
    P = curva_bot([(-.05, .0, 1), (-.13, -.02), (-.3, -.2), (-.33, -.27, 1), (-.25, -.31, 1), (-.13, -.18), (-.14, -.4), (-.2, -.72, 1), (-.1, -.74), (0, -.725), (.1, -.745), (.2, -.72, 1), (.14, -.4), (.13, -.18), (.25, -.31, 1), (.33, -.27, 1), (.3, -.2), (.13, -.02), (.05, 0, 1), (0, -.035)], 3)
    m.sagoma(P, cella, .045, M, .014); m.sagoma([(-.205, -.725), (.205, -.725), (.198, -.69), (-.198, -.69)], bordo, .054, M, .003)
    m.tubo([M @ Vector(p) for p in ((-.16, 0, -.03), (0, 0, .015), (.16, 0, -.03))], .009, 'legno_chiaro', 6); m.tubo([M @ Vector(p) for p in ((0, 0, .015), (0, 0, .06), (.018, 0, .08), (.03, 0, .06))], .004, 'ferro', 4)

# --- fondo: stanza in ombra con due scaffali ---
def fondo_bottega(m, scaffale, ripiani=(1.3, 1.74)):
    """Dietro il banco: cornice di legno, fianchi e volta di tavole affumicate che finiscono nel buio, scaffali con la merce."""
    r = m.w / 2 - .012; zs = m.zb - m.w / 2; n = 12
    def giro(q, y): return [(q, y, .0), (q, y, zs)] + [(q * math.cos(math.pi * i / n), y, zs + q * math.sin(math.pi * i / n)) for i in range(1, n)] + [(-q, y, zs), (-q, y, .0)]
    di_prima, m.mi = m.mi, 0; A, B = giro(r, .66), giro(r, 1.18)
    with m.legno_vero('assi_fondo'):   # tavole vere: la casella dell'immagine, stesa su due metri, era sfocata
        m.griglia([A, B], 'buio', chiusa=False, liscio=False); m.faccia([m.bm.verts.new(m.M @ Vector(p)) for p in B], 'buio', [(0, 0)] * len(B), False)
    C = [giro(r, .61), giro(r - .055, .61), giro(r - .055, .68), giro(r, .68)]; m.griglia([[c[i] for c in C] for i in range(len(C[0]))], 'legno_scuro', liscio=False)   # cornice
    for z in ripiani: a = m.mezzo_arco(z + .2, .03); m.scatola((-a, .95, z - .028), (a, 1.17, z), 'legno_scuro')
    m.mi = di_prima
    for z in ripiani:
        a = m.mezzo_arco(z + .2, .03)
        n = max(3, round(a / .135)); vuoto = m.rng.randrange(1, n); m.q = .5   # un posto vuoto per ripiano, distanze irregolari
        for i, x in enumerate(m.posti(n, -a + .03, a - .03, .17)):
            if i != vuoto: scaffale(m, x, z, i)
        m.q = m.q0
def asta(m, z=2.2, y=.3):
    """Ferro di traverso sotto l'arco, per la merce appesa."""
    a = m.mezzo_arco(z); m.tubo([(-a - .03, y, z), (a + .03, y, z)], .011, 'ferro', 7); return a - .1, y, z
def gancio(m, x, y, z): m.tubo([(x, y, z + .012), (x, y - .013, z + .004), (x, y - .012, z - .02), (x, y, z - .032)], .0035, 'ferro', 4)

# --- i mestieri: ognuno riempie banco, arco e scaffali ---
def bot_calzolaio(m):
    g = m.rng; C = ('cuoio', 'cuoio_scuro', 'cuoio_rosso', 'cuoio_nero')
    fondo_bottega(m, lambda m, x, z, i: _scarpa(m, (x, 1.07, z), -math.pi / 2 + g.uniform(-.2, .2), .9, C[(i * 3 + int(z * 9)) % 4] if (i + int(z * 5)) % 3 else 'legno_chiaro', .2 if i % 2 else .11))
    for i, (x, y, r) in enumerate(((-.72, .3, -1.1), (-.12, .36, -1.75), (.5, .27, -1.25))):
        for s in (-1, 1): a = r + g.uniform(-.14, .14); _scarpa(m, (x * m.h + s * .068 * math.sin(-r), y + s * .05 * math.cos(r) + g.uniform(-.02, .02), ZBANCO), a, 1.05, C[i], (.33, .12, .25)[i])
    m.tubo([(m.h - .3, .13, ZBANCO + .016), (m.h - .06, .2, ZBANCO + .016)], .012, 'legno_chiaro', 7); m.scatola((-.05, -.017, -.014), (.045, .017, .018), 'ferro', T(m.h - .06, .2, ZBANCO + .018) @ RZ(1.85))
    a, y, z = asta(m)
    for i, x in enumerate((-a * .55, a * .62)):
        gancio(m, x, y, z)
        for s in (-1, 1): m.tubo([(x, y, z - .03), (x + s * .05, y, z - .13)], .003, 'cuoio_nero', 3); _scarpa(m, (x + s * .055, y, z - .42 - .03 * s), -1.57 + s * .4, .95, ('cuoio', 'cuoio_rosso')[i], .29)
def bot_sarto(m):
    g = m.rng; C = ('stoffa_rossa', 'stoffa_blu', 'stoffa_ocra', 'stoffa_verde', 'stoffa_vino', 'stoffa_panna')
    def pila(m, x, z, i):
        q = z
        for k in range(g.randint(3, 5)): h = g.uniform(.028, .042); m.scatola((-.095, -.08, 0), (.095, .08, h), C[(i * 2 + k) % 6], T(x + g.uniform(-.008, .008), 1.07, q) @ RZ(g.uniform(-.08, .08))); q += h + .002
    fondo_bottega(m, pila)
    for k, (x, y, q) in enumerate(((-.62, .22, 0), (-.6, .38, 0), (-.63, .3, .125))): _rotolo(m, (x * m.h - .24, y, ZBANCO + .072 + q), (x * m.h + .24, y + g.uniform(-.03, .03), ZBANCO + .072 + q), .07, C[k])
    m.scatola((.02, .1, ZBANCO), (.36, .55, ZBANCO + .012), 'lana'); m.telo_appeso(.02, .36, -.0, ZBANCO + .012, .66, 'lana', 2); m.scatola((.02, -.004, ZBANCO + .002), (.36, .12, ZBANCO + .012), 'lana')
    _forbici(m, T(.2, .3, ZBANCO + .026) @ RZ(.5) @ RX(-math.pi / 2), .3)
    for i in range(5):
        x = m.h - .05 - .075 * (i % 3); y = .2 + .11 * (i // 3) + g.uniform(-.015, .015); m.tornio([(0, 0), (.026, 0), (.026, .008), (.013, .012), (.021, .022), (.021, .05), (.013, .06), (.026, .064), (.026, .072), (0, .072)], C[i], (x, y, ZBANCO), 10)
    a, y, z = asta(m); _tunica(m, T(-a * .42, y, z - .07) @ RZ(.12), 'feltro_verde', 'lana'); _tunica(m, T(a * .56, y + .02, z - .07) @ RZ(-.2) @ Matrix.Scale(.82, 4), 'feltro_rosso', 'cuoio_scuro')
def bot_granaglie(m):
    g = m.rng; K = ('grano', 'legumi', 'segale', 'farina')
    fondo_bottega(m, lambda m, x, z, i: _sacchetto(m, (x, 1.06, z), g.uniform(.055, .072), g.uniform(.1, .15), K[i % 4]) if i % 3 else m.tornio([(0, .004), (.055, 0), (.055, .1), (.049, .1), (.047, .02), (0, .02)], 'legno_chiaro', (x, 1.06, z), 14))
    for i, x in enumerate(m.posti(3, -m.h + .02, m.h - .02, .06)):   # sacchi arrotolati: granaglie quasi in piano, scavate dalla sassola, e chicchi veri sopra
        r, h, y = (.165, .145, .16)[i], (.25, .19, .21)[i], .36 + g.uniform(-.03, .03); c = (x, y, ZBANCO); f = g.uniform(0, 6)
        m.tornio([(0, 0), (r * .88, 0), (r * 1.05, h * .25), (r, h * .7), (r * .93, h * .92), (r * 1.09, h * .88), (r * 1.13, h * .97), (r * 1.02, h * 1.06), (r * .88, h * .97), (r * .87, h * .84)], 'tela_grezza', c, 20, 2, storto=.04)
        quota = lambda q, a: ZBANCO + h * .87 + .022 * (1 - q) + .02 * q * math.cos(a - f) - .02 * math.exp(-((q - .35) / .25) ** 2) * (1 + math.cos(a - f + 2))
        m.griglia([[(x + r * .9 * q * math.cos(a), y + r * .9 * q * math.sin(a), quota(q, a)) for a in (2 * math.pi * j / 16 for j in range(16))] for q in (1, .7, .4)] + [[(x, y, quota(0, 0))]], K[i],
                  uvf=lambda k, j: (.5 + .5 * (1, .7, .4, 0)[k] * math.cos(2 * math.pi * j / 16), .5 + .5 * (1, .7, .4, 0)[k] * math.sin(2 * math.pi * j / 16)))
        for _ in range(26): q, a = math.sqrt(g.random()) * .88, g.uniform(0, 6.28); d = (.0085, .0125, .0075)[i]; m.in_(T(x + r * .9 * q * math.cos(a), y + r * .9 * q * math.sin(a), quota(q, a) + d * .4) @ _caso(g, .5), m.palla, (0, 0, 0), d, ('legno_chiaro', 'cuoio', 'ins_bruno')[i], (1.5 if i != 1 else 1.1, .8, .7), None, 5, 3)
    for x, y, r in ((-m.h * .36, .13, .06), (m.h * .72, .12, .045)):   # misure di legno (staio e mezzetto), colme a filo
        m.tornio([(0, .004), (r, 0), (r, r * 1.3), (r * .9, r * 1.3), (r * .88, r * .25), (0, r * .25)], 'legno_chiaro', (x, y, ZBANCO), 14); m.tornio([(r * .89, r * 1.12), (r * .4, r * 1.17), (0, r * 1.14)], 'legumi', (x, y, ZBANCO), 14, alto=True)
        for q in (.25, 1.05): m.tornio([(r, r * q), (r + .003, r * q), (r + .003, r * (q + .14)), (r, r * (q + .14))], 'ferro', (x, y, ZBANCO), 14)
    m.tubo([(-.02, .1, ZBANCO + .02), (.09, .13, ZBANCO + .02)], .011, 'legno_chiaro', 6); m.tornio([(0, 0), (.03, .01), (.042, .05), (.045, .11), (.04, .11), (.03, .03), (0, .015)], 'legno_chiaro', (.09, .13, ZBANCO + .022), 10, 1, RZ(.3) @ RY(math.pi / 2), (.6, 1))
    a, y, z = asta(m)
    for x in (-a * .6, a * .15, a * .7):   # mazzi di spighe
        m.tubo([(x, y, z), (x, y, z - .16)], .014, 'corda', 6)
        for i in range(12):
            q = i * 2.4; d = .018 + .045 * (i % 4) / 3; e = (x + d * math.cos(q), y + d * math.sin(q), z - .3 - .05 * g.random()); m.tubo([(x, y, z - .12), e], .0022, 'legno_chiaro', 3); m.tubo([e, (e[0], e[1], e[2] - .02), (e[0] * 1.0, e[1], e[2] - .055), (e[0], e[1], e[2] - .08)], [.003, .009, .008, .002], 'grano', 5)
def _sacco_monete(m, c, r, laccio='cuoio_rosso', rot=0.0, cella='tela_sacco'):
    """Sacchetto di tela pieno di monete: base larga e seduta, pieghe che si stringono al collo, laccio e ciuffo aperto."""
    g = m.rng; n = 16 if m.q > .6 else 10; B = T(*c) @ RZ(rot) @ Matrix.Scale(r, 4); f = g.uniform(0, 6); an = [[B @ Vector((0, 0, 0))]]; px = g.uniform(-.12, .12)
    for q, z, p in ((.82, 0, 0), (1.05, .16, .02), (1.06, .45, .04), (.84, .82, .1), (.46, 1.08, .2), (.2, 1.2, .12), (.2, 1.27, .12), (.4, 1.45, .24), (.5, 1.55, .26), (.3, 1.44, .2)):
        an.append([B @ Vector((q * (1 + p * math.cos(n / 2 * a) + .05 * math.sin(2 * a + f)) * math.cos(a) + px * z, .9 * q * (1 + p * math.cos(n / 2 * a)) * math.sin(a), z + (.05 * math.sin(3 * a + f) if z > 1.3 else 0))) for a in (2 * math.pi * i / n for i in range(n))])
    an.append([B @ Vector((px * 1.3, 0, 1.3))]); m.griglia(an, cella, 2 if n % 2 == 0 else 1)
    m.tubo([B @ Vector((.23 * math.cos(a) + px * 1.24, .22 * math.sin(a), 1.235)) for a in (2 * math.pi * i / 9 for i in range(10))], .05 * r, laccio, 4)
    if m.q > .6: [m.tubo([B @ Vector((px * 1.2 + .1 * v, -.2, 1.22)), B @ Vector((px + .2 * v, -.6, 1.0)), B @ Vector((px + .26 * v, -.93, .62))], .035 * r, laccio, 3) for v in (-1, 1)]
def _monete_sparse(m, x, y, z, rx, ry, n, r=.019):
    g = m.rng
    for i in range(n): a = i * 2.4; d = math.sqrt((i + .5) / n); m.tornio([(0, 0), (r, 0), (r, .004), (0, .004)], 'ottone' if i % 4 else 'peltro', (x + rx * d * math.cos(a), y + ry * d * math.sin(a), z + .0035 * (i % 3)), 9, 1, _caso(g, .22))
def _forziere(m, c, w, d, h, aperto=True):
    """Forziere di quercia con fasce di ferro e coperchio bombato, pieno di monete."""
    x, y, z = c; m.cassa(c, w, d, h); K = 8; e = d * .36
    for q in (-.36, 0, .36): m.scatola((x + q * w - .017, y - d / 2 - .006, z), (x + q * w + .017, y - d / 2 + .001, z + h + .002), 'ferro')
    for zz in (.02, h - .035): m.scatola((x - w / 2 - .005, y - d / 2 - .004, z + zz), (x + w / 2 + .005, y - d / 2 + .002, z + zz + .022), 'ferro')
    m.scatola((x - .034, y - d / 2 - .013, z + h * .45), (x + .034, y - d / 2 - .004, z + h * .9), 'ottone'); m.anello((x, y - d / 2 - .018, z + h * .5), .022, .0045, 'ferro', None, 12, 5)
    L = T(x, y + d / 2, z + h) @ RX(-1.25 if aperto else 0) @ T(0, -d / 2, 0); arco = [(-d / 2 * math.cos(math.pi * i / K), e * math.sin(math.pi * i / K)) for i in range(K + 1)]
    fascia = lambda x0, x1, k, cella: (m.griglia([[L @ Vector((u, a * k, b * k)) for a, b in arco] for u in (x0, x1)], cella, chiusa=False, uvf=lambda i, j: (j / K, i)), m.griglia([[L @ Vector((u, a * (k - .06), b * (k - .06))) for a, b in arco] for u in (x1, x0)], cella, chiusa=False, uvf=lambda i, j: (j / K, i)))
    fascia(-w / 2, w / 2, 1.0, 'legno')
    for q in (-.36, 0, .36): fascia(q * w - .017, q * w + .017, 1.035, 'ferro')
    for v in (-1, 1): m.sagoma([(-a, b) for a, b in arco], 'legno', .014, L @ T(v * (w / 2 - .007), 0, 0) @ RZ(math.pi / 2), .002)
    if aperto:
        m.tornio([(1, 0), (.75, .3), (.4, .8), (0, 1)], 'ottone', (0, 0, 0), 14, 2, T(x, y, z + h * .62) @ Matrix.Diagonal((w * .47, d * .44, h * .3, 1))); m.in_(T(x, y, z + h * .76), _monete_sparse, m, 0, 0, 0, w * .36, d * .3, 26)
def _pesi(m, x, y, z, R=(.036, .03, .025, .02, .016)):
    """Pesi di bronzo della bilancia, dal piu' grande al piu' piccolo, nella loro tavoletta."""
    l = sum(R) * 2 + .012 * (len(R) + 1); m.scatola((x - l / 2, y - R[0] - .012, z), (x + l / 2, y + R[0] + .012, z + .014), 'legno_scuro'); q = x - l / 2 + .012
    for r in R: m.tornio([(k * r, v * r) for k, v in ((0, 0), (.96, 0), (1, .08), (1, 1.25), (.9, 1.38), (.3, 1.45), (.25, 1.65), (.5, 1.85), (.42, 2.1), (0, 2.2))], 'ottone', (q + r, y, z + .014), 14); q += 2 * r + .012
def _registro_aperto(m, M, w=.17, d=.24):
    m.scatola((-w - .01, -d / 2 - .01, -.006), (w + .01, d / 2 + .01, .002), 'cuoio_rosso', M)
    for s in (-1, 1): m.griglia([[M @ Vector((s * q * w, v, .004 + .026 * math.sin(math.pi * min(1, q * 1.15) ** .6))) for v in (-d / 2, d / 2)][::s] for q in (0, .12, .3, .55, .8, 1)], 'pagine', chiusa=False)
def bot_cambiavalute(m):
    g = m.rng; C = ('cuoio_rosso', 'cuoio', 'cuoio_scuro', 'feltro_verde'); L = ('cuoio_rosso', 'cuoio_scuro', 'feltro_blu')
    def cose(m, x, z, i):
        k = (i + int(z * 3)) % 3
        if k == 0: _sacco_monete(m, (x - .045, 1.07, z), .062, L[i % 3], g.uniform(0, 3)); _sacco_monete(m, (x + .06, 1.04, z), .05, L[(i + 1) % 3], g.uniform(0, 3))
        elif k == 1:   # registri in piedi, col dorso verso chi guarda
            for j in range(4): h = g.uniform(.032, .045); H = g.uniform(.17, .22); _libro(m, T(x - .075 + .046 * j, 1.05, z + H / 2) @ RZ(-math.pi / 2) @ RX(math.pi / 2) @ T(0, 0, -h / 2), .15, H, h, C[(i + j) % 4])
        else: _forziere(m, (x, 1.06, z), .17, .13, .085, False)
    fondo_bottega(m, cose); h = m.h
    for x, y, r, c in ((-.9, .42, .095, 0), (-.76, .3, .08, 1), (-.93, .2, .07, 2)): _sacco_monete(m, (x * h, y, ZBANCO), r, L[c], g.uniform(-.4, .4))
    _bilancia(m, (-h * .42, .37, ZBANCO), .46, .2, .085); _pesi(m, -h * .45, .14, ZBANCO); _forziere(m, (h * .69, .38, ZBANCO), .46, .28, .2)
    _registro_aperto(m, T(h * .1, .4, ZBANCO + .04) @ RX(math.radians(18))); m.scatola((h * .1 - .15, .4, ZBANCO), (h * .1 + .15, .5, ZBANCO + .05), 'legno_scuro')
    m.scatola((-.2, -.09, 0), (.2, .09, .006), 'feltro_verde', T(h * .12, .16, ZBANCO) @ RZ(.05))
    for i in range(8): _moneta(m, (h * .12 - .16 + .046 * i, .13 + .05 * (i % 2), ZBANCO + .006), (7, 3, 9, 5, 2, 8, 4, 6)[i], .018 + .004 * (i % 2), 'ottone' if i % 3 else 'peltro')
    S_ = T(h * .5, .15, ZBANCO + .045) @ RZ(-.35) @ RY(-math.pi / 2)   # sacchetto rovesciato, con le monete che escono
    m.tornio([(k * .06, v * .06) for k, v in ((0, -1.3), (.7, -1.3), (1, -.9), (1, 0), (.7, .8), (.62, 1.0), (.82, 1.35), (.7, 1.3), (.5, .9), (0, .6))], 'tela_sacco', (0, 0, 0), 14, 2, S_, (.78, 1), .06); _monete_sparse(m, h * .5 - .13, .175, ZBANCO + .002, .07, .05, 13)
    a, y, z = asta(m)
    for x, l in ((-a * .55, .15), (a * .5, .13)):   # bilancine a mano appese
        m.spago((x, y, z), (x, y, z - .07)); m.tubo([(x + l * k, y, z - .08 + .012 * k) for k in (-1, -.4, 0, .4, 1)], [.004, .006, .009, .006, .004], 'ottone', 5)
        for v in (-1, 1):
            for b in (.5, 2.6, 4.7): m.tubo([(x + v * l, y, z - .08 + .012 * v), (x + v * l + .05 * math.cos(b), y + .05 * math.sin(b), z - .235 + .012 * v)], .0018, 'ferro', 3)
            m.tornio([(0, 0), (.03, .003), (.054, .016), (.052, .018), (.03, .008), (0, .005)], 'ottone', (x + v * l, y, z - .25 + .012 * v), 14)
def bot_vasaio(m):
    g = m.rng; K = ('terracotta', 'invetriata', 'terracotta_scura', 'maiolica')
    fondo_bottega(m, lambda m, x, z, i: _vaso(m, (x, 1.06, z), .72, ('brocca', 'orcio', 'pentola')[(i + int(z * 3)) % 3], K[(i + int(z * 7)) % 4]))
    _vaso(m, (-m.h + .17, .38, ZBANCO), 1.15, 'orcio', 'terracotta'); _vaso(m, (-m.h * .3, .3, ZBANCO), 1.25, 'brocca', 'invetriata'); _vaso(m, (m.h * .12, .43, ZBANCO), 1.1, 'brocca', 'terracotta_scura'); _vaso(m, (m.h - .16, .36, ZBANCO), 1.15, 'pentola', 'terracotta')
    for k in range(5): _vaso(m, (m.h * .36 + g.uniform(-.006, .006), .19, ZBANCO + .024 * k), .95, 'scodella', K[(k + 1) % 4])
    for k in range(4): _vaso(m, (-m.h * .62 + g.uniform(-.006, .006), .15, ZBANCO + .016 * k), .72, 'piatto', K[(3 * k) % 4])
    a, y, z = asta(m)
    for x, c in ((-a * .7, 1), (-a * .05, 0), (a * .68, 3)): m.spago((x, y, z), (x, y, z - .2)); _vaso(m, (x, y, z - .44), .95, 'brocca', K[c])
def bot_candelaio(m):
    g = m.rng
    def scaf(m, x, z, i):
        if i % 2: m.tornio([(0, 0), (.055, 0), (.06, .02), (.05, .035), (0, .035)], 'cera_gialla', (x, 1.05, z), 14); m.tornio([(0, 0), (.05, 0), (.054, .018), (.045, .032), (0, .032)], 'cera_gialla', (x + .006, 1.05, z + .036), 14)
        else:
            for q in range(4): _candela(m, (x - .035 + .024 * q, 1.03 + .02 * (q % 2), z), g.uniform(.12, .2), .01)
    fondo_bottega(m, scaf)
    for x, y, h, r in ((-.8, .36, .26, .021), (-.62, .22, .2, .019), (-.5, .42, .31, .023), (.62, .4, .24, .034), (.84, .3, .17, .034)):   # candele in piedi nei piattelli
        x *= m.h; m.tornio([(0, 0), (.045, 0), (.06, .014), (.057, .017), (.04, .006), (.026, .008), (.027, .03), (.022, .03), (0, .012)], 'ottone' if r < .03 else 'terracotta_scura', (x, y, ZBANCO), 14); _candela(m, (x, y, ZBANCO + .012), h, r, 'cera' if r < .03 else 'cera_gialla')
    for k in range(9):   # fascio di candele legato
        lv = 0 if k < 4 else 1 if k < 7 else 2; q = (k - (0, 4, 7)[lv] - (1.5, 1, .5)[lv]) * .031; _candela(m, (-.13 + g.uniform(-.012, .012), .27 + q, ZBANCO + .016 + .027 * lv), .27, .0145, 'cera', RZ(-.12) @ RY(math.pi / 2))
    m.tornio([(.052, -.008), (.056, -.008), (.056, .008), (.052, .008)], 'corda', (.01, .26, ZBANCO + .04), 10, 1, RZ(-.12) @ RY(math.pi / 2), (.75, 1.05))
    a, y, z = asta(m); n = 11   # candele appena colate, a coppie sullo stoppino
    for i in range(n):
        x = -a + 2 * a * i / (n - 1) + g.uniform(-.012, .012)
        if i in (3, 7): continue
        for s in (-1, 1): h = g.uniform(.2, .27); m.tubo([(x, y, z + .012), (x, y + s * .02, z - .05)], .002, 'corda', 3); m.tornio([(0, 0), (.0125, .006), (.012, h * .6), (.008, h), (0, h + .01)], 'cera' if i % 4 else 'cera_gialla', (x, y + s * .02, z - .05 - h), 8)
def _ciambella(m, M, r, spesso, cella='legno_chiaro'):
    p = m.pezzi; n, k = 16, 7; f = Forma(); a = [[(r + spesso * math.cos(b) * (1 + .06 * math.sin(3 * t))) for t in (2 * math.pi * i / n for i in range(n))] for b in (2 * math.pi * j / k for j in range(k + 1))]
    f.rete(np.array([[(a[j][i] * math.cos(2 * math.pi * i / n), a[j][i] * math.sin(2 * math.pi * i / n), spesso * .8 * math.sin(2 * math.pi * j / k)) for i in range(n)] for j in range(k + 1)]), 'filone'); p.grezza(f, M)
def bot_fornaio(m):
    g = m.rng; p = m.pezzi; P = list(PAGNOTTE)
    def pag(x, y, z, r, i, q=2, R=None): p.metti(P[i % 5], PAGNOTTE[P[i % 5]][0], T(x, y, z + .5 * r) @ (R or RZ(g.uniform(0, 6))) @ Matrix.Scale(r, 4), q, False)
    fondo_bottega(m, lambda m, x, z, i: pag(x, 1.05, z, .082, i + int(z * 4), 0))
    for i, (x, y, r) in enumerate(((-.8, .4, .125), (-.52, .2, .11), (-.3, .42, .13), (.02, .22, .115))): pag(x * m.h, y, ZBANCO, r, i)
    pag(-.53 * m.h, .41, ZBANCO + .118, .11, 4)
    c = (m.h * .62, .34, ZBANCO); m.cesta(c, .21, .13)   # cesta coi filoni in piedi e le pagnottelle
    for i in range(5): a = i * 1.26; p.metti('filone', 'filone', T(c[0] + .075 * math.cos(a), c[1] + .06 * math.sin(a), ZBANCO + .19) @ RZ(a) @ RY(-1.2) @ Matrix.Scale(.05, 4), 1, False)
    a, y, z = asta(m)
    for i, x in enumerate((-a * .8, -a * .52, -a * .2, a * .3, a * .58, a * .86)): _ciambella(m, T(x, y, z - .068) @ RZ(g.choice((-1, 1)) * g.uniform(.45, .8)) @ RY(math.pi / 2) @ RX(g.uniform(-.1, .1)), .082, .026)
def bot_coltellinaio(m):
    g = m.rng; Mn = ('legno_scuro', 'cuoio_rosso', 'legno_chiaro', 'cuoio_nero')
    def scaf(m, x, z, i):
        if i % 2: m.tornio([(0, 0), (.036, 0), (.036, .012), (.012, .03), (.012, .06), (.04, .075), (.036, .1), (0, .1)], 'peltro', (x, 1.05, z), 12)
        else: m.cassa((x, 1.05, z), .15, .12, .05); [_coltello(m, T(x - .03 + .03 * k, 1.05, z + .09) @ RY(math.pi / 2), .17, Mn[k]) for k in range(3)]
    fondo_bottega(m, scaf, (1.24,)); a = m.mezzo_arco(2.1, .1)   # rastrelliera a muro con le lame in vista
    m.scatola((-a, 1.135, 1.5), (a, 1.165, 2.02), 'legno_vecchio')
    for i, x in enumerate(m.posti(6, -a + .03, a - .03, .06)): _coltello(m, T(x, 1.11, 1.86) @ RY(math.pi / 2), .42 if i % 2 else .52, Mn[i % 4], .05)
    m.scatola((-m.h * .92, .12, ZBANCO), (m.h * .25, .53, ZBANCO + .007), 'stoffa_vino')
    for i in range(6): t = (i - 2.5) / 5; _coltello(m, T(-m.h * .34 + .52 * t * m.h * 1.55, .2 + .05 * abs(t) * 2, ZBANCO + .02) @ RZ(math.pi / 2 - t * .75 + g.uniform(-.06, .06)) @ RX(math.pi / 2), .3 + .05 * (i % 3), Mn[(i * 3) % 4])
    x = m.h * .64; Mr = T(x, .34, ZBANCO + .2) @ RZ(.35)   # mola a manovella sul cavalletto
    m.tornio([(0, -.03), (.15, -.03), (.155, -.024), (.155, .024), (.15, .03), (0, .03)], 'peltro', (0, 0, 0), 26, 1, Mr @ RX(math.pi / 2)); m.tubo([Mr @ Vector((0, q, 0)) for q in (-.09, .09)], .011, 'ferro', 6)
    m.tubo([Mr @ Vector(p_) for p_ in ((0, -.085, 0), (.07, -.09, .02), (.07, -.14, .02))], .008, 'ferro', 6)
    for q in (-.062, .062): m.sagoma([(-.13, -.2), (-.09, -.2), (0, -.05), (.09, -.2), (.13, -.2), (.03, .025), (-.03, .025)], 'legno', .022, Mr @ T(0, q, 0), .003)
    a, y, z = asta(m)
    for i, x in enumerate((-a * .7, -a * .1, a * .62)): gancio(m, x, y, z); (_forbici(m, T(x, y, z - .13) @ RZ(.3), .26) if i != 1 else _coltello(m, T(x, y, z - .16) @ RY(math.pi / 2), .4, 'legno_scuro', .06))
def bot_cestaio(m):
    g = m.rng
    fondo_bottega(m, lambda m, x, z, i: m.cesta((x, 1.06, z), .085, .1 + .03 * (i % 2), i % 2 == 0))
    for k in range(3): m.cesta((-m.h * .68 + g.uniform(-.01, .01), .33, ZBANCO + .07 * k), .2 - .004 * k, .19)
    m.cesta((-m.h * .06, .36, ZBANCO), .17, .15, True, RZ(.5)); m.cesta((m.h * .58, .27, ZBANCO + .17), .17, .2, R=RZ(.35) @ RX(math.radians(80))); m.cesta((m.h * .24, .16, ZBANCO), .1, .09)
    for i in range(12): a = i * 2.4; q = .03 * math.sqrt(i / 12); m.tubo([(m.h - .12 + q * math.cos(a), .46 + q * math.sin(a), ZBANCO), (m.h - .13 + 2.4 * q * math.cos(a), .47 + q * math.sin(a), ZBANCO + g.uniform(.42, .56))], .0045, 'legno_chiaro' if i % 3 else 'ins_bruno', 4)   # vimini da intrecciare
    a, y, z = asta(m)
    for x, r in ((-a * .66, .13), (a * .06, .105), (a * .72, .14)): h = r * .9; m.cesta((x, y, z - h - r * .95 - .012), r, h, True, RZ(g.uniform(-.6, .6)))
def bot_vinaio(m):
    g = m.rng
    def scaf(m, x, z, i): (_fiasco(m, (x, 1.06, z), 1.05, ('vetro_verde', 'vetro_ambra')[i % 2]) if (i + int(z * 3)) % 3 else _vaso(m, (x, 1.06, z), .7, 'brocca', 'terracotta_scura'))
    fondo_bottega(m, scaf, (1.74,)); r = min(.2, m.h / 3.2)
    for k in (-1, 0, 1): _botticella(m, T(k * (2 * r + .015), .92, 1.0 + r), .5, r)   # botti in fila contro il fondo
    x = -m.h * .58; _botticella(m, T(x, .34, ZBANCO + .2), .4, .165)   # botticella sul banco, con la cannella
    for y in (.22, .46): m.sagoma([(-.15, 0), (.15, 0), (.13, .075), (.06, .04), (0, .03), (-.06, .04), (-.13, .075)], 'legno', .035, T(x, y, ZBANCO), .003)
    m.tubo([(x, .145, ZBANCO + .1), (x, .07, ZBANCO + .098), (x, .05, ZBANCO + .075)], [.012, .013, .01], 'legno_chiaro', 7); m.tubo([(x - .025, .09, ZBANCO + .122), (x + .025, .09, ZBANCO + .122)], .007, 'legno_chiaro', 5)
    _vaso(m, (m.h * .06, .36, ZBANCO), 1.2, 'brocca', 'terracotta'); _vaso(m, (m.h * .42, .44, ZBANCO), 1.0, 'brocca', 'maiolica')
    for x, y, c in ((.3, .2, 'peltro'), (.52, .16, 'legno_chiaro'), (.72, .24, 'peltro'), (-.1, .14, 'legno_chiaro')): _bicchiere(m, (m.h * x, y, ZBANCO), 1.1, c)
    _fiasco(m, (m.h * .86, .42, ZBANCO), 1.35, 'vetro_verde'); _bicchiere(m, (m.h * .9, .2, ZBANCO + .034), 1.05, 'peltro')
    a, y, z = asta(m); p = m.pezzi
    for x, c in ((-a * .5, ('uva_nera', 'uva_nera_b')), (a * .1, ('uva_bianca', 'uva_bianca_b')), (a * .66, ('uva_nera_b', 'uva_nera'))):   # grappoli appesi
        m.spago((x, y, z), (x, y, z - .07))
        for j in range(14):
            q = j / 13; R = .05 * (1 - q) ** .6 * (1 - .5 * (q < .1)); b = j * 2.4; p.metti('acino', c[j % 2], T(x + R * math.cos(b), y + R * math.sin(b), z - .08 - .17 * q) @ Matrix.Scale(.0165, 4), 2, False)
def bot_speziale(m):
    g = m.rng; S = ('zafferano', 'robbia', 'cannella', 'pepe')
    fondo_bottega(m, lambda m, x, z, i: _albarello(m, (x, 1.06, z), 1.0, ('maiolica', 'invetriata', 'maiolica', 'terracotta')[(i + int(z * 5)) % 4]))
    _mortaio(m, (-m.h * .3, .3, ZBANCO), .095)
    for i, (x, y) in enumerate(((-.86, .4), (-.68, .2), (.7, .2), (.9, .36))): _sacchetto(m, (x * m.h, y, ZBANCO), .068, .085, S[i])
    _albarello(m, (m.h * .08, .43, ZBANCO), 1.35); _albarello(m, (m.h * .28, .36, ZBANCO), 1.15, 'invetriata'); _fiasco(m, (m.h * .12, .2, ZBANCO), .85, 'vetro_ambra'); _fiasco(m, (m.h * .5, .42, ZBANCO), 1.0, 'vetro_verde')
    a, y, z = asta(m)
    for i, x in enumerate(m.posti(5, -a, a, .12)): _mazzo(m, x, y, z, g.uniform(.3, .4), ('erbe', 'fiori_secchi', 'segale', 'erbe', 'fiori_secchi')[i], .055)
def bot_cappellaio(m):
    g = m.rng; K = (('berretta', 'feltro_robbia'), ('largo', 'feltro_bruno'), ('paglia', 'paglia_int'), ('berretta', 'feltro_blu'), ('largo', 'feltro_grigio'), ('berretta', 'feltro_oliva'))
    fondo_bottega(m, lambda m, x, z, i: _cappello(m, (x, 1.05, z), *K[(i + 2 * int(z * 3)) % 6], .74 if (i + 2 * int(z * 3)) % 6 != 2 else .6))
    def piede(x, y, h, testa=True):   # forma di legno col suo piede
        m.tornio([(0, 0), (.065, 0), (.068, .014), (.016, .03), (.014, h - .02)] + ([(.05, h), (.082, h + .06), (.08, h + .1), (0, h + .12)] if testa else [(.014, h + .16), (0, h + .16)]), 'legno_chiaro', (x, y, ZBANCO), 14)
    for x, y, h, k, c in ((-.7, .36, .2, 'largo', 'feltro_bruno'), (.72, .36, .17, 'paglia', 'paglia_int')):
        piede(x * m.h, y, h); _cappello(m, (x * m.h, y, ZBANCO + h + .065), k, c, 1.0, RZ(g.uniform(0, 6)) @ RX(.12))
    piede(.02 * m.h, .4, .12, False); _cappuccio(m, (.02 * m.h, .4, ZBANCO + .12), 'feltro_oliva', .12)
    _cappello(m, (-m.h * .36, .17, ZBANCO), 'berretta', 'feltro_robbia', 1.0, RX(.08)); _cappello(m, (m.h * .34, .15, ZBANCO), 'berretta', 'feltro_blu', .95, RY(.1)); _cappello(m, (m.h * .335, .152, ZBANCO + .068), 'berretta', 'feltro_grigio', .92, RY(-.06))
    a, y, z = asta(m)
    for x, k, c in ((-a * .58, 'paglia', 'paglia_int'), (a * .58, 'largo', 'feltro_grigio')): m.spago((x, y, z), (x, y, z - .1)); _cappello(m, (x, y - .06, z - .2), k, c, .88, RX(1.25))
def bot_calderaio(m):
    g = m.rng; C = ('rame', 'ottone', 'rame', 'rame_scuro')
    fondo_bottega(m, lambda m, x, z, i: _paiolo(m, (x, 1.06, z), .078, C[(i + int(z * 3)) % 4], i % 2 == 0, False))
    _paiolo(m, (-m.h * .62, .33, ZBANCO), .2, 'rame', True, False); _paiolo(m, (m.h * .02, .4, ZBANCO), .14, 'rame_scuro', True, False)
    m.tornio([(r * 1.15, z * 1.15) for r, z in [(0, 0), (.08, 0), (.1, .03), (.105, .1), (.06, .2), (.045, .26), (.062, .29), (.056, .295), (.036, .26), (0, .2)]], 'rame', (m.h * .56, .4, ZBANCO), 20)   # brocca di rame
    m.tubo([(m.h * .56 + r, .4, ZBANCO + z) for r, z in ((.112, .09), (.18, .14), (.17, .25), (.06, .315))], .009, 'ottone', 6)
    for k in range(3): m.tornio([(0, 0), (.1, 0), (.135, .028), (.13, .03), (.098, .006), (0, .006)], C[k], (m.h * .3 + .008 * k, .17, ZBANCO + .009 * k), 20)
    m.tubo([(m.h - .3, .12, ZBANCO + .02), (m.h - .06, .16, ZBANCO + .02)], .011, 'legno_chiaro', 7); m.tornio([(0, -.05), (.022, -.05), (.024, .045), (.02, .05), (0, .05)], 'ferro', (m.h - .06, .16, ZBANCO + .024), 10, 1, RZ(1.7) @ RY(math.pi / 2))   # martello
    a, y, z = asta(m)
    for i, x in enumerate((-a * .82, -a * .62, a * .1, a * .28)): _mestolo(m, x, y, z + .01, .26 + .04 * (i % 2), C[i])
    for x, r in ((-a * .25, .11), (a * .68, .13)):   # padelle appese
        m.tubo([(x, y, z + .01), (x, y, z - .17)], [.006, .009], 'ferro', 5); m.tornio([(0, 0), (r * .8, 0), (r, .035), (r * .97, .037), (r * .78, .006), (0, .006)], 'rame', (x, y + .01, z - .16 - r), 22, 1, RX(math.pi / 2))
def bot_pizzicagnolo(m):
    g = m.rng; p = m.pezzi
    def scaf(m, x, z, i):
        if i % 2: p.metti('formaggetta', ('crosta', 'provola')[int(z * 3) % 2], T(x, 1.05, z + .035) @ Matrix.Scale(.082, 4), 1, False); p.metti('formaggetta', 'crosta', T(x + .005, 1.05, z + .1) @ Matrix.Scale(.074, 4), 1, False)
        else: p.metti('formaggetta', 'formaggio_fresco', T(x, 1.05, z + .03) @ Matrix.Scale(.07, 4), 1, False)
    fondo_bottega(m, scaf); q = -m.h * .62; _forma(m, (q, .36, ZBANCO), .19, .11); _forma(m, (q + .012, .355, ZBANCO + .112), .18, .1)
    b = -math.pi / 2; x = m.h * .04; _forma(m, (x, .36, ZBANCO), .17, .12, b + .5, b + 5.8); _forma(m, (x + .02, .2, ZBANCO), .16, .12, b - .3, b + .32)
    m.scatola((-.19, -.11, 0), (.19, .11, .02), 'legno_chiaro', T(m.h * .62, .29, ZBANCO) @ RZ(.12))   # tagliere: salame affettato e coltello
    p.metti('salsiccia', 'salume', T(m.h * .56, .33, ZBANCO + .055) @ RZ(.2) @ RY(math.pi / 2) @ Matrix.Diagonal((.036, .036, .075, 1)), 2, False)
    for i in range(4): m.tornio([(0, 0), (.032, 0), (.033, .003), (0, .004)], 'cuoio_rosso', (m.h * .62 + .034 * i, .235 + .006 * i, ZBANCO + .021 + .003 * i), 12)
    _coltello(m, T(m.h * .52, .19, ZBANCO + .03) @ RZ(.1) @ RX(math.pi / 2), .28)
    a, y, z = asta(m)
    p.metti('prosciutto', 'cotenna', T(-a * .62, y, z - .33) @ RZ(.5) @ Matrix.Scale(.15, 4), 2, False); m.spago((-a * .62, y, z), (-a * .62, y, z - .14)); p.metti('prosciutto', 'cotenna', T(a * .74, y, z - .3) @ RZ(2.2) @ Matrix.Scale(.13, 4), 2, False); m.spago((a * .74, y, z), (a * .74, y, z - .14))
    for x in (-a * .14, a * .22): zz = z - g.uniform(.2, .25); m.spago((x, y, z), (x, y, zz + .1)); p.metti('provola', 'provola', T(x, y, zz) @ _misura(g, .07), 2, False)
def bot_libraio(m):
    g = m.rng; C = ('cuoio', 'cuoio_rosso', 'cuoio_scuro', 'feltro_verde', 'cuoio_nero')
    def scaf(m, x, z, i):
        if i % 3 == 2:
            for k in range(3): _libro(m, T(x, 1.06, z + .042 * k) @ RZ(1.57 + g.uniform(-.15, .15)), .17, .12, .04, C[(i + k) % 5])
        else:
            for k in range(4): h = g.uniform(.03, .045); H = g.uniform(.17, .23); _libro(m, T(x - .075 + .046 * k, 1.05, z + H / 2) @ RZ(-math.pi / 2) @ RX(math.pi / 2) @ T(0, 0, -h / 2), .15, H, h, C[(i * 2 + k + int(z * 3)) % 5])
    fondo_bottega(m, scaf, (1.26, 1.7)); z = ZBANCO
    for k in range(4): h = g.uniform(.045, .07); _libro(m, T(-m.h * .66 + g.uniform(-.015, .015), .35, z) @ RZ(1.4 + g.uniform(-.25, .25)), .27 - .02 * k, .2 - .012 * k, h, C[k]); z += h
    M = T(m.h * .02, .33, ZBANCO + .05) @ RX(math.radians(24))   # libro aperto sul leggio
    m.sagoma([(-.16, 0), (.16, 0), (.16, .16), (-.16, .16)], 'legno_scuro', .02, T(m.h * .02, .42, ZBANCO) @ RX(-.5), .003); m.scatola((-.2, -.13, -.004), (.2, .13, .004), 'cuoio_rosso', M)
    for s in (-1, 1):
        an = [[(s * q * .188, y, .006 + .028 * math.sin(math.pi * min(1, q * 1.15) ** .6)) for y in (-.122, .122)][::s] for q in (0, .12, .3, .55, .8, 1)]; m.griglia([[M @ Vector(p_) for p_ in r] for r in an][::1], 'pagine', chiusa=False)
        m.scatola((min(0, s * .186), -.12, .003), (max(0, s * .186), .12, .012), 'pagine', M)
    for i, (y, l) in enumerate(((.2, .3), (.27, .26), (.235, .28))): zz = ZBANCO + .021 + (.034 if i == 2 else 0); _rot = .1 * i; m.tubo([(m.h * .74 - l / 2, y, zz), (m.h * .74 + l / 2, y + .03 * _rot, zz)], .0205, 'pagine', 12); m.tubo([(m.h * .74 - .01, y, zz), (m.h * .74 + .01, y, zz)], .022, 'stoffa_rossa', 12)
    m.tornio([(0, 0), (.032, 0), (.036, .02), (.024, .045), (.016, .05), (.018, .058), (0, .054)], 'peltro', (m.h * .45, .45, ZBANCO), 12); m.sagoma(curva_bot([(0, 0, 1), (.03, .08), (.045, .2), (.02, .27, 1), (.0, .18), (-.004, .07)], 3), 'stoffa_panna', .003, T(m.h * .45, .45, ZBANCO + .04) @ RZ(.4), .001)
    a, y, z = asta(m)
    for i, x in enumerate((-a * .6, 0, a * .6)): m.spago((x - .06, y, z), (x - .06, y, z - .06)); m.spago((x + .06, y, z), (x + .06, y, z - .06)); m.tubo([(x - .1, y, z - .07), (x + .1, y, z - .07)], .01, 'legno_scuro', 7); m.telo_appeso(x - .085, x + .085, y, z - .07, z - .33 - .03 * i, 'pagine', 1); m.tubo([(x - .1, y, z - .335 - .03 * i), (x + .1, y, z - .335 - .03 * i)], .012, 'legno_scuro', 7)
def bot_sellaio(m):
    g = m.rng; C = ('cuoio', 'cuoio_scuro', 'cuoio_rosso', 'cuoio_nero')
    def scaf(m, x, z, i):
        if i % 2: m.tornio([(0, 0), (.055, 0), (.055, .2), (.05, .2), (.045, .004), (0, .004)], C[i % 4], (x - .1, 1.05, z + .056), 12, 1, RY(math.pi / 2))
        else: _corda_matassa(m, (x, 1.05, z), .075)
    fondo_bottega(m, scaf); x0 = -m.h * .5; zc = ZBANCO + .3   # sella sul cavalletto
    for s in (-1, 1): m.sagoma([(-.13, 0), (-.09, 0), (0, .2), (.09, 0), (.13, 0), (.03, .27), (-.03, .27)], 'legno', .03, T(x0 + s * .17, .33, ZBANCO) @ RZ(math.pi / 2), .003)
    m.tubo([(x0 - .22, .33, zc - .03), (x0 + .22, .33, zc - .03)], .05, 'legno', 10)
    def sella(d, falda):
        an = []
        for i in range(13):
            u = i / 12 * 2 - 1; riga = []; su = (.085 if u > 0 else .11) * max(0, abs(u) - .45) ** 1.2 * 2.2; fa = falda * (1 - .75 * abs(u) ** 2.2)
            for j in range(13): v = j / 12 * 2 - 1; b = min(1, abs(v) * 1.9) * 1.25; e = max(0, abs(v) - .5) * 2; riga.append((x0 + u * .23 * (1 - .12 * e), .33 + math.copysign((.105 + d) * math.sin(b) + .02 * e, v), zc + .02 + d - .1 * (1 - math.cos(b)) + su * math.cos(b) - fa * e))
            an.append(riga)
        return an
    A = sella(.018, .24); B = sella(0, .24); m.griglia([r[::-1] for r in A][::-1], 'cuoio', chiusa=False); m.griglia([r for r in B][::-1], 'cuoio_scuro', chiusa=False); bordo = A[0] + [r[-1] for r in A[1:-1]] + A[-1][::-1] + [r[0] for r in A[1:-1]][::-1]
    m.tubo([Vector(p_) - Vector((0, 0, .008)) for p_ in bordo + bordo[:1]], .011, 'cuoio_scuro', 5)
    m.tubo([(x0 + .03, .2, zc - .06), (x0 + .03, .185, zc - .16), (x0 + .03, .19, zc - .2)], .008, 'cuoio_nero', 5); m.anello((x0 + .03, .19, zc - .245), .043, .007, 'ferro', None, 12, 5, -.35, math.pi + .35); m.scatola((x0 - .015, .165, zc - .268), (x0 + .075, .215, zc - .258), 'ferro')   # staffa
    for i, (x, y, r) in enumerate(((.2, .2, .3), (.36, .4, 1.2), (.52, .18, -.5))): m.sagoma(_ferro_cavallo(), 'ferro', .012, T(m.h * x, y, ZBANCO + .008 + .012 * (i == 1)) @ RZ(r) @ RX(math.pi / 2), .002)
    _corda_matassa(m, (m.h * .8, .38, ZBANCO), .1)
    for k, x in enumerate((.72, .9)): m.tornio([(0, 0), (.026, 0), (.03, .006), (.02, .035), (.012, .048), (0, .05)], 'ottone', (m.h * x, .16 + .04 * k, ZBANCO), 12)   # sonagli
    a, y, z = asta(m)
    for i, x in enumerate((-a * .85, -a * .58, -a * .28, a * .1, a * .42, a * .8)): gancio(m, x, y, z); _cinghia(m, x, y, z - .03, .34 + .1 * (i % 3) / 2, .03 + .012 * (i % 2), ('cuoio', 'cuoio_rosso', 'legno_chiaro')[i % 3])
# Locanda del Cinghiale: tre banconi di mescita (l'insegna e' quella grande, Insegna_Cinghiale)
def _boccale(m, c, rot=0.0, s=1.0, cella='doghe'):
    """Boccale col manico: di doghe cerchiate, di peltro o di terracotta."""
    m.tornio([(r * s, z * s) for r, z in ((0, 0), (.049, 0), (.051, .006), (.043, .128), (.045, .134), (.039, .134), (.038, .02), (0, .016))], cella, c, 14)
    if cella == 'doghe':
        for z in (.022, .098): r = .051 - .008 * z / .128; m.tornio([(r * s, z * s), ((r + .003) * s, z * s), ((r + .002) * s, (z + .014) * s), ((r - .001) * s, (z + .014) * s)], 'ferro', c, 14)
    m.tubo([(c[0] + r * s * math.cos(rot), c[1] + r * s * math.sin(rot), c[2] + z * s) for r, z in ((.044, .108), (.078, .108), (.086, .07), (.07, .032), (.047, .028))], .0075 * s, 'legno_scuro' if cella == 'doghe' else cella, 5)
def _pagnotta(m, x, y, z, r, i, q=2): P = list(PAGNOTTE); m.pezzi.metti(P[i % 5], PAGNOTTE[P[i % 5]][0], T(x, y, z + .5 * r) @ RZ(m.rng.uniform(0, 6)) @ Matrix.Scale(r, 4), q, False)
def _pila(m, x, y, n, tipo, s, K, z=None):
    z = ZBANCO if z is None else z
    for k in range(n): _vaso(m, (x + m.rng.uniform(-.005, .005), y, z + (.024 if tipo == 'scodella' else .016) * s * k), s, tipo, K[k % len(K)])
_COTTI = ('terracotta', 'terracotta_scura', 'maiolica', 'legno_chiaro')
def _fondo_locanda(m):
    def scaf(m, x, z, i):
        k = (i + int(z * 3)) % 3
        if k == 0: _vaso(m, (x, 1.06, z), .72, 'brocca', _COTTI[i % 3])
        elif k == 1: _boccale(m, (x, 1.05, z), -1.2, .95, ('doghe', 'peltro')[i % 2])
        else: _pila(m, x, 1.06, 3, 'scodella', .8, _COTTI[i % 2:], z)
    fondo_bottega(m, scaf)
def bot_locanda_1(m):   # la botticella con la cannella e i boccali da riempire
    _fondo_locanda(m); x = -m.h * .42
    _botticella(m, T(x, .35, ZBANCO + .215), .42, .175)
    for y in (.22, .48): m.sagoma([(-.16, 0), (.16, 0), (.14, .08), (.06, .045), (0, .035), (-.06, .045), (-.14, .08)], 'legno', .035, T(x, y, ZBANCO), .003)
    m.tubo([(x, .15, ZBANCO + .105), (x, .075, ZBANCO + .1), (x, .058, ZBANCO + .08)], [.012, .013, .01], 'legno_chiaro', 7); m.tubo([(x - .026, .095, ZBANCO + .126), (x + .026, .095, ZBANCO + .126)], .007, 'legno_chiaro', 5)
    for q, y, c, r in ((.12, .2, 'doghe', -.6), (.36, .14, 'peltro', -.9), (.3, .34, 'doghe', -.3)): _boccale(m, (m.h * q, y, ZBANCO), r, 1.05, c)
    _vaso(m, (m.h * .72, .4, ZBANCO), 1.15, 'brocca', 'terracotta'); _pila(m, m.h * .74, .16, 5, 'scodella', .95, ('legno_chiaro', 'terracotta'))
def bot_locanda_2(m):   # pane sul tagliere, brocche e scodelle
    _fondo_locanda(m); h = m.h
    m.scatola((-.23, -.13, 0), (.23, .13, .022), 'legno_chiaro', T(-h * .05, .27, ZBANCO) @ RZ(.06)); z = ZBANCO + .022
    _pagnotta(m, -h * .05 - .1, .3, z, .115, 0); _pagnotta(m, -h * .05 + .12, .33, z, .1, 1); m.pezzi.metti('filone', 'filone', T(-h * .05 + .03, .19, z + .036) @ RZ(.15) @ Matrix.Scale(.055, 4), 1, False)
    _coltello(m, T(-h * .05 + .02, .125, z + .008) @ RZ(.1) @ RX(math.pi / 2), .27)
    _vaso(m, (-h * .82, .4, ZBANCO), 1.25, 'brocca', 'terracotta_scura'); _vaso(m, (-h * .56, .44, ZBANCO), 1.05, 'brocca', 'maiolica'); _pila(m, -h * .7, .17, 6, 'scodella', 1.0, _COTTI)
    _boccale(m, (h * .34, .17, ZBANCO), -.9, 1.05); _boccale(m, (h * .5, .3, ZBANCO), -.4, 1.05, 'peltro'); _boccale(m, (h * .68, .16, ZBANCO), -1.3, 1.05); _vaso(m, (h * .82, .4, ZBANCO), 1.2, 'brocca', 'terracotta'); _pila(m, h * .36, .44, 5, 'piatto', .72, ('terracotta', 'maiolica'))
def bot_locanda_3(m):   # cesta del pane, scodelle pronte e boccali
    _fondo_locanda(m); c = (-m.h * .5, .34, ZBANCO); m.cesta(c, .2, .12); P = ((-.075, -.05, .1, .085), (.08, -.04, .1, .08), (.0, .085, .1, .085), (.0, .0, .175, .085))
    for i, (x, y, z, r) in enumerate(P): _pagnotta(m, c[0] + x, c[1] + y, ZBANCO + z - .02, r, i, 1)
    _vaso(m, (m.h * .2, .42, ZBANCO), 1.2, 'brocca', 'maiolica'); _pila(m, m.h * .12, .16, 4, 'scodella', 1.0, ('terracotta_scura', 'legno_chiaro')); _pila(m, m.h * .74, .42, 6, 'scodella', .95, ('terracotta', 'maiolica'))
    for q, y, c_, r in ((.48, .24, 'doghe', -.7), (.82, .19, 'doghe', -1.4), (.6, .12, 'terracotta', -.9)): _boccale(m, (m.h * q, y, ZBANCO), r, 1.05, c_)
def bot_chiusa(m, socchiusa=1, tinta='assi'):
    """Bottega chiusa: due imposte ad arco accostate sopra il banco, una appena socchiusa; dentro e' buio."""
    m.mi = 0; r = m.w / 2 - .012; zs = m.zb - m.w / 2; z0 = ZBANCO + .012; n = 10; g = m.rng
    fondo_bottega(m, lambda *a: None, ())
    for s in (-1, 1):
        q = r - .006; P = [(-.004, z0), (q, z0), (q, zs)] + [(q * math.cos(math.pi / 2 * i / n), zs + q * math.sin(math.pi / 2 * i / n)) for i in range(1, n)] + [(-.004, zs + q)]; P = [(-u, v) for u, v in P][::-1] if s < 0 else P
        P = [(u + s * .008, v) for u, v in P]; Mv = T(s * q, .16, 0) @ RZ(math.radians(s * (13 if s == socchiusa else 1.2))) @ T(-s * q, 0, 0)
        with m.legno_vero(tinta): m.sagoma(P, 'legno', .036, Mv, .004)
        for zz in (z0 + .16, zs - .02):   # bandelle con la punta a ricciolo, chiodi
            m.sagoma([(s * u, v) for u, v in ((q, -.022), (q, .022), (q * .3, .013), (q * .2, .03), (q * .14, 0), (q * .2, -.03), (q * .3, -.013))][::-s], 'ferro', .01, Mv @ T(0, -.022, zz), .002)
            for u in (.9, .65, .42): m.tornio([(0, 0), (.011, 0), (.008, .006), (0, .008)], 'ferro', (s * u * q, -.027, zz), 7, 1, Mv @ T(s * u * q, -.027, zz) @ RX(math.pi / 2) @ T(-s * u * q, .027, -zz))
    m.anello((-socchiusa * .1, .125, z0 + .42), .035, .006, 'ferro', None, 12, 5)

# --- insegne: x verso la strada (0 = muro), z in su (0 = asse del braccio), y lungo la via; la figura sta attorno a x = c ---
def staffa(m, tipo, L):
    """Bracci di ferro battuto (o trave di legno), tutti diversi: i rinforzi stanno sopra, la figura pende sotto."""
    B = lambda P, r=.011, k=7, cella='ferro': m.tubo([(a, 0, b) for a, b in P], r, cella, k)
    def riccio(cx, cz, r, a0, giri, v=1): return [(cx + r * (1 - .72 * t) * math.cos(a0 + v * 2 * math.pi * giri * t), cz + r * (1 - .72 * t) * math.sin(a0 + v * 2 * math.pi * giri * t)) for t in (i / 11 for i in range(12))]
    if tipo == 'trave':
        m.scatola((-.05, -.05, -.02), (L, .05, .08), 'legno_vecchio'); m.sagoma([(0, .07), (.05, .07), (.34, .075), (.3, .11), (0, .34)], 'legno_vecchio', .06, None, .006)
        m.tornio([(0, 0), (.03, 0), (.045, .02), (.03, .045), (0, .06)], 'legno_vecchio', (L, 0, .03), 10, 1, RY(math.pi / 2)); return
    m.scatola((-.01, -.035, -.09), (.012, .035, .36), 'ferro'); B([(0, 0), (L * .5, 0), (L, 0)], .013)
    if tipo == 'tirante': B([(.005, .32), (L * .42, .15), (L * .82, .0)]); B(riccio(L + .045, 0, .045, math.pi, .95, -1), .009, 6)
    elif tipo == 'esse': B(riccio(.13, .225, .105, -math.pi / 2, 1.1, -1)[::-1] + [(.24, .04), (.32, .02)], .009, 6); B(riccio(L * .66, .08, .075, -math.pi / 2, 1.2), .009, 6); B([(L, 0), (L + .03, .02), (L + .035, .06), (L + .01, .08)], [.013, .011, .009, .006], 6)
    elif tipo == 'arco': B([(.005, .3), (L * .3, .285), (L * .62, .22), (L * .88, .1), (L, 0)], .011); [B([(L * q, 0), (L * q, h)], .007, 5) for q, h in ((.25, .285), (.5, .245), (.75, .165))]; m.tornio([(0, 0), (.02, .01), (.026, .03), (.012, .055), (0, .08)], 'ferro', (L, 0, 0), 9, 1, RY(math.pi / 2))
    elif tipo == 'giglio':
        B([(.005, .28), (L * .5, .0)]); 
        for s in (-1, 0, 1): B([(L, 0), (L + .05, .03 * s), (L + .09, .075 * s), (L + .1 - .03 * abs(s), .1 * s)] if s else [(L, 0), (L + .07, 0), (L + .13, 0)], [.012, .012, .009, .003] if s else [.012, .014, .002], 6)
    elif tipo == 'volute': B(riccio(.105, .105, .095, -math.pi / 2, 1.25), .009, 6); B(riccio(.31, .075, .066, -math.pi / 2, 1.2), .008, 6); B(riccio(.47, .055, .045, -math.pi / 2, 1.1), .007, 6); B(riccio(L, .045, .045, -math.pi / 2, .85), .01, 6)
def pendenti(m, xs, z, lunghi=.09):
    for x in xs: m.anello((x, 0, 0), .022, .005, 'ferro', T(x, 0, 0) @ RZ(math.pi / 2) @ T(-x, 0, 0), 10, 5); m.catena((x, 0, -.02), (x, 0, z), .04)
def tavola(m, forma, c, zc, r, cella='legno_vecchio', orlo='ferro'):
    """Tavola dell'insegna: tonda, a scudo, ad arco o ovale, con l'orlo di ferro."""
    P = {'tonda': cerchio(r, 26), 'ovale': cerchio(r, 26, sy=1.18), 'scudo': curva_bot([(-r * .86, r, 1), (-r * .84, .0), (-r * .5, -r * .68), (0, -r * 1.12, 1), (r * .5, -r * .68), (r * .84, 0), (r * .86, r, 1), (0, r * .9)], 5),
         'arco': [(-r * .82, -r), (r * .82, -r), (r * .82, r * .35)] + [(r * .82 * math.cos(math.pi * i / 14), r * .35 + r * .7 * math.sin(math.pi * i / 14)) for i in range(1, 14)] + [(-r * .82, r * .35)]}[forma]
    M = T(c, 0, zc); m.sagoma(P, cella, .042, M, .004); m.tubo([M @ Vector((p[0], 0, p[1])) for p in P + P[:1]], .0135, orlo, 6, 1.7); return M
def insegna_bottega(m, k):
    """Figura del mestiere k (due facce uguali), appesa al suo braccio."""
    e = INSEGNA_SPORGE.get(k, 0); c = .5 + e
    def st(tipo, L=.86): staffa(m, tipo, L + e)
    if k == 'calzolaio':
        st('esse'); pendenti(m, (c - .1, c + .03), -.1); P = curva_bot([(-.17, .3, 1), (.07, .3, 1), (.055, .08), (.07, -.06), (.2, -.12), (.31, -.175), (.32, -.235, 1), (.02, -.235, 1), (.0, -.215), (-.04, -.215, 1), (-.045, -.265, 1), (-.175, -.265, 1), (-.17, -.15), (-.145, -.02), (-.165, .14)], 5)
        m.sagoma([(x, z) for x, z in P[::-1]], 'ins_rosso', .1, T(c - .05, 0, -.4), .022); m.sagoma([(-.185, .19), (.085, .19), (.085, .235), (-.185, .235)], 'legno_scuro', .118, T(c - .05, 0, -.4), .006)
        for s in (-1, 1): m.tubo([(c + .03, s * .054, -.4 - .1), (c + .03, s * .06, -.5), (c + .031, s * .054, -.505)], .014, 'ottone', 8)
    elif k == 'sarto': st('volute'); pendenti(m, (c - .13, c + .13), -.08); _forbici(m, T(c, 0, -.36), .6, 'acciaio', 'ferro', 17)
    elif k == 'granaglie':
        st('trave', .82); m.anello((c, 0, -.04), .022, .006, 'ferro', None, 10, 5)
        for s in (-1, 0, 1):   # tre spighe intagliate
            Mv = T(c, 0, -.6) @ RY(s * .34); H = .5 if s else .53; m.tubo([Mv @ Vector((0, 0, z)) for z in (0, .15, H - .04)], .011, 'ins_ocra', 6)
            for i in range(11):
                z = .2 + .028 * i; v = (1 if i % 2 else -1) if i < 10 else 0; m.in_(Mv @ T(v * .026, 0, z) @ RY(v * .42), m.palla, (0, 0, 0), .034, 'ins_ocra', (.62, .62, 1.25), None, 8, 5)
        m.tornio([(.05, -.022), (.058, -.015), (.058, .015), (.05, .022)], 'ferro', (c, 0, -.5), 14, 1, None, (1, .6)); m.catena((c, 0, -.06), (c, 0, -.09), .04)
    elif k == 'cambiavalute':
        st('arco'); m.catena((c, 0, -.01), (c, 0, -.1), .04); m.tornio([(0, 0), (.02, .005), (.028, .03), (.02, .055), (0, .06)], 'ottone', (c, 0, -.16), 12); L = .27; h = lambda x: -.17 + .06 * (x / L)
        m.tubo([(c + x, 0, h(x) + .018 * math.cos(x / L * 4.5)) for x in (-L, -L * .75, -L * .4, 0, L * .4, L * .75, L)], [.008, .013, .017, .024, .017, .013, .008], 'ferro', 8)
        for s in (-1, 1):
            z = h(s * L) - .27
            for a in (.5, 2.6, 4.7): m.tubo([(c + s * L, 0, h(s * L)), (c + s * L + .125 * math.cos(a), .125 * math.sin(a), z + .035)], .0035, 'ferro', 4)
            m.tornio([(0, 0), (.08, .008), (.135, .036), (.132, .042), (.07, .016), (0, .01)], 'ottone', (c + s * L, 0, z), 20)
    elif k == 'vasaio':
        st('giglio', .8); pendenti(m, (c,), -.1); s = 1.0; C = (c - .03, 0, -.66)
        m.tornio([(0, 0), (.11, 0), (.118, .02), (.105, .035), (.17, .15), (.178, .22), (.13, .33), (.072, .42), (.068, .46), (.098, .53), (.085, .53), (.05, .47), (0, .46)], 'ins_bruno', C, 24)
        for z, r in ((.15, .173), (.27, .166)): m.tornio([(r, z - .013), (r + .007, z - .008), (r + .006, z + .008), (r - .006, z + .013)], 'ins_ocra', C, 24)
        m.tubo([(C[0] + x, 0, C[2] + z) for x, z in ((-.155, .16), (-.25, .24), (-.265, .36), (-.19, .47), (-.075, .485))], [.017, .02, .02, .018, .015], 'ins_bruno', 9); m.tubo([(C[0], 0, C[2] + .46), (C[0], 0, -.1)], .006, 'ferro', 5)
        m.sagoma(curva_bot([(.06, .5, 1), (.16, .545, 1), (.1, .46)], 3), 'ins_bruno', .05, T(C[0], 0, C[2]), .008)
    elif k == 'candelaio':
        st('tirante'); pendenti(m, (c - .17, c + .17), -.12, .1); m.anello((c, 0, -.4), .285, .012, 'ferro', None, 32, 7); Z = -.66   # candela accesa dentro un cerchio di ferro
        m.tornio([(0, 0), (.13, 0), (.165, .03), (.158, .036), (.12, .014), (.06, .014), (.062, .06), (.05, .06), (0, .03)], 'ferro', (c, 0, Z), 20); m.anello((c + .19, 0, Z + .035), .034, .008, 'ferro', None, 12, 6)
        m.tornio([(0, .02), (.05, .02), (.05, .28), (.056, .27), (.054, .305), (.03, .315), (0, .312)], 'ins_panna', (c, 0, Z), 14); m.tubo([(c, 0, Z + .31), (c, 0, Z + .335)], .006, 'cuoio_nero', 5)
        m.tornio([(0, 0), (.022, .015), (.036, .05), (.03, .085), (.012, .13), (0, .16)], 'ins_ocra', (c, 0, Z + .325), 12)
    elif k == 'fornaio':
        st('volute'); pendenti(m, (c - .14, c + .14), -.13); M = T(c, 0, -.38)   # brezel
        P = [(-.2, -.2), (-.16, -.15), (-.05, -.04), (.03, .015), (.02, .07), (.06, .15), (.17, .2), (.27, .12), (.27, -.03), (.17, -.18), (0, -.24)]; P += [(-x, z) for x, z in P[-2::-1]]
        Q = [P[0]] + [tuple(.5 * (2 * b + (d - a) * t + (2 * a - 5 * b + 4 * d - e) * t * t + (3 * b - a - 3 * d + e) * t ** 3) for a, b, d, e in zip(P[i - 1], P[i], P[i + 1], P[i + 2])) for i in range(1, len(P) - 2) for t in (0, .5)] + [P[-2], P[-1]]
        n = len(Q); K = [min(i, n - 1 - i) / (n / 2) for i in range(n)]; m.tubo([M @ Vector((x, (-.03 if i < n / 2 else .03) * max(0, 1 - 2.6 * K[i]) - .032 * max(0, 1 - 9 * K[i]), z + .02)) for i, (x, z) in enumerate(Q)], [.02 + .026 * math.sin(math.pi / 2 * min(1, k * 1.25)) for k in K], 'ins_ocra', 9)
    elif k == 'coltellinaio':
        st('esse'); pendenti(m, (c - .17, c + .17), -.13); M = tavola(m, 'scudo', c, -.4, .27, 'ins_blu')
        for s in (-1, 1):
            for v in (-1, 1): _coltello(m, M @ T(0, s * (.034 + .008 * v), .03) @ RZ(0 if s < 0 else math.pi) @ RY(v * .8 if v > 0 else math.pi + v * .8) @ T(-.02, 0, 0), .4, 'legno_scuro', .062)
    elif k == 'cestaio':
        st('arco'); m.catena((c, 0, -.01), (c, 0, -.09), .04); Z = -.62; n = 12   # cesta di ferro battuto a giorno
        R = lambda z: .15 + .065 * math.sin(min(1, z / .24) * 1.5)
        for z in (.0, .08, .16, .24): m.tubo([(c + R(z) * math.cos(a), R(z) * .8 * math.sin(a), Z + z) for a in (2 * math.pi * i / 20 for i in range(21))], .008 if z < .24 else .014, 'ferro', 5)
        for i in range(n):
            for v in (-1, 1): m.tubo([(c + R(z) * math.cos(a), R(z) * .8 * math.sin(a), Z + z) for z, a in ((q * .24, 2 * math.pi * i / n + v * q * .55) for q in (0, .33, .66, 1))], .0055, 'ferro', 4)
        m.tubo([(c + .2 * math.cos(a), 0, Z + .24 + .28 * math.sin(a)) for a in (math.pi * k_ / 16 for k_ in range(17))], .012, 'ferro', 7); m.sagoma(cerchio(.15, 20, sy=.8), 'legno_vecchio', .02, T(c, 0, Z) @ RX(math.pi / 2), .003)
        for x, y, r, q in ((-.08, .02, .075, 'ins_rosso'), (.075, -.03, .075, 'ins_ocra'), (.0, .06, .07, 'ins_verde')): m.palla((c + x, y, Z + .085), r, q, seg=12, an=8)
    elif k == 'vinaio':
        st('trave', .82); m.catena((c, 0, -.02), (c, 0, -.1), .04); g = m.rng; m.tubo([(c, 0, -.09), (c + .006, 0, -.13), (c, 0, -.2)], .013, 'ins_bruno', 6)
        for z, n, r in ((0, 5, .105), (-.078, 6, .118), (-.156, 5, .095), (-.232, 4, .066), (-.305, 2, .036), (-.37, 1, 0)):
            for i in range(n): a = 2 * math.pi * i / n + z * 9; m.palla((c + r * math.cos(a), r * .8 * math.sin(a), -.235 + z), .052, 'ins_viola', R=None, seg=8, an=6)
        m.palla((c, 0, -.3), .09, 'ins_viola', (1, .8, 1.5), None, 10, 7); F = curva_bot([(0, 0, 1), (.05, .05), (.03, .13, 1), (.11, .1), (.17, .16, 1), (.18, .07), (.26, .04, 1), (.18, -.01), (.17, -.1, 1), (.09, -.05), (.02, -.08, 1)], 3)
        for s, a in ((1, .1), (-1, .5)): m.sagoma([(s * x, z) for x, z in F][::s], 'ins_verde', .022, T(c, .02 * s, -.17) @ RY(s * a) @ RX(.15 * s), .005)
    elif k == 'speziale':
        st('tirante'); pendenti(m, (c - .15, c + .15), -.3); m.tubo([(c - .15, 0, -.3), (c - .15, 0, -.34), (c, 0, -.36), (c + .15, 0, -.34), (c + .15, 0, -.3)], .008, 'ferro', 5)
        _mortaio(m, (c - .03, 0, -.68), .19, 'ins_verde', 'ins_ocra'); m.tornio([(.165, .2), (.176, .205), (.18, .23), (.17, .236)], 'ottone', (c - .03, 0, -.68), 20)
    elif k == 'cappellaio':
        st('giglio', .84); pendenti(m, (c,), -.13); Mv = T(c, 0, -.47) @ RY(.13); C = (0, 0, 0); Q = (1, .42)   # feltro a tesa larga, poco profondo (se no da sotto si vede solo la tesa): calotta tonda, tesa appena rialzata, cordone
        m.tornio([(0, .015), (.15, .015), (.17, 0), (.33, .012), (.365, .035), (.372, .047), (.36, .05), (.325, .03), (.178, .028), (.17, .12), (.142, .195), (.085, .235), (0, .24)], 'ins_bruno', C, 30, 1, Mv, Q)
        m.tornio([(.176, .03), (.192, .036), (.188, .078), (.172, .082)], 'ins_rosso', C, 30, 1, Mv, Q); m.tubo([(c + .02, 0, -.24), (c, 0, -.12)], .006, 'ferro', 5)
        for v in (-1, 1): m.tubo([Mv @ Vector((.05 * v + .02 * q, v * (.079 + .05 * q), .05 - .04 * q)) for q in (0, .5, 1)], [.016, .012, .008], 'ins_rosso', 6)   # capi del cordone
    elif k == 'liutaio':
        st('volute'); pendenti(m, (c - .02,), -.09); M = T(c, 0, -.44) @ RY(.32)   # liuto: cassa a mandorla, rosa, manico e cavigliere piegato
        m.sagoma(curva_bot([(0, -.27), (.13, -.2), (.155, -.07), (.09, .07), (.03, .15, 1), (-.03, .15, 1), (-.09, .07), (-.155, -.07), (-.13, -.2)], 5), 'ins_ocra', .09, M, .024)
        m.sagoma([(-.026, .1), (.026, .1), (.021, .36), (-.021, .36)], 'legno_scuro', .045, M, .006); m.sagoma([(-.021, .345), (.021, .345), (.13, .42), (.115, .45)], 'legno_scuro', .04, M, .006)
        for s in (-1, 1):
            m.tornio([(0, 0), (.042, 0), (.042, .004), (0, .006)], 'cuoio_nero', (0, 0, 0), 16, 1, M @ T(0, s * .044, -.03) @ RX(-s * math.pi / 2)); m.anello((0, s * .047, -.03), .045, .006, 'legno_scuro', M, 18, 5); m.scatola((-.06, min(s * .043, s * .056), -.2), (.06, max(s * .043, s * .056), -.18), 'legno_scuro', M)
            for q in (-.013, -.004, .005, .014): m.tubo([M @ Vector((q * 2, s * .056, -.19)), M @ Vector((q, s * .03, .35))], .0018, 'cera', 3)
    elif k == 'calderaio':
        st('arco'); m.catena((c, 0, -.01), (c, 0, -.09), .04); r = .2; C = (c, 0, -.67); _paiolo(m, C, r, 'ferro', False); m.tubo([(c + r * math.cos(a), 0, C[2] + r + .37 * math.sin(a)) for a in (math.pi * i / 16 for i in range(17))], .011, 'ferro', 7)
        m.tornio([(r * 1.0, r * .55), (r * 1.045, r * .57), (r * 1.045, r * .7), (r * .99, r * .72)], 'rame', C, 24)
        for a in (.5, 2.6, 4.7): m.tubo([(c + r * .6 * math.cos(a), r * .6 * math.sin(a), C[2] + .03), (c + r * .72 * math.cos(a), r * .72 * math.sin(a), C[2] - .05)], [.018, .012], 'ferro', 6)
    elif k == 'pizzicagnolo':
        st('trave', .84); pendenti(m, (c - .13, c + .13), -.11); M = T(c, 0, -.37); A = [math.radians(62 + 300 * i / 30) for i in range(31)]   # forma di formaggio con lo spicchio che si stacca
        m.sagoma([(0, 0)] + [(.255 * math.cos(a), .255 * math.sin(a)) for a in A], 'ins_ocra', .13, M, .014); m.tubo([M @ Vector((.258 * math.cos(a), 0, .258 * math.sin(a))) for a in A], .012, 'ins_rosso', 6, 5.0)
        B = [math.radians(6 + 52 * i / 7) for i in range(8)]; m.sagoma([(.05, .03)] + [(.05 + .25 * math.cos(a), .03 + .25 * math.sin(a)) for a in B], 'ins_panna', .12, M, .012)
        for s in (-1, 1):
            for x, z, q in ((-.12, .08, .03), (-.04, -.13, .036), (-.15, -.07, .022), (.09, -.1, .024), (-.02, .13, .02)): m.tornio([(0, 0), (q, 0), (q * .9, .003), (0, .004)], 'legno_scuro', (0, 0, 0), 12, 1, M @ T(x, s * .064, z) @ RX(-s * math.pi / 2))
    elif k == 'libraio':
        st('esse'); pendenti(m, (c - .2, c + .2), -.16); M = T(c, 0, -.4)   # libro aperto visto di fronte
        m.sagoma(curva_bot([(-.3, -.19, 1), (-.15, -.2), (0, -.225, 1), (.15, -.2), (.3, -.19, 1), (.3, .21, 1), (.15, .2), (0, .165, 1), (-.15, .2), (-.3, .21, 1)], 4), 'ins_rosso', .05, M, .006)
        for s in (-1, 1): P = curva_bot([(.008, -.195, 1), (.1, -.155), (.2, -.155), (.275, -.17, 1), (.275, .2, 1), (.2, .215), (.1, .21), (.008, .17, 1)], 4); m.sagoma([(s * x, z) for x, z in P][::s], 'ins_panna', .1, M, .02)
        for s in (-1, 1): m.tubo([M @ Vector((x, s * .052, z)) for x, z in ((.0, .165), (.012, -.05), (.03, -.26))], [.008, .009, .009], 'stoffa_rossa', 5, .5)
        for x in (-.285, .285): m.tornio([(0, 0), (.02, 0), (.014, .012), (0, .016)], 'ottone', (0, 0, 0), 9, 1, M @ T(x, -.026, .17) @ RX(math.pi / 2)); m.tubo([M @ Vector((x * .7, 0, .2)), M @ Vector((x * .7, 0, .245))], .007, 'ferro', 5)
    elif k == 'chiavaio':
        st('tirante', .8); m.catena((c, 0, -.01), (c, 0, -.1), .04); M = T(c, 0, -.2)   # grande chiave: testa a trifoglio, canna, ingegno
        for x, z in ((-.072, -.03), (.072, -.03), (0, .055)): m.anello((x, 0, z), .062, .017, 'ferro', M, 20, 8)
        m.tubo([M @ Vector((0, 0, z)) for z in (-.06, -.1, -.12, -.14, -.3, -.5, -.52)], [.02, .034, .02, .021, .02, .02, .014], 'ferro', 10); m.sagoma([(.01, -.36), (.15, -.36), (.15, -.395), (.095, -.395), (.095, -.42), (.15, -.42), (.15, -.49), (.11, -.49), (.11, -.455), (.07, -.455), (.07, -.49), (.01, -.49)][::-1], 'ferro', .026, M, .003)
        m.tornio([(.02, -.012), (.03, -.006), (.03, .006), (.02, .012)], 'ottone', (c, 0, -.36), 12)
    elif k == 'sellaio':
        st('giglio', .82); pendenti(m, (c - .13, c + .13), -.13); M = tavola(m, 'tonda', c, -.41, .27, 'ins_verde')
        m.sagoma(_ferro_cavallo(.18), 'acciaio', .078, M @ T(0, 0, .01), .008)
        for s in (-1, 1):
            for a in (-20, 15, 50, 130, 165, 200): m.tornio([(0, 0), (.011, 0), (.008, .006), (0, .007)], 'ferro', (0, 0, 0), 7, 1, M @ T(.148 * math.cos(math.radians(a)), s * .039, .01 + .168 * math.sin(math.radians(a))) @ RX(-s * math.pi / 2))

# --- distribuzione: un mestiere per ogni banco di Via Maestra, tutti diversi (nome della casa, posto lungo la facciata) ---
MESTIERI = {('Via_Maestra_a_01', 0): 'calzolaio', ('Via_Maestra_a_01', 1): 'sarto', ('Casa_del_Mercante', 0): 'granaglie', ('Casa_del_Mercante', 1): 'cambiavalute', ('Via_Maestra_a_02', 0): 'vasaio',
            ('Via_Maestra_a_03', 0): 'candelaio', ('Via_Maestra_a_04', 0): 'fornaio', ('Via_Maestra_a_05', 0): 'coltellinaio', ('Via_Maestra_a_07', 0): 'cestaio',
            ('Via_Maestra_b_07', 0): 'vinaio', ('Via_Maestra_b_06', 0): 'speziale', ('Via_Maestra_b_05', 1): 'cappellaio', ('Via_Maestra_b_05', 0): 'liutaio', ('Via_Maestra_b_04', 0): 'calderaio',
            ('Via_Maestra_b_02', 0): 'pizzicagnolo', ('Via_Maestra_b_01', 1): 'libraio', ('Via_Maestra_b_01', 0): 'chiavaio', ('Via_Maestra_b_00', 0): 'sellaio',
            ('Locanda_del_Cinghiale', 0): 'locanda_1', ('Locanda_del_Cinghiale', 1): 'locanda_2', ('Locanda_del_Cinghiale', 2): 'locanda_3'}   # locanda: senza insegna di mestiere
BOTTEGHE_CHIUSE = {'liutaio': 'imposte_verdi', 'chiavaio': 'assi'}   # imposte accostate: mestiere -> materiale delle tavole
PENOMBRA_SOLE = .7             # schiarita degli interni sul lato che guarda a sud (il banco prende gia' un po' di sole)
# tende: tela di ogni bottega (None = senza tenda); le botteghe non elencate la prendono da tende_vie, diversa dalle vicine
TENDE = {'calzolaio': 'robbia', 'sarto': 'guado_righe', 'granaglie': 'lino', 'cambiavalute': 'oliva', 'vasaio': None, 'candelaio': 'ocra', 'fornaio': 'robbia_righe', 'coltellinaio': None, 'cestaio': 'oliva_righe',
         'vinaio': 'ocra_righe', 'speziale': 'guado', 'liutaio': None, 'cappellaio': 'robbia_righe', 'calderaio': None, 'pizzicagnolo': 'lino_bordo', 'libraio': 'robbia', 'chiavaio': None, 'sellaio': 'ocra',
         'locanda_1': 'oliva_righe', 'locanda_2': 'lino', 'locanda_3': 'guado'}
TENDE_BALZA = {'sarto': 'dritta'}   # le altre balze variano da sole; questa dritta: scopre l'insegna del cambiavalute
TENDE_LONTANE = 14.0           # due tende uguali non stanno piu' vicine di cosi' (m)
TENDE_SENZA = 0.2              # probabilita' di non avere la tenda (botteghe non elencate)
BOTTEGHE = []                  # (casa, matrice, larghezza della casa, mezzo dell'arco, larghezza, cima dell'arco, muro del primo piano): da edificio()
INSEGNE_POSTE = {}             # mestiere -> matrice dell'insegna (per i controlli)
INSEGNA_SPORGE = {}            # mestiere -> braccio piu' lungo di tanto (m)
INSEGNA_POSTO = {'cambiavalute': (2.35, -0.12)}   # posto deciso a mano (dal mezzo dell'arco, quota): oltre l'anta di carico, si vede intera dalla piazza
INSEGNE_LONTANE = 2.2         # distanza minima fra due insegne, se no si coprono
INSEGNA_ALTA = 3.92            # quota del braccio: la figura pende fra 3,2 e 3,8 m, sopra la tenda e sotto le finestre

class _Tela(Merce):
    """Tende: UV nelle caselle di CELLE_TENDE; materiale 0 = tela, 1 = ferro."""
    uv_di = staticmethod(lambda cella, s, t: ((CELLE_TENDE[cella][0] + MARGINE_CELLA + s * (1 - 2 * MARGINE_CELLA)) / 2, 1 - (CELLE_TENDE[cella][1] + 1 - MARGINE_CELLA - t * (1 - 2 * MARGINE_CELLA)) / 5))
def _tenda_tinta(m, w, zb, cella, balza):
    """Tenda di bottega: falda di tela un poco cedevole su due bracci e un'asta di ferro, balza dritta, a onde o a punte."""
    x0, x1 = -w / 2 - .25, w / 2 + .25; z = zb + .05; y1, za, zo = -1.1, z + .35, z - .1; nu, nv = 10, 3; g = m.rng; molle = g.uniform(.02, .045); tf = .17   # tf = quota nell'immagine della piega fra falda e balza
    P = lambda u, v: (x0 + (x1 - x0) * u, -.02 + (y1 + .02) * v, za + (zo - za) * v - molle * math.sin(math.pi * v) * (.55 + .45 * abs(math.sin(math.pi * u * 2))))
    m.mi = 0; m.griglia([[P(i / nu, 1 - k / nv) for i in range(nu + 1)] for k in range(nv + 1)], cella, chiusa=False, uvf=lambda k, i: (i / nu, tf + (1 - tf) * k / nv))
    n = 20; onda = {'dritta': lambda u: .05, 'onde': lambda u: .07 * abs(math.sin(math.pi * u * 5)), 'punte': lambda u: .075 * (1 - abs((u * 5) % 1 * 2 - 1))}[balza]
    basso = [zo - .19 - onda(i / n) for i in range(n + 1)]
    m.griglia([[(x0 + (x1 - x0) * i / n, y1, basso[i]) for i in range(n + 1)], [(x0 + (x1 - x0) * i / n, y1, zo) for i in range(n + 1)]], cella, chiusa=False, uvf=lambda k, i: (i / n, tf if k else max(0, tf * (1 - (zo - basso[i]) / .265))))
    m.mi = 1
    for x in (x0 + .05, x1 - .05): m.tubo([(x, .0, za - .035), (x, y1 + .02, zo - .02)], .012, None, 5)
    m.tubo([(x0 + .02, y1 + .02, zo - .02), (x1 - .02, y1 + .02, zo - .02)], .012, None, 5)
def tende_vie(coll):
    """Tende delle botteghe fuori dalla piazza: toglie quelle a righe rosse fatte con la casa (RNG non cambia) e mette tele
    diverse, in un oggetto solo e un materiale solo. Le tende della piazza (file Casa_S, N, E, O) restano come sono."""
    viste = {}
    for nome, M, W, x, w, zb, y1 in BOTTEGHE:
        if not nome.startswith(('Casa_S_', 'Casa_N_', 'Casa_E_', 'Casa_O_')): viste.setdefault(nome, {})[round(x, 3)] = (M @ T(x, 0, 0), w, zb)
    lista = [(n, k, *viste[n][x]) for n in sorted(viste) for k, x in enumerate(sorted(viste[n]))]; via = {}
    for ob in list(bpy.context.scene.objects):
        nomi = [s.material.name if s.material else '' for s in ob.material_slots] if ob.type == 'MESH' else []
        qui = [q for q in lista if ob.name.startswith(q[0])]
        if 'tenda_bottega' not in nomi or not qui: continue
        it, fe = nomi.index('tenda_bottega'), nomi.index('ferro'); bm = bmesh.new(); bm.from_mesh(ob.data); togli = []
        for n, k, B, w, zb in qui:
            I_ = B.inverted() @ ob.matrix_world; z = zb + .05; prima = len(togli)
            for f in bm.faces:
                if f.material_index not in (it, fe): continue
                L = [I_ @ v.co for v in f.verts]
                if f.material_index == it: si = all(abs(p.x) < w / 2 + .27 and -1.13 < p.y < .02 and z - .4 < p.z < z + .38 for p in L)
                else: si = all(abs(abs(p.x) - w / 2 - .2) < .02 and -1.1 < p.y < 0 and z + .07 < p.z < z + .12 for p in L)
                if si: togli.append(f)
            if len(togli) > prima: via[n, k] = len(togli) - prima
        if togli: bmesh.ops.delete(bm, geom=togli, context='FACES'); bm.to_mesh(ob.data)
        bm.free()
    bm = nuovo_bm(); messe = []; senza = []; V = sorted(CELLE_TENDE)
    for n, k, B, w, zb in sorted(lista, key=lambda q: (MESTIERI.get(q[:2]) not in TENDE, q[:2])):   # prima quelle decise a mano
        g = random.Random(f'tenda {n} {k}'); c = B.translation; che = MESTIERI.get((n, k))
        if che in TENDE: tela = TENDE[che]
        else:
            vicine = {t for t, p in messe if (p - c).length < TENDE_LONTANE}; tela = None if g.random() < TENDE_SENZA and n != 'Forno' else g.choice([v for v in V if v not in vicine])
        if (n, k) not in via: print('    TENDA VECCHIA NON TROVATA', n, k)
        if tela is None: senza.append(che or n); continue
        doppie = [round((p - c).length, 1) for t, p in messe if t == tela and (p - c).length < TENDE_LONTANE]
        if doppie: print('    TENDE UGUALI VICINE', n, k, tela, doppie)
        messe.append((tela, c.copy())); _tenda_tinta(_Tela(g, bm, 0, B), w, zb, tela, TENDE_BALZA.get(che) or ('dritta', 'onde', 'punte')[(V.index(tela) + k) % 3])
    ob = oggetto('Tende_botteghe', bm, ['tenda_bottega_tinte', 'ferro'], coll, ricalcola=False)
    print(f"Tende delle botteghe fuori dalla piazza: {len(messe)} con {len({t for t, _ in messe})} tele diverse, {len(senza)} senza ({', '.join(senza)}), vecchie tolte {len(via)}")
    return ob

def botteghe_via_maestra(coll):
    """Merce, fondi e insegne delle botteghe di Via Maestra, in un oggetto solo. Da chiamare alla fine: niente si sposta piu'."""
    bm = nuovo_bm(); legni = nuovo_bm(); viste = {}; conta = {}; INSEGNE_POSTE.clear()
    for nome, M, W, x, w, zb, y1 in BOTTEGHE:
        viste.setdefault(nome, {})[round(x, 3)] = (M, W, x, w, zb, y1)
    lista = [(n, k, *viste[n][x]) for n in sorted(viste) for k, x in enumerate(sorted(viste[n])) if (n, k) in MESTIERI]
    for nome, k, M, W, x, w, zb, y1 in lista:
        che = MESTIERI[nome, k]; g = random.Random('bottega ' + che); n0 = len(bm.faces); m = Bottega(g, bm, M @ T(x, 0, 0), w, zb); m.legni = legni
        if che in BOTTEGHE_CHIUSE: bot_chiusa(m, 1 if g.random() < .5 else -1, BOTTEGHE_CHIUSE[che])
        else: globals()['bot_' + che](m); _pezzi_nella_bottega(m)
        nb = len(bm.faces)
        if che.startswith('locanda'): conta[che] = (sum(len(f.verts) - 2 for f in list(bm.faces)[n0:nb]), 0); continue
        ins = bmesh.new(); mi = Bottega(g, ins, Matrix.Identity(4), w, zb); mi.mi = 0; mi.q = .74; insegna_bottega(mi, che)
        Ms, libero = _posto_insegna(ins, M, W, x, w, y1, 1 if x > W / 2 else -1, INSEGNA_POSTO.get(che)); INSEGNE_POSTE[che] = Ms
        t_ = lambda F: sum(len(f.verts) - 2 for f in F)
        conta[che] = (t_(list(bm.faces)[n0:nb]), t_(ins.faces)); basso = min((Ms @ v.co).z for v in ins.verts)
        me = bpy.data.meshes.new('_insegna'); ins.to_mesh(me); ins.free(); me.transform(Ms); bm.from_mesh(me); bpy.data.meshes.remove(me)
        c = M @ Vector((x, 0, 0)); print(f"    bottega {che:13} {nome} ({c.x:.2f}; {c.y:.2f}) larga {w:.2f} m, triangoli merce {conta[che][0]}, insegna {conta[che][1]}, da terra {basso:.2f} m{'' if libero else ' - INSEGNA SENZA POSTO LIBERO'}")
    ob_l = oggetto("Botteghe_legni", legni, LEGNI_BOTTEGHE, coll, ricalcola=False); uv_finale(ob_l)
    ob = oggetto("Botteghe_merce", bm, ['merci_botteghe', 'merci_botteghe_vicino'], coll, ricalcola=False)
    # penombra: quanto schiarire ogni punto dentro l'arco (0 = filo del muro, 1 = scaffali e fondo; piu' forte nelle botteghe
    # che guardano a nord, sempre in ombra). Lo legge l'esportatore (INTERNI_BOTTEGHE): solo colori dei vertici, nessuna luce
    for o_, da, forza in ((ob, -.12, 1.0), (ob_l, .5, .35)):   # dei legni solo il fondo: le ante stanno al sole
        co = np.empty(len(o_.data.vertices) * 3, np.float32); o_.data.vertices.foreach_get('co', co); co = np.c_[co.reshape(-1, 3), np.ones(len(co) // 3)]; pen = np.zeros(len(co), np.float32)
        for n, k, M, W, x, w, zb, y1 in lista:
            L = co @ np.array((M @ T(x, 0, 0)).inverted()).T; dentro = (np.abs(L[:, 0]) < w / 2 + .06) & (L[:, 1] > da) & (L[:, 1] < 1.3) & (L[:, 2] < zb + .02)
            t = np.clip((L[:, 1] + .1) / .95, 0, 1); pen[dentro] = (forza * (.3 + .7 * t) * (1.0 if -M[1][1] > 0 else PENOMBRA_SOLE))[dentro]
        o_.data.attributes.new('penombra', 'FLOAT', 'POINT').data.foreach_set('value', pen)
    ob['centri_botteghe'] = [v for n, k, M, W, x, *_ in lista for v in (M @ Vector((x, .3, 0)))[:2]]   # il sito: merce solo vicino a chi guarda
    print("Botteghe di Via Maestra:", len(lista), "- triangoli", sum(a + b for a, b in conta.values()), "- senza mestiere:", [k for k in MESTIERI if k not in {(l[0], l[1]) for l in lista}])
    return ob
_ALBERI = {}
def _posto_insegna(ins, M, W, x, w, y1, verso=1, fisso=None):
    """Posto dell'insegna: a lato dell'arco, sopra la tenda; il primo dove la figura non tocca niente (finestre, imposte, lanterne)."""
    alb = BVHTree.FromBMesh(ins); primo = None
    if fisso: return M @ T(x + fisso[0], y1, INSEGNA_ALTA + fisso[1]) @ RZ(-math.pi / 2), True
    for lontane, dz in ((d, z) for d in (INSEGNE_LONTANE, 1.8, 1.4) for z in (0, .08, -.1, .16)):   # se non c'e' posto si stringe la distanza
        for dx in (w / 2 + .12, -w / 2 - .12, w / 2 + .3, -w / 2 - .3, w / 2 - .1, -w / 2 + .1, w / 2 + .5, -w / 2 - .5, 0):
            dx *= verso
            if not .3 < x + dx < W - .3: continue
            Ms = M @ T(x + dx, y1, INSEGNA_ALTA + dz) @ RZ(-math.pi / 2); primo = primo or Ms
            if any((Ms.translation - q.translation).length < lontane for q in INSEGNE_POSTE.values()): continue
            c = Ms @ Vector((max(v.co.x for v in ins.verts) / 2, 0, -.3)); tocca = False
            for (V, F) in _vicini_bot(c):
                L = Ms.inverted(); Vl = [L @ v for v in V]; sopra = [f for f in F if any(Vl[i].x > .03 for i in f)]
                if sopra and alb.overlap(BVHTree.FromPolygons([(v if v.x > .03 else Vector((.03, v.y, v.z))) for v in Vl], sopra)): tocca = True; break
            if not tocca: return Ms, True
    return primo, False
def _vicini_bot(c, r=1.1):
    """Facce della scena entro r metri da c, oggetto per oggetto (per le insegne)."""
    for ob in bpy.context.scene.objects:
        if ob.type != 'MESH' or ob.name.startswith('Botteghe'): continue
        d = _ALBERI.get(ob.name)
        if d is None:
            me = ob.data; V = np.empty(len(me.vertices) * 3, np.float32); me.vertices.foreach_get('co', V); Mw = np.array(ob.matrix_world); V = V.reshape(-1, 3) @ Mw[:3, :3].T + Mw[:3, 3]; d = _ALBERI[ob.name] = (V, V.min(0) if len(V) else None, V.max(0) if len(V) else None)
        V, a, b = d; q = np.array(c)
        if a is None or (q + r < a).any() or (q - r > b).any(): continue
        if len(d[0]) > 0:
            me = ob.data; n = len(me.polygons); K = np.empty(n * 3, np.float32); me.polygons.foreach_get('center', K); Mw = np.array(ob.matrix_world); K = K.reshape(-1, 3) @ Mw[:3, :3].T + Mw[:3, 3]
            ar = np.empty(n, np.float32); me.polygons.foreach_get('area', ar); s = np.nonzero(np.linalg.norm(K - q, axis=1) < r + np.sqrt(ar))[0]
            if len(s):
                P = [list(me.polygons[int(i)].vertices) for i in s]; us = sorted({v for p in P for v in p}); po = {v: i for i, v in enumerate(us)}
                yield [Vector(V[v]) for v in us], [[po[v] for v in p] for p in P]

# <<< botteghe
def mercato(coll):
    ang0 = rr(0, 0.3); pos = []
    for i in range(N_BANCARELLE):
        a = ang0 + 2 * math.pi * i / N_BANCARELLE + rr(-0.05, 0.05)
        p = Vector((10.3 * math.cos(a), 7.6 * math.sin(a), 0))
        r = Vector((p.x / 10.3 ** 2, p.y / 7.6 ** 2, 0)).normalized()
        x = r.cross(Vector((0, 0, 1)))
        Mw = Matrix.Translation(p - x * 1.3) @ RZ(math.atan2(x.y, x.x))
        c1, c2 = TELI[i % len(TELI)]
        nome_t = f"telo_{i:02d}"
        tessuto(nome_t, c1, c2)
        botte_y = bancarella(f"Bancarella_{i:02d}", Mw, nome_t, coll, PIANI_INCLINATI.get(MERCE_BANCHI[i % len(MERCE_BANCHI)], 0.0))
        merce_banco(i, Mw, coll, botte_y)
        pos.append((p, r))
    return pos

def in_piazza(M, W, margine=1.0):
    c = M @ Vector((W / 2, 0, 0))
    return abs(c.x) < PIAZZA_X + 0.5 - margine and abs(c.y) < PIAZZA_Y + 0.5 - margine or \
        (abs(abs(c.x) - PIAZZA_X) < 0.6 and abs(c.y) < PIAZZA_Y - margine) or \
        (abs(abs(c.y) - PIAZZA_Y) < 0.6 and abs(c.x) < PIAZZA_X - margine)

def vaso(bm, x, y, Il, M):
    Mv = M @ T(x, y, 0)
    s = rr(0.8, 1.25)
    lathe(bm, [(0.14 * s, 0.0), (0.18 * s, 0.05), (0.22 * s, 0.38 * s), (0.25 * s, 0.42 * s),
               (0.25 * s, 0.47 * s), (0.21 * s, 0.47 * s)], 18, Il['terracotta'], Mv)
    fiore = Il[rc(['fiori_rossi', 'fiori_viola'])] if RNG.random() < 0.5 else Il['foglie']
    zc = 0.47 * s + 0.25 * s
    for _ in range(int(40 * s)):
        a = rr(0, 2 * math.pi); r = rr(0, 0.27 * s); h = rr(-0.22, 0.25) * s
        mi = fiore if (h > 0.1 * s and RNG.random() < 0.4) else Il['foglie']
        sfera(bm, (r * math.cos(a), r * math.sin(a), zc + h), rr(0.06, 0.11) * s, mi, Mv, sub=1)

# ----------------------------------------------------------------------
#  SPAZIO LIBERO DAVANTI A PORTE E BOTTEGHE
# ----------------------------------------------------------------------
OGGETTI_SPARSI = ('Oggetti_scena', 'Accessori', 'Bancarella')   # piu' gli oggetti *_dettagli degli edifici con un ruolo

def _pezzi(me):
    """Pezzi staccati di una mesh (vertici collegati da spigoli): array con il numero del pezzo di ogni vertice."""
    nv = len(me.vertices); e = np.empty(len(me.edges) * 2, np.int64); me.edges.foreach_get('vertices', e)
    e = e.reshape(-1, 2); pad = np.arange(nv)
    def radice(i):
        while pad[i] != i:
            pad[i] = pad[pad[i]]; i = pad[i]
        return i
    for a, b in e.tolist():
        ra, rb = radice(a), radice(b)
        if ra != rb:
            pad[max(ra, rb)] = min(ra, rb)
    return np.array([radice(i) for i in range(nv)], np.int64)

def liberi_davanti(tolte):
    """Davanti a ogni porta rimasta e a ogni banco di bottega (ZONE_LIBERE, solo piano terra) lascia DAVANTI_LIBERO m
    liberi, larghi quanto il vano. Gli oggetti sparsi (botti, casse, sacchi, vasi, tavoli, cataste: gruppi di pezzi
    che si toccano negli oggetti OGGETTI_SPARSI e *_dettagli) che entrano in quello spazio si spostano lungo la
    facciata quanto basta (fino a 3 m, su suolo alla stessa quota, fuori dai muri, lontani dagli altri oggetti e dagli
    altri spazi liberi) o si tolgono; quelli piu' grandi di OGGETTI_MAX si segnalano soltanto. Si fa alla fine e
    muove geometria gia' costruita: nessun numero casuale, la sequenza resta quella di prima."""
    zone = [z for z in ZONE_LIBERE if z[2] is None or z[2] not in tolte]
    sc = bpy.context.scene
    sparsi = [o for o in sc.objects if o.type == 'MESH' and len(o.data.vertices)
              and (o.name.startswith(OGGETTI_SPARSI) or o.name.endswith('_dettagli'))]
    # muri e tetti delle costruzioni (gli oggetti sparsi no) e suolo: per non spostare un oggetto dentro un muro o su
    # un gradino
    pol_m, V_m, pol_s, V_s = [], [], [], []
    suolo = [o for o in collezione("Piazza").objects if o.type == 'MESH' and o.name != 'Fontana']
    for o in sc.objects:
        if o.type != 'MESH' or o in sparsi or o.hide_render:
            continue
        if o in suolo:
            me = o.data; Mw = o.matrix_world; b = len(V_s)
            V_s += [Mw @ v.co for v in me.vertices]; pol_s += [[b + i for i in p.vertices] for p in me.polygons]
            continue
        d = _muri_oggetto(o)
        if d is None:
            continue
        sel = np.nonzero(d['CH'])[0]
        if not len(sel):
            continue
        b = len(V_m); V_m += d['V'].tolist()
        pol_m += [[b + i for i in p] for p in _poligoni(d['lv'], d['ls'], d['lt'], sel)]
    bvh_m = BVHTree.FromPolygons(V_m, pol_m, all_triangles=False, epsilon=0.0)
    bvh_s = BVHTree.FromPolygons([tuple(v) for v in V_s], pol_s, all_triangles=False, epsilon=0.0)
    # gruppi = un oggetto: pezzi che si compenetrano in pianta (5 mm) e si toccano in altezza (1 cm): botte coi cerchi,
    # pila di casse, vaso con le foglie; due botti affiancate restano due oggetti
    gruppi = []   # (oggetto, indici dei vertici, vertici in coordinate di mondo)
    for o in sparsi:
        me = o.data; co = np.empty(len(me.vertices) * 3); me.vertices.foreach_get('co', co)
        Mw = np.array(o.matrix_world); W_ = co.reshape(-1, 3) @ Mw[:3, :3].T + Mw[:3, 3]
        pz = _pezzi(me); ids, inv = np.unique(pz, return_inverse=True)
        lo = np.full((len(ids), 3), np.inf); hi = np.full((len(ids), 3), -np.inf)
        np.minimum.at(lo, inv, W_); np.maximum.at(hi, inv, W_)
        pad = list(range(len(ids))); cella = {}
        def rad(i):
            while pad[i] != i:
                pad[i] = pad[pad[i]]; i = pad[i]
            return i
        for i in range(len(ids)):
            for cx in range(int(math.floor(lo[i, 0] - 0.01)), int(math.floor(hi[i, 0] + 0.01)) + 1):
                for cy in range(int(math.floor(lo[i, 1] - 0.01)), int(math.floor(hi[i, 1] + 0.01)) + 1):
                    for j in cella.get((cx, cy), ()):
                        if ((lo[i, :2] + 0.005 < hi[j, :2]).all() and (lo[j, :2] + 0.005 < hi[i, :2]).all()
                                and lo[i, 2] - 0.01 <= hi[j, 2] and lo[j, 2] - 0.01 <= hi[i, 2]):
                            ri, rj = rad(i), rad(j)
                            if ri != rj:
                                pad[max(ri, rj)] = min(ri, rj)
                    cella.setdefault((cx, cy), []).append(i)
        g = np.array([rad(i) for i in range(len(ids))])[inv]
        for r in np.unique(g).tolist():
            iv = np.nonzero(g == r)[0]
            gruppi.append([o, iv, W_[iv]])
    scatole = [(G[2].min(0), G[2].max(0)) for G in gruppi]
    def dentro(W_, z, poligoni):
        """Il gruppo (vertici W_, facce 'poligoni') entra nello spazio libero z (fino a 1,8 m d'altezza)? Prima le
        scatole lungo la facciata, poi il confronto esatto: un vertice dentro o una faccia che attraversa lo spazio
        (le scatole di un'aiuola lunga e di traverso coprivano porte lontane mezzo metro)."""
        _, _, _, P0, t, n, hw = z
        R = W_ - np.array(P0)
        s_, d_, h_ = R @ np.array(t), R @ np.array(n), R[:, 2]
        if not (s_.max() > -hw and s_.min() < hw and d_.max() > 0.02 and d_.min() < DAVANTI_LIBERO and h_.min() < 1.8):
            return False
        if ((np.abs(s_) < hw) & (d_ > 0.02) & (d_ < DAVANTI_LIBERO) & (h_ < 1.8)).any():
            return True
        ang = [P0 + t * a_ + n * b_ + Vector((0, 0, c_)) for c_ in (0.0, 1.8) for (a_, b_) in
               ((-hw, 0.02), (hw, 0.02), (hw, DAVANTI_LIBERO), (-hw, DAVANTI_LIBERO))]
        scatola = BVHTree.FromPolygons(ang, [(0, 1, 2, 3), (4, 7, 6, 5), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)],
                                       all_triangles=False, epsilon=0.0)
        return bool(scatola.overlap(BVHTree.FromPolygons(W_.tolist(), poligoni, all_triangles=False, epsilon=0.0)))
    def vicine(W_):
        c = W_.mean(0)
        return [z for z in zone if (z[3].x - c[0]) ** 2 + (z[3].y - c[1]) ** 2 < 49]
    def posto_buono(gi, W2, poligoni):
        lo2, hi2 = W2.min(0), W2.max(0)
        if any(dentro(W2, z, poligoni) for z in vicine(W2)):
            return False
        bvh2 = BVHTree.FromPolygons(W2.tolist(), poligoni, all_triangles=False, epsilon=0.0)
        if bvh_m.overlap(bvh2):
            return False
        for j, (a, b) in enumerate(scatole):   # altri oggetti: prima le scatole, poi la geometria vera
            if j != gi and (lo2[:2] < b[:2] + 0.03).all() and (a[:2] < hi2[:2] + 0.03).all() and lo2[2] < b[2] and a[2] < hi2[2]:
                if bvh_gruppo(j).overlap(bvh2):
                    return False
        for (x, y) in ((lo2[0], lo2[1]), (lo2[0], hi2[1]), (hi2[0], lo2[1]), (hi2[0], hi2[1]), ((lo2[0] + hi2[0]) / 2, (lo2[1] + hi2[1]) / 2)):
            h = bvh_s.ray_cast(Vector((x, y, lo2[2] + 0.5)), Vector((0, 0, -1)), 1.0)
            if h[0] is None or abs(h[0].z - lo2[2]) > 0.06:
                return False
        return True
    poli_g = {}
    def poligoni_gruppo(j):
        if j not in poli_g:
            o_, iv_, _ = gruppi[j]; sel_ = set(iv_.tolist()); loc_ = {v: i for i, v in enumerate(iv_.tolist())}
            poli_g[j] = [[loc_[v] for v in p_.vertices] for p_ in o_.data.polygons if p_.vertices[0] in sel_]
        return poli_g[j]
    def bvh_gruppo(j):
        return BVHTree.FromPolygons(gruppi[j][2].tolist(), poligoni_gruppo(j), all_triangles=False, epsilon=0.0)
    casi = []; via = {}; sposta = {}
    for gi, (o, iv, W_) in enumerate(gruppi):
        zz = [z for z in vicine(W_) if dentro(W_, z, poligoni_gruppo(gi))]
        if not zz:
            continue
        z = zz[0]; lo_, hi_ = scatole[gi]; c = W_.mean(0)
        dim = f"{hi_[0] - lo_[0]:.1f} x {hi_[1] - lo_[1]:.1f} x {hi_[2] - lo_[2]:.1f} m"
        if max(hi_[0] - lo_[0], hi_[1] - lo_[1], hi_[2] - lo_[2]) > OGGETTI_MAX:
            casi.append((o.name, z, c, f'troppo grande: lasciato ({dim})')); continue
        if not DAVANTI_REGOLA:
            casi.append((o.name, z, c, 'lasciato (solo conteggio)')); continue
        _, _, _, P0, t, n, hw = z
        s_ = (W_ - np.array(P0)) @ np.array(t)
        a, b = -hw - s_.max() - 0.05, hw - s_.min() + 0.05
        prove = sorted([a - 0.25 * q for q in range(13)] + [b + 0.25 * q for q in range(13)], key=abs)
        poligoni = poligoni_gruppo(gi)
        esito = None
        for dlt in prove:
            if abs(dlt) > 3.0:
                continue
            W2 = W_ + dlt * np.array(t)
            if posto_buono(gi, W2, poligoni):
                esito = dlt; break
        if esito is None:
            via.setdefault(o.name, []).append(iv); scatole[gi] = (np.full(3, 1e9), np.full(3, 1e9))
            casi.append((o.name, z, c, 'tolto'))
        else:
            W2 = W_ + esito * np.array(t); gruppi[gi][2] = W2; scatole[gi] = (W2.min(0), W2.max(0))
            sposta.setdefault(o.name, []).append((iv, esito * np.array(t)))
            casi.append((o.name, z, c, f"spostato di {esito:+.2f} m"))
    for o in sparsi:   # applica: spostamenti (in coordinate dell'oggetto) e pezzi tolti
        if o.name not in sposta and o.name not in via:
            continue
        me = o.data; Rinv = np.array(o.matrix_world.inverted().to_3x3())
        co = np.empty(len(me.vertices) * 3); me.vertices.foreach_get('co', co); co = co.reshape(-1, 3)
        for iv, dv in sposta.get(o.name, ()):
            co[iv] += Rinv @ dv
        me.vertices.foreach_set('co', co.ravel()); me.update()
        if o.name in via:
            bm = bmesh.new(); bm.from_mesh(me); bm.verts.ensure_lookup_table()
            bmesh.ops.delete(bm, geom=[bm.verts[i] for iv in via[o.name] for i in iv.tolist()], context='VERTS')
            bm.to_mesh(me); bm.free()
    conta = {}
    for (on, z, c, e) in casi:
        k_ = (z[1], e.split(' ')[0])
        conta[k_] = conta.get(k_, 0) + 1
    print(f"Oggetti a meno di {DAVANTI_LIBERO:.1f} m davanti a porte e botteghe ({len(zone)} spazi): {len(casi)}",
          dict(sorted(conta.items())))
    for (on, z, c, e) in casi:
        print(f"    {on} ({c[0]:.2f}; {c[1]:.2f}) davanti a {z[1]} di {z[0]}: {e}")
    return casi

def oggetti_scena(coll, facciate):
    mats = ['legno_grezzo', 'ferro', 'juta', 'vimini', 'assi', 'legno_travi', 'mela', 'cavolo', 'arancia', 'pane',
            'terracotta', 'foglie', 'fiori_rossi', 'fiori_viola', 'merci_pezzi']
    Il = {n: i for i, n in enumerate(mats)}
    bm = nuovo_bm()
    facciate = [f for f in facciate if in_piazza(f[0], f[1])]
    for (M, W, stile, bottega, n) in facciate:
        if RNG.random() < 0.55:
            for q in range(RNG.randint(1, 2)):
                vaso(bm, rr(0.4, W - 0.4), -0.45, Il, M)
        if RNG.random() < (0.7 if bottega else 0.3):
            x = rr(0.6, W - 0.6)
            k = RNG.randint(1, 3)
            for q in range(k):
                botte(bm, x + q * 0.62, -0.55 - rr(0, 0.15), Il['legno_grezzo'], Il['ferro'], M)
            if RNG.random() < 0.6:
                xx = x + k * 0.62 + 0.2
                box(bm, (xx, -0.95, 0), (xx + 0.6, -0.5, 0.42), Il['legno_grezzo'], M)
                if RNG.random() < 0.5:
                    box(bm, (xx + 0.05, -0.92, 0.42), (xx + 0.55, -0.53, 0.8), Il['legno_grezzo'], M)
            if RNG.random() < 0.5:
                sacco(bm, x - 0.5, -0.6, Il['juta'], M, rr(0, 3), Il['merci_pezzi'])
    # carretto
    Mc = T(PIAZZA_X - 3.2, -5.0, 0) @ RZ(math.radians(rr(60, 80)))
    box(bm, (-1.1, -0.6, 0.62), (1.1, 0.6, 0.7), Il['assi'], Mc)
    for (a, b) in [((-1.1, -0.6), (1.1, -0.56)), ((-1.1, 0.56), (1.1, 0.6)), ((-1.1, -0.6), (-1.06, 0.6)), ((1.06, -0.6), (1.1, 0.6))]:
        box(bm, (a[0], a[1], 0.7), (b[0], b[1], 1.05), Il['assi'], Mc)
    for sy in (-0.72, 0.72):
        Mw = Mc @ T(0.1, sy, 0.55) @ RX(math.radians(90))
        lathe(bm, [(0.55, -0.04), (0.55, 0.04), (0.48, 0.04), (0.48, -0.04)], 28, Il['legno_travi'], Mw, chiuso=True)
        lathe(bm, [(0.1, -0.07), (0.1, 0.07)], 12, Il['legno_travi'], Mw)
        for s in range(8):
            Ms = Mw @ RZ(s * math.pi / 4)
            box(bm, (0.08, -0.02, -0.02), (0.5, 0.02, 0.02), Il['legno_travi'], Ms)
    box(bm, (-0.15, -0.8, 0.53), (0.35, 0.8, 0.6), Il['legno_travi'], Mc)
    for sy in (-0.5, 0.5):
        prism(bm, [(1.1, 0.62), (2.6, 0.05), (2.6, 0.13), (1.1, 0.7)], sy - 0.03, sy + 0.03, Il['legno_travi'], 'y', Mc)
    for q in range(4):
        sacco(bm, rr(-0.8, 0.2), rr(-0.35, 0.35), Il['juta'], Mc @ T(0, 0, 0.45), rr(0, 3))
    cassetta(bm, 0.56, 0.42, 0.18, Il['legno_grezzo'], Mc @ T(0.35, -0.3, 0.7))
    # i cavoli sono quelli del banco delle verdure (Merce_carretto, da vicino e da lontano); il vecchio riempimento a sfere si
    # calcola a vuoto: consuma gli stessi numeri e la sequenza casuale del borgo non cambia
    vuoto = bmesh.new(); riempi(vuoto, 0.56, 0.42, 'cavolo', 0, Matrix.Identity(4)); vuoto.free()
    p = Pezzi(Merce(random.Random(SEED + 990)))
    riempi_vero(p, T(0.63, -0.09, 0.72), 'cavolo', ('cavolo',), 0.095, 0.26, 0.19, 0.2, tondo=False, forte=0.7)
    p.oggetti("Merce_carretto", coll, Mc)
    # tavoli della locanda (casa sul lato nord piu' vicina al centro)
    nord = [f for f in facciate if (f[0] @ Vector((f[1] / 2, 0, 0))).y > PIAZZA_Y - 1]
    nord.sort(key=lambda f: abs((f[0] @ Vector((f[1] / 2, 0, 0))).x + 2.0))
    for (M, W, stile, bottega, n) in nord[:1]:
        for q in range(2):
            Mt = M @ T(W * (0.3 + 0.4 * q), -2.0, 0)
            box(bm, (-0.9, -0.4, 0.72), (0.9, 0.4, 0.78), Il['assi'], Mt)
            for (lx, ly) in ((-0.8, -0.3), (0.72, -0.3), (-0.8, 0.22), (0.72, 0.22)):
                box(bm, (lx, ly, 0), (lx + 0.08, ly + 0.08, 0.72), Il['legno_travi'], Mt)
            for by in (-0.75, 0.6):
                box(bm, (-0.9, by, 0.42), (0.9, by + 0.15, 0.46), Il['assi'], Mt)
                for lx in (-0.8, 0.72):
                    box(bm, (lx, by + 0.03, 0), (lx + 0.07, by + 0.12, 0.42), Il['legno_travi'], Mt)
            box(bm, (-0.2, -0.1, 0.78), (-0.1, 0.0, 0.92), Il['legno_grezzo'], Mt)
            cesta(bm, 0.3, 0.05, 'pane', Il, Mt @ T(0, 0, 0.78))
        break
    ob = oggetto("Oggetti_scena", bm, mats, coll)
    uv_finale(ob); smussa(ob, 0.008)
    return ob

def festoni(coll):
    # la prima corda parte lontana da Camera_Piazza: vista di punta sembrerebbe una riga verticale nel cielo
    linee = [((-14.0, -PIAZZA_Y + 1.0, 5.6), (-9.0, PIAZZA_Y - 1.0, 5.8)),
             ((1.0, -PIAZZA_Y + 1.0, 5.7), (4.0, PIAZZA_Y - 1.0, 5.5)),
             ((12.0, -PIAZZA_Y + 1.0, 5.5), (12.5, PIAZZA_Y - 1.0, 5.8))]
    colori = ['festone_rosso', 'festone_ocra', 'festone_blu', 'festone_crema']
    mats = ['ferro'] + colori
    bm = nuovo_bm(); corde = []
    for (a, b) in linee:
        a = Vector(a); b = Vector(b)
        for p, verso in ((a, 1), (b, -1)):
            box(bm, (p.x - 0.025, p.y - verso * 1.05, p.z - 0.025), (p.x + 0.025, p.y, p.z + 0.025), 0)
        n = 60; pts = []
        for i in range(n + 1):
            t = i / n; q = a.lerp(b, t); q.z -= 1.1 * 4 * t * (1 - t); pts.append(q)
        corde.append([tuple(p) for p in pts])
        L = (b - a).length; k = int(L / 0.45)
        for i in range(1, k):
            t = i / k; t2 = min(1.0, t + 0.3 / L)
            p0 = a.lerp(b, t); p0.z -= 1.1 * 4 * t * (1 - t)
            p1 = a.lerp(b, t2); p1.z -= 1.1 * 4 * t2 * (1 - t2)
            mid = (p0 + p1) / 2; mid.z -= 0.38
            vs = [bm.verts.new(p0), bm.verts.new(p1), bm.verts.new(mid)]
            f = bm.faces.new(vs); f.material_index = 1 + i % 4
    ob = oggetto("Festoni", bm, mats, coll)
    curva("Festoni_corde", corde, 0.01, 'juta', coll)
    return ob

# ----------------------------------------------------------------------
#  LUCE, CIELO, CAMERE, RENDER
# ----------------------------------------------------------------------
def cielo_e_sole(coll):
    import numpy as np
    sc = bpy.context.scene
    w = bpy.data.worlds.get('Cielo') or bpy.data.worlds.new('Cielo')
    sc.world = w
    try:
        w.use_nodes = True
    except Exception:
        pass
    nt = w.node_tree; nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputWorld'); bg = nt.nodes.new('ShaderNodeBackground')
    nt.links.new(bg.outputs[0], out.inputs[0])
    hdr = None
    if os.path.isdir(TEXTURE):
        for f in os.listdir(TEXTURE):
            if f.lower().endswith('.hdr'):
                hdr = os.path.join(TEXTURE, f)
    phi_sole = math.radians(SOLE_AZIMUT); theta = math.radians(35)
    if hdr:
        img = bpy.data.images.load(hdr, check_existing=True)
        wd, ht = img.size
        px = np.empty(wd * ht * 4, dtype=np.float32); img.pixels.foreach_get(px)
        lum = px[0::4] * 0.2126 + px[1::4] * 0.7152 + px[2::4] * 0.0722
        i = int(lum.argmax()); row, col = divmod(i, wd)
        u, v = (col + 0.5) / wd, (row + 0.5) / ht
        phi_tex = (0.5 - u) * 2 * math.pi; theta = (v - 0.5) * math.pi
        tc = nt.nodes.new('ShaderNodeTexCoord'); mp = nt.nodes.new('ShaderNodeMapping')
        mp.inputs['Rotation'].default_value = (0, 0, phi_tex - phi_sole)
        env = nt.nodes.new('ShaderNodeTexEnvironment'); env.image = img
        nt.links.new(tc.outputs['Generated'], mp.inputs['Vector']); nt.links.new(mp.outputs[0], env.inputs['Vector'])
        nt.links.new(env.outputs['Color'], bg.inputs['Color'])
        bg.inputs['Strength'].default_value = CIELO_FORZA
        print(f"HDRI: sole a {math.degrees(theta):.1f} gradi, picco {float(lum.max()):.0f}")
    else:
        bg.inputs['Color'].default_value = (0.45, 0.6, 0.85, 1); bg.inputs['Strength'].default_value = 1.0
    if FOSCHIA > 0:   # volume finito attorno alla citta' (un volume nel mondo spegnerebbe il cielo)
        m, mt_, bsdf, mout = nuovo_mat('foschia')
        mt_.nodes.remove(bsdf)
        vs = mt_.nodes.new('ShaderNodeVolumeScatter')
        vs.inputs['Density'].default_value = FOSCHIA
        vs.inputs['Color'].default_value = (0.85, 0.9, 1.0, 1)
        try:
            vs.inputs['Anisotropy'].default_value = 0.5
        except KeyError:
            pass
        mt_.links.new(vs.outputs[0], mout.inputs['Volume'])
        bmf = nuovo_bm(); box(bmf, (-250, -250, -1), (250, 250, 70), 0)
        oggetto("Foschia", bmf, ['foschia'], coll)
    ld = bpy.data.lights.new("Sole", 'SUN')
    ld.energy = SOLE_EXTRA; ld.angle = math.radians(0.8); ld.color = (1.0, 0.93, 0.84)
    sun = bpy.data.objects.new("Sole", ld); coll.objects.link(sun)
    sun.rotation_euler = (math.pi / 2 - theta, 0, phi_sole + math.pi / 2)

def camera(nome, pos, mira, lente, coll, fuoco=None, fstop=None, shift=0.0):
    cd = bpy.data.cameras.new(nome); cd.lens = lente; cd.clip_end = 500; cd.shift_y = shift
    ob = bpy.data.objects.new(nome, cd); coll.objects.link(ob)
    ob.location = pos
    d = Vector(mira) - Vector(pos)
    ob.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
    if fuoco:
        cd.dof.use_dof = True; cd.dof.focus_distance = fuoco; cd.dof.aperture_fstop = fstop or 2.8
    return ob

def impostazioni_render():
    sc = bpy.context.scene
    sc.render.engine = 'CYCLES'
    try:
        prefs = bpy.context.preferences.addons['cycles'].preferences
        prefs.get_devices()
        for t in ('OPTIX', 'CUDA', 'HIP', 'METAL', 'ONEAPI'):
            try:
                prefs.compute_device_type = t; break
            except TypeError:
                continue
        for d in prefs.devices:
            d.use = True
        sc.cycles.device = 'GPU'
        if not any(d.type != 'CPU' for d in prefs.devices):   # Cycles ripiega sul processore senza dirlo
            print("ATTENZIONE: nessuna GPU trovata, il render usera' il processore (molto piu' lento)")
    except Exception as ex:
        print("ATTENZIONE: GPU non disponibile, il render usera' il processore (molto piu' lento):", ex)
    sc.cycles.samples = CAMPIONI
    sc.cycles.use_adaptive_sampling = True; sc.cycles.adaptive_threshold = 0.02
    sc.cycles.use_denoising = True
    sc.cycles.max_bounces = 8
    sc.render.resolution_x, sc.render.resolution_y = RISOLUZIONE
    sc.render.resolution_percentage = 100
    sc.view_settings.view_transform = 'AgX'
    try:
        sc.view_settings.look = 'AgX - Medium High Contrast'
    except Exception:
        pass
    sc.view_settings.exposure = ESPOSIZIONE

# ----------------------------------------------------------------------
#  MAIN
# ----------------------------------------------------------------------
def main():
    STENDARDI.clear(); SCUDI.clear()
    t0 = time.time()
    FACCIATE.clear(); OSTACOLI.clear(); GRIGLIA.clear(); APERTURE.clear(); RIMESSE.clear()
    INFO_AP.clear(); DET_ID.clear(); PALAZZI.clear(); SCALE.clear(); LUOGHI.clear()
    CANTONALI.clear(); VICINO_CANTONALE.clear(); INGRESSI.clear(); INGRESSI_VICINI.clear(); ZONE_LIBERE.clear(); BOTTEGHE.clear(); _ALBERI.clear()
    svuota_scena()
    crea_materiali()
    PIANTE_BORGO.clear()
    c_piazza = collezione("Piazza"); c_ed = collezione("Edifici"); c_mer = collezione("Mercato")
    c_ogg = collezione("Oggetti"); c_luci = collezione("Luci_Camere")
    PX, PY = PIAZZA_X, PIAZZA_Y
    porte = calcola_porte()
    terreno(c_piazza, porte); campagna(c_piazza, porte); pagliai(c_piazza); fontana(c_piazza)
    # suolo gia' impegnato: piazza, strade, lotti per gli edifici con un ruolo
    for (nome, larg, punti, _) in STRADE:
        occupa_strada(punti, larg)
    for (x0, y0, x1, y1) in [(-PX, -PY, PX, PY)] + RISERVATI:
        occupa([(x0, y0), (x1, y0), (x1, y1), (x0, y1)])
    print("Piazza pronta", round(time.time() - t0, 1))
    # prima fila (affaccio sulla piazza): i varchi per le strade si aprono da soli
    palazzo(Matrix.Translation((-PX, -8.0, 0)) @ RZ(math.pi / 2), c_ed)
    for (nome, punti, par) in linee_prima_fila():
        fila(nome, punti, c_ed, **par)
    prima_fila = list(FACCIATE)
    print("Prima fila pronta", round(time.time() - t0, 1))
    torre(Matrix.Translation((-1.4, 49.0, 0)), c_ed)   # campanile accanto alla chiesa, sul sagrato
    c_zone = collezione("Zone")
    acc = Interno(c_zone, 60, "Accessori")   # tettoie, orti, giardini, alberi
    if CASE_STRADE:
        # case su entrambi i lati di ogni strada, con la facciata sulla strada; stile secondo la zona
        for (nome, larg, punti, par) in STRADE:
            for lato, P in (("_a", punti), ("_b", punti[::-1])):
                fila(nome + lato, scosta(P, larg / 2), c_ed, per_zona=True, fronte=larg * 0.28, accessori=acc, **par)
    print("Edifici pronti", round(time.time() - t0, 1), "-", len(FACCIATE), "case")
    edifici_zone(c_zone, acc)
    print("Chiesa, torre, palazzetto, giardini e orti pronti", round(time.time() - t0, 1))
    edifici_ruolo(collezione("Edifici_ruolo"))
    print("Edifici con un ruolo pronti", round(time.time() - t0, 1))
    inn = None
    if RIEMPI_ISOLATI:
        inn = isolati(collezione("Isolati"))
        print("Isolati pronti", round(time.time() - t0, 1))
    c_mura = collezione("Mura")
    mura(c_mura, porte)
    for g in porte:
        porta(g, c_mura)
    print("Mura e porte pronte", round(time.time() - t0, 1))
    banc = mercato(c_mer)
    oggetti_scena(c_ogg, prima_fila)
    if FESTONI:
        festoni(c_ogg)
    print("Mercato e oggetti pronti", round(time.time() - t0, 1))
    accorcia_orti(acc, inn)   # orti solo su suolo libero (anche quelli dell'interno: chiusi piu' avanti)
    acc.chiudi()
    print("Accessori delle zone pronti", round(time.time() - t0, 1))
    if inn is not None:
        if PERCORSI:
            os.makedirs(CARTELLA_PERCORSI, exist_ok=True)
            P, _ = percorsi(inn, PERCORSI_CORREGGI, CARTELLA_PERCORSI)
            riassunto_percorsi(P, inn)
        porte_vicoli(inn)
        inn.chiudi()
        print("Interno degli isolati chiuso", round(time.time() - t0, 1))
    tolte_ap = set()
    if CONTROLLA_APERTURE:
        sb = []; memoria = {}   # memoria: fra un giro e l'altro si rileggono solo le case corrette
        for _ in range(3):   # togliere un'apertura puo' cambiare di poco il muro accanto: si ricontrolla
            nuove = controlla_aperture(memoria=memoria)
            sb += nuove
            if not nuove:
                break
        conta = {}
        for s_ in sb:
            tipo, motivo, nome = s_[:3]
            chi = 'case interne' if nome.startswith('Interno') else 'case sulle vie'
            conta[(tipo, motivo, chi)] = conta.get((tipo, motivo, chi), 0) + 1
        print("Aperture tolte:", len(sb), "su", len(APERTURE), dict(sorted(conta.items())), round(time.time() - t0, 1))
        print(f"Porte d'ingresso vicine a un cantonale nel controllo finale (segnalate, non tolte): {len(INGRESSI_VICINI)}"
              f" su {len(INGRESSI)}")
        for kap, (nome, c, dv) in sorted(INGRESSI_VICINI.items()):
            print(f"    ingresso {nome} ({c.x:.2f}; {c.y:.2f}; {c.z:.2f}) a {dv:.2f} m dal cantonale")
        cieche, aggiunte = riapri_facciate({s_[6] for s_ in sb})
        per_luogo = {}
        for (_, luogo, _, _, np_) in cieche:
            per_luogo.setdefault(luogo, [0, 0]); per_luogo[luogo][0] += 1; per_luogo[luogo][1] += np_ > 0
        print("Facciate rimaste senza aperture (quante, riaperte):", per_luogo, "- finestre aggiunte:", aggiunte,
              round(time.time() - t0, 1))
        for (nome, luogo, c, n, np_) in cieche:
            if luogo != 'altro':
                print("   ", luogo, nome, "centro", tuple(round(v, 1) for v in c), "verso", tuple(round(v, 2) for v in n),
                      "finestre rimesse:", np_)
        tolte = {s_[6] for s_ in sb}; tolte_ap = tolte
        esito_breve = lambda e: ('tolta' if e.startswith('tolta') else 'cantonali tolti' if 'cantonali tolti' in e else
                                 'ristretta' if 'larga' in e else e.split(' ')[0])
        vive = [v for v in VICINO_CANTONALE if v[5] is None or v[5] not in tolte]   # le tolte dal controllo non ci sono piu'
        print(f"Aperture a meno di {CANTONALE_LARG + CANTONALE_MARGINE:.2f} m da un cantonale "
              f"({'regola attiva: spostate o tolte' if CANTONALI_REGOLA else 'solo conteggio: lasciate'}): {len(vive)}",
              {k_: sum(1 for v in vive if (v[0], v[1], esito_breve(v[4])) == k_)
               for k_ in sorted({(v[0], v[1], esito_breve(v[4])) for v in vive})})
        for (orig, tipo, nome, c, esito, kap) in vive:
            print(f"    {orig} {tipo} {nome} ({c.x:.2f}; {c.y:.2f}; {c.z:.2f}) {esito}")
    print("Balconi con porta-finestra:", len(BALCONI))
    for (c, n) in BALCONI:
        print("    balcone", tuple(round(v, 1) for v in c), "verso", tuple(round(v, 2) for v in n))
    suolo_dei_luoghi(c_piazza, acc, inn)   # carta dei luoghi: lastricato, terra battuta, fondi degli orti, cordoli
    print("Suolo dei luoghi pronto", round(time.time() - t0, 1))
    alberi_campagna(collezione("Campagna"))   # generatore proprio: la sequenza del borgo non cambia
    print("Alberi della campagna pronti", round(time.time() - t0, 1))
    liberi_davanti(tolte_ap)   # dopo tutto: sposta o toglie geometria gia' fatta, nessun numero casuale
    print("Spazio davanti a porte e botteghe controllato", round(time.time() - t0, 1))
    tende_vie(c_ogg)
    botteghe_via_maestra(c_ogg)   # per ultime: niente si sposta piu', numeri casuali propri
    print("Botteghe pronte", round(time.time() - t0, 1))
    casali(c_piazza)   # registri e numeri casuali rimessi com'erano: il borgo non cambia
    print("Casali pronti", round(time.time() - t0, 1))
    bpy.context.view_layer.update(); _DG_PIANTE[0] = bpy.context.evaluated_depsgraph_get()
    piante_borgo(collezione("Campagna"))   # con le case finite; nessun numero casuale
    stendardi_borgo(c_ogg, _DG_PIANTE[0]); scudi_borgo(c_ogg)
    print("Alberi dentro le mura pronti", round(time.time() - t0, 1))
    if SOVRAPPOSIZIONI:
        print("Sovrapposizioni a terra (superfici di terreno con un'altra sopra):")
        prima, nt = sovrapposizioni_terreno(taglia=True)
        riassunto_sovrapposizioni(prima, f"PRIMA del taglio ({nt} facce tagliate)")
        dopo, _ = sovrapposizioni_terreno(taglia=False)
        riassunto_sovrapposizioni(dopo, "DOPO il taglio")
        print("Sovrapposizioni a terra controllate", round(time.time() - t0, 1))
    base_muri(c_piazza)   # dopo il controllo del suolo: numeri casuali propri
    print("Base dei muri pronta", round(time.time() - t0, 1))
    cielo_e_sole(c_luci)
    impostazioni_render()
    # camere definitive: piazza, una per zona, la campagna con la porta e l'aerea con la pianta intera
    cam = camera("Camera_Piazza", (-9.5, -11.8, 1.65), (-1.0, 19.4, 7.0), 20, c_luci, shift=0.05)
    pe = next(g for g in porte if g['nome'] == 'Porta_Est'); G = pe['punto']; p = G - pe['dir'] * 36.0
    camera("Camera_Via_Maestra", (p.x, p.y, 1.7), (G.x, G.y, 6.0), 28, c_luci)       # verso la Porta Est
    camera("Camera_Chiesa", (-13.0, 30.2, 1.7), (-8.0, 47.0, 8.8), 20, c_luci, shift=0.08)
    camera("Camera_Artigiani", (12.2, -39.5, 1.75), (9.6, -84.0, 5.5), 24, c_luci)   # forno e Porta Sud
    camera("Camera_Nobili", (-40.0, 16.0, 1.7), (-45.25, -3.0, 3.7), 14, c_luci, shift=0.33)  # Torre dei Nobili intera
    camera("Camera_Campagna", (140.0, 2.0, 3.5), (110.0, 14.5, 7.0), 28, c_luci)    # Porta Est da fuori
    camera("Camera_Aerea", (11.0, -190.0, 250.0), (11.0, -12.0, 0.0), 35, c_luci)    # tutto il borgo
    p, r = banc[N_BANCARELLE // 2]
    cpos = p - r * 2.7 + Vector((0, 0, 1.75))
    camera("Camera_Mercato", tuple(cpos), tuple(p + r * 0.5 + Vector((0, 0, 0.85))), 35, c_luci,
           fuoco=(cpos - p).length - 0.3, fstop=4.0)
    bpy.context.scene.camera = cam
    print("Scena completata in", round(time.time() - t0, 1), "secondi")
    if SALVA:
        os.makedirs(CARTELLA, exist_ok=True)
        bpy.ops.wm.save_as_mainfile(filepath=os.path.join(CARTELLA, "quartiere_mercato.blend"))
    if RENDER:
        rendi_camere()

def rendi_camere():
    """Render a piena qualita' di tutte le CAMERE_FINALI nella cartella CARTELLA_RENDER (PNG)."""
    sc = bpy.context.scene
    os.makedirs(CARTELLA_RENDER, exist_ok=True)
    sc.render.image_settings.file_format = 'PNG'
    for nome in CAMERE_FINALI:
        t = time.time()
        sc.camera = bpy.data.objects[nome]
        sc.render.filepath = os.path.join(CARTELLA_RENDER, nome.replace("Camera_", "").lower() + ".png")
        bpy.ops.render.render(write_still=True)
        print("Render", nome, round(time.time() - t, 1), "s ->", sc.render.filepath)

if __name__ == "__main__":
    main()
