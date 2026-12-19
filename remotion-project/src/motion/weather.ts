import {
  arrow,
  dot,
  path,
  seed,
  smooth,
  text,
  type GraphicsFrame,
  type Point,
} from "./core";

const ink = "#ecf7ff";
const muted = "#a6bdd0";
const cool = "#7addeb";
const warm = "#ffd290";

function backdrop(ctx: CanvasRenderingContext2D, tint: string) {
  const sky = ctx.createLinearGradient(0, 0, 0, 960);
  sky.addColorStop(0, "#08131f");
  sky.addColorStop(0.54, tint);
  sky.addColorStop(1, "#090f19");
  ctx.fillStyle = sky;
  ctx.fillRect(0, 0, 540, 960);
}

export const weatherEffects: Record<string, (frame: GraphicsFrame) => void> = {
  "air-parcel-rise": ({ ctx, progress }) => {
    backdrop(ctx, "#153c50");
    text(ctx, "Why rising air cools", 270, 227, ink, 30);
    text(ctx, "Lower pressure aloft", 270, 317, cool, 21);

    ctx.setLineDash([3, 8]);
    for (const y of [340, 423, 507, 590]) {
      path(
        ctx,
        [
          [74, y],
          [466, y],
        ],
        "#8fc8dd42",
      );
    }
    ctx.setLineDash([]);
    arrow(ctx, [118, 594], [118, 363], muted, 2);

    const rise = smooth(progress);
    const x = 294;
    const y = 565 - rise * 164;
    const radius = 30 + rise * 39;
    const color = rise < 0.43 ? warm : cool;
    dot(ctx, x, y, radius, color + "22");
    ctx.beginPath();
    ctx.arc(x, y, radius, 0, Math.PI * 2);
    ctx.strokeStyle = color;
    ctx.lineWidth = 2;
    ctx.stroke();
    for (let i = 0; i < 16; i++) {
      const angle = i * 2.39996;
      const distance = Math.sqrt(seed(i)) * radius * 0.82;
      dot(
        ctx,
        x + Math.cos(angle) * distance,
        y + Math.sin(angle) * distance,
        2.1,
        color,
      );
    }
    text(ctx, "Higher pressure below", 270, 645, muted, 21);
    text(ctx, "Air expands and cools as it rises", 270, 690, ink, 23);
  },

  "cloud-droplet-balance": ({ ctx, progress, seconds }) => {
    backdrop(ctx, "#243449");
    text(ctx, "Why clouds grow or thin", 270, 243, ink, 30);
    const change = smooth(progress);
    path(
      ctx,
      [
        [270, 330],
        [270, 646],
      ],
      "#9cbdd341",
      1.5,
    );
    for (const [x, title, result, growing, color] of [
      [145, "Rising air cools", "Droplets form", true, cool],
      [395, "Drier air mixes in", "Droplets evaporate", false, warm],
    ] as const) {
      text(ctx, title, x, 347, ink, 21);
      for (let i = 0; i < 19; i++) {
        const phase = seed(i + 43);
        const size = smooth(
          ((growing ? change : 1 - change) - phase * 0.6) / 0.4,
        );
        const px = x + (seed(i + 8) - 0.5) * 161;
        const py =
          475 + (seed(i + 55) - 0.5) * 156 + Math.sin(seconds * 1.5 + i) * 3;
        if (size > 0) {
          dot(ctx, px, py, 6 * size, color + "45");
          dot(ctx, px, py, 2.6 * size, color);
        }
      }
      text(ctx, result, x, 615, color, 21);
    }
  },

  "cloud-light-scatter": ({ ctx, seconds, progress }) => {
    backdrop(ctx, "#193756");
    text(ctx, "What makes a cloud visible?", 270, 243, ink, 29);
    const center: Point = [290, 487];
    const spread = ctx.createRadialGradient(...center, 4, ...center, 126);
    spread.addColorStop(0, "#edf8ff75");
    spread.addColorStop(1, "#edf8ff00");
    ctx.fillStyle = spread;
    ctx.fillRect(164, 361, 252, 252);

    for (const y of [469, 487, 505]) {
      arrow(ctx, [46, y], [246, y], warm, 2.2);
    }
    for (const angle of [-1.22, -0.76, -0.33, 0.34, 0.78, 1.26, 2.1]) {
      const reach = 86 + 75 * smooth(progress * 2);
      const point = (r: number): Point => [
        center[0] + Math.cos(angle) * r,
        center[1] + Math.sin(angle) * r,
      ];
      arrow(ctx, point(49), point(reach), "#cdeaff", 1.8);
      dot(ctx, ...point(49 + ((seconds * 58) % (reach - 49))), 2, ink);
    }
    for (let i = 0; i < 47; i++) {
      const angle = i * 2.39996;
      const radius = Math.sqrt(seed(i + 31)) * 58;
      dot(
        ctx,
        center[0] + Math.cos(angle) * radius,
        center[1] + Math.sin(angle) * radius,
        1.4 + seed(i) * 2,
        ink,
      );
    }
    text(ctx, "Incoming light", 113, 550, warm, 19);
    text(ctx, "Droplets scatter light", 270, 675, ink, 23);
  },
};
