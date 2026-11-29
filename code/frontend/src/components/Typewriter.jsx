import React, { useEffect, useState } from 'react';

// Types each phrase, holds, deletes it, then moves to the next.
export function Typewriter({ words, speed = 55, hold = 1400 }) {
  const [i, setI] = useState(0);
  const [text, setText] = useState('');
  const [del, setDel] = useState(false);
  useEffect(() => {
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) { setText(words[0]); return undefined; }
    const word = words[i % words.length];
    let t;
    if (!del && text === word) t = setTimeout(() => setDel(true), hold);
    else if (del && text === '') { setDel(false); setI((v) => v + 1); }
    else t = setTimeout(() => setText(del ? word.slice(0, text.length - 1) : word.slice(0, text.length + 1)), del ? speed / 2 : speed);
    return () => clearTimeout(t);
  }, [text, del, i, words, speed, hold]);
  return <span className="gt-type">{text}<i className="gt-caret" /></span>;
}
