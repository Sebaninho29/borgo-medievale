# A cosa serve: prepara i suoni del sito dagli originali (suoni\originali\, esclusi da git) e le prove d'ascolto.
# Gli originali sono SOLO letti. Scrive:
#   web\public\suoni\*.m4a                         file del sito (AAC mono 64 kbps)
#   web\public\suoni\suoni.json                   durata esatta di ogni file in campioni (per i loop senza buchi:
#                                                  il browser puo' lasciare il ritardo iniziale dell'AAC, suoni.js)
#   suoni\originali\da_ascoltare\prova_loop\*.wav  prove: ogni loop ripetuto 3 volte (decodificato dal .m4a)
# Decisioni e tagli: suoni\originali\CONTROLLO_SUONI.md ("Decisioni dopo l'ascolto").
# Uso (dalla cartella del progetto):  python -I strumenti\prepara_suoni.py
#   solo alcuni suoni:                 python -I strumenti\prepara_suoni.py fuoco_forno campana
#   (nomi: quelli dei file senza .m4a; per i passi passi_pietra, passi_legno, ...)
#   solo l'elenco suoni.json:          python -I strumenti\prepara_suoni.py elenco
# Serve ffmpeg 9.1 in D:\ffmpeg\ffmpeg-9.1-essentials_build\bin (non e' nel PATH).
import os, re, subprocess, array, sys, json

# ---------------------------------------------------------------- parametri
FF = r"D:\ffmpeg\ffmpeg-9.1-essentials_build\bin"
RADICE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ORIG = os.path.join(RADICE, "suoni", "originali")
SITO = os.path.join(RADICE, "web", "public", "suoni")
PROVA = os.path.join(ORIG, "da_ascoltare", "prova_loop")
BITRATE = "64k"         # AAC mono
PICCO = -1.5            # dBFS: picco di ogni file (margine per l'AAC)
PASSA_ALTO = 20         # Hz: toglie lo spostamento DC e i subsonici
SENZA_METADATI = True   # non copiare titolo/autore/commenti degli originali (i crediti sono in suoni\CREDITI.md)

FS = "freesound/"
BS = "bigsoundbank/"
FONTANA = BS + "fontana__bsb_0913.wav"
FORNO = BS + "fuoco_forno__bsb_0030.wav"
LEGNO = BS + "passi_legno__bsb_1515.wav"
TERRA = BS + "passi_terra__bsb_1117.wav"
POZZO = FS + "535849__shamanthnag__water-dripping-in-well-lr.wav"
RIVOLO = FS + "349076__yoyodaman234__trickling-water-5.wav"
FOSSATO = FS + "528067__laughatlantic__water-lapping-on-lake-pukakisouth-islandnew-zealand.mp3"
CANNETI = FS + "844604__funkelfang__wind-in-the-reed.wav"
VENTO = FS + "620099__szelestamas__field-ambience-01.wav"
ALLODOLA = FS + "387426__kinoton__single-skylark.wav"
PASSERI = FS + "706495__sef7__house-sparrows-chirping-large-flock.wav"
CAMPANA = FS + "554655__hmtsccsound__bec-low-bell-solo.wav"
CIGOLIO = FS + "533081__myssyf__wind-pot-chain.wav"
TELI = FS + "386796__richiemcmullen__flag_flap_3.wav"
FORGIA = FS + "650574__soundofsong__fire-crackling-loop.wav"
PIETRA = FS + "521590__fission9__hiking-boot-footsteps-on-stone.wav"
ERBA = FS + "488074__bendrain__footsteps_grass_single_03.wav"
ACQUA = FS + "342932__ryansitz__wading-in-shallow-water.wav"

