# Crediti

Texture e cielo vengono da [Poly Haven](https://polyhaven.com), licenza CC0 (pubblico dominio: nessun
obbligo di attribuzione, qui per correttezza). Le persone hanno i loro crediti in `persone/CREDITI.md`.

## Cielo del sito

- `kloofendal_48d_partly_cloudy_puresky` (Poly Haven, CC0): 1k su telefono e preset basso, 2k negli altri. Il file 2k ha la
  parte sotto l'orizzonte, sempre coperta dal terreno, ridotta a blocchi di colore medio (`strumenti/alleggerisci_cielo.py`).

## Texture (Poly Haven, CC0)

- Travi, pali, telai, legno grezzo e insegna della locanda: `rough_wood`. Corteccia della legna: `bark_willow_02`.
- Chiesa: `sandstone_blocks_05`. Campanile: `medieval_blocks_03`. Cordoli: `large_sandstone_blocks`.
- Intonaci: colore da `plastered_wall`, superficie da `grey_plaster_03`. Cantonali, architravi, davanzali e cornici:
  `granular_concrete`. Stemmi: `white_plaster_rough_01`.
- Muri: `stone_wall`, `medieval_blocks_02`, `castle_brick_07`. Tetti: `clay_roof_tiles_02`, `roof_slates_02`,
  `thatch_roof_angled` (anche vimini).
- Suoli: `cobblestone_floor_04`, `stony_dirt_path`, `sparse_grass`. Assi e imposte: `weathered_planks`.
  Ferro: `rusty_metal`. Tessuti: `fabric_pattern_05`.
- Cupola del forno: argilla da `clay_plaster`, con crepe e fuliggine aggiunte da `strumenti/crea_texture_legna_forno.py`.
  Gli anelli sulle teste dei tronchi sono disegnati dallo stesso script, senza immagini di partenza.
- Base dei muri: foglie secche e sassolini disegnati da `strumenti/crea_base_muri.py`, creati per questo progetto.
- Alberi e siepi dentro le mura (`strumenti/crea_alberi.py`) e vite della pergola della Locanda (`strumenti/crea_vite.py`): creati per questo progetto.
- Campagna fuori dalle mura: terreno, campi, poderi, pagliai (paglia disegnata da `strumenti/crea_paglia.py`), querce, pioppi, meli, biancospini, erba e fiori creati per questo
  progetto (`strumenti/crea_foglie.py`, `strumenti/crea_alberi.py`, `genera_quartiere.py`), nessuna sorgente esterna; da Poly Haven
  (CC0) solo la corteccia (`bark_willow_02`), il prato (`sparse_grass`) e la terra battuta (`stony_dirt_path`).
- Merci dei banchi del mercato, piante degli orti (cavoli, insalate, zucche a fiasco), botteghe di Via Maestra (merce, fondi e insegne), tele delle tende, brace del forno e tela di juta dei sacchi: immagini, pezzi interi (frutta, pane, carne, chicchi) e modelli creati per questo progetto
  (`strumenti/crea_texture_merci.py` e `genera_quartiere.py`), nessuna sorgente esterna; la trama in rilievo della juta e'
  `fabric_pattern_05` di Poly Haven.
