import { dot, H, path, smooth, W, type GraphicsFrame, type Point } from "./core";

type Pose = {
  body: [x: number, y: number, radiusX: number, radiusY: number];
  head: [x: number, y: number, radiusX: number, radiusY: number];
  limbs: [Point, Point, Point][];
};

const standing: Pose = {
  body: [0, -102, 29, 52],
  head: [8, -164, 20, 24],
  limbs: [
    [[-8, -137], [-31, -110], [-29, -87]],
    [[17, -139], [34, -112], [43, -100]],
    [[-14, -67], [-17, -34], [-26, -5]],
    [[12, -66], [14, -33], [26, -5]],
  ],
};

const swine: Pose = {
  body: [-15, -54, 57, 34],
  head: [43, -52, 28, 27],
  limbs: [
    [[17, -49], [19, -26], [17, -5]],
    [[26, -47], [36, -25], [35, -5]],
    [[-49, -49], [-51, -25], [-55, -5]],
    [[-29, -45], [-32, -23], [-33, -5]],
  ],
};

// The hands reach the floor before the two feet reposition under the hindquarters.
const contactWindows = [
  { start: .12, end: .49, lift: 0 },
  { start: .19, end: .57, lift: 0 },
  { start: .50, end: .77, lift: 18 },
  { start: .66, end: .94, lift: 22 },
];

function drawChamber(ctx: CanvasRenderingContext2D) {
  const wall = ctx.createLinearGradient(0, 120, 0, 570);
  wall.addColorStop(0, "#211730");
  wall.addColorStop(1, "#643a41");
  ctx.fillStyle = wall;
  ctx.fillRect(0, 0, W, H);
  const light = ctx.createRadialGradient(260, 371, 35, 260, 371, 350);
  light.addColorStop(0, "#eb9f613c");
  light.addColorStop(1, "#eb9f6100");
  ctx.fillStyle = light;
  ctx.fillRect(0, 0, W, 540);
  const recess = ctx.createLinearGradient(0, 225, 0, 507);
  recess.addColorStop(0, "#251c32");
  recess.addColorStop(1, "#523544");
  for (const x of [92, 270, 448]) {
    const radius = x === 270 ? 65 : 27;
    ctx.beginPath();
    ctx.moveTo(x - radius, 508);
    ctx.lineTo(x - radius, 288);
    ctx.arc(x, 288, radius, Math.PI, 2 * Math.PI);
    ctx.lineTo(x + radius, 508);
    ctx.closePath();
    ctx.fillStyle = recess;
    ctx.fill();
    ctx.strokeStyle = "#b67c6355";
    ctx.lineWidth = 4;
    ctx.stroke();
  }
  for (const x of [45, 141, 399, 495]) {
    const column = ctx.createLinearGradient(x - 20, 0, x + 24, 0);
    column.addColorStop(0, "#402938");
    column.addColorStop(.35, "#8d585155");
    column.addColorStop(1, "#392638");
    ctx.fillStyle = column;
    ctx.fillRect(x - 18, 104, 36, 430);
    ctx.fillStyle = "#432c3c";
    ctx.fillRect(x - 26, 519, 52, 17);
    ctx.fillRect(x - 26, 99, 52, 16);
  }
  const floor = ctx.createLinearGradient(0, 528, 0, H);
  floor.addColorStop(0, "#835651");
  floor.addColorStop(1, "#23192e");
  ctx.fillStyle = floor;
  ctx.fillRect(0, 533, W, H - 533);
  ctx.save();
  ctx.translate(251, 592);
  ctx.scale(1, .27);
  const floorLight = ctx.createRadialGradient(0, 0, 30, 0, 0, 290);
  floorLight.addColorStop(0, "#f7bb792e");
  floorLight.addColorStop(1, "#f7bb7900");
  ctx.fillStyle = floorLight;
  ctx.fillRect(-290, -215, 580, 505);
  ctx.restore();
  for (const x of [-370, -55, 240, 535, 850]) {
    path(ctx, [[260 + (x - 260) * .17, 533], [x, H]], "#c694753e", 2);
  }
  for (const y of [551, 583, 634, 710, 829]) {
    path(ctx, [[0, y], [W, y]], "#2c1e327e", 2);
  }
}

