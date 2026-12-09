# Carta dei luoghi, 4/4: foglio HTML del passo a (carta dei luoghi e tabella dei materiali, 04/12/2026).
# uso: python foglio_carta.py CARTA.pkl MAPPE_DIR FONTANA_DIR USCITA_DIR
import sys, os, json, pickle, shutil, html
carta, MAP, FON, OUT = sys.argv[1:5]
os.makedirs(os.path.join(OUT, 'img'), exist_ok=True)
d = pickle.load(open(carta, 'rb')); A = json.load(open(os.path.join(MAP, 'aree.json'), encoding='utf-8'))
for f in os.listdir(MAP):
    if f.endswith('.svg'):
        shutil.copy(os.path.join(MAP, f), os.path.join(OUT, 'img', f))
for f in ('gradino_zoom.png', 'angolo_vicino.jpg', 'web_angolo.png'):
    if os.path.exists(os.path.join(FON, f)):
        shutil.copy(os.path.join(FON, f), os.path.join(OUT, 'img', 'fontana_' + f))

COL_LUOGO = [('strade e piazze', '#8f8f8f'), ('strada di ronda', '#d8b98a'), ('orti', '#6f4a26'), ('giardini', '#3f8f3a'),
             ('piazzali di lavoro', '#c98d4a'), ('lastricati dei ruoli', '#6c7fa6'), ('cortili', '#2f6db5'),
             ('vicoli', '#7fb0e0'), ("resto dell'isolato", '#cfe0f2')]
COL_MAT = [('selciato', '#8a8a8a'), ('lastricato', '#aeb6c4'), ('terra battuta', '#c9a065'), ('orto (terra + aiuole)', '#6f4a26'),
           ('giardino (prato + vialetti)', '#4c9a2a')]
def legenda(v):
    return ''.join(f'<span class="lg"><i style="background:{c}"></i>{html.escape(n)}</span>' for n, c in v)
SEGNI = ('<span class="lg"><i style="background:#3c3c3c;opacity:.65"></i>tetti</span>'
         '<span class="lg"><i style="border:2px dashed #e0002a;background:none"></i>orto com\'e\' oggi</span>'
         '<span class="lg"><i style="border:2px solid #ffe000;background:none"></i>orto accorciato (proposta B)</span>'
         '<span class="lg"><i style="border:2px dashed #00c8ff;background:none"></i>variante A, se diversa</span>'
         '<span class="lg">zone: tratteggi colorati (mercanti rosso, artigiani arancio, borgo viola, nobili verde acqua, chiesa blu notte)</span>')
L = A['luoghi']; M = A['materiali']; Z = A['zone']
NL = dict(strada='strade e piazze', ronda='strada di ronda', orto='orti (accorciati)', giardino='giardini',
          piazzale='piazzali di lavoro', ruolo='lastricati dei ruoli', cortile='cortili', vicolo='vicoli',
          isolato="resto dello spazio dell'isolato (sotto le case e tra le case)")
righe_l = ''.join(f'<tr><td>{NL[k]}</td><td class="n">{v:,.0f}</td></tr>' for k, v in sorted(L.items(), key=lambda kv: -kv[1]))
righe_m = ''.join(f'<tr><td>{k}</td><td class="n">{v:,.0f}</td></tr>' for k, v in sorted(M.items(), key=lambda kv: -kv[1]))
NZ = dict(misto='fuori dalle zone')
righe_z = ''.join(f'<tr><td>{NZ.get(k.split("|")[0], k.split("|")[0])}</td><td>{k.split("|")[1]}</td><td class="n">{v:,.0f}</td></tr>'
                  for k, v in sorted(Z.items(), key=lambda kv: -kv[1]))

