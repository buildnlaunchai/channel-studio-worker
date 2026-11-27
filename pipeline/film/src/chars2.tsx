import React from 'react';

export type Who = 'dale' | 'rosa' | 'kyle' | 'frank' | 'kowalski' | 'linda' | 'marlene' | 'briggs' | 'pham' | 'june';
export type Expr2 = {
  mouth?: 'neutral' | 'smile' | 'sad' | 'flat' | 'smirk' | 'grin' | 'tight' | 'o';
  brow?: 'neutral' | 'angry' | 'sad' | 'raised' | 'worried' | 'skeptic';
  eyes?: 'open' | 'closed' | 'half' | 'wide' | 'down';
};
export type P2 = {
  who: Who; x: number; y: number; s?: number; flip?: boolean;
  expr?: Expr2; blink?: number; talk?: number; lookX?: number; lookY?: number;
  tilt?: number; bob?: number; breathe?: number; apron?: boolean; tears?: number; rim?: number;
  hands?: React.ReactNode; // drawn above body, in body coords
  idp?: string;
};

const shade = (hex: string, f: number) => {
  const n = parseInt(hex.slice(1), 16);
  const c = (v: number) => Math.max(0, Math.min(255, Math.round(v * f)));
  return `rgb(${c((n >> 16) & 255)},${c((n >> 8) & 255)},${c(n & 255)})`;
};

type Look = { skin: string; hair: string; hair2: string; shirt: string; torsoW: number; iris: string; headW: number; jaw: number };
export const LOOK2: Record<Who, Look> = {
  dale: { skin: '#EDB894', hair: '#CFCBC6', hair2: '#A8A39C', shirt: '#3F6A8A', torsoW: 1.1, iris: '#3D2B20', headW: 1.06, jaw: 1.12 },
  rosa: { skin: '#C88A5E', hair: '#2F1C17', hair2: '#4E3128', shirt: '#F1E7D6', torsoW: 0.9, iris: '#2B170F', headW: 0.95, jaw: 0.9 },
  kyle: { skin: '#F4C9A6', hair: '#9A6233', hair2: '#C4874E', shirt: '#7E8A96', torsoW: 0.82, iris: '#3C6C8E', headW: 0.98, jaw: 0.92 },
  frank: { skin: '#D69873', hair: '#BDB6AE', hair2: '#948C84', shirt: '#6B3F2E', torsoW: 1.22, iris: '#2E2A24', headW: 1.08, jaw: 1.15 },
  kowalski: { skin: '#F2CDB4', hair: '#E4E3EC', hair2: '#C2C0CE', shirt: '#7A5891', torsoW: 0.94, iris: '#4A5A70', headW: 0.96, jaw: 0.92 },
  linda: { skin: '#B5795A', hair: '#3E2F28', hair2: '#5A463C', shirt: '#2F6B66', torsoW: 0.95, iris: '#2E2018', headW: 0.97, jaw: 0.95 },
  marlene: { skin: '#EDBF9C', hair: '#C9632F', hair2: '#E08A4F', shirt: '#E7A1AE', torsoW: 1.02, iris: '#3E5A3A', headW: 1.0, jaw: 1.0 },
  briggs: { skin: '#8A573E', hair: '#1D1715', hair2: '#33292400', shirt: '#2C5A97', torsoW: 1.14, iris: '#24170F', headW: 1.03, jaw: 1.08 },
  pham: { skin: '#E1B28A', hair: '#222', hair2: '#444', shirt: '#9AA66A', torsoW: 0.98, iris: '#24170F', headW: 0.98, jaw: 1.0 },
  june: { skin: '#EFC6A8', hair: '#D9D3CB', hair2: '#B9B2A8', shirt: '#E9A6B0', torsoW: 0.92, iris: '#4E6A52', headW: 0.95, jaw: 0.92 },
};

const SH = 'url(#pp)';
const SHS = 'url(#pps)';

export const Mitten: React.FC<{ x: number; y: number; skin: string; r?: number; s?: number }> = ({ x, y, skin, r = 0, s = 1 }) => (
  <g transform={`translate(${x} ${y}) rotate(${r}) scale(${s})`} filter={SHS}>
    <path d="M -26 10 C -30 -16 -16 -32 4 -30 C 22 -28 30 -12 26 8 C 22 26 -22 28 -26 10 Z" fill={skin} />
    <path d="M -24 -2 C -40 -10 -40 -26 -28 -24 C -20 -22 -16 -14 -14 -8 Z" fill={skin} />
    <path d="M -6 -26 L -4 -6 M 8 -27 L 8 -6" stroke={shade(skin, 0.8)} strokeWidth={2.5} strokeLinecap="round" />
  </g>
);