# Loop: (nome, originale, tratti da unire [(inizio, fine)], dissolvenza tra i tratti, dissolvenza della giunzione)
# La giunzione del loop: R = Q[X:] incrociato con Q[:X] (gli ultimi X secondi sfumano nei primi X): nessun salto.
LOOP = [
    ("fontana", FONTANA, [(2.0, 60.0)], 0, 2.0),
    # pozzo_gocce (POZZO 10-31 s, X 1,5 s): tolto dal sito dopo il primo ascolto (10/12/2026)
    ("abbeveratoio", RIVOLO, [(2.0, 28.0)], 0, 2.0),
    # fossato: evitato il tratto 11,3-12,2 s (picco a 11,74 s); il resto in ordine 12,2-fine poi inizio-11,3
    ("fossato", FOSSATO, [(12.2, 22.6), (0.0, 11.3)], 0.8, 0.8),
    # canneti: 0-32,5 s, prima del colpo a 33,04 s
    ("canneti", CANNETI, [(0.0, 32.5)], 0, 2.0),
    # vento: solo il tratto senza colpi sul microfono; il vento delle mura e' lo stesso file, filtrato nel codice
    ("vento_campagna", VENTO, [(31.0, 75.0)], 0, 2.0),
    # allodola: fino a 73,9 s (rumore a 74,1 s), capi diversi di ~5 dB -> dissolvenza lunga
    ("uccelli_campagna", ALLODOLA, [(0.7, 73.9)], 0, 3.0),
    ("uccelli_piazza", PASSERI, [(115.0, 145.0)], 0, 2.0),
    ("teli", TELI, [(0.0, 6.57)], 0, 0.5),
    # forno: dopo il colpo iniziale (0,6-1,4 s); SENZA riduzione del rumore (afftdn provato e scartato all'ascolto)
    ("fuoco_forno", FORNO, [(2.0, 62.0)], 0, 2.0),
]
# Gia' preparato come loop dall'autore (primo e ultimo campione a zero): solo convertito
LOOP_PRONTI = [("fuoco_forgia", FORGIA)]

# Passi: (superficie, originale, [(inizio, fine)]); guadagno comune per superficie (le differenze naturali restano)
PASSI = [
    ("pietra", PIETRA, [(0.0, 0.255), (0.692, 0.909), (1.255, 1.457), (1.805, 2.116), (2.395, 2.677),
                        (3.013, 3.289)]),
    ("legno", LEGNO, [(2.02, 2.89), (2.95, 3.82), (8.63, 9.50), (14.15, 15.02), (22.40, 23.27),
                      (33.27, 34.14)]),           # escluso il passo clippato a 19,11 s
    ("terra", TERRA, [(2.18, 3.05), (10.87, 11.74), (16.62, 17.49), (23.66, 24.53), (33.03, 33.90),
                      (34.13, 35.00)]),
    ("erba", ERBA, [(0.0, 0.92)]),               # gli altri passi di BenDrain arriveranno dopo
    # acqua: esclusi 0,26 s, 9,15 s (non ascoltato, +9 dB) e 18,88 s; tenuto 4,44 s
    ("acqua", ACQUA, [(4.42, 5.78), (12.40, 13.00), (13.45, 14.10), (15.51, 16.15), (21.47, 22.28),
                      (24.25, 25.09)]),
]


# ---------------------------------------------------------------- strumenti
def ffbin(n):
    return os.path.join(FF, n + ".exe")


def canali(src):
    r = subprocess.run([ffbin("ffprobe"), "-v", "error", "-select_streams", "a:0", "-show_entries",
                        "stream=channels", "-of", "csv=p=0", src], capture_output=True, text=True)
    return int(r.stdout.strip())


