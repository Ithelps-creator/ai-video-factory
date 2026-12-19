import {
  arrow,
  clamp,
  dot,
  fract,
  H,
  path,
  seed,
  smooth,
  text,
  W,
  type GraphicsFrame,
  type Point,
  type Vec3,
} from "./core";

const ice = "#83d8eb",
  amber = "#f4b77a",
  white = "#eff6f7",
  ink = "#081622";
const sub = (a: Vec3, b: Vec3): Vec3 => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
const cross = (a: Vec3, b: Vec3): Vec3 => [
  a[1] * b[2] - a[2] * b[1],
  a[2] * b[0] - a[0] * b[2],
  a[0] * b[1] - a[1] * b[0],
];
const scalar = (a: Vec3, b: Vec3) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const norm = (a: Vec3): Vec3 => {
  const d = Math.hypot(...a);
  return [a[0] / d, a[1] / d, a[2] / d];
};
type Face = { vertices: Vec3[]; color: string };
const tube = (stations: number[][], y: number, z: number): Face[] => {
  const faces: Face[] = [];
  const at = ([x, r]: number[], a: number): Vec3 => [
    x,
    y + Math.cos(a) * r,
    z + Math.sin(a) * r,
  ];
  for (let j = 0; j < stations.length - 1; j++)
    for (let i = 0; i < 18; i++) {
      const a = (i * Math.PI) / 9,
        b = ((i + 1) * Math.PI) / 9;
      const k = Math.round(103 + 132 * (0.5 + 0.5 * Math.cos(a - 0.7)));
      faces.push({
        vertices: [
          at(stations[j], a),
          at(stations[j + 1], a),
          at(stations[j + 1], b),
          at(stations[j], b),
        ],
        color: `rgb(${k},${k + 4},${Math.min(255, k + 10)})`,
      });
    }
  return faces;
};
const aircraft: Face[] = tube(
  [
    [-4.7, 0.08],
    [-3.8, 0.43],
    [-2.8, 0.66],
    [2.8, 0.66],
    [3.9, 0.56],
    [4.65, 0.28],
    [4.94, 0.03],
  ],
  0,
  0,
);
for (const s of [-1, 1]) {
  aircraft.push(
    {
      vertices: [
        [1.45, -0.18, 0.47 * s],
        [-1.15, -0.12, 5.1 * s],
        [-1.91, -0.13, 5.12 * s],
        [-1.48, -0.27, 0.51 * s],
      ],
      color: s > 0 ? "#d4e2e8" : "#9eb0bb",
    },
    {
      vertices: [
        [-1.15, -0.12, 5.1 * s],
        [-1.45, 0.47, 5.08 * s],
        [-1.9, 0.39, 5.09 * s],
        [-1.91, -0.13, 5.12 * s],
      ],
      color: "#83b1c7",
    },
    {
      vertices: [
        [-2.75, 0.07, 0.26 * s],
        [-4.04, 0.23, 2.23 * s],
        [-4.51, 0.21, 2.2 * s],
        [-4.42, 0.03, 0.29 * s],
      ],
      color: "#bacbd5",
    },
    ...tube(
      [
        [-0.56, 0.32],
        [-0.34, 0.45],
        [0.77, 0.45],
        [1.01, 0.35],
      ],
      -0.53,
      1.93 * s,
    ),
  );
  for (let i = 0; i < 20; i++) {
    const x = -2.65 + i * 0.291;
    aircraft.push({
      vertices: [
        [x, 0.25, 0.616 * s],
        [x + 0.12, 0.25, 0.616 * s],
        [x + 0.12, 0.1, 0.654 * s],
        [x, 0.1, 0.654 * s],
      ],
      color: "#243846",
    });
  }
  aircraft.push({
    vertices: [
      [3.36, 0.41, 0.46 * s],
      [3.57, 0.44, 0.39 * s],
      [4.1, 0.31, 0.39 * s],
      [3.97, 0.23, 0.49 * s],
    ],
    color: "#284451",
  });
}
aircraft.push({
  vertices: [
    [-2.54, 0.32, 0],
    [-3.93, 1.94, 0],
    [-4.46, 1.74, 0],
    [-4.22, 0.21, 0],
  ],
  color: "#6089a5",
});

const polygon = (
  ctx: CanvasRenderingContext2D,
  pts: Point[],
  color: string | CanvasGradient,
) => {
  ctx.beginPath();
  ctx.moveTo(...pts[0]);
  pts.slice(1).forEach((p) => ctx.lineTo(...p));
  ctx.closePath();
  ctx.fillStyle = color;
  ctx.fill();
};

