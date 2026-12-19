import { drawHumanToSwine } from "./character-transform";
import { drawDogRecognition } from "./dog-recognition";
import { drawDrinkAndSleep } from "./drink-and-sleep";
import {
  arrow,
  clamp,
  dot,
  fract,
  H,
  path,
  place,
  seed,
  smooth,
  text,
  W,
  type GraphicsFrame,
  type Point,
} from "./core";

export type ProcessStream = {
  path: [Point, Point, Point];
  count: number;
  spread: Point;
  radii: Point;
  timing: Point;
  color: string;
  repeat: boolean;
  transformAt?: number;
  startVisible?: boolean;
  construction?: "arches" | "pipe" | "buried" | "stone-lined" | "open-masonry" | "valley-pipe";
  form?: "parcel" | "droplet" | "airflow";
  colorEnd?: string;
  cooling?: { at: number };
  pressureArrows?: boolean;
};

type ProcessLabel = { position: Point; text: string; target?: Point; at?: number };

type MaterialProcess = {
  streams: ProcessStream[];
  labels?: ProcessLabel[];
  boundary?: number;
  nuclei?: boolean;
  terrainLight?: Point;
  flowRelease?: { at: number };
  bridgeTrace?: { at: number };
  pressureTrace?: { at: number };
  grade?: { at: number };
  cloudBank?: Point;
  cutaway?: { timing: Point };
  routeFill?: { cue: string };
} & (
  { setting: "terrain" | "surface" | "sky" | "macro" | "channel" | "water-route" |
    "droplet-comparison" } |
  { setting: "cooling"; cooling: { at: number } }
);

type OpticalProcess = {
  setting: "optics";
  target: { material: "droplets" | "mirror" | "water-surface" | "glass-slab" | "converging-lens" | "optical-fiber";
    position: Point; revealRadius?: number }
    | { material: "diverging-lens"; position: Point; virtualFocusX: number; revealRadius?: never };
  interfaceAction?: "emergence" | "total-reflection";
  rays: [Point, Point, Point, Point?, Point?][];
  timing: Point;
  labels?: ProcessLabel[];
  focusTravel?: number;
  wideView?: { light: Point; cloud: Point; at: number };
};

type LiquidLevelProcess = {
  setting: "liquid-level";
  level: { range: Point; timing: Point };
  labels?: ProcessLabel[];
};

type PulleyProcess = {
  setting: "pulley";
  mount: "fixed" | "movable" | "redirected-movable" | "comparison";
  view?: "strand-forces" | "work-tradeoff";
  forceAt?: number;
  holdPreviousLift?: boolean;
  timing: Point;
  labels?: ProcessLabel[];
};

type LeverProcess = {
  setting: "lever";
  effortRatio: 1 | 2;
  timing: Point;
  labels?: ProcessLabel[];
};

type GearPairProcess = {
  setting: "gear-pair";
  teeth: [number, number];
  illustration?: "relative-size" | "meshing" | "tooth-count" | "tradeoff";
  torqueAt?: number;
  timing: Point;
  labels?: ProcessLabel[];
};

type RackAndPinionProcess = {
  setting: "rack-and-pinion";
  timing: Point;
  labels?: ProcessLabel[];
};

type PendulumComparisonProcess = {
  setting: "pendulum-comparison";
  timing: Point;
  labels?: ProcessLabel[];
};

type EccentricCamProcess = {
  setting: "eccentric-cam";
  timing: Point;
  labels?: ProcessLabel[];
};

type SeaVoyageProcess = {
  setting: "sea-voyage";
  timing: Point;
  stormAt?: number;
  courseAt?: number;
  landfall?: boolean;
  departure?: boolean;
  boarding?: boolean;
  coastLayout?: "headlands";
  fleetSize?: number;
};

type FreezingFrontProcess = {
  setting: "freezing-front";
  direction: "surface" | "bed" | "compare";
  timing: Point;
};

type TrailTraverseProcess = {
  setting: "trail-traverse";
  timing: Point;
};

export type ProcessScene = MaterialProcess | OpticalProcess | LiquidLevelProcess |
  PulleyProcess | LeverProcess | GearPairProcess | RackAndPinionProcess |
  PendulumComparisonProcess | EccentricCamProcess | SeaVoyageProcess |
  FreezingFrontProcess | TrailTraverseProcess | { setting: "human-to-swine"; timing: Point } |
  { setting: "dog-recognition"; timing: Point; recognitionAt: number } |
  { setting: "drink-and-sleep"; timing: Point; sleepAt: number; oneEye: boolean };

const mix = (start: number, end: number, t: number) =>
  start + (end - start) * t;

function along([start, bend, end]: ProcessStream["path"], t: number): Point {
  return [
    mix(mix(start[0], bend[0], t), mix(bend[0], end[0], t), t),
    mix(mix(start[1], bend[1], t), mix(bend[1], end[1], t), t),
  ];
}

function curve(
  ctx: CanvasRenderingContext2D,
  stream: ProcessStream,
  offset = 0,
  extent = 1,
) {
  const [start, bend, end] = stream.path.map(place);
  ctx.beginPath();
  ctx.moveTo(start[0], start[1] + offset);
  const [controlX, controlY] = extent === 1
    ? bend : [mix(start[0], bend[0], extent), mix(start[1], bend[1], extent)];
  const [endX, endY] = extent === 1 ? end : place(along(stream.path, extent));
  ctx.quadraticCurveTo(controlX, controlY + offset, endX, endY + offset);
}

function drawStructure(
  ctx: CanvasRenderingContext2D,
  stream: ProcessStream,
  {valley = false, light}: {valley?: boolean; light?: Point} = {},
) {
  // Build repeated spans under the channel. The arch silhouettes follow its grade.
  if (stream.construction !== "arches") return;
  const [firstX, firstY] = place(along(stream.path, 0));
  const [endX, endY] = place(along(stream.path, 1));
  const rise = H * 0.154;
  const foot = valley ? H * 0.72 : Math.min(H * 0.75, Math.max(firstY, endY) + rise);
  const span = (endX - firstX) / 5;
  const halfOpening = span * 0.31;
  const archTop = rise * 0.25;
  const spring = rise * 0.44;
  const openings = Array.from({length: 5}, (_, index) =>
    place(along(stream.path, (index + 0.5) / 5)));
  const stone = ctx.createLinearGradient(0, firstY, 0, foot);
  stone.addColorStop(0, "#af9679");
  stone.addColorStop(0.52, "#6e5b4a");
  stone.addColorStop(1, "#3b3532");
  function fillArcade(offsetX: number, offsetY: number) {
    ctx.beginPath();
    ctx.moveTo(firstX + offsetX, foot);
    ctx.lineTo(firstX + offsetX, firstY + offsetY);
    ctx.lineTo(endX + offsetX, endY + offsetY);
    ctx.lineTo(endX + offsetX, foot);
    for (let index = openings.length - 1; index >= 0; index--) {
      const [centerX, centerY] = openings[index];
      const x = centerX + offsetX;
      const y = centerY + offsetY;
      ctx.lineTo(x + halfOpening, foot);
      ctx.lineTo(x + halfOpening, y + spring);
      ctx.quadraticCurveTo(x + halfOpening, y + archTop, x, y + archTop);
      ctx.quadraticCurveTo(x - halfOpening, y + archTop, x - halfOpening, y + spring);
      ctx.lineTo(x - halfOpening, foot);
    }
    ctx.fill();
  }

  if (light) {
    // The offset back arcade exposes the shaded inner walls through the nearer openings.
    const barrel = ctx.createLinearGradient(0, firstY, 0, foot);
    barrel.addColorStop(0, "#817568");
    barrel.addColorStop(.36, "#49413b");
    barrel.addColorStop(1, "#242b2b");
    ctx.fillStyle = barrel;
    fillArcade(halfOpening * .36, -rise * .07);
  }
  ctx.fillStyle = stone;
  fillArcade(0, 0);

  if (light) {
    const lightFromRight = light[0] * W >= (firstX + endX) / 2;
    // Shade the solid parts of the piers between open spans.
    for (let index = 0; index <= openings.length; index++) {
      const previous = openings[index - 1];
      const next = openings[index];
      const left = previous ? previous[0] + halfOpening + 4 : firstX;
      const right = next ? next[0] - halfOpening - 4 : endX;
      const top = Math.max(previous?.[1] ?? firstY, next?.[1] ?? endY) + spring + 2;
      if (right <= left || top >= foot) continue;
      const face = lightFromRight
        ? ctx.createLinearGradient(left, 0, right, 0)
        : ctx.createLinearGradient(right, 0, left, 0);
      face.addColorStop(0, "#24232255");
      face.addColorStop(0.65, "#bf9b7030");
      face.addColorStop(1, "#e5bf843c");
      ctx.fillStyle = face;
      ctx.fillRect(left, top, right - left, foot - top);
      for (let joint = top + 12; joint < foot; joint += 14) {
        ctx.fillStyle = "#32282181";
        ctx.fillRect(left, joint, right - left, 1.5);
        ctx.fillStyle = "#dec49b55";
        ctx.fillRect(left, joint + 1.5, right - left, 1);
      }
    }
  }

  ctx.strokeStyle = "#d0aa794d";
  ctx.lineWidth = 1.3;
  for (const [x, y] of openings) {
    ctx.beginPath();
    const rim = halfOpening + (light ? 3 : 1);
    ctx.moveTo(x + rim, foot);
    ctx.lineTo(x + rim, y + spring);
    ctx.quadraticCurveTo(x + rim, y + archTop - 1, x, y + archTop - 1);
    ctx.quadraticCurveTo(x - rim, y + archTop - 1, x - rim, y + spring);
    ctx.lineTo(x - rim, foot);
    if (light) {
      ctx.strokeStyle = "#352923ac";
      ctx.lineWidth = 6;
      ctx.stroke();
      ctx.strokeStyle = "#deb5818c";
      ctx.lineWidth = 1.5;
    }
    ctx.stroke();
  }
}

function drawCutaway(ctx: CanvasRenderingContext2D, stream: ProcessStream) {
  // Follow the channel grade while showing some relief at the ground surface.
  const [start, bend, end] = stream.path.map(place);
  const profile = (depth: number) => {
    ctx.beginPath();
    ctx.moveTo(0, start[1] + depth + 13);
    ctx.quadraticCurveTo(start[0] + 35, start[1] + depth - 31, bend[0], bend[1] + depth + 8);
    ctx.quadraticCurveTo(end[0] - 46, end[1] + depth - 41, W, end[1] + depth);
  };
  const soil = ctx.createLinearGradient(0, start[1] - 150, 0, H * 0.87);
  soil.addColorStop(0, "#8a7052");
  soil.addColorStop(0.45, "#554238");
  soil.addColorStop(1, "#1d2026");
  profile(-133);
  ctx.lineTo(W, H);
  ctx.lineTo(0, H);
  ctx.fillStyle = soil;
  ctx.fill();

  for (const [depth, width, color] of [
    [-133, 5, "#a8b184"], [-110, 6, "#a084615e"], [-52, 3, "#b5987166"],
    [47, 4, "#af8a5d54"], [84, 2, "#96784f62"],
  ] as const) {
    profile(depth);
    ctx.strokeStyle = color;
    ctx.lineWidth = width;
    ctx.stroke();
  }

  // Distribute small inclusions below the surface in the same coordinate
  // system as the conduit. They remain fixed as the cutaway opens.
  for (let i = 0; i < 54; i++) {
    const [x, y] = place(along(stream.path, seed(i + 311)));
    const depth = mix(-77, 114, seed(i + 397));
    const width = mix(3, 11, seed(i + 463));
    path(ctx, [[x, y + depth], [x + width, y + depth - 2]],
      i % 3 === 0 ? "#dbc29b45" : "#21191555", 2.1);
  }
}

function drawBuriedRim(ctx: CanvasRenderingContext2D, stream: ProcessStream, extent: number) {
  for (const at of [.15, .32, .49, .66, .83]) {
    if (at >= extent) break;
    const [x, y] = place(along(stream.path, at));
    // Short joints mark the rim while leaving the cutaway water visible.
    for (const side of [-1, 1]) {
      path(ctx, [[x, y + side * 15], [x - 2, y + side * 22]], "#32383a", 4);
      path(ctx, [[x + 3, y + side * 15], [x + 1, y + side * 22]], "#ced3bf9c", 1.7);
    }
  }

  if (extent >= 1) return;
  const [x, y] = place(along(stream.path, extent));
  ctx.globalAlpha = smooth(extent / .08) * smooth((1 - extent) / .11);
  const glow = ctx.createRadialGradient(x, y, 3, x, y, 49);
  glow.addColorStop(0, "#ebc58358");
  glow.addColorStop(1, "#ebc58300");
  ctx.fillStyle = glow;
  ctx.fillRect(x - 49, y - 49, 98, 98);
  path(ctx, [[x - 9, y - 31], [x, y - 31], [x, y + 33], [x - 9, y + 33]],
    "#ffe1aa", 3.4);
  ctx.globalAlpha = 1;
}

function drawPressureValley(ctx: CanvasRenderingContext2D, pipe: ProcessStream) {
  const [inlet, lowland, outlet] = pipe.path.map(place);
  const soil = ctx.createLinearGradient(0, inlet[1] - 110, 0, H * .85);
  soil.addColorStop(0, "#6f7657");
  soil.addColorStop(.35, "#52453a");
  soil.addColorStop(1, "#17232a");

  // Use the conduit alignment to keep the valley profile fixed above the water.
  const profile = (depth: number) => {
    ctx.beginPath();
    ctx.moveTo(0, inlet[1] + depth - 42);
    ctx.lineTo(inlet[0], inlet[1] + depth);
    ctx.quadraticCurveTo(lowland[0], lowland[1] + depth, outlet[0], outlet[1] + depth);
    ctx.lineTo(W, outlet[1] + depth - 30);
  };
  profile(-65);
  ctx.lineTo(W, H);
  ctx.lineTo(0, H);
  ctx.fillStyle = soil;
  ctx.fill();
  for (const [depth, color, width] of [
    [-65, "#a2ab77", 5],
    [-41, "#c0a27a59", 3],
    [48, "#aa8a665e", 4],
    [86, "#aa8a6638", 3],
  ] as const) {
    profile(depth);
    ctx.strokeStyle = color;
    ctx.lineWidth = width;
    ctx.stroke();
  }
}

function drawConduitCollars(ctx: CanvasRenderingContext2D, stream: ProcessStream) {
  // Leave the center open in the cutaway so the moving water remains visible.
  for (const at of [.18, .39, .61, .82]) {
    const [x, y] = place(along(stream.path, at));
    const before = place(along(stream.path, at - .01));
    const after = place(along(stream.path, at + .01));
    const dx = after[0] - before[0];
    const dy = after[1] - before[1];
    const length = Math.hypot(dx, dy);
    for (const side of [-1, 1]) {
      const rim = (distance: number): Point =>
        [x - side * dy * distance / length, y + side * dx * distance / length];
      path(ctx, [rim(13), rim(28)], "#203541", 10);
      path(ctx, [rim(14), rim(27)], "#91aeb4", 4);
    }
  }
}

function drawValleyTrace(
  ctx: CanvasRenderingContext2D,
  stream: ProcessStream,
  progress: number,
  at: number,
) {
  const bridge = stream.construction === "arches";
  const end = bridge ? Math.min(.94, at + .18) : .96;
  const extent = clamp((progress - at) / (end - at));
  if (extent === 0) return;
  const fade = smooth((progress - end) / .04);
  if (bridge && fade === 1) return;

  const [headX, headY] = place(along(stream.path, extent));
  const tailX = W * stream.path[0][0];
  const wake = ctx.createLinearGradient(tailX, 0, headX, 0);
  wake.addColorStop(0, bridge ? "#ce9d5926" : "#5cbacb34");
  wake.addColorStop(.65, bridge ? "#efa85d87" : "#69d6eb70");
  wake.addColorStop(1, bridge ? "#ffd492" : "#a7f1fa");
  ctx.globalAlpha = smooth(extent / .11) * (1 - (bridge ? 1 : .6) * fade);
  curve(ctx, stream, 0, extent);
  ctx.strokeStyle = wake;
  ctx.lineWidth = 8;
  ctx.stroke();
  dot(ctx, headX, headY, 6, bridge ? "#fff2c3" : "#c9fbff");
  ctx.globalAlpha = 1;
}

function drawStoneChannelBed(ctx: CanvasRenderingContext2D, stream: ProcessStream) {
  const [start, bend, end] = stream.path.map(place);
  const soil = ctx.createLinearGradient(0, start[1], 0, H);
  soil.addColorStop(0, "#887656");
  soil.addColorStop(.45, "#55453b");
  soil.addColorStop(1, "#20252a");

  ctx.beginPath();
  ctx.moveTo(0, start[1] + 57);
  ctx.lineTo(start[0], start[1] + 43);
  ctx.quadraticCurveTo(bend[0], bend[1] + 43, end[0], end[1] + 43);
  ctx.lineTo(W, end[1] + 60);
  ctx.lineTo(W, H);
  ctx.lineTo(0, H);
  ctx.fillStyle = soil;
  ctx.fill();

  for (const [offset, width, color] of [
    [43, 38, "#6e5848"],
    [33, 25, "#ad8d68"],
    [23, 5, "#ead1a1"],
    [74, 3, "#c6a57765"],
    [121, 3, "#c6a5773d"],
  ] as const) {
    curve(ctx, stream, offset);
    ctx.strokeStyle = color;
    ctx.lineWidth = width;
    ctx.stroke();
  }

  // The staggered joints follow the channel grade and stay fixed as water passes.
  for (let row = 0; row < 2; row++) {
    for (let block = 0; block < 13; block++) {
      const [x, y] = place(along(stream.path, (block + .35 + row * .45) / 13));
      const top = y + 22 + row * 15;
      path(ctx, [[x, top], [x - 2, top + 14]], "#4c4036", 2.7);
    }
  }
}

function drawChannelRipples(
  ctx: CanvasRenderingContext2D,
  stream: ProcessStream,
  light: Point,
  progress: number,
  extent: number,
) {
  const [start, end] = stream.timing;
  const clock = (progress - start) / (end - start);
  for (let i = 0; i < 26; i++) {
    const center = fract(clock + (i + seed(i + 79) * .62) / 26);
    const halfLength = mix(.006, .015, seed(i + 143));
    const left = center - halfLength;
    const right = center + halfLength;
    if (left <= 0 || right >= extent) continue;

    const [x, y] = place(along(stream.path, center));
    const [leftX, leftY] = place(along(stream.path, left));
    const [rightX, rightY] = place(along(stream.path, right));
    const lane = mix(-7, 6, seed(i + 97));
    const reflection = 1 - smooth(Math.abs(x / W - light[0]) / .24);
    const shimmer = .65 + .35 * Math.sin(clock * 24 + i);
    ctx.globalAlpha = (.24 + .5 * reflection) * shimmer *
      smooth(left * 24) * smooth((extent - right) * 24);
    ctx.strokeStyle = i % 3 === 0 ? "#ffe4a6" : "#8ee4eb";
    ctx.lineWidth = mix(1.4, 3.2, seed(i + 51));
    ctx.beginPath();
    ctx.moveTo(leftX, leftY + lane + 2);
    ctx.quadraticCurveTo(x, y + lane - 5, rightX, rightY + lane - 1);
    ctx.stroke();
  }
  ctx.globalAlpha = 1;
}

// Project the two banks and every masonry joint from the same water path.
function masonryPoint(stream: ProcessStream, t: number, edge: number): Point {
  const [x, y] = place(along(stream.path, t));
  return [x, y + edge * mix(23, 56, t)];
}

