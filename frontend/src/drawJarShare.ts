import { jarHeight, jarSlots, jarWidth } from "./jarArtwork";

export const jarThemes = {
  cozy: ["#fff4df", "#253f35", "#d89b67"],
  candy: ["#fce5ef", "#57344b", "#ce84a8"],
  night: ["#172a48", "#f9eedc", "#8aa2d7"],
  nature: ["#dcf3e7", "#234c42", "#71aa91"],
} as const;

type JarImage = {
  theme: keyof typeof jarThemes;
  story: boolean;
  title: string;
  message: string;
  name: string;
  avatar: string;
  count: string;
  gifts: string[];
  origin: string;
};

function paragraph(ctx: CanvasRenderingContext2D, text: string, maxWidth: number) {
  const lines: string[] = [];
  let line = "";
  for (const word of text.trim().split(/\s+/u)) {
    const next = line ? line + " " + word : word;
    if (line && ctx.measureText(next).width > maxWidth) {
      lines.push(line);
      line = word;
    } else line = next;
  }
  if (line) lines.push(line);
  return lines;
}

export function drawJarShare(canvas: HTMLCanvasElement, image: HTMLImageElement, options: JarImage) {
  const width = 1080;
  const height = options.story ? 1920 : 1080;
  canvas.width = width;
  canvas.height = height;
  const ctx = canvas.getContext("2d");
  if (!ctx) throw new Error("canvas unavailable");

  const [background, ink, accent] = jarThemes[options.theme];
  ctx.fillStyle = background;
  ctx.fillRect(0, 0, width, height);
  ctx.strokeStyle = accent;
  ctx.lineWidth = 3;
  ctx.strokeRect(36, 36, width - 72, height - 72);

  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  const center = width / 2;
  ctx.fillStyle = ink;
  ctx.font = "bold 64px Georgia, serif";
  ctx.fillText(options.title, center, options.story ? 200 : 107, 880);

  const jarSize = options.story ? 990 : 720;
  const jarX = (width - jarSize) / 2;
  const jarY = options.story ? 330 : 143;
  const displayedHeight = jarSize * jarHeight / jarWidth;
  ctx.fillStyle = accent;
  ctx.globalAlpha = .22;
  for (const [x, y, size] of [[174, .23, 21], [875, .16, 15], [139, .68, 9], [914, .74, 25]]) {
    ctx.beginPath();
    ctx.arc(x, jarY + y * displayedHeight, size, 0, Math.PI * 2);
    ctx.fill();
  }
  ctx.globalAlpha = 1;
  ctx.imageSmoothingEnabled = false;
  ctx.drawImage(image, jarX, jarY, jarSize, displayedHeight);
  const emojiFont = '"Apple Color Emoji", "Segoe UI Emoji", "Noto Color Emoji", sans-serif';
  ctx.font = `${Math.round(jarSize * .077)}px ${emojiFont}`;
  ctx.fillStyle = ink;
  options.gifts.slice(0, jarSlots.length).forEach((gift, index) => {
    const [x, y] = jarSlots[index];
    ctx.fillText(gift, jarX + jarSize * x / 100, jarY + displayedHeight * y / 100);
  });

  const profileY = options.story ? 1418 : 859;
  const profile = [options.avatar, options.name].filter(Boolean).join(" ");
  if (profile) {
    ctx.font = `bold 38px system-ui, ${emojiFont}`;
    ctx.fillText(profile, center, profileY, 880);
  }
  if (options.count) {
    ctx.font = "25px system-ui, sans-serif";
    ctx.fillText(options.count, center, profile ? profileY + 40 : profileY, 880);
  }
  let messageSize = 30;
  ctx.font = `${messageSize}px Georgia, serif`;
  let lines = paragraph(ctx, options.message, 860);
  while (lines.length > 3) {
    messageSize -= 1;
    ctx.font = `${messageSize}px Georgia, serif`;
    lines = paragraph(ctx, options.message, 860);
  }
  const messageY = options.story ? 1545 : 923;
  lines.forEach((line, index) => {
    ctx.fillText(line, center, messageY + 33 * index, 860);
  });
  ctx.font = "22px system-ui, sans-serif";
  ctx.fillText(`Secret Friend · ${options.origin}`, center, height - 62, 900);
}