function flight(f: GraphicsFrame, climb: boolean) {
  const { ctx, seconds, progress: p } = f;
  const rotation = smooth((p - 0.21) / 0.51);
  const distance = climb ? 26 + 42 * p : 38 * p * p;
  const altitude = climb
    ? 5 + 8 * p
    : 0.94 + 6 * Math.pow(clamp((p - 0.39) / 0.61), 1.6);
  const bank = climb ? 0.11 * Math.sin(0.7 + p) : 0;
  const tilt = climb ? 0.14 : 0.19 * rotation;
  const target: Vec3 = [distance + 1.0, altitude - 0.1, 0];
  const cam: Vec3 = climb
    ? [distance + 10, altitude + 5, 15]
    : [distance + 7 + p * 2, 3.45 + 2.35 * p, 15.6];
  const forward = norm(sub(target, cam)),
    right = norm(cross(forward, [0, 1, 0])),
    up = cross(right, forward);
  const focal = 625;
  const project = (v: Vec3): [number, number, number] => {
    const d = sub(v, cam),
      depth = scalar(d, forward),
      k = focal / Math.max(0.35, depth);
    return [270 + scalar(d, right) * k, 454 - scalar(d, up) * k, depth];
  };
  const sky = ctx.createLinearGradient(0, 30, 0, 795);
  sky.addColorStop(0, "#0d2945");
  sky.addColorStop(0.43, "#407997");
  sky.addColorStop(0.67, "#d8a683");
  sky.addColorStop(1, "#a97d64");
  ctx.fillStyle = sky;
  ctx.fillRect(0, 0, W, H);
  const glow = ctx.createRadialGradient(108, 500, 0, 108, 500, 290);
  glow.addColorStop(0, "#ffd08d91");
  glow.addColorStop(1, "#ffd08d00");
  ctx.fillStyle = glow;
  ctx.fillRect(0, 120, W, 620);
  for (let j = 0; j < 30; j++) {
    const y = 155 + 300 * seed(j + 140),
      x = fract(seed(j) + seconds * (0.01 + 0.013 * seed(j + 20))) * 760 - 110;
    ctx.save();
    ctx.translate(x, y);
    ctx.scale(1, 0.1 + 0.14 * seed(j + 40));
    const g = ctx.createRadialGradient(0, 0, 5, 0, 0, 72 + 64 * seed(j + 80));
    g.addColorStop(0, j % 3 === 0 ? "#fcddad70" : "#dee8eb58");
    g.addColorStop(1, "#d9e8ef00");
    ctx.fillStyle = g;
    ctx.fillRect(-140, -140, 280, 280);
    ctx.restore();
  }
  if (!climb) {
    const horizon =
      454 + (focal * forward[1]) / Math.hypot(forward[0], forward[2]);
    const ground = ctx.createLinearGradient(0, horizon, 0, H);
    ground.addColorStop(0, "#a89980");
    ground.addColorStop(0.25, "#626f63");
    ground.addColorStop(1, "#233a39");
    ctx.fillStyle = ground;
    ctx.fillRect(0, horizon, W, H - horizon);
    const strip = (
      x1: number,
      x2: number,
      z1: number,
      z2: number,
      y: number,
      color: string,
    ) => {
      const pts: Vec3[] = [
        [x1, y, z1],
        [x2, y, z1],
        [x2, y, z2],
        [x1, y, z2],
      ];
      const pp = pts.map(project);
      if (pp.every((v) => v[2] > 0.75))
        polygon(
          ctx,
          pp.map(([x, y]): Point => [x, y]),
          color,
        );
    };
    // Small world-space strips keep the runway off the near plane.
    for (let j = -35; j < Math.ceil((distance + 16) / 4); j++) {
      const x = j * 4;
      strip(x, x + 4.06, -4.65, 4.65, 0, "#313941");
      for (const z of [-4.38, 4.38])
        strip(x, x + 4.05, z - 0.036, z + 0.036, 0.015, "#cbd4cd");
      if (j % 2 === 0) strip(x, x + 2.8, -0.13, 0.13, 0.019, "#e4dfcd");
    }
    const shadow = Array.from({ length: 32 }, (_, i): Point => {
      const angle = (i * Math.PI) / 16;
      const [x, y] = project([
        distance + 0.84 * altitude + 4.4 * Math.cos(angle),
        0.021,
        -0.19 * altitude + 3.0 * Math.sin(angle),
      ]);
      return [x, y];
    });
    ctx.save();
    ctx.filter = `blur(${0.8 + altitude * 0.66}px)`;
    polygon(ctx, shadow, `rgba(8,13,16,${0.6 / (1 + altitude * 0.24)})`);
    ctx.restore();
  }
  const model = ([x, y, z]: Vec3): Vec3 => {
    const yy = y * Math.cos(bank) - z * Math.sin(bank),
      zz = z * Math.cos(bank) + y * Math.sin(bank);
    return [
      distance + x * Math.cos(tilt) - yy * Math.sin(tilt),
      altitude + x * Math.sin(tilt) + yy * Math.cos(tilt),
      zz,
    ];
  };
  const gear: Face[] = [];
  if (!climb && p < 0.87)
    for (const [x, z] of [
      [-1, 1],
      [-1, -1],
      [3.3, 0],
    ]) {
      const ext = 1 - 0.75 * smooth((p - 0.64) / 0.24);
      gear.push(
        ...tube(
          [
            [x - 0.18, 0.19],
            [x + 0.17, 0.19],
          ],
          -0.79 * ext,
          z,
        ),
        {
          vertices: [
            [x - 0.08, -0.26, z],
            [x + 0.08, -0.26, z],
            [x + 0.08, -0.77 * ext, z],
            [x - 0.08, -0.77 * ext, z],
          ],
          color: "#29363c",
        },
      );
    }
  [...aircraft, ...gear]
    .map((face) => {
      const pp = face.vertices.map((v) => project(model(v)));
      return {
        pp,
        color: face.color,
        d: pp.reduce((a, b) => a + b[2], 0) / pp.length,
      };
    })
    .sort((a, b) => b.d - a.d)
    .forEach(({ pp, color }) =>
      polygon(
        ctx,
        pp.map(([x, y]): Point => [x, y]),
        color,
      ),
    );
  if (climb) {
    for (let j = 0; j < 5; j++) {
      const pts = Array.from({ length: 42 }, (_, i): Point => {
        const q = i / 41;
        const [x, y] = project([
          distance - 1 - q * 20,
          altitude - 0.04 - q * (3 + j * 0.69),
          -4 + j * 2,
        ]);
        return [x, y];
      });
      path(ctx, pts, "#d1eff17f", 1);
      dot(
        ctx,
        ...pts[Math.floor(fract(seconds * 0.8 + j * 0.17) * 41)],
        2,
        ice,
      );
    }
    text(ctx, "DOWNWASH  /  SCHEMATIC", 270, 665, "#e4f4ef", 12);
  }
}