function drawOpenMasonry(ctx: CanvasRenderingContext2D, stream: ProcessStream) {
  const fillFace = (back: number, front: number, color: string | CanvasGradient) => {
    ctx.beginPath();
    ctx.moveTo(...masonryPoint(stream, 0, back));
    for (let i = 1; i <= 16; i++) ctx.lineTo(...masonryPoint(stream, i / 16, back));
    for (let i = 16; i >= 0; i--) ctx.lineTo(...masonryPoint(stream, i / 16, front));
    ctx.fillStyle = color;
    ctx.fill();
  };

  const soil = ctx.createLinearGradient(0, H * .48, 0, H);
  soil.addColorStop(0, "#77664c");
  soil.addColorStop(.48, "#4b4238");
  soil.addColorStop(1, "#191f27");
  ctx.beginPath();
  ctx.moveTo(...masonryPoint(stream, 0, .25));
  for (let i = 1; i <= 16; i++) ctx.lineTo(...masonryPoint(stream, i / 16, .25));
  ctx.lineTo(W, H);
  ctx.lineTo(0, H);
  ctx.fillStyle = soil;
  ctx.fill();

  for (const [depth, color] of [[1.8, "#c19f743b"], [2.35, "#c19f7424"]] as const) {
    const stratum = Array.from({ length: 17 }, (_, i): Point => {
      const [x, y] = masonryPoint(stream, i / 16, depth);
      return [x, y + seed(i + 19) * 8];
    });
    path(ctx, stratum, color, 3);
  }

  const water = ctx.createLinearGradient(0, H * .39, W, H * .59);
  water.addColorStop(0, "#25677a");
  water.addColorStop(.58, "#2c788a");
  water.addColorStop(1, "#164756");
  fillFace(-1.22, -.94, "#e3bd8c");
  fillFace(-.94, -.65, "#6e5848");
  fillFace(-.65, .65, water);
  fillFace(-.65, -.45, "#112d3a57");
  fillFace(-.62, -.56, "#8ed0ca81");
  fillFace(.56, .65, "#84cad3a4");
  fillFace(.65, .87, "#cba57c");
  fillFace(.87, 1.17, "#927357");
  fillFace(1.17, 1.41, "#675447");
  fillFace(1.16, 1.19, "#524236");

  // Mortar courses follow both banks, with staggered joints in the outer face.
  for (const [from, to, stagger, color] of [
    [-1.22, -.65, 0, "#604c3f"],
    [.65, 1.17, 0, "#604c3f"],
    [1.19, 1.41, .5, "#463a33"],
  ] as const) {
    for (let i = 0; i < 12; i++) {
      const t = ((i + stagger) / 12) ** 1.25;
      if (i > 0) {
        path(ctx, [masonryPoint(stream, t, from), masonryPoint(stream, t, to)], color, 2.2);
      }
      const next = ((i + 1 + stagger) / 12) ** 1.25;
      for (let grain = 0; grain < 8; grain++) {
        const id = 81 + i * 29 + grain * 3 + Math.round((from + 2) * 100);
        const position = mix(t, Math.min(1, next), mix(.12, .88, seed(id)));
        const edge = mix(from, to, mix(.2, .8, seed(id + 1)));
        const [x, y] = masonryPoint(stream, position, edge);
        dot(ctx, x, y, mix(.65, 1.65, position), seed(id + 2) > .5 ? "#fff0c749" : "#362b2a5c");
      }
    }
  }
}

function drawLitTerrain(ctx: CanvasRenderingContext2D, source: Point, skylineOffset = 0) {
  const [lightX, lightY] = place(source);
  const haze = ctx.createRadialGradient(lightX, lightY, 0, lightX, lightY, W * 0.74);
  haze.addColorStop(0, "#ffe1afc9");
  haze.addColorStop(0.23, "#ffc78a59");
  haze.addColorStop(0.64, "#b4cbd729");
  haze.addColorStop(1, "#b4cbd700");
  ctx.fillStyle = haze;
  ctx.fillRect(0, 0, W, H);
  dot(ctx, lightX, lightY, 10, "#fff2ce");

  // Each ridge is a fixed silhouette with sunlit and shadowed faces.
  // Keep the skyline below the action so parcels can be followed against open sky.
  const ridges = [
    { floor: 0.70, rise: 0.09, top: "#80979f", base: "#4e7380" },
    { floor: 0.77, rise: 0.09, top: "#55716e", base: "#244653" },
    { floor: 0.86, rise: 0.08, top: "#304f4d", base: "#142a35" },
  ];
  for (const [layer, { floor: baseFloor, rise, top, base }] of ridges.entries()) {
    const floor = baseFloor + skylineOffset;
    const ridge: Point[] = Array.from({ length: 8 }, (_, i) => [
      (i / 7) * W,
      H * (floor - rise * seed(51 + layer * 31 + i)),
    ]);
    const shade = ctx.createLinearGradient(0, H * (floor - rise), 0, H * (floor + 0.15));
    shade.addColorStop(0, top);
    shade.addColorStop(1, base);
    ctx.fillStyle = shade;
    ctx.beginPath();
    ctx.moveTo(...ridge[0]);
    ridge.slice(1).forEach((point) => ctx.lineTo(...point));
    ctx.lineTo(W, H);
    ctx.lineTo(0, H);
    ctx.fill();

    for (const [i, peak] of ridge.slice(0, -1).entries()) {
      const next = ridge[i + 1];
      const facesLight = (peak[1] < next[1]) === (lightX > (peak[0] + next[0]) / 2);
      ctx.fillStyle = facesLight ? "#ebd49d20" : "#091e2e22";
      ctx.beginPath();
      ctx.moveTo(...peak);
      ctx.lineTo(...next);
      ctx.lineTo(mix(peak[0], next[0], 0.7), next[1] + H * 0.1);
      ctx.fill();
    }
  }
}

function drawValleyFloor(ctx: CanvasRenderingContext2D, stream: ProcessStream) {
  const [, firstY] = place(stream.path[0]);
  const [, lastY] = place(stream.path[2]);
  const bankY = Math.min(H * .75, Math.max(firstY, lastY) + H * .154);
  const grass = ctx.createLinearGradient(0, bankY - 35, 0, H);
  grass.addColorStop(0, "#45554e");
  grass.addColorStop(.24, "#2b403f");
  grass.addColorStop(1, "#0d202b");
  ctx.beginPath();
  ctx.moveTo(0, bankY - 27);
  ctx.quadraticCurveTo(W * .23, bankY - 5, W * .53, bankY - 12);
  ctx.quadraticCurveTo(W * .8, bankY - 19, W, bankY - 31);
  ctx.lineTo(W, H);
  ctx.lineTo(0, H);
  ctx.fillStyle = grass;
  ctx.fill();
}

function drawRouteTerrain(ctx: CanvasRenderingContext2D) {
  const land = ctx.createLinearGradient(0, 0, W, H);
  land.addColorStop(0, "#7b8860");
  land.addColorStop(.47, "#384c38");
  land.addColorStop(1, "#162e30");
  ctx.fillStyle = land;
  ctx.fillRect(0, 0, W, H);

  // Shape the ridges around a quieter valley so the water keeps the strongest contrast.
  const ridges = [
    { y: .16, crest: .13, fall: .39, rise: 180, lit: "#a9b47d75", shade: "#233d3433" },
    { y: .32, crest: .19, fall: .45, rise: 95, lit: "#c5b57b61", shade: "#222f2e17" },
    { y: .62, crest: .50, fall: .78, rise: 118, lit: "#9ea7755e", shade: "#14302e58" },
    { y: .76, crest: .42, fall: .59, rise: 68, lit: "#8f986347", shade: "#132a2a31" },
  ];
  for (const {y, crest, fall, rise, lit, shade} of ridges) {
    const level = H * y;
    const slope = ctx.createLinearGradient(0, level - rise * .5, W * .12, level + 92);
    slope.addColorStop(0, lit);
    slope.addColorStop(.45, shade);
    slope.addColorStop(1, "#132a2a00");
    ctx.beginPath();
    ctx.moveTo(0, level);
    ctx.quadraticCurveTo(W * crest, level - rise, W * fall, level - 30);
    ctx.quadraticCurveTo(W * .78, level + 72, W, level + 15);
    ctx.lineTo(W, level + 110);
    ctx.lineTo(0, level + 102);
    ctx.fillStyle = slope;
    ctx.fill();
  }

  // Deterministic groves give the fixed land a scale without moving or flickering.
  const groves = [[.14, .235], [.75, .22], [.89, .33], [.13, .52], [.28, .64], [.63, .735]];
  for (const [grove, [x, y]] of groves.entries()) {
    for (let index = 0; index < 10; index++) {
      const id = grove * 37 + index;
      const angle = seed(id) * 2 * Math.PI;
      const distance = Math.sqrt(seed(id + 8)) * 39;
      const cx = W * x + Math.cos(angle) * distance;
      const cy = H * y + Math.sin(angle) * distance * .56;
      const radius = 3.5 + seed(id + 16) * 4;
      dot(ctx, cx + 2.5, cy + 3.5, radius, "#182d287b");
      dot(ctx, cx, cy, radius, "#627a53");
      dot(ctx, cx - radius * .22, cy - radius * .3, radius * .61, "#879563");
    }
  }
}

function drawWaterRoute(
  ctx: CanvasRenderingContext2D,
  stream: ProcessStream,
  seconds: number,
  flow?: number,
) {
  drawRouteTerrain(ctx);
  const [[sx, sy], [bx, by], [tx, ty]] = stream.path.map(place);

  const banks = ctx.createLinearGradient(0, sy - 32, 0, sy + 34);
  banks.addColorStop(0, "#88c8bc");
  banks.addColorStop(.39, "#327f88");
  banks.addColorStop(1, "#123e55");
  ctx.beginPath();
  ctx.moveTo(sx - 56, sy + 3);
  ctx.quadraticCurveTo(sx - 49, sy - 39, sx - 8, sy - 32);
  ctx.quadraticCurveTo(sx + 18, sy - 39, sx + 48, sy - 12);
  ctx.quadraticCurveTo(sx + 62, sy + 9, sx + 36, sy + 22);
  ctx.quadraticCurveTo(sx + 12, sy + 24, sx - 13, sy + 36);
  ctx.quadraticCurveTo(sx - 49, sy + 43, sx - 56, sy + 3);
  ctx.fillStyle = banks;
  ctx.fill();
  ctx.strokeStyle = "#b8ba8b";
  ctx.lineWidth = 3;
  ctx.stroke();

  // Move the surface highlights toward the fixed inlet along its local tangent.
  const direction = Math.atan2(by - sy, bx - sx);
  const dx = Math.cos(direction);
  const dy = Math.sin(direction);
  for (let index = 0; index < 3; index++) {
    const phase = (seconds * .56 + index / 3) % 1;
    const distance = mix(-33, -5, phase);
    const x = sx + dx * distance;
    const y = sy + dy * distance;
    ctx.globalAlpha = .7 * Math.sin(Math.PI * phase);
    ctx.strokeStyle = "#bceee9";
    ctx.lineWidth = 2.6;
    ctx.beginPath();
    ctx.moveTo(x - dy * 13, y + dx * 13);
    ctx.quadraticCurveTo(x + dx * 8, y + dy * 8, x + dy * 13, y - dx * 13);
    ctx.stroke();
  }
  ctx.globalAlpha = 1;

  // The stone plaza leaves a clear approach to the basin at the end of the channel.
  const roadDirection = Math.sign(tx - sx);
  const roadEdge = roadDirection > 0 ? W + 14 : -14;
  ctx.beginPath();
  ctx.moveTo(tx + roadDirection * 35, ty + 28);
  ctx.quadraticCurveTo(tx + roadDirection * 64, ty + 72, roadEdge, ty + 73);
  ctx.lineWidth = 12;
  ctx.strokeStyle = "#98876a";
  ctx.stroke();

  dot(ctx, tx + 4, ty + 6, 65, "#162d2ab0");
  dot(ctx, tx, ty, 62, "#66745a");
  dot(ctx, tx, ty, 53, "#b5a178");
  const roofs = [
    [-47, -27, 24, 23], [-21, -46, 21, 25], [5, -45, 26, 27], [37, -31, 19, 27],
    [28, 3, 23, 25], [-48, 10, 21, 23], [-22, 26, 21, 20], [4, 27, 18, 20],
  ];
  for (const [index, [offsetX, offsetY, width, height]] of roofs.entries()) {
    const x = tx + offsetX;
    const y = ty + offsetY;
    ctx.fillStyle = "#554537";
    ctx.fillRect(x + 3, y + 5, width + 1, height + 1);
    ctx.fillStyle = index % 3 ? "#d89969" : "#edbc88";
    ctx.fillRect(x, y, width, height);
    ctx.fillStyle = index % 3 ? "#a86149" : "#c18b66";
    ctx.fillRect(x, y + height * .49, width, height * .51);
    path(ctx, [[x, y + height * .49], [x + width, y + height * .49]], "#f4c696", 1.6);
  }
  dot(ctx, tx, ty, 21, "#d8be92");

  const strokes = flow === undefined
    ? [[16, "#172e2e", 1], [12, "#9b9880", 1], [8, "#176278", 1], [1.2, "#79bfc9", 1]] as const
    : [
      [23, "#172e2e", 1], [18, "#9b9880", 1], [12, "#414e47", 1],
      [12, "#227e99", clamp(flow)], [2.6, "#91e1ee", clamp(flow)],
    ] as const;
  for (const [width, color, extent] of strokes) {
    if (extent <= 0) continue;
    curve(ctx, stream, 0, extent);
    ctx.strokeStyle = color;
    ctx.lineWidth = width;
    ctx.stroke();
  }
  if (flow === undefined) {
    dot(ctx, tx, ty, 7, "#a5e6f3");
  } else {
    dot(ctx, tx, ty, 18, "#243b3d");
    const fill = smooth((flow - 1) / .24);
    if (fill > 0) {
      const radius = 16 * Math.sqrt(fill);
      dot(ctx, tx, ty, radius, "#318aa3");
      drawWaterLens(ctx, [tx, ty], Math.max(1, radius));
      const heading = Math.atan2(ty - by, tx - bx);
      const waveClock = (flow - 1) / .26;
      for (const delay of [0, .5]) {
        if (waveClock <= delay) continue;
        const phase = fract(waveClock - delay);
        const offset = radius * mix(.64, .15, phase);
        const x = tx - Math.cos(heading) * offset;
        const y = ty - Math.sin(heading) * offset;
        ctx.globalAlpha = .85 * Math.sin(Math.PI * phase);
        ctx.strokeStyle = "#d0faff";
        ctx.lineWidth = Math.min(1.8, radius * .24);
        ctx.beginPath();
        ctx.arc(x, y, radius * mix(.14, .71, phase), heading - 1.35, heading + 1.35);
        ctx.stroke();
      }
      ctx.globalAlpha = 1;
    }
  }
}

function drawSetting(
  { ctx, progress, seconds }: GraphicsFrame,
  scene: ProcessScene,
  channelExtent: number,
) {
  const sky = ctx.createLinearGradient(0, 0, W * 0.28, H);
  const isChannel = scene.setting === "channel";
  sky.addColorStop(0, isChannel ? "#181d25" : "#07192d");
  sky.addColorStop(0.52, isChannel ? "#3d3a36" : "#234863");
  sky.addColorStop(1, "#080e17");
  ctx.fillStyle = sky;
  ctx.fillRect(0, 0, W, H);

  if (scene.setting === "water-route") {
    const stream = scene.streams[0];
    const [start, end] = stream.timing;
    drawWaterRoute(ctx, stream, seconds, scene.routeFill ? (progress - start) / (end - start) : undefined);
  }

  if (scene.setting === "macro") {
    // The same close-up light field spans nucleation and the following growth shot.
    const key = ctx.createRadialGradient(W * .18, H * .24, 0, W * .18, H * .24, W * .92);
    key.addColorStop(0, "#92bcc153");
    key.addColorStop(.44, "#729eae29");
    key.addColorStop(1, "#36526800");
    ctx.fillStyle = key;
    ctx.fillRect(0, 0, W, H);
  }

  if (scene.setting === "droplet-comparison") {
    for (const [position, color] of [[.24, "#659dbe75"], [.76, "#8b8da470"]] as const) {
      const [x, y] = place([position, .49]);
      const atmosphere = ctx.createRadialGradient(x, y, 0, x, y, W * .35);
      atmosphere.addColorStop(0, color);
      atmosphere.addColorStop(1, color.slice(0, 7) + "00");
      ctx.fillStyle = atmosphere;
      ctx.fillRect(x - W * .24, y - W * .35, W * .48, W * .7);
    }
    path(ctx, [[W * .5, H * .33], [W * .5, H * .65]], "#abc7d139");
  }

  if (scene.setting === "terrain" && scene.terrainLight) {
    drawLitTerrain(ctx, scene.terrainLight);
  } else if (scene.setting === "terrain") {
    const hills = ctx.createLinearGradient(0, H * 0.55, 0, H);
    hills.addColorStop(0, "#567d84");
    hills.addColorStop(0.4, "#224650");
    hills.addColorStop(1, "#101b2a");
    ctx.fillStyle = hills;
    ctx.beginPath();
    ctx.moveTo(0, H * 0.63);
    ctx.quadraticCurveTo(W * 0.18, H * 0.57, W * 0.41, H * 0.636);
    ctx.quadraticCurveTo(W * 0.65, H * 0.69, W, H * 0.61);
    ctx.lineTo(W, H);
    ctx.lineTo(0, H);
    ctx.fill();

    ctx.fillStyle = "#102532";
    ctx.beginPath();
    ctx.moveTo(0, H * 0.72);
    ctx.quadraticCurveTo(W * 0.24, H * 0.67, W * 0.51, H * 0.74);
    ctx.quadraticCurveTo(W * 0.78, H * 0.73, W, H * 0.67);
    ctx.lineTo(W, H);
    ctx.lineTo(0, H);
    ctx.fill();
  }

  if (scene.setting === "terrain" && scene.cloudBank) {
    drawCloudBank(ctx, scene.cloudBank, seconds, scene.terrainLight);
  }

  if (scene.setting === "surface") {
    const y = H * 0.65;
    const reflection = ctx.createLinearGradient(0, y, 0, H);
    reflection.addColorStop(0, "#32758d");
    reflection.addColorStop(1, "#0a1728");
    ctx.fillStyle = reflection;
    ctx.fillRect(0, y, W, H - y);
    for (let i = 0; i < 32; i++) {
      const depth = seed(i + 12) ** 2;
      const x = seed(i + 64) * W;
      const py = y + 4 + depth * H * 0.27;
      const width = (30 + 96 * depth) * (0.7 + 0.3 * Math.sin(seconds * 2 + i));
      ctx.strokeStyle = i % 3 ? "#ace1e322" : "#b5e5eb49";
      ctx.lineWidth = 1 + depth;
      ctx.beginPath();
      ctx.moveTo(x - width, py);
      ctx.quadraticCurveTo(x, py - 3, x + width, py + 1);
      ctx.stroke();
    }
  }

  if (isChannel) {
    if (scene.terrainLight) drawLitTerrain(ctx, scene.terrainLight, -.12);
    const buried = scene.streams.find((stream) => stream.construction === "buried");
    if (buried) drawCutaway(ctx, buried);
    const pressurePipe = scene.streams.find((stream) => stream.construction === "valley-pipe");
    if (pressurePipe) {
      drawStructure(ctx, scene.streams[0], {valley: true});
      drawPressureValley(ctx, pressurePipe);
    }
    for (const stream of scene.streams) {
      if (channelExtent === 0) continue;
      if (!pressurePipe) drawStructure(ctx, stream, {light: scene.terrainLight});
      if (scene.terrainLight && stream.construction === "arches") drawValleyFloor(ctx, stream);
      if (stream.construction === "stone-lined") drawStoneChannelBed(ctx, stream);
      if (stream.construction === "open-masonry") {
        drawOpenMasonry(ctx, stream);
        continue;
      }
      if (scene.cutaway) {
        curve(ctx, stream, 4, channelExtent);
        ctx.strokeStyle = "#251e1b99";
        ctx.lineWidth = 83;
        ctx.stroke();
      }
      const enclosed = stream === pressurePipe || stream.construction === "pipe" ||
        stream.construction === "buried";
      for (const [offset, width, color] of [
        [15, 50, "#191c23"],
        [9, 46, stream === pressurePipe ? "#314551" : "#63574a"],
        [4, 42, stream === pressurePipe ? "#8ca8ae" : enclosed ? "#879399" : "#bca082"],
        [0, 34, enclosed ? "#3e525f" : "#635747"],
        [0, 25, enclosed ? "#173743" : "#15495e"],
        [-5, 2, "#7ac6cf75"],
      ] as const) {
        curve(ctx, stream, offset, channelExtent);
        ctx.strokeStyle = color;
        ctx.lineWidth = width;
        ctx.stroke();
      }
      if (!pressurePipe && scene.terrainLight && (stream.construction === "arches" || scene.grade)) {
        drawChannelRipples(ctx, stream, scene.terrainLight, progress, channelExtent);
      }
      if (stream === pressurePipe && channelExtent === 1) {
        drawConduitCollars(ctx, stream);
        if (scene.pressureTrace) drawValleyTrace(ctx, stream, progress, scene.pressureTrace.at);
      }
      if (pressurePipe && stream.construction === "arches" && scene.bridgeTrace) {
        drawValleyTrace(ctx, stream, progress, scene.bridgeTrace.at);
      }
      if (stream === buried && scene.cutaway) {
        drawBuriedRim(ctx, stream, channelExtent);
      } else if (channelExtent < 1) {
        const [x, y] = place(along(stream.path, channelExtent));
        path(ctx, [[x, y - 37], [x, y + 45]], "#d3b988b0", 2.3);
      }
    }
  }

  if ("boundary" in scene && scene.boundary !== undefined) {
    const y = H * scene.boundary;
    const guide = ctx.createLinearGradient(W * 0.1, y, W * 0.9, y);
    guide.addColorStop(0, "#a9deeb00");
    guide.addColorStop(0.5, "#a9deeb87");
    guide.addColorStop(1, "#a9deeb00");
    ctx.fillStyle = guide;
    ctx.fillRect(W * 0.1, y, W * 0.8, 1.5);
  }
}

