import { dot, H, path, seed, smooth, W, type GraphicsFrame, type Point } from "./core";

function polygon(ctx: CanvasRenderingContext2D, points: Point[], fill: string | CanvasGradient) {
  ctx.beginPath();
  ctx.moveTo(...points[0]);
  for (const point of points.slice(1)) ctx.lineTo(...point);
  ctx.closePath();
  ctx.fillStyle = fill;
  ctx.fill();
}

function oval(ctx: CanvasRenderingContext2D, x: number, y: number, rx: number, ry: number, fill: string | CanvasGradient) {
  ctx.beginPath();
  ctx.ellipse(x, y, rx, ry, 0, 0, Math.PI * 2);
  ctx.fillStyle = fill;
  ctx.fill();
}

function drawCave(ctx: CanvasRenderingContext2D) {
  const rock = ctx.createLinearGradient(0, 170, W, 670);
  rock.addColorStop(0, "#332b39");
  rock.addColorStop(.45, "#464657");
  rock.addColorStop(1, "#191926");
  ctx.fillStyle = rock;
  ctx.fillRect(0, 0, W, H);
  const opening = ctx.createLinearGradient(0, 228, 0, 610);
  opening.addColorStop(0, "#e5c59a");
  opening.addColorStop(1, "#a87b65");
  polygon(ctx, [[0, 236], [90, 210], [151, 260], [130, 359], [111, 534], [70, 613], [0, 626]], opening);
  polygon(ctx, [[0, 390], [51, 423], [93, 520], [77, 596], [0, 638]], "#806875");
  polygon(ctx, [[0, 496], [57, 514], [97, 577], [60, 640], [0, 656]], "#5d525e");
  polygon(ctx, [[118, 244], [161, 198], [326, 214], [222, 246], [158, 377]], "#74606a");
  polygon(ctx, [[364, 0], [W, 0], [W, 500], [473, 475], [445, 537], [411, 421], [427, 247]], "#24212e");
  polygon(ctx, [[0, 718], [129, 601], [340, 610], [W, 675], [W, H], [0, H]], "#292734");
  for (let i = 0; i < 54; i++) {
    const x = 156 + seed(i * 4 + 3) * 380;
    const y = 233 + seed(i * 4 + 4) * 530;
    path(ctx, [[x, y], [x + 12 + 20 * seed(i * 4 + 5), y - 5]], "#bd9e902e", 1.5);
  }
}

function drawCup(ctx: CanvasRenderingContext2D, hand: Point, tilt: number) {
  ctx.save();
  ctx.translate(hand[0], hand[1]);
  ctx.rotate(tilt);
  const clay = ctx.createLinearGradient(-27, 0, 28, 0);
  clay.addColorStop(0, "#f8b176");
  clay.addColorStop(.55, "#b96149");
  clay.addColorStop(1, "#713e42");
  ctx.beginPath();
  ctx.moveTo(-27, -20);
  ctx.quadraticCurveTo(-20, 9, -13, 14);
  ctx.quadraticCurveTo(0, 20, 13, 14);
  ctx.quadraticCurveTo(21, 7, 27, -20);
  ctx.fillStyle = clay;
  ctx.fill();
  oval(ctx, 0, -20, 27, 6, "#ffb881");
  oval(ctx, 0, -20, 23, 3.5, "#5b303a");
  path(ctx, [[-19, -7], [18, -7]], "#e4986a", 2.2);
  ctx.restore();
}

