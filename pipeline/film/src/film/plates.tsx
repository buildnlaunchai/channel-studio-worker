import React from 'react';
import { AbsoluteFill, Img, staticFile } from 'remotion';
import { Defs2 } from '../chars2';
import { BackWall2, Counter2, Can } from '../sets2';
import { Txt } from './lib';

const SH = 'url(#pp)', SHS = 'url(#pps)';

const PlateWrap: React.FC<{ children: React.ReactNode; bg?: string; paper?: boolean }> = ({ children, bg = 'transparent', paper = true }) => (
  <AbsoluteFill style={{ background: bg }}>
    <svg width={1920} height={1080} style={{ position: 'absolute', overflow: 'visible' }}>
      <Defs2 />
      {children}
    </svg>
    {paper ? <Img src={staticFile('paper.png')} style={{ position: 'absolute', inset: 0, width: 1920, height: 1080, mixBlendMode: 'soft-light', opacity: 0.22 }} /> : null}
  </AbsoluteFill>
);

const Lamp: React.FC<{ x: number; y?: number; c?: string; len?: number }> = ({ x, y = 0, c = '#2E4E4B', len = 110 }) => (
  <g>
    <line x1={x} y1={y - 400} x2={x} y2={y + len} stroke="#2A1A12" strokeWidth={4} />
    <ellipse cx={x} cy={y + 200} rx={170} ry={70} fill="#FFD98A" opacity={0.28} filter="url(#glow)" />
    <path d={`M ${x - 70} ${y + 170} L ${x - 26} ${y + 108} L ${x + 26} ${y + 108} L ${x + 70} ${y + 170} Z`} fill={c} filter={SH} />
    <ellipse cx={x} cy={y + 170} rx={70} ry={10} fill="#FFE7A8" />
    <circle cx={x} cy={y + 176} r={14} fill="#FFF4D0" />
  </g>
);

const Box: React.FC<{ x: number; y: number; w: number; h: number; c?: string; label?: string }> = ({ x, y, w, h, c = '#C79A63', label }) => (
  <g filter={SHS}>
    <rect x={x} y={y - h} width={w} height={h} rx={3} fill={c} />
    <rect x={x + w / 2 - 8} y={y - h} width={16} height={h} fill="#E6CFA4" opacity={0.6} />
    {label ? <text x={x + w / 2} y={y - h / 2 + 8} textAnchor="middle" fontFamily="Fraunces" fontWeight={900} fontSize={Math.min(22, w / 6)} fill="#5A3B22">{label}</text> : null}
  </g>
);

// ---------------- store ----------------
export const P_StoreWall: React.FC = () => (
  <PlateWrap bg="#4B7F78"><BackWall2 t={0} cam={0} /><Lamp x={520} /><Lamp x={1400} /></PlateWrap>
);
export const P_Counter: React.FC = () => <PlateWrap paper={false}><Counter2 t={0} cam={0} y={880} /></PlateWrap>;
export const P_CounterNoReg: React.FC = () => <PlateWrap paper={false}><Counter2 t={0} cam={0} y={880} register={false} /></PlateWrap>;
export const P_FgCans: React.FC = () => (
  <PlateWrap paper={false}>
    <g filter="url(#blur14)"><Can x={60} y={1120} c="#C8392F" s={3.2} /><Can x={250} y={1150} c="#F0BE45" s={2.6} /></g>
  </PlateWrap>
);