function drawMist(
  ctx: CanvasRenderingContext2D,
  [x, y]: Point,
  radius: number,
  illumination: number,
) {
  const lobes = [
    [-.68, .21, .45], [.57, .23, .51], [.25, .34, .53], [-.28, .4, .58],
    [.72, .03, .42], [-.53, -.04, .48], [.21, -.32, .46], [-.18, -.4, .56],
    [.06, -.08, .68], [-.4, -.19, .38], [.35, -.11, .46],
  ];
  ctx.globalAlpha = illumination;
  for (const [dx, dy, size] of lobes) {
    const px = x + dx * radius;
    const py = y + dy * radius;
    const r = size * radius;
    const lobe = ctx.createRadialGradient(px - r * .27, py - r * .38, 0, px, py, r);
    lobe.addColorStop(0, "#eefaffcb");
    lobe.addColorStop(.35, "#c9e4efab");
    lobe.addColorStop(.72, "#9fbdd658");
    lobe.addColorStop(1, "#7798b300");
    ctx.fillStyle = lobe;
    ctx.fillRect(px - r, py - r, r * 2, r * 2);
  }
  ctx.globalAlpha = 1;
}

function drawCloudBank(
  ctx: CanvasRenderingContext2D,
  [x, y]: Point,
  seconds: number,
  light: Point = [.18, .37],
) {
  const [centerX, centerY] = place([x + Math.min(seconds * .006, .043), y]);
  const [lightX, lightY] = place(light);
  const lightDistance = Math.hypot(lightX - centerX, lightY - centerY) || 1;
  const towardLightX = (lightX - centerX) / lightDistance;
  const towardLightY = (lightY - centerY) / lightDistance;
  const scale = W * .168;

  // The dim, broad base advects under the taller billows. Draw distant volumes
  // first so the shaded faces and sunlit edges can overlap as the bank rolls.
  const billows = [
    [-.82, .27, .74, .64], [.53, .30, .83, .62], [.99, .21, .53, .45],
    [.51, -.24, .67, .76], [.03, -.58, .72, .90], [-.54, -.35, .62, .85],
    [-1.05, -.03, .53, .77], [.92, -.05, .53, .70],
    [.36, .13, .67, .75], [-.31, .10, .69, .82], [-.68, .28, .45, .51],
    [.62, .37, .43, .42], [-.09, .40, .49, .48],
  ];
  for (const [index, [dx, dy, size, brightness]] of billows.entries()) {
    const phase = seconds * (.92 + .22 * seed(index + 814)) - dx * 1.9 + dy * 2.2;
    const roll = Math.sin(phase);
    const shear = -dy * Math.min(seconds * .068, .48);
    const px = centerX + scale * (dx + shear + .105 * roll);
    const py = centerY + scale * (dy + .105 * Math.cos(phase));
    const radius = scale * size * (1 + .135 * roll);
    const lobe = ctx.createRadialGradient(
      px + radius * .36 * towardLightX, py + radius * .36 * towardLightY, 0,
      px, py, radius,
    );
    lobe.addColorStop(0, "#fff2d9f2");
    lobe.addColorStop(.24, "#e9eceddc");
    lobe.addColorStop(.53, "#bed0debd");
    lobe.addColorStop(.76, "#96afc684");
    lobe.addColorStop(1, "#7895b000");
    ctx.globalAlpha = brightness;
    ctx.fillStyle = lobe;
    ctx.fillRect(px - radius, py - radius, radius * 2, radius * 2);
  }
  ctx.globalAlpha = 1;
}

function drawWaterInterface(ctx: CanvasRenderingContext2D, [x, y]: Point) {
  const water = ctx.createLinearGradient(0, y, 0, H);
  water.addColorStop(0, "#32687d");
  water.addColorStop(.4, "#17445c");
  water.addColorStop(1, "#081627");
  ctx.fillStyle = water;
  ctx.fillRect(0, y, W, H - y);
  path(ctx, [[0, y], [W, y]], "#a3dce6", 1.8);
  for (let offset = -132; offset < 145; offset += 12) {
    path(ctx, [[x, y + offset], [x, y + offset + 6]], "#a8c5d7a8", 1.35);
  }
  text(ctx, "Normal", x, y - 150, "#c3dce7", 18);
}

function drawInterfaceAngle(ctx: CanvasRenderingContext2D, [x, y]: Point, [px, py]: Point) {
  const face = Math.sign(py - y);
  const normal = face * Math.PI / 2;
  const angle = Math.atan2(px - x, Math.abs(py - y));
  const direction = normal - face * angle;
  const middle = (normal + direction) / 2;
  ctx.beginPath();
  ctx.arc(x, y, 74, Math.min(normal, direction), Math.max(normal, direction));
  ctx.strokeStyle = "#a3dce6";
  ctx.lineWidth = 2.5;
  ctx.stroke();
  text(ctx, `${Math.round(Math.abs(angle) * 180 / Math.PI)}°`,
    x + Math.cos(middle) * 119, y + Math.sin(middle) * 119, "#deedf3", 24);
}

function drawGlassSlab(ctx: CanvasRenderingContext2D, top: number, bottom: number) {
  const glass = ctx.createLinearGradient(0, top, 0, bottom);
  glass.addColorStop(0, "#416878");
  glass.addColorStop(.16, "#294b5c");
  glass.addColorStop(.86, "#173246");
  glass.addColorStop(1, "#396073");
  ctx.fillStyle = glass;
  ctx.fillRect(0, top, W, bottom - top);
  path(ctx, [[0, top], [W, top]], "#accdd6", 1.8);
  path(ctx, [[0, bottom], [W, bottom]], "#accdd6", 1.8);
}

function drawThinLens(ctx: CanvasRenderingContext2D, [x, y]: Point, diverging: boolean) {
  for (let dash = .05; dash < .97; dash += .038) {
    path(ctx, [[W * dash, y], [W * Math.min(.97, dash + .02), y]], "#90bdcc79", 1.8);
  }
  const edge = W * (diverging ? .043 : .014);
  const curve = W * (diverging ? -.018 : .07);
  const height = H * .116;
  const glass = ctx.createLinearGradient(x - curve, y, x + curve, y);
  glass.addColorStop(0, "#4e809a");
  glass.addColorStop(.38, "#86cbd585");
  glass.addColorStop(.7, "#2d5979a8");
  glass.addColorStop(1, "#72adbd");
  ctx.beginPath();
  ctx.moveTo(x - edge, y - height);
  ctx.quadraticCurveTo(x - curve, y, x - edge, y + height);
  ctx.lineTo(x + edge, y + height);
  ctx.quadraticCurveTo(x + curve, y, x + edge, y - height);
  ctx.lineTo(x - edge, y - height);
  ctx.fillStyle = glass;
  ctx.fill();
  ctx.strokeStyle = "#b8e6eb";
  ctx.lineWidth = 2.5;
  ctx.stroke();
}

function drawVirtualFocus(
  ctx: CanvasRenderingContext2D,
  rays: OpticalProcess["rays"],
  focus: Point,
  outgoing: number,
) {
  const extent = clamp((outgoing - .32) / .56);
  if (extent <= 0) return;
  for (const index of [0, 2]) {
    const entry = place(rays[index][1]);
    for (let dash = 0; dash / 8 < extent; dash++) {
      const from = dash / 8;
      const to = Math.min(extent, (dash + .6) / 8);
      path(ctx, [
        [mix(entry[0], focus[0], from), mix(entry[1], focus[1], from)],
        [mix(entry[0], focus[0], to), mix(entry[1], focus[1], to)],
      ], "#9bc7da", 2.3);
    }
  }
  const opacity = smooth((outgoing - .88) / .12);
  if (opacity > 0) {
    ctx.globalAlpha = opacity;
    dot(ctx, ...focus, 9, "#9bc7da");
    dot(ctx, ...focus, 6, "#122435");
    text(ctx, "Virtual focus", focus[0], focus[1] + 100, "#bce2ef", 23);
    ctx.globalAlpha = 1;
  }
}

const rayStagger = .035;
const rayDuration = .8;
const incidentFraction = .45;
const outgoingFraction = .55;

function rayAge(clock: number, index: number) {
  return clamp((clock - index * rayStagger) / rayDuration);
}

function opticsClock(progress: number, scene: OpticalProcess) {
  const [start, end] = scene.timing;
  const duration = end - start;
  const clock = clamp((progress - start) / duration);
  if (scene.target.material !== "droplets" || !scene.wideView) return clock;

  // Preserve the incoming approach and first contact. Fit the remaining
  // branches into the close-up and hold the completed pattern before the cut.
  const contact = rayDuration * incidentFraction;
  const cut = (scene.wideView.at - start) / duration;
  const available = cut - contact;
  const finish = rayDuration + (scene.rays.length - 1) * rayStagger;
  const deadline = cut - Math.min(.055 / duration, available * .2);
  if (clock <= contact || available <= 0 || deadline >= finish) return clock;
  return mix(contact, finish, clamp((clock - contact) / (deadline - contact)));
}

function drawScattering(
  ctx: CanvasRenderingContext2D,
  scene: OpticalProcess,
  [x, y]: Point,
  clock: number,
) {
  const impacts = scene.rays.map(([, target], index) => ({
    position: place(target),
    illumination: smooth((rayAge(clock, index) - incidentFraction) / .18),
  }));
  const combined = impacts.reduce((sum, hit) => sum + hit.illumination, 0) / impacts.length;
  if (scene.target.revealRadius !== undefined && combined > 0) {
    drawMist(ctx, [x, y], W * scene.target.revealRadius,
      .78 * combined * smooth((clock - .36) / .44));
  }

  for (let index = 0; index < 58; index++) {
    const angle = index * 2.39996;
    const radius = Math.sqrt(seed(index + 71)) * 74;
    const px = x + Math.cos(angle) * radius;
    const py = y + Math.sin(angle) * radius * .8;
    const size = 1.5 + seed(index + 25) * 2.3;
    dot(ctx, px, py, size, "#6ea0bda3");
    // Keep the droplet centers fixed and light each one from nearby ray contacts.
    const localLight = impacts.reduce((light, { position: [hitX, hitY], illumination }) => {
      const distance = Math.hypot(px - hitX, py - hitY);
      return Math.max(light, illumination * smooth(1 - distance / 68));
    }, 0);
    if (localLight > 0) {
      ctx.globalAlpha = .30 * localLight;
      dot(ctx, px, py, size * 2.1, "#abdfff");
      ctx.globalAlpha = localLight;
      dot(ctx, px, py, size, "#e1f6ff");
      ctx.globalAlpha = 1;
    }
  }

  for (const { position: [px, py], illumination } of impacts) {
    if (illumination > 0) {
      const spread = mix(12, 49, illumination);
      const halo = ctx.createRadialGradient(px, py, 0, px, py, spread);
      halo.addColorStop(0, "#cff3ffb0");
      halo.addColorStop(.36, "#8dd2f956");
      halo.addColorStop(1, "#8dd2f900");
      ctx.globalAlpha = illumination;
      ctx.fillStyle = halo;
      ctx.fillRect(px - spread, py - spread, spread * 2, spread * 2);
      ctx.globalAlpha = 1;
    }
    dot(ctx, px, py, 6, "#8bc2dd");
    dot(ctx, px, py, 4.5, "#294c63");
    ctx.globalAlpha = illumination;
    dot(ctx, px - 1.2, py - 1.2, 3, "#edfaff");
    ctx.globalAlpha = 1;
  }
}

function drawOpticalFiber(ctx: CanvasRenderingContext2D, scene: OpticalProcess, clock: number) {
  const ray = scene.rays[0].filter((point): point is Point => point !== undefined).map(place);
  const [entry, firstWall, secondWall] = ray;
  const exit = ray[ray.length - 1];
  const start = entry[0] - 10;
  const width = exit[0] + 10 - start;
  const upper = firstWall[1];
  const lower = secondWall[1];
  const cladding = ctx.createLinearGradient(0, upper - 20, 0, lower + 20);
  cladding.addColorStop(0, "#bdd6e5");
  cladding.addColorStop(.21, "#466982");
  cladding.addColorStop(.73, "#27495f");
  cladding.addColorStop(1, "#7c9caf");
  ctx.fillStyle = cladding;
  ctx.fillRect(start, upper - 20, width, lower - upper + 40);
  ctx.fillStyle = "#0c273a";
  ctx.fillRect(start, upper, width, lower - upper);
  for (const wall of [upper, lower]) {
    path(ctx, [[start, wall], [start + width, wall]], "#82b5ca", 1.5);
  }
  text(ctx, "Cladding", start + width - 55, upper - 53, "#b1d2e0", 22);
  path(ctx, [[start + width - 55, upper - 46], [start + width - 55, upper - 13]], "#82b5ca", 1.5);
  text(ctx, "Fiber core", W / 2, lower + 57, "#c6e4ed", 22);
  const front = mix(entry[0], exit[0], rayAge(clock, 0));
  let tip = entry;
  for (let i = 1; i < ray.length; i++) {
    const from = ray[i - 1];
    const to = ray[i];
    if (front <= from[0]) break;
    const progress = clamp((front - from[0]) / (to[0] - from[0]));
    tip = [mix(from[0], to[0], progress), mix(from[1], to[1], progress)];
    path(ctx, [from, tip], "#fbb97949", 9);
    path(ctx, [from, tip], "#ffd395", 2.7);
    if (progress === 1 && i < ray.length - 1) {
      dot(ctx, ...to, 5, "#efb89b80");
      dot(ctx, ...to, 2.7, "#fff0d2");
    }
  }
  if (front > entry[0]) {
    dot(ctx, ...tip, 5, "#ffce9490");
    dot(ctx, ...tip, 2.6, "#fff6e3");
  }
  if (front >= firstWall[0]) {
    text(ctx, "Total internal reflection", W / 2, lower + 108, "#ffdfb5", 25);
  }
}

function drawOptics(
  ctx: CanvasRenderingContext2D,
  progress: number,
  scene: OpticalProcess,
) {
  const clock = opticsClock(progress, scene);
  if (scene.target.material === "optical-fiber") {
    drawOpticalFiber(ctx, scene, clock);
    return;
  }
  const [x, y] = place(scene.target.position);
  const mirror = scene.target.material === "mirror";
  const refraction = scene.target.material === "water-surface";
  const glass = scene.target.material === "glass-slab";
  const lens = scene.target.material === "converging-lens";
  const diverging = scene.target.material === "diverging-lens";
  const thinLens = lens || diverging;
  const focusTravel = scene.focusTravel ?? .8;
  if (refraction) {
    drawWaterInterface(ctx, [x, y]);
  } else if (glass) {
    drawGlassSlab(ctx, y, H * scene.rays[0][2][1]);
  } else if (thinLens) {
    drawThinLens(ctx, [x, y], diverging);
  } else if (mirror) {
    const finish = ctx.createLinearGradient(0, y, 0, y + 22);
    finish.addColorStop(0, "#bfd4df");
    finish.addColorStop(0.2, "#53778c");
    finish.addColorStop(1, "#1a2d3f");
    ctx.fillStyle = finish;
    ctx.fillRect(x - 136, y, 272, 22);
    path(ctx, [[x - 136, y], [x + 136, y]], "#e1f1fa", 2);
  } else {
    drawScattering(ctx, scene, [x, y], clock);
  }
  for (const [index, ray] of scene.rays.entries()) {
    const [origin, impact, exit, emerged] = ray;
    const incident = place(origin);
    const entry = place(impact);
    const departure = place(exit);
    const age = rayAge(clock, thinLens ? 0 : index);
    const outgoing = clamp((age - incidentFraction) / outgoingFraction);
    // The first impact occurs at 0.36 on the scene clock. Subsequent
    // paths can branch in different directions from their own hit points.
    if (scene.interfaceAction === "emergence" && outgoing > 0) {
      const reflection: Point = [2 * entry[0] - incident[0], incident[1]];
      path(ctx, [entry, [
        mix(entry[0], reflection[0], outgoing),
        mix(entry[1], reflection[1], outgoing),
      ]], "#ffd39580", 1.7);
    }
    const legs = [
      { from: incident, to: entry, travel: clamp(age / incidentFraction), color: "#ffd395" },
      { from: entry, to: departure, travel: lens ? clamp(outgoing / focusTravel)
        : emerged ? clamp(outgoing / .5) : outgoing,
        color: mirror || refraction || glass || thinLens ? "#ffd395" : "#d4efff" },
    ];
    if (lens) {
      legs.push({
        from: departure,
        to: [mix(entry[0], departure[0], 1.25), mix(entry[1], departure[1], 1.25)],
        travel: clamp((outgoing - focusTravel) / (1 - focusTravel)),
        color: "#ffd395",
      });
    }
    if (emerged) {
      const travel = clamp((outgoing - .5) / .5);
      legs.push({ from: departure, to: place(emerged), travel, color: "#ffd395" });
      if (travel > 0) {
        const unbentX = (at: number) =>
          impact[0] + (impact[0] - origin[0]) * (at - impact[1]) / (impact[1] - origin[1]);
        for (let dash = 0; dash < 8; dash++) {
          const from = mix(exit[1], emerged[1], dash / 8);
          const to = mix(exit[1], emerged[1], (dash + .52) / 8);
          path(ctx, [place([unbentX(from), from]), place([unbentX(to), to])], "#a8c5d7aa", 2);
        }
        text(ctx, "Unbent path", W * .84, H * .708, "#a8c5d7", 20);
        dot(ctx, ...departure, 2.7, "#fff2d9");
      }
    }
    for (const leg of legs) {
      if (leg.travel <= 0) continue;
      const tip: Point = [
        mix(leg.from[0], leg.to[0], leg.travel),
        mix(leg.from[1], leg.to[1], leg.travel),
      ];
      path(ctx, [leg.from, tip], leg.color + "29", 8);
      path(ctx, [leg.from, tip], leg.color, glass || thinLens ? 2.7 : 1.7);
      dot(ctx, ...tip, 2.5, "#f4faff");
    }
    if (age > incidentFraction) {
      dot(ctx, ...entry, 2.7, "#fff2d9");
      if (refraction) drawInterfaceAngle(ctx, entry, incident);
    }
    if (refraction && outgoing >= .55) {
      drawInterfaceAngle(ctx, entry, departure);
    }
  }
  if (lens) {
    const [focusX, focusY] = place(scene.rays[0][2]);
    const outgoing = clamp((rayAge(clock, 0) - incidentFraction) / outgoingFraction);
    const focus = smooth((outgoing - focusTravel) / .12);
    if (focus > 0) {
      ctx.globalAlpha = focus;
      dot(ctx, focusX, focusY, 15, "#ffd39545");
      dot(ctx, focusX, focusY, 4, "#fff2d9");
      text(ctx, "Focus", focusX, focusY - 56, "#fff2d9", 24);
      ctx.globalAlpha = 1;
    }
  }
  if (scene.target.material === "diverging-lens") {
    const outgoing = clamp((rayAge(clock, 0) - .45) / .55);
    drawVirtualFocus(ctx, scene.rays, [W * scene.target.virtualFocusX, y], outgoing);
  }
}

