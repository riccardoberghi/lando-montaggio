import {AbsoluteFill, Easing, OffthreadVideo, interpolate, useCurrentFrame} from "remotion";
import {FPS, H, W} from "./brand";
import type {Posizionato} from "./tempi";
import type {ClipInfo} from "./tipi";

const LOOK: Record<string, string> = {
  naturale: "none",
  vivace: "saturate(1.1) contrast(1.04)",
  contrasto: "contrast(1.1) saturate(1.06) brightness(0.98)",
};

// Un pezzo del montaggio: la clip ritagliata in 9:16, con la sua entrata.
export const PezzoVideo: React.FC<{p: Posizionato; clip: ClipInfo; look: string}> = ({p, clip, look}) => {
  const f = useCurrentFrame();
  const fuori = {extrapolateLeft: "clamp", extrapolateRight: "clamp"} as const;
  const morbido = Easing.out(Easing.cubic);

  // movimento di camera lento dentro il pezzo (zoom → zoom_fine)
  const z = interpolate(f, [0, p.durata], [p.inquadratura.zoom, p.inquadratura.zoom_fine], fuori);
  let scala = z;
  let dx = 0;
  let blur = 0;
  let flash = 0;
  if (p.entrata === "zoom") {
    scala *= interpolate(f, [0, 8], [1.28, 1], {...fuori, easing: morbido});
    blur = interpolate(f, [0, 6], [14, 0], fuori);
  } else if (p.entrata === "spinta") {
    dx = interpolate(f, [0, 7], [W * 0.45, 0], {...fuori, easing: morbido});
    blur = interpolate(f, [0, 7], [22, 0], fuori);
  } else if (p.entrata === "sfocatura") {
    blur = interpolate(f, [0, 9], [26, 0], {...fuori, easing: morbido});
  } else if (p.entrata === "flash") {
    flash = interpolate(f, [0, 5], [0.9, 0], fuori);
  }

  // 9:16: le clip orizzontali si inquadrano dove dice inquadratura.x
  const orizzontale = clip.larghezza > clip.altezza;
  const filtri = [LOOK[look] ?? "none", blur > 0.2 ? `blur(${blur}px)` : ""].filter((x) => x && x !== "none").join(" ");
  // il tratto HD che contiene il pezzo, se no il proxy
  const fineSorgente = p.da + p.durata / FPS * p.velocita;
  const tratto = clip.tratti.find((t) => t.da <= p.da + 0.01 && t.a >= fineSorgente - 0.01);
  const src = tratto ? tratto.url : clip.url;
  const offset = tratto ? tratto.da : clip.offset;
  const muta = p.audio === "musica" || p.velocita !== 1;

  return (
    <AbsoluteFill style={{background: "#000", overflow: "hidden"}}>
      <AbsoluteFill
        style={{
          transform: `translateX(${dx}px) scale(${scala})`,
          transformOrigin: `${p.inquadratura.x * 100}% ${p.inquadratura.y * 100}%`,
          filter: filtri || undefined,
        }}
      >
        <OffthreadVideo
          src={src}
          trimBefore={Math.max(0, Math.round((p.da - offset) * FPS))}
          playbackRate={p.velocita}
          muted={muta}
          volume={p.audio === "entrambi" ? p.volume_originale * 0.7 : p.volume_originale}
          style={{
            width: W,
            height: H,
            objectFit: "cover",
            objectPosition: orizzontale ? `${p.inquadratura.x * 100}% 50%` : `50% ${p.inquadratura.y * 100}%`,
          }}
        />
      </AbsoluteFill>
      {flash > 0 ? <AbsoluteFill style={{background: "#fff", opacity: flash}} /> : null}
    </AbsoluteFill>
  );
};
