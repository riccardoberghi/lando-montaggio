import {AbsoluteFill, useCurrentFrame} from "remotion";
import {ETICHETTE, FPS, GIALLO, SICURO_BASSO} from "./brand";
import type {Posizionato} from "./tempi";
import type {ClipInfo} from "./tipi";

// Sottotitoli del parlato (solo dove c'è la trascrizione e si sente l'audio originale).
// Gruppi di 3-4 parole, parola corrente in giallo: guardabili anche a volume zero.
export const Sottotitoli: React.FC<{p: Posizionato; clip: ClipInfo}> = ({p, clip}) => {
  const f = useCurrentFrame();
  const t = p.da + (f / FPS) * p.velocita;
  const seg = clip.parlato.find((s) => s.testo && t >= s.da && t <= s.a);
  if (!seg || !seg.testo) return null;
  const parole = seg.testo.split(/\s+/).filter(Boolean);
  const durataParola = (seg.a - seg.da) / parole.length;
  const i = Math.min(parole.length - 1, Math.floor((t - seg.da) / durataParola));
  const gruppo = Math.floor(i / 4) * 4;
  return (
    <AbsoluteFill style={{justifyContent: "flex-end", alignItems: "center", paddingBottom: SICURO_BASSO + 40}}>
      <div style={{maxWidth: 900, textAlign: "center", fontFamily: ETICHETTE, fontWeight: 900, fontSize: 64, lineHeight: 1.1}}>
        {parole.slice(gruppo, gruppo + 4).map((w, k) => (
          <span
            key={k}
            style={{
              color: gruppo + k === i ? GIALLO : "#fff",
              WebkitTextStroke: "10px #0B0C0C",
              paintOrder: "stroke fill",
              marginRight: 16,
              textTransform: "uppercase",
            }}
          >
            {w}
          </span>
        ))}
      </div>
    </AbsoluteFill>
  );
};
