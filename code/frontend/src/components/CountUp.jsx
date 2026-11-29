import React, { useEffect, useState } from 'react';
import { useInView } from './Reveal';

// Counts up to a whole number when it first scrolls into view. Anything else is shown as is.
export function CountUp({ value, duration = 900 }) {
  const [ref, seen] = useInView(0.2);
  const isNum = typeof value === 'number' && Number.isFinite(value);
  const [n, setN] = useState(0);
  useEffect(() => {
    if (!isNum || !seen) return undefined;
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) { setN(value); return undefined; }
    let raf = 0;
    const t0 = performance.now();
    const tick = (t) => {
      const p = Math.min(1, (t - t0) / duration);
      setN(Math.round(value * (1 - (1 - p) ** 3)));
      if (p < 1) raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [seen, value, duration, isNum]);
  return <span ref={ref}>{isNum ? n.toLocaleString() : value}</span>;
}
