import { drawFeature, type Feature } from "./feature";
import type { ProcessScene } from "./process";
export type Point = [number, number];
export type Vec3 = [number, number, number];

export type DiagramLayer =
  | Feature
  | {
      type: "curve";
      points: Point[];
      color?: string;
      width?: number;
      speed?: number;
    }
  | {
      type: "orbit";
      center: Point;
      radius: Point;
      period: number;
      color?: string;
    }
  | { type: "map"; paths: Point[][]; color?: string }
  | { type: "chart"; points: Point[]; color?: string }
  | {
      type: "timeline";
      markers: { at: number; label: string }[];
      color?: string;
    }
  | { type: "label"; position: Point; text: string; color?: string }
  | { type: "particles"; count?: number; speed?: number; color?: string }
  | {
      type: "object3d";
      vertices: Vec3[];
      edges: Point[];
      color?: string;
      speed?: number;
    };

export type Animation = {
  effect?: string;
  plate?: string;
  process?: ProcessScene;
  background?: "procedural";
  placement?: Point;
  strength?: number;
  scale?: number;
  labels?: string[];
  blendMs?: number;
  camera?: { zoom?: number };
  lighting?: { accent?: string };
  layers?: DiagramLayer[];
};

export type GraphicsFrame = {
  ctx: CanvasRenderingContext2D;
  seconds: number;
  progress: number;
  alpha: number;
  animation: Animation;
  accent: string;
};

export const W = 540;
export const H = 960;
export const clamp = (x: number) => Math.max(0, Math.min(1, x));
export const smooth = (x: number) => {
  const p = clamp(x);
  return p * p * (3 - 2 * p);
};
export const fract = (x: number) => x - Math.floor(x);
export const seed = (i: number) =>
  fract(Math.sin(i * 127.1 + 311.7) * 43758.5453);
export const place = ([x, y]: Point): Point => [x * W, y * H];

export const project = (
  [x, y, z]: Vec3,
  focal = 410,
): [number, number, number] => {
  const scale = focal / Math.max(30, focal + z);
  return [W / 2 + x * scale, H / 2 + y * scale, scale];
};

export function path(
  ctx: CanvasRenderingContext2D,
  points: Point[],
  color: string,
  width = 1,
) {
  if (points.length < 2) return;
  ctx.beginPath();
  ctx.moveTo(...points[0]);
  for (const p of points.slice(1)) ctx.lineTo(...p);
  ctx.strokeStyle = color;
  ctx.lineWidth = width;
  ctx.stroke();
}

export function dot(
  ctx: CanvasRenderingContext2D,
  x: number,
  y: number,
  r: number,
  color: string,
) {
  ctx.fillStyle = color;
  ctx.beginPath();
  ctx.arc(x, y, r, 0, Math.PI * 2);
  ctx.fill();
}

export function text(
  ctx: CanvasRenderingContext2D,
  value: string,
  x: number,
  y: number,
  color = "#fff0d8",
  size = 12,
) {
  ctx.font = `600 ${size}px Helvetica Neue, Arial, sans-serif`;
  ctx.textAlign = "center";
  ctx.fillStyle = color;
  ctx.fillText(value, x, y);
}

export function arrow(
  ctx: CanvasRenderingContext2D,
  a: Point,
  b: Point,
  color: string,
  width = 1,
) {
  path(ctx, [a, b], color, width);
  const angle = Math.atan2(b[1] - a[1], b[0] - a[0]);
  path(
    ctx,
    [
      [b[0] - 8 * Math.cos(angle - 0.52), b[1] - 8 * Math.sin(angle - 0.52)],
      b,
      [b[0] - 8 * Math.cos(angle + 0.52), b[1] - 8 * Math.sin(angle + 0.52)],
    ],
    color,
    width,
  );
}

export function shade(
  ctx: CanvasRenderingContext2D,
  x: number,
  y: number,
  r: number,
  opacity = 0.65,
) {
  const g = ctx.createRadialGradient(x, y, r * 0.15, x, y, r);
  g.addColorStop(0, `rgba(8,7,11,${opacity})`);
  g.addColorStop(1, "rgba(8,7,11,0)");
  ctx.fillStyle = g;
  ctx.fillRect(x - r, y - r, 2 * r, 2 * r);
}

export function drawLayer(
  { ctx, progress, seconds, accent }: GraphicsFrame,
  layer: DiagramLayer,
) {
  const color = layer.color ?? accent;
  switch (layer.type) {
    case "feature":
      drawFeature(
        { ctx, progress, seconds, accent, alpha: 1, animation: {} },
        layer,
      );
      return;
    case "curve":
    case "chart": {
      const points = layer.points.map(place);
      const n = Math.min(
        points.length,
        Math.max(1, 1 + Math.floor(progress * points.length)),
      );
      if (layer.type === "chart" && points.length) {
        const baseline = Math.max(...points.map((p) => p[1])) + 18;
        path(
          ctx,
          [
            [points[0][0], baseline],
            [points.at(-1)![0], baseline],
          ],
          "#c3b9af66",
        );
      }
      path(
        ctx,
        points.slice(0, n),
        color,
        layer.type === "curve" ? (layer.width ?? 1.5) : 2,
      );
      return;
    }
    case "map": {
      layer.paths.forEach((points, i) => {
        ctx.globalAlpha = clamp(
          progress * 2 - i / Math.max(1, layer.paths.length),
        );
        path(ctx, points.map(place), color, 1.4);
      });
      return;
    }
    case "orbit": {
      const [x, y] = place(layer.center);
      const [a, b] = layer.radius;
      ctx.beginPath();
      ctx.ellipse(x, y, a * W, b * H, 0, 0, 2 * Math.PI);
      ctx.strokeStyle = color;
      ctx.lineWidth = 0.8;
      ctx.stroke();
      const t = (seconds * 2 * Math.PI) / layer.period;
      dot(ctx, x + Math.cos(t) * a * W, y + Math.sin(t) * b * H, 3, color);
      return;
    }
    case "timeline": {
      path(
        ctx,
        [
          [74, H * 0.58],
          [466, H * 0.58],
        ],
        "#bba8a477",
      );
      for (const m of layer.markers) {
        const x = 74 + m.at * 392;
        dot(ctx, x, H * 0.58, progress >= m.at ? 3 : 1.4, color);
        text(ctx, m.label, x, H * 0.58 + 23);
      }
      return;
    }
    case "label":
      text(ctx, layer.text, ...place(layer.position), color);
      return;
    case "particles": {
      for (let i = 0; i < (layer.count ?? 40); i++) {
        const z = fract(seed(i + 100) - seconds * (layer.speed ?? 0.15)) * 600;
        const [x, y, scale] = project([
          (seed(i) - 0.5) * 950,
          (seed(i + 45) - 0.5) * 1200,
          z,
        ]);
        ctx.globalAlpha = 0.15 + 0.55 * (1 - z / 600);
        dot(ctx, x, y, Math.max(0.4, 1.7 * scale), color);
      }
      return;
    }
    case "object3d": {
      const a = seconds * (layer.speed ?? 1);
      const vertices = layer.vertices.map(([x, y, z]): Point => {
        const [u, v] = project([
          x * Math.cos(a) + z * Math.sin(a),
          y,
          z * Math.cos(a) - x * Math.sin(a),
        ]);
        return [u, v];
      });
      for (const [i, j] of layer.edges)
        if (vertices[i] && vertices[j])
          path(ctx, [vertices[i], vertices[j]], color, 1.4);
    }
  }
}