// ---------------- confessionals ----------------
export const P_ConfessRosa: React.FC = () => (
  <PlateWrap bg="#5D8C93">
    <rect width={1920} height={1080} fill="#5D8C93" />
    {Array.from({ length: 13 }).map((_, i) => <rect key={i} x={i * 160} y={0} width={80} height={1080} fill="#6A99A0" opacity={0.35} />)}
    <g filter="url(#blur6)">
      <g filter={SH}><rect x={240} y={220} width={260} height={200} rx={6} fill="#F1E2C3" /><rect x={262} y={242} width={216} height={156} fill="#E28F72" /><circle cx={330} cy={300} r={30} fill="#F6D27A" /><path d="M 262 398 L 340 330 L 400 380 L 440 350 L 478 398 Z" fill="#7FA36E" /></g>
      <g filter={SH}><path d="M 1560 760 L 1600 600 L 1700 600 L 1740 760 Z" fill="#C8392F" /><path d="M 1650 600 C 1600 520 1560 480 1590 430 C 1630 470 1650 520 1650 600 C 1660 510 1700 470 1740 440 C 1740 500 1700 560 1650 600 Z" fill="#6E9E5C" /></g>
      <g filter={SH}><rect x={1380} y={240} width={300} height={22} fill="#8C6239" />{[1400, 1450, 1490, 1540, 1600].map((x, i) => <rect key={x} x={x} y={150 + (i % 2) * 14} width={36} height={90 - (i % 2) * 14} fill={['#E9A6B0', '#F0BE45', '#3F78A8', '#86B07A', '#E17B5B'][i]} />)}</g>
    </g>
    <ellipse cx={960} cy={560} rx={620} ry={460} fill="#FFF4DC" opacity={0.28} filter="url(#glow)" />
    <rect y={900} width={1920} height={180} fill="#3E6B71" />
  </PlateWrap>
);
export const P_ConfessDale: React.FC = () => (
  <PlateWrap bg="#8A5A34">
    <rect width={1920} height={1080} fill="#7E5230" />
    {Array.from({ length: 22 }).map((_, i) => <rect key={i} x={i * 90} y={0} width={4} height={1080} fill="#6A4324" />)}
    <g filter="url(#blur6)">
      <g filter={SH}><rect x={260} y={200} width={240} height={300} rx={6} fill="#3A2418" /><rect x={280} y={220} width={200} height={260} fill="#E8D3A8" /><circle cx={380} cy={320} r={56} fill="#E9B998" /><path d="M 320 300 C 330 240 430 240 440 300 C 420 280 340 280 320 300 Z" fill="#B66A3C" /><rect x={300} y={390} width={160} height={90} fill="#5E8A6E" /></g>
      <g filter={SH}><rect x={1420} y={300} width={260} height={360} rx={8} fill="#5B3A21" /><rect x={1440} y={330} width={220} height={140} fill="#C59A66" /><text x={1550} y={410} textAnchor="middle" fontFamily="Fraunces" fontWeight={900} fontSize={30} fill="#5B3A21">EMPLOYEE</text><text x={1550} y={445} textAnchor="middle" fontFamily="Fraunces" fontWeight={900} fontSize={22} fill="#5B3A21">OF THE MONTH</text><rect x={1490} y={500} width={120} height={140} fill="#E8D3A8" /></g>
    </g>
    <ellipse cx={960} cy={540} rx={620} ry={460} fill="#FFD9A0" opacity={0.3} filter="url(#glow)" />
    <rect y={900} width={1920} height={180} fill="#5E3B20" />
  </PlateWrap>
);

// ---------------- paper backdrops ----------------
export const P_Cream: React.FC = () => (
  <PlateWrap bg="#EFE2C6">
    <rect width={1920} height={1080} fill="#EFE2C6" />
    <ellipse cx={960} cy={540} rx={900} ry={540} fill="#FFF6E2" opacity={0.6} filter="url(#glow)" />
  </PlateWrap>
);
export const P_Teal: React.FC = () => (
  <PlateWrap bg="#3F6F6A"><rect width={1920} height={1080} fill="#3F6F6A" /><ellipse cx={960} cy={540} rx={800} ry={480} fill="#5E9189" opacity={0.6} filter="url(#glow)" /></PlateWrap>
);
export const P_Amber: React.FC = () => (
  <PlateWrap bg="#A8662E"><rect width={1920} height={1080} fill="#9C5D2B" /><ellipse cx={960} cy={540} rx={800} ry={480} fill="#D9934F" opacity={0.6} filter="url(#glow)" /></PlateWrap>
);

