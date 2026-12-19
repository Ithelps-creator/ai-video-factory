import { dot, fract, H, path, seed, smooth, W, type GraphicsFrame, type Point } from "./core";

function oval(ctx: CanvasRenderingContext2D, x: number, y: number, rx: number, ry: number, fill: string) {
  ctx.beginPath();
  ctx.ellipse(x, y, rx, ry, 0, 0, 2 * Math.PI);
  ctx.fillStyle = fill;
  ctx.fill();
}

function drawEntryway(ctx: CanvasRenderingContext2D) {
  const wall = ctx.createLinearGradient(0, 110, 0, 640);
  wall.addColorStop(0, "#352935");
  wall.addColorStop(1, "#77604b");
  ctx.fillStyle = wall;
  ctx.fillRect(0, 0, W, H);

  const opening = ctx.createLinearGradient(0, 252, 0, 569);
  opening.addColorStop(0, "#e6ad6c");
  opening.addColorStop(.76, "#f1cb87");
  opening.addColorStop(1, "#b77a59");
  ctx.beginPath();
  ctx.moveTo(51, 570);
  ctx.lineTo(51, 344);
  ctx.quadraticCurveTo(51, 237, 157, 237);
  ctx.quadraticCurveTo(263, 237, 263, 344);
  ctx.lineTo(263, 570);
  ctx.fillStyle = opening;
  ctx.fill();
  ctx.strokeStyle = "#b78f66";
  ctx.lineWidth = 13;
  ctx.stroke();
  ctx.fillStyle = "#563e3c";
  ctx.fillRect(260, 330, 20, 242);
  ctx.fillStyle = "#a7805b";
  ctx.fillRect(291, 322, 7, 246);
  for (let row = 0; row < 9; row++) {
    const y = 143 + row * 51;
    path(ctx, [[313, y], [W, y]], "#baa08a32", 2);
    for (let column = 0; column < 3; column++) {
      const x = 329 + column * 87 + (row % 2) * 38;
      path(ctx, [[x, y], [x - 2, y + 49]], "#392b303b", 2);
    }
  }

  const floor = ctx.createLinearGradient(0, 556, 0, H);
  floor.addColorStop(0, "#9b775d");
  floor.addColorStop(.54, "#574037");
  floor.addColorStop(1, "#271f29");
  ctx.fillStyle = floor;
  ctx.fillRect(0, 566, W, H - 566);
  ctx.beginPath();
  ctx.moveTo(53, 566);
  ctx.lineTo(260, 566);
  ctx.lineTo(475, 769);
  ctx.lineTo(242, 794);
  ctx.fillStyle = "#f6c37c29";
  ctx.fill();
  for (const y of [585, 620, 668, 736, 827]) {
    path(ctx, [[0, y], [W, y]], "#271e2650", 2.2);
  }
  for (let i = 0; i < 46; i++) {
    const x = W * seed(84 + i * 4);
    const y = 575 + 285 * seed(85 + i * 4);
    path(ctx, [[x, y], [x + 2 + 7 * seed(86 + i * 4), y - 1]], "#f7ce9a2e", 1.4);
  }
}

function drawTraveler(ctx: CanvasRenderingContext2D, travel: number, notice: number) {
  const x = 93 + 112 * travel;
  const ground = 602;
  const cycle = 4 * travel;
  const walking = smooth(travel * 6) * smooth((1 - travel) * 6);
  const shoulder: Point = [x + 6, ground - 123 + walking * 3 * Math.sin(cycle * Math.PI * 4)];
  oval(ctx, x + 15, ground + 3, 50, 7, "#30212a80");

  ctx.lineCap = "round";
  for (const side of [-1, 1]) {
    const stride = 28;
    const step = fract(cycle + (side > 0 ? .5 : 0));
    const swing = smooth((step - .55) / .45);
    const across = step < .55 ? .275 - step : -.275 + .55 * swing;
    const foot: Point = [x + side * 6 + across * stride,
      ground - 4 - Math.sin(swing * Math.PI) * 11];
    path(ctx, [[x - side * 3, ground - 56], [foot[0] + 6, ground - 31], foot],
      side < 0 ? "#43323b" : "#60464a", 13);
    path(ctx, [foot, [foot[0] + 13, foot[1] + 1]], "#3a2c33", 8);
  }
  const cloth = ctx.createLinearGradient(x - 31, ground - 140, x + 23, ground - 54);
  cloth.addColorStop(0, "#815345");
  cloth.addColorStop(.44, "#6c4351");
  cloth.addColorStop(1, "#423342");
  ctx.beginPath();
  ctx.moveTo(shoulder[0] - 21, shoulder[1] - 5);
  ctx.quadraticCurveTo(shoulder[0] + 4, shoulder[1] - 21, shoulder[0] + 22, shoulder[1] + 7);
  ctx.quadraticCurveTo(x + 14, ground - 92, x + 26, ground - 52);
  ctx.quadraticCurveTo(x, ground - 42, x - 31, ground - 53);
  ctx.lineTo(shoulder[0] - 21, shoulder[1] - 5);
  ctx.fillStyle = cloth;
  ctx.fill();
  path(ctx, [[shoulder[0] + 14, shoulder[1] + 8], [x + 19, ground - 88],
    [x + 29 + notice * 5, ground - 72]], "#ab765c", 10);
  const headX = shoulder[0] + notice * 6;
  const headY = shoulder[1] - 24 + notice * 6;
  oval(ctx, headX, headY, 15, 20, "#ad795d");
  path(ctx, [[headX - 13, headY + 4], [headX - 14, headY - 9], [headX - 8, headY - 17],
    [headX + 6, headY - 19], [headX + 13, headY - 12]], "#48323c", 8);
  dot(ctx, headX + 8, headY + 1, 1.7, "#342931");
  ctx.lineCap = "butt";
}

