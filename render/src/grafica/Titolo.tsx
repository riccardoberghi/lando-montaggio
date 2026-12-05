import {AbsoluteFill, Easing, interpolate, spring, useCurrentFrame, useVideoConfig} from "remotion";
import {BIANCO, ETICHETTE, GIALLO, NERO, SICURO_BASSO, TITOLI, diagonale} from "../brand";

// Titolo d'apertura: pannello giallo inclinato che entra di lato, come le sezioni del sito.
export const Titolo: React.FC<{testo: string; sotto?: string | null; durata: number}> = ({testo, sotto, durata}) => {
  const f = useCurrentFrame();
  const {fps} = useVideoConfig();
  const entra = spring({frame: f, fps, config: {damping: 18, stiffness: 140, mass: 0.7}});
  const entraTesto = spring({frame: f - 4, fps, config: {damping: 16, stiffness: 120}});
  const esci = interpolate(f, [durata - 8, durata], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
    easing: Easing.in(Easing.cubic),
  });
  const parole = testo.toUpperCase();
  const lungo = parole.length > 16;

  return (
    <AbsoluteFill style={{justifyContent: "flex-end", paddingBottom: SICURO_BASSO + 120}}>
      <div style={{transform: `translateX(${(1 - entra) * -1100 + esci * 1200}px)`, marginLeft: 70}}>
        {/* etichetta nera sopra */}
        <div
          style={{
            display: "inline-block",
            background: NERO,
            color: GIALLO,
            fontFamily: ETICHETTE,
            fontWeight: 800,
            fontSize: 30,
            letterSpacing: "0.32em",
            padding: "12px 34px 12px 30px",
            clipPath: diagonale(16),
            marginLeft: 26,
            transform: `translateX(${(1 - entraTesto) * -300}px)`,
          }}
        >
          LANDO RACING
        </div>
        <div
          style={{
            background: GIALLO,
            clipPath: diagonale(48),
            padding: "18px 90px 26px 70px",
            display: "inline-block",
            maxWidth: 940,
            marginTop: -2,
          }}
        >
          <div
            style={{
              fontFamily: TITOLI,
              fontStyle: "italic",
              fontWeight: 700,
              fontSize: lungo ? 92 : 118,
              lineHeight: 0.98,
              color: NERO,
              transform: `translateY(${(1 - entraTesto) * 40}px)`,
              opacity: entraTesto,
            }}
          >
            {parole}
          </div>
        </div>
        {sotto ? (
          <div
            style={{
              fontFamily: ETICHETTE,
              fontWeight: 700,
              fontSize: 40,
              color: BIANCO,
              marginTop: 18,
              marginLeft: 40,
              textShadow: "0 2px 14px rgba(0,0,0,.6)",
              opacity: entraTesto,
            }}
          >
            {sotto}
          </div>
        ) : null}
        {/* strisce della livrea */}
        <div style={{position: "absolute", left: 650, top: -40, opacity: entra}}>
          {[0, 1, 2].map((i) => (
            <div
              key={i}
              style={{
                position: "absolute",
                left: i * 34 + (1 - entraTesto) * 200,
                width: i === 0 ? 18 : 8,
                height: 70,
                background: GIALLO,
                transform: "skewX(-20deg)",
              }}
            />
          ))}
        </div>
      </div>
    </AbsoluteFill>
  );
};

// Etichetta piccola durante il video (es. "BOX 7", "LANDO"): striscia nera con testo giallo.
export const Etichetta: React.FC<{testo: string; durata: number}> = ({testo, durata}) => {
  const f = useCurrentFrame();
  const {fps} = useVideoConfig();
  const e = spring({frame: f, fps, config: {damping: 20, stiffness: 160}});
  const u = interpolate(f, [durata - 6, durata], [1, 0], {extrapolateLeft: "clamp", extrapolateRight: "clamp"});
  return (
    <AbsoluteFill style={{justifyContent: "flex-end", paddingBottom: SICURO_BASSO + 140}}>
      <div
        style={{
          marginLeft: 70,
          alignSelf: "flex-start",
          background: NERO,
          clipPath: diagonale(22),
          padding: "16px 54px 16px 40px",
          transform: `translateX(${(1 - e) * -700}px)`,
          opacity: u,
          borderLeft: `10px solid ${GIALLO}`,
        }}
      >
        <span style={{fontFamily: ETICHETTE, fontWeight: 800, fontSize: 46, letterSpacing: "0.12em", color: GIALLO}}>
          {testo.toUpperCase()}
        </span>
      </div>
    </AbsoluteFill>
  );
};
