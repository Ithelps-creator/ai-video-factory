import {
  arrow,
  dot,
  fract,
  H,
  path,
  place,
  project,
  seed,
  shade,
  smooth,
  text,
  W,
  type GraphicsFrame,
  type Point,
} from "./core";

const tau = Math.PI * 2;
const white = "#fff0dc";
const dim = "#e1c4af66";
type Effect = (frame: GraphicsFrame) => void;

const center = (f: GraphicsFrame): Point =>
  place(f.animation.placement ?? [0.5, 0.47]);
const label = (f: GraphicsFrame, i: number, x: number, y: number) => {
  const value = f.animation.labels?.[i];
  if (value) text(f.ctx, value, x, y, "#f5deca", 14);
};

function watch(
  f: GraphicsFrame,
  x: number,
  y: number,
  r: number,
  angle: number,
  captionIndex: number,
) {
  const { ctx, accent } = f;
  ctx.fillStyle = "#100d12ed";
  ctx.strokeStyle = "#e9c0a389";
  ctx.lineWidth = 1.3;
  ctx.beginPath();
  ctx.arc(x, y, r, 0, tau);
  ctx.fill();
  ctx.stroke();
  for (let i = 0; i < 60; i++) {
    const a = (i * tau) / 60;
    const len = i % 5 === 0 ? 6 : 2;
    path(
      ctx,
      [
        [x + Math.cos(a) * (r - len - 3), y + Math.sin(a) * (r - len - 3)],
        [x + Math.cos(a) * (r - 3), y + Math.sin(a) * (r - 3)],
      ],
      i % 5 === 0 ? "#ffe3b5a8" : "#ffe3b544",
      1,
    );
  }
  path(
    ctx,
    [
      [x, y],
      [x + Math.cos(angle) * r * 0.76, y + Math.sin(angle) * r * 0.76],
    ],
    accent,
    2,
  );
  path(
    ctx,
    [
      [x, y],
      [x - r * 0.16, y + r * 0.38],
    ],
    white,
    2,
  );
  dot(ctx, x, y, 3, accent);
  label(f, captionIndex, x, y + r + 24);
}

function wave(f: GraphicsFrame, x: number, y: number, red: boolean) {
  const { ctx, seconds, progress } = f;
  const cycles = red ? 5 - progress * 3.7 : 3.7 - progress * 1.3;
  const gain = red ? 1 - 0.63 * progress : 0.9;
  const color = red
    ? `rgba(255,${Math.round(178 - 122 * progress)},${Math.round(123 - 82 * progress)},${gain})`
    : f.accent;
  shade(ctx, x, y, 238, 0.89);
  path(
    ctx,
    [
      [x - 180, y],
      [x + 180, y],
    ],
    dim,
    1,
  );
  const points = Array.from({ length: 101 }, (_, i): Point => {
    const u = i / 100;
    return [
      x - 180 + u * 360,
      y +
        Math.sin(tau * (cycles * u - seconds * 1.35)) *
          30 *
          Math.sin(Math.PI * u) ** 0.45,
    ];
  });
  path(ctx, points, color, 2.7);
  path(
    ctx,
    [
      [x - 180, y - 47],
      [x - 180, y + 47],
    ],
    dim,
    1,
  );
  label(f, 0, x, y + 76);
  label(f, 1, x, y + 96);
}

const stretch: Effect = (f) => {
  const { ctx, progress, seconds, accent } = f;
  const [x, y] = center(f);
  const k = smooth(progress);
  const strength = f.animation.strength ?? 1;
  shade(ctx, x, y, 193, 0.54);
  for (let j = 0; j < 28; j++) {
    const width = (seed(j) - 0.5) * (160 - 100 * k);
    const length = (67 + seed(j + 64) * 151) * (1 + k * 0.65 * strength);
    const sway = (seed(j + 44) - 0.5) * (46 - 34 * k);
    const points = Array.from({ length: 29 }, (_, i): Point => {
      const u = i / 28 - 0.5;
      return [
        x + width + sway * Math.cos(u * 4 + seconds * 0.9),
        y + u * length * 2,
      ];
    });
    ctx.globalAlpha = 0.27 + seed(j + 99) * 0.49;
    path(ctx, points, j % 7 === 0 ? white : accent, 0.55 + seed(j) * 1.25);
    const head =
      points[
        Math.floor(
          fract(seconds * (0.32 + 0.13 * seed(j + 10)) + seed(j + 13)) * 28,
        )
      ];
    dot(ctx, ...head, j % 4 === 0 ? 2.8 : 1.42, white);
  }
};