// ---------------- street ----------------
const Storefront: React.FC<{ x: number; w: number; c: string; sign: string; awning: string; signC?: string }> = ({ x, w, c, sign, awning, signC = '#F4E7CB' }) => (
  <g>
    <g filter={SH}><rect x={x} y={180} width={w} height={640} fill={c} /></g>
    <rect x={x + 30} y={230} width={w - 60} height={70} rx={4} fill={signC} filter={SHS} />
    <text x={x + w / 2} y={278} textAnchor="middle" fontFamily="Fraunces" fontWeight={900} fontSize={34} fill="#3A2418">{sign}</text>
    <g filter={SHS}>{Array.from({ length: Math.floor(w / 60) }).map((_, i) => <path key={i} d={`M ${x + 10 + i * 60} 360 L ${x + 70 + i * 60} 360 L ${x + 64 + i * 60} 420 Q ${x + 40 + i * 60} 440 ${x + 16 + i * 60} 420 Z`} fill={i % 2 ? awning : '#F4E7CB'} />)}</g>
    <rect x={x + 40} y={460} width={w - 200} height={250} fill="#BFDDE2" opacity={0.85} filter={SHS} />
    <rect x={x + w - 130} y={500} width={90} height={320} fill="#5A3B22" filter={SHS} />
  </g>
);
export const P_Street: React.FC = () => (
  <PlateWrap bg="#CFE6EA">
    <rect width={1920} height={1080} fill="#BFE0E6" />
    <circle cx={1650} cy={150} r={70} fill="#FFE8A8" />
    {[[200, 120], [700, 90], [1200, 140]].map(([x, y], i) => <g key={i} filter={SHS} fill="#FFFFFF"><ellipse cx={x} cy={y} rx={90} ry={30} /><ellipse cx={x + 50} cy={y - 20} rx={60} ry={30} /></g>)}
    <Storefront x={40} w={560} c="#B85A44" sign="Hutch's Hardware" awning="#C8392F" />
    <Storefront x={660} w={520} c="#E7A9B4" sign="Marlene's Diner" awning="#5D9C8F" />
    <Storefront x={1240} w={640} c="#7D9C77" sign="Maple Hollow Barber" awning="#3F78A8" />
    <rect y={820} width={1920} height={70} fill="#D9CBB0" filter={SH} />
    <rect y={890} width={1920} height={190} fill="#6B6F73" />
    {Array.from({ length: 10 }).map((_, i) => <rect key={i} x={i * 210 + 40} y={975} width={110} height={12} fill="#E9D58A" />)}
  </PlateWrap>
);
export const P_StoreExterior: React.FC = () => (
  <PlateWrap bg="#BFE0E6">
    <rect width={1920} height={1080} fill="#BFE0E6" />
    <g filter={SH}><rect x={120} y={60} width={1680} height={860} fill="#B85A44" /></g>
    {Array.from({ length: 18 }).map((_, i) => <rect key={i} x={120} y={80 + i * 48} width={1680} height={3} fill="#9E4B38" />)}
    <rect x={560} y={90} width={800} height={110} rx={6} fill="#F4E7CB" filter={SHS} />
    <text x={960} y={168} textAnchor="middle" fontFamily="Fraunces" fontWeight={900} fontSize={70} fill="#B0322A">Hutch's Hardware</text>
    <g filter={SH}><rect x={300} y={300} width={900} height={560} fill="#7A5434" /><rect x={322} y={322} width={856} height={516} fill="#CFE6EE" /></g>
    <rect x={322} y={322} width={856} height={516} fill="#FFF6DE" opacity={0.35} />
    <g opacity={0.35}>{[400, 520, 640, 760].map((y) => <rect key={y} x={340} y={y} width={820} height={10} fill="#8C6239" />)}</g>
    <g filter={SH}><rect x={1320} y={380} width={280} height={540} fill="#5A3B22" /><circle cx={1560} cy={660} r={12} fill="#E2B44C" /></g>
    <rect y={920} width={1920} height={160} fill="#D9CBB0" />
  </PlateWrap>
);
export const P_BuildMart: React.FC = () => (
  <PlateWrap bg="#BFD8E6">
    <rect width={1920} height={1080} fill="#C7DDE8" />
    <g filter={SH}><rect x={360} y={300} width={1500} height={520} fill="#E3E6EA" /></g>
    <rect x={360} y={300} width={1500} height={90} fill="#F08A24" />
    <text x={1110} y={370} textAnchor="middle" fontFamily="Inter" fontWeight={900} fontSize={80} fill="#FFFFFF" letterSpacing={6}>BUILDMART</text>
    {Array.from({ length: 8 }).map((_, i) => <rect key={i} x={460 + i * 170} y={560} width={120} height={260} fill="#9EB4C2" />)}
    <rect y={820} width={1920} height={260} fill="#55585C" />
    {Array.from({ length: 14 }).map((_, i) => <rect key={i} x={i * 140} y={900} width={8} height={120} fill="#E9E9E9" />)}
    <g filter={SH}><rect x={130} y={340} width={20} height={520} fill="#6B6F73" /><rect x={30} y={280} width={260} height={190} rx={10} fill="#2F6E3E" /><rect x={42} y={292} width={236} height={166} rx={6} fill="none" stroke="#fff" strokeWidth={4} />
      <text x={160} y={360} textAnchor="middle" fontFamily="Inter" fontWeight={900} fontSize={44} fill="#fff">ROUTE</text><text x={160} y={436} textAnchor="middle" fontFamily="Inter" fontWeight={900} fontSize={80} fill="#fff">9</text></g>
  </PlateWrap>
);