orti = ''
for n, o in enumerate(d['orti']):
    W, D = o['W'], o['D']; nB = o['nuovo']; nA = o.get('nuovoA')
    fB = 'tolto' if o['tolto'] else f"{o['Wn']:.1f} x {o['Dn']:.1f} m = {o['Wn'] * o['Dn']:.0f} m² ({100 * o['Wn'] * o['Dn'] / (W * D):.0f}%)"
    wa, da = (nA[1] - nA[0], nA[3] - nA[2]) if nA else (0, 0)
    fA = f"{wa:.1f} x {da:.1f} m = {wa * da:.0f} m² ({100 * wa * da / (W * D):.0f}%)"
    perche = ', '.join(f'{k} {v:.0f} m²' for k, v in o['perche'].items())
    orti += (f"<tr><td>{'ORTI[%d]' % n if o['prefisso'] == 'Accessori' else 'orto interno'}</td><td>({o['centro'][0]:.1f}, {o['centro'][1]:.1f})</td>"
             f"<td>{W:.1f} x {D:.1f} m = {W * D:.0f} m²</td><td>{perche}</td><td>{fB}</td><td>{fA}</td></tr>")

zoom = [('orto_3', 'ORTI[0]: Via del Borgo e scalinata'), ('orto_6', 'ORTI[3]: Stradella delle Mura e ronda'),
        ('orto_5', 'ORTI[2]: ronda e vicolo'), ('orto_4', 'ORTI[1]: vicolo davanti alle case'),
        ('orto_7', "orto interno: quasi tutto sopra un vicolo"), ('giardino_0', 'giardino nord'),
        ('ronda_nordovest', 'ronda nord-ovest'), ('ronda_nordest', 'ronda nord-est'),
        ('vicoli_sudovest', 'vicoli sud-ovest (nobili / artigiani)'), ('vicoli_nordest', 'vicoli nord-est (mercanti)')]
zoomh = ''.join(f'<figure><div class="due"><img src="img/zoom_{n}_luoghi.svg"><img src="img/zoom_{n}_materiali.svg"></div>'
                f'<figcaption>{html.escape(t)}: luogo (sinistra) e materiale (destra)</figcaption></figure>' for n, t in zoom)

