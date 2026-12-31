# Persone del borgo: crediti e licenze

Stato: PROVA (dicembre 2026). Le persone non sono ancora nel sito.

## Capi fatti per il borgo (`capi/`, licenza CC0)

Creati per script (`strumenti/persone/sartoria_capi.py`) con la logica di MakeClothes di MPFB2, a partire dal
corpo base di MakeHuman (CC0) e dalle sue geometrie ausiliarie (helper-tights, helper-skirt, CC0).
Le texture di stoffa sono generate dallo stesso script. Ogni capo: `.mhclo` (abbinamento al corpo), `.obj`
(geometria), `.mhmat` (materiale), `.png` (stoffa). Si caricano in MPFB su qualunque persona e si adattano al corpo.

| Capo | Base | Note |
|---|---|---|
| borgo_cuffia_lino | testa del corpo base | lino grezzo grigio-beige, con sottogola; nasconde testa e orecchie sotto la cuffia |
| borgo_veste_lana | helper-tights (corpetto, maniche) + helper-skirt (gonna svasata) | un solo capo; nasconde il corpo coperto |
| borgo_grembiule | helper-skirt (davanti) | stessa forma della gonna della veste, un po' piu' fuori, con cintura |
| borgo_treccia | modellata da zero (tre ciocche) | legata al corpo come un capo, sulla spalla sinistra (la popolana ora ha i capelli raccolti sotto la cuffia) |

## Strati fatti per il borgo (`strumenti/persone/mpfb_strati.py`, licenza CC0)

Geometria e texture (colore e rilievo) generate dallo script, direttamente sulla persona (non sono capi MPFB).

| Persona | Strato | Note |
|---|---|---|
| popolano | cintura_cuoio | cintura di cuoio con fibbia di ferro e puntale, borsa con patta e bottone di legno, coltello nel fodero (manico di legno, pomo di ferro) |
| popolano | gambali | fasce di lana avvolte a spirale dallo stivale al ginocchio, lacci di cuoio incrociati e annodati (braghe e stivali nascosti sotto) |
| popolana | borgo_fazzoletto | fazzoletto triangolare di lino: punta dietro, incrociato sul petto, punte sotto la cintura (costruito sul corpo, poi simulato come stoffa) |
| popolana | borgo_cuffia (modificata) | scende sulla nuca e avvolge i capelli raccolti a crocchia, con l'arricciatura dietro |
| popolana | cintura_stoffa | cintura di lana color robbia spento (trama in diagonale, usura) annodata con due code, borsellino di cuoio con cordino |
| popolana | risvolti | risvolti delle maniche foderati di lino |

## Materiale usato ma non nel repository (si riscarica)

| Cosa | Autore e licenza | Dove |
|---|---|---|
| MPFB 2.0.18 (estensione di Blender) | Joel Palmius e contributori, GPL-3.0 (solo lo strumento) | extensions.blender.org, zip sha256 c075b3e9... |
| makehuman_system_assets_cc0 (corpo, pelli, occhi, sopracciglia, ciglia, capelli, corpi semplificati, cursori ed espressioni del viso) | MakeHuman, CC0 | static.makehumancommunity.org (scaricato da files2.makehumancommunity.org) |
| suits02 (tunica, braghe, stivali "viking") | Rehman Polanski, CC0 | come sopra, pacchetto suits02_cc0 |
| bodyparts05 (barba "viking") | Rehman Polanski, CC0 | pacchetto bodyparts05_cc0 |
| shoes01 (scarpe di stoffa toigo_mj_cloth_shoes) | MRT, CC0 | pacchetto shoes01_cc0 |
| Universal Animation Library [Standard] (clip Idle_Loop) | Quaternius, CC0 | quaternius.itch.io/universal-animation-library |

## Persone Microsoft Rocketbox (`web/public/persone/rocketbox/`)

