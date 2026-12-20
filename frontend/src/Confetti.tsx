import { useState } from "react";

const colors = ["#165c50", "#e7634a", "#e9af43", "#a289cd"];

export function Confetti() {
  const [visible, setVisible] = useState(() =>
    typeof window !== "undefined" && !window.matchMedia("(prefers-reduced-motion: reduce)").matches);
  if (!visible) return null;

  return <div className="confetti" aria-hidden="true"
    onAnimationEnd={event => { if (event.target === event.currentTarget) setVisible(false); }}>
    {Array.from({length: 24}, (_, i) => <span key={i} style={{
      left: ((i * 37) % 97) + "%",
      animationDelay: (i % 6) * 80 + "ms",
      backgroundColor: colors[i % colors.length],
    }} />)}
  </div>;
}