function drawChangingFigure(
  ctx: CanvasRenderingContext2D,
  floor: Point,
  scale: number,
  time: number,
  garmentHue: number,
) {
  const stance = smooth(time / .72);
  const form = smooth((time - .13) / .87);
  const interpolate = (a: number, b: number, t = form) => a + (b - a) * t;
  const at = (x: number, y: number): Point => [floor[0] + x * scale, floor[1] + y * scale];
  const ellipse = (x: number, y: number, rx: number, ry: number, fill: string) => {
    ctx.beginPath();
    ctx.ellipse(...at(x, y), rx * scale, ry * scale, 0, 0, Math.PI * 2);
    ctx.fillStyle = fill;
    ctx.fill();
  };
  const skin = `hsl(${interpolate(27, -8)} 48% ${interpolate(64, 71)}%)`;
  const bodyHue = interpolate(garmentHue, -8);
  const bodyLight = interpolate(42, 62);
  const [bx, by, brx, bry] = standing.body.map((value, i) => interpolate(value, swine.body[i], i < 2 ? stance : form));
  const [hx, hy, hrx, hry] = standing.head.map((value, i) => interpolate(value, swine.head[i], i < 2 ? stance : form));
  ellipse(bx, 1, interpolate(45, 83), 10, "#20172777");
  const limbs = standing.limbs.map(([base, joint, contact], i) => {
    const { start, end, lift } = contactWindows[i];
    const placement = smooth((time - start) / (end - start));
    const height = lift * 4 * placement * (1 - placement);
    const [nextBase, nextJoint, nextContact] = swine.limbs[i];
    const contactX = interpolate(contact[0], nextContact[0], placement);
    const contactY = interpolate(contact[1], nextContact[1], placement) - height;
    return [
      at(interpolate(base[0], nextBase[0], stance), interpolate(base[1], nextBase[1], stance)),
      at(interpolate(joint[0], nextJoint[0], placement), interpolate(joint[1], nextJoint[1], stance) - height * .55),
      at(contactX, contactY),
    ];
  });
  for (const [, , [contactX, contactY]] of limbs) {
    const clearance = Math.max(0, (floor[1] - contactY) / scale - 5);
    ctx.globalAlpha = .75 * (1 - smooth(clearance / 34));
    ellipse((contactX - floor[0]) / scale, 0, 11 + clearance * .22, 3.5, "#241825");
  }
  ctx.globalAlpha = 1;

  if (form > 0) {
    ctx.globalAlpha = form;
    ctx.beginPath();
    ctx.moveTo(...at(bx - brx + 5, by - 4));
    ctx.quadraticCurveTo(...at(bx - brx - 25, by - 24), ...at(bx - brx - 18, by - 34));
    ctx.quadraticCurveTo(...at(bx - brx - 9, by - 37), ...at(bx - brx - 9, by - 24));
    ctx.strokeStyle = "#bd7574";
    ctx.lineWidth = 4 * scale;
    ctx.stroke();
    ctx.globalAlpha = 1;
  }
  ctx.lineJoin = "round";
  ctx.lineCap = "round";
  limbs.forEach((points, i) => {
    const shadow = i % 2 === 0;
    path(ctx, points, shadow ? "#875257" : skin, interpolate(i < 2 ? 12 : 16, 13) * scale);
    const [endX, endY] = points[2];
    path(ctx, [[endX - 3 * scale, endY], [endX + 5 * scale, endY]],
      shadow ? "#46313b" : "#663d49", 7 * scale);
  });

  const shade = ctx.createLinearGradient(...at(bx, by - bry), ...at(bx, by + bry));
  shade.addColorStop(0, `hsl(${bodyHue} 45% ${bodyLight + 12}%)`);
  shade.addColorStop(1, `hsl(${bodyHue} 43% ${bodyLight - 14}%)`);
  ctx.beginPath();
  ctx.ellipse(...at(bx, by), brx * scale, bry * scale, 0, 0, Math.PI * 2);
  ctx.fillStyle = shade;
  ctx.fill();
  ctx.globalAlpha = 1 - form;
  path(ctx, [at(bx - 24, by + 18), at(bx + 24, by + 15)], "#573b45", 8 * scale);
  ctx.globalAlpha = 1;

  ellipse(hx, hy, hrx, hry, skin);
  ctx.globalAlpha = 1 - form;
  path(ctx, [at(hx - 17, hy - 5), at(hx - 13, hy - 19), at(hx + 7, hy - 21)], "#43313c", 11 * scale);
  ctx.globalAlpha = form;
  ctx.beginPath();
  ctx.moveTo(...at(hx - 18, hy - 13));
  ctx.quadraticCurveTo(...at(hx - 27, hy - 36), ...at(hx - 21, hy - 40));
  ctx.quadraticCurveTo(...at(hx - 6, hy - 37), ...at(hx + 1, hy - 20));
  ctx.fillStyle = "#ac626c";
  ctx.fill();
  ellipse(hx + 24, hy + 8, 13, 10, "#e5a09c");
  dot(ctx, ...at(hx + 27, hy + 7), 2.4 * scale, "#824e5a");
  dot(ctx, ...at(hx + 32, hy + 10), 2.0 * scale, "#824e5a");
  ctx.globalAlpha = 1;
  dot(ctx, ...at(hx + 11, hy - 4), 2.5 * scale, "#392534");
  ctx.lineCap = "butt";
  ctx.lineJoin = "miter";
}

export function drawHumanToSwine({ ctx, progress }: GraphicsFrame, [start, end]: Point) {
  const time = (progress - start) / (end - start);
  drawChamber(ctx);
  drawChangingFigure(ctx, [368, 572], .90, (time - .12) / .88, 34);
  drawChangingFigure(ctx, [191, 653], 1.42, time, 21);
}
