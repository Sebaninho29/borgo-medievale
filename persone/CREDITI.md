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
| borgo_treccia | modellata da zero (tre ciocche) | legata al corpo come un capo, sulla spalla sinistra |

## Materiale usato ma non nel repository (si riscarica)

| Cosa | Autore e licenza | Dove |
|---|---|---|
| MPFB 2.0.18 (estensione di Blender) | Joel Palmius e contributori, GPL-3.0 (solo lo strumento) | extensions.blender.org, zip sha256 c075b3e9... |
| makehuman_system_assets_cc0 (corpo, pelli, occhi, sopracciglia, capelli, corpi semplificati) | MakeHuman, CC0 | static.makehumancommunity.org (scaricato da files2.makehumancommunity.org) |
| suits02 (tunica, braghe, stivali "viking") | Rehman Polanski, CC0 | come sopra, pacchetto suits02_cc0 |
| bodyparts05 (barba "viking") | Rehman Polanski, CC0 | pacchetto bodyparts05_cc0 |
| shoes01 (scarpe di stoffa toigo_mj_cloth_shoes) | MRT, CC0 | pacchetto shoes01_cc0 |
| Universal Animation Library [Standard] (clip Idle_Loop) | Quaternius, CC0 | quaternius.itch.io/universal-animation-library |

Credito da mostrare (facoltativo): "Persone create con MakeHuman/MPFB; vestiti di Rehman Polanski, MRT e del
Borgo; animazioni Quaternius; tutto CC0".

## Strumenti (`strumenti/persone/`)

Ordine d'uso (Blender 5.2 in background, MPFB installato e pacchetti caricati con `mpfb_carica_pacchetti.py`):
1. `sartoria_capi.py -- persone/capi` crea i capi;
2. `mpfb_persone.py -- <popolano|popolana> <cartella>` costruisce la persona (.blend, texture copiate accanto);
3. `mpfb_trasferisci.py -- <nome>_rig UAL_rig Idle_Loop` trasferisce la clip Quaternius sullo scheletro MPFB;
4. `mpfb_posa_ferma.py -- <nome>_rig` posa ferma naturale (gambe dritte, braccia lungo i fianchi, respiro);
5. `mpfb_esporta.py -- <out.glb> <texture_px> <numeri.json> <triangoli_max>` esporta per il telefono.
Controllo: `mpfb_render_persona.py`, `mpfb_render_testa.py`; prova nel browser: `persone_mpfb.js`.
`controlla_zip.py` elenca e controlla uno zip scaricato prima di usarlo.