function drawDog(ctx: CanvasRenderingContext2D, alert: number, earAlert: number, wag: number) {
  const ground = 610;
  const headX = 327 - 10 * alert;
  const headY = ground - 34 - 39 * alert;
  const fur = ctx.createLinearGradient(366, 539, 389, ground);
  fur.addColorStop(0, "#cb9863");
  fur.addColorStop(.55, "#a26d4b");
  fur.addColorStop(1, "#6a4640");
  oval(ctx, 380, ground + 5, 92, 10, "#281e2688");
  ctx.lineCap = "round";
  ctx.beginPath();
  ctx.moveTo(416, ground - 22);
  ctx.quadraticCurveTo(454, ground - 8 - 16 * alert, 471 + 7 * wag, ground - 21 - 31 * alert + 11 * wag);
  ctx.strokeStyle = "#aa774e";
  ctx.lineWidth = 9;
  ctx.stroke();
  oval(ctx, 380, ground - 28, 53, 27, "#80523f");
  ctx.beginPath();
  ctx.moveTo(405, ground - 57);
  ctx.quadraticCurveTo(352, ground - 67, headX + 11, headY + 9);
  ctx.lineTo(headX + 7, headY + 33);
  ctx.quadraticCurveTo(359, ground + 5, 404, ground - 9);
  ctx.quadraticCurveTo(437, ground - 22, 405, ground - 57);
  ctx.fillStyle = fur;
  ctx.fill();
  path(ctx, [[355, ground - 25], [334, ground - 7], [302, ground - 4]], "#b17d56", 12);
  path(ctx, [[411, ground - 26], [394, ground - 6], [376, ground - 5]], "#956345", 13);
  oval(ctx, headX, headY, 22, 20, "#c49263");
  ctx.beginPath();
  ctx.moveTo(headX - 15, headY - 7);
  ctx.quadraticCurveTo(headX - 24, headY + 1, headX - 42, headY + 1);
  ctx.quadraticCurveTo(headX - 45, headY + 12, headX - 31, headY + 15);
  ctx.quadraticCurveTo(headX - 16, headY + 17, headX - 9, headY + 9);
  ctx.fillStyle = "#dfb180";
  ctx.fill();
  path(ctx, [[headX - 37, headY + 11], [headX - 25, headY + 12]], "#8d5d44", 1.7);
  ctx.beginPath();
  ctx.moveTo(headX + 6, headY - 14);
  ctx.quadraticCurveTo(headX + 16, headY - 21, headX + 25, headY + 16 - 53 * earAlert);
  ctx.quadraticCurveTo(headX + 28, headY + 7 - 14 * earAlert, headX + 13, headY + 12);
  ctx.fillStyle = "#744638";
  ctx.fill();
  dot(ctx, headX - 12, headY - 3, 3.1, "#34282d");
  dot(ctx, headX - 13, headY - 4, 1, "#ffe9c4");
  dot(ctx, headX - 41, headY + 4, 5, "#4b3535");
  ctx.lineCap = "butt";
}

export function drawDogRecognition(
  { ctx, progress, seconds }: GraphicsFrame,
  [start, end]: Point,
  recognitionAt: number,
) {
  const approach = smooth((progress - start) / (recognitionAt - start));
  const reaction = (progress - recognitionAt) / (end - recognitionAt);
  const alert = smooth(reaction * 2.9);
  const wagEnvelope = smooth(reaction * 4) * (1 - smooth((reaction - .36) / .64));
  drawEntryway(ctx);
  drawTraveler(ctx, approach, alert);
  drawDog(ctx, alert, smooth(reaction * 5), wagEnvelope * Math.sin(seconds * 22));
}
