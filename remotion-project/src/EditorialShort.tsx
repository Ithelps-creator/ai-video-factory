import { Graphics } from "./motion/Graphics";
import { project, type Animation } from "./motion/core";
import {
  AbsoluteFill,
  Audio,
  Easing,
  Img,
  OffthreadVideo,
  Sequence,
  interpolate,
  random,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import { useMemo } from "react";

type Word = {
  text: string;
  startMs: number;
  endMs: number;
  emphasis: boolean;
};

type Shot = {
  id: string;
  line: string;
  prompt: string;
  move: string;
  editorial?: { camera: [number, number, number, number] };
  foreground?: string;
  animation?: Animation;
  startMs: number;
  endMs: number;
  words: Word[];
};

export type ShortTimeline = {
  slug: string;
  title: string[];
  duration: number;
  fps: number;
  width: number;
  height: number;
  palette: string;
  shots: Shot[];
  audio?: string;
  openingSeconds?: number;
};

const clamped = {
  extrapolateLeft: "clamp",
  extrapolateRight: "clamp",
} as const;
const ease = {
  ...clamped,
  easing: Easing.bezier(0.2, 0.45, 0.35, 0.95),
} as const;
const motion: Record<string, [number, number, number, number, number]> = {
  rush: [1.075, 1.25, -12, 18, -1.5],
  push: [1.08, 1.2, 25, -22, -0.3],
  pull: [1.23, 1.07, -21, 12, 0.4],
  drift: [1.17, 1.11, 34, -37, -0.5],
  orbit: [1.13, 1.24, -35, 28, 1.35],
};

const motes = Array.from({ length: 19 }, (_, i) => ({
  x: 8 + 84 * random(`x${i}`),
  y: 8 + 84 * random(`y${i}`),
  size: 1 + 3.5 * random(`size${i}`),
  opacity: 0.08 + 0.2 * random(`opacity${i}`),
}));

const ShotImage = ({
  shot,
  slug,
  blendFrames,
  initial,
  palette,
}: {
  shot: Shot;
  slug: string;
  blendFrames: number;
  initial: boolean;
  palette: string;
}) => {
  const frame = useCurrentFrame();
  const { fps, width } = useVideoConfig();
  const units = width / 1080;
  const start = 0;
  const end = Math.max(
    1,
    ((shot.endMs - shot.startMs) / 1000) * fps + blendFrames,
  );
  const [near, far, left, right, angle] = shot.editorial
    ? [...shot.editorial.camera, 0]
    : (motion[shot.move] ?? motion.push);
  const direction = shot.move === "pull" ? 1 : -1;
  const x = interpolate(
    frame,
    [start, end],
    [left * units, right * units],
    ease,
  );
  const y = interpolate(
    frame,
    [start, end],
    shot.editorial ? [0, 0] : [8 * units, -22 * units * direction],
    ease,
  );
  const scale = interpolate(frame, [start, end], [near, far], ease);
  const rotate = interpolate(frame, [start, end], [-angle * 0.4, angle], ease);
  const imageStyle = {
    width: "100%",
    height: "100%",
    objectFit: "cover" as const,
    objectPosition: "50% 49%",
    scale,
    translate: `${x}px ${y}px`,
    rotate: `${rotate}deg`,
  };
  const src = staticFile(`${slug}/stills/${shot.id}.webp`);
  const animated = shot.animation;
  const plate = animated?.plate;
  const p = interpolate(frame, [0, end], [0, 1], ease);
  const [flightX, flightY, flightScale] = project([
    -23 + 58 * p,
    -42 + 64 * p,
    55 + 590 * p,
  ]);
  const isFlight = animated?.effect === "flight";
  return (
    <AbsoluteFill
      style={{
        opacity:
          initial || blendFrames === 0
            ? 1
            : interpolate(frame, [0, blendFrames], [0, 1], ease),
        overflow: "hidden",
      }}
    >
      {plate ? (
        <OffthreadVideo
          src={staticFile(`${slug}/motion/${plate}`)}
          muted
          style={{
            width: "100%",
            height: "100%",
            objectFit: "cover",
            scale: animated?.camera?.zoom ?? 1,
          }}
        />
      ) : animated?.background === "procedural" ? null : (
        <Img src={src} style={imageStyle} />
      )}
      {!animated && (
        <AbsoluteFill
          style={{
            maskImage:
              "linear-gradient(180deg, transparent 48%, #0005 76%, #000 100%)",
            opacity: 0.27,
          }}
        >
          <Img
            src={src}
            style={{
              ...imageStyle,
              scale: scale * 1.022,
              translate: `${x * 1.21}px ${y * 1.36}px`,
            }}
          />
        </AbsoluteFill>
      )}
      {shot.foreground ? (
        <Img
          src={staticFile(`${slug}/${shot.foreground}`)}
          style={{
            position: "absolute",
            left: isFlight ? `${flightX / 5.4}%` : "50%",
            top: isFlight ? `${flightY / 9.6 - 21}%` : "28%",
            height: "48%",
            width: "auto",
            translate: `calc(-50% + ${-x * 0.75}px) ${22 * units - y * 1.4}px`,
            scale: isFlight
              ? 0.98 * flightScale
              : interpolate(frame, [0, end], [0.88, 1.06], ease),
            rotate:
              interpolate(
                frame,
                [0, end],
                isFlight ? [13, -14] : [4, -3],
                ease,
              ) + "deg",
            filter: "drop-shadow(0 8px 20px #0009)",
          }}
        />
      ) : null}
      {animated ? (
        <Graphics
          animation={animated}
          durationMs={shot.endMs - shot.startMs}
          palette={palette}
        />
      ) : (
        <AbsoluteFill
          style={{
            translate: `${-x * 0.77}px ${-y * 0.55}px`,
            maskImage:
              "radial-gradient(ellipse at center, transparent 26%, #000 90%)",
            pointerEvents: "none",
          }}
        >
          {motes.map(({ x: cx, y: cy, size, opacity }) => (
            <div
              key={cx}
              style={{
                position: "absolute",
                background: "#eeb898",
                borderRadius: 999,
                left: `${cx}%`,
                top: `${cy}%`,
                width: size * units,
                height: size * units,
                opacity,
                filter: size > 3 ? "blur(1.2px)" : undefined,
              }}
            />
          ))}
        </AbsoluteFill>
      )}
    </AbsoluteFill>
  );
};

const CaptionTrack = ({
  shots,
  palette,
}: {
  shots: Shot[];
  palette: string;
}) => {
  const frame = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();
  const now = (frame * 1000) / fps;
  const pages = useMemo(
    () =>
      shots.flatMap((shot) => {
        const shotPages: Word[][] = [];
        for (const word of shot.words) {
          const last = shotPages.at(-1);
          if (
            last &&
            last.length < 4 &&
            last.map((w) => w.text).join(" ").length + word.text.length <= 25
          )
            last.push(word);
          else shotPages.push([word]);
        }
        return shotPages.map((words) => {
          const cueEnd = words[words.length - 1].endMs;
          // A cut can shorten the hold after speech, but never the spoken cue.
          const endMs = Math.max(cueEnd, Math.min(cueEnd + 125, shot.endMs));
          return { words, endMs };
        });
      }),
    [shots],
  );
  const page = pages.find(({ words, endMs }, i) => {
    const nextStart = pages[i + 1]?.words[0].startMs ?? Infinity;
    return now >= words[0].startMs && now < Math.min(endMs, nextStart);
  })?.words;
  if (!page) return null;
  const scale = width / 1080;
  const entry = interpolate(now - page[0].startMs, [0, 130], [0, 1], ease);
  return (
    <div
      style={{
        position: "absolute",
        top: height * 0.765,
        left: width * 0.086,
        right: width * 0.12,
        textAlign: "center",
        fontFamily: "Helvetica Neue, Arial, sans-serif",
        fontSize: 65 * scale,
        fontWeight: 800,
        letterSpacing: -1.5 * scale,
        lineHeight: 1.1,
        color: "#fff5e9",
        textShadow: "0 2px 10px #090608, 0 5px 20px #080509, 0 0 38px #000",
        opacity: 0.75 + 0.25 * entry,
        translate: `0 ${(1 - entry) * 9 * scale}px`,
      }}
    >
      {page.map((word, i) => {
        const active = now >= word.startMs && now < word.endMs;
        const bump = active
          ? interpolate(
              now - word.startMs,
              [0, 70, 180],
              [1.02, 1.07, 1],
              clamped,
            )
          : 1;
        return (
          <span key={word.startMs}>
            {i === 0 ? null : " "}
            <span
              style={{
                display: "inline-block",
                color: word.emphasis ? palette : "#fff5e9",
                opacity: active || now >= word.endMs ? 1 : 0.76,
                scale: bump,
                textDecoration:
                  active && word.emphasis ? "underline" : undefined,
                textUnderlineOffset: 7 * scale,
                textDecorationThickness: 2 * scale,
              }}
            >
              {word.text}
            </span>
          </span>
        );
      })}
    </div>
  );
};

const Hook = ({
  title,
  palette,
  seconds,
}: {
  title: string[];
  palette: string;
  seconds: number;
}) => {
  const frame = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();
  const scale = width / 1080;
  return (
    <div
      style={{
        position: "absolute",
        top: height * 0.112,
        left: width * 0.082,
        right: width * 0.12,
        fontFamily: "Georgia, serif",
        fontSize:
          121 *
          scale *
          Math.min(1, 16 / Math.max(16, ...title.map((line) => line.length))),
        lineHeight: 0.94,
        letterSpacing: -5.2 * scale,
        color: "#fff3de",
        opacity: interpolate(
          frame,
          [0, 0.23 * fps, (seconds - 0.35) * fps, seconds * fps],
          [0.85, 1, 1, 0],
          clamped,
        ),
        translate: `0 ${interpolate(frame, [0, 0.32 * fps], [15 * scale, 0], ease)}px`,
        textShadow: "0 3px 28px #080609, 0 2px 14px #080609",
      }}
    >
      <div
        style={{
          width: 69 * scale,
          height: 3 * scale,
          background: palette,
          marginBottom: 31 * scale,
        }}
      />
      {title.map((line, i) => (
        <div key={line} style={{ color: i ? palette : undefined }}>
          {line}
        </div>
      ))}
    </div>
  );
};

const Fade = () => {
  const frame = useCurrentFrame();
  const { durationInFrames, fps } = useVideoConfig();
  return (
    <AbsoluteFill
      style={{
        background: "#050407",
        opacity: interpolate(
          frame,
          [durationInFrames - 0.72 * fps, durationInFrames - 1],
          [0, 1],
          clamped,
        ),
      }}
    />
  );
};

export const EditorialShort = ({
  slug,
  title,
  palette,
  shots,
  audio = "mix.wav",
  openingSeconds = 2.13,
}: ShortTimeline) => {
  const { fps } = useVideoConfig();
  if (!shots.length) return <AbsoluteFill style={{ background: "#080609" }} />;
  return (
    <AbsoluteFill style={{ background: "#060507", overflow: "hidden" }}>
      {shots.map((shot, i) => {
        const dissolveFrames = (scene: Shot | undefined) => {
          const ms = scene?.animation?.blendMs ?? 240;
          if (ms === 0) return 0;
          const length = scene ? scene.endMs - scene.startMs : 1000;
          return Math.max(
            2,
            Math.round(
              (fps * (scene?.editorial ? Math.min(ms, length * 0.12) : ms)) /
                1000,
            ),
          );
        };
        const blendFrames = dissolveFrames(shot);
        const nextBlend = dissolveFrames(shots[i + 1]);
        const from = Math.round((shot.startMs * fps) / 1000);
        const until = Math.round((shot.endMs * fps) / 1000);
        return (
          <Sequence
            key={shot.id}
            name={shot.id}
            from={from}
            durationInFrames={Math.max(
              1,
              until - from + (i < shots.length - 1 ? nextBlend : 0),
            )}
            premountFor={fps}
          >
            <ShotImage
              shot={shot}
              slug={slug}
              blendFrames={blendFrames}
              initial={i === 0}
              palette={palette}
            />
          </Sequence>
        );
      })}
      <AbsoluteFill
        style={{
          background:
            "linear-gradient(180deg,#070509a8 0%,#08050914 30%,transparent 51%,#08060944 68%,#080609c9 87%,#080609ef 100%)",
        }}
      />
      <Fade />
      <Sequence
        name="Opening hook"
        durationInFrames={Math.ceil(openingSeconds * fps)}
      >
        <Hook title={title} palette={palette} seconds={openingSeconds} />
      </Sequence>
      <CaptionTrack shots={shots} palette={palette} />
      <Audio src={staticFile(`${slug}/${audio}`)} />
    </AbsoluteFill>
  );
};