// ---------------- interiors ----------------
export const P_Stockroom: React.FC = () => (
  <PlateWrap bg="#4A3A2E">
    <rect width={1920} height={1080} fill="#5C4A3A" />
    <ellipse cx={960} cy={300} rx={700} ry={500} fill="#FFDFA0" opacity={0.25} filter="url(#glow)" />
    {[0, 1].map((side) => (
      <g key={side} transform={side ? 'translate(1920 0) scale(-1 1)' : undefined}>
        {[300, 520, 740].map((y) => <rect key={y} x={0} y={y} width={620} height={18} fill="#8C6239" filter={SHS} />)}
        {[300, 520, 740].map((y, r) => [0, 1, 2, 3].map((i) => <Box key={`${y}${i}`} x={30 + i * 145} y={y} w={120} h={110 + ((i + r) % 3) * 30} c={['#C79A63', '#B98A55', '#D2A872'][(i + r) % 3]} label={['PIPE', 'BOLTS', 'TAPE', 'GLUE', 'HOSE', 'FLAPPERS'][(i + r * 2 + side) % 6]} />))}
      </g>
    ))}
    <line x1={960} y1={0} x2={960} y2={180} stroke="#2A1A12" strokeWidth={3} />
    <circle cx={960} cy={200} r={22} fill="#FFF2C6" />
    <rect y={940} width={1920} height={140} fill="#3E3128" />
  </PlateWrap>
);
export const P_OfficeDoor: React.FC = () => (
  <PlateWrap bg="#4B7F78">
    <rect width={1920} height={1080} fill="#4B7F78" />
    {Array.from({ length: 30 }).map((_, i) => <rect key={i} x={i * 80} y={0} width={3} height={1080} fill="#3E6C66" opacity={0.45} />)}
    <g filter={SH}><rect x={660} y={150} width={600} height={930} fill="#6E4C2C" /></g>
    <rect x={1290} y={300} width={300} height={40} fill="#8C6239" filter={SHS} />
    {[1310, 1370, 1430, 1500].map((x, i) => <Can key={x} x={x} y={300} c={['#C8392F', '#F0BE45', '#3F78A8', '#86B07A'][i]} s={0.8} />)}
    <rect y={1000} width={1920} height={80} fill="#5E3E25" />
  </PlateWrap>
);
export const P_Office: React.FC = () => (
  <PlateWrap bg="#7E5230">
    <rect width={1920} height={1080} fill="#A97B4F" />
    {Array.from({ length: 22 }).map((_, i) => <rect key={i} x={i * 90} y={0} width={4} height={1080} fill="#94683F" />)}
    <g filter={SH}><rect x={1300} y={160} width={460} height={340} fill="#3A2418" /><rect x={1320} y={180} width={420} height={300} fill="#CFE6EE" /></g>
    {Array.from({ length: 12 }).map((_, i) => <rect key={i} x={1320} y={186 + i * 25} width={420} height={12} fill="#E8E1D2" />)}
    <g filter={SH}><rect x={120} y={360} width={260} height={560} fill="#7D8A93" /></g>
    {[0, 1, 2].map((i) => <g key={i}><rect x={140} y={390 + i * 175} width={220} height={150} fill="#8E9BA4" /><rect x={220} y={450 + i * 175} width={60} height={14} rx={6} fill="#C9CED3" /></g>)}
    <g filter={SH}><rect x={480} y={250} width={240} height={180} fill="#F4E7CB" /></g>
    <text x={600} y={330} textAnchor="middle" fontFamily="Caveat" fontWeight={700} fontSize={40} fill="#3A2418">ORDERS</text>
    <text x={600} y={380} textAnchor="middle" fontFamily="Caveat" fontWeight={700} fontSize={30} fill="#C8392F">(ask Rosa)</text>
    <rect y={900} width={1920} height={180} fill="#6E4A2E" />
  </PlateWrap>
);
export const P_Trailer: React.FC = () => (
  <PlateWrap bg="#C9C3B2">
    <rect width={1920} height={1080} fill="#D6CFBC" />
    {Array.from({ length: 24 }).map((_, i) => <rect key={i} x={i * 84} y={0} width={6} height={1080} fill="#BFB7A2" />)}
    <g filter={SH}><rect x={200} y={180} width={620} height={420} fill="#2E5E8E" /></g>
    <g stroke="#CFE2F2" strokeWidth={3} fill="none" opacity={0.8}><rect x={240} y={220} width={540} height={340} /><path d="M 240 380 L 780 380 M 480 220 L 480 560 M 600 300 L 700 300 L 700 480" /></g>
    <g filter={SH}><rect x={1250} y={220} width={480} height={300} fill="#E9E4D8" /></g>
    <text x={1490} y={300} textAnchor="middle" fontFamily="Inter" fontWeight={900} fontSize={44} fill="#C8392F">CALDER</text>
    <text x={1490} y={350} textAnchor="middle" fontFamily="Inter" fontWeight={800} fontSize={30} fill="#3A3A3A">CONSTRUCTION</text>
    <text x={1490} y={440} textAnchor="middle" fontFamily="Caveat" fontWeight={700} fontSize={36} fill="#3A3A3A">0 days since last accident</text>
    <rect y={880} width={1920} height={200} fill="#8C7A60" />
  </PlateWrap>
);
export const P_Diner: React.FC = () => (
  <PlateWrap bg="#F0C9CF">
    <rect width={1920} height={1080} fill="#F2CFD4" />
    {Array.from({ length: 16 }).map((_, i) => Array.from({ length: 4 }).map((__, j) => <rect key={`${i}${j}`} x={i * 120} y={680 + j * 100} width={60} height={50} fill={(i + j) % 2 ? '#2B2B2B' : '#F4F1EA'} opacity={0.12} />))}
    <g filter={SH}><rect x={140} y={200} width={520} height={300} rx={20} fill="#5D9C8F" /></g>
    <text x={400} y={330} textAnchor="middle" fontFamily="Fraunces" fontStyle="italic" fontWeight={900} fontSize={66} fill="#F4E7CB">Marlene's</text>
    <text x={400} y={420} textAnchor="middle" fontFamily="Caveat" fontWeight={700} fontSize={44} fill="#F4E7CB">pie · coffee · gossip</text>
    <g filter={SH}><rect x={1200} y={260} width={560} height={360} rx={14} fill="#E9F2F2" opacity={0.95} /></g>
    {[340, 470].map((y) => <rect key={y} x={1220} y={y} width={520} height={10} fill="#C9D6D6" />)}
    {[1280, 1420, 1580].map((x) => <g key={x} filter={SHS}><path d={`M ${x - 50} 330 L ${x + 50} 330 L ${x} 270 Z`} fill="#E6A35A" /><path d={`M ${x - 50} 330 L ${x + 50} 330`} stroke="#C97A3A" strokeWidth={8} /></g>)}
    {[1280, 1420, 1580].map((x) => <g key={x + 1} filter={SHS}><path d={`M ${x - 50} 460 L ${x + 50} 460 L ${x} 400 Z`} fill="#C8392F" /></g>)}
    <rect y={860} width={1920} height={220} fill="#D9D1C4" />
    <rect y={840} width={1920} height={30} fill="#5D9C8F" filter={SH} />
  </PlateWrap>
);
export const P_Car: React.FC<{ truck?: boolean }> = ({ truck }) => (
  <PlateWrap bg="#26323A" paper>
    <rect width={1920} height={1080} fill={truck ? '#8EA9B8' : '#56707E'} />
    {!truck ? <rect width={1920} height={1080} fill="#2A3E4A" opacity={0.4} /> : null}
    <g opacity={0.6}>
      <rect x={200} y={420} width={300} height={200} fill={truck ? '#B85A44' : '#4A5A64'} />
      <rect x={1300} y={380} width={420} height={240} fill={truck ? '#7D9C77' : '#3E4E58'} />
      {truck ? <text x={1510} y={460} textAnchor="middle" fontFamily="Fraunces" fontWeight={900} fontSize={40} fill="#F4E7CB">HUTCH'S</text> : null}
    </g>
    <path d="M 0 0 L 1920 0 L 1920 120 C 1500 60 420 60 0 120 Z" fill={truck ? '#3A3F45' : '#2A2E33'} filter={SH} />
    <path d="M 0 0 L 160 0 L 300 760 L 0 900 Z" fill={truck ? '#3A3F45' : '#2A2E33'} filter={SH} />
    <path d="M 1920 0 L 1760 0 L 1620 760 L 1920 900 Z" fill={truck ? '#3A3F45' : '#2A2E33'} filter={SH} />
    <g filter={SH}><path d="M 0 760 C 500 690 1420 690 1920 760 L 1920 1080 L 0 1080 Z" fill={truck ? '#4A3A2E' : '#3A3F46'} /></g>
    <g filter={SHS}><circle cx={560} cy={860} r={150} fill="none" stroke="#1E2125" strokeWidth={30} /><rect x={540} y={720} width={40} height={140} fill="#1E2125" /></g>
    <g filter={SHS}><rect x={1100} y={800} width={260} height={110} rx={10} fill="#22262B" /><rect x={1120} y={818} width={150} height={44} rx={4} fill="#2F4A3A" /><circle cx={1310} cy={840} r={22} fill="#1A1C1F" /><circle cx={1310} cy={840} r={5} fill="#555" /></g>
    {!truck ? <text x={1195} y={850} textAnchor="middle" fontFamily="Inter" fontWeight={700} fontSize={24} fill="#7CE39A">COUNTRY</text> : <text x={1195} y={850} textAnchor="middle" fontFamily="Inter" fontWeight={700} fontSize={24} fill="#7CE39A">AM 1340</text>}
  </PlateWrap>
);
export const P_Truck: React.FC = () => <P_Car truck />;
export const P_Bedroom: React.FC = () => (
  <PlateWrap bg="#1E2A40">
    <rect width={1920} height={1080} fill="#1F2B45" />
    <g filter={SH}><rect x={1300} y={160} width={380} height={420} fill="#141C30" /><rect x={1320} y={180} width={340} height={380} fill="#2C3E66" /></g>
    <circle cx={1490} cy={300} r={56} fill="#F4EBC8" /><circle cx={1515} cy={285} r={52} fill="#2C3E66" />
    {[[1360, 220], [1600, 420], [1420, 480], [1640, 230]].map(([x, y], i) => <circle key={i} cx={x} cy={y} r={3} fill="#F4EBC8" />)}
    <polygon points="1320,180 1660,180 1500,1080 900,1080" fill="#9FB4E8" opacity={0.08} />
    <g filter={SH}><rect x={0} y={700} width={1920} height={380} fill="#3A4C78" /></g>
    <g filter={SH}><rect x={120} y={380} width={300} height={200} rx={20} fill="#ECE6F2" /></g>
    <g filter={SH}><rect x={1700} y={600} width={160} height={120} rx={8} fill="#2A2F3A" /><rect x={1712} y={620} width={136} height={60} rx={4} fill="#120E10" /></g>
    <text x={1780} y={665} textAnchor="middle" fontFamily="Inter" fontWeight={800} fontSize={40} fill="#FF5A4A">3:00</text>
  </PlateWrap>
);
export const P_CalderOffice: React.FC = () => (
  <PlateWrap bg="#DCE3E6">
    <rect width={1920} height={1080} fill="#DCE4E6" />
    <g filter={SH}><rect x={1250} y={140} width={520} height={360} fill="#9FC2D8" /></g>
    <rect x={1250} y={140} width={520} height={360} fill="#FFFFFF" opacity={0.25} />
    <path d="M 1250 420 L 1350 330 L 1430 380 L 1560 260 L 1770 400 L 1770 500 L 1250 500 Z" fill="#7FA0B5" />
    <g filter={SH}><rect x={120} y={120} width={440} height={940} fill="#F7F7F4" /><rect x={130} y={130} width={420} height={930} fill="#EAE6DE" /></g>
    <circle cx={500} cy={600} r={14} fill="#C9A44A" />
    <g filter={SH}><rect x={700} y={280} width={420} height={240} fill="#F4E7CB" /></g>
    <text x={910} y={360} textAnchor="middle" fontFamily="Inter" fontWeight={900} fontSize={40} fill="#C8392F">CALDER</text>
    <text x={910} y={420} textAnchor="middle" fontFamily="Caveat" fontWeight={700} fontSize={34} fill="#3A3A3A">42 people · 0 flappers</text>
    <rect y={900} width={1920} height={180} fill="#AEB8BC" />
  </PlateWrap>
);
export const P_TownMap: React.FC = () => (
  <PlateWrap bg="#E8DCC0">
    <rect width={1920} height={1080} fill="#E9DDC2" />
    <g stroke="#CDBB95" strokeWidth={34} fill="none" strokeLinecap="round"><path d="M 0 540 L 1920 540" /><path d="M 960 0 L 960 1080" /><path d="M 300 0 C 400 300 300 700 500 1080" /><path d="M 1500 0 C 1400 400 1700 700 1600 1080" /></g>
    <g fill="#8FB07F" opacity={0.6}>{[[180, 200, 90], [1750, 860, 120], [700, 900, 70], [1300, 160, 80]].map(([x, y, r], i) => <circle key={i} cx={x} cy={y} r={r} />)}</g>
    <path d="M 0 980 C 400 940 800 1020 1200 960 C 1500 920 1800 980 1920 960 L 1920 1080 L 0 1080 Z" fill="#9CC5D4" />
    <text x={1700} y={80} textAnchor="middle" fontFamily="Fraunces" fontStyle="italic" fontWeight={900} fontSize={44} fill="#8C5A3A">Maple Hollow</text>
  </PlateWrap>
);
export const P_EndCard: React.FC = () => (
  <PlateWrap bg="#2E3550">
    <defs><linearGradient id="dusk" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stopColor="#2F3D66" /><stop offset="0.55" stopColor="#C77A6B" /><stop offset="1" stopColor="#F0B77A" /></linearGradient></defs>
    <rect width={1920} height={1080} fill="url(#dusk)" />
    <circle cx={1500} cy={700} r={120} fill="#FFD9A0" opacity={0.8} filter="url(#glow)" />
    <path d="M 0 760 C 300 680 600 740 900 700 C 1200 660 1500 720 1920 680 L 1920 1080 L 0 1080 Z" fill="#3E4A5E" filter={SH} />
    <path d="M 0 860 C 400 800 900 880 1300 830 C 1600 800 1800 840 1920 820 L 1920 1080 L 0 1080 Z" fill="#2B3445" filter={SH} />
    {[[200, 740], [380, 720], [1300, 700], [1450, 690], [1700, 680]].map(([x, y], i) => <g key={i} filter={SHS}><rect x={x} y={y - 60} width={70} height={60} fill="#3A3346" /><path d={`M ${x - 8} ${y - 60} L ${x + 35} ${y - 100} L ${x + 78} ${y - 60} Z`} fill="#2B2536" /><rect x={x + 24} y={y - 44} width={20} height={20} fill="#FFD27A" /></g>)}
    <g filter={SH}><rect x={620} y={560} width={24} height={320} fill="#5A3B22" /><rect x={1276} y={560} width={24} height={320} fill="#5A3B22" /><rect x={560} y={330} width={800} height={300} rx={14} fill="#F4E7CB" /></g>
    <rect x={584} y={354} width={752} height={252} rx={8} fill="none" stroke="#B0322A" strokeWidth={5} />
    <text x={960} y={430} textAnchor="middle" fontFamily="Fraunces" fontStyle="italic" fontWeight={700} fontSize={40} fill="#8C5A3A">Welcome to</text>
    <text x={960} y={520} textAnchor="middle" fontFamily="Fraunces" fontWeight={900} fontSize={92} fill="#B0322A">Maple Hollow</text>
    <text x={960} y={580} textAnchor="middle" fontFamily="Caveat" fontWeight={700} fontSize={40} fill="#3A2418">pop. 6,000 · est. 1888</text>
  </PlateWrap>
);

export const PLATES: Record<string, React.FC> = {
  store_wall: P_StoreWall, counter: P_Counter, counter_noreg: P_CounterNoReg, fg_cans: P_FgCans,
  confess_rosa: P_ConfessRosa, confess_dale: P_ConfessDale, cream: P_Cream, teal: P_Teal, amber: P_Amber,
  street: P_Street, store_ext: P_StoreExterior, buildmart: P_BuildMart, stockroom: P_Stockroom,
  office_door: P_OfficeDoor, office: P_Office, trailer: P_Trailer, diner: P_Diner, car: P_Car, truck: P_Truck,
  bedroom: P_Bedroom, calder_office: P_CalderOffice, town_map: P_TownMap, endcard: P_EndCard,
};