function drawParcel(
  ctx: CanvasRenderingContext2D,
  progress: number,
  stream: ProcessStream,
) {
  const age = smooth(progress);
  const threshold = stream.transformAt ?? 0;
  const expansion = smooth((progress - threshold) / (1 - threshold));
  const coolingAt = stream.cooling?.at;
  const coolingDuration = coolingAt == null ? 0 : Math.min(.25, 1 - coolingAt);
  const coolingAge = coolingAt == null ? 0 : clamp((progress - coolingAt) / coolingDuration);
  const cooling = coolingAt == null
    ? expansion
    : smooth(coolingAge);
  // Integrate the cooling ramp so tracer motion slows without jumping at the cue.
  const coolTime = coolingAt == null ? 0
    : coolingDuration * coolingAge ** 3 * (1 - coolingAge / 2)
      + Math.max(0, progress - coolingAt - coolingDuration);
  const tracerClock = progress - .58 * coolTime;
  const [x, y] = place(along(stream.path, age));
  const radius = mix(...stream.radii, expansion);
  if (stream.pressureArrows) {
    // Reveal the traveled route in place, keeping the trace outside the air sample.
    for (let index = 0; index < 16; index++) {
      const end = (index + .56) / 16;
      if (end >= age) break;
      const start = place(along(stream.path, index / 16));
      const tip = place(along(stream.path, end));
      const clearance = Math.hypot(x - tip[0], y - tip[1]) - radius
        - Math.hypot(tip[0] - start[0], tip[1] - start[1]);
      if (clearance <= 9) continue;
      ctx.globalAlpha = .58 * smooth((clearance - 9) / 27);
      path(ctx, [start, tip], "#b9e2ea", 3.5);
    }
    const [, base] = place(stream.path[0]);
    const [, summit] = place(stream.path[2]);
    const climb = clamp((base - y) / (base - summit));
    const length = mix(41, 15, climb);
    const arrowY = y - radius * .42 - 6;
    ctx.globalAlpha = mix(.86, .48, climb);
    for (const side of [-1, 1]) {
      const tip = x + side * (radius + 14);
      arrow(ctx, [tip + side * length, arrowY], [tip, arrowY], "#e3eee8", mix(3.8, 2.4, climb));
    }
    ctx.globalAlpha = 1;
  }
  const surface = ctx.createRadialGradient(
    x - radius * 0.28, y - radius * 0.38, 1, x, y, radius,
  );
  surface.addColorStop(0, "#f6fbff92");
  surface.addColorStop(0.4, "#b7eaff30");
  surface.addColorStop(0.94, "#b7eaff35");
  surface.addColorStop(1, "#b7eaff00");
  ctx.fillStyle = surface;
  ctx.fillRect(x - radius, y - radius, radius * 2, radius * 2);

  for (const [color, opacity] of [
    [stream.color, 1 - cooling],
    [stream.colorEnd ?? stream.color, cooling],
  ] as const) {
    ctx.globalAlpha = opacity * 0.84;
    if (coolingAt != null) {
      const tint = ctx.createRadialGradient(x, y, 0, x, y, radius);
      tint.addColorStop(0, `${color}36`);
      tint.addColorStop(0.88, `${color}42`);
      tint.addColorStop(1, `${color}00`);
      ctx.fillStyle = tint;
      ctx.fillRect(x - radius, y - radius, radius * 2, radius * 2);
    }
    ctx.strokeStyle = color;
    ctx.lineWidth = coolingAt == null ? 1.7 : 3.5;
    ctx.beginPath();
    ctx.arc(x, y, radius, 0, 2 * Math.PI);
    ctx.stroke();
    for (let index = 0; index < stream.count; index++) {
      const bearing = index * 2.39996 + (coolingAt == null ? age * .31 : 0);
      const anchor = Math.sqrt(seed(index + 40)) * (coolingAt == null ? .86 : .65);
      const phase = seed(index + 120) * 2 * Math.PI + tracerClock * (19 + 14 * seed(index + 94));
      const excursion = coolingAt == null ? 0 : .12 + .09 * seed(index + 157);
      const offsetX = Math.cos(bearing) * anchor + Math.cos(phase) * excursion;
      const offsetY = Math.sin(bearing) * anchor + Math.sin(phase + bearing) * excursion * .78;
      dot(ctx, x + radius * offsetX, y + radius * offsetY,
        (coolingAt == null ? 1.5 : 2.3) + seed(index + 72) * 1.2, color);
    }
  }
  ctx.globalAlpha = 1;
}

function drawWaterLens(
  ctx: CanvasRenderingContext2D,
  [x, y]: Point,
  radius: number,
  tint = "#a8e6f5",
  macro = false,
) {
  const lens = ctx.createRadialGradient(
    x - radius * 0.25, y - radius * 0.3, 1, x, y, radius,
  );
  lens.addColorStop(0, "#e5f7ff8a");
  lens.addColorStop(0.76, "#67b3ce35");
  lens.addColorStop(0.93, tint + "b5");
  lens.addColorStop(1, tint + "00");
  ctx.fillStyle = lens;
  ctx.fillRect(x - radius, y - radius, radius * 2, radius * 2);

  if (macro) {
    // Keep the bright rim on the incident side and a softer crescent opposite it.
    ctx.strokeStyle = "#e9f6f5bc";
    ctx.lineWidth = radius * .105;
    ctx.beginPath();
    ctx.arc(x, y, radius * .82, Math.PI * 1.07, Math.PI * 1.60);
    ctx.stroke();

    ctx.strokeStyle = "#7ecee89d";
    ctx.lineWidth = radius * .09;
    ctx.beginPath();
    ctx.arc(x, y, radius * .73, Math.PI * .13, Math.PI * .51);
    ctx.stroke();
  }
}

function drawCondensationTransfer(
  ctx: CanvasRenderingContext2D,
  [x, y]: Point,
  radius: number,
  age: number,
  streamIndex: number,
  reach = 1,
) {
  // Staggered schematic marks meet the current liquid surface and dissolve.
  for (let index = 0; index < 8; index++) {
    const id = streamIndex * 8 + index;
    const travel = (age - index * .081) / .39;
    if (travel <= 0 || travel >= 1) continue;
    const angle = index * 2.39996 + streamIndex * .9 + (1 - travel) * .36;
    const distance = radius + mix((78 + 28 * seed(id + 92)) * reach, 1, smooth(travel));
    const dx = Math.cos(angle);
    const dy = Math.sin(angle);
    const length = mix(15, 4, travel) * reach;
    ctx.globalAlpha = .8 * smooth(travel / .19) * (1 - smooth((travel - .78) / .22));
    path(ctx, [
      [x + dx * (distance + length), y + dy * (distance + length)],
      [x + dx * distance, y + dy * distance],
    ], "#9be2f4", 4);
  }
  ctx.globalAlpha = 1;
}

function drawPhaseChangeArrows(
  ctx: CanvasRenderingContext2D,
  [x, y]: Point,
  fullRadius: number,
  age: number,
  evaporating: boolean,
) {
  const motion = smooth(age);
  const inner = fullRadius + (evaporating ? mix(7, 29, motion) : mix(29, 7, motion));
  const outer = inner + 18;
  const color = evaporating ? "#ffd39c" : "#a8ecff";
  ctx.globalAlpha = smooth(age / .17) * (1 - smooth((age - .74) / .26));
  for (const sign of [-1, 1]) {
    const dx = sign * Math.SQRT1_2;
    const dy = -dx;
    const near: Point = [x + dx * inner, y + dy * inner];
    const far: Point = [x + dx * outer, y + dy * outer];
    arrow(ctx, evaporating ? near : far, evaporating ? far : near, color, 3);
  }
  ctx.globalAlpha = 1;
}

function drawEvaporationTransfer(
  ctx: CanvasRenderingContext2D,
  [x, y]: Point,
  initialRadius: number,
  age: number,
  streamIndex: number,
) {
  for (let index = 0; index < 9; index++) {
    const release = .04 + index * .066;
    const travel = (age - release) / .35;
    if (travel <= 0 || travel >= 1) continue;

    // Start at the liquid surface at release, then drift away as it recedes.
    const angle = index * 2.39996 + streamIndex * .76;
    const distance = initialRadius * (1 - smooth(release)) + 49 * travel;
    ctx.globalAlpha = .9 * smooth(travel / .15) * (1 - smooth((travel - .4) / .6));
    dot(ctx, x + Math.cos(angle) * distance,
      y + Math.sin(angle) * distance - 19 * travel * travel,
      mix(5, 2, travel), "#b4eafb");
  }
  ctx.globalAlpha = 1;
}

function drawFlowComparison(
  { ctx, progress }: GraphicsFrame,
  streams: ProcessStream[],
  release: number,
) {
  const [upper, lower] = streams;
  for (const [index, label] of [[0, "Start"], [2, "Finish"]] as const) {
    const [x, top] = place(upper.path[index]);
    const [, bottom] = place(lower.path[index]);
    path(ctx, [[x, top - 15], [x, top - 37]], "#b3cad4cc", 2);
    path(ctx, [[x, top + 18], [x, bottom - 15]], "#b3cad45e", 2);
    path(ctx, [[x, bottom + 18], [x, bottom + 32]], "#b3cad4cc", 2);
    text(ctx, label, x, bottom + 56, "#c1d6df", 20);
  }

  const dropReveal = smooth((progress - release) / .14);
  for (const stream of streams) {
    const [start, end] = stream.timing;
    const age = clamp((progress - release) / (end - start));
    const [finishX, finishY] = place(stream.path[2]);
    const [, inletY] = place(stream.path[0]);
    const dropX = Math.min(finishX + 65, W - 24);
    // Both markers use the same vertical scale as their channels.
    if (dropReveal > 0 && dropX > finishX + 24) {
      const level = mix(inletY, finishY, dropReveal);
      path(ctx, [[finishX + 20, inletY], [dropX + 8, inletY]], "#9fbcc780", 2);
      path(ctx, [[dropX, inletY], [dropX, level]], "#9fdde4", 3);
      path(ctx, [[dropX - 8, level], [dropX + 8, level]], "#9fdde4", 3);
      ctx.globalAlpha = dropReveal;
      path(ctx, [[finishX + 20, finishY], [dropX - 9, finishY]], "#9fbcc780", 2);
      ctx.globalAlpha = 1;
    }
    const arrived = age === 1;
    ctx.beginPath();
    ctx.arc(finishX, finishY, 15, 0, 2 * Math.PI);
    ctx.lineWidth = 3;
    ctx.strokeStyle = arrived ? "#ffda89" : "#b3cad47d";
    ctx.stroke();

    const pulse = (progress - (release + end - start)) / .12;
    if (arrived && pulse < 1) {
      const expansion = smooth(pulse);
      ctx.beginPath();
      ctx.arc(finishX, finishY, mix(16, 39, expansion), 0, 2 * Math.PI);
      ctx.lineWidth = mix(5, 2, expansion);
      ctx.strokeStyle = "#f3bd68";
      ctx.globalAlpha = 1 - expansion;
      ctx.stroke();
      ctx.globalAlpha = 1;
    }

    const head = place(along(stream.path, age));
    const trail = place(along(stream.path, Math.max(0, age - .065)));
    path(ctx, [trail, head], "#f3a851", 7);
    dot(ctx, ...head, 9, "#472d23");
    dot(ctx, ...head, 6, "#ffe1a4");
  }
}

function drawChannelGrade({ ctx, progress }: GraphicsFrame, stream: ProcessStream, at: number) {
  const reveal = smooth((progress - at) / .07);
  if (reveal === 0) return;

  const [inletX, inletY] = place(stream.path[0]);
  const [outletX, outletY] = place(stream.path[2]);
  const measureX = Math.min(outletX + 36, W - 12);
  const guideEnd = mix(inletX, measureX, reveal);
  for (let x = inletX; x < guideEnd; x += 22) {
    path(ctx, [[x, inletY], [Math.min(x + 12, guideEnd), inletY]], "#f2dfb7b8", 2.6);
  }
  const drop = smooth((progress - at - .07) / .065);
  const arrowTip = mix(inletY, outletY, drop);
  if (drop > 0) {
    const arrowWidth = 9 * drop;
    path(ctx, [[measureX, inletY], [measureX, arrowTip]], "#ffe09b", 5);
    path(ctx, [[measureX - arrowWidth, arrowTip - arrowWidth],
      [measureX, arrowTip], [measureX + arrowWidth, arrowTip - arrowWidth]], "#ffe09b", 5);
  }

  ctx.globalAlpha = reveal;
  dot(ctx, inletX, inletY, 9, "#3f342b");
  dot(ctx, inletX, inletY, 5, "#ffe09b");
  text(ctx, "Inlet level", Math.min(inletX + W * .07, W * .85), inletY - 57, "#fff0d6", 27);

  const arrival = smooth((progress - at - .135) / .045);
  if (arrival > 0) {
    ctx.globalAlpha = arrival;
    path(ctx, [[measureX, outletY], [outletX, outletY]], "#f2dfb7", 2.6);
    dot(ctx, outletX, outletY, 9, "#3f342b");
    dot(ctx, outletX, outletY, 5, "#ffe09b");
    text(ctx, "Lower outlet", Math.max(outletX - W * .09, W * .15), outletY + 100, "#fff0d6", 27);
  }
  ctx.globalAlpha = 1;
}

function drawLiquidLevel(
  { ctx, progress }: GraphicsFrame,
  { range, timing }: LiquidLevelProcess["level"],
) {
  const [start, end] = timing;
  const rim = H * .438;
  const bed = H * .592;
  const center = W * .5;
  const bank = (y: number) => mix(W * .381, W * .16, (bed - y) / (bed - rim));
  const waterline = (at: number) => H * mix(...range, smooth((at - start) / (end - start)));
  const original = H * range[0];
  const originalLeft = bank(original);
  const surface = waterline(progress);
  const left = bank(surface);
  const right = W - left;
  const soil = ctx.createLinearGradient(0, rim, 0, H * .8);
  soil.addColorStop(0, "#ab8766");
  soil.addColorStop(.34, "#594335");
  soil.addColorStop(1, "#151c27");
  ctx.beginPath();
  ctx.moveTo(0, rim);
  ctx.lineTo(bank(rim), rim);
  ctx.lineTo(bank(bed), bed);
  ctx.lineTo(W - bank(bed), bed);
  ctx.lineTo(W - bank(rim), rim);
  ctx.lineTo(W, rim);
  ctx.lineTo(W, H);
  ctx.lineTo(0, H);
  ctx.fillStyle = soil;
  ctx.fill();
  path(ctx, [[0, rim], [bank(rim), rim], [bank(bed), bed],
    [W - bank(bed), bed], [W - bank(rim), rim], [W, rim]], "#ceb48e", 3);

  if (surface > original) {
    // Recently exposed soil is darkest at the receding edge.
    const damp = ctx.createLinearGradient(0, original, 0, surface);
    damp.addColorStop(0, "#33272146");
    damp.addColorStop(1, "#242a2ae8");
    ctx.fillStyle = damp;
    for (const side of [-1, 1]) {
      const upper = center + side * (center - originalLeft);
      const lower = center + side * (center - left);
      ctx.beginPath();
      ctx.moveTo(upper, original);
      ctx.lineTo(upper + side * 28, original);
      ctx.lineTo(lower + side * 28, surface);
      ctx.lineTo(lower, surface);
      ctx.fill();
    }
  }

  const liquid = ctx.createLinearGradient(center, surface, center, bed);
  liquid.addColorStop(0, "#33899e");
  liquid.addColorStop(.4, "#2c6880");
  liquid.addColorStop(1, "#142f44");
  ctx.beginPath();
  ctx.moveTo(left, surface);
  ctx.lineTo(right, surface);
  ctx.lineTo(W - bank(bed), bed);
  ctx.lineTo(bank(bed), bed);
  ctx.fillStyle = liquid;
  ctx.fill();
  path(ctx, [[left, surface], [right, surface]], "#a0eaff", 5);

  for (let x = originalLeft; x < W - originalLeft - 12; x += 26) {
    path(ctx, [[x, original], [x + 12, original]], "#d4e1d5a0", 2);
  }
  path(ctx, [[center, original], [center, original - 34]], "#d4e1d5a0", 2);
  text(ctx, "Starting level", center, original - 44, "#e9e8d8", 25);

  // Each schematic mark leaves the surface at its launch time.
  const drying = (progress - start) / (end - start);
  for (let index = 0; index < 25; index++) {
    const launch = .025 + index * .033;
    const age = (drying - launch) / .16;
    if (age <= 0 || age >= 1) continue;
    const launchY = waterline(mix(start, end, launch));
    const launchLeft = bank(launchY);
    const side = index % 2 === 0 ? -1 : 1;
    const spread = .39 + (index % 7) * .064;
    const x = center + side * ((center - launchLeft) * spread + 21 * age);
    const y = launchY - age * (90 + (index % 5) * 9);
    ctx.globalAlpha = .84 * Math.sin(Math.PI * age);
    path(ctx, [[x - side * 3, Math.min(y + 10, launchY)], [x, y]], "#bceeff", 6);
  }
  ctx.globalAlpha = 1;
}

function drawCoolingScene(ctx: CanvasRenderingContext2D, progress: number, at: number) {
  const [x, top] = place([.244, .377]);
  const bottom = H * .601;
  const threshold = H * .556;
  const temperature = progress < at
    ? mix(top + 9, threshold, smooth(progress / at))
    : mix(threshold, bottom - 11, smooth((progress - at) / (1 - at)));
  const crossed = smooth((progress - at) / .07);
  const cooling = clamp((temperature - top - 9) / (threshold - top - 9));
  const [sampleX, sampleY] = place([.72, .48]);
  const sampleRadius = 129;
  for (const [color, opacity] of [
    ["#cf9d68", 1 - cooling],
    ["#74d7f6", cooling],
  ] as const) {
    const haze = ctx.createRadialGradient(sampleX, sampleY, 0, sampleX, sampleY, sampleRadius);
    haze.addColorStop(0, color + "32");
    haze.addColorStop(.77, color + "19");
    haze.addColorStop(1, color + "08");
    ctx.globalAlpha = opacity;
    ctx.fillStyle = haze;
    ctx.beginPath();
    ctx.arc(sampleX, sampleY, sampleRadius, 0, Math.PI * 2);
    ctx.fill();
  }
  ctx.globalAlpha = 1;
  ctx.strokeStyle = "#9cc5d786";
  ctx.lineWidth = 3;
  ctx.stroke();

  // Integrate the gauge's cooling curve so the drift slows without a phase jump.
  const warmAge = clamp(progress / at);
  const cooledTime = at * warmAge ** 3 * (1 - warmAge / 2) + Math.max(0, progress - at);
  const driftTime = progress - .76 * cooledTime;
  for (let index = 0; index < 18; index++) {
    const bearing = index * 2.39996;
    const anchor = sampleRadius * Math.sqrt(seed(index + 441)) * .74;
    const phase = seed(index + 486) * 2 * Math.PI + driftTime * (17 + 11 * seed(index + 527));
    const excursion = 12 + 9 * seed(index + 585);
    const px = sampleX + Math.cos(bearing) * anchor + Math.cos(phase) * excursion;
    const py = sampleY + Math.sin(bearing) * anchor + Math.sin(phase + bearing) * excursion;
    ctx.globalAlpha = mix(.62, .36, cooling);
    const color = "#d1edf5";
    const tail = mix(11, 3, cooling);
    path(ctx, [[px + Math.sin(phase) * tail, py - Math.cos(phase + bearing) * tail], [px, py]],
      color, 2.8);
    dot(ctx, px, py, 3.3 + seed(index + 619) * 1.5, color);
  }
  ctx.globalAlpha = 1;

  const column = ctx.createLinearGradient(x, top, x, threshold);
  column.addColorStop(0, "#ffcf91");
  column.addColorStop(1, "#79cbeb");
  const bulbY = bottom + 9;
  ctx.fillStyle = "#486981";
  ctx.fillRect(x - 18, top - 11, 36, bulbY - top + 11);
  dot(ctx, x, bulbY, 25, "#486981");
  ctx.fillStyle = "#0c202e";
  ctx.fillRect(x - 15, top - 8, 30, bulbY - top + 8);
  dot(ctx, x, bulbY, 22, "#0c202e");
  ctx.globalAlpha = .24 + .49 * crossed;
  ctx.fillStyle = "#376e8a";
  ctx.fillRect(x - 15, threshold, 30, bottom - threshold + 8);
  ctx.globalAlpha = 1;
  ctx.fillStyle = column;
  ctx.fillRect(x - 8, temperature, 16, bulbY - temperature);
  dot(ctx, x, bulbY, 15, "#79cbeb");
  for (let tick = 0; tick < 5; tick++) {
    const y = mix(top + 10, threshold, tick / 5);
    path(ctx, [[x - 27, y], [x - 18, y]], "#a3bacc90", 2);
  }
  path(ctx, [[x - 32, threshold], [x + 32, threshold]], "#a3def2ba", 3);
  ctx.globalAlpha = crossed;
  path(ctx, [[x - 32, threshold], [x + 32, threshold]], "#d6f6ff", 3);
  ctx.globalAlpha = 1;
  dot(ctx, x, temperature, 12, progress < at ? "#ffcf91" : "#a8edff");
  dot(ctx, x, temperature, 5, "#f9fdff");
  text(ctx, "Air temperature", x, top - 31, "#e6f4f8", 23);
}