| Persona | Modello di partenza | Animazione (`Assets/Animations`) |
|---|---|---|
| u1, uomo con la barba | Male_Adult_15 | `m_idle_neutral_05` (primi 25 s) |
| d1, donna con il velo (tolta dal sito il 30/12/2026, archiviata) | Female_Adult_06 | `f_idle_neutral_05` (dita di partenza da `f_idle_neutral_01`) |
| u3, uomo anziano | testa Male_Adult_05 sul corpo di u1 (Male_Adult_15) | `m_idle_neutral_04` |
| d4, donna giovane | testa e corpetto Female_Adult_17 sul corpo di d1 (Female_Adult_06) | `f_idle_neutral_04` |
| u4, garzone | testa Male_Adult_06 sul corpo di u1 (Male_Adult_15) | `m_idle_neutral_01` |
| u4, garzone che cammina (`u4_cammina.glb`, dal 30/12/2026) | come u4 | attesa `m_idle_neutral_01`; passo `m_walk_neutral_02`; partenza `m_walk_start`; arresto `m_walk_stop` (anche specchiato); svolte `m_turn_left_120_to_walk` (a destra: la stessa, specchiata) |
| u3, anziano che cammina (`u3_cammina.glb`, dal 31/12/2026) | come u3 | attesa approvata di u3; passo `m_walk_slow_01`; partenza `m_walk_start`; arresto `m_walk_stop` (anche specchiato); svolte `m_turn_left_120_to_walk` (a destra: specchiata), rallentate e accorciate |
| u5, mercante | testa Business_Male_07 sul corpo di u1 (Male_Adult_15) | `m_idle_neutral_04` |
| d5, ortolana | testa Female_Adult_02 e corpetto Female_Adult_17 sul corpo di d1 (Female_Adult_06) | `f_idle_neutral_02` |
| d6, ragazza | testa Female_Adult_15 e corpetto Female_Adult_17 sul corpo di d1 (Female_Adult_06) | `f_gestic_listen_sad_01` (dita di partenza da `f_idle_neutral_01`) |
| g1, guardia della Porta Est (dal 31/12/2026) | testa Business_Male_04 sul corpo di u4 (Male_Adult_15) | `m_idle_neutral_01`, rallentata; la mano che tiene la lancia parte da `f_umbrella_idle_01` |
| g2, guardia della Porta Sud (dal 31/12/2026) | testa Gardener_Male_01 sul corpo e sull'armatura di g1 | la stessa di g1, con tempi propri |

- Autori e licenza: **Microsoft Rocketbox Avatar Library**, github.com/microsoft/Microsoft-Rocketbox (commit 0943055),
  "Copyright (c) 2020 Microsoft", licenza MIT; testo in `LICENSE_Rocketbox_Microsoft.md` e, accanto ai modelli, in
  `web/public/persone/rocketbox/LICENSE.md` (avviso e testo vanno conservati insieme ai file).
- Dal 30/12/2026 busto, maniche e collo di `d1` vengono da Female_Adult_17. Stessa fonte e stessa licenza MIT per tutti.
- Conversione di partenza in GLB: ch-bas/rocketbox-threejs v0.3.0 (commit fe29e33), licenza MIT.
- Modifiche del Borgo: vestiti adattati al Trecento (veste allungata, velo senza frange, tunica senza abbottonatura e
  colletto, calze aderenti), tinte e trame rifatte, trucco tolto, cintura, borsetta, scarpe e berretto nuovi (generati
  dallo script), piedi fermi, mani a riposo dalla mano modello, dita piu' calme. Battito e sguardo calcolati nel sito.
- Animazioni della camminata: stessa libreria, stesso commit e stessa licenza MIT. Modifiche: riportate sulla statura del
  garzone, passo reso ripetibile, piedi fermi a terra calcolati nel sito, mani a riposo del modello approvato. La gonna della
  tunica (forma, ossa, trama e pieghe, ricavate dalla stoffa della tunica) e il suo movimento (`web/src/gonna.js`) sono del Borgo.
- Guardia: elmo, piastre, cubitiere, imbottitura, sopravveste, stemma (una torre merlata disegnata per il Borgo), cintura, spada,
  fodero, guanti e lancia (forme e texture) sono generati dagli script del Borgo; nessun modello di terzi oltre a Rocketbox.
  I riflessi dell'acciaio (`riflessi_porta.webp`) sono un panorama del Borgo stesso, preso alla Porta Est; quelli della seconda guardia (`riflessi_sud.webp`) alla Porta Sud.
- Citazione chiesta dagli autori per usi di ricerca: Gonzalez-Franco M. et al. (2020), *The Rocketbox Library and the
  Utility of Freely Available Rigged Avatars*, Frontiers in Virtual Reality 1:561558, doi:10.3389/frvir.2020.561558.

Nel sito sono ACCESE nei preset da PC (dal 30/12/2026), spente sul telefono e con `?persone=0`. Quando il sito viene
pubblicato vanno mostrati l'avviso "Copyright (c) 2020 Microsoft" e la licenza MIT.

Credito da mostrare (facoltativo): "Persone create con MakeHuman/MPFB; vestiti di Rehman Polanski, MRT e del
Borgo; animazioni Quaternius; tutto CC0".

## Strumenti (`strumenti/persone/`)

Ordine d'uso (Blender 5.2 in background, MPFB installato e pacchetti caricati con `mpfb_carica_pacchetti.py`):
1. `sartoria_capi.py -- persone/capi` crea i capi;
2. `mpfb_persone.py -- <id> <cartella>` costruisce la persona (.blend, texture copiate accanto) dalla sua riga in
   `persone/folla.json` (corpo, vestiti, capi da simulare, posa, operazioni degli strati, volto, pelle, esportazione;
   letta da `folla.py` in tutti gli script, nessun ramo per nome; le quote prese dal corpo si scalano sulla statura);