const cone: Effect = (f) => {
  const { ctx, progress, seconds, accent } = f;
  const [x, y] = center(f);
  shade(ctx, x, y, 240, 0.91);
  const y0 = y + 112;
  const tilt = 0.12 + 0.75 * smooth(progress);
  for (let row = 0; row < 4; row++) {
    const yy = y0 - row * 75;
    const xx = x + 82 - row * 53;
    ctx.globalAlpha = 0.35 + row * 0.18;
    arrow(ctx, [xx, yy], [xx - 95 * tilt - 32, yy - 53], accent, 2);
    arrow(ctx, [xx, yy], [xx + 53 - 136 * tilt, yy - 53], white, 1.45);
    const u = fract(seconds * 0.95 + row * 0.22);
    dot(ctx, xx + (-95 * tilt - 32) * u, yy - 53 * u, 2.8, accent);
    dot(ctx, xx + (53 - 136 * tilt) * u, yy - 53 * u, 2.4, white);
  }
  ctx.globalAlpha = 1;
  label(f, 0, x - 122, y + 150);
  label(f, 1, x + 122, y + 150);
};

const curvature: Effect = (f) => {
  const { ctx, seconds, progress } = f;
  const x = 270,
    y = 555;
  for (let a = -5; a <= 5; a++) {
    const pts = Array.from({ length: 56 }, (_, i): Point => {
      const xx = -221 + i * 8;
      const yy =
        a * 14 +
        32 *
          Math.exp(-(xx * xx + a * a * 970) / 13600) *
          (1 + smooth(progress) * 0.85);
      return [x + xx, y + yy];
    });
    ctx.globalAlpha = (1 - Math.abs(a) / 7) * 0.47 * smooth(progress * 4);
    path(ctx, pts, "#e0b69b", 0.7);
    if (a % 2 === 0)
      dot(
        ctx,
        ...pts[Math.floor(fract(seconds * 0.27 + seed(a + 11)) * 55)],
        2.25,
        f.accent,
      );
  }
};

