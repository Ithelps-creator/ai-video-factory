import type { Caption } from "@remotion/captions";
import {
  AbsoluteFill,
  Audio,
  Easing,
  Img,
  Sequence,
  interpolate,
  random,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import generatedCaptions from "../public/blackhole/captions.json";

const captions: Caption[] = generatedCaptions;
const clamp = { extrapolateLeft: "clamp", extrapolateRight: "clamp" } as const;
const stars = Array.from({ length: 36 }, (_, i) => ({
  x: random(`x-${i}`) * 100,
  y: random(`y-${i}`) * 100,
  size: 0.9 + random(`size-${i}`) * 2,
  opacity: 0.12 + random(`alpha-${i}`) * 0.42,
}));

const Shot = ({
  image,
  direction,
  scale,
  enter,
}: {
  image: string;
  direction: number;
  scale: [number, number];
  enter: boolean;
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  return (
    <AbsoluteFill
      style={{
        opacity: enter ? interpolate(frame, [0, 0.6 * fps], [0, 1], clamp) : 1,
      }}
    >
      <Img
        src={staticFile(`blackhole/${image}.webp`)}
        style={{
          width: "100%",
          height: "100%",
          objectFit: "cover",
          objectPosition: "50% 43%",
          scale: interpolate(frame, [0, 5.6 * fps], scale, {
            ...clamp,
            easing: Easing.bezier(0.15, 0.33, 0.63, 0.95),
          }),
          translate: `${interpolate(frame, [0, 5.6 * fps], [direction * 14, -direction * 38], clamp)}px -32px`,
        }}
      />
      <AbsoluteFill
        style={{
          translate: `${interpolate(frame, [0, 5.6 * fps], [direction * -8, direction * 49], clamp)}px ${frame * -0.15}px`,
          pointerEvents: "none",
          maskImage:
            "radial-gradient(ellipse at center, transparent 22%, black 75%)",
        }}
      >
        {stars.map(({ x, y, size, opacity }) => (
          <div
            key={x}
            style={{
              position: "absolute",
              top: `${y}%`,
              left: `${x}%`,
              width: size,
              height: size,
              borderRadius: "50%",
              background: "#ffe4c4",
              opacity,
              boxShadow: "0 0 5px #ffe0c1",
            }}
          />
        ))}
      </AbsoluteFill>
    </AbsoluteFill>
  );
};

const CaptionOverlay = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const timeMs = (frame / fps) * 1000;
  const current = captions.find(
    (cue) => timeMs >= cue.startMs && timeMs < cue.endMs,
  );
  if (!current) return null;
  return (
    <div
      style={{
        position: "absolute",
        bottom: 135,
        left: 54,
        right: 54,
        textAlign: "center",
        fontFamily: "Arial, sans-serif",
        fontSize: 44,
        fontWeight: 700,
        lineHeight: 1.18,
        color: "#fff5e8",
        textWrap: "balance",
        textShadow: "0 3px 12px #070609, 0 0 26px #070609",
      }}
    >
      {current.text}
    </div>
  );
};

const Opening = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  return (
    <div
      style={{
        position: "absolute",
        top: 100,
        left: 58,
        right: 52,
        color: "#fff1df",
        opacity: interpolate(
          frame,
          [0, 0.65 * fps, 3.7 * fps, 4.65 * fps],
          [0.02, 1, 1, 0],
          clamp,
        ),
        translate: `0 ${interpolate(frame, [0, 0.8 * fps], [18, 0], clamp)}px`,
      }}
    >
      <div
        style={{
          width: 56,
          height: 3,
          background: "#eab27b",
          marginBottom: 30,
        }}
      />
      <div
        style={{
          fontFamily: "Arial, sans-serif",
          fontSize: 17,
          letterSpacing: 6,
          fontWeight: 700,
        }}
      >
        GRAVITY &amp; LIGHT
      </div>
      <div
        style={{
          fontFamily: "Georgia, serif",
          fontSize: 91,
          letterSpacing: -5,
          marginTop: 8,
        }}
      >
        Black holes
      </div>
    </div>
  );
};

export const BlackHoleShort = () => {
  const { fps } = useVideoConfig();
  return (
    <AbsoluteFill style={{ backgroundColor: "#070609", overflow: "hidden" }}>
      <Sequence name="The shadow" durationInFrames={5.6 * fps}>
        <Shot
          image="opening-final"
          direction={1}
          scale={[1.13, 1.28]}
          enter={false}
        />
      </Sequence>
      <Sequence
        name="The accretion disk"
        from={5 * fps}
        durationInFrames={5.6 * fps}
      >
        <Shot image="accretion" direction={-1} scale={[1.22, 1.11]} enter />
      </Sequence>
      <Sequence
        name="Gravitational lensing"
        from={10 * fps}
        durationInFrames={5 * fps}
      >
        <Shot image="lensing" direction={1} scale={[1.1, 1.23]} enter />
      </Sequence>
      <AbsoluteFill
        style={{
          background:
            "linear-gradient(180deg, #070609d9 0%, #07060935 25%, transparent 39%, transparent 62%, #070609ab 79%, #070609f5 100%)",
        }}
      />
      <Sequence name="Opening title" durationInFrames={5 * fps}>
        <Opening />
      </Sequence>
      <CaptionOverlay />
      <Audio src={staticFile("blackhole/narration.wav")} />
    </AbsoluteFill>
  );
};
