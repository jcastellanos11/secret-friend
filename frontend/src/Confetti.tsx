import { useEffect, useState, type CSSProperties } from "react";

const colors = ["#165c50", "#e7634a", "#e9af43", "#a289cd"];
const christmasEmojis = ["🎄", "🎅", "⭐", "🎁", "❄️", "⛄", "✨"];
const random = (min: number, max: number) => min + Math.random() * (max - min);

export function isChristmas(timezone: string, now = new Date()) {
  const date = new Intl.DateTimeFormat("en", {timeZone: timezone, month: "numeric", day: "numeric"})
    .formatToParts(now);
  return date.some(part => part.type === "month" && part.value === "12")
    && date.some(part => part.type === "day" && (part.value === "24" || part.value === "25"));
}

export function ChristmasConfetti({timezone}: {timezone: string}) {
  const [christmas] = useState(() => isChristmas(timezone));
  return christmas ? <Confetti christmas /> : null;
}

export function Confetti({christmas = false}: {christmas?: boolean}) {
  const [visible, setVisible] = useState(() =>
    typeof window !== "undefined" && !window.matchMedia("(prefers-reduced-motion: reduce)").matches);
  const [particles] = useState(() => !visible ? [] : Array.from({length: 24}, (_, i) => {
    if (!christmas) return {style: {
      left: ((i * 37) % 97) + "%",
      animationDelay: (i % 6) * 80 + "ms",
      backgroundColor: colors[i % colors.length],
    } as CSSProperties};
    const emoji = i % 3 === 0 ? undefined : christmasEmojis[Math.floor(random(0, christmasEmojis.length))];
    return {emoji, style: {
      left: random(2, 96) + "%",
      fontSize: random(emoji ? .85 : .16, emoji ? 1.6 : .36) + "rem",
      animationDuration: random(2.6, 3.6) + "s",
      animationDelay: random(0, .4) + "s",
      "--drift": random(-3, 3) + "rem",
      "--spin": random(-260, 260) + "deg",
    } as CSSProperties};
  }));
  useEffect(() => {
    if (!visible) return;
    // The timer also clears particles if the browser suppresses animation events.
    const timer = window.setTimeout(() => setVisible(false), christmas ? 4000 : 2400);
    return () => window.clearTimeout(timer);
  }, [visible, christmas]);
  if (!visible) return null;

  return <div className={christmas ? "confetti christmas-confetti" : "confetti"} aria-hidden="true"
    onAnimationEnd={event => { if (event.target === event.currentTarget) setVisible(false); }}>
    {particles.map(({emoji, style}, i) =>
      <span key={i} className={christmas && !emoji ? "snow-particle" : undefined} style={style}>{emoji}</span>)}
  </div>;
}
