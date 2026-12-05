import {AbsoluteFill, Img, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig} from "remotion";
import {BIANCO, ETICHETTE, GIALLO, NERO, TITOLI} from "../brand";

// Chiusura: nero, fascia gialla con l'angolo tagliato che sale in diagonale, logo e contatti.
export const Chiusura: React.FC = () => {
  const f = useCurrentFrame();
  const {fps} = useVideoConfig();
  const fascia = spring({frame: f, fps, config: {damping: 22, stiffness: 120}});
  const logo = spring({frame: f - 5, fps, config: {damping: 12, stiffness: 160, mass: 0.8}});
  const testi = spring({frame: f - 12, fps, config: {damping: 20}});
  const entrata = interpolate(f, [0, 5], [0, 1], {extrapolateRight: "clamp"});
  return (
    <AbsoluteFill style={{background: NERO, opacity: entrata}}>
      <AbsoluteFill
        style={{
          background: GIALLO,
          clipPath: "polygon(0 72%, 100% 58%, 100% 100%, 0 100%)",
          transform: `translateY(${(1 - fascia) * 700}px)`,
        }}
      />
      <AbsoluteFill style={{alignItems: "center", justifyContent: "center", paddingBottom: 260}}>
        <Img
          src={staticFile("brand/logo.svg")}
          style={{width: 820, transform: `scale(${0.6 + 0.4 * logo}) rotate(${(1 - logo) * -6}deg)`, opacity: logo}}
        />
        <div
          style={{
            marginTop: 40,
            fontFamily: ETICHETTE,
            fontWeight: 800,
            fontSize: 44,
            letterSpacing: "0.3em",
            color: BIANCO,
            opacity: testi,
            transform: `translateY(${(1 - testi) * 30}px)`,
          }}
        >
          LANDORACING.IT
        </div>
        <div
          style={{
            marginTop: 14,
            fontFamily: TITOLI,
            fontStyle: "italic",
            fontWeight: 700,
            fontSize: 58,
            color: GIALLO,
            opacity: testi,
          }}
        >
          @landoracing
        </div>
      </AbsoluteFill>
    </AbsoluteFill>
  );
};

export const LogoAngolo: React.FC<{visibile: number}> = ({visibile}) => (
  <Img
    src={staticFile("brand/logo.svg")}
    style={{position: "absolute", right: 46, top: 236, width: 190, opacity: visibile * 0.95}}
  />
);
