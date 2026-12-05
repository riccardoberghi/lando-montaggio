import {CHIUSURA_FRAME, FPS} from "./brand";
import type {Pezzo, Scaletta} from "./tipi";

export const framePezzo = (p: Pezzo) => Math.max(1, Math.round(((p.a - p.da) / p.velocita) * FPS));

export type Posizionato = Pezzo & {inizio: number; durata: number};

export const posiziona = (s: Scaletta): {pezzi: Posizionato[]; totale: number; fineCorpo: number} => {
  let t = 0;
  const pezzi = s.pezzi.map((p) => {
    const durata = framePezzo(p);
    const out = {...p, inizio: t, durata};
    t += durata;
    return out;
  });
  return {pezzi, fineCorpo: t, totale: t + (s.chiusura ? CHIUSURA_FRAME : 0)};
};
