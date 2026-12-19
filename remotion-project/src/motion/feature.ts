import {
  arrow,
  dot,
  fract,
  path,
  smooth,
  text,
  type GraphicsFrame,
  type Point,
} from "./core";

export type Feature = {
  type: "feature";
  kind: "environment" | "flow" | "route" | "structure" | "timeline" | "compare";
  text: string;
  variant?: "channel" | "arch";
  color?: string;
};

export function drawFeature(
  { ctx, seconds, progress, accent }: GraphicsFrame,
  layer: Feature,
) {
  const color = layer.color ?? accent;
  const x = 270,
    y = 637;
  const display = smooth(progress * 6) * smooth((1 - progress) * 8 + 0.55);
  ctx.globalAlpha = display;
  const panel = ctx.createLinearGradient(0, y - 100, 0, y + 44);
  panel.addColorStop(0, "#081a2400");
  panel.addColorStop(0.56, "#07151fdd");
  panel.addColorStop(1, "#07151f00");
  ctx.fillStyle = panel;
  ctx.fillRect(36, y - 100, 468, 146);
  const label = layer.text.trim();
  if (label) text(ctx, label, x, y + 3, "#fff6e7", 16);
  const lineY = y - 43;
  if (
    layer.variant === "channel" &&
    (layer.kind === "flow" || layer.kind === "structure")
  ) {
    const left = 126,
      right = 414;
    const depth = (u: number) => lineY - 7 + u * 17;
    const open = smooth(progress * 2.7);
    for (let j = 0; j < 3; j++) {
      const dy = 13 * j;
      path(
        ctx,
        [
          [left, depth(0) + dy],
          [right, depth(1) + dy],
        ],
        j === 0 ? color : "#e1cdb07d",
        j === 0 ? 2 : 1.1,
      );
      for (let i = 0; i < 13; i++) {
        const u = (i + 0.45 * (j % 2)) / 13;
        if (u > open) break;
        const x = left + (right - left) * u;
        path(
          ctx,
          [
            [x, depth(u) + dy],
            [x, depth(u) + dy + 12],
          ],
          "#f0d8ad5d",
          0.75,
        );
      }
    }
    for (let i = 0; i < 5; i++) {
      const u = fract(seconds * 0.26 + i * 0.2);
      const x = left + (right - left) * u;
      path(
        ctx,
        [
          [x - 13, depth(u) - 5],
          [x, depth(u) - 4],
        ],
        "#88dce8",
        2,
      );
      dot(ctx, x + 2, depth(u) - 4, 2, "#dcfcff");
    }
    arrow(
      ctx,
      [right - 24, depth(1) - 8],
      [right + 10, depth(1) - 5],
      "#b9f4ff",
      1.5,
    );
    return;
  }
  if (layer.variant === "arch" && layer.kind === "structure") {
    for (let i = 0; i < 5; i++) {
      const start = 129 + i * 55;
      const reach = smooth(progress * 1.7 - i * 0.1);
      path(
        ctx,
        Array.from({ length: 20 }, (_, j): Point => {
          const a = Math.PI - ((Math.PI * j) / 19) * reach;
          return [start + 27 + 24 * Math.cos(a), lineY + 16 - 24 * Math.sin(a)];
        }),
        color,
        2,
      );
    }
    path(
      ctx,
      [
        [119, lineY - 14],
        [421, lineY - 14],
      ],
      "#f5dfbda3",
      1.4,
    );
    return;
  }
  if (layer.kind === "environment") {
    path(
      ctx,
      [
        [x - 28, y - 18],
        [x - 28 + 56 * smooth(progress * 1.9), y - 18],
      ],
      color,
      1.5,
    );
    return;
  }
  if (layer.kind === "flow" || layer.kind === "route") {
    const pts = Array.from({ length: 51 }, (_, i): Point => {
      const u = i / 50;
      return [
        113 + 314 * u,
        lineY +
          (layer.kind === "flow" ? u * 14 : 15 * Math.sin(u * Math.PI) - u * 7),
      ];
    });
    path(ctx, pts, "#f4eee47d", 1);
    arrow(ctx, pts[46], pts[50], color, 1.8);
    for (let i = 0; i < 4; i++) {
      const p = fract(seconds * 0.34 + i * 0.25);
      const j = Math.floor(p * 49) + 1;
      path(ctx, pts.slice(Math.max(0, j - 4), j + 1), color, 2.2);
      dot(ctx, ...pts[j], 2.7, "#fff8e9");
    }
  } else if (layer.kind === "structure") {
    const reveal = smooth(progress * 1.7);
    for (let i = 0; i < 4; i++) {
      const x0 = 145 + 62 * i;
      const v = smooth(reveal * 1.55 - i * 0.14);
      path(
        ctx,
        [
          [x0, lineY + 12],
          [x0, lineY - 8 * v],
          [x0 + 62 * v, lineY - 8 * v],
          [x0 + 62 * v, lineY + 12],
        ],
        color,
        1.3,
      );
    }
  } else {
    path(
      ctx,
      [
        [128, lineY],
        [412, lineY],
      ],
      "#eff1e787",
      1,
    );
    path(
      ctx,
      [
        [128, lineY],
        [128 + 284 * progress, lineY],
      ],
      color,
      2.3,
    );
    for (const pos of layer.kind === "compare" ? [0, 1] : [0, 0.33, 0.67, 1]) {
      dot(ctx, 128 + 284 * pos, lineY, pos <= progress ? 4 : 2, color);
    }
  }
}