function drawStreams(
  { ctx, progress }: GraphicsFrame,
  scene: MaterialProcess,
  channelExtent: number,
) {
  const isChannel = scene.setting === "channel";
  const followsChannel = isChannel || scene.setting === "water-route";
  const comparesCrossings = scene.streams.some((stream) => stream.construction === "valley-pipe");
  for (const [streamIndex, stream] of scene.streams.entries()) {
    const [start, end] = stream.timing;
    const clock = (progress - start) / (end - start);
    if (stream.form === "parcel") {
      drawParcel(ctx, clamp(clock), stream);
      continue;
    }
    if (stream.form === "droplet") {
      const threshold = stream.transformAt ?? 0;
      if (scene.setting === "cooling" && clock <= threshold) continue;
      const growth = smooth((clock - threshold) / (1 - threshold));
      const center = place(along(stream.path, smooth(clock)));
      const [initialRadius, finalRadius] = stream.radii;
      const isEvaporating = scene.setting === "droplet-comparison" && initialRadius > finalRadius;
      const radius = mix(initialRadius, isEvaporating ? 0 : finalRadius, growth);
      if (isEvaporating && growth > 0) {
        const [x, y] = center;
        const segmentAngle = Math.PI / 6;
        ctx.globalAlpha = .62 * smooth(growth / .25);
        ctx.strokeStyle = "#bad1df";
        ctx.lineWidth = 3;
        ctx.beginPath();
        for (let segment = 0; segment < 12; segment++) {
          const angle = segment * segmentAngle;
          ctx.moveTo(x + initialRadius * Math.cos(angle), y + initialRadius * Math.sin(angle));
          ctx.arc(x, y, initialRadius, angle, angle + segmentAngle * .56);
        }
        ctx.stroke();
        ctx.globalAlpha = 1;
      }
      if (radius > 0 && (!scene.nuclei || radius >= 8)) {
        drawWaterLens(ctx, center, radius, stream.color, scene.setting === "macro");
      }
      if (scene.setting === "droplet-comparison" && clock > threshold && clock < 1) {
        const age = (clock - threshold) / (1 - threshold);
        drawPhaseChangeArrows(
          ctx, center, Math.max(initialRadius, finalRadius), age, isEvaporating,
        );
        if (isEvaporating) {
          drawEvaporationTransfer(ctx, center, initialRadius, age, streamIndex);
        } else if (finalRadius > initialRadius) {
          drawCondensationTransfer(ctx, center, radius, age, streamIndex, .52);
        }
      }
      if (scene.nuclei) {
        const [x, y] = center;
        drawCondensationTransfer(
          ctx, center, Math.max(radius, 9), (clock - threshold) / (1 - threshold), streamIndex,
        );
        ctx.globalAlpha = 1 - .85 * smooth((growth - .3) / .7);
        ctx.beginPath();
        ctx.moveTo(x - 9, y + 3);
        ctx.lineTo(x - 4, y - 7);
        ctx.lineTo(x + 4, y - 6);
        ctx.lineTo(x + 8, y - 1);
        ctx.lineTo(x + 5, y + 6);
        ctx.lineTo(x - 4, y + 7);
        ctx.fillStyle = "#b4794e";
        ctx.fill();
        path(ctx, [[x - 8, y + 2], [x - 4, y - 7], [x + 4, y - 6]], "#f5c48d", 2.5);
        ctx.globalAlpha = 1;
      }
      continue;
    }
    if (scene.nuclei) {
      const center = place(stream.path[2]);
      const [x, y] = center;
      const radius = 11 + 32 * smooth((clock - 0.34) / 0.65);
      drawWaterLens(ctx, center, radius);
      dot(ctx, x, y, 8, "#402d28");
      dot(ctx, x - 1.6, y - 2, 5, "#d9a67c");
    }

    for (let i = 0; i < stream.count; i++) {
      const id = streamIndex * 160 + i;
      const phase = scene.routeFill ? i / stream.count : (i + seed(id + 6) * 0.79) / stream.count;
      const flowClock = scene.routeFill ? clock - phase : clock + phase;
      const age = stream.repeat
        ? fract(flowClock)
        : clamp((clock - phase * 0.61) / 0.39);
      if (
        (scene.routeFill && flowClock <= 0) ||
        age > channelExtent ||
        (!stream.repeat && age === 0 && !stream.startVisible) ||
        (scene.nuclei && age === 1)
      )
        continue;

      const masonry = stream.construction === "open-masonry";
      const lane = masonry ? (seed(id + 40) - .5) * .94 : 0;
      const [px, py] = place(along(stream.path, age));
      const spread = mix(...stream.spread, age);
      const threshold = stream.transformAt ?? 0;
      const transformation = smooth((age - threshold) / (1 - threshold));
      const radius =
        mix(...stream.radii, transformation) * (0.65 + seed(id + 12) * 0.7);
      const x = px + (followsChannel ? 0 : W * spread * (seed(id + 64) - 0.5));
      const y =
        py +
        (masonry ? masonryPoint(stream, age, lane)[1] - py
          : followsChannel
          ? (seed(id + 40) - 0.5) * (isChannel ? 17 : 4)
          : H * spread * (seed(id + 40) - 0.5) * 0.61);
      const opacity =
        (0.45 + seed(id + 22) * 0.55) *
        (stream.repeat
          ? smooth(age * 12) * smooth((1 - age) * 12)
          : stream.startVisible
            ? 1
            : smooth(age * 12));
      const endFade = stream.form === "airflow"
        ? smooth((1 - age) * 8)
        : scene.nuclei ? smooth((1 - age) * 10) : 1;
      const buried = stream.construction === "buried";
      // The illuminated current disappears into the soil at the reveal edge.
      const revealFade = buried ? smooth((channelExtent - age) / .035) : 1;
      const alpha = opacity * endFade * revealFade;
      ctx.globalAlpha = alpha;
      if (stream.form === "airflow") {
        const [tailX, tailY] = place(along(stream.path, Math.max(0, age - .16)));
        const [midX, midY] = place(along(stream.path, Math.max(0, age - .08)));
        ctx.strokeStyle = stream.color;
        ctx.lineWidth = radius;
        ctx.beginPath();
        ctx.moveTo(tailX + x - px, tailY + y - py);
        ctx.quadraticCurveTo(midX + x - px, midY + y - py, x, y);
        ctx.stroke();
      } else if (masonry && followsChannel) {
        // Crests broaden downstream in the same projection as the stationary banks.
        const halfWidth = mix(.07, .16, seed(id + 17));
        const halfLength = mix(.012, .031, seed(id + 77));
        const tail = Math.max(0, age - halfLength);
        const head = Math.min(channelExtent, age + halfLength);
        const crest = masonryPoint(stream, age, lane + halfWidth * .5);
        const back = masonryPoint(stream, tail, lane - halfWidth);
        const front = masonryPoint(stream, head, lane + halfWidth);
        ctx.strokeStyle = i % 5 === 0 ? "#ffe7b2" : stream.color;
        ctx.globalAlpha = alpha * (.62 + .38 * Math.sin(age * 14 + id));
        ctx.lineWidth = mix(1.5, 3.5, age);
        ctx.beginPath();
        ctx.moveTo(...back);
        ctx.quadraticCurveTo(...crest, ...front);
        ctx.stroke();
      } else if (followsChannel) {
        const tracer = i === 0 && !scene.flowRelease;
        const inPressurePipe = stream.construction === "valley-pipe";
        const prominentTracer = tracer && (
          !isChannel || scene.terrainLight !== undefined || comparesCrossings
        );
        const buriedHighlight = buried && i % 4 === 0;
        ctx.strokeStyle = buriedHighlight ? "#9be9f7"
          : tracer && !buried ? (inPressurePipe ? "#8ee7ff" : "#ffe1a4") : stream.color;
        ctx.lineWidth = buriedHighlight ? 3.8 : prominentTracer
          ? (comparesCrossings ? 7 : 4.2)
          : tracer ? 3 : radius * (0.62 + seed(id + 3) * 0.46);
        ctx.beginPath();
        const trailLength = buriedHighlight ? .085
          : prominentTracer ? .073 : .017 + seed(id + 77) * .034;
        const trailAge = Math.max(0, age - trailLength);
        const [trailX, trailY] = place(along(stream.path, trailAge));
        ctx.moveTo(trailX, trailY + y - py);
        if (inPressurePipe || buried) {
          const [midX, midY] = place(along(stream.path, (trailAge + age) / 2));
          ctx.quadraticCurveTo(
            2 * midX - (trailX + x) / 2,
            2 * midY - (trailY + py) / 2 + y - py,
            x,
            y,
          );
        } else {
          ctx.lineTo(x, y);
        }
        ctx.stroke();
        if (prominentTracer) {
          dot(ctx, x, y, comparesCrossings ? 7 : 4.6, inPressurePipe ? "#d2f7ff" : "#fff1b6");
        }
      } else if (radius > 4) {
        const glow = ctx.createRadialGradient(
          x - radius * 0.25,
          y - radius * 0.3,
          0.5,
          x,
          y,
          radius * 1.8,
        );
        glow.addColorStop(0, stream.color);
        glow.addColorStop(0.45, stream.color + "85");
        glow.addColorStop(1, stream.color + "00");
        ctx.fillStyle = glow;
        ctx.fillRect(x - radius * 2, y - radius * 2, radius * 4, radius * 4);
      } else {
        dot(ctx, x, y, radius, stream.color);
      }
    }
    ctx.globalAlpha = 1;
  }
}

function drawRedirectedPulley({ctx, progress}: GraphicsFrame, scene: PulleyProcess) {
  const [start, end] = scene.timing;
  const travel = 70 * smooth((progress - start) / (end - start));
  const radius = 52;
  const support = 246;
  const upper: Point = [282, 334];
  const lower: Point = [upper[0] - 2 * radius, 546 - travel];
  const anchorX = lower[0] - radius;
  const sharedX = lower[0] + radius;
  const pullX = upper[0] + radius;
  const pullY = 476 + 2 * travel;
  const loadY = lower[1] + 68;
  const rope = "#f0bf73";
  const backdrop = ctx.createRadialGradient(239, 460, 20, 239, 460, 540);
  backdrop.addColorStop(0, "#354f59");
  backdrop.addColorStop(1, "#101b28");
  ctx.fillStyle = backdrop;
  ctx.fillRect(0, 0, W, H);
  path(ctx, [[91, support - 10], [445, support - 10]], "#68808b", 23);
  path(ctx, [[upper[0], support], upper], "#6b8f9d", 13);
  path(ctx, [lower, [lower[0], loadY]], "#6b8f9d", 11);

  path(ctx, [[anchorX, support], [anchorX, lower[1]]], rope, 7);
  path(ctx, [[sharedX, lower[1]], [sharedX, upper[1]]], rope, 7);
  path(ctx, [[pullX, upper[1]], [pullX, pullY]], rope, 7);
  dot(ctx, anchorX, support, 7, "#ffe4ab");
  for (const [center, top, angle] of [
    [upper, true, 2 * travel / radius],
    [lower, false, -travel / radius],
  ] as const) {
    const [x, y] = center;
    dot(ctx, x, y, radius - 1, "#527783");
    ctx.beginPath();
    ctx.arc(x, y, radius, top ? Math.PI : 0, top ? 2 * Math.PI : Math.PI);
    ctx.lineWidth = 7;
    ctx.strokeStyle = rope;
    ctx.stroke();
    for (let spoke = 0; spoke < 6; spoke++) {
      const theta = angle + spoke * Math.PI / 3;
      const tip: Point = [x + 36 * Math.cos(theta), y + 36 * Math.sin(theta)];
      path(ctx, [center, tip], "#294653", 6);
      dot(ctx, ...tip, 3.8, spoke === 0 ? "#ffe0a3" : "#a3bec4");
    }
    dot(ctx, x, y, 10, "#c2d2d3");
  }

  const anchorLength = lower[1] - support;
  const wrapLength = Math.PI * radius;
  const sharedStart = anchorLength + wrapLength;
  const upperStart = sharedStart + lower[1] - upper[1];
  const freeStart = upperStart + wrapLength;
  const ropeLength = freeStart + pullY - upper[1];
  for (let distance = 22; distance < ropeLength; distance += 34) {
    let mark: Point;
    if (distance < anchorLength) {
      mark = [anchorX, support + distance];
    } else if (distance < sharedStart) {
      const angle = Math.PI - (distance - anchorLength) / radius;
      mark = [lower[0] + radius * Math.cos(angle), lower[1] + radius * Math.sin(angle)];
    } else if (distance < upperStart) {
      mark = [sharedX, lower[1] - (distance - sharedStart)];
    } else if (distance < freeStart) {
      const angle = Math.PI + (distance - upperStart) / radius;
      mark = [upper[0] + radius * Math.cos(angle), upper[1] + radius * Math.sin(angle)];
    } else {
      mark = [pullX, upper[1] + distance - freeStart];
    }
    dot(ctx, ...mark, 2.6, "#89583c");
  }

  ctx.fillStyle = "#a55f4c";
  ctx.fillRect(lower[0] - 47, loadY, 94, 50);
  text(ctx, "LOAD", lower[0], loadY + 32, "#ffeadd", 19);
  path(ctx, [[pullX - 12, pullY], [pullX + 12, pullY]], "#f8dca0", 9);
  arrow(ctx, [pullX + 24, pullY - 12], [pullX + 24, pullY + 15], "#f8dca0", 3);
  text(ctx, "PULL", pullX + 65, pullY + 7, "#f8dca0", 21);
  if (travel > 1 && scene.view !== "work-tradeoff") {
    text(ctx, "Two strands support the load", W / 2, 715, "#ffe0a3", 22);
  }
}

function drawSinglePulley(ctx: GraphicsFrame["ctx"], movable: boolean, travel: number, force?: number) {
  const x = W / 2;
  const radius = 64;
  const left = x - radius;
  const right = x + radius;
  const support = 264;
  const y = movable ? 525 - travel : 365;
  const loadX = movable ? x : left;
  const loadTop = 620 - travel;
  const pullStart = movable ? 495 : 475;
  // The movable axle rises halfway to the free end's new position, so the
  // anchored strand's lost length equals the free strand's added length.
  const pullY = pullStart + (movable ? -2 : 1) * travel;
  const leftEnd = movable ? support : loadTop;

  const backdrop = ctx.createRadialGradient(x, 420, 35, x, 460, 450);
  backdrop.addColorStop(0, "#354f59");
  backdrop.addColorStop(1, "#101b28");
  ctx.fillStyle = backdrop;
  ctx.fillRect(0, 0, W, H);
  const beam = ctx.createLinearGradient(0, support - 32, 0, support);
  beam.addColorStop(0, "#71858b");
  beam.addColorStop(.2, "#50666e");
  beam.addColorStop(1, "#253641");
  ctx.fillStyle = beam;
  ctx.fillRect(77, support - 32, W - 154, 32);
  dot(ctx, 98, support - 15, 5, "#182631");
  dot(ctx, W - 98, support - 15, 5, "#182631");
  path(ctx, [[left, leftEnd], [left, y]], "#f0bf73", 8);
  if (movable) {
    dot(ctx, left, support, 7, "#d3aa72");
  } else {
    path(ctx, [[x, support], [x, y]], "#6b8f9d", 17);
  }
  path(ctx, [[right, y], [right, pullY]], "#f0bf73", 8);

  const wheel = ctx.createRadialGradient(x - 22, y - 26, 4, x, y, radius);
  wheel.addColorStop(0, "#a9c3c8");
  wheel.addColorStop(.78, "#517380");
  wheel.addColorStop(1, "#213647");
  ctx.beginPath();
  ctx.arc(x, y, radius - 2, 0, Math.PI * 2);
  ctx.fillStyle = wheel;
  ctx.fill();
  ctx.beginPath();
  ctx.arc(x, y, radius, movable ? 0 : Math.PI, movable ? Math.PI : 2 * Math.PI);
  ctx.lineWidth = 8;
  ctx.strokeStyle = "#f0bf73";
  ctx.stroke();

  // Each wrap mark stays at a fixed distance along the rope from its left end.
  const leftLength = Math.abs(leftEnd - y);
  const arcLength = Math.PI * radius;
  const rightLength = Math.abs(pullY - y);
  const ropeDirection = movable ? -1 : 1;
  for (let distance = 23; distance < leftLength + arcLength + rightLength; distance += 37) {
    let mark: Point;
    if (distance < leftLength) {
      mark = [left, leftEnd - ropeDirection * distance];
    } else if (distance < leftLength + arcLength) {
      const angle = Math.PI + ropeDirection * (distance - leftLength) / radius;
      mark = [x + radius * Math.cos(angle), y + radius * Math.sin(angle)];
    } else {
      mark = [right, y + ropeDirection * (distance - leftLength - arcLength)];
    }
    dot(ctx, ...mark, 2.6, "#8f6549");
  }

  // The moving wheel rolls along the anchored strand. The fixed wheel
  // instead turns as the rope slides past its stationary axle.
  const rotation = (movable ? -1 : 1) * travel / radius;
  for (let spoke = 0; spoke < 6; spoke++) {
    const angle = rotation + spoke * Math.PI / 3;
    const tip: Point = [x + 46 * Math.cos(angle), y + 46 * Math.sin(angle)];
    path(ctx, [[x, y], tip], "#284655", 9);
    dot(ctx, ...tip, 4.5, spoke === 0 ? "#f5c982" : "#a3bec4");
  }
  if (movable) path(ctx, [[x, y], [loadX, loadTop]], "#9bb4bb", 9);
  dot(ctx, x, y, 15, "#203542");
  dot(ctx, x, y, 8, "#c2d2d3");

  const load = ctx.createLinearGradient(loadX - 54, loadTop, loadX + 54, loadTop + 65);
  load.addColorStop(0, "#b6694d");
  load.addColorStop(1, "#643743");
  ctx.fillStyle = load;
  ctx.fillRect(loadX - 53, loadTop, 106, 65);
  path(ctx, [[loadX - 52, loadTop + 4], [loadX + 52, loadTop + 4]], "#de9074", 7);
  text(ctx, "LOAD", loadX, loadTop + 42, "#ffeadd", 22);
  path(ctx, [[right - 17, pullY], [right + 17, pullY]], "#f8dca0", 13);
  if (force !== undefined) {
    if (force > 0) {
      ctx.save();
      ctx.globalAlpha = force;
      for (const [strand, side] of [[left, -1], [right, 1]] as const) {
        const forceX = strand + side * 42;
        const fromY = y - 30;
        const toY = fromY - 34 * force;
        path(ctx, [[strand, fromY], [forceX, fromY]], "#527783", 2);
        arrow(ctx, [forceX, fromY], [forceX, toY], "#97d9e3", 4);
        text(ctx, "½ weight", forceX + side * 12, fromY + 28, "#97d9e3", 23);
      }
      arrow(ctx, [loadX, loadTop + 71], [loadX, loadTop + 71 + 68 * force], "#ed9c82", 4);
      text(ctx, "Load weight", loadX + 92, loadTop + 124, "#ffeadd", 23);
      ctx.restore();
    }
    return;
  }
  arrow(ctx, [right + 35, pullY - ropeDirection * 18],
    [right + 35, pullY + ropeDirection * 18], "#f8dca0", 3);
  text(ctx, "PULL", right + 82, pullY + 8, "#f8dca0", 22);

  const floorY = 699;
  path(ctx, [[95, floorY], [W - 95, floorY]], "#66818c", 2);
  if (travel > 2) {
    const rulerX = loadX - 74;
    path(ctx, [[rulerX, loadTop], [rulerX, 620]], "#aecbd1", 2);
    path(ctx, [[rulerX - 6, loadTop], [rulerX + 6, loadTop]], "#aecbd1", 2);
    path(ctx, [[rulerX - 6, 620], [rulerX + 6, 620]], "#aecbd1", 2);
    const pullRulerX = right + 120;
    path(ctx, [[pullRulerX, pullStart], [pullRulerX, pullY]], "#e5bc81", 2);
    path(ctx, [[pullRulerX - 6, pullStart], [pullRulerX + 6, pullStart]], "#e5bc81", 2);
    path(ctx, [[pullRulerX - 6, pullY], [pullRulerX + 6, pullY]], "#e5bc81", 2);
  }
}

