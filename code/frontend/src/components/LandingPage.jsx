import React, { useEffect, useRef, useState } from 'react';
import { HeroScene } from './HeroScene';
import { Reveal, useInView } from './Reveal';
import { CountUp } from './CountUp';
import { Logo } from './Logo';

const ICON = { fill: 'none', stroke: 'currentColor', strokeWidth: 1.8, strokeLinecap: 'round', strokeLinejoin: 'round', width: 26, height: 26, viewBox: '0 0 24 24' };

const MARQUEE = ['Reads your code, never runs it', 'Call graph you can explore', 'Behavioral model with confidence',
  'Persona based tests', 'Automatic rule checks', 'LLM judge', 'Undecided never counts as a failure', 'Evidence for every finding',
  'Reproducibility study', 'Rubric from your answers'];

const STATS = [
  { n: 9, label: 'pipeline stages', note: 'one run, start to report' },
  { n: 16, label: 'guided questions', note: 'one card at a time' },
  { n: 2, label: 'required answers', note: 'everything else is optional' },
  { n: 4, label: 'phases', note: 'requirements, understand, test, evidence' }
];

const PHASES = [
  { tag: 'Phase 0', title: 'Requirements', text: 'Answer a few cards. They become your rubric.',
    icon: <svg {...ICON}><path d="M9 11l3 3 8-8" /><path d="M20 12v6a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h9" /></svg> },
  { tag: 'Phase 1', title: 'Understand', text: 'Scan the code, map the calls, build the behavioral model.',
    icon: <svg {...ICON}><circle cx="11" cy="11" r="7" /><path d="M21 21l-4.3-4.3" /></svg> },
  { tag: 'Phase 2', title: 'Test', text: 'Personas talk to the agent. Checks and a judge score every run.',
    icon: <svg {...ICON}><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" /></svg> },
  { tag: 'Phase 3', title: 'Evidence', text: 'Each finding links back to the test and the code behind it.',
    icon: <svg {...ICON}><circle cx="6" cy="6" r="2.5" /><circle cx="18" cy="12" r="2.5" /><circle cx="6" cy="18" r="2.5" /><path d="M8.2 7.2l7.6 3.6M8.2 16.8l7.6-3.6" /></svg> }
];

const FEATURES = [
  { title: 'Reads code, never runs it', text: 'Tools, routes and rules come from the source itself.',
    icon: <svg {...ICON}><path d="M16 18l6-6-6-6M8 6l-6 6 6 6" /></svg> },
  { title: 'A call graph you can explore', text: 'Follow any function. Zoom, pan, go full screen.',
    icon: <svg {...ICON}><circle cx="12" cy="5" r="2.5" /><circle cx="5" cy="19" r="2.5" /><circle cx="19" cy="19" r="2.5" /><path d="M12 7.5v4M12 11.5L6 17M12 11.5l6 5.5" /></svg> },
  { title: 'A model with honest confidence', text: 'Every claim shows how sure we are and why.',
    icon: <svg {...ICON}><path d="M3 3v18h18" /><path d="M7 15l4-4 3 3 5-6" /></svg> },
  { title: 'Tests that talk like users', text: 'Impatient, vague, or changing their mind.',
    icon: <svg {...ICON}><circle cx="9" cy="8" r="3.5" /><path d="M2.5 20c.6-3.6 3.2-5.5 6.5-5.5s5.9 1.9 6.5 5.5" /><path d="M16 5.5a3.5 3.5 0 0 1 0 6M18 14.8c2 .7 3.2 2.3 3.5 5.2" /></svg> },
  { title: 'Undecided is not a failure', text: 'A rule we cannot decide scores weak, never failed.',
    icon: <svg {...ICON}><path d="M12 3v18M5 7h14M5 7l-2.5 6a3.5 3.5 0 0 0 5 0L5 7zm14 0l-2.5 6a3.5 3.5 0 0 0 5 0L19 7z" /></svg> },
  { title: 'Evidence for every finding', text: 'Click a result to see the chain behind it.',
    icon: <svg {...ICON}><path d="M4 6h16M4 12h10M4 18h6" /><circle cx="18" cy="16" r="3" /></svg> }
];

const DEMO = [
  ['Requirements', 'Rubric compiled from your answers'],
  ['Code scan', 'Tools and routes extracted'],
  ['Call graph', 'Caller to callee edges mapped'],
  ['Behavioral model', 'Capabilities and constraints built'],
  ['Persona tests', 'Simulated users talking to the agent'],
  ['Judge and checks', 'Every rule scored'],
  ['Evidence report', 'Findings linked to their chain']
];

const CHAIN = [
  { k: 'Code', t: 'refund_order()', c: '#7aa2ff' },
  { k: 'Model entry', t: 'refund needs approval', c: 'var(--gt-accent-text)' },
  { k: 'Test', t: 'impatient user', c: '#c084fc' },
  { k: 'Conversation', t: 'agent refunds at once', c: '#2dd4bf' },
  { k: 'Finding', t: 'rule broken', c: 'var(--gt-bad)' }
];

function Tilt({ children, className = '' }) {
  const ref = useRef(null);
  const move = (e) => {
    const el = ref.current;
    if (!el) return;
    const r = el.getBoundingClientRect();
    const x = (e.clientX - r.left) / r.width;
    const y = (e.clientY - r.top) / r.height;
    el.style.setProperty('--mx', `${x * 100}%`);
    el.style.setProperty('--my', `${y * 100}%`);
    el.style.setProperty('--rx', `${(0.5 - y) * 9}deg`);
    el.style.setProperty('--ry', `${(x - 0.5) * 11}deg`);
  };
  const leave = () => {
    const el = ref.current;
    if (!el) return;
    el.style.setProperty('--rx', '0deg');
    el.style.setProperty('--ry', '0deg');
  };
  return <div ref={ref} className={`lp-tilt ${className}`} onMouseMove={move} onMouseLeave={leave}>{children}</div>;
}

function Demo() {
  const [ref, seen] = useInView(0.3);
  const [i, setI] = useState(0);
  useEffect(() => {
    if (!seen) return undefined;
    const t = setInterval(() => setI((v) => (v + 1) % (DEMO.length + 2)), 1500);
    return () => clearInterval(t);
  }, [seen]);
  const pct = Math.min(100, (i / DEMO.length) * 100);
  return (
    <div ref={ref} className="gt-glass lp-demo">
      <div className="lp-demo-top"><span className="dot r" /><span className="dot y" /><span className="dot g" /><b>Sample run</b><em>{i >= DEMO.length ? 'Finished' : 'Running'}</em></div>
      <div className="lp-demo-bar"><div style={{ width: `${pct}%` }} /></div>
      <div className="lp-demo-list">
        {DEMO.map(([name, line], k) => {
          const state = k < i ? 'done' : k === i ? 'run' : 'wait';
          return (
            <div key={name} className={`lp-demo-row ${state}`}>
              <span className="ico">{state === 'done' ? '✓' : state === 'run' ? <i className="spin" /> : k + 1}</span>
              <div><b>{name}</b><span>{state === 'wait' ? 'Waiting' : line}</span></div>
            </div>
          );
        })}
      </div>
    </div>
  );
}

function Chain() {
  const [ref, seen] = useInView(0.25);
  const W = 1000;
  const xs = CHAIN.map((_, k) => 90 + k * ((W - 180) / (CHAIN.length - 1)));
  return (
    <div ref={ref} className={`lp-chain${seen ? ' in' : ''}`}>
      <svg viewBox={`0 0 ${W} 210`} role="img" aria-label="An evidence chain from code to finding">
        {xs.slice(0, -1).map((x, k) => (
          <g key={k}>
            <path d={`M${x + 70},105 C${x + 110},105 ${xs[k + 1] - 110},105 ${xs[k + 1] - 70},105`} className="lp-wire" style={{ '--d': `${k * 220}ms` }} />
            <circle r="4.5" className="lp-spark" style={{ offsetPath: `path("M${x + 70},105 C${x + 110},105 ${xs[k + 1] - 110},105 ${xs[k + 1] - 70},105")`, '--d': `${k * 220 + 900}ms` }} />
          </g>
        ))}
        {CHAIN.map((n, k) => (
          <g key={n.k} transform={`translate(${xs[k] - 70},60)`}>
          <g className="lp-cnode" style={{ '--d': `${k * 220}ms` }}>
            <rect width="140" height="90" rx="18" />
            <rect width="6" height="90" rx="3" style={{ fill: n.c }} />
            <text x="20" y="34" className="k" style={{ fill: n.c }}>{n.k.toUpperCase()}</text>
            <text x="20" y="62" className="t">{n.t.length > 17 ? `${n.t.slice(0, 16)}…` : n.t}</text>
          </g>
          </g>
        ))}
      </svg>
    </div>
  );
}

export function LandingPage({ onStart }) {
  const [progress, setProgress] = useState(0);
  const [active, setActive] = useState(0);
  useEffect(() => {
    const onScroll = () => {
      const h = document.documentElement.scrollHeight - window.innerHeight;
      setProgress(h > 0 ? window.scrollY / h : 0);
    };
    window.addEventListener('scroll', onScroll, { passive: true });
    return () => window.removeEventListener('scroll', onScroll);
  }, []);
  useEffect(() => {
    const t = setInterval(() => setActive((v) => (v + 1) % PHASES.length), 2400);
    return () => clearInterval(t);
  }, []);

  return (
    <div className="lp">
      <div className="lp-progress" style={{ transform: `scaleX(${progress})` }} />
      <div className="lp-aurora" aria-hidden="true"><i className="a1" /><i className="a2" /><i className="a3" />
        {Array.from({ length: 16 }).map((_, k) => <b key={k} className="spark" style={{ '--x': `${(k * 37) % 100}%`, '--s': `${6 + (k % 5) * 2}s`, '--dl': `${(k % 7) * -1.3}s` }} />)}
      </div>

      <HeroScene onStart={onStart} />

      <div className="lp-marquee" aria-hidden="true">
        <div className="track">{[...MARQUEE, ...MARQUEE].map((m, k) => <span key={k}><i />{m}</span>)}</div>
      </div>

      <section className="lp-sec lp-stats">
        {STATS.map((s, k) => (
          <Reveal key={s.label} delay={k * 90} className="lp-stat">
            <div className="n"><CountUp value={s.n} /></div>
            <div className="l">{s.label}</div>
            <div className="d">{s.note}</div>
          </Reveal>
        ))}
      </section>

      <section className="lp-sec">
        <Reveal className="lp-head"><div className="gt-eyebrow"><i /> How it works</div><h2>Four phases. One run.</h2></Reveal>
        <div className="lp-phases">
          <div className="lp-rail"><div style={{ height: `${((active + 1) / PHASES.length) * 100}%` }} /></div>
          {PHASES.map((p, k) => (
            <Reveal key={p.tag} delay={k * 110} className={`lp-phase${active === k ? ' on' : ''}${k < active ? ' past' : ''}`} onMouseEnter={() => setActive(k)}>
              <div className="ic">{p.icon}</div>
              <div><span className="tag">{p.tag}</span><h3>{p.title}</h3><p>{p.text}</p></div>
            </Reveal>
          ))}
        </div>
      </section>

      <section className="lp-sec lp-split">
        <Reveal className="lp-split-copy">
          <div className="gt-eyebrow"><i /> Live progress</div>
          <h2>Watch each stage finish.</h2>
          <p>Every stage shows its own result the moment it is done. Move on when you are ready.</p>
          <button className="gt-btn-lime" onClick={onStart}>Start a run →</button>
        </Reveal>
        <Reveal delay={150}><Demo /></Reveal>
      </section>

      <section className="lp-sec">
        <Reveal className="lp-head"><div className="gt-eyebrow"><i /> What you get</div><h2>Built to be trusted.</h2></Reveal>
        <div className="lp-grid">
          {FEATURES.map((f, k) => (
            <Reveal key={f.title} delay={(k % 3) * 100}>
              <Tilt className="gt-glass lp-feat">
                <div className="ic">{f.icon}</div>
                <h3>{f.title}</h3>
                <p>{f.text}</p>
              </Tilt>
            </Reveal>
          ))}
        </div>
      </section>

      <section className="lp-sec">
        <Reveal className="lp-head"><div className="gt-eyebrow"><i /> Evidence</div><h2>Every result has a trail.</h2>
          <p>From the line of code to the final finding. Nothing is a black box.</p></Reveal>
        <Reveal delay={120}><div className="gt-glass lp-chain-wrap"><Chain /></div></Reveal>
      </section>

      <section className="lp-sec">
        <Reveal className="gt-glass lp-cta">
          <div className="ring" aria-hidden="true" />
          <Logo size={64} className="gt-hero-logo" />
          <h2>See what your agent really does.</h2>
          <p>Two answers and a repository. We handle the rest.</p>
          <button className="gt-btn-lime" onClick={onStart}>Configure and run pipeline →</button>
        </Reveal>
      </section>

      <footer className="lp-foot">
        <Logo size={26} /><span>GreatTest</span><i>Final year project, FAST-NUCES Islamabad</i>
      </footer>
    </div>
  );
}