export const effects: Record<string, Effect> = {
  lensing(f) {
    const { ctx, seconds, accent, progress } = f;
    // Model-derived ray-traced plate carries the actual star lensing.
    const alpha = smooth(progress * 3) * smooth((1 - progress) * 5);
    ctx.globalAlpha = alpha * 0.55;
    for (let k = 0; k < 3; k++) {
      const pts = Array.from({ length: 42 }, (_, i): Point => {
        const q = (i / 41 - 0.5) * 4.4 + 0.95;
        const radius = 119 + k * 19;
        return [251 + Math.cos(q) * radius, 450 + Math.sin(q) * radius];
      });
      path(ctx, pts, dim, 0.85);
      dot(
        ctx,
        ...pts[Math.floor(fract(seconds * 0.28 + k * 0.17) * 41)],
        2,
        accent,
      );
    }
  },
  flight(f) {
    const { ctx, seconds, accent } = f;
    // Project rotating debris in front of the background; it passes the subject at several depths.
    for (let i = 0; i < 35; i++) {
      const z =
        550 -
        650 * fract(seed(i + 50) + seconds * (0.24 + 0.26 * seed(i + 61)));
      const angle = seed(i) * tau + seconds * 0.2;
      const rad = 135 + seed(i + 17) * 225;
      const [x, y, k] = project([
        Math.cos(angle) * rad,
        Math.sin(angle) * rad * 0.81,
        z,
      ]);
      ctx.globalAlpha = 0.3 * (1 - z / 620);
      path(
        ctx,
        [
          [x, y],
          [x + (x - W / 2) * 0.03 * k, y + (y - H / 2) * 0.03 * k],
        ],
        accent,
        0.8 * k,
      );
    }
  },
  accretion: () => undefined, // The ray tracer moves and shears the emitting matter.
  inflow(f) {
    const { ctx, seconds, accent } = f;
    for (let j = 0; j < 30; j++) {
      const p = fract(seed(j) + seconds * (0.14 + 0.09 * seed(j + 7)));
      const angle = seed(j + 20) * tau + 3.7 * p;
      const r = 265 - 174 * p;
      const x = 249 + r * Math.cos(angle),
        y = 516 + 0.31 * r * Math.sin(angle);
      if (Math.hypot(x - 255, y - 454) < 100 && Math.sin(angle) < 0) continue;
      ctx.globalAlpha = 0.4 * Math.sin(Math.PI * p);
      path(
        ctx,
        [
          [x, y],
          [x + 9 * Math.sin(angle), y - 4 * Math.cos(angle)],
        ],
        accent,
        1.2,
      );
    }
  },
  curvature,
  clock(f) {
    const [x, y] = center(f);
    shade(f.ctx, x, y, 144, 0.5);
    watch(
      f,
      x,
      y,
      55 * (f.animation.scale ?? 1) + 24,
      -Math.PI / 2 + f.seconds * 1.72,
      0,
    );
  },
  comparison(f) {
    const [x, y] = center(f);
    shade(f.ctx, x, y, 240, 0.91);
    watch(f, x - 108, y, 56, -Math.PI / 2 + f.seconds * 2.25, 0);
    watch(
      f,
      x + 108,
      y,
      56,
      -Math.PI / 2 + 1.58 * Math.log1p(f.seconds * 1.08),
      1,
    );
  },
  transmission(f) {
    const [x, y] = center(f);
    for (let i = 0; i < 4; i++) {
      const p = fract(f.seconds * 0.85 + i * 0.25);
      f.ctx.globalAlpha = 0.44 * (1 - p);
      f.ctx.beginPath();
      f.ctx.arc(x, y, 20 + 95 * p, 2.82, 4.42);
      f.ctx.lineWidth = 1.7;
      f.ctx.strokeStyle = f.accent;
      f.ctx.stroke();
    }
  },
  receiver(f) {
    const [x, y] = center(f);
    for (let i = 0; i < 5; i++) {
      const p = fract(f.seconds * 0.72 + i * 0.2);
      const r = 96 + 156 * p;
      f.ctx.globalAlpha = 0.47 * Math.sin(Math.PI * p);
      f.ctx.beginPath();
      f.ctx.arc(x + 65 * (1 - p), y + 117 * p, r, 3.57, 4.95);
      f.ctx.lineWidth = 1.45;
      f.ctx.strokeStyle = f.accent;
      f.ctx.stroke();
    }
  },
  redshift(f) {
    const [x, y] = center(f);
    wave(f, x, y, true);
  },
  tidal(f) {
    const [x, y] = center(f);
    const k = smooth(f.progress * 1.3);
    shade(f.ctx, x, y, 205, 0.49);
    for (const sign of [-1, 1]) {
      const xx = x + sign * 115;
      arrow(f.ctx, [xx, y - 112], [xx, y - 112 + 20 + 39 * k], white, 1.4);
      arrow(f.ctx, [xx, y + 27], [xx, y + 27 + 42 + 92 * k], f.accent, 2.3);
    }
    label(f, 0, x, y - 132);
    label(f, 1, x, y + 192);
  },
  stretch,
  horizon(f) {
    const { ctx, seconds, progress, accent } = f;
    const [x, y] = center(f);
    shade(ctx, x, y, 172, 0.72);
    ctx.setLineDash([5, 7]);
    path(
      ctx,
      [
        [x - 179, y],
        [x + 179, y],
      ],
      "#ffd6a899",
      1.25,
    );
    ctx.setLineDash([]);
    const p = smooth(progress);
    const loc: [number, number] = [x + 19 - 43 * p, y - 110 + 211 * p];
    for (let i = 6; i >= 1; i--) {
      const q = smooth(progress - i * 0.021);
      dot(
        ctx,
        x + 19 - 43 * q,
        y - 110 + 211 * q,
        2 + i * 0.14,
        `rgba(240,170,105,${0.36 - i * 0.046})`,
      );
    }
    dot(ctx, ...loc, 4, white);
    const shine = 0.36 + 0.23 * Math.sin(seconds * 6);
    ctx.globalAlpha = shine;
    dot(ctx, ...loc, 8, accent);
    ctx.globalAlpha = 1;
    label(f, 0, x, y + 24);
    label(f, 1, x, y + 141);
  },
  "light-cone": cone,
  converge(f) {
    const { ctx, seconds, progress, accent } = f;
    const [x, y] = center(f);
    shade(ctx, x, y, 240, 0.64);
    for (let i = 0; i < 21; i++) {
      const angle = (i * tau) / 21 + seed(i) * 0.11;
      const points = Array.from({ length: 26 }, (_, k): Point => {
        const p = k / 25;
        const r = (1 - p) * (94 + 128 * seed(i + 80));
        return [
          x + r * Math.cos(angle + p * 0.85),
          y + r * Math.sin(angle + p * 0.85),
        ];
      });
      ctx.globalAlpha = 0.36 * Math.sin(progress * Math.PI * 0.84);
      path(ctx, points, accent, 0.9);
      const p = fract(seconds * (0.35 + seed(i) * 0.1) + seed(i + 50));
      dot(ctx, ...points[Math.floor(p * 25)], 1.8, white);
    }
    ctx.globalAlpha = 1;
    label(f, 0, x, y + 151);
  },
  recede(f) {
    const { ctx, progress, seconds } = f;
    const [x, y] = center(f);
    for (let i = 0; i < 33; i++) {
      const p = fract(seed(i + 36) + seconds * 0.16);
      const a = seed(i) * tau;
      const r = (82 + 230 * seed(i + 20)) * (1 - 0.38 * p);
      ctx.globalAlpha = 0.43 * (1 - smooth(progress)) * Math.sin(p * Math.PI);
      dot(
        ctx,
        x + r * Math.cos(a),
        y + r * Math.sin(a),
        0.9 + seed(i + 16),
        white,
      );
    }
  },
};