function drawPulleyWork(frame: GraphicsFrame, scene: PulleyProcess, movement: number) {
  const {ctx} = frame;
  ctx.fillStyle = "#101b28";
  ctx.fillRect(0, 0, W, H);
  ctx.save();
  ctx.beginPath();
  ctx.rect(64, 204, W - 128, 363);
  ctx.clip();
  ctx.translate(72, 38);
  ctx.scale(.75, .75);
  drawRedirectedPulley(frame, scene);
  ctx.restore();
  text(ctx, "Ideal two-wheel system", W / 2, 179, "#e0edf1", 27);
  const barStart = 95;
  const unit = (W - barStart * 2) / 2;
  for (const [label, y, distance, color] of [
    ["Load rise", 618, 1, "#97d9e3"],
    ["Rope travel", 682, 2, "#f0bf73"],
  ] as const) {
    text(ctx, label, barStart + 68, y - 16, color, 22);
    path(ctx, [[barStart, y], [barStart + 2 * unit, y]], "#334b57", 7);
    if (movement > 0) {
      path(ctx, [[barStart, y], [barStart + distance * unit * movement, y]], color, 7);
    }
  }
  if (movement >= .8) {
    text(ctx, "Half the force · twice the travel", W / 2, 730, "#e0edf1", 22);
  }
}

const singlePulleyLift = 90;

function drawPulley(frame: GraphicsFrame, scene: PulleyProcess) {
  const {ctx, progress} = frame;
  const [start, end] = scene.timing;
  const movement = smooth((progress - start) / (end - start));
  if (scene.view === "strand-forces") {
    const force = smooth((progress - (scene.forceAt ?? Math.max(end, .58))) / .12);
    drawSinglePulley(ctx, true, scene.holdPreviousLift ? singlePulleyLift : 56 * movement, force);
    text(ctx, "Two supporting strands", W / 2, 209, "#e0edf1", 27);
    return;
  }
  if (scene.mount === "redirected-movable") {
    if (scene.view === "work-tradeoff") drawPulleyWork(frame, scene, movement);
    else drawRedirectedPulley(frame, scene);
    return;
  }
  if (scene.mount !== "comparison") {
    drawSinglePulley(ctx, scene.mount === "movable", singlePulleyLift * movement);
    return;
  }

  ctx.fillStyle = "#101b28";
  ctx.fillRect(0, 0, W, H);
  const scale = .48;
  const panelY = 280;
  for (const [left, movable, name, result] of [
    [6, false, "Fixed pulley", "Full distance"],
    [W / 2 + 6, true, "Movable pulley", "Half distance"],
  ] as const) {
    const width = W * scale;
    const center = left + width / 2;
    const travel = (movable ? 45 : 90) * movement;
    text(ctx, name, center, 255, "#e0edf1", 24);
    ctx.save();
    ctx.beginPath();
    ctx.rect(left, panelY, width, 238);
    ctx.clip();
    ctx.translate(left, panelY - 220 * scale);
    ctx.scale(scale, scale);
    drawSinglePulley(ctx, movable, travel);
    ctx.restore();

    const barStart = left + 24;
    const barEnd = left + width - 24;
    const barUnit = (barEnd - barStart) / 90;
    path(ctx, [[barStart, 590], [barEnd, 590]], "#334b57", 8);
    path(ctx, [[barStart, 655], [barEnd, 655]], "#334b57", 8);
    if (movement > 0) {
      path(ctx, [[barStart, 590], [barStart + 90 * movement * barUnit, 590]], "#f0bf73", 8);
      path(ctx, [[barStart, 655], [barStart + travel * barUnit, 655]], "#97d9e3", 8);
    }
    text(ctx, "Rope travel", center, 570, "#f0bf73", 21);
    text(ctx, "Load rise", center, 635, "#97d9e3", 21);
    if (progress >= end) text(ctx, result, center, 708, "#e0edf1", 24);
  }
}

function drawLever(frame: GraphicsFrame, scene: LeverProcess) {
  const {ctx, progress} = frame;
  const [start, end] = scene.timing;
  const pivot: Point = [219, 453];
  const loadArm = 110;
  const effortArm = loadArm * scene.effortRatio;
  // Compare the same vertical input stroke in both configurations.
  const effortTravel = 64 * smooth((progress - start) / (end - start));
  const angle = Math.asin(effortTravel / effortArm);
  const loadPin: Point = [
    pivot[0] - loadArm * Math.cos(angle),
    pivot[1] - loadArm * Math.sin(angle),
  ];
  const effortPin: Point = [
    pivot[0] + effortArm * Math.cos(angle),
    pivot[1] + effortTravel,
  ];
  const floor = 666;
  const loadTop = loadPin[1] + 46;

  const backdrop = ctx.createRadialGradient(270, 455, 36, 250, 455, 510);
  backdrop.addColorStop(0, "#3b505a");
  backdrop.addColorStop(1, "#101b28");
  ctx.fillStyle = backdrop;
  ctx.fillRect(0, 0, W, H);
  const ground = ctx.createLinearGradient(0, floor, 0, H);
  ground.addColorStop(0, "#344650");
  ground.addColorStop(1, "#14212f");
  ctx.fillStyle = ground;
  ctx.fillRect(0, floor, W, H - floor);
  path(ctx, [[24, floor], [W - 24, floor]], "#687c84", 2);

  const support = ctx.createLinearGradient(178, 480, 284, 594);
  support.addColorStop(0, "#9ab2b8");
  support.addColorStop(1, "#314853");
  ctx.fillStyle = support;
  ctx.beginPath();
  ctx.moveTo(...pivot);
  ctx.lineTo(282, floor);
  ctx.lineTo(156, floor);
  ctx.fill();
  path(ctx, [[145, floor - 1], [293, floor - 1]], "#526f7a", 12);

  const loadStart = pivot[1] + 46;
  const effortRulerX = pivot[0] + effortArm + 48;
  path(ctx, [[44, loadStart], [78, loadStart]], "#91a9ad", 2);
  path(ctx, [[effortRulerX - 15, pivot[1]], [effortRulerX + 15, pivot[1]]], "#b69f79", 2);
  if (effortTravel > 2) {
    arrow(ctx, [55, loadStart], [55, loadTop], "#bce6eb", 2);
    arrow(ctx, [effortRulerX, pivot[1]], [effortRulerX, effortPin[1]], "#f4ca84", 2);
  }

  path(ctx, [loadPin, [loadPin[0], loadTop]], "#b8d1d5", 7);
  const weight = ctx.createLinearGradient(loadPin[0] - 35, loadTop, loadPin[0] + 33, loadTop + 61);
  weight.addColorStop(0, "#c37856");
  weight.addColorStop(1, "#703f43");
  ctx.fillStyle = weight;
  ctx.fillRect(loadPin[0] - 35, loadTop, 70, 61);
  text(ctx, "LOAD", loadPin[0], loadTop + 39, "#ffe9d4", 17);

  path(ctx, [loadPin, pivot, effortPin], "#25353d", 23);
  path(ctx, [loadPin, pivot], "#9fc2c9", 13);
  path(ctx, [pivot, effortPin], "#dfb375", 13);
  dot(ctx, ...loadPin, 6, "#e2eff0");
  dot(ctx, ...pivot, 16, "#243944");
  dot(ctx, ...pivot, 8, "#e3eae6");
  dot(ctx, ...effortPin, 7, "#ffe2ab");
  arrow(ctx, [effortPin[0], effortPin[1] - 65], [effortPin[0], effortPin[1] - 15], "#ffe2ab", 4);
  text(ctx, "PUSH", effortPin[0], effortPin[1] - 81, "#ffe2ab", 20);
  text(ctx, "FULCRUM", pivot[0], floor + 32, "#c9d9dd", 17);
  ctx.globalAlpha = smooth((progress - end + .04) / .08);
  text(ctx, scene.effortRatio === 1 ? "Load rises as far as the push" : "Load rises half as far",
    W / 2, 255, "#bce6eb", 22);
  ctx.globalAlpha = 1;
}

function drawGear(
  ctx: CanvasRenderingContext2D, center: Point, module: number,
  teeth: number, rotation: number, color: string, marker: string,
) {
  const [x, y] = center;
  const pitch = module * teeth / 2;
  const root = pitch - module * 1.25;
  const tip = pitch + module * .8;
  const step = 2 * Math.PI / teeth;
  const face = ctx.createLinearGradient(x - tip, y - tip, x + tip, y + tip);
  face.addColorStop(0, marker);
  face.addColorStop(.55, color);
  face.addColorStop(1, "#293f49");

  // Every wheel uses the same tooth spacing at its pitch circle.
  const profile: [number, number][] = [
    [-.5, root], [-.30, root], [-.11, tip], [.11, tip], [.30, root],
  ];
  ctx.beginPath();
  for (let tooth = 0; tooth < teeth; tooth++) {
    for (const [offset, radius] of profile) {
      const angle = rotation + (tooth + offset) * step;
      const point: Point = [x + radius * Math.cos(angle), y + radius * Math.sin(angle)];
      if (tooth === 0 && offset === -.5) ctx.moveTo(...point);
      else ctx.lineTo(...point);
    }
  }
  ctx.closePath();
  ctx.fillStyle = face;
  ctx.fill();
  ctx.lineWidth = 1.5;
  ctx.strokeStyle = marker;
  ctx.stroke();
  dot(ctx, x, y, root * .81, "#263b46");
  dot(ctx, x, y, root * .72, color);

  for (let spoke = 0; spoke < 5; spoke++) {
    const angle = rotation + spoke * 2 * Math.PI / 5;
    const tip: Point = [x + root * .62 * Math.cos(angle), y + root * .62 * Math.sin(angle)];
    path(ctx, [center, tip], "#263b46", 5);
    if (spoke === 0) dot(ctx, ...tip, 8, marker);
  }
  dot(ctx, x, y, 14, "#263b46");
  dot(ctx, x, y, 8, "#c9d5d6");
}

function drawGearTradeoff({ctx, progress}: GraphicsFrame, scene: GearPairProcess) {
  const [start, end] = scene.timing;
  const [small, large] = scene.teeth;
  const span = 286;
  const module = span / (small + large);
  const rotation = smooth((progress - start) / (end - start)) * 2 * Math.PI;
  const driverMark = "#ffe0a3";
  const drivenMark = "#c0f1f4";
  const backdrop = ctx.createRadialGradient(W / 2, 466, 28, W / 2, 466, 535);
  backdrop.addColorStop(0, "#354a55");
  backdrop.addColorStop(1, "#101b28");
  ctx.fillStyle = backdrop;
  ctx.fillRect(0, 0, W, H);
  text(ctx, "IDEAL GEAR PAIRS", W / 2, 166, "#b9cbd3", 20);
  path(ctx, [[77, 462], [W - 77, 462]], "#607d8a", 1);

  for (const [driver, driven, y, inputLabel, result] of [
    [small, large, 326, "Smaller driver", "Slower output · More torque"],
    [large, small, 588, "Larger driver", "Faster output · Less torque"],
  ] as const) {
    const input: Point = [(W - span) / 2 + module * driver / 2, y];
    const output: Point = [input[0] + span / 2, y];
    path(ctx, [[78, y], [W - 78, y]], "#607d8a", 2);
    text(ctx, inputLabel, W / 2, y - 105, driverMark, 24);
    drawGear(ctx, input, module, driver, rotation, "#ac7650", driverMark);
    drawGear(ctx, output, module, driven, Math.PI - Math.PI / driven - rotation * driver / driven,
      "#57949d", drivenMark);
    if (progress >= start) text(ctx, result, W / 2, y + 117, drivenMark, 24);
  }
}

function drawGearPair(frame: GraphicsFrame, scene: GearPairProcess) {
  if (scene.illustration === "tradeoff") {
    drawGearTradeoff(frame, scene);
    return;
  }
  const {ctx, progress} = frame;
  const [start, end] = scene.timing;
  const [driver, driven] = scene.teeth;
  const module = 378 / (driver + driven);
  const driverRadius = module * driver / 2;
  const drivenRadius = module * driven / 2;
  const y = 466;
  const input: Point = [(W - 378) / 2 + driverRadius, y];
  const output: Point = [input[0] + driverRadius + drivenRadius, y];
  const action = (progress - start) / (end - start);
  const countTeeth = scene.illustration === "tooth-count";
  const turns = countTeeth ? .28 * smooth((action - .58) / .42) : smooth(action);
  const outputTurns = turns * driver / driven;
  const inputRotation = turns * 2 * Math.PI;
  // Start with the driver tooth centered in the driven wheel gap.
  const outputRotation = Math.PI - Math.PI / driven - outputTurns * 2 * Math.PI;
  const driverMark = "#ffe0a3";
  const drivenMark = "#c0f1f4";

  const backdrop = ctx.createRadialGradient(W / 2, y, 30, W / 2, y, 520);
  backdrop.addColorStop(0, "#354a55");
  backdrop.addColorStop(1, "#101b28");
  ctx.fillStyle = backdrop;
  ctx.fillRect(0, 0, W, H);
  path(ctx, [[45, y], [W - 45, y]], "#607d8a", 2);
  for (const [x] of [input, output]) {
    path(ctx, [[x, 293], [x, 630]], "#607d8a", 2);
    path(ctx, [[x - 9, 293], [x + 9, 293]], "#899ea7", 2);
  }

  const roleLabelY = scene.illustration === "meshing" ? 625 : 217;
  text(ctx, "DRIVING GEAR", W * .25, roleLabelY, driverMark, 21);
  text(ctx, "DRIVEN GEAR", W * .75, roleLabelY, drivenMark, 21);
  if (scene.illustration && scene.illustration !== "meshing") {
    text(ctx, "EXAMPLE PAIR", W / 2, 166, "#b9cbd3", 18);
  }
  if (scene.illustration === "relative-size") {
    text(ctx, driver < driven ? "Smaller" : "Larger", W * .25, 250, "#e2e9e8", 22);
    text(ctx, driver < driven ? "Larger" : "Smaller", W * .75, 250, "#e2e9e8", 22);
  } else if (!scene.illustration) {
    text(ctx, `${driver} teeth`, W * .25, 250, "#e2e9e8", 22);
    text(ctx, `${driven} teeth`, W * .75, 250, "#e2e9e8", 22);
  }
  if (scene.torqueAt !== undefined && progress >= scene.torqueAt) {
    const reveal = smooth((progress - scene.torqueAt) * 12);
    const maxTorque = Math.max(driver, driven);
    text(ctx, "IDEAL TORQUE", W / 2, 294, "#e2e9e8", 19);
    for (const [x, torque, color] of [
      [W * .25, driver, driverMark],
      [W * .75, driven, drivenMark],
    ] as const) {
      path(ctx, [[x - 46, 307], [x + 46, 307]], "#627988", 4);
      path(ctx, [[x - 46, 307], [x - 46 + 92 * torque / maxTorque * reveal, 307]], color, 5);
    }
  }
  drawGear(ctx, input, module, driver, inputRotation, "#ac7650", driverMark);
  drawGear(ctx, output, module, driven, outputRotation, "#57949d", drivenMark);
  if (countTeeth) {
    if (action < 0) return;
    const counted = Math.max(0, Math.min(1, action / .58));
    for (const [center, teeth, radius, rotation, color, labelX] of [
      [input, driver, driverRadius, inputRotation, driverMark, W * .25],
      [output, driven, drivenRadius, outputRotation, drivenMark, W * .75],
    ] as const) {
      const marked = Math.floor(teeth * counted);
      // Keep painted tooth tips attached to the wheels once the drive begins.
      for (let tooth = 0; tooth < marked; tooth++) {
        const angle = rotation + tooth * 2 * Math.PI / teeth;
        const radial = radius + module * .32;
        const x = center[0] + radial * Math.cos(angle);
        const y = center[1] + radial * Math.sin(angle);
        dot(ctx, x, y, 4.4, "#22343f");
        dot(ctx, x, y, 3, color);
      }
      text(ctx, `${marked} ${marked === 1 ? "tooth" : "teeth"}`, labelX, 252, color, 27);
    }
    if (counted === 1) {
      text(ctx, `Gear ratio  ${driven} ÷ ${driver}`, W / 2, 300, "#e2e9e8", 27);
    }
    return;
  }
  if (scene.illustration === "meshing" && progress >= start) {
    const contact = input[0] + driverRadius;
    path(ctx, [[contact, y - 24], [contact, y - 144]], "#d8f0ed", 1.5);
    dot(ctx, contact, y, 4, "#f5fffb");
    text(ctx, "Tooth contact", contact, y - 150, "#e2e9e8", 22);
    text(ctx, "Opposite rotation", W / 2, 728, "#e2e9e8", 24);
  }
  for (const {x, count, direction, color} of [
    {x: W * .25, count: turns, direction: 1, color: driverMark},
    {x: W * .75, count: outputTurns, direction: -1, color: drivenMark},
  ]) {
    const readoutY = 678;
    const iconX = x + 65;
    const turnArc = Array.from({length: 13}, (_, index): Point => {
      const angle = (index / 12 * 1.55 - .65) * Math.PI;
      return [iconX + direction * 9 * Math.cos(angle), readoutY + 9 * Math.sin(angle)];
    });
    path(ctx, turnArc, color, 2.5);
    arrow(ctx, turnArc[10], turnArc[12], color, 2.5);
    const readout = scene.illustration === "relative-size"
      ? ((direction === 1) === (driver < driven) ? "Faster" : "Slower")
      : `${count.toFixed(2)} turns`;
    if (!scene.illustration || (scene.illustration === "relative-size" && progress >= start)) {
      text(ctx, readout, x - 11, readoutY + 8, color, 25);
    }
  }
}

function drawRackAndPinion({ctx, progress}: GraphicsFrame, scene: RackAndPinionProcess) {
  const [start, end] = scene.timing;
  const advance = smooth((progress - start) / (end - start));
  const axle: Point = [W / 2, 399];
  const teeth = 16;
  const module = 11;
  const radius = module * teeth / 2;
  const pitch = Math.PI * module;
  const travel = advance * 3 * pitch;
  const rotation = -Math.PI / 2 - travel / radius;
  const pitchY = axle[1] + radius;
  const tipY = pitchY - 1.05 * module;
  const rootY = pitchY + .95 * module;
  const rackTeeth = 9;
  // Put the initial bottom pinion tooth over a gap between rack teeth.
  const rackStart = axle[0] - 6 * pitch;
  const left = rackStart + travel;
  const right = left + rackTeeth * pitch;
  const bottom = rootY + 42;
  const copper = "#ffe0a3";
  const cyan = "#b9eff1";

  const backdrop = ctx.createRadialGradient(axle[0], pitchY, 40, axle[0], pitchY, 535);
  backdrop.addColorStop(0, "#344952");
  backdrop.addColorStop(1, "#101b28");
  ctx.fillStyle = backdrop;
  ctx.fillRect(0, 0, W, H);
  path(ctx, [[axle[0], 263], [axle[0], pitchY]], "#5c7783", 2);
  path(ctx, [[axle[0] - 108, axle[1]], [axle[0] + 108, axle[1]]], "#5c7783", 2);
  ctx.fillStyle = "#14242e";
  ctx.fillRect(49, bottom - 5, W - 98, 35);
  path(ctx, [[49, bottom + 29], [W - 49, bottom + 29]], "#577382", 2);
  for (const x of [63, W - 63]) {
    dot(ctx, x, bottom + 18, 5, "#68808c");
    path(ctx, [[x - 2.5, bottom + 18], [x + 2.5, bottom + 18]], "#20323e", 1.25);
  }

  const steel = ctx.createLinearGradient(0, tipY, 0, bottom);
  steel.addColorStop(0, "#93d9da");
  steel.addColorStop(.53, "#4b8790");
  steel.addColorStop(1, "#315963");
  ctx.beginPath();
  ctx.moveTo(left, rootY);
  for (let tooth = 0; tooth < rackTeeth; tooth++) {
    const center = left + (tooth + .5) * pitch;
    ctx.lineTo(center - .36 * pitch, rootY);
    ctx.lineTo(center - .13 * pitch, tipY);
    ctx.lineTo(center + .13 * pitch, tipY);
    ctx.lineTo(center + .36 * pitch, rootY);
  }
  ctx.lineTo(right, rootY);
  ctx.lineTo(right, bottom);
  ctx.lineTo(left, bottom);
  ctx.closePath();
  ctx.fillStyle = steel;
  ctx.fill();
  ctx.strokeStyle = "#8ac5cc";
  ctx.lineWidth = 1.25;
  ctx.stroke();
  drawGear(ctx, axle, module, teeth, rotation, "#ac7650", copper);

  if (travel > 8) {
    const sweep = Array.from({length: 13}, (_, index): Point => {
      const angle = -Math.PI / 2 - travel / radius * index / 12;
      return [axle[0] + 123 * Math.cos(angle), axle[1] + 123 * Math.sin(angle)];
    });
    path(ctx, sweep, copper, 2.5);
    arrow(ctx, sweep[11], sweep[12], copper, 2.5);
  }
  const markerStart = rackStart + 4 * pitch;
  const markerX = markerStart + travel;
  const readoutY = bottom + 66;
  const marker: Point = [markerX, rootY + 21];
  dot(ctx, ...marker, 6, cyan);
  path(ctx, [marker, [markerX, readoutY]], "#81b9c3", 1.6);
  path(ctx, [[markerStart, readoutY - 8], [markerStart, readoutY + 9]], "#6c8e99", 2);
  if (travel > 8) arrow(ctx, [markerStart, readoutY], [markerX, readoutY], cyan, 2.5);
  text(ctx, "PINION ROTATES", axle[0], 244, copper, 24);
  text(ctx, "RACK SLIDES", axle[0], readoutY + 50, cyan, 24);
}

