import React from 'react';

export type Expr = {
  mouth?: 'neutral' | 'smile' | 'sad' | 'flat' | 'smirk' | 'grin';
  brow?: 'neutral' | 'angry' | 'sad' | 'raised' | 'worried';
  eyes?: 'open' | 'closed' | 'half' | 'wide';
};

export type PersonProps = {
  who: 'dale' | 'rosa' | 'kyle' | 'frank' | 'kowalski' | 'linda' | 'marlene' | 'briggs' | 'pham';
  x: number; y: number; s?: number; flip?: boolean;
  expr?: Expr; blink?: number; talk?: number; lookX?: number; lookY?: number;
  tilt?: number; bob?: number; apron?: boolean; young?: boolean; tears?: number;
  children?: React.ReactNode; // props held in front (drawn above torso)
};

const darken = (hex: string, f: number) => {
  const n = parseInt(hex.slice(1), 16);
  const r = Math.round(((n >> 16) & 255) * f), g = Math.round(((n >> 8) & 255) * f), b = Math.round((n & 255) * f);
  return `rgb(${r},${g},${b})`;
};

type Look = { skin: string; hair: string; shirt: string; brow: string; torsoW: number; iris: string };
const LOOKS: Record<PersonProps['who'], Look> = {
  dale: { skin: '#E9B998', hair: '#C9C6C2', shirt: '#4F6E8C', brow: '#9E9A95', torsoW: 1.08, iris: '#4A3A2E' },
  rosa: { skin: '#C98F67', hair: '#3A2620', shirt: '#E9E1D2', brow: '#2E1E18', torsoW: 0.92, iris: '#3B2418' },
  kyle: { skin: '#F2C7A6', hair: '#8A5A33', shirt: '#8C949C', brow: '#6E4527', torsoW: 0.86, iris: '#3E6A8A' },
  frank: { skin: '#D99C7C', hair: '#B9B4AE', shirt: '#7A4E3A', brow: '#8F877F', torsoW: 1.18, iris: '#3D3A33' },
  kowalski: { skin: '#F0CBB2', hair: '#DCDCE4', shirt: '#7B5C93', brow: '#A9A6AE', torsoW: 0.95, iris: '#4D5A6A' },
  linda: { skin: '#B98263', hair: '#4A3B33', shirt: '#3F6F6A', brow: '#3A2C25', torsoW: 0.95, iris: '#3A2A20' },
  marlene: { skin: '#EBC0A0', hair: '#C76B3A', shirt: '#E6A9B4', brow: '#9C522C', torsoW: 1.0, iris: '#3E5A3A' },
  briggs: { skin: '#8E5B42', hair: '#1F1A17', shirt: '#2F5D9A', brow: '#1F1A17', torsoW: 1.1, iris: '#2A1C14' },
  pham: { skin: '#E3B68F', hair: '#2A2A2A', shirt: '#9AA66A', brow: '#2A2A2A', torsoW: 0.98, iris: '#2A1E14' },
};

