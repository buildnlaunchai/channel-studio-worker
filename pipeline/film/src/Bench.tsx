import React from 'react';
import { AbsoluteFill, useCurrentFrame } from 'remotion';
import { Person2, Defs2 } from './chars2';
export const Bench: React.FC = () => {
  const f = useCurrentFrame();
  const talk = Math.abs(Math.sin(f / 3.1));
  return (
    <AbsoluteFill style={{ background: '#3C6461' }}>
      <svg width={1920} height={1080}>
        <Defs2 />
        <Person2 who="kowalski" x={470} y={1000} s={1.12} blink={(f%40)<3?1:0} />
        <Person2 who="rosa" x={980} y={1004} s={1.2} talk={talk} />
        <Person2 who="dale" x={1490} y={1006} s={1.24} flip talk={talk} />
      </svg>
    </AbsoluteFill>
  );
};
