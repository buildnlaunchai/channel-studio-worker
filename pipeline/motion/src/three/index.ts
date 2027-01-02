// Look: 3D (Snowy Studio): import { Space3D, Loft, Figure3D, … } from '@motion/three'. Needs three in the project:
// python3 tools/toolchain.py add <project> three. Kept out of '@motion' so 2D projects never load it.
// This is an ENGINE (camera, light, air, water, joints, ways to make a solid), never a look: it holds no ready place, person,
// vehicle, building or mood. Those are designed for each video, so no two videos look alike (tools/space_3d.py checks).
export * from './math3';
export * from './world';
export * from './lens';
export * from './puffs';
export * from './land';
export * from './shapes';
export * from './figure';
