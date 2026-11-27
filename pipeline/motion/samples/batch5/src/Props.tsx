// The props of the batch 5 proof, drawn in code (a video's props come from its own prop library). Each fills its box.
import React from 'react';

const S: React.CSSProperties = { width: '100%', height: '100%', display: 'block', overflow: 'visible' };
export const Phone: React.FC = () => (
  <svg viewBox="0 0 30 58" preserveAspectRatio="none" style={S}>
    <rect x="1.5" y="1.5" width="27" height="55" rx="5" fill="#2a2f36" stroke="#16120d" strokeWidth="2.5" />
    <rect x="4.5" y="7" width="21" height="40" rx="2" fill="#5FD3C0" opacity="0.85" />
  </svg>
);
/** A landline handset: the earpiece on top, the mouthpiece at the bottom. */
export const Handset: React.FC = () => (
  <svg viewBox="0 0 34 110" preserveAspectRatio="none" style={S}>
    <path d="M7 4 h20 a6 6 0 0 1 6 6 v14 a6 6 0 0 1 -6 6 h-6 v50 h6 a6 6 0 0 1 6 6 v14 a6 6 0 0 1 -6 6 h-20 a6 6 0 0 1 -6 -6 v-90 a6 6 0 0 1 6 -6 z"
      fill="#1f1b17" stroke="#16120d" strokeWidth="2.5" />
    <circle cx="17" cy="16" r="5" fill="#3b342d" /><circle cx="17" cy="94" r="5" fill="#3b342d" />
  </svg>
);
export const Lantern: React.FC = () => (
  <svg viewBox="0 0 40 64" style={S}>
    <path d="M12 10 Q20 0 28 10" fill="none" stroke="#16120d" strokeWidth="3" />
    <rect x="8" y="10" width="24" height="8" rx="2" fill="#3c3a36" stroke="#16120d" strokeWidth="2.5" />
    <rect x="9" y="18" width="22" height="34" rx="3" fill="#FFD27A" stroke="#16120d" strokeWidth="2.5" />
    <rect x="8" y="52" width="24" height="8" rx="2" fill="#3c3a36" stroke="#16120d" strokeWidth="2.5" />
  </svg>
);
