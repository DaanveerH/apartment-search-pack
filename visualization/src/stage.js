// Runs the renderer on its own canvas, with no map library: the camera, the frame loop and the gestures.
import { angleDiff } from './geo.js';
import { THEMES, rgb } from './palette.js';
import { matrixOf, groundAt, focal } from './camera.js';

const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
export const calm = () => matchMedia('(prefers-reduced-motion: reduce)').matches;
const ease = (t) => (t < 0.5 ? 4 * t ** 3 : 1 - (-2 * t + 2) ** 3 / 2);
const MAX_PITCH = 78;

export class Stage {
  /** Throws when the browser has no WebGL 2, so the caller can show the plan instead. */
  constructor(root, city, { cam, onTouch, tick }) {
    this.city = city; this.cam = { ...cam }; this.onTouch = onTouch; this.tick = tick; this.dead = false; this.queued = 0; this.flight = 0;
    this.canvas = document.createElement('canvas'); this.canvas.className = 'cv-canvas';
    const gl = this.canvas.getContext('webgl2', { antialias: true, alpha: false, powerPreference: 'high-performance' });
    if (!gl) throw new Error('This browser cannot draw the 3D map.');
    root.append(this.canvas); this.gl = gl; city.start(this, gl);
    this.off = new AbortController();
    this.watch = new ResizeObserver(() => { this.size = null; this.onresize?.(); this.triggerRepaint(); }); this.watch.observe(this.canvas);
    this.on('webglcontextlost', (e) => { e.preventDefault(); this.lost = true; city.forget(); });
    this.on('webglcontextrestored', () => { this.lost = false; city.start(this, gl); this.triggerRepaint(); });
    this.gestures();
  }
  on(type, fn, o = {}) { this.canvas.addEventListener(type, fn, { ...o, signal: this.off.signal }); }
  getCanvas() { return this.canvas; }
  getZoom() { return this.city.frame.zoomFor(this.cam.ppm); }
  box() { return (this.size ||= [this.canvas.clientWidth || 800, this.canvas.clientHeight || 600]); }
  triggerRepaint() { if (!this.queued && !this.dead) this.queued = requestAnimationFrame((now) => { this.queued = 0; this.draw(now); }); }
  draw(now) {
    if (this.dead || this.lost) return;
    const { gl, city, cam, canvas } = this, [W, H] = this.box(), dpr = Math.min(2, devicePixelRatio || 1), t = THEMES[city.theme];
    const w = Math.round(W * dpr), h = Math.round(H * dpr); if (canvas.width !== w || canvas.height !== h) { canvas.width = w; canvas.height = h; }
    const more = this.tick?.(now), D = focal(H) / cam.ppm;
    city.fog = [D * 1.15, D * 1.15 + 6500, 0.8]; city.edgeFade = [Math.max(700, D * 0.75), Math.max(2400, D * 1.75)];
    city.setMatrix(matrixOf(cam, W, H), cam.ppm);
    gl.viewport(0, 0, w, h); gl.depthMask(true); gl.colorMask(true, true, true, true);
    gl.clearColor(...rgb(t.haze), 1); gl.clearDepth(1); gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    city.drawGround(gl);
    // A single depth for all shadows avoids striping where many coplanar tiers overlap.
    gl.depthRange(0.5, 0.5); city.drawShadows(gl); gl.depthRange(0, 1);
    gl.clear(gl.DEPTH_BUFFER_BIT); city.drawModel(gl); city.drawHomes(gl); city.onframe?.();
    if (more) this.triggerRepaint();
  }
  move(change) {
    const c = Object.assign(this.cam, change);
    c.pitch = clamp(c.pitch, 0, MAX_PITCH); c.bearing = (c.bearing + 360) % 360; c.ppm = clamp(c.ppm, 0.02, 24);
    this.triggerRepaint();
  }
  fly(to, ms = 1200) {
    cancelAnimationFrame(this.flight);
    if (calm() || !ms) { this.move(to); return; }
    const from = { ...this.cam }, goal = { ...from, ...to }, turn = angleDiff(goal.bearing, from.bearing), t0 = performance.now(), mix = (a, b, e) => a + (b - a) * e;
    const step = (now) => {
      if (this.dead) return;
      const t = clamp((now - t0) / ms, 0, 1), e = ease(t);
      this.move({ x: mix(from.x, goal.x, e), y: mix(from.y, goal.y, e), ppm: Math.exp(mix(Math.log(from.ppm), Math.log(goal.ppm), e)), pitch: mix(from.pitch, goal.pitch, e), bearing: from.bearing + turn * e });
      if (t < 1) this.flight = requestAnimationFrame(step);
    };
    this.flight = requestAnimationFrame(step);
  }
  touched() { cancelAnimationFrame(this.flight); this.onTouch?.(); }
  /** Zoom while the ground under (px, py) stays where it is. */
  zoomAt(px, py, factor) {
    const [W, H] = this.box(), a = groundAt(this.cam, W, H, px, py); this.move({ ppm: this.cam.ppm * factor });
    const b = a && groundAt(this.cam, W, H, px, py); if (b) this.move({ x: this.cam.x + a[0] - b[0], y: this.cam.y + a[1] - b[1] });
  }
  pan(fromX, fromY, toX, toY) {
    const [W, H] = this.box(), a = groundAt(this.cam, W, H, fromX, fromY), b = groundAt(this.cam, W, H, toX, toY);
    if (a && b) this.move({ x: this.cam.x + a[0] - b[0], y: this.cam.y + a[1] - b[1] });
  }
  gestures() {
    const down = new Map(), at = (e) => { const r = this.canvas.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; };
    let turning = false, travelled = 0, pinch = null;
    const spread = () => { const [a, b] = [...down.values()]; return { d: Math.hypot(a[0] - b[0], a[1] - b[1]), c: [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2], a: Math.atan2(b[1] - a[1], b[0] - a[0]) }; };
    this.on('contextmenu', (e) => e.preventDefault());
    this.on('pointerdown', (e) => { this.canvas.setPointerCapture(e.pointerId); down.set(e.pointerId, at(e)); turning = e.button === 2 || e.ctrlKey || e.shiftKey; if (down.size === 1) travelled = 0; pinch = down.size === 2 ? spread() : null; });
    this.on('pointermove', (e) => {
      const p = at(e), q = down.get(e.pointerId);
      if (!q) { this.onhover?.(...p); return; }
      travelled += Math.hypot(p[0] - q[0], p[1] - q[1]); down.set(e.pointerId, p); if (travelled < 4) return;
      this.touched();
      if (down.size === 2 && pinch) {
        const n = spread(); this.pan(...pinch.c, ...n.c); this.zoomAt(...n.c, n.d / Math.max(1, pinch.d));
        this.move({ bearing: this.cam.bearing - (angleDiff(((n.a - pinch.a) * 180) / Math.PI, 0)) }); pinch = n;
      } else if (turning) this.move({ bearing: this.cam.bearing + (p[0] - q[0]) * 0.35, pitch: this.cam.pitch - (p[1] - q[1]) * 0.3 });
      else if (down.size === 1) this.pan(...q, ...p);
    });
    const up = (e) => { const was = down.delete(e.pointerId); pinch = null; if (e.type === 'pointerup' && was && !down.size && travelled < 4 && e.button === 0) this.onclick?.(...at(e)); };
    this.on('pointerup', up); this.on('pointercancel', up); this.on('pointerleave', () => { if (!down.size) this.onhover?.(null); });
    this.on('wheel', (e) => { e.preventDefault(); this.touched(); this.zoomAt(...at(e), Math.exp(-e.deltaY * (e.ctrlKey ? 0.01 : 0.0015) * (e.deltaMode ? 16 : 1))); }, { passive: false });
    this.on('keydown', (e) => {
      if (e.metaKey || e.ctrlKey || e.altKey) return;
      const [W, H] = this.box(), s = 60, arrow = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[e.key];
      if (arrow && e.shiftKey) { this.touched(); this.move({ bearing: this.cam.bearing + arrow[0] * 10, pitch: this.cam.pitch - arrow[1] * 5 }); }
      else if (arrow) { this.touched(); this.pan(W / 2 + arrow[0] * s, H * 0.6 + arrow[1] * s, W / 2, H * 0.6); }
      else if (e.key === '+' || e.key === '=' || e.key === '-') { this.touched(); this.zoomAt(W / 2, H / 2, e.key === '-' ? 1 / 1.3 : 1.3); }
      else return;
      e.preventDefault();
    });
  }
  destroy() { this.dead = true; cancelAnimationFrame(this.queued); cancelAnimationFrame(this.flight); this.off.abort(); this.watch.disconnect(); this.gl.getExtension('WEBGL_lose_context')?.loseContext(); this.canvas.remove(); }
}