export const Person2: React.FC<P2> = (p) => {
  const L = LOOK2[p.who];
  const s = p.s ?? 1;
  const e = p.expr ?? {};
  const id = p.idp ?? `${p.who}${Math.round(p.x)}`;
  const tw = L.torsoW, hw = L.headW, jw = L.jaw;
  const talk = Math.max(0, Math.min(1, p.talk ?? 0));
  const lx = (p.lookX ?? 0) * 5, ly = (p.lookY ?? 0) * 4;
  const skinD = shade(L.skin, 0.84), skinDD = shade(L.skin, 0.7);
  const apron = p.apron ?? (p.who === 'dale' || p.who === 'rosa' || p.who === 'kyle');
  const lids = e.eyes === 'closed' ? 1 : e.eyes === 'half' ? 0.5 : e.eyes === 'down' ? 0.45 : e.eyes === 'wide' ? -0.15 : 0.12;
  const lid = Math.min(1, Math.max(lids, p.blink ?? 0));
  const breathe = p.breathe ?? 0;
  const ft = p.flip ? 'scale(-1 1)' : undefined;

  // head geometry
  const headPath = `M ${-95 * hw} -432 C ${-95 * hw} -503 ${-52 * hw} -530 0 -530 C ${52 * hw} -530 ${95 * hw} -503 ${95 * hw} -432 C ${96 * jw} -372 ${62 * jw} -318 0 -312 C ${-62 * jw} -318 ${-96 * jw} -372 ${-95 * hw} -432 Z`;

  // ---------- eyes ----------
  const eye = (side: number) => {
    const cx = side * 36 * hw, cy = -432;
    const rx = 17, ry = e.eyes === 'wide' ? 15 : 13;
    const cid = `e${id}${side}`;
    const lidY = cy - ry + lid * 2 * ry;
    const browTilt = e.brow === 'angry' ? side * -4 : e.brow === 'sad' || e.brow === 'worried' ? side * 4 : 0;
    return (
      <g key={side}>
        <clipPath id={cid}><ellipse cx={cx} cy={cy} rx={rx} ry={ry} /></clipPath>
        <ellipse cx={cx} cy={cy} rx={rx} ry={ry} fill="#FFFBF2" />
        <g clipPath={`url(#${cid})`}>
          <circle cx={cx + lx} cy={cy + ly + (e.eyes === 'down' ? 5 : 1)} r={10.5} fill={L.iris} />
          <circle cx={cx + lx} cy={cy + ly + (e.eyes === 'down' ? 5 : 1)} r={5.5} fill="#120B08" />
          <circle cx={cx + lx + 4} cy={cy + ly - 3} r={3} fill="#fff" />
          {/* lid */}
          <path d={`M ${cx - rx - 4} ${cy - ry - 30} L ${cx + rx + 4} ${cy - ry - 30} L ${cx + rx + 4} ${lidY + browTilt * (side > 0 ? 1 : -1) * 0.5} L ${cx - rx - 4} ${lidY - browTilt * (side > 0 ? 1 : -1) * 0.5} Z`} fill={skinD} />
          <path d={`M ${cx - rx - 4} ${lidY - browTilt * (side > 0 ? 1 : -1) * 0.5} L ${cx + rx + 4} ${lidY + browTilt * (side > 0 ? 1 : -1) * 0.5}`} stroke="#2A1A14" strokeWidth={3.5} />
        </g>
        <ellipse cx={cx} cy={cy} rx={rx} ry={ry} fill="none" stroke="#2A1A14" strokeWidth={2.5} opacity={0.55} />
        {(p.who === 'rosa' || p.who === 'linda' || p.who === 'marlene' || p.who === 'kowalski' || p.who === 'june') && lid < 0.9 ? (
          <path d={`M ${cx + side * 14} ${cy - ry + 4} l ${side * 8} -6 M ${cx + side * 8} ${cy - ry + 1} l ${side * 5} -7`} stroke="#2A1A14" strokeWidth={3} strokeLinecap="round" />
        ) : null}
      </g>
    );
  };

  // ---------- brows ----------
  const brow = (side: number) => {
    const cx = side * 37 * hw, by = -468;
    let inner = 0, outer = 0;
    if (e.brow === 'angry') { inner = 10; outer = -4; }
    if (e.brow === 'sad' || e.brow === 'worried') { inner = -10; outer = 4; }
    if (e.brow === 'raised') { inner = -10; outer = -8; }
    if (e.brow === 'skeptic') { inner = side > 0 ? -12 : 4; outer = side > 0 ? -10 : 2; }
    const xi = cx - side * 20, xo = cx + side * 20;
    const thick = p.who === 'dale' || p.who === 'frank' ? 13 : p.who === 'kyle' ? 8 : 7;
    const col = p.who === 'dale' || p.who === 'frank' ? L.hair2 : p.who === 'kowalski' ? L.hair2 : shade(L.hair, 0.9);
    return (
      <path key={side} filter={SHS} d={`M ${xi} ${by + inner} Q ${cx} ${by - 8 + (inner + outer) / 2} ${xo} ${by + outer}`} stroke={col} strokeWidth={thick} fill="none" strokeLinecap="round" />
    );
  };

  // ---------- mouth ----------
  const my = p.who === 'dale' ? -358 : -362;
  let mouth: React.ReactNode;
  if (talk > 0.06) {
    const w = 18 + talk * 4, h = 4 + talk * 16;
    mouth = (
      <g>
        <path d={`M ${-w} ${my - 2} Q 0 ${my - 6} ${w} ${my - 2} Q ${w * 0.75} ${my + h} 0 ${my + h} Q ${-w * 0.75} ${my + h} ${-w} ${my - 2} Z`} fill="#4A1C1E" />
        <path d={`M ${-w * 0.7} ${my - 1} Q 0 ${my - 4} ${w * 0.7} ${my - 1} L ${w * 0.6} ${my + 3} Q 0 ${my + 1} ${-w * 0.6} ${my + 3} Z`} fill="#F7F2EA" opacity={talk > 0.3 ? 1 : 0} />
        <ellipse cx={0} cy={my + h * 0.72} rx={w * 0.45} ry={h * 0.28} fill="#C55A5E" opacity={talk > 0.45 ? 1 : 0} />
      </g>
    );
  } else {
    const m = e.mouth ?? 'neutral';
    const d =
      m === 'smile' ? `M -22 ${my - 4} Q 0 ${my + 14} 22 ${my - 4}` :
      m === 'grin' ? `M -26 ${my - 6} Q 0 ${my + 22} 26 ${my - 6} Q 0 ${my + 2} -26 ${my - 6} Z` :
      m === 'sad' ? `M -18 ${my + 6} Q 0 ${my - 7} 18 ${my + 6}` :
      m === 'flat' ? `M -17 ${my + 1} L 17 ${my + 1}` :
      m === 'tight' ? `M -12 ${my + 1} Q 0 ${my - 1} 12 ${my + 1}` :
      m === 'smirk' ? `M -16 ${my + 2} Q 6 ${my + 5} 22 ${my - 7}` :
      m === 'o' ? '' :
      `M -18 ${my} Q 0 ${my + 5} 18 ${my}`;
    mouth = m === 'o'
      ? <ellipse cx={0} cy={my + 4} rx={9} ry={12} fill="#4A1C1E" />
      : <path d={d} stroke="#4A1C1E" strokeWidth={5.5} fill={m === 'grin' ? '#FFFFFF' : 'none'} strokeLinecap="round" strokeLinejoin="round" />;
  }

  // ---------- hair ----------
  const hairBack = (() => {
    switch (p.who) {
      case 'rosa': return (
        <g filter={SH}>
          <path d="M -114 -432 C -132 -532 -52 -572 8 -566 C 84 -562 134 -514 116 -420 C 124 -352 134 -290 146 -214 C 104 -192 -104 -192 -146 -214 C -132 -292 -122 -352 -114 -432 Z" fill={L.hair} />
          <path d="M 100 -380 C 110 -320 120 -270 130 -222 C 118 -260 104 -300 96 -350 Z" fill={L.hair2} />
        </g>);
      case 'linda': return <path filter={SH} d="M -106 -430 C -120 -520 -50 -556 0 -552 C 56 -556 120 -520 108 -430 C 114 -380 116 -350 110 -320 L -110 -320 C -116 -350 -114 -380 -106 -430 Z" fill={L.hair} />;
      case 'marlene': return (
        <g filter={SH}>
          <path d="M -100 -430 C -116 -520 -40 -560 8 -556 C 60 -556 118 -520 104 -430 C 110 -400 112 -370 106 -350 L -106 -350 C -112 -370 -108 -400 -100 -430 Z" fill={L.hair} />
          <circle cx={0} cy={-560} r={40} fill={L.hair} />
        </g>);
      case 'june': return <g filter={SH}><circle cx={0} cy={-548} r={46} fill={L.hair} /><path d="M -100 -430 C -110 -520 -40 -546 0 -544 C 44 -546 110 -520 100 -430 L -100 -430 Z" fill={L.hair} /></g>;
      case 'kowalski': return (
        <g filter={SH} fill={L.hair}>
          {[[-92, -460, 34], [-70, -508, 36], [-30, -540, 38], [14, -546, 38], [56, -526, 36], [88, -484, 34], [100, -440, 28], [-100, -420, 26], [-10, -510, 30]].map(([cx, cy, r], i) => (
            <circle key={i} cx={cx} cy={cy} r={r} />
          ))}
        </g>);
      default: return null;
    }
  })();

  const hairFront = (() => {
    switch (p.who) {
      case 'dale': return (
        <g filter={SH}>
          <path d="M -98 -416 C -116 -450 -108 -494 -82 -506 C -88 -486 -86 -468 -92 -452 C -80 -476 -68 -486 -56 -490 C -68 -466 -78 -444 -84 -404 Z" fill={L.hair} />
          <path d="M 98 -416 C 116 -450 108 -494 82 -506 C 88 -486 86 -468 92 -452 C 80 -476 68 -486 56 -490 C 68 -466 78 -444 84 -404 Z" fill={L.hair} />
          <path d="M -58 -514 C -30 -536 30 -540 66 -512" stroke={L.hair} strokeWidth={7} fill="none" strokeLinecap="round" />
          <path d="M -46 -522 C -10 -544 34 -540 58 -522" stroke={L.hair2} strokeWidth={5} fill="none" strokeLinecap="round" />
        </g>);
      case 'frank': return (
        <g filter={SH}>
          <path d="M -100 -410 C -112 -446 -104 -476 -84 -488 L -86 -456 C -92 -444 -94 -428 -92 -404 Z" fill={L.hair} />
          <path d="M 100 -410 C 112 -446 104 -476 84 -488 L 86 -456 C 92 -444 94 -428 92 -404 Z" fill={L.hair} />
        </g>);
      case 'rosa': return (
        <g filter={SH}>
          <path d="M -98 -438 C -102 -522 -32 -552 20 -544 C 82 -538 106 -498 98 -428 C 88 -482 62 -502 32 -500 C 12 -470 -42 -456 -98 -438 Z" fill={L.hair} />
          <path d="M -60 -500 C -30 -530 20 -536 50 -520" stroke={L.hair2} strokeWidth={5} fill="none" strokeLinecap="round" />
        </g>);
      case 'kyle': return (
        <g filter={SH}>
          <path d="M -98 -440 C -108 -520 -44 -560 10 -550 C 56 -562 112 -528 98 -440 C 90 -476 76 -484 64 -468 C 58 -500 28 -506 8 -488 C -12 -510 -50 -506 -58 -480 C -70 -496 -92 -484 -98 -440 Z" fill={L.hair} />
          <path d="M 4 -552 C 20 -580 44 -584 52 -572 C 36 -572 24 -566 14 -548 Z" fill={L.hair} />
          <path d="M -40 -520 C -20 -536 10 -538 30 -526" stroke={L.hair2} strokeWidth={5} fill="none" strokeLinecap="round" />
        </g>);
      case 'june': return <path filter={SH} d="M -98 -436 C -100 -510 -40 -536 0 -534 C 40 -536 100 -510 98 -436 C 80 -478 40 -492 0 -490 C -40 -492 -80 -478 -98 -436 Z" fill={L.hair} />;
      case 'linda': return <path filter={SH} d="M -98 -432 C -102 -514 -40 -544 0 -542 C 52 -544 104 -514 98 -432 C 80 -480 40 -494 0 -492 C -40 -494 -80 -480 -98 -432 Z" fill={L.hair} />;
      case 'marlene': return <path filter={SH} d="M -98 -432 C -104 -520 -24 -552 24 -542 C 76 -536 106 -500 98 -432 C 86 -476 54 -488 34 -484 C 12 -458 -50 -456 -98 -432 Z" fill={L.hair} />;
      case 'briggs': return (
        <g filter={SH}>
          <path d="M -92 -460 C -92 -512 -50 -538 0 -538 C 50 -538 92 -512 92 -460 L 92 -470 C 70 -486 -70 -486 -92 -470 Z" fill={L.hair} />
          <path d="M -100 -470 C -100 -540 100 -540 100 -470 L 110 -460 L -110 -460 Z" fill="#2C5A97" />
          <path d="M -40 -462 L 130 -462 C 120 -440 -20 -442 -40 -462 Z" fill="#244B80" />
          <text transform={ft} x={0} y={-486} textAnchor="middle" fontFamily="Fraunces" fontWeight={900} fontSize={30} fill="#F2E6CF">MH</text>
        </g>);
      case 'pham': return <path filter={SH} d="M -96 -440 C -100 -516 -40 -540 6 -538 C 56 -540 100 -510 96 -440 C 84 -478 58 -494 26 -496 C -10 -494 -64 -484 -96 -440 Z" fill={L.hair} />;
      default: return null;
    }
  })();

  // ---------- torso & clothes ----------
  const torso = `M ${-152 * tw} 0 L ${-144 * tw} -190 Q ${-138 * tw} -256 ${-74 * tw} -266 L ${74 * tw} -266 Q ${138 * tw} -256 ${144 * tw} -190 L ${152 * tw} 0 Z`;
  const tclip = `tc${id}`;
  const clothes = (() => {
    switch (p.who) {
      case 'dale': return (
        <g opacity={0.5}>
          {[-130, -86, -42, 2, 46, 90, 134].map((x) => <rect key={x} x={x * tw - 7} y={-270} width={14} height={270} fill="#22405A" />)}
          {[-236, -182, -128, -74, -20].map((y) => <rect key={y} x={-170 * tw} y={y} width={340 * tw} height={10} fill="#22405A" />)}
          {[-108, -20, 68].map((x) => <rect key={x} x={x * tw} y={-270} width={4} height={270} fill="#C9463E" opacity={0.8} />)}
        </g>);
      case 'frank': return (
        <g>
          <g opacity={0.35}>{[-120, -70, -20, 30, 80, 130].map((x) => <rect key={x} x={x * tw} y={-270} width={16} height={270} fill="#3A1F15" />)}</g>
          <path d={`M ${-150 * tw} -170 L ${-70} -266 L -48 0 L ${-160 * tw} 0 Z`} fill="#F2C230" filter={SHS} />
          <path d={`M ${150 * tw} -170 L 70 -266 L 48 0 L ${160 * tw} 0 Z`} fill="#F2C230" filter={SHS} />
          <rect x={-150 * tw} y={-100} width={100} height={14} fill="#E9EEF2" />
          <rect x={52} y={-100} width={100 * tw} height={14} fill="#E9EEF2" />
        </g>);
      case 'kyle': return (
        <g>
          <path d="M -60 -266 Q 0 -214 60 -266 L 70 -250 Q 0 -190 -70 -250 Z" fill={shade(L.shirt, 0.72)} />
          <path d="M -20 -230 L -24 -150 M 20 -230 L 24 -150" stroke="#F2F2F2" strokeWidth={5} strokeLinecap="round" />
        </g>);
      case 'kowalski': return (
        <g>
          <path d="M -40 -266 L 0 -150 L 40 -266 Z" fill="#EFE7DA" />
          <path d="M -40 -266 L 0 -150 L 0 0" stroke={shade(L.shirt, 0.7)} strokeWidth={7} fill="none" />
          {[-120, -60, -10].map((y) => <circle key={y} cx={-14} cy={y} r={9} fill="#E9D7B5" filter={SHS} />)}
          {Array.from({ length: 9 }).map((_, i) => {
            const a = Math.PI * (0.15 + i * 0.0875);
            return <circle key={i} cx={Math.cos(a) * 44} cy={-262 + Math.sin(a) * 52} r={7} fill="#FBF7EC" filter={SHS} />;
          })}
          <g filter={SHS}><circle cx={60} cy={-200} r={12} fill="#C9A44A" /><circle cx={60} cy={-200} r={6} fill="#9E3A4E" /></g>
        </g>);
      case 'linda': return <path d="M -50 -266 Q 0 -230 50 -266" stroke="#F1E3C8" strokeWidth={12} fill="none" />;
      case 'marlene': return (
        <g>
          <path d={`M ${-110 * tw} -200 L ${110 * tw} -200 L ${120 * tw} 0 L ${-120 * tw} 0 Z`} fill="#FFFFFF" filter={SHS} />
          <text transform={ft} x={0} y={-150} textAnchor="middle" fontFamily="Caveat" fontWeight={700} fontSize={34} fill="#C9463E">Marlene</text>
        </g>);
      case 'briggs': return (
        <g>
          <text transform={ft} x={0} y={-120} textAnchor="middle" fontFamily="Fraunces" fontWeight={900} fontSize={54} fill="#F2E6CF">COACH</text>
          <path d="M -30 -230 Q 0 -150 30 -230" stroke="#C9C9C9" strokeWidth={3} fill="none" />
          <circle cx={0} cy={-160} r={12} fill="#C9C9C9" />
        </g>);
      default: return null;
    }
  })();

  const collar = (p.who === 'dale' || p.who === 'rosa' || p.who === 'frank' || p.who === 'pham') ? (
    <g filter={SHS}>
      <path d="M -44 -266 L -10 -214 L -2 -266 Z" fill={p.who === 'rosa' ? '#FFF9EF' : shade(L.shirt, 0.86)} />
      <path d="M 44 -266 L 10 -214 L 2 -266 Z" fill={p.who === 'rosa' ? '#FFF9EF' : shade(L.shirt, 0.86)} />
    </g>
  ) : null;

  const apronEl = apron ? (
    <g>
      <path d="M -40 -266 L -70 -176 M 40 -266 L 70 -176" stroke="#9E2C27" strokeWidth={14} strokeLinecap="round" />
      <g filter={SH}>
        <path d={`M ${-104 * tw} -180 L ${104 * tw} -180 L ${114 * tw} 10 L ${-114 * tw} 10 Z`} fill="#C8392F" />
        <path d={`M ${-96 * tw} -172 L ${96 * tw} -172 L ${105 * tw} 10 M ${-105 * tw} 10 L ${-96 * tw} -172`} fill="none" stroke="#F3D9B0" strokeWidth={2.5} strokeDasharray="7 6" opacity={0.8} />
      </g>
      <g filter={SHS}>
        <rect x={-58} y={-132} width={116} height={52} rx={6} fill="#B0322A" />
        <text transform={ft} x={0} y={-97} textAnchor="middle" fontFamily="Fraunces" fontWeight={900} fontSize={22} fill="#F6E4C6" letterSpacing={1.5}>HUTCH'S</text>
      </g>
      {p.who === 'dale' ? <g filter={SHS}><rect x={70} y={-190} width={8} height={56} rx={2} fill="#E8B83A" /><path d="M 70 -190 L 74 -204 L 78 -190 Z" fill="#3A2A20" /></g> : null}
      {p.who === 'rosa' ? (
        <g filter={SHS} transform="rotate(-6 -80 -150)">
          <rect x={-120} y={-170} width={74} height={30} rx={4} fill="#FBF3E4" />
          <text transform={p.flip ? 'translate(-166 0) scale(-1 1)' : undefined} x={-83} y={-148} textAnchor="middle" fontFamily="Caveat" fontWeight={700} fontSize={24} fill="#2F1C17">Rosa</text>
        </g>
      ) : null}
    </g>
  ) : null;

  const glasses = p.who === 'dale' ? (
    <g filter={SHS} fill="none" stroke="#2D2A28" strokeWidth={5.5}>
      <rect x={-64 * hw} y={-452} width={54} height={40} rx={12} fill="rgba(255,255,255,0.10)" />
      <rect x={10 * hw} y={-452} width={54} height={40} rx={12} fill="rgba(255,255,255,0.10)" />
      <path d={`M ${-10 * hw} -436 Q 0 -444 ${10 * hw} -436`} />
      <path d={`M ${-64 * hw} -440 L ${-96 * hw} -446 M ${64 * hw} -440 L ${96 * hw} -446`} />
    </g>
  ) : p.who === 'kowalski' ? (
    <g filter={SHS}>
      <path d={`M ${-70} -452 C -66 -460 -22 -462 -8 -448 C -10 -420 -60 -414 -66 -432 Z`} fill="rgba(255,255,255,0.12)" stroke="#8E3E8E" strokeWidth={5} />
      <path d={`M 70 -452 C 66 -460 22 -462 8 -448 C 10 -420 60 -414 66 -432 Z`} fill="rgba(255,255,255,0.12)" stroke="#8E3E8E" strokeWidth={5} />
      <path d="M -8 -444 Q 0 -450 8 -444" stroke="#8E3E8E" strokeWidth={4} fill="none" />
      <path d="M -70 -446 C -100 -380 -96 -320 -80 -270 M 70 -446 C 100 -380 96 -320 80 -270" stroke="#D9C38A" strokeWidth={2.5} fill="none" strokeDasharray="2 4" />
    </g>
  ) : null;

  const facial = (() => {
    if (p.who === 'dale') return (
      <path filter={SHS} d="M -52 -384 C -40 -408 -12 -406 0 -394 C 12 -406 40 -408 52 -384 C 58 -364 42 -354 28 -362 C 16 -370 6 -374 0 -372 C -6 -374 -16 -370 -28 -362 C -42 -354 -58 -364 -52 -384 Z" fill={L.hair} />);
    if (p.who === 'frank') return (
      <g filter={SH}>
        <path d="M -94 -420 C -92 -352 -54 -304 0 -298 C 54 -304 92 -352 94 -420 C 82 -384 60 -366 34 -370 L -34 -370 C -60 -366 -82 -384 -94 -420 Z" fill={L.hair} />
        <path d="M -40 -388 C -24 -404 24 -404 40 -388 C 24 -380 -24 -380 -40 -388 Z" fill={L.hair2} />
      </g>);
    return null;
  })();

  const nose = (() => {
    if (p.who === 'dale' || p.who === 'frank') return <g filter={SHS}><ellipse cx={0} cy={-402} rx={17} ry={15} fill={shade(L.skin, 0.93)} /><ellipse cx={-5} cy={-406} rx={6} ry={4} fill="#fff" opacity={0.25} /></g>;
    if (p.who === 'kyle') return <path filter={SHS} d="M -4 -428 C -10 -410 -14 -398 -6 -394 C 2 -390 12 -394 12 -400" fill={shade(L.skin, 0.95)} stroke={skinDD} strokeWidth={2} />;
    return <path d="M -2 -426 C -8 -410 -14 -400 -6 -396 C 2 -392 10 -395 13 -400" stroke={skinDD} strokeWidth={3.5} fill="none" strokeLinecap="round" />;
  })();

  const freckles = p.who === 'kyle' ? (
    <g fill="#C98559" opacity={0.75}>
      {[[-46, -398], [-38, -392], [-52, -390], [46, -398], [38, -392], [52, -390], [-44, -384], [44, -384]].map(([x, y], i) => <circle key={i} cx={x} cy={y} r={2.6} />)}
    </g>
  ) : null;

  const wrinkles = (p.who === 'dale' || p.who === 'frank' || p.who === 'kowalski') ? (
    <g stroke={skinDD} strokeWidth={3} fill="none" strokeLinecap="round" opacity={0.55}>
      <path d="M -30 -500 Q 0 -506 30 -500" /><path d="M -22 -489 Q 0 -493 22 -489" />
      <path d="M -62 -430 l -8 -4 M -62 -424 l -8 2 M 62 -430 l 8 -4 M 62 -424 l 8 2" />
    </g>
  ) : null;

  const tears = (p.tears ?? 0) > 0 ? (
    <g opacity={p.tears}>
      <path d="M -36 -416 Q -42 -386 -36 -372 Q -30 -386 -36 -416 Z" fill="#A9DDF6" />
      <path d="M 36 -416 Q 30 -386 36 -372 Q 42 -386 36 -416 Z" fill="#A9DDF6" />
    </g>
  ) : null;

  const extras = (() => {
    if (p.who === 'rosa') return (
      <g>
        <g filter={SHS}><circle cx={-97 * hw} cy={-392} r={11} fill="none" stroke="#E2B44C" strokeWidth={4} /><circle cx={97 * hw} cy={-392} r={11} fill="none" stroke="#E2B44C" strokeWidth={4} /></g>
        <g filter={SHS} transform="rotate(-62 92 -470)"><rect x={60} y={-476} width={70} height={10} rx={2} fill="#F0C33C" /><path d="M 130 -476 L 144 -471 L 130 -466 Z" fill="#E7C9A0" /><rect x={52} y={-476} width={10} height={10} fill="#E58A9A" /></g>
      </g>);
    if (p.who === 'frank') return <ellipse cx={-30} cy={-506} rx={24} ry={10} fill="#fff" opacity={0.25} transform="rotate(-20 -30 -506)" />;
    return null;
  })();

  const rim = p.rim ?? 0.8;
  const facing = p.flip ? 1 : -1; // window light from screen-left

  return (
    <g transform={`translate(${p.x} ${p.y + (p.bob ?? 0)}) scale(${(p.flip ? -1 : 1) * s} ${s})`}>
      {hairBack}
      <g transform={`scale(${1 + breathe * 0.012} ${1 + breathe * 0.02})`}>
        <clipPath id={tclip}><path d={torso} /></clipPath>
        <path d={torso} fill={L.shirt} filter={SH} />
        <g clipPath={`url(#${tclip})`}>
          {clothes}
          <rect x={-200} y={-280} width={400} height={300} fill={`url(#rimL)`} opacity={rim * 0.6} transform={facing > 0 ? 'scale(-1 1)' : undefined} />
        </g>
        {collar}
        {apronEl}
        {p.hands}
      </g>
      <g transform={`translate(0 18) rotate(${p.tilt ?? 0} 0 -300)`}>
        <rect x={-34} y={-340} width={68} height={82} fill={skinD} />
        <path d="M -34 -300 Q 0 -276 34 -300 L 34 -262 L -34 -262 Z" fill={skinDD} opacity={0.5} />
        <g filter={SHS}>
          <ellipse cx={-94 * hw} cy={-420} rx={15} ry={24} fill={skinD} />
          <ellipse cx={94 * hw} cy={-420} rx={15} ry={24} fill={skinD} />
        </g>
        <g filter={SH}><path d={headPath} fill={L.skin} /></g>
        <clipPath id={`h${id}`}><path d={headPath} /></clipPath>
        <g clipPath={`url(#h${id})`}>
          <path d={`M ${-95 * hw} -432 C ${-96 * jw} -372 ${-62 * jw} -318 0 -312 C -40 -330 -70 -370 -76 -432 Z`} fill={skinD} opacity={0.4} transform={facing > 0 ? 'scale(-1 1)' : undefined} />
          <rect x={-120} y={-540} width={240} height={240} fill="url(#rimL)" opacity={rim} transform={facing > 0 ? 'scale(-1 1)' : undefined} />
        </g>
        <ellipse cx={-56 * hw} cy={-392} rx={17} ry={10} fill="#E46F66" opacity={0.28} />
        <ellipse cx={56 * hw} cy={-392} rx={17} ry={10} fill="#E46F66" opacity={0.28} />
        {wrinkles}{freckles}
        {eye(-1)}{eye(1)}
        {brow(-1)}{brow(1)}
        {nose}
        {mouth}
        {facial}
        {tears}
        {glasses}
        {hairFront}
        {extras}
      </g>
    </g>
  );
};

