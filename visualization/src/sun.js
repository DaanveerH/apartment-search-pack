// One fixed sun for the whole model: a late-morning light from the south-south-east.
const az = (152 * Math.PI) / 180, alt = (41 * Math.PI) / 180;
export const SUN = [Math.sin(az) * Math.cos(alt), Math.cos(az) * Math.cos(alt), Math.sin(alt)];
export const SHADOW = [-SUN[0] / SUN[2], -SUN[1] / SUN[2]]; // ground offset per metre of height
export const Q = 0.05; // metres per integer step in packed vertices
