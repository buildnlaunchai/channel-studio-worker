// The props of the hold proof, drawn in code (a video's props come from its own prop library: one design per
// named prop, reused in every shot). Each fills its box (HeldProp.size, 0-1 of the figure's height).
import React from 'react';

const S: React.CSSProperties = { width: '100%', height: '100%', display: 'block', overflow: 'visible' };
export const Box: React.FC = () => (
  <svg viewBox="0 0 100 70" preserveAspectRatio="none" style={S}>
    <rect x="1.5" y="8" width="97" height="60" rx="2" fill="#c08a4c" stroke="#16120d" strokeWidth="3" />
    <path d="M1.5 8 L12 1.5 L88 1.5 L98.5 8 Z" fill="#d7a466" stroke="#16120d" strokeWidth="3" strokeLinejoin="round" />
    <rect x="42" y="8" width="16" height="60" fill="#e6c48f" opacity="0.8" />
    <rect x="12" y="22" width="26" height="14" fill="#f3e6c8" stroke="#16120d" strokeWidth="1.5" />
  </svg>
);
export const PocketWatch: React.FC = () => (
  <svg viewBox="0 0 40 52" style={S}>
    <rect x="17" y="1" width="6" height="8" rx="2" fill="#986721" stroke="#16120d" strokeWidth="2" />
    <circle cx="20" cy="31" r="18" fill="#E0B35C" stroke="#16120d" strokeWidth="2.5" />
    <circle cx="20" cy="31" r="13.5" fill="#f6ecd2" stroke="#986721" strokeWidth="1.5" />
    <path d="M20 31 L20 21 M20 31 L27 34" stroke="#16120d" strokeWidth="2" strokeLinecap="round" />
    <circle cx="20" cy="31" r="1.6" fill="#B5402F" />
  </svg>
);
export const Envelope: React.FC = () => (
  <svg viewBox="0 0 80 52" preserveAspectRatio="none" style={S}>
    <rect x="1.5" y="1.5" width="77" height="49" rx="2" fill="#C89047" stroke="#16120d" strokeWidth="3" />
    <path d="M1.5 1.5 L40 30 L78.5 1.5" fill="none" stroke="#16120d" strokeWidth="2.5" strokeLinejoin="round" />
  </svg>
);
export const Phone: React.FC = () => (
  <svg viewBox="0 0 30 58" style={S}>
    <rect x="1.5" y="1.5" width="27" height="55" rx="5" fill="#2a2f36" stroke="#16120d" strokeWidth="2.5" />
    <rect x="4.5" y="7" width="21" height="40" rx="2" fill="#5FD3C0" opacity="0.85" />
  </svg>
);
export const Table: React.FC<{ w: number; h: number }> = ({ w, h }) => (
  <svg width={w} height={h} viewBox={`0 0 ${w} ${h}`} style={{ display: 'block' }}>
    <rect x="0" y="0" width={w} height={18} rx="3" fill="#7a5233" stroke="#16120d" strokeWidth="3" />
    <rect x="18" y="18" width="16" height={h - 18} fill="#5c3d26" stroke="#16120d" strokeWidth="3" />
    <rect x={w - 34} y="18" width="16" height={h - 18} fill="#5c3d26" stroke="#16120d" strokeWidth="3" />
  </svg>
);