const headings: Record<string, [string, string]> = {
  flow: ["01  /  THE WING", "Airflow around a wing"],
  pressure: ["02  /  PRESSURE", "Pressure differs across the wing"],
  force: ["03  /  NET FORCE", "Pressure forces add up"],
  myth: ["04  /  THE MYTH", "Air parcels needn’t reunite"],
  downwash: ["05  /  DOWNWASH", "The wake turns downward"],
  unify: ["06  /  SAME INTERACTION", "Force on wing, momentum in air"],
  angle: ["07  /  ANGLE OF ATTACK", "Chord vs. incoming airflow"],
  stall: ["08  /  STALL", "Flow separates at high angle"],
};
const field = (ctx: CanvasRenderingContext2D) => {
  const g = ctx.createLinearGradient(0, 0, 540, 960);
  g.addColorStop(0, "#102d44");
  g.addColorStop(0.56, ink);
  g.addColorStop(1, "#0a192a");
  ctx.fillStyle = g;
  ctx.fillRect(0, 0, W, H);
  ctx.strokeStyle = "#749cb31c";
  ctx.lineWidth = 0.6;
  ctx.beginPath();
  for (let x = 18; x < W; x += 25) {
    ctx.moveTo(x, 280);
    ctx.lineTo(x, 695);
  }
  for (let y = 280; y < 696; y += 25) {
    ctx.moveTo(18, y);
    ctx.lineTo(522, y);
  }
  ctx.stroke();
};
function diagram(f: GraphicsFrame, mode: string) {
  const { ctx, progress: p, seconds } = f;
  field(ctx);
  const [eyebrow, title] = headings[mode];
  text(ctx, eyebrow, 270, 197, amber, 14);
  text(ctx, title, 270, 231, white, 22);
  text(ctx, "SCHEMATIC  ·  QUALITATIVE", 270, 686, "#a9c2cc", 11);
  const cy = 472;
  const angle =
    mode === "angle"
      ? 0.03 + smooth(p) * 0.23
      : mode === "stall"
        ? 0.2 + 0.3 * smooth(p)
        : 0.07;
  const xy = (u: number, v: number): Point => [
    270 + (u - 270) * Math.cos(angle) - v * Math.sin(angle),
    cy + (u - 270) * Math.sin(angle) + v * Math.cos(angle),
  ];
  if (mode === "pressure") {
    for (const [y, c] of [
      [cy - 61, "#4abddd62"],
      [cy + 55, "#e78b4a62"],
    ] as const) {
      const g = ctx.createRadialGradient(265, y, 7, 265, y, 138);
      g.addColorStop(0, c);
      g.addColorStop(1, "#0000");
      ctx.fillStyle = g;
      ctx.fillRect(95, y - 120, 350, 240);
    }
  }
  for (let j = 0; j < 8; j++) {
    const lane = (j - 3.5) * 31;
    const points = Array.from({ length: 110 }, (_, i): Point => {
      const x = 29 + i * 4.45,
        q = (x - 29) / 486;
      const push = (lane > 0 ? 18 : -39) * Math.exp(-(((x - 255) / 100) ** 2));
      const wake = mode === "downwash" || mode === "unify" ? 73 : 32;
      const separation =
        mode === "stall" && lane < 0
          ? smooth(p * 1.7) *
            smooth((x - 261) / 80) *
            (Math.sin(q * 28 - seconds * 5 + j) * 19 - 24)
          : 0;
      return [
        x,
        cy + lane + push + wake * smooth((x - 326) / 184) + separation,
      ];
    });
    path(ctx, points, j < 4 ? "#73cde36c" : "#a1c2d264", 1);
    const rate =
      mode === "myth" ? (j < 4 ? 0.72 : 0.39) : 0.41 + 0.09 * (j < 4 ? 1 : 0);
    for (let k = 0; k < 3; k++) {
      const i = Math.floor(
        fract(seconds * rate + k / 3 + (mode === "myth" ? 0.03 : j * 0.044)) *
          108,
      );
      path(
        ctx,
        points.slice(Math.max(0, i - 5), i + 1),
        j < 4 ? ice : "#d4e9ed",
        1.5,
      );
      dot(ctx, ...points[i], mode === "myth" ? 3 : 1.9, j < 4 ? ice : amber);
    }
  }
  const top: Point[] = [],
    bottom: Point[] = [];
  for (let i = 0; i <= 60; i++) {
    const u = i / 60,
      x = 139 + 261 * u,
      thick = 24 * Math.sqrt(u) * (1 - u) * 2.6;
    top.push(xy(x, -thick - 10 * Math.sin(Math.PI * u)));
    bottom.push(xy(x, thick * 0.58 - 5 * Math.sin(Math.PI * u)));
  }
  const metal = ctx.createLinearGradient(160, cy - 50, 160, cy + 24);
  metal.addColorStop(0, "#c8e3e8");
  metal.addColorStop(1, "#52788e");
  polygon(ctx, [...top, ...bottom.reverse()], metal);
  path(ctx, top, "#e8faf5", 1.1);
  if (mode === "pressure" || mode === "force") {
    for (let j = 0; j < 7; j++) {
      const x = 165 + j * 30;
      arrow(ctx, [x, cy + 65], [x, cy + 24], amber, 1.7);
      arrow(ctx, [x, cy - 64], [x, cy - 45], ice, 1.1);
    }
    if (mode === "pressure") {
      text(ctx, "LOWER PRESSURE", 270, cy - 102, ice, 13);
      text(ctx, "HIGHER PRESSURE", 270, cy + 108, amber, 13);
    }
  }
  if (mode === "force" || mode === "unify") {
    const extent = 118 + 42 * smooth(p);
    arrow(ctx, [271, cy - 4], [271, cy - extent], amber, 4);
    text(ctx, "LIFT", 271, cy - extent - 18, amber, 17);
  }
  if (mode === "downwash" || mode === "unify") {
    arrow(ctx, [406, cy + 40], [484, cy + 111], ice, 3);
    text(ctx, "DOWNWASH", 443, cy + 144, ice, 13);
  }
  if (mode === "angle" || mode === "stall") {
    ctx.setLineDash([5, 5]);
    path(
      ctx,
      [
        [107, cy],
        [431, cy],
      ],
      ice,
      1.4,
    );
    path(ctx, [xy(112, 0), xy(445, 0)], amber, 1.7);
    ctx.setLineDash([]);
    ctx.beginPath();
    ctx.arc(270, cy, 139, 0, angle);
    ctx.strokeStyle = amber;
    ctx.lineWidth = 2.5;
    ctx.stroke();
    text(ctx, "RELATIVE WIND", 146, cy + 133, ice, 13);
    text(ctx, "CHORD LINE", 404, cy + 133, amber, 13);
  }
}
export const aviationEffects: Record<string, (f: GraphicsFrame) => void> = {
  "aviation-takeoff": (f) => flight(f, false),
  "aviation-climb": (f) => flight(f, true),
  ...Object.fromEntries(
    Object.keys(headings).map((mode) => [
      `aviation-${mode}`,
      (f: GraphicsFrame) => diagram(f, mode),
    ]),
  ),
};