H = f'''<!DOCTYPE html><html lang="it"><head><meta charset="utf-8"><title>Carta dei luoghi e materiali del suolo</title>
<style>
body{{font:14px/1.45 system-ui,Segoe UI,sans-serif;margin:24px;background:#fbfaf6;color:#222;max-width:1460px}}
h1{{font-size:24px;margin:0 0 4px}} h2{{font-size:18px;margin:28px 0 8px;border-bottom:1px solid #ccc}}
.lg{{display:inline-flex;align-items:center;margin:2px 14px 2px 0;font-size:13px}} .lg i{{width:16px;height:12px;margin-right:6px;display:inline-block}}
table{{border-collapse:collapse;margin:6px 0 10px}} td,th{{border:1px solid #ccc;padding:3px 8px;text-align:left;vertical-align:top}} th{{background:#eee}}
.n{{text-align:right;font-variant-numeric:tabular-nums}} .tab3{{display:flex;gap:24px;flex-wrap:wrap}}
.mappa img{{width:1400px;border:1px solid #bbb}} figure{{display:inline-block;margin:6px 12px 12px 0}}
.due img{{width:340px;height:340px;border:1px solid #bbb;margin-right:4px}} figcaption{{font-size:12px;color:#444}}
.nota{{background:#fff6d8;border-left:4px solid #e0b000;padding:6px 10px;margin:8px 0}}
.f3 img{{height:260px;margin-right:6px;border:1px solid #bbb}}
</style></head><body>
<h1>Carta dei luoghi e tabella dei materiali del suolo</h1>
<div>Passo a del piano del suolo, 4 dicembre 2026. Solo calcolo: la scena e il codice del progetto non sono stati toccati.
I luoghi sono quelli che il generatore costruisce già (strade, cortili, vicoli, orti, giardini, piazzali); qui sono uniti in una sola carta
di poligoni senza sovrapposizioni (triangolazione vincolata, priorità strada &gt; ronda &gt; orto/giardino &gt; piazzale/ruolo &gt; cortile &gt; vicolo &gt; resto).</div>

<h2>1. Tabella luogo x zona → materiale (diventerà un parametro in cima allo script)</h2>
<table><tr><th>luogo</th><th>mercanti</th><th>chiesa</th><th>nobili</th><th>artigiani</th><th>borgo popolare</th><th>fuori dalle zone</th></tr>
<tr><td>strade e piazze</td><td colspan="6">selciato, da facciata a facciata</td></tr>
<tr><td>vicoli, cortili, resto dell'isolato</td><td>lastricato</td><td>lastricato</td><td>lastricato</td><td>lastricato</td><td><b>terra battuta</b></td><td>lastricato</td></tr>
<tr><td>piazzali di lavoro (fabbro, falegname, conceria)</td><td colspan="6">terra battuta, il poligono del ruolo</td></tr>
<tr><td>lastricati dei ruoli (locanda, casa del mercante, forno)</td><td colspan="6">lastricato</td></tr>
<tr><td>strada di ronda</td><td colspan="6">terra battuta, una sola fascia continua con il bordo interno dritto (5 m dentro l'asse delle mura)</td></tr>
<tr><td>orti</td><td colspan="6">terra propria dell'orto + aiuole, solo sul suolo libero</td></tr>
<tr><td>giardini</td><td colspan="6">prato + vialetti</td></tr></table>
<div>Confini: cortili e vicoli prendono la zona del loro lotto e non si dividono mai a metà; il resto dello spazio dell'isolato cambia
materiale sul confine della zona. Sotto le case il suolo continua per 15 cm (nessun buco ai piedi dei muri).</div>

<h2>2. Mappa dall'alto per luogo</h2><div>{legenda(COL_LUOGO)}<br>{SEGNI}</div>
<div class="mappa"><img src="img/carta_luoghi.svg"></div>
<h2>3. Mappa dall'alto per materiale</h2><div>{legenda(COL_MAT)}<br>{SEGNI}</div>
<div class="mappa"><img src="img/carta_materiali.svg"></div>

<h2>4. Aree</h2><div class="tab3">
<table><tr><th>luogo</th><th>m²</th></tr>{righe_l}</table>
<table><tr><th>materiale</th><th>m²</th></tr>{righe_m}</table>
<table><tr><th>zona (vicoli, cortili, resto)</th><th>materiale</th><th>m²</th></tr>{righe_z}</table></div>

<h2>5. Orti: accorciati sul posto, senza spostarli</h2>
<table><tr><th>orto</th><th>centro (m)</th><th>oggi</th><th>dove sconfina oggi</th><th>proposta B: anche i vicoli davanti alle porte</th><th>variante A: solo strade, ronda, cortili</th></tr>{orti}</table>
<div class="nota">Si accorcia restando dentro il rettangolo di oggi: il pezzo che resta è il rettangolo libero più grande (10 cm di margine).
Ogni orto è già una voce con il suo stato del generatore casuale, quindi viene ricostruito con le nuove misure prima della chiusura
dei blocchi e la sequenza casuale del resto del borgo non cambia. L'orto interno in (84.0, -32.4) è quasi tutto sopra il vicolo
davanti a una fila di case: con la proposta B si toglie (stesso meccanismo delle case tolte, la sequenza non cambia); con la variante A
resta intero ma chiude il vicolo con lo steccato.</div>

<h2>6. Ingrandimenti negli stessi punti della diagnosi</h2>{zoomh}

<h2>7. Fontana: il gradino che si interrompe nell'angolo</h2>
<div class="f3"><img src="img/fontana_angolo_vicino.jpg"><img src="img/fontana_gradino_zoom.png"></div>
<div>In Blender (sinistra) gli spigoli degli ottagoni sono giusti. Nel sito (destra) l'esportazione forza l'occlusione ambientale a 0,9
entro 4 m dal centro, per non annerire vasca e getti; quel cerchio comprende i due gradini (raggi 3,25 e 3,6 m). Alzate e pedate
diventano chiare allo stesso modo e il bordo resta visibile solo dove arriva l'ombra, così il gradino sembra interrompersi e ripartire sfalsato.
Correzione proposta: limitare la forzatura all'interno della vasca (raggio &lt; 2,5 m) in <code>web/esporta_borgo.py</code>; geometria invariata.</div>
</body></html>'''
open(os.path.join(OUT, 'carta_luoghi_e_materiali.html'), 'w', encoding='utf-8').write(H)
print('FOGLIO', os.path.join(OUT, 'carta_luoghi_e_materiali.html'))