export const Person: React.FC<PersonProps> = (p) => {
  const L = LOOKS[p.who];
  const s = p.s ?? 1;
  const e = p.expr ?? {};
  const blink = p.blink ?? 0;
  const talk = Math.max(0, Math.min(1, p.talk ?? 0));
  const lx = (p.lookX ?? 0) * 4, ly = (p.lookY ?? 0) * 3;
  const tw = L.torsoW;
  const skinSh = darken(L.skin, 0.86);
  const apron = p.apron ?? (p.who === 'dale' || p.who === 'rosa' || p.who === 'kyle');
  const old = p.who === 'dale' || p.who === 'frank' || p.who === 'kowalski';
  const eyeOpen = e.eyes === 'closed' ? 0 : e.eyes === 'half' ? 0.55 : e.eyes === 'wide' ? 1.2 : 1;
  const open = Math.max(0, eyeOpen * (1 - blink));

  // brows
  const browY = -362;
  const bShape = (side: number) => {
    const xo = side * 28;
    let inner = 0, outer = 0;
    if (e.brow === 'angry') { inner = 7; outer = -3; }
    if (e.brow === 'sad' || e.brow === 'worried') { inner = -7; outer = 3; }
    if (e.brow === 'raised') { inner = -8; outer = -8; }
    const x1 = xo - side * 16, x2 = xo + side * 16;
    return `M ${x1} ${browY + inner} Q ${xo} ${browY - 7 + (inner + outer) / 2} ${x2} ${browY + outer}`;
  };

  // mouth
  const my = -286;
  let mouth: React.ReactNode;
  if (talk > 0.08) {
    const w = 15 + talk * 3, h = 3 + talk * 11;
    mouth = (
      <g>
        <path d={`M ${-w} ${my - 2} Q 0 ${my - 5} ${w} ${my - 2} Q ${w * 0.7} ${my + h} 0 ${my + h} Q ${-w * 0.7} ${my + h} ${-w} ${my - 2} Z`} fill="#5A2626" />
        <path d={`M ${-w * 0.5} ${my + h * 0.75} Q 0 ${my + h * 0.35} ${w * 0.5} ${my + h * 0.75} Q 0 ${my + h} ${-w * 0.5} ${my + h * 0.75} Z`} fill="#C9646A" opacity={talk > 0.4 ? 1 : 0} />
      </g>
    );
  } else {
    const m = e.mouth ?? 'neutral';
    const d =
      m === 'smile' ? `M -19 ${my - 3} Q 0 ${my + 11} 19 ${my - 3}` :
      m === 'grin' ? `M -22 ${my - 4} Q 0 ${my + 14} 22 ${my - 4} Q 0 ${my + 4} -22 ${my - 4} Z` :
      m === 'sad' ? `M -16 ${my + 4} Q 0 ${my - 6} 16 ${my + 4}` :
      m === 'flat' ? `M -15 ${my} L 15 ${my}` :
      m === 'smirk' ? `M -14 ${my + 1} Q 4 ${my + 3} 18 ${my - 5}` :
      `M -16 ${my} Q 0 ${my + 4} 16 ${my}`;
    mouth = <path d={d} stroke="#6B3030" strokeWidth={4.5} fill={m === 'grin' ? '#FFFFFF' : 'none'} strokeLinecap="round" strokeLinejoin="round" />;
  }

  const eye = (side: number) => {
    const cx = side * 27, cy = -333;
    if (open < 0.12) {
      return <path key={side} d={`M ${cx - 13} ${cy} Q ${cx} ${cy + 7} ${cx + 13} ${cy}`} stroke="#2B1D18" strokeWidth={4} fill="none" strokeLinecap="round" />;
    }
    const ry = 9.5 * Math.min(open, 1.2);
    return (
      <g key={side}>
        <ellipse cx={cx} cy={cy} rx={13} ry={ry} fill="#FFFDF8" />
        <clipPath id={`c${p.who}${side}${Math.round(p.x)}`}><ellipse cx={cx} cy={cy} rx={13} ry={ry} /></clipPath>
        <g clipPath={`url(#c${p.who}${side}${Math.round(p.x)})`}>
          <circle cx={cx + lx} cy={cy + ly + 1} r={7.2} fill={L.iris} />
          <circle cx={cx + lx} cy={cy + ly + 1} r={3.6} fill="#140D0A" />
          <circle cx={cx + lx + 2.5} cy={cy + ly - 2} r={1.8} fill="#fff" />
        </g>
        <path d={`M ${cx - 14} ${cy - ry * 0.35} Q ${cx} ${cy - ry - 3} ${cx + 14} ${cy - ry * 0.35}`} stroke="#2B1D18" strokeWidth={3.6} fill="none" strokeLinecap="round" />
        {p.who === 'rosa' || p.who === 'linda' || p.who === 'marlene' ? (
          <path d={`M ${cx + side * 12} ${cy - ry * 0.5} l ${side * 6} -5`} stroke="#2B1D18" strokeWidth={3} strokeLinecap="round" />
        ) : null}
      </g>
    );
  };

  const head = 'M -70 -345 C -72 -402 -40 -420 0 -420 C 40 -420 72 -402 70 -345 C 69 -298 48 -256 0 -247 C -48 -256 -69 -298 -70 -345 Z';

  // ---------- hair layers ----------
  const hairBack = () => {
    switch (p.who) {
      case 'rosa': return <path d="M -84 -345 C -100 -425 -40 -446 4 -443 C 54 -444 100 -418 88 -335 C 92 -280 104 -228 116 -168 C 80 -150 -80 -150 -116 -168 C -104 -228 -94 -282 -84 -345 Z" fill={L.hair} />;
      case 'linda': return <path d="M -80 -345 C -96 -420 -40 -440 0 -438 C 44 -440 96 -420 82 -345 C 88 -300 92 -268 88 -240 L -88 -240 C -92 -268 -88 -300 -80 -345 Z" fill={L.hair} />;
      case 'marlene': return <path d="M -78 -345 C -92 -420 -40 -440 0 -438 C 44 -440 92 -420 80 -345 C 86 -310 88 -290 84 -270 L -84 -270 C -88 -290 -86 -310 -78 -345 Z" fill={L.hair} />;
      default: return null;
    }
  };
  const hairFront = () => {
    switch (p.who) {
      case 'dale': return (
        <g fill={L.hair}>
          <path d="M -73 -322 C -78 -362 -68 -392 -46 -402 L -48 -372 C -57 -362 -62 -346 -64 -318 Z" />
          <path d="M 73 -322 C 78 -362 68 -392 46 -402 L 48 -372 C 57 -362 62 -346 64 -318 Z" />
          <path d="M -50 -402 C -24 -420 24 -420 50 -402 C 34 -408 14 -411 -2 -405 C -20 -410 -36 -409 -50 -402 Z" />
        </g>);
      case 'frank': return (
        <g fill={L.hair}>
          <path d="M -73 -318 C -78 -352 -70 -376 -52 -388 L -54 -362 C -60 -352 -63 -338 -64 -314 Z" />
          <path d="M 73 -318 C 78 -352 70 -376 52 -388 L 54 -362 C 60 -352 63 -338 64 -314 Z" />
        </g>);
      case 'rosa': return <path d="M -75 -340 C -80 -406 -32 -434 10 -430 C 56 -427 82 -398 75 -338 C 68 -372 50 -392 18 -396 C 2 -378 -36 -366 -75 -340 Z" fill={L.hair} />;
      case 'kyle': return <path d="M -75 -348 C -82 -410 -34 -442 8 -434 C 42 -444 88 -416 77 -348 C 71 -378 60 -384 50 -370 C 46 -394 22 -400 6 -384 C -10 -402 -40 -400 -46 -378 C -56 -392 -71 -382 -75 -348 Z" fill={L.hair} />;
      case 'kowalski': return (
        <g fill={L.hair}>
          {[[-62, -360, 20], [-40, -398, 22], [-10, -414, 23], [22, -412, 22], [50, -394, 21], [66, -360, 19], [-70, -330, 15], [72, -332, 15], [5, -400, 18]].map(([cx, cy, r], i) => (
            <circle key={i} cx={cx} cy={cy} r={r} />
          ))}
        </g>);
      case 'linda': return <path d="M -74 -342 C -78 -404 -30 -430 0 -428 C 40 -430 80 -404 74 -342 C 60 -380 30 -392 0 -390 C -30 -392 -60 -380 -74 -342 Z" fill={L.hair} />;
      case 'marlene': return <path d="M -74 -340 C -80 -410 -20 -436 20 -428 C 60 -424 82 -396 74 -340 C 64 -376 40 -384 26 -380 C 10 -360 -40 -360 -74 -340 Z" fill={L.hair} />;
      case 'briggs': return <path d="M -70 -360 C -70 -404 -36 -422 0 -422 C 36 -422 70 -404 70 -360 C 56 -386 30 -396 0 -396 C -30 -396 -56 -386 -70 -360 Z" fill={L.hair} />;
      case 'pham': return <path d="M -72 -350 C -76 -408 -30 -428 4 -426 C 44 -428 78 -404 72 -350 C 64 -380 46 -392 20 -394 C -6 -392 -50 -384 -72 -350 Z" fill={L.hair} />;
    }
  };

  // ---------- torso / clothes ----------
  const torso = `M ${-138 * tw} 0 L ${-130 * tw} -150 Q ${-124 * tw} -198 ${-70 * tw} -207 L ${70 * tw} -207 Q ${124 * tw} -198 ${130 * tw} -150 L ${138 * tw} 0 Z`;
  const shirtCol = p.who === 'rosa' && p.young ? '#DCD3C2' : L.shirt;

  const clothesDetail = () => {
    switch (p.who) {
      case 'dale': // flannel stripes
        return (
          <g opacity={0.35}>
            {[-100, -60, -20, 20, 60, 100].map((x) => <rect key={x} x={x * tw - 5} y={-205} width={10} height={205} fill="#2E445A" />)}
            {[-180, -130, -80, -30].map((y) => <rect key={y} x={-140 * tw} y={y} width={280 * tw} height={8} fill="#2E445A" />)}
          </g>);
      case 'frank':
        return (
          <g>
            <g opacity={0.3}>{[-110, -70, -30, 10, 50, 90].map((x) => <rect key={x} x={x * tw} y={-205} width={12} height={205} fill="#3E241A" />)}</g>
            <path d={`M ${-128 * tw} -150 L ${-60} -205 L -40 0 L ${-138 * tw} 0 Z`} fill="#E8C34A" opacity={0.95} />
            <path d={`M ${128 * tw} -150 L 60 -205 L 40 0 L ${138 * tw} 0 Z`} fill="#E8C34A" opacity={0.95} />
            <rect x={-120 * tw} y={-90} width={80} height={10} fill="#D9D9D9" />
            <rect x={40} y={-90} width={80 * tw} height={10} fill="#D9D9D9" />
          </g>);
      case 'kyle': // hoodie strings
        return (
          <g>
            <path d="M -45 -205 Q 0 -170 45 -205" stroke={darken(L.shirt, 0.75)} strokeWidth={10} fill="none" />
            <path d="M -18 -190 L -22 -120 M 18 -190 L 22 -120" stroke="#EEE" strokeWidth={4} />
          </g>);
      case 'kowalski':
        return (
          <g>
            <path d="M -30 -205 L 0 -120 L 30 -205" fill="#EDE6DA" />
            <path d="M -30 -205 L 0 -120 L 0 0 M 30 -205 L 0 -120" stroke={darken(L.shirt, 0.7)} strokeWidth={5} fill="none" />
            {[-160, -110, -60, -10].map((y) => <circle key={y} cx={-8} cy={y + 40} r={5} fill="#E6D6B8" />)}
            <path d="M -32 -200 Q 0 -150 32 -200" stroke="#F5F1E6" strokeWidth={6} fill="none" strokeDasharray="1 9" strokeLinecap="round" />
          </g>);
      default:
        return null;
    }
  };

  const collar = () => {
    if (p.who === 'kyle' || p.who === 'kowalski') return null;
    const c = p.who === 'rosa' ? '#F4EFE6' : darken(shirtCol, 0.85);
    return (
      <g>
        <path d="M -34 -207 L -8 -168 L -2 -207 Z" fill={c} />
        <path d="M 34 -207 L 8 -168 L 2 -207 Z" fill={c} />
      </g>
    );
  };

  const apronEl = apron ? (
    <g>
      <path d={`M -36 -207 L -62 -140 M 36 -207 L 62 -140`} stroke="#A8302C" strokeWidth={12} />
      <path d={`M ${-92 * tw} -145 L ${92 * tw} -145 L ${100 * tw} 0 L ${-100 * tw} 0 Z`} fill="#C23B33" />
      <path d={`M ${-92 * tw} -145 L ${92 * tw} -145 L ${93 * tw} -135 L ${-93 * tw} -135 Z`} fill="#A8302C" />
      <rect x={-48} y={-110} width={96} height={42} rx={6} fill="#A8302C" />
      <text x={0} y={-82} textAnchor="middle" fontFamily="Inter" fontWeight={800} fontSize={17} fill="#F6E7D0" letterSpacing={1}>HUTCH'S</text>
      {p.who === 'rosa' && !p.young ? <rect x={52} y={-128} width={30} height={14} rx={3} fill="#F6E7D0" /> : null}
    </g>
  ) : null;

  const glasses = p.who === 'dale' || p.who === 'kowalski' ? (
    <g fill="none" stroke={p.who === 'dale' ? '#3A3A3A' : '#8A5A8F'} strokeWidth={3.4}>
      <rect x={-49} y={-349} width={42} height={30} rx={9} fill="rgba(255,255,255,0.12)" />
      <rect x={7} y={-349} width={42} height={30} rx={9} fill="rgba(255,255,255,0.12)" />
      <path d="M -7 -337 Q 0 -342 7 -337" />
      <path d="M -49 -340 L -70 -344 M 49 -340 L 70 -344" />
    </g>
  ) : null;

  const facialHair = () => {
    if (p.who === 'dale') return <path d="M -32 -298 C -22 -312 -6 -309 0 -302 C 6 -309 22 -312 32 -298 C 24 -291 10 -293 0 -296 C -10 -293 -24 -291 -32 -298 Z" fill={L.hair} />;
    if (p.who === 'frank') return (
      <g>
        <path d="M -66 -320 C -62 -270 -36 -244 0 -240 C 36 -244 62 -270 66 -320 C 58 -296 40 -282 20 -284 L -20 -284 C -40 -282 -58 -296 -66 -320 Z" fill={L.hair} opacity={0.9} />
        <path d="M -30 -300 C -18 -310 18 -310 30 -300 C 18 -294 -18 -294 -30 -300 Z" fill={L.hair} />
      </g>);
    return null;
  };

  const wrinkles = old ? (
    <g stroke={skinSh} strokeWidth={2.5} fill="none" strokeLinecap="round" opacity={0.8}>
      <path d="M -24 -385 Q 0 -390 24 -385" />
      <path d="M -18 -376 Q 0 -380 18 -376" />
      <path d="M -36 -305 Q -42 -295 -38 -284" />
      <path d="M 36 -305 Q 42 -295 38 -284" />
    </g>
  ) : null;

  const freckles = p.who === 'kyle' ? (
    <g fill="#C98A62" opacity={0.7}>
      {[[-34, -312], [-28, -306], [-40, -306], [34, -312], [28, -306], [40, -306]].map(([x, y], i) => <circle key={i} cx={x} cy={y} r={2} />)}
    </g>
  ) : null;

  const tears = (p.tears ?? 0) > 0 ? (
    <g opacity={p.tears}>
      <path d="M -30 -322 Q -34 -300 -30 -290 Q -26 -300 -30 -322 Z" fill="#9FD4F0" />
      <path d="M 30 -322 Q 26 -300 30 -290 Q 34 -300 30 -322 Z" fill="#9FD4F0" />
    </g>
  ) : null;

  const earrings = p.who === 'rosa' ? <g fill="#E7C46A"><circle cx={-74} cy={-305} r={4} /><circle cx={74} cy={-305} r={4} /></g> : null;
  const young = p.young ? <g /> : null;

  return (
    <g transform={`translate(${p.x} ${p.y + (p.bob ?? 0)}) scale(${(p.flip ? -1 : 1) * s} ${s})`}>
      {hairBack()}
      <clipPath id={`t${p.who}${Math.round(p.x)}`}><path d={torso} /></clipPath>
      <path d={torso} fill={shirtCol} />
      <g clipPath={`url(#t${p.who}${Math.round(p.x)})`}>{clothesDetail()}</g>
      <path d={torso} fill="url(#torsoShade)" />
      {collar()}
      {apronEl}
      <g transform={`rotate(${p.tilt ?? 0} 0 -230)`}>
        <rect x={-27} y={-262} width={54} height={62} fill={skinSh} />
        <path d="M -27 -232 Q 0 -212 27 -232 L 27 -205 L -27 -205 Z" fill={darken(L.skin, 0.78)} opacity={0.5} />
        <ellipse cx={-71} cy={-328} rx={12} ry={19} fill={skinSh} />
        <ellipse cx={71} cy={-328} rx={12} ry={19} fill={skinSh} />
        <path d={head} fill={L.skin} />
        <path d="M -70 -345 C -69 -298 -48 -256 0 -247 C -30 -262 -52 -300 -56 -345 Z" fill={skinSh} opacity={0.35} />
        <ellipse cx={-42} cy={-306} rx={13} ry={7} fill="#E0796E" opacity={0.22} />
        <ellipse cx={42} cy={-306} rx={13} ry={7} fill="#E0796E" opacity={0.22} />
        {wrinkles}
        {freckles}
        {eye(-1)}{eye(1)}
        <path d={bShape(-1)} stroke={L.brow} strokeWidth={p.who === 'frank' ? 8 : 5.5} fill="none" strokeLinecap="round" />
        <path d={bShape(1)} stroke={L.brow} strokeWidth={p.who === 'frank' ? 8 : 5.5} fill="none" strokeLinecap="round" />
        <path d="M -2 -330 C -6 -318 -12 -308 -9 -303 C -4 -299 6 -299 10 -304" stroke={darken(L.skin, 0.72)} strokeWidth={3.2} fill="none" strokeLinecap="round" />
        {facialHair()}
        {mouth}
        {tears}
        {glasses}
        {hairFront()}
        {earrings}
        {young}
      </g>
      {p.children}
    </g>
  );
};

export const SharedDefs: React.FC = () => (
  <defs>
    <linearGradient id="torsoShade" x1="0" x2="1" y1="0" y2="0">
      <stop offset="0" stopColor="#000" stopOpacity={0.18} />
      <stop offset="0.35" stopColor="#000" stopOpacity={0} />
      <stop offset="0.8" stopColor="#fff" stopOpacity={0.05} />
      <stop offset="1" stopColor="#000" stopOpacity={0.08} />
    </linearGradient>
    <radialGradient id="vignette" cx="0.5" cy="0.5" r="0.75">
      <stop offset="0.6" stopColor="#000" stopOpacity={0} />
      <stop offset="1" stopColor="#000" stopOpacity={0.35} />
    </radialGradient>
    <linearGradient id="lightShaft" x1="0" x2="1" y1="0" y2="1">
      <stop offset="0" stopColor="#FFF4D6" stopOpacity={0.55} />
      <stop offset="1" stopColor="#FFF4D6" stopOpacity={0} />
    </linearGradient>
  </defs>
);
