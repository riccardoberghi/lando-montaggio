import {useMemo} from "react";
import {AbsoluteFill, Audio, Sequence, interpolate, useCurrentFrame} from "remotion";
import {CHIUSURA_FRAME, caricaCaratteri} from "./brand";
import {Chiusura, LogoAngolo} from "./grafica/Chiusura";
import {Etichetta, Titolo} from "./grafica/Titolo";
import {PezzoVideo} from "./Pezzo";
import {Sottotitoli} from "./Sottotitoli";
import {posiziona} from "./tempi";
import type {Props} from "./tipi";

const TITOLO_FRAME = 66; // 2,2 s

export const Montaggio: React.FC<Props> = ({scaletta, clip, musicaUrl}) => {
  caricaCaratteri();
  const f = useCurrentFrame();
  const {pezzi, fineCorpo, totale} = useMemo(() => posiziona(scaletta), [scaletta]);

  // la musica si abbassa da sola dove si sente l'audio originale (ducking)
  const duck = useMemo(() => {
    const v = new Float32Array(totale + 1).fill(1);
    for (const p of pezzi) {
      const livello = p.audio === "originale" ? 0.12 : p.audio === "entrambi" ? 0.55 : 1;
      for (let i = p.inizio; i < p.inizio + p.durata; i++) v[i] = livello;
    }
    // rampe morbide di ~6 frame
    const out = new Float32Array(v.length);
    for (let i = 0; i < v.length; i++) {
      let s = 0;
      let n = 0;
      for (let k = -6; k <= 6; k++) {
        const j = i + k;
        if (j >= 0 && j < v.length) {
          s += v[j];
          n++;
        }
      }
      out[i] = s / n;
    }
    return out;
  }, [pezzi, totale]);

  const logoVisibile = scaletta.logo_angolo
    ? interpolate(f, [TITOLO_FRAME - 6, TITOLO_FRAME + 6, fineCorpo - 6, fineCorpo], [0, 1, 1, 0], {
        extrapolateLeft: "clamp",
        extrapolateRight: "clamp",
      })
    : 0;

  return (
    <AbsoluteFill style={{background: "#000"}}>
      {pezzi.map((p) => {
        const c = clip[p.clip];
        if (!c) return null;
        return (
          <Sequence key={p.id} from={p.inizio} durationInFrames={p.durata} name={`${p.id} ${p.clip}`}>
            <PezzoVideo p={p} clip={c} look={scaletta.look} />
            {scaletta.sottotitoli && p.audio !== "musica" && p.velocita === 1 ? <Sottotitoli p={p} clip={c} /> : null}
            {p.testo && p.testo.stile === "etichetta" ? <Etichetta testo={p.testo.testo} durata={p.durata} /> : null}
          </Sequence>
        );
      })}

      {scaletta.titolo ? (
        <Sequence from={0} durationInFrames={Math.min(TITOLO_FRAME, fineCorpo)} name="titolo">
          <Titolo testo={scaletta.titolo} sotto={scaletta.sottotitolo} durata={Math.min(TITOLO_FRAME, fineCorpo)} />
        </Sequence>
      ) : null}

      {logoVisibile > 0 ? <LogoAngolo visibile={logoVisibile} /> : null}

      {scaletta.chiusura ? (
        <Sequence from={fineCorpo} durationInFrames={CHIUSURA_FRAME} name="chiusura">
          <Chiusura />
        </Sequence>
      ) : null}

      {musicaUrl ? (
        <Audio
          src={musicaUrl}
          trimBefore={Math.round(scaletta.musica.inizio * 30)}
          volume={(i) => {
            const fine = interpolate(i, [totale - 20, totale], [1, 0], {extrapolateLeft: "clamp", extrapolateRight: "clamp"});
            return scaletta.musica.volume * (duck[i] ?? 1) * fine;
          }}
        />
      ) : null}
    </AbsoluteFill>
  );
};
