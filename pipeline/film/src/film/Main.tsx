import React from 'react';
import { AbsoluteFill, Sequence, useCurrentFrame } from 'remotion';
import { SHOTS1 } from './shots1';
import { SHOTS2 } from './shots2';
import { TOTAL } from './data';

const ALL = [...SHOTS1, ...SHOTS2].sort((a, b) => a.t - b.t);

const ShotWrap: React.FC<{ i: number; from: number; dur: number }> = ({ i, from, dur }) => {
  const f = useCurrentFrame();
  return <>{ALL[i].c(f, dur, from + f)}</>;
};

export const Main: React.FC = () => (
  <AbsoluteFill style={{ background: '#1a120c' }}>
    {ALL.map((s, i) => {
      const from = Math.round(s.t * 30);
      const to = i + 1 < ALL.length ? Math.round(ALL[i + 1].t * 30) : TOTAL;
      return (
        <Sequence key={i} from={from} durationInFrames={Math.max(1, to - from)} layout="none">
          <ShotWrap i={i} from={from} dur={to - from} />
        </Sequence>
      );
    })}
  </AbsoluteFill>
);
export const SHOT_STARTS = ALL.map((s) => Math.round(s.t * 30));
