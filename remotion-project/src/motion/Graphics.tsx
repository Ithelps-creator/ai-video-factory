import { useLayoutEffect, useRef } from "react";
import { useCurrentFrame, useVideoConfig } from "remotion";
import {
  clamp,
  drawLayer,
  H,
  W,
  type Animation,
  type GraphicsFrame,
} from "./core";
import { effects } from "./science";
import { aviationEffects } from "./aviation";
import { weatherEffects } from "./weather";
import { drawProcess } from "./process";
const registeredEffects = { ...effects, ...aviationEffects, ...weatherEffects };

export const Graphics = ({
  animation,
  durationMs,
  palette,
}: {
  animation: Animation;
  durationMs: number;
  palette: string;
}) => {
  const ref = useRef<HTMLCanvasElement>(null);
  const frame = useCurrentFrame();
  const { fps, width } = useVideoConfig();
  const seconds = Math.max(0, frame / fps);
  const resolution = width > 720 ? 2 : 1;
  useLayoutEffect(() => {
    const ctx = ref.current?.getContext("2d");
    if (!ctx) throw new Error("Canvas 2D renderer unavailable");
    ctx.setTransform(resolution, 0, 0, resolution, 0, 0);
    ctx.clearRect(0, 0, W, H);
    ctx.lineJoin = "round";
    ctx.lineCap = "round";
    const data: GraphicsFrame = {
      ctx,
      seconds,
      progress: clamp((seconds * 1000) / durationMs),
      alpha: 1,
      accent: animation.lighting?.accent ?? palette,
      animation,
    };
    if (animation.process) {
      ctx.save();
      drawProcess(data, animation.process);
      ctx.restore();
    }
    if (animation.effect) {
      ctx.save();
      registeredEffects[animation.effect]?.(data);
      ctx.restore();
    }
    for (const layer of animation.layers ?? []) {
      ctx.save();
      drawLayer(data, layer);
      ctx.restore();
    }
  }, [animation, durationMs, palette, resolution, seconds]);
  return (
    <canvas
      ref={ref}
      width={W * resolution}
      height={H * resolution}
      style={{
        position: "absolute",
        inset: 0,
        width: "100%",
        height: "100%",
        pointerEvents: "none",
      }}
    />
  );
};
