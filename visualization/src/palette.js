// Colours of the model. Emphasis is never shown by colour alone: height, outline and label text change too.
export const MATERIALS = ['default', 'brick', 'glass', 'steel', 'landmark'];
export const materialOf = (value) => MATERIALS.includes(value) ? value : 'default';

// Each accent has a roof, sunlit wall and shaded wall, in that order.
export const THEMES = {
  day: {
    panel: '#FFFEFA', ink: '#172731', muted: '#405461', line: '#C9C9BE',
    land: '#EFECE4', water: '#93B2BC', park: '#C4D7BE', road: '#F8F6F0', pier: '#DBD3C3',
    roof: '#FFF9EC', lit: '#EBDECA', shade: '#9DAEBA', edge: '#293D4B', edgeAlpha: 0.39,
    materials: {
      brick: ['#DFAD8D', '#CA7350', '#874B41'],
      glass: ['#E1FAFF', '#A9DCEA', '#548DA8'],
      steel: ['#667C88', '#455D69', '#263844'],
      landmark: ['#FFF3D9', '#EFD3A6', '#AC967B'],
    },
    shadow: '#304967', shadowAlpha: 0.24, haze: '#DDE5E8', sky: '#C0D6E1', slab: '#FFFFFF',
    focus: '#E86A17', interested: '#0B847C', candidate: '#8D9EAB', route: '#005B78',
  },
  dusk: {
    panel: '#192532', ink: '#F5F1E9', muted: '#B3C7D8', line: '#405162',
    land: '#141D26', water: '#09131D', park: '#1D3839', road: '#304151', pier: '#433D39',
    roof: '#435366', lit: '#324459', shade: '#192636', edge: '#83A4B9', edgeAlpha: 0.23,
    materials: {
      brick: ['#A66B55', '#A15338', '#572F32'],
      glass: ['#9FE7F4', '#54A9CA', '#245678'],
      steel: ['#455569', '#283A4E', '#101B2B'],
      landmark: ['#D2B68D', '#AE8256', '#655043'],
    },
    shadow: '#01040B', shadowAlpha: 0.55, haze: '#273A52', sky: '#0E1827', slab: '#FFF3D0',
    focus: '#FF9C50', interested: '#48D7C1', candidate: '#879AB3', route: '#79E9FF',
  },
};
export const rgb = (hex) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255);
export const mix = (a, b, f) => a.map((v, i) => v + (b[i] - v) * f);
/** Hands the theme to the style sheet. */
export function dress(root, theme) {
  root.dataset.theme = theme;
  for (const [key, colors] of Object.entries(THEMES[theme].materials)) {
    root.style.setProperty('--cv-' + key, colors[theme === 'day' ? 2 : 1]);
  }
  for (const k of ['land', 'ink', 'panel', 'muted', 'line', 'water', 'park', 'pier', 'road', 'shade', 'edge', 'focus', 'interested', 'candidate', 'route']) root.style.setProperty('--cv-' + k, THEMES[theme][k]);
}