def durata(src):
    r = subprocess.run([ffbin("ffprobe"), "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                        src], capture_output=True, text=True)
    return float(r.stdout.strip())


def mono(src):
    # media dei canali (niente normalizzazioni automatiche di ffmpeg)
    n = canali(src)
    return "" if n == 1 else "pan=mono|c0=" + "+".join("%g*c%d" % (1 / n, i) for i in range(n)) + ","


def catena_loop(src, tratti, xt, xl, extra=""):
    """filter_complex che produce [out]: tratti uniti con dissolvenza xt, poi giunzione del loop con dissolvenza xl."""
    pre = mono(src) + "highpass=f=%d" % PASSA_ALTO
    n = len(tratti)
    g = ["[0:a]%sasplit=%d%s" % (pre + ",", n, "".join("[s%d]" % i for i in range(n)))] if n > 1 else \
        ["[0:a]%s,anull[s0]" % pre]
    for i, (a, b) in enumerate(tratti):
        g.append("[s%d]atrim=start=%g:end=%g,asetpts=PTS-STARTPTS[t%d]" % (i, a, b, i))
    cur = "t0"
    for i in range(1, n):
        g.append("[%s][t%d]acrossfade=d=%g:c1=qsin:c2=qsin[u%d]" % (cur, i, xt, i))
        cur = "u%d" % i
    g.append("[%s]%sasplit=2[qa][qb]" % (cur, extra + "," if extra else ""))
    g.append("[qa]atrim=start=%g,asetpts=PTS-STARTPTS[ra]" % xl)
    g.append("[qb]atrim=end=%g,asetpts=PTS-STARTPTS[rb]" % xl)
    g.append("[ra][rb]acrossfade=d=%g:c1=qsin:c2=qsin[out]" % xl)
    return ";".join(g)


def catena_semplice(src, a=None, b=None, extra=""):
    f = "[0:a]" + mono(src) + "highpass=f=%d" % PASSA_ALTO
    if a is not None:
        f += ",atrim=start=%g:end=%g,asetpts=PTS-STARTPTS" % (a, b)
    if extra:
        f += "," + extra
    return f + "[out]"


def picco(src, fc):
    # ogni catena finisce con "[out]": la misura si aggiunge in coda.
    # astats e non volumedetect: volumedetect lavora a 16 bit e non vede i picchi sopra 0 dB (file in virgola mobile)
    r = subprocess.run([ffbin("ffmpeg"), "-hide_banner", "-nostats", "-i", src, "-filter_complex",
                        fc[:-5] + ",astats=measure_perchannel=none[out]", "-map", "[out]", "-f", "null", "-"],
                       capture_output=True, text=True)
    m = re.findall(r"Peak level dB: ([-\d.]+)", r.stderr)
    if not m:
        sys.exit("ERRORE misurando " + src + "\n" + r.stderr[-2000:])
    return float(m[-1])


def codifica(src, fc, guadagno, dest, ar=None):
    fc = fc[:-5] + ",volume=%.2fdB[out]" % guadagno
    cmd = [ffbin("ffmpeg"), "-v", "error", "-nostdin", "-y", "-i", src, "-filter_complex", fc, "-map", "[out]"]
    if ar:
        cmd += ["-ar", str(ar)]
    if SENZA_METADATI:
        # anche i capitoli: il vento (620099) ha due segnaposti che lasciavano un riferimento rotto nel .m4a
        cmd += ["-map_metadata", "-1", "-map_chapters", "-1"]
    cmd += ["-c:a", "aac", "-b:a", BITRATE, "-movflags", "+faststart", dest]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        sys.exit("ERRORE codificando " + dest + "\n" + r.stderr[-2000:])


def wav16(src, dest, af=None, ripeti=1):
    """Decodifica (anche un .m4a del sito) in WAV 16 bit, ripetuto `ripeti` volte di seguito."""
    if ripeti > 1:
        # il filtro va DOPO l'unione delle copie (come nel sito, dove filtra il suono che gira di continuo)
        fc = "[0:a]asplit=%d%s;%sconcat=n=%d:v=0:a=1%s[out]" % (
            ripeti, "".join("[r%d]" % i for i in range(ripeti)),
            "".join("[r%d]" % i for i in range(ripeti)), ripeti, "," + af if af else "")
    else:
        fc = "[0:a]%s[out]" % (af if af else "anull")
    r = subprocess.run([ffbin("ffmpeg"), "-v", "error", "-nostdin", "-y", "-i", src, "-filter_complex", fc,
                        "-map", "[out]", "-c:a", "pcm_s16le", dest], capture_output=True, text=True)
    if r.returncode:
        sys.exit("ERRORE " + dest + "\n" + r.stderr[-2000:])


def attacco(src, soglia_db=-30.0):
    """Secondo in cui il suono supera la soglia (per togliere il vuoto prima del colpo della campana)."""
    sr = 48000
    r = subprocess.run([ffbin("ffmpeg"), "-v", "error", "-t", "3", "-i", src, "-ac", "1", "-ar", str(sr),
                        "-f", "f32le", "-"], capture_output=True)
    a = array.array("f"); a.frombytes(r.stdout)
    s = 10 ** (soglia_db / 20)
    i = next(i for i, x in enumerate(a) if abs(x) > s)
    return i / sr


# ---------------------------------------------------------------- lavorazione
SOLO = set(sys.argv[1:])   # vuoto = tutti


def vuoi(nome):
    return not SOLO or nome in SOLO


def main():
    if SOLO == {"elenco"}:   # solo suoni.json, senza rifare i suoni
        scrivi_elenco()
        return
    os.makedirs(SITO, exist_ok=True)
    os.makedirs(PROVA, exist_ok=True)
    fatti = []

    # 1) loop
    for nome, rel, tratti, xt, xl in LOOP:
        if not vuoi(nome):
            continue
        src = os.path.join(ORIG, rel)
        fc = catena_loop(src, tratti, xt, xl)
        g = PICCO - picco(src, fc)
        dest = os.path.join(SITO, nome + ".m4a")
        codifica(src, fc, g, dest, ar=48000 if "349076" in rel else None)
        wav16(dest, os.path.join(PROVA, "loop_%s_x3.wav" % nome), ripeti=3)
        fatti.append((nome, g))
    for nome, rel in LOOP_PRONTI:
        if not vuoi(nome):
            continue
        src = os.path.join(ORIG, rel)
        fc = catena_semplice(src)
        g = PICCO - picco(src, fc)
        dest = os.path.join(SITO, nome + ".m4a")
        codifica(src, fc, g, dest)
        wav16(dest, os.path.join(PROVA, "loop_%s_x3.wav" % nome), ripeti=3)
        fatti.append((nome, g))

    # vento delle mura: stesso file del vento della campagna, piu' cupo (nel sito il filtro sara' nel codice)
    if vuoi("vento_campagna"):
        wav16(os.path.join(SITO, "vento_campagna.m4a"), os.path.join(PROVA, "loop_vento_mura_cupo_x3.wav"),
              af="lowpass=f=450,lowpass=f=450,volume=6dB", ripeti=3)

    # 2) passi: un file per passo, guadagno comune per superficie
    for sup, rel, tratti in PASSI:
        if not vuoi("passi_" + sup):
            continue
        src = os.path.join(ORIG, rel)
        catene = []
        for a, b in tratti:
            d = b - a
            # dissolvenza d'entrata 3 ms (non sul primo campione del file), d'uscita 60 ms
            fi = "afade=t=in:d=0.003," if a > 0 else ""
            catene.append(catena_semplice(src, a, b, fi + "afade=t=out:st=%g:d=0.06" % (d - 0.06)))
        g = PICCO - max(picco(src, fc) for fc in catene)
        for i, fc in enumerate(catene, 1):
            codifica(src, fc, g, os.path.join(SITO, "passi_%s_%d.m4a" % (sup, i)))
        # prova: i passi della superficie in fila, uno ogni 0,55 s (0,9 s per l'acqua)
        passo = 0.9 if sup == "acqua" else 0.55
        lista = [os.path.join(SITO, "passi_%s_%d.m4a" % (sup, i)) for i in range(1, len(catene) + 1)] * 2
        ing = sum((["-i", p] for p in lista), [])
        fc = ";".join("[%d:a]adelay=%d:all=1[d%d]" % (i, int(i * passo * 1000), i) for i in range(len(lista)))
        fc += ";" + "".join("[d%d]" % i for i in range(len(lista))) + \
              "amix=inputs=%d:normalize=0:duration=longest[out]" % len(lista)
        subprocess.run([ffbin("ffmpeg"), "-v", "error", "-nostdin", "-y"] + ing + ["-filter_complex", fc, "-map",
                        "[out]", "-c:a", "pcm_s16le", os.path.join(PROVA, "passi_%s_in_fila.wav" % sup)],
                       check=True)
        fatti.append(("passi_" + sup, g))

    # 3) campana del campanile: dal colpo, coda fino a ~29 s con dissolvenza finale
    src = os.path.join(ORIG, CAMPANA)
    t0 = max(0.0, attacco(src) - 0.01)
    if vuoi("campana"):
        fc = catena_semplice(src, t0, t0 + 29.0, "afade=t=in:d=0.003,afade=t=out:st=23:d=6")
        g = PICCO - picco(src, fc)
        codifica(src, fc, g, os.path.join(SITO, "campana.m4a"))
        fatti.append(("campana", g))
    # campanella del palazzo: la stessa campana, un'ottava sopra (piu' piccola) e coda corta (5 s)
    if vuoi("campanella"):
        fc = catena_semplice(src, t0, t0 + 10.0, "asetrate=88200,aresample=44100,afade=t=in:d=0.003,"
                                                 "afade=t=out:st=1.5:d=3.5")
        g = PICCO - picco(src, fc)
        codifica(src, fc, g, os.path.join(SITO, "campanella.m4a"))
        wav16(os.path.join(SITO, "campanella.m4a"), os.path.join(PROVA, "campanella_palazzo.wav"))
        fatti.append(("campanella", g))

    # 4) cigolio dell'insegna: com'e', con 30 ms di dissolvenza finale (il file finisce troncato: niente scatto)
    if vuoi("insegna_cigolii"):
        src = os.path.join(ORIG, CIGOLIO)
        d = durata(src)
        fc = catena_semplice(src, extra="afade=t=out:st=%g:d=0.03" % (d - 0.03))
        g = PICCO - picco(src, fc)
        codifica(src, fc, g, os.path.join(SITO, "insegna_cigolii.m4a"))
        fatti.append(("insegna_cigolii", g))

    # Fuoco del forno: provata la riduzione del rumore (afftdn nr 10 e 20, nf -62, tn 1) sul tratto 1-33 s alzato
    # di 20 dB: abbassava il fondo di soli 2-3 dB; all'ascolto (10/12/2026) scelta la versione senza riduzione.
    # Ora e' un loop normale (vedi LOOP).

    if SOLO - {n for n, _ in fatti}:
        sys.exit("Nomi sconosciuti: " + ", ".join(sorted(SOLO - {n for n, _ in fatti})))
    for n, g in fatti:
        print("%-18s guadagno %+.1f dB" % (n, g))
    scrivi_elenco()


def loudness_momentanea(f):
    """Loudness momentanea massima (LUFS) di un suono breve: ebur128 la scrive ogni 100 ms (registro 'verbose')."""
    r = subprocess.run([ffbin("ffmpeg"), "-hide_banner", "-nostats", "-v", "verbose", "-i", f, "-af",
                        "apad=whole_dur=1.5,ebur128=framelog=verbose", "-f", "null", "-"],
                       capture_output=True, text=True, errors="replace")
    m = [float(x) for x in re.findall(r"\bM:\s*(-?[\d.]+)", r.stderr)]
    if not m:
        sys.exit("ERRORE loudness di " + f + "\n" + r.stderr[-1500:])
    return round(max(m), 1)


def scrivi_elenco():
    """suoni.json: per ogni file del sito i campioni e la frequenza della decodifica di ffmpeg (che toglie il ritardo
    iniziale dell'AAC: e' la durata voluta), e se e' un loop; per i passi anche "lufs", la loudness momentanea
    massima (EBU R128, finestra di 400 ms, file allungato con silenzio a 1,5 s): suoni.js pareggia i passi su questa,
    cioe' sul volume percepito e non sul picco. Rifatto ogni volta da tutti i file della cartella."""
    loop = {n for n, *_ in LOOP} | {n for n, _ in LOOP_PRONTI}
    elenco = {}
    for f in sorted(os.listdir(SITO)):
        if not f.endswith(".m4a"):
            continue
        dest = os.path.join(SITO, f)
        r = subprocess.run([ffbin("ffmpeg"), "-hide_banner", "-nostats", "-i", dest, "-af",
                            "astats=measure_perchannel=none:measure_overall=Number_of_samples", "-f", "null", "-"],
                           capture_output=True, text=True)
        n = re.findall(r"Number of samples: (\d+)", r.stderr)
        hz = re.search(r"Audio: aac.*?, (\d+) Hz", r.stderr)
        if not n or not hz:
            sys.exit("ERRORE leggendo " + f + "\n" + r.stderr[-1500:])
        nome = f[:-4]
        elenco[nome] = {"campioni": int(n[-1]), "hz": int(hz.group(1)), "loop": nome in loop}
        if nome.startswith("passi_"):
            elenco[nome]["lufs"] = loudness_momentanea(dest)
    with open(os.path.join(SITO, "suoni.json"), "w", encoding="utf-8") as fo:
        json.dump({"nota": "Generato da strumenti/prepara_suoni.py: non modificare a mano.", "file": elenco}, fo,
                  ensure_ascii=False, separators=(",", ":"))
    print("suoni.json: %d file" % len(elenco))


main()
