// Colours of the model. Emphasis is never shown by colour alone: height, outline and label text change too.
export const THEMES = {
  day: {
    panel: '#FBFCFA', ink: '#18211F', muted: '#4F5B58', line: '#C3CBC6',
    land: '#E8EBE6', water: '#BFD0D3', park: '#DDE5DA', road: '#F4F5F2', pier: '#E0E3DC',
    roof: '#F8F8F4', lit: '#EEEDE6', shade: '#C5CCCA', edge: '#8E9A98', edgeAlpha: 0.46,
    shadow: '#3C5255', shadowAlpha: 0.17, haze: '#E3EAEA', sky: '#C9D9DE', slab: '#FFFFFF',
    focus: '#F2A900', interested: '#0E7C7B', candidate: '#98A6A7', route: '#00607A',
  },
  dusk: {
    panel: '#1C252C', ink: '#EDF1EE', muted: '#A9B5B8', line: '#3A4851',
    land: '#1A232A', water: '#0E161C', park: '#1B2A2B', road: '#27323A', pier: '#202B32',
    roof: '#2F3B44', lit: '#2A353E', shade: '#1B242B', edge: '#71858F', edgeAlpha: 0.3,
    shadow: '#04080B', shadowAlpha: 0.42, haze: '#2B3A46', sky: '#101922', slab: '#FFF3D0',
    focus: '#F2A900', interested: '#35B5AE', candidate: '#6B7D86', route: '#6FC8E0',
  },
};
export const rgb = (hex) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255);
export const mix = (a, b, f) => a.map((v, i) => v + (b[i] - v) * f);
/** Hands the theme to the style sheet. */
export function dress(root, theme) {
  root.dataset.theme = theme;
  for (const k of ['land', 'ink', 'panel', 'muted', 'line', 'water', 'park', 'pier', 'road', 'shade', 'edge', 'focus', 'interested', 'candidate', 'route']) root.style.setProperty('--cv-' + k, THEMES[theme][k]);
}
