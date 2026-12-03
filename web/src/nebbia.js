// Nebbia del livello telefono (preset con 'vista', main.js). Due modifiche agli shader di three, globali: si fanno solo
// in quel preset, e prima che si compili qualunque materiale.
// 1) nebbiaRadiale: la nebbia si misura come distanza vera dal punto di vista e non come profondita' (three), cosi' ai
//    bordi dello schermo un riquadro a 'vista' m e' gia' tutto nebbia quando sparisce.
// 2) nebbiaDelCielo: il colore della nebbia non e' uno solo ma quello del cielo (HDRI) nella direzione del punto: verso
//    il sole l'orizzonte e' chiaro e caldo, altrove piu' azzurro, e salendo il cielo si fa piu' blu. Una griglia di
//    colori (AZIMUT direzioni x ALTEZZE righe da 0 a ALTEZZA_MAX gradi sull'orizzonte), letta dall'HDRI con la stessa
//    rotazione dello sfondo e mediata su ogni cella, diventa una tabella di costanti nello shader; sotto l'orizzonte
//    vale la riga a 0 gradi (il terreno lontano si fonde con l'orizzonte). Cosi' alberi e torri lontani svaniscono nel
//    cielo che hanno dietro invece di diventare macchie chiare. esponente: forma della curva della nebbia (fattore di
//    three elevato a questa potenza): 1 = invariata; piu' di 1 = trasparente piu' a lungo, piena comunque in fondo.
import * as THREE from 'three';

const AZIMUT = 24, ALTEZZE = 9, PASSO_ALTEZZA = 4;   // gradi fra due righe: righe a 0, 4, ..., 32 gradi

export function nebbiaRadiale() {
  const C = THREE.ShaderChunk;
  C.fog_vertex = sostituisci(C.fog_vertex, 'vFogDepth = - mvPosition.z;', 'vFogDepth = length( mvPosition.xyz );');
}

// cielo: { data, width, height, leggi, rot } da caricaCielo (main.js); colori lineari, come lo sfondo prima del tone
// mapping. Lo sfondo legge la mappa nella direzione ruotata di backgroundRotation trasposta: azimut atan2(z, x) + rot
// (verificato con __nebbia(0, 0.01): con la nebbia piena case e mura spariscono nel cielo; col verso opposto no)
export function grigliaCielo({ data, width, height, leggi, rot }) {
  const griglia = [];
  for (let e = 0; e < ALTEZZE; e++) for (let a = 0; a < AZIMUT; a++) {
    const c = [0, 0, 0]; let n = 0;
    for (let da = -2; da <= 2; da++) for (let de = -1; de <= 1; de++) {   // media sulla cella (+-7,5 gradi, +-2 gradi)
      const az = (a + da * 0.15) / AZIMUT * 2 * Math.PI, el = THREE.MathUtils.degToRad(Math.max(0, e * PASSO_ALTEZZA + de * 2));
      const phi = az + rot;                                                      // azimut nella mappa (atan2(z, x))
      const u = ((phi / (2 * Math.PI) + 0.5) % 1 + 1) % 1, v = el / Math.PI + 0.5;
      const x = Math.min(width - 1, Math.floor(u * width)), y = Math.min(height - 1, Math.floor((1 - v) * height));   // flipY
      const i = 4 * (y * width + x);
      c[0] += leggi(data[i]); c[1] += leggi(data[i + 1]); c[2] += leggi(data[i + 2]); n++;
    }
    griglia.push(c.map((k) => k / n));
  }
  return griglia;
}

export function nebbiaDelCielo(griglia, esponente = 1) {
  const C = THREE.ShaderChunk, f = (v) => v.toFixed(5);
  const tabella = `const vec3 CIELO_NEBBIA[ ${griglia.length} ] = vec3[ ${griglia.length} ]( ${griglia.map((c) => `vec3( ${c.map(f).join(', ')} )`).join(', ')} );`;
  C.fog_pars_vertex = sostituisci(C.fog_pars_vertex, 'varying float vFogDepth;', 'varying float vFogDepth;\n\tvarying vec3 vFogDir;');
  C.fog_vertex = sostituisci(C.fog_vertex, 'vFogDepth = length( mvPosition.xyz );',
    'vFogDepth = length( mvPosition.xyz );\n\tvFogDir = transpose( mat3( viewMatrix ) ) * mvPosition.xyz;');   // direzione nel mondo
  C.fog_pars_fragment = sostituisci(C.fog_pars_fragment, 'varying float vFogDepth;', `varying float vFogDepth;
	varying vec3 vFogDir;
	${tabella}
	vec3 coloreNebbia( vec3 d ) {
		d = normalize( d );
		float az = mod( atan( d.z, d.x ) / 6.2831853 * ${f(AZIMUT)}, ${f(AZIMUT)} );
		float el = clamp( asin( clamp( d.y, - 1.0, 1.0 ) ) * 57.29578 / ${f(PASSO_ALTEZZA)}, 0.0, ${f(ALTEZZE - 1)} );
		int a0 = min( int( floor( az ) ), ${AZIMUT - 1} ), a1 = ( a0 + 1 ) % ${AZIMUT};
		int e0 = min( int( floor( el ) ), ${ALTEZZE - 2} ), e1 = e0 + 1;
		float fa = az - float( a0 ), fe = el - float( e0 );
		vec3 c0 = mix( CIELO_NEBBIA[ e0 * ${AZIMUT} + a0 ], CIELO_NEBBIA[ e0 * ${AZIMUT} + a1 ], fa );
		vec3 c1 = mix( CIELO_NEBBIA[ e1 * ${AZIMUT} + a0 ], CIELO_NEBBIA[ e1 * ${AZIMUT} + a1 ], fa );
		return mix( c0, c1, fe );
	}`);
  C.fog_fragment = sostituisci(C.fog_fragment, 'gl_FragColor.rgb = mix( gl_FragColor.rgb, fogColor, fogFactor );',
    `gl_FragColor.rgb = mix( gl_FragColor.rgb, coloreNebbia( vFogDir ), ${esponente === 1 ? 'fogFactor' : `pow( fogFactor, ${esponente.toFixed(3)} )`} );`);
}

// sostituzione con controllo: se three cambia questi pezzi di shader, errore chiaro invece di una nebbia sbagliata
function sostituisci(testo, prima, dopo) {
  if (!testo.includes(prima)) throw new Error(`nebbia: in three manca "${prima}"`);
  return testo.replace(prima, dopo);
}
