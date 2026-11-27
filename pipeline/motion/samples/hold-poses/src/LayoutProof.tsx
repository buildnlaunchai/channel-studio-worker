// Hub batch 3, phase 4 proof: a facade with its name sign above the door, text that fits its box, a door that opens
// on frame 30, the ending's black (<EndHold>). Rendered as stills by render.sh.
import React from 'react';
import { AbsoluteFill } from 'remotion';
import { Door, EndHold, FacadeSign, FitBox } from '@motion';

const facade = { x: 460, y: 140, w: 1000, h: 800 }, entrance = { x: 860, y: 600, w: 200, h: 340 };
export const LayoutProof: React.FC = () => (
  <AbsoluteFill style={{ background: '#153031' }}>
    <div style={{ position: 'absolute', left: facade.x, top: facade.y, width: facade.w, height: facade.h, background: '#D7BB88', border: '4px solid #16120D' }} />
    <FacadeSign facade={facade} entrance={entrance} text="Department of Impossible Things" />
    <Door at={30} w={entrance.w} h={entrance.h} style={{ left: entrance.x, top: entrance.y }} inside={<div style={{ width: '100%', height: '100%', background: '#0D1E1F' }} />}>
      <div style={{ width: '100%', height: '100%', background: '#5A523C', border: '4px solid #16120D', boxSizing: 'border-box' }} />
    </Door>
    <div style={{ position: 'absolute', left: 80, top: 80, background: '#E6D3A8', border: '3px solid #16120D' }}>
      <FitBox text="CASE 7: THE LOST HOUR — a pocket watch that stopped at 10:42" w={300} h={150} font="mono" upper max={40} min={12} />
    </div>
    <div style={{ position: 'absolute', left: 0, right: 0, top: 940, bottom: 0, background: '#3e3929' }} />
    <EndHold />
  </AbsoluteFill>
);
