import React from 'react';
import { AbsoluteFill } from 'remotion';
/** A caption chip for the side-by-side proof videos (rendered as a still, overlaid by ffmpeg). */
export const Label: React.FC<{ text: string }> = ({ text }) => (
  <AbsoluteFill style={{ background: 'transparent' }}>
    <div style={{ position: 'absolute', left: 32, top: 32, padding: '10px 22px', borderRadius: 10, background: 'rgba(0,0,0,0.62)',
      color: '#fff', font: '700 40px -apple-system, Helvetica, Arial, sans-serif', letterSpacing: 0.5 }}>{text}</div>
  </AbsoluteFill>
);