3. `mpfb_trasferisci.py -- <nome>_rig UAL_rig Idle_Loop` trasferisce la clip Quaternius sullo scheletro MPFB;
4. `mpfb_posa_ferma.py -- <nome>_rig` posa ferma naturale (gambe dritte, braccia lungo i fianchi, respiro);
5. `mpfb_strati.py -- prima <nome>_G_prima.blend` correzioni (corpo nascosto sotto i vestiti, scollo della veste,
   vecchia cintura della tunica, cuffia sulla nuca) e strati da simulare (fazzoletto);
6. `mpfb_realismo_vestiti.py -- <nome>_G_real.blend [px]` simula la stoffa (braccia che scendono dalla posa di
   riposo alla posa ferma), cuoce le pieghe in una texture di rilievo (normal map) e l'ombra delle pieghe, aggiunge
   usura ai bordi e polvere all'orlo; salva un .blend nuovo, texture in `textures/realismo/` (circa 4 minuti il
   popolano, 9 la popolana);
7. `mpfb_strati.py -- dopo <nome>_G.blend` accessori rigidi adattati ai vestiti simulati (cinture, borse, coltello,
   gambali, risvolti);
8. `mpfb_volti.py -- <nome> <out.blend>` (sul .blend finito, es. `<nome>_H.blend` -> `<nome>_I.blend`): tratti del viso
   con i cursori di MPFB (con asimmetria) ed espressione rilassata; corpo, occhi, sopracciglia, barba, capelli e cuffia
   seguono il viso; ciglia (MakeHuman, CC0); sguardo appena orientato; iride ritinta; rughe, contorno delle palpebre,
   lentiggini, sopracciglia a peli sfumati (al posto delle carte di MakeHuman) e attaccatura dei capelli sfumata dipinti
   sulla pelle con la loro texture di rilievo (texture in `textures/volti/`); pelle in ombra sotto la cuffia e orlo
   ripiegato della cuffia (2,5 mm di spessore, gruppo "proteggi");
9. `mpfb_pelle.py -- <nome> <out.blend>` (es. `<nome>_J.blend` -> `<nome>_K.blend`): pelle di viso, collo e mani
   dipinta sulla texture della pelle di MakeHuman (CC0): abbronzatura (il collo del popolano con il tono del viso,
   sfumato solo sotto la stoffa), macchie e grana, rossore su naso, guance, orecchie e nocche, lentiggini della
   popolana, mani sporche e unghie corte; rilievo (pori, irregolarita', pieghe delle nocche) e mappa della lucidita'
   (texture in `textures/pelle/`; tutto generato dallo script, nessun materiale nuovo scaricato);
9b. `mpfb_pose.py -- <id> <out.blend>` (sul .blend finito, solo se la persona ha pose oltre la ferma in
   `esporta.pose`): pose della fase 1 come azioni `MPFB_Posa_<nome>` (chiacchiera: clip Quaternius Idle_Talking_Loop
   smorzata, gambe della ferma; conserte, fianchi e giunte: braccia calcolate sul corpo della persona e ritoccate
   finche' `pose_controllo.py` non trova compenetrazioni e le mani toccano dove la posa lo vuole, entro 1 cm, su
   tutti i fotogrammi; poi la piega dito per dito); parametri nella sezione "pose" di folla.json;
10. `mpfb_esporta.py -- <out.glb> <texture_px> <numeri.json> <triangoli_max> [rilievo_px]` esporta per il telefono
   (gli strati restano interi e non contano nel tetto dei triangoli; il viso, gruppo "volto", si semplifica al 60%;
   gli orli, gruppo "proteggi", non si semplificano; la mappa della lucidita' della pelle va nel .glb a 512 px).
Tutti i passi da 2 a 10, a lotti: `python strumenti/persone/folla_lotti.py [id ...] [--fase N] [--da passo]` (Python di
sistema; un Blender alla volta, una cartella per persona in `anteprime/prova_persone/folla/`, i passi fatti si saltano).
Le tinte dei vestiti sono in `stoffe.py` (usato da 6 e 8).
Controllo: `mpfb_render_persona.py`, `mpfb_render_testa.py`; prova nel browser: `persone_mpfb.js`.
Compenetrazioni delle braccia (mani, maniche) nel resto della persona e nell'altro braccio, e contatti (distanza di
mani, dita, avambracci dalla superficie su cui devono poggiare): `pose_controllo.py`
(modulo, usato da `mpfb_pose.py`; mesh come nel .glb: suddivisione spenta, maschere applicate).
`controlla_zip.py` elenca e controlla uno zip scaricato prima di usarlo.