function drawPendulumComparison(
  {ctx, progress}: GraphicsFrame, scene: PendulumComparisonProcess,
) {
  const [start, end] = scene.timing;
  const elapsed = clamp((progress - start) / (end - start));
  const pivotY = 344;
  const initialAngle = .31;
  const shortLength = 128;
  const backdrop = ctx.createRadialGradient(W / 2, 475, 40, W / 2, 475, 570);
  backdrop.addColorStop(0, "#253e49");
  backdrop.addColorStop(1, "#0b1724");
  ctx.fillStyle = backdrop;
  ctx.fillRect(0, 0, W, H);

  text(ctx, "Equal release angle", W / 2, 230, "#d5e3e9", 25);
  path(ctx, [[W / 2, 259], [W / 2, 730]], "#37515d", 2);
  const pendulums = [
    {x: W * .25, length: shortLength, name: "SHORTER", light: "#ffe2a4", dark: "#9b571d"},
    {x: W * .75, length: shortLength * 2.25, name: "LONGER", light: "#a3edf4", dark: "#205c77"},
  ];
  for (const {x, length, name, light, dark} of pendulums) {
    // For small swings the period is proportional to the square root of length.
    const cycles = elapsed * 3 * Math.sqrt(shortLength / length);
    const angle = initialAngle * Math.cos(2 * Math.PI * cycles);
    const bobAt = (a: number): Point => [
      x + length * Math.sin(a), pivotY + length * Math.cos(a),
    ];
    const bob = bobAt(angle);
    const swingArc = Array.from({length: 25}, (_, index) =>
      bobAt(initialAngle * (index / 12 - 1)));

    text(ctx, name, x, 298, light, 24);
    path(ctx, [[x, pivotY], [x, pivotY + length + 29]], "#415f6c", 2);
    path(ctx, swingArc, "#68838d", 2);
    path(ctx, [[x - 69, pivotY - 9], [x + 69, pivotY - 9]], "#121f2d", 16);
    path(ctx, [[x - 69, pivotY - 13], [x + 69, pivotY - 13]], "#7d939c", 3);
    path(ctx, [[x, pivotY], bob], "#c2d0d5", 3);
    dot(ctx, x, pivotY, 9, "#121f2d");
    dot(ctx, x, pivotY, 4, "#9fb0b6");

    const material = ctx.createRadialGradient(bob[0] - 5, bob[1] - 8, 2, ...bob, 20);
    material.addColorStop(0, light);
    material.addColorStop(1, dark);
    ctx.fillStyle = material;
    ctx.beginPath();
    ctx.arc(...bob, 19, 0, 2 * Math.PI);
    ctx.fill();

    const completed = Math.floor(cycles + 1e-9);
    text(ctx, `${completed} ${completed === 1 ? "cycle" : "cycles"}`, x, 712, light, 29);
  }
}

function drawEccentricCam({ctx, progress}: GraphicsFrame, scene: EccentricCamProcess) {
  const [start, end] = scene.timing;
  const angle = 2 * Math.PI * smooth((progress - start) / (end - start));
  const axle: Point = [234, 584];
  const offset = 54;
  const radius = 122;
  const center: Point = [axle[0] + offset * Math.sin(angle), axle[1] + offset * Math.cos(angle)];
  // A horizontal follower meets the upper tangent of the rotating circle.
  const contactY = center[1] - radius;
  const high = axle[1] - radius - offset;
  const low = axle[1] - radius + offset;
  const cyan = "#a4eff2";
  const copper = "#ffc783";
  const backdrop = ctx.createRadialGradient(...axle, 45, 270, 470, 540);
  backdrop.addColorStop(0, "#293e48");
  backdrop.addColorStop(1, "#0c1621");
  ctx.fillStyle = backdrop;
  ctx.fillRect(0, 0, W, H);

  path(ctx, [[axle[0], 237], [axle[0], 782]], "#4b6670", 1.5);
  const material = ctx.createLinearGradient(124, 435, 360, 710);
  material.addColorStop(0, "#ffd49e");
  material.addColorStop(.38, "#bf7c43");
  material.addColorStop(1, "#492e2a");
  ctx.fillStyle = material;
  ctx.beginPath();
  ctx.arc(...center, radius, 0, 2 * Math.PI);
  ctx.fill();
  ctx.strokeStyle = copper;
  ctx.lineWidth = 2;
  ctx.stroke();
  for (let index = 0; index < 3; index++) {
    const spoke = angle + index * 2 * Math.PI / 3;
    const x = center[0] + 98 * Math.sin(spoke);
    const y = center[1] + 98 * Math.cos(spoke);
    dot(ctx, x, y, 6, "#633b29");
    dot(ctx, x - 1, y - 1, 2, "#e8ab74");
  }
  path(ctx, [axle, center], "#603c2b", 4);
  dot(ctx, ...center, 7, "#ffe7b6");
  dot(ctx, ...axle, 17, "#13232e");
  dot(ctx, ...axle, 8, "#afc0c5");

  // The stem slides through a stationary guide. The shoe spans the full orbit.
  ctx.fillStyle = "#437988";
  ctx.fillRect(axle[0] - 13, contactY - 177, 26, 165);
  ctx.fillStyle = "#92d6dc";
  ctx.fillRect(axle[0] - 9, contactY - 177, 5, 165);
  ctx.fillRect(axle[0] - 79, contactY - 13, 158, 13);
  path(ctx, [[axle[0] - 79, contactY], [axle[0] + 79, contactY]], cyan, 2);
  ctx.fillStyle = "#223846";
  ctx.fillRect(axle[0] - 57, 351, 44, 27);
  ctx.fillRect(axle[0] + 13, 351, 44, 27);
  path(ctx, [[axle[0] - 57, 351], [axle[0] - 13, 351]], "#738b97", 2);
  path(ctx, [[axle[0] + 13, 351], [axle[0] + 57, 351]], "#738b97", 2);
  dot(ctx, axle[0] - 36, 364, 4, "#93a6aa");
  dot(ctx, axle[0] + 36, 364, 4, "#93a6aa");
  dot(ctx, center[0], contactY, 5, "#fff1c0");

  const scaleX = 413;
  path(ctx, [[scaleX, high], [scaleX, low]], "#698c98", 2);
  for (const y of [high, low]) {
    path(ctx, [[scaleX - 7, y], [scaleX + 7, y]], "#98b4bf", 2);
  }
  path(ctx, [[axle[0] + 85, contactY], [scaleX, contactY]], "#7baeb8", 1.5);
  dot(ctx, scaleX, contactY, 5, cyan);
  text(ctx, "FOLLOWER TRAVEL", 413, 383, cyan, 18);
  text(ctx, "FIXED AXLE", 457, 632, "#d4e1e6", 18);
  path(ctx, [[axle[0] + 20, axle[1]], [434, axle[1]], [457, 610]], "#a7bac3", 1.5);
  text(ctx, "OFF-CENTER CAM", axle[0], 814, copper, 24);
}

const SEA_ROUTE: ProcessStream["path"] = [[.23, .68], [.78, .57], [.72, .28]];
const STORM_ROUTE: ProcessStream["path"] = [[.30, .68], [.62, .56], [.74, .27]];
const LANDFALL_ROUTE: ProcessStream["path"] = [[.24, .56], [.44, .36], [.70, .34]];

const DEPARTURE_ROUTE: ProcessStream["path"] = [[.70, .34], [.47, .42], [.25, .65]];
const FLEET_ROUTE: ProcessStream["path"] = [[.38, .36], [.54, .46], [.66, .62]];
const HEADLAND_ROUTE: ProcessStream["path"] = [[.51, .27], [.48, .49], [.71, .63]];

function drawSeaVoyage(
  frame: GraphicsFrame,
  { timing, stormAt, courseAt, landfall, departure, boarding, coastLayout, fleetSize }: SeaVoyageProcess,
) {
  if (boarding) {
    drawVoyageBoarding(frame, timing);
    return;
  }
  const { ctx, progress, seconds } = frame;
  const [start, end] = timing;
  const travel = smooth((progress - start) / (end - start));
  const storm = stormAt === undefined ? 0 : smooth((progress - stormAt) * 7);
  const coastal = landfall || departure;
  const headlands = departure && coastLayout === "headlands";
  const offshoreRoute = courseAt === undefined ? SEA_ROUTE : STORM_ROUTE;
  const route = headlands ? HEADLAND_ROUTE
    : departure ? DEPARTURE_ROUTE : landfall ? LANDFALL_ROUTE : fleetSize ? FLEET_ROUTE : offshoreRoute;
  const shipAt = (at: number): Point => {
    const [x, y] = along(route, smooth((at - start) / (end - start)));
    const drift = courseAt === undefined ? 0 : smooth((at - courseAt) / (end - courseAt));
    return place([x - .34 * drift, y + .06 * drift]);
  };
  const [routeX, routeY] = courseAt === undefined ? place(along(route, travel)) : shipAt(progress);
  const waveCount = 7;
  const waveSlope = -.23;
  const waveTop = -190;
  const waveRange = H + 370;
  const waveTravel = seconds * .11;
  const waterline = (routeY - waveTop - routeX * waveSlope) / waveRange;
  const swellPhase = 2 * Math.PI * waveCount * (waveTravel - waterline);
  const x = routeX + storm * 6 * Math.sin(swellPhase);
  const y = routeY - storm * 11 * Math.cos(swellPhase);
  const [origin, bend, destination] = route.map(place);
  let routeHeading = Math.atan2(
    mix(bend[1] - origin[1], destination[1] - bend[1], travel),
    mix(bend[0] - origin[0], destination[0] - bend[0], travel),
  );
  if (courseAt !== undefined) {
    const sampleAt = Math.max(start + .01, Math.min(end - .01, progress));
    const [fromX, fromY] = shipAt(sampleAt - .01);
    const [toX, toY] = shipAt(sampleAt + .01);
    routeHeading = Math.atan2(toY - fromY, toX - fromX);
  }
  const heading = routeHeading + storm * .24 * Math.sin(swellPhase);
  const scale = coastal ? 1.35 : courseAt !== undefined ? 1.28 : 1;
  const sea = ctx.createLinearGradient(0, 0, W, H);
  sea.addColorStop(0, "#08273c");
  sea.addColorStop(.48, "#196b76");
  sea.addColorStop(1, "#091d34");
  ctx.fillStyle = sea;
  ctx.fillRect(0, 0, W, H);

  // Shallows and headlands give the ship fixed landmarks at either end of the shot.
  const shores = headlands ? [[[31, 284], 19], [[508, 202], 63]] as const
    : coastal ? [[[550, 298], 47]] as const
    : fleetSize ? [[[-41, 248], 19], [[556, 152], 63]] as const
    : [[[-37, 700], 13], [[528, 192], 47]] as const;
  const nearShore = (x: number, y: number, reach: number) => (
    shores.some(([[sx, sy]]) => Math.hypot(x - sx, (y - sy) / 1.34) < reach)
  );
  for (const [shore, phase] of shores) {
    const [sx, sy] = shore;
    const shallows = ctx.createRadialGradient(sx, sy, 42, sx, sy, 216);
    shallows.addColorStop(0, "#68c6a4c0");
    shallows.addColorStop(1, "#68c6a400");
    ctx.fillStyle = shallows;
    ctx.fillRect(sx - 216, sy - 216, 432, 432);
    const outline: Point[] = Array.from({ length: 32 }, (_, i) => {
      const angle = i * Math.PI / 16;
      const radius = 94 + 28 * Math.cos(3 * angle + phase) + 13 * seed(phase + i);
      return [sx + radius * Math.cos(angle), sy + 1.34 * radius * Math.sin(angle)];
    });
    if (landfall) {
      const breaks = [
        [5, 12, .07], [10, 17, .38], [15, 22, .67], [20, 26, .18],
        [8, 13, .59], [18, 22, .89],
      ];
      for (const [first, last, offset] of breaks) {
        const crest = fract(seconds * .59 + offset);
        const reach = mix(1.29, 1.02, smooth(crest));
        const foam: Point[] = outline.slice(first, last).map(([px, py], index) => {
          const bow = .024 * Math.sin(Math.PI * index / (last - first - 1));
          return [mix(sx, px, reach + bow), mix(sy, py, reach + bow)];
        });
        ctx.globalAlpha = smooth(crest / .25) * (1 - smooth((crest - .8) / .2));
        path(ctx, foam, "#d7efc54a", mix(3, 10, crest));
        path(ctx, foam, "#e3fff3bb", mix(1.15, 2.1, crest));
      }
      ctx.globalAlpha = 1;
    }
    const land = ctx.createLinearGradient(sx - 96, sy - 132, sx + 96, sy + 132);
    land.addColorStop(0, headlands ? "#b3a798" : landfall ? "#b0ad79" : "#9da66d");
    land.addColorStop(.44, headlands ? "#756b63" : "#456d58");
    land.addColorStop(1, headlands ? "#373d42" : "#29433c");
    ctx.beginPath();
    ctx.moveTo(...outline[0]);
    outline.slice(1).forEach((point) => ctx.lineTo(...point));
    ctx.lineTo(...outline[0]);
    ctx.fillStyle = land;
    ctx.fill();
    if (coastal) {
      ctx.strokeStyle = landfall ? "#d2b672a6" : "#c1ba8055";
      ctx.lineWidth = landfall ? 22 : 18;
      ctx.stroke();
    }
    ctx.strokeStyle = headlands ? "#c9b8a4" : "#dec78b";
    ctx.lineWidth = 2.2;
    ctx.stroke();
    if (headlands) {
      // Receding rock shelves keep their position as the wake leaves the passage.
      for (const inset of [.79, .59, .40]) {
        const shelf: Point[] = outline.map(([px, py]) => [mix(sx, px, inset), mix(sy, py, inset)]);
        path(ctx, [...shelf, shelf[0]], "#292d3260", 5);
        path(ctx, shelf.slice(7, 26), "#e2ceab65", 2);
      }
    }
  }

  // Short broken highlights stay in open water and show the texture moving under the hull.
  for (let i = 0; i < 83; i++) {
    const wx = 77 + seed(i * 3) * 384 + 8 * Math.sin(seconds * .65 + i);
    const wy = 116 + seed(i * 3 + 1) * 636;
    if (nearShore(wx, wy, 141)) continue;
    const width = 3 + seed(i * 3 + 2) * 13;
    ctx.globalAlpha = .10 + .22 * (.5 + .5 * Math.sin(seconds * 1.8 + i));
    path(ctx, [[wx - width, wy + 2], [wx, wy], [wx + width, wy + 1]], "#b0e1d3", 1.35);
  }
  if (storm > 0) {
    ctx.globalAlpha = .34 * storm;
    ctx.fillStyle = "#070f24";
    ctx.fillRect(0, 0, W, H);
    for (let i = 0; i < 32; i++) {
      const wx = 77 + 384 * fract(seed(i * 7) + seconds * .19);
      const wy = 136 + 596 * fract(seed(i * 7 + 1) + seconds * .097);
      if (nearShore(wx, wy, 146)) continue;
      const length = 9 + seed(i * 7 + 2) * 26;
      ctx.globalAlpha = storm * .52 * (.5 + .5 * Math.sin(seconds * 4 + i));
      ctx.beginPath();
      ctx.moveTo(wx, wy);
      ctx.quadraticCurveTo(wx + length * .49, wy - 10, wx + length, wy - 4);
      ctx.strokeStyle = "#c8f2e9";
      ctx.lineWidth = 2;
      ctx.stroke();
    }
    // Swells cross the water between fixed shores. Sample the same field
    // at the hull so it pitches as the crests pass beneath it.
    for (let band = 0; band < waveCount; band++) {
      const crestY = waveTop + waveRange * fract(waveTravel + band / waveCount);
      for (let fragment = 0; fragment < 3; fragment++) {
        const id = band * 3 + fragment;
        const crestX = 17 + fragment * 185 + (seed(id + 94) - .5) * 52;
        const span = 55 + seed(id + 188) * 44;
        const y = crestY + crestX * waveSlope;
        if (y < -60 || y > H + 80) continue;
        const shoreDistance = Math.min(...shores.map(([[sx, sy]]) => (
          Math.hypot(crestX - sx, (y - sy) / 1.34)
        )));
        const openWater = smooth((shoreDistance - 150) / 52);
        if (!openWater) continue;
        const left: Point = [crestX - span, y - span * waveSlope + 8];
        const right: Point = [crestX + span, y + span * waveSlope + 5];
        ctx.globalAlpha = storm * openWater * (.53 + seed(id + 72) * .40);
        ctx.beginPath();
        ctx.moveTo(...left);
        ctx.quadraticCurveTo(crestX - 14, y - 12, ...right);
        ctx.quadraticCurveTo(crestX + 18, y + 47, ...left);
        ctx.fillStyle = "#4b788d";
        ctx.fill();
        ctx.beginPath();
        ctx.moveTo(crestX - span * .58, y - span * .58 * waveSlope + 1);
        ctx.quadraticCurveTo(crestX - 8, y - 9, crestX + span * .57, y + span * .57 * waveSlope + 1);
        ctx.strokeStyle = "#c1e6e3";
        ctx.lineWidth = 2.6;
        ctx.stroke();
      }
    }
    for (let i = 0; i < 38; i++) {
      const phase = fract(seconds * 2.4 + seed(i * 19 + 1));
      const rainX = seed(i * 19 + 2) * W - phase * 42;
      const rainY = seed(i * 19 + 3) * H + phase * 90;
      ctx.globalAlpha = storm * Math.sin(phase * Math.PI) * .29;
      path(ctx, [[rainX, rainY], [rainX - 8, rainY + 21]], "#bee1e8", 1.45);
    }
  }
  ctx.globalAlpha = 1;

  // Keep the projected course fixed once the ship starts to leave it.
  if (courseAt !== undefined && progress > courseAt) {
    const junction = smooth((courseAt - start) / (end - start));
    ctx.globalAlpha = smooth((progress - courseAt) * 7) * .66;
    for (let i = 0; i < 7; i++) {
      const t = mix(junction, 1, i / 7);
      const tip = mix(junction, 1, (i + .54) / 7);
      path(ctx, [place(along(route, t)), place(along(route, tip))], "#9bbcc2", 2.7);
    }
    ctx.globalAlpha = 1;
  }

  // Followers take staggered positions in the same crossing, behind the larger lead ship.
  for (let index = (fleetSize ?? 1) - 2; index >= 0; index--) {
    const row = Math.floor(index / 4);
    const lane = index % 4;
    const delay = .02 + row * .035 + lane * .009;
    const followerTravel = smooth((progress - start - delay) / (end - start - delay));
    const [fx, fy] = place(along(route, followerTravel));
    const lateral = (lane - 1.5) * 57 + (row % 2 ? 16 : 0);
    const lag = 64 + row * 57 + (lane % 2) * 16;
    const followerHeading = heading + .05 * Math.sin(seconds * 1.6 + index);
    const followerScale = .56 - row * .065;
    drawVoyageShip(ctx, [
      fx + lateral,
      fy - lag + 2 * Math.sin(seconds * 2.1 + index),
    ], followerHeading, followerScale, seconds + index * .19, followerTravel, 0);
  }
  drawVoyageShip(ctx, [x, y], heading, scale, seconds, travel, storm,
    departure ? mix(.10, 1, smooth((progress - start) * 7)) : undefined);
}

