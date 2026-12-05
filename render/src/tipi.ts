// La scaletta è il "progetto" del montaggio: la scrive il regista (Claude), la modifica
// chi scrive "togli la terza scena", e Remotion la esegue. Stessa forma di pipeline/scaletta.py.

export type Entrata = "taglio" | "flash" | "spinta" | "zoom" | "sfocatura";
export type AudioPezzo = "musica" | "originale" | "entrambi";

export type Pezzo = {
  id: string;
  clip: string; // C1, C2…
  da: number; // secondi nella clip
  a: number;
  velocita: number; // 1 = normale, 0.5 = rallenty
  audio: AudioPezzo;
  volume_originale: number;
  inquadratura: {x: number; y: number; zoom: number; zoom_fine: number};
  entrata: Entrata;
  testo: {testo: string; stile: "titolo" | "etichetta"} | null;
  motivo?: string;
};

export type Scaletta = {
  versione: number;
  titolo: string | null;
  sottotitolo: string | null;
  musica: {file: string | null; volume: number; inizio: number};
  look: "naturale" | "vivace" | "contrasto";
  logo_angolo: boolean;
  sottotitoli: boolean;
  chiusura: boolean;
  pezzi: Pezzo[];
};

export type ClipInfo = {
  id: string;
  url: string;
  offset: number;
  tratti: {url: string; da: number; a: number}[]; // copie HD: ognuna copre [da, a] della clip
  larghezza: number;
  altezza: number;
  parlato: {da: number; a: number; testo?: string}[];
};

export type Props = {
  scaletta: Scaletta;
  clip: Record<string, ClipInfo>;
  musicaUrl: string | null;
};