export function drawDrinkAndSleep(
  { ctx, progress, seconds }: GraphicsFrame, [start, end]: Point, sleepAt: number, oneEye: boolean,
) {
  const drinking = (progress - start) / (sleepAt - start);
  const lift = smooth(drinking / .35) * (1 - smooth((drinking - .57) / .43));
  const nod = smooth((progress - sleepAt) / ((end - sleepAt) * .76));
  const breathe = nod * Math.sin(seconds * 4);
  const shoulders: Point = [305 + 26 * nod, 457 + 36 * nod + 2 * breathe];
  const head: Point = [278 - 14 * lift + 47 * nod, 369 - 5 * lift + 72 * nod + breathe];
  const elbow: Point = [214 - 30 * lift + 18 * nod, 553 - 54 * lift + 27 * nod];
  const hand: Point = [160 + 59 * lift + 53 * nod, 528 - 118 * lift + 46 * nod];
  drawCave(ctx);
  oval(ctx, 326, 645, 172, 30, "#171722a8");
  polygon(ctx, [[379, 553], [468, 543], [507, 640], [365, 657], [315, 617]], "#61515b");
  path(ctx, [[379, 553], [468, 543], [497, 618]], "#8f706d", 2);

  const cloth = ctx.createLinearGradient(181, 430, 427, 584);
  cloth.addColorStop(0, "#8ea9a9");
  cloth.addColorStop(.52, "#48717a");
  cloth.addColorStop(1, "#2f4958");
  ctx.beginPath();
  ctx.moveTo(shoulders[0] - 99, shoulders[1] + 24);
  ctx.bezierCurveTo(shoulders[0] - 62, shoulders[1] - 56, shoulders[0] + 64, shoulders[1] - 43, shoulders[0] + 105, shoulders[1] + 39);
  ctx.quadraticCurveTo(429, 571, 430, 621);
  ctx.quadraticCurveTo(320, 663, 187, 613);
  ctx.quadraticCurveTo(178, 541, shoulders[0] - 99, shoulders[1] + 24);
  ctx.fillStyle = cloth;
  ctx.fill();
  path(ctx, [[shoulders[0] + 37, shoulders[1] - 8], [339, 538], [314, 618]], "#b1c1a63b", 4);
  path(ctx, [[401, 522], [384, 585], [363, 615]], "#293e4d9c", 6);
  dot(ctx, shoulders[0] + 34, shoulders[1] - 5, 12, "#d5a778");
  dot(ctx, shoulders[0] + 33, shoulders[1] - 6, 6, "#926858");

  ctx.save();
  ctx.translate(...head);
  ctx.rotate(-.10 - .11 * lift + .44 * nod);
  const skin = ctx.createLinearGradient(-61, -32, 61, 39);
  skin.addColorStop(0, "#f0be89");
  skin.addColorStop(.55, "#c08667");
  skin.addColorStop(1, "#925e57");
  oval(ctx, 0, 6, 63, 70, skin);
  oval(ctx, 54, 10, 14, 19, "#aa715b");
  ctx.beginPath();
  ctx.moveTo(-60, -6);
  ctx.bezierCurveTo(-77, -85, 38, -98, 63, -31);
  ctx.quadraticCurveTo(67, -2, 56, 1);
  ctx.quadraticCurveTo(26, -40, -20, -44);
  ctx.quadraticCurveTo(-46, -31, -60, -6);
  ctx.fillStyle = "#372c39";
  ctx.fill();
  ctx.beginPath();
  ctx.moveTo(-55, 29);
  ctx.quadraticCurveTo(-30, 47, -7, 30);
  ctx.quadraticCurveTo(24, 42, 55, 24);
  ctx.quadraticCurveTo(37, 106, -17, 71);
  ctx.quadraticCurveTo(-45, 65, -55, 29);
  ctx.fillStyle = "#483542";
  ctx.fill();
  path(ctx, [[-35, 43], [-18, 45], [-8, 43]], "#e0a07b", 3);
  for (const eyeX of oneEye ? [-13] : [-34, 13]) {
    const eyeWidth = oneEye ? 23 : 12;
    const eyelid = 1.4 + 11 * (1 - smooth(nod * 1.8));
    path(ctx, [[eyeX - eyeWidth, -18], [eyeX, -23 + 8 * nod], [eyeX + eyeWidth, -18]], "#63404a", 4.5);
    oval(ctx, eyeX, -3, eyeWidth, eyelid, "#fce1b2");
    if (nod < .54) dot(ctx, eyeX - 6 + 4 * lift, -3, eyelid * .73, "#49323d");
  }
  polygon(ctx, [[-13, 9], [-28, 24], [-10, 27]], "#a3685b");
  ctx.restore();

  ctx.lineCap = "round";
  ctx.lineJoin = "round";
  path(ctx, [[shoulders[0] - 82, shoulders[1] + 31], elbow, hand], "#523f47", 39);
  path(ctx, [[shoulders[0] - 82, shoulders[1] + 27], elbow, hand], "#bc805f", 32);
  path(ctx, [[elbow[0] - 5, elbow[1] - 7], [hand[0] + 4, hand[1] - 5]], "#dba479", 7);
  drawCup(ctx, hand, .66 * lift - .08 * nod);
  oval(ctx, hand[0] + 18, hand[1] + 3, 11, 9, "#e2ab7d");
  ctx.lineCap = "butt";
  ctx.lineJoin = "miter";
}