function drawVoyageShip(
  ctx: CanvasRenderingContext2D,
  [x, y]: Point,
  heading: number,
  scale: number,
  seconds: number,
  travel: number,
  storm: number,
  departureSail?: number,
) {
  const local = (forward: number, across: number): Point => [
    x + forward * scale * Math.cos(heading) - across * scale * Math.sin(heading),
    y + forward * scale * Math.sin(heading) + across * scale * Math.cos(heading),
  ];
  const wake = Math.min(1, 5 * travel, 5 * (1 - travel));
  for (const side of [-1, 1]) {
    for (let i = 0; i < 5; i++) {
      const phase = fract(seconds * 1.08 + i / 5);
      ctx.globalAlpha = wake * (1 - phase) * .82;
      const aft = -24 - phase * 58;
      ctx.beginPath();
      ctx.moveTo(...local(aft, side * (12 + phase * 23)));
      ctx.quadraticCurveTo(...local(aft + 10, side * (8 + phase * 14)), ...local(aft + 15, side * 8));
      ctx.strokeStyle = "#d6fff0";
      ctx.lineWidth = 2.6 - phase;
      ctx.stroke();
    }
  }
  ctx.globalAlpha = 1;

  const hull = ctx.createLinearGradient(...local(0, -19), ...local(0, 19));
  hull.addColorStop(0, "#df9e64");
  hull.addColorStop(.55, "#875232");
  hull.addColorStop(1, "#38251e");
  ctx.beginPath();
  ctx.moveTo(...local(40, 0));
  ctx.quadraticCurveTo(...local(14, -24), ...local(-25, -14));
  ctx.quadraticCurveTo(...local(-45, 0), ...local(-25, 14));
  ctx.quadraticCurveTo(...local(14, 24), ...local(40, 0));
  ctx.fillStyle = hull;
  ctx.fill();
  ctx.strokeStyle = "#201e24";
  ctx.lineWidth = 2;
  ctx.stroke();
  path(ctx, [local(-30, 0), local(34, 0)], "#e5ba7a", 2);
  path(ctx, [local(-12, -16), local(-7, 19)], "#392a25", 3);

  const billow = 2 * Math.sin(seconds * 2.6) + storm * 5 * Math.sin(seconds * 6);
  // A furled sail opens as the vessel pulls away from the fixed coast.
  const sail = departureSail ?? 1;
  const canvas = ctx.createLinearGradient(...local(-11, -22), ...local(18, 18));
  canvas.addColorStop(0, "#fcf4ce");
  canvas.addColorStop(.76, "#dfc28c");
  canvas.addColorStop(1, "#a67858");
  const sailEdge = departureSail === undefined ? 31 + billow : -12 + (43 + billow) * sail;
  ctx.beginPath();
  ctx.moveTo(...local(-12, -18));
  ctx.quadraticCurveTo(...local(sailEdge, -13), ...local(-7, 19));
  ctx.quadraticCurveTo(...local(-9 + 6 * sail, 1), ...local(-12, -18));
  ctx.fillStyle = canvas;
  ctx.fill();
  path(ctx, [local(-12, -18), local(-7, 19)], "#725139", 1.7);
}

function drawVoyageBoarding({ ctx, progress, seconds }: GraphicsFrame, [start, end]: Point) {
  const action = clamp((progress - start) / (end - start));
  const travel = smooth((action - .65) / .35);
  const bow = mix(-Math.PI / 2, -.60, travel);
  const center: Point = [mix(291, 430, travel), mix(402, 245, travel)];

  const water = ctx.createLinearGradient(0, 0, W, H);
  water.addColorStop(0, "#0c3445");
  water.addColorStop(.45, "#337b78");
  water.addColorStop(1, "#102d41");
  ctx.fillStyle = water;
  ctx.fillRect(0, 0, W, H);
  const bank: Point[] = [[0, 0], [94, 0], [99, 143], [68, 275], [98, 414], [78, 594], [34, H], [0, H]];
  const stone = ctx.createLinearGradient(0, 0, 112, 70);
  stone.addColorStop(0, "#555d4b");
  stone.addColorStop(1, "#a88c63");
  path(ctx, bank.slice(1, -1).map(([x, y]) => [x + 10, y]), "#acd6a875", 17);
  ctx.fillStyle = stone;
  ctx.beginPath();
  ctx.moveTo(...bank[0]);
  bank.slice(1).forEach((point) => ctx.lineTo(...point));
  ctx.fill();
  for (let i = 0; i < 24; i++) {
    const x = 12 + seed(i * 9 + 1) * 48;
    const y = seed(i * 9 + 2) * H;
    path(ctx, [[x, y], [x + 11, y - 4], [x + 20, y]], "#d6bf8b50", 2);
  }
  for (let i = 0; i < 42; i++) {
    const x = 123 + seed(i * 7) * 388 + 5 * Math.sin(seconds * 1.1 + i);
    const y = seed(i * 7 + 1) * H;
    ctx.globalAlpha = .08 + .15 * (.5 + .5 * Math.sin(seconds * 1.7 + i));
    path(ctx, [[x, y], [x + 14, y - 1], [x + 26, y]], "#e1efcb", 1.6);
  }
  ctx.globalAlpha = 1;

  const dockY = 453;
  const pierEnd = 179;
  ctx.fillStyle = "#3c3d376f";
  ctx.fillRect(29, dockY + 12, 158, 54);
  for (let x = 25; x < pierEnd; x += 11) {
    ctx.fillStyle = x % 3 === 0 ? "#9e7854" : "#b89162";
    ctx.fillRect(x, dockY - 24, 9, 64);
  }
  for (const y of [dockY - 19, dockY + 34]) {
    path(ctx, [[27, y], [pierEnd, y]], "#624832", 3);
    ctx.fillStyle = "#584438";
    ctx.fillRect(pierEnd - 8, y - 5, 12, 11);
  }
  const ramp = mix(262, pierEnd, smooth((action - .55) / .10));
  path(ctx, [[pierEnd - 1, dockY + 4], [ramp, dockY + 4]], "#433a31", 29);
  path(ctx, [[pierEnd - 1, dockY], [ramp, dockY]], "#dbb584", 21);
  path(ctx, [[pierEnd - 1, dockY - 7], [ramp, dockY - 7]], "#886843", 1.6);

  drawVoyageShip(ctx, center, bow, 2.05, seconds, travel, 0, mix(.14, 1, smooth((action - .60) * 6)));
  const coats = ["#d6b478", "#6bb5b1", "#be8063"];
  for (let i = 0; i < coats.length; i++) {
    const walking = clamp((action - i * .085) / .36);
    const onDeck = smooth((walking - .79) / .21);
    const deck: Point = [
      center[0] - (44 + 11 * i) * Math.cos(bow) + (i - 1) * 9 * Math.sin(bow),
      center[1] - (44 + 11 * i) * Math.sin(bow) - (i - 1) * 9 * Math.cos(bow),
    ];
    const x = mix(mix(130 - i * 32, 266, walking), deck[0], onDeck);
    const y = mix(dockY + i * 2, deck[1], onDeck);
    const step = Math.sin(walking * (i + 5) * Math.PI * 2) * (1 - onDeck);
    path(ctx, [[x - 8 - step * 4, y + 7], [x + 9, y + 7]], "#141f25a0", 7);
    path(ctx, [[x - 5, y - 2], [x - 6 + step * 6, y + 8]], "#36343b", 4.8);
    path(ctx, [[x - 4, y], [x - 6 - step * 6, y + 7]], "#36343b", 4.8);
    path(ctx, [[x - 3, y - 5], [x + 2, y + 5]], "#322c2c", 16);
    path(ctx, [[x - 3, y - 5], [x + 2, y + 5]], coats[i], 12);
    ctx.fillStyle = "#e2b899";
    ctx.beginPath();
    ctx.arc(x + 5, y - 6, 6, 0, Math.PI * 2);
    ctx.fill();
  }
}

function drawFreezingBasin(
  ctx: CanvasRenderingContext2D,
  x: number,
  width: number,
  frozen: number,
  fromBed: boolean,
  seconds: number,
) {
  const top = 386;
  const depth = 286;
  const halfWidth = width * .5;
  const basinPoint = (depthFraction: number, across: number): Point => [
    x + halfWidth * mix(.86, .46, depthFraction) * across,
    top + depth * depthFraction,
  ];
  const band = (above: number, below: number, fill: string | CanvasGradient) => {
    ctx.beginPath();
    ctx.moveTo(...basinPoint(above, -1));
    ctx.lineTo(...basinPoint(above, 1));
    ctx.lineTo(...basinPoint(below, 1));
    ctx.lineTo(...basinPoint(below, -1));
    ctx.fillStyle = fill;
    ctx.fill();
  };
  const soil = ctx.createLinearGradient(x - halfWidth, top, x + halfWidth, top + depth + 36);
  soil.addColorStop(0, "#837766");
  soil.addColorStop(.4, "#4c514b");
  soil.addColorStop(1, "#252d34");
  ctx.beginPath();
  ctx.moveTo(x - halfWidth, top - 34);
  ctx.quadraticCurveTo(x - halfWidth * .92, top - 26, ...basinPoint(0, -.75));
  ctx.lineTo(...basinPoint(0, .75));
  ctx.quadraticCurveTo(x + halfWidth * .91, top - 24, x + halfWidth, top - 41);
  ctx.lineTo(x + halfWidth, top + depth + 48);
  ctx.lineTo(x - halfWidth, top + depth + 48);
  ctx.fillStyle = soil;
  ctx.fill();
  for (const [offset, color] of [[14, "#b8aa8959"], [35, "#a79b7849"], [61, "#17263093"]] as const) {
    const stratum: Point[] = Array.from({ length: 21 }, (_, i) => [
      x - halfWidth + i * width / 20,
      top + depth + offset - 38 * Math.cos((i - 10) * .15) + seed(i + offset) * 5,
    ]);
    path(ctx, stratum, color, 2);
  }
  const water = ctx.createLinearGradient(x, top, x, top + depth);
  water.addColorStop(0, "#287e99");
  water.addColorStop(.48, "#1c526e");
  water.addColorStop(1, "#132d46");
  band(0, 1, water);
  const front = fromBed ? 1 - frozen : frozen;
  if (frozen > 0) {
    const ice = ctx.createLinearGradient(x - halfWidth, top, x + halfWidth, top + depth);
    ice.addColorStop(0, "#caf2ec");
    ice.addColorStop(.53, "#74b7ce");
    ice.addColorStop(1, "#3d81a0");
    band(fromBed ? front : 0, fromBed ? 1 : front, ice);
  }

  // Suspended marks travel only in liquid. Crystalline facets stay where the front formed them.
  for (let i = 0; i < 54; i++) {
    const level = .034 + .92 * seed(i * 5);
    const lateral = .79 * (2 * seed(i * 5 + 1) - 1);
    const iceDepth = fromBed ? level - front : front - level;
    if (iceDepth >= 0) {
      const [px, py] = basinPoint(level, lateral);
      const scale = smooth(iceDepth * 18) * (3 + 9 * seed(i * 5 + 2));
      path(ctx, [[px - scale * .4, py + scale], [px, py], [px + scale, py - scale * .34]],
        i % 3 === 0 ? "#f8ffef85" : "#2b6f8e88", 1);
    } else {
      const [px, py] = basinPoint(level, lateral + .09 * Math.sin(seconds * 1.2 + i));
      path(ctx, [[px - 3, py + 1], [px + 4, py]], "#a0d9e65d", 1);
    }
  }
  path(ctx, [basinPoint(0, -1), basinPoint(0, 1)], "#d5f7eb", 2.3);
  if (frozen > 0) {
    const edge = Array.from({ length: 18 }, (_, i): Point => {
      const [px, py] = basinPoint(front, 2 * i / 17 - 1);
      return [px, py + (i === 0 || i === 17 ? 0 : (seed(i + 12) - .5) * 6)];
    });
    path(ctx, edge, "#e4fbf4", 2);
  }
  text(ctx, fromBed ? "HYPOTHETICAL" : "SURFACE FREEZING", x, top - 88, "#ecf5ec", width < 250 ? 18 : 23);
}

function drawFreezingFront(frame: GraphicsFrame, scene: FreezingFrontProcess) {
  const { ctx, seconds, progress } = frame;
  const [start, end] = scene.timing;
  const coverage = smooth((progress - start) / (end - start)) * .67;
  const dusk = ctx.createLinearGradient(0, 0, W, H);
  dusk.addColorStop(0, "#253952");
  dusk.addColorStop(.52, "#42636e");
  dusk.addColorStop(1, "#101c28");
  ctx.fillStyle = dusk;
  ctx.fillRect(0, 0, W, H);
  drawLitTerrain(ctx, [.24, .27], -.26);
  if (scene.direction === "compare") {
    drawFreezingBasin(ctx, 144, 220, coverage, false, seconds);
    drawFreezingBasin(ctx, 396, 220, coverage, true, seconds);
  } else {
    drawFreezingBasin(ctx, W / 2, 435, coverage, scene.direction === "bed", seconds);
  }
}

const TRAIL_ROUTE: ProcessStream["path"] = [[.16, .675], [.49, .625], [.82, .43]];

function drawTrailTraverse(frame: GraphicsFrame, { timing }: TrailTraverseProcess) {
  const { ctx, progress } = frame;
  const [start, end] = timing;
  const travel = smooth((progress - start) / (end - start));
  const [x, ground] = place(along(TRAIL_ROUTE, travel));
  const [lower, , upper] = TRAIL_ROUTE.map(place);
  const groundAt = (px: number) => place(along(TRAIL_ROUTE, clamp((px - lower[0]) /
    (upper[0] - lower[0]))))[1];
  const sky = ctx.createLinearGradient(0, 0, W, H * .83);
  sky.addColorStop(0, "#243751");
  sky.addColorStop(.42, "#638488");
  sky.addColorStop(1, "#dfad7e");
  ctx.fillStyle = sky;
  ctx.fillRect(0, 0, W, H);
  drawLitTerrain(ctx, [.71, .24], -.27);

  const hillside = ctx.createLinearGradient(W, H * .42, 0, H);
  hillside.addColorStop(0, "#8a886c");
  hillside.addColorStop(.35, "#625b51");
  hillside.addColorStop(1, "#29292f");
  const trail: Point[] = Array.from({ length: 28 }, (_, i) => {
    const px = i * W / 27;
    return [px, groundAt(px) + 2];
  });
  ctx.beginPath();
  ctx.moveTo(...trail[0]);
  trail.slice(1).forEach((point) => ctx.lineTo(...point));
  ctx.lineTo(W, H);
  ctx.lineTo(0, H);
  ctx.fillStyle = hillside;
  ctx.fill();
  path(ctx, trail, "#c6ac7b", 3);
  for (const distance of [21, 54, 96]) {
    const stratum: Point[] = trail.map(([px, py], i) =>
      [px, py + distance + (seed(i + distance) - .5) * 11]);
    path(ctx, stratum, "#211f2980", 2.5);
  }
  for (let i = 0; i < 55; i++) {
    const px = W * seed(i + 160);
    const py = groundAt(px) + 12 + 116 * seed(i + 240);
    const width = 1.5 + 4 * seed(i + 317);
    path(ctx, [[px - width, py], [px, py - 2], [px + width, py]], "#d8c29373", 1);
  }

  const stride = (upper[0] - lower[0]) / 10;
  const phase = travel * 10;
  const walking = Math.min(1, 12 * travel, 12 * (1 - travel));
  const hips: Point = [x, ground - 43 + walking * 2 * Math.cos(phase * Math.PI * 4)];
  const shoulder: Point = [hips[0] + 9, hips[1] - 31];
  const head: Point = [shoulder[0] + 4, shoulder[1] - 17];
  const drawLeg = (offset: number, color: string) => {
    const step = fract(phase + offset);
    const swing = clamp((step - .55) / .45);
    const horizontal = step < .55 ? .275 - step : mix(-.275, .275, smooth(swing));
    const footX = x + horizontal * stride;
    const lift = 10 * Math.sin(swing * Math.PI);
    const ankle: Point = [footX, groundAt(footX) - 5 - lift];
    const knee: Point = [mix(hips[0], ankle[0], .57) + 5 + lift * .4,
      mix(hips[1], ankle[1], .55)];
    path(ctx, [hips, knee, ankle], color, 7);
    path(ctx, [ankle, [ankle[0] + 8, ankle[1] + 2]], "#24242a", 5);
  };
  const drawArm = (offset: number, color: string) => {
    const reach = 13 * Math.sin((phase + offset) * Math.PI * 2);
    const elbow: Point = [shoulder[0] + reach * .67 - 5, shoulder[1] + 15];
    path(ctx, [shoulder, elbow, [elbow[0] + reach * .6 + 7, elbow[1] + 12]], color, 5.5);
  };
  ctx.lineCap = "round";
  ctx.lineJoin = "round";
  drawLeg(0, "#4e3439");
  drawArm(.5, "#76584b");
  drawLeg(.5, "#6d4c45");
  path(ctx, [hips, shoulder], "#c4865c", 17);
  path(ctx, [[hips[0] - 8, hips[1] - 12], [shoulder[0] - 12, shoulder[1] - 1]], "#6c4e51", 12);
  drawArm(0, "#d1a27a");
  dot(ctx, ...head, 9.5, "#d8b390");
  path(ctx, [[head[0] - 10, head[1] - 5], [head[0] - 3, head[1] - 10],
    [head[0] + 6, head[1] - 8]], "#493738", 5);
  ctx.lineCap = "butt";
  ctx.lineJoin = "miter";
}

export function drawProcess(frame: GraphicsFrame, scene: ProcessScene) {
  if (scene.setting === "drink-and-sleep") {
    drawDrinkAndSleep(frame, scene.timing, scene.sleepAt, scene.oneEye);
    return;
  }
  if (scene.setting === "dog-recognition") {
    drawDogRecognition(frame, scene.timing, scene.recognitionAt);
    return;
  }
  if (scene.setting === "human-to-swine") {
    drawHumanToSwine(frame, scene.timing);
    return;
  }
  if (scene.setting === "trail-traverse") {
    drawTrailTraverse(frame, scene);
    return;
  }
  if (scene.setting === "freezing-front") {
    drawFreezingFront(frame, scene);
    return;
  }
  if (scene.setting === "sea-voyage") {
    drawSeaVoyage(frame, scene);
    return;
  }
  const { ctx, progress, seconds } = frame;
  let channelExtent = 1;
  if (scene.setting === "channel" && scene.cutaway) {
    const [start, end] = scene.cutaway.timing;
    channelExtent = smooth((progress - start) / (end - start));
  }
  if (scene.setting !== "pulley" && scene.setting !== "lever" && scene.setting !== "gear-pair"
      && scene.setting !== "rack-and-pinion" && scene.setting !== "pendulum-comparison"
      && scene.setting !== "eccentric-cam") {
    drawSetting(frame, scene, channelExtent);
  }
  if (scene.setting === "optics") {
    const wide = scene.wideView;
    if (wide && progress >= wide.at) {
      drawLitTerrain(ctx, wide.light);
      drawCloudBank(ctx, wide.cloud, seconds * (progress - wide.at) / progress, wide.light);
      return;
    }
    drawOptics(ctx, progress, scene);
  } else if (scene.setting === "liquid-level") {
    drawLiquidLevel(frame, scene.level);
  } else if (scene.setting === "pulley") {
    drawPulley(frame, scene);
  } else if (scene.setting === "lever") {
    drawLever(frame, scene);
  } else if (scene.setting === "gear-pair") {
    drawGearPair(frame, scene);
  } else if (scene.setting === "rack-and-pinion") {
    drawRackAndPinion(frame, scene);
  } else if (scene.setting === "pendulum-comparison") {
    drawPendulumComparison(frame, scene);
  } else if (scene.setting === "eccentric-cam") {
    drawEccentricCam(frame, scene);
  } else {
    if (scene.setting === "cooling") drawCoolingScene(ctx, progress, scene.cooling.at);
    drawStreams(frame, scene, channelExtent);
    if (scene.flowRelease) drawFlowComparison(frame, scene.streams, scene.flowRelease.at);
    if (scene.grade) drawChannelGrade(frame, scene.streams[0], scene.grade.at);
  }
  for (const label of scene.labels ?? []) {
    ctx.globalAlpha =
      label.at === undefined ? 1 : smooth((progress - label.at) * 18);
    const [x, y] = place(label.position);
    if (label.target) {
      const target = place(label.target);
      path(ctx, [[x, y + 10], target], "#9ccfdd9c", 1.45);
      dot(ctx, ...target, 2.1, "#b9e9f7");
    }
    text(ctx, label.text, x, y, "#e6f4f8", 23);
  }
  ctx.globalAlpha = 1;
}
