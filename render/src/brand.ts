import {continueRender, delayRender, staticFile} from "remotion";

// Brand Lando Racing — stessi valori del sito (landoracing-next/DESIGN.md)
export const NERO = "#0B0C0C";
export const GIALLO = "#FFE000";
export const BIANCO = "#FFFFFF";
export const GRIGIO = "#EAEAEA";
export const W = 1080;
export const H = 1920;
export const FPS = 30;
export const CHIUSURA_FRAME = 54; // 1,8 s

// Zone sicure di Instagram/TikTok: in alto nome e barra, in basso didascalia e tasti
export const SICURO_ALTO = 250;
export const SICURO_BASSO = 380;

export const TITOLI = "'Poppins Corsivo', sans-serif";
export const ETICHETTE = "'DM Sans', sans-serif";

// parallelogramma inclinato come il logo (lato sinistro '/')
export const diagonale = (k = 60) =>
  `polygon(${k}px 0, 100% 0, calc(100% - ${k}px) 100%, 0 100%)`;

const caratteri = [
  {nome: "Poppins Corsivo", file: "fonts/poppins-700-corsivo.woff2", peso: "700", stile: "italic"},
  {nome: "Poppins", file: "fonts/poppins-700.woff2", peso: "700", stile: "normal"},
  {nome: "DM Sans", file: "fonts/dmsans-variabile.woff2", peso: "100 1000", stile: "normal"},
];

let caricati = false;
export const caricaCaratteri = () => {
  if (caricati || typeof document === "undefined") return;
  caricati = true;
  const h = delayRender("caratteri Lando");
  Promise.all(
    caratteri.map((c) => {
      const f = new FontFace(c.nome, `url(${staticFile(c.file)}) format('woff2')`, {
        weight: c.peso,
        style: c.stile,
      });
      document.fonts.add(f);
      return f.load();
    }),
  ).then(() => continueRender(h));
};