export const Defs2: React.FC = () => (
  <defs>
    <filter id="pp" x="-20%" y="-20%" width="140%" height="150%">
      <feDropShadow dx="0" dy="5" stdDeviation="5" floodColor="#2A160C" floodOpacity="0.26" />
    </filter>
    <filter id="pps" x="-30%" y="-30%" width="160%" height="170%">
      <feDropShadow dx="0" dy="2.5" stdDeviation="2.2" floodColor="#2A160C" floodOpacity="0.3" />
    </filter>
    <filter id="ppl" x="-10%" y="-10%" width="120%" height="130%">
      <feDropShadow dx="0" dy="10" stdDeviation="12" floodColor="#1A0D06" floodOpacity="0.38" />
    </filter>
    <filter id="blur2"><feGaussianBlur stdDeviation="1.6" /></filter>
    <filter id="blur6"><feGaussianBlur stdDeviation="6" /></filter>
    <filter id="blur14" x="-20%" y="-20%" width="140%" height="140%"><feGaussianBlur stdDeviation="14" /></filter>
    <filter id="glow" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="30" /></filter>
    <linearGradient id="rimL" x1="0" x2="1" y1="0" y2="0">
      <stop offset="0" stopColor="#FFE6B8" stopOpacity={0.55} />
      <stop offset="0.18" stopColor="#FFE6B8" stopOpacity={0} />
    </linearGradient>
    <radialGradient id="vig2" cx="0.5" cy="0.48" r="0.72">
      <stop offset="0.68" stopColor="#120804" stopOpacity={0} />
      <stop offset="1" stopColor="#120804" stopOpacity={0.3} />
    </radialGradient>
    <linearGradient id="shaft" x1="0" x2="1" y1="0" y2="1">
      <stop offset="0" stopColor="#FFF0C8" stopOpacity={0.55} />
      <stop offset="0.7" stopColor="#FFE3A6" stopOpacity={0.06} />
      <stop offset="1" stopColor="#FFE3A6" stopOpacity={0} />
    </linearGradient>
    <linearGradient id="gradeWarm" x1="0" x2="1" y1="0" y2="1">
      <stop offset="0" stopColor="#FFC37A" stopOpacity={0.14} />
      <stop offset="0.55" stopColor="#FFC37A" stopOpacity={0} />
      <stop offset="1" stopColor="#1E4A5A" stopOpacity={0.06} />
    </linearGradient>
  </defs>
);
