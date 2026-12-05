import {Composition, registerRoot} from "remotion";
import {FPS, H, W} from "./brand";
import {Montaggio} from "./Montaggio";
import {posiziona} from "./tempi";
import type {Props} from "./tipi";

const vuota: Props = {
  scaletta: {
    versione: 1,
    titolo: "Lando Racing",
    sottotitolo: null,
    musica: {file: null, volume: 0.9, inizio: 0},
    look: "naturale",
    logo_angolo: true,
    sottotitoli: true,
    chiusura: true,
    pezzi: [],
  },
  clip: {},
  musicaUrl: null,
};

const Radice: React.FC = () => (
  <Composition
    id="Lando"
    component={Montaggio}
    width={W}
    height={H}
    fps={FPS}
    durationInFrames={60}
    defaultProps={vuota}
    calculateMetadata={({props}) => ({durationInFrames: Math.max(1, posiziona(props.scaletta).totale)})}
  />
);

registerRoot(Radice);
