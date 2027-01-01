// Draws the architectural model: buildings, their shadows, highlighted buildings and routes.
// Every mesh holds true heights. Only the uniform u_k squeezes them, so a drawn height can
// always be traced back to the real one. The host is either stage.js or a MapLibre map.
import { THEMES, rgb, mix, materialOf } from './palette.js';
import { SUN, SHADOW, Q } from './sun.js';

const HEAD = '#version 300 es\nprecision highp float;\n';
const FACE_VS = HEAD + `
layout(location=0) in vec4 a_pos; layout(location=1) in vec4 a_nrm;
uniform mat4 u_m; uniform vec2 u_at; uniform float u_q, u_ppm, u_k;
out vec3 v_n; out vec2 v_uz; out float v_seed, v_dist;
void main(){
  vec3 p = vec3(a_pos.xy*u_q + u_at, a_pos.z*u_q);
  v_n = vec3(a_nrm.xyz); v_uz = vec2(a_pos.w*0.1, p.z); v_seed = a_nrm.w;
  // v_uz keeps the true height, so storeys and lit floors squeeze with the drawn height u_k.
  gl_Position = u_m*vec4(p.xy,p.z*u_k,1.0); v_dist = gl_Position.w/u_ppm;
}`;
const FACE_FS = HEAD + `
in vec3 v_n; in vec2 v_uz; in float v_seed, v_dist; out vec4 o;
uniform vec3 u_roof,u_lit,u_shade,u_haze,u_sun,u_slab; uniform vec3 u_fog; uniform float u_dusk,u_alpha,u_tint,u_glow;
uniform bool u_glass, u_steel, u_brick;
uniform vec3 u_floors[12]; uniform int u_nf;
float hash(vec2 p){ return fract(sin(dot(p,vec2(127.1,311.7)))*43758.5453); }
float rooms(vec2 g, vec2 w, vec2 n){
  vec2 id = floor(g), q = fract(g); w = min(w,vec2(0.3));
  float on = step(0.82, hash(id+v_seed*3.7+floor(n*9.0)));
  return on*(0.45+0.55*hash(id.yx+v_seed))*smoothstep(0.2-w.x,0.2+w.x,q.x)*(1.0-smoothstep(0.8-w.x,0.8+w.x,q.x))*smoothstep(0.25-w.y,0.25+w.y,q.y)*(1.0-smoothstep(0.78-w.y,0.78+w.y,q.y));
}
void main(){
  vec3 n = normalize(v_n); vec3 c; float z = v_uz.y;
  if(n.z>0.5){ c = u_roof*(1.0+v_seed*0.00016); }
  else {
    float l = dot(n.xy, normalize(u_sun.xy))*0.5+0.5;
    c = mix(u_shade,u_lit,smoothstep(0.12,0.86,l))*(1.0+v_seed*0.00012);
    // Contact shade in real metres. The top ramp is independent of height compression.
    float occlusion = 0.19*exp(-z*0.17) + 0.13*exp(-z*1.3);
    c *= 1.0 - occlusion*(1.0-0.62*u_tint);
    bool windows = v_n.z >= 0.0 && !u_steel;
    float top = v_n.z < 0.0 ? v_n.z + 2.0 : v_n.z;
    float rim = 1.0-smoothstep(0.0, max(0.015, fwidth(top)*1.35), 1.0-top);
    vec2 grid = v_uz / vec2(u_glass ? 2.55 : 3.4, 3.1);
    vec2 fw = max(fwidth(grid), vec2(0.001));
    vec2 seam = abs(fract(grid+0.5)-0.5);
    vec2 bars = (1.0-smoothstep(vec2(0.0), max(vec2(0.045),fw*0.9), seam))
                *(1.0-smoothstep(vec2(0.16),vec2(0.52),fw));
    if(u_glass){
      // At grazing angles the top panes pick up more sky. Fine glazing bars fade before aliasing.
      float grazing = clamp(fwidth(v_dist)/max(0.001,fwidth(v_uz.x)),0.0,1.0);
      float sky = smoothstep(0.18,1.0,top)*(0.22+0.28*grazing*grazing);
      c = mix(c, u_roof, sky);
      c += 0.026*sin(v_uz.x*0.21+z*0.045+v_seed);
      c += u_dusk*vec3(0.22,0.105,0.025)*(1.0-top)*0.65;
      c *= 1.0 - max(bars.x,bars.y*0.75)*0.35;
    } else if(!u_steel){
      c *= 1.0 - bars.y*0.085;
      if(windows && u_tint<0.5){
        vec2 pane = smoothstep(vec2(0.18)-fw*0.45, vec2(0.18)+fw*0.45, seam);
        c *= 1.0 - (u_brick ? 0.34 : 0.14)*pane.x*pane.y*(1.0-smoothstep(0.22,0.74,max(fw.x,fw.y)));
      }
    }
    c = mix(c, u_roof*1.08, rim*(u_steel ? 0.32 : 0.62));
    if(u_dusk>0.5 && windows){
      // Lit rooms. Far away the grid doubles in size step by step, so the skyline keeps its sparkle.
      vec2 g = grid, w0 = fw;
      float lod = max(0.0, log2(max(w0.x,w0.y)/0.4)), near = floor(lod);
      float warm = mix(rooms(g/exp2(near),w0/exp2(near),n.xy), rooms(g/exp2(near+1.0),w0/exp2(near+1.0),n.xy), fract(lod));
      float light = warm*step(3.0,z)*(1.0-0.3*smoothstep(1.0,5.0,lod));
      if(u_glass) c = mix(c,vec3(1.0,0.82,0.48),light);
      else c += vec3(1.0,0.68,0.28)*light*(u_tint>0.5?0.16:0.9);
    }
    for(int i=0;i<u_nf;i++){
      vec3 s = u_floors[i]; float e = fwidth(z)*0.8;
      float in_ = smoothstep(s.x-e,s.x+e,z)*(1.0-smoothstep(s.y-e,s.y+e,z));
      c = mix(c, u_slab, in_*s.z);
    }
  }
  c = mix(c, c*1.06+0.02, u_glow);
  float h = smoothstep(u_fog.x,u_fog.y,v_dist)*u_fog.z;
  c = mix(c,u_haze,h);
  o = vec4(c*u_alpha,u_alpha);
}`;
const EDGE_VS = HEAD + `
layout(location=0) in vec4 a_pos; uniform mat4 u_m; uniform vec2 u_at; uniform float u_q,u_ppm,u_k; out float v_dist;
void main(){ gl_Position = u_m*vec4(a_pos.xy*u_q+u_at,a_pos.z*u_q*u_k,1.0); v_dist = gl_Position.w/u_ppm; }`;
const EDGE_FS = HEAD + `
in float v_dist; out vec4 o; uniform vec3 u_c; uniform float u_a; uniform vec2 u_fade;
void main(){ float a = u_a*(1.0-smoothstep(u_fade.x,u_fade.y,v_dist)); o = vec4(u_c*a,a); }`;
const SHADE_VS = HEAD + `
layout(location=0) in vec4 a_pos; uniform mat4 u_m; uniform vec2 u_at,u_dir; uniform float u_q,u_ppm,u_k; out float v_dist;
void main(){
  vec2 p = a_pos.xy*u_q+u_at+u_dir*a_pos.z*u_q*u_k;
  gl_Position = u_m*vec4(p,0.0,1.0); v_dist = gl_Position.w/u_ppm;
}`;
const LINE_VS = HEAD + `
layout(location=0) in vec3 a_a; layout(location=1) in vec3 a_b; layout(location=2) in float a_len;
uniform mat4 u_m; uniform vec2 u_px; uniform float u_w,u_ppm,u_k; out vec2 v_d; out float v_side,v_dist;
void main(){
  vec4 A = u_m*vec4(a_a.xy,a_a.z*u_k,1.0), B = u_m*vec4(a_b.xy,a_b.z*u_k,1.0);
  float near = 0.01;
  if(A.w<near&&B.w<near){ gl_Position=vec4(2,2,2,1); return; }
  if(A.w<near) A = mix(B,A,(B.w-near)/(B.w-A.w)); if(B.w<near) B = mix(A,B,(A.w-near)/(A.w-B.w));
  vec2 a = A.xy/A.w*u_px, b = B.xy/B.w*u_px, d = b-a; float L = max(length(d),1e-4); d/=L;
  float t = float(gl_VertexID/2), s = float(gl_VertexID%2)*2.0-1.0;
  vec4 P = mix(A,B,t); vec2 off = vec2(-d.y,d.x)*s*(u_w*0.5+0.75) + d*(t*2.0-1.0)*0.4;
  P.xy += off/u_px*P.w; P.z -= 0.00004*P.w;
  gl_Position = P; v_d = vec2((a_len+t*distance(a_a,a_b))*P.w,P.w); v_side = s*(u_w*0.5+0.75)*P.w; v_dist = P.w/u_ppm;
}`;
const LINE_FS = HEAD + `
in vec2 v_d; in float v_side,v_dist; out vec4 o; uniform vec3 u_c; uniform float u_a,u_w; uniform vec2 u_dash; uniform vec2 u_fade;
void main(){
  float s = abs(v_side/v_d.y), a = u_a*(1.0-smoothstep(u_w*0.5-0.5,u_w*0.5+0.6,s));
  if(u_dash.x>0.0){ float m = v_d.x/v_d.y, p = u_dash.x+u_dash.y, k = mod(m,p), e = fwidth(m); a *= smoothstep(-e,e,k)*(1.0-smoothstep(u_dash.x-e,u_dash.x+e,k)); }
  a *= 1.0-smoothstep(u_fade.x,u_fade.y,v_dist);
  o = vec4(u_c*a,a);
}`;

const GROUND_VS = HEAD + `
layout(location=0) in vec2 a_pos; uniform mat4 u_m; uniform float u_ppm; out float v_dist; out vec2 v_xy;
void main(){ v_xy = a_pos; gl_Position = u_m*vec4(a_pos,0.0,1.0); v_dist = gl_Position.w/u_ppm; }`;
const GROUND_FS = HEAD + `
in float v_dist; out vec4 o; uniform vec3 u_c,u_haze,u_fog;
in vec2 v_xy; uniform bool u_water;
void main(){
  vec3 c = u_c;
  if(u_water){
    // Fixed in map space, so the engraved ripples follow the water while panning.
    vec2 p = v_xy;
    float phase = p.y*0.67 + p.x*0.16 + 1.8*sin(p.x*0.08 + p.y*0.025) + sin(p.y*0.18);
    float crest = pow(max(0.0,cos(phase)), 9.0)*(1.0-smoothstep(0.5,2.7,fwidth(phase)));
    float fleck = smoothstep(0.25,0.9,sin(p.x*0.23+sin(p.y*0.31)) + cos(p.y*0.14));
    c += vec3(0.78,0.92,1.0)*(crest*(0.015+fleck*0.077)+0.006*sin(phase*0.22));
  }
  o = vec4(mix(c,u_haze,smoothstep(u_fog.x,u_fog.y,v_dist)),1.0);
}`;

function program(gl, vs, fs) {
  const p = gl.createProgram();
  for (const [t, src] of [[gl.VERTEX_SHADER, vs], [gl.FRAGMENT_SHADER, fs]]) {
    const s = gl.createShader(t);
    gl.shaderSource(s, src); gl.compileShader(s);
    if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s));
    gl.attachShader(p, s);
  }
  gl.linkProgram(p);
  if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(p));
  const u = {}, n = gl.getProgramParameter(p, gl.ACTIVE_UNIFORMS);
  for (let i = 0; i < n; i++) { const name = gl.getActiveUniform(p, i).name; u[name.replace('[0]', '')] = gl.getUniformLocation(p, name); }
  return { p, u };
}

const PLAIN = { emphasis: 'muted', rise: 0, hollow: false, floors: [] };

export class City {
  /** `frame` comes from createFrame(). `map` needs getZoom(), getCanvas() and triggerRepaint(). */
  constructor(frame) {
    this.frame = frame; this.gl = null; this.theme = 'day'; this.tiles = new Map(); this.sites = new Map(); this.lines = new Map(); this.ground = [];
    this.m = null; this.fog = [4500, 11000, 0.8]; this.onframe = null; this.edgeFade = [2600, 6000]; this.selected = null; this.hovered = null;
    this.around = { scale: 1, opacity: 1, mute: 0, hidden: false }; // how muted and surrounding buildings are drawn
    const self = this;
    this.shadowLayer = {
      id: 'model-shadows', type: 'custom', renderingMode: '2d',
      onAdd(map, gl) { self.start(map, gl); }, render(gl, args) { self.camera(args); self.drawShadows(gl); },
    };
    this.modelLayer = {
      id: 'model', type: 'custom', renderingMode: '3d',
      onAdd(map, gl) { self.start(map, gl); }, render(gl, args) { self.camera(args); self.drawModel(gl); },
    };
    this.homesLayer = {
      id: 'homes', type: 'custom', renderingMode: '3d',
      onAdd(map, gl) { self.start(map, gl); }, render(gl, args) { self.camera(args); self.drawHomes(gl); self.onframe?.(); },
    };
  }
  start(map, gl) {
    if (this.gl === gl && this.face) return;
    this.map = map; this.gl = gl;
    this.face = program(gl, FACE_VS, FACE_FS); this.edge = program(gl, EDGE_VS, EDGE_FS);
    this.shade = program(gl, SHADE_VS, EDGE_FS); this.line = program(gl, LINE_VS, LINE_FS); this.floor = program(gl, GROUND_VS, GROUND_FS);
    // Whatever was set without a context, or outlived a lost one, is uploaded from what is wanted now.
    const { ground, tiles, lines } = this; this.ground = []; this.tiles = new Map(); this.lines = new Map();
    if (ground.length) this.setGround(ground);
    for (const [k, t] of tiles) this.setTile(k, t.src);
    for (const c of this.sites.values()) c.g = this.upload(c.mesh);
    for (const [k, l] of lines) this.setLine(k, l.src);
  }
  /** The browser took the WebGL context away. Until start() runs again, changes are only noted. */
  forget() { this.gl = null; this.face = null; }
  // From a MapLibre custom layer: its mercator matrix, re-based onto local metres.
  camera(args) {
    const { unit, ox, oy } = this.frame, M = args.defaultProjectionData.mainMatrix, m = new Float64Array(16), s = [unit, -unit, unit];
    for (let r = 0; r < 4; r++) {
      for (let c = 0; c < 3; c++) m[c * 4 + r] = M[c * 4 + r] * s[c];
      m[12 + r] = M[r] * ox + M[4 + r] * oy + M[12 + r];
    }
    this.setMatrix(m, this.frame.ppmFor(this.map.getZoom()));
  }
  /** `m` maps local metres to clip space with w in CSS pixels; `ppm` is pixels per metre at the centre. */
  setMatrix(m, ppm) { this.m = m; this.mf = new Float32Array(m); this.ppm = ppm; }
  // Screen position in CSS pixels of a local point, or null when it is behind the camera.
  project(x, y, z) {
    const m = this.m; if (!m) return null;
    const w = m[3] * x + m[7] * y + m[11] * z + m[15];
    if (w <= 0) return null;
    const c = this.map.getCanvas();
    return [((m[0] * x + m[4] * y + m[8] * z + m[12]) / w * 0.5 + 0.5) * c.clientWidth, (0.5 - (m[1] * x + m[5] * y + m[9] * z + m[13]) / w * 0.5) * c.clientHeight, w / this.ppm];
  }
  upload(mesh) {
    const gl = this.gl, g = { at: [mesh.cx, mesh.cy], buf: [] };
    const vao = (setup) => { const v = gl.createVertexArray(); gl.bindVertexArray(v); setup(); gl.bindVertexArray(null); return v; };
    const buf = (target, data) => { const b = gl.createBuffer(); gl.bindBuffer(target, b); gl.bufferData(target, data, gl.STATIC_DRAW); g.buf.push(b); };
    g.faces = vao(() => {
      buf(gl.ARRAY_BUFFER, mesh.verts); buf(gl.ELEMENT_ARRAY_BUFFER, mesh.faces);
      gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 4, gl.SHORT, false, 12, 0);
      gl.enableVertexAttribArray(1); gl.vertexAttribPointer(1, 4, gl.BYTE, false, 12, 8);
    });
    g.edges = vao(() => { buf(gl.ARRAY_BUFFER, mesh.edges); gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 4, gl.SHORT, false, 8, 0); });
    g.shade = vao(() => { buf(gl.ARRAY_BUFFER, mesh.shade); buf(gl.ELEMENT_ARRAY_BUFFER, mesh.shadeIdx); gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 4, gl.SHORT, false, 8, 0); });
    g.nf = mesh.faces.length; g.ne = mesh.edges.length / 4; g.ns = mesh.shadeIdx.length;
    return g;
  }
  drop(g) { const gl = this.gl; if (!gl || !g) return; g.buf.forEach((b) => gl.deleteBuffer(b)); [g.faces, g.edges, g.shade].forEach((v) => v && gl.deleteVertexArray(v)); }
  setTile(key, mesh) {
    if (!this.gl) { this.tiles.set(key, { src: mesh }); return; }
    this.drop(this.tiles.get(key));
    const g = this.upload(mesh); g.src = mesh; this.tiles.set(key, g); this.map.triggerRepaint();
  }
  dropTile(key) { this.drop(this.tiles.get(key)); this.tiles.delete(key); this.map?.triggerRepaint(); }
  setGround(list) {
    if (!this.gl) { this.ground = [{ kind: 'land' }, ...list.filter((g) => g.kind !== 'land')]; return; }
    const gl = this.gl;
    for (const g of this.ground) { gl.deleteBuffer(g.b); gl.deleteVertexArray(g.vao); }
    const R = 40000, land = { kind: 'land', pts: new Float32Array([-R, -R, R, -R, R, R, -R, -R, R, R, -R, R]) };
    this.ground = [land, ...list.filter((g) => g.kind !== 'land')].map(({ kind, pts }) => {
      const vao = gl.createVertexArray(), b = gl.createBuffer();
      gl.bindVertexArray(vao); gl.bindBuffer(gl.ARRAY_BUFFER, b); gl.bufferData(gl.ARRAY_BUFFER, pts, gl.STATIC_DRAW);
      gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0); gl.bindVertexArray(null);
      return { kind, pts, vao, b, n: pts.length / 2 };
    });
    this.map.triggerRepaint();
  }
  // look: {emphasis, rise 0..1, hollow, floors:[[from,to,strength]]}. rise 0 is a muted building, 1 a highlighted one.
  setSite(id, mesh, edge, frame, look = PLAIN) {
    this.drop(this.sites.get(id)?.g);
    this.sites.set(id, { look, mesh, g: this.gl ? this.upload(mesh) : null });
    this.setLine('edge:' + id, { pts: edge, pairs: true }); this.setLine('frame:' + id, { pts: frame, pairs: true }); this.map.triggerRepaint();
  }
  dropSite(id) { this.drop(this.sites.get(id)?.g); this.sites.delete(id); this.dropLine('edge:' + id); this.dropLine('frame:' + id); }
  setLook(id, look) { const c = this.sites.get(id); if (c) c.look = look; this.map?.triggerRepaint(); }
  /** Drawn height of a building as a share of its true height. */
  scaleAt(rise) { return this.around.scale + (1 - this.around.scale) * rise; }
  // pts: polyline of [x,y,z], or independent pairs of points.
  setLine(id, src) {
    if (!this.gl) { src ? this.lines.set(id, { src, n: 0 }) : this.lines.delete(id); return; }
    this.dropLine(id);
    if (!src) { this.map.triggerRepaint(); return; }
    const { pts, pairs } = src, out = []; let len = 0;
    for (let i = 0; i + 1 < pts.length; i += pairs ? 2 : 1) { out.push(...pts[i], ...pts[i + 1], pairs ? 0 : len); len += Math.hypot(...pts[i].map((v, k) => v - pts[i + 1][k])); }
    const gl = this.gl, vao = gl.createVertexArray(), b = gl.createBuffer();
    gl.bindVertexArray(vao); gl.bindBuffer(gl.ARRAY_BUFFER, b); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(out), gl.STATIC_DRAW);
    [[0, 3, 0], [1, 3, 12], [2, 1, 24]].forEach(([l, n, o]) => { gl.enableVertexAttribArray(l); gl.vertexAttribPointer(l, n, gl.FLOAT, false, 28, o); gl.vertexAttribDivisor(l, 1); });
    gl.bindVertexArray(null);
    this.lines.set(id, { src, vao, b, n: out.length / 7 }); this.map.triggerRepaint();
  }
  dropLine(id) { const l = this.lines.get(id); if (l && this.gl) { this.gl.deleteVertexArray(l.vao); this.gl.deleteBuffer(l.b); } this.lines.delete(id); }

  use(prog, extra) {
    const gl = this.gl, { p, u } = prog;
    gl.useProgram(p); gl.uniformMatrix4fv(u.u_m, false, this.mf); gl.uniform1f(u.u_ppm, this.ppm);
    if (u.u_q) gl.uniform1f(u.u_q, Q);
    if (u.u_k) gl.uniform1f(u.u_k, 1);
    extra?.(u);
    return u;
  }
  drawGround(gl) {
    if (!this.mf) return;
    const t = THEMES[this.theme];
    gl.disable(gl.DEPTH_TEST); gl.depthMask(false); gl.disable(gl.CULL_FACE); gl.disable(gl.BLEND);
    const u = this.use(this.floor, (v) => { gl.uniform3fv(v.u_haze, rgb(t.haze)); gl.uniform3fv(v.u_fog, this.fog); });
    for (const g of this.ground) { gl.uniform1i(u.u_water, g.kind === 'water'); gl.uniform3fv(u.u_c, rgb(t[g.kind])); gl.bindVertexArray(g.vao); gl.drawArrays(gl.TRIANGLES, 0, g.n); }
    gl.bindVertexArray(null); gl.depthMask(true); gl.enable(gl.BLEND);
  }
  drawShadows(gl) {
    if (!this.mf) return;
    const t = THEMES[this.theme], { around } = this;
    const { lit, rest } = this.split(), contextVisible = !around.hidden && around.opacity > 0;
    if (!contextVisible && !lit.length) return;
    // Every shadow pixel is written once: the first one also writes depth, the rest then fail.
    gl.enable(gl.DEPTH_TEST); gl.depthMask(true); gl.depthFunc(gl.LESS); gl.disable(gl.CULL_FACE);
    gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
    const u = this.use(this.shade);
    gl.uniform2fv(u.u_dir, SHADOW); gl.uniform3fv(u.u_c, rgb(t.shadow)); gl.uniform2f(u.u_fade, this.fog[0], this.fog[1]);
    const cast = (g, k, a) => {
      if (!g?.ns || !a) return;
      gl.uniform1f(u.u_k, k); gl.uniform1f(u.u_a, t.shadowAlpha * a); gl.uniform2fv(u.u_at, g.at); gl.bindVertexArray(g.shade); gl.drawElements(gl.TRIANGLES, g.ns, gl.UNSIGNED_INT, 0);
    };
    for (const [, c] of lit) cast(c.g, this.scaleAt(c.look.rise), 1);
    if (contextVisible) for (const g of [...this.tiles.values(), ...rest.map(([, c]) => c.g)]) cast(g, around.scale, around.opacity);
    gl.bindVertexArray(null);
  }
  split() { const list = [...this.sites].filter(([, c]) => c.g); return { lit: list.filter(([, c]) => c.look.rise > 0), rest: list.filter(([, c]) => !(c.look.rise > 0)) }; }
  stroke(id, color, alpha, width, { dash = [0, 0], fade = [1e8, 2e8], k = 1 } = {}) {
    const l = this.lines.get(id); if (!l || !l.n) return;
    const gl = this.gl, c = this.map.getCanvas(), u = this.line.u;
    gl.uniform2f(u.u_px, c.clientWidth / 2, c.clientHeight / 2); gl.uniform1f(u.u_w, width); gl.uniform3fv(u.u_c, color); gl.uniform1f(u.u_a, alpha);
    gl.uniform2fv(u.u_dash, dash); gl.uniform2fv(u.u_fade, fade); gl.uniform1f(u.u_k, k);
    gl.bindVertexArray(l.vao); gl.drawArraysInstanced(gl.TRIANGLE_STRIP, 0, 4, l.n);
  }
  plaster(material = 'default') {
    const t = THEMES[this.theme], land = rgb(t.land), accent = t.materials[material];
    const mute = this.around.mute * (accent ? 0.23 : 1);
    return (accent || [t.roof, t.lit, t.shade]).map((c) => mix(rgb(c), land, mute));
  }
  begin(gl) {
    const t = THEMES[this.theme], dusk = this.theme === 'dusk' ? 1 : 0;
    gl.enable(gl.DEPTH_TEST); gl.depthFunc(gl.LEQUAL); gl.depthMask(true); gl.disable(gl.CULL_FACE);
    gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
    gl.enable(gl.POLYGON_OFFSET_FILL); gl.polygonOffset(1, 1);
    const u = this.use(this.face, (v) => {
      gl.uniform3fv(v.u_haze, rgb(t.haze)); gl.uniform3fv(v.u_sun, SUN); gl.uniform3fv(v.u_fog, this.fog); gl.uniform1f(v.u_dusk, dusk); gl.uniform3fv(v.u_slab, rgb(t.slab));
      gl.uniform1f(v.u_tint, 0); gl.uniform1f(v.u_alpha, 1); gl.uniform1i(v.u_nf, 0); gl.uniform1f(v.u_glow, 0);
    });
    const faces = (g, k) => { gl.uniform1f(u.u_k, k); gl.uniform2fv(u.u_at, g.at); gl.bindVertexArray(g.faces); gl.drawElements(gl.TRIANGLES, g.nf, gl.UNSIGNED_INT, 0); };
    const surface = (key) => {
      const [roof, lit, shade] = this.plaster(key);
      gl.uniform3fv(u.u_roof, roof); gl.uniform3fv(u.u_lit, lit); gl.uniform3fv(u.u_shade, shade);
      gl.uniform1i(u.u_glass, key === 'glass'); gl.uniform1i(u.u_steel, key === 'steel'); gl.uniform1i(u.u_brick, key === 'brick');
    };
    surface('default');
    return { t, dusk, u, faces, surface };
  }
  drawModel(gl) {
    const { around } = this;
    if (!this.mf || around.hidden || around.opacity === 0) return;
    const all = [...this.tiles.values(), ...this.split().rest.map(([, c]) => c.g)];
    if (!all.length) return;
    const { t, u, faces, surface } = this.begin(gl);
    const batches = new Map();
    for (const g of all) {
      const key = materialOf(g.src?.material);
      if (!batches.has(key)) batches.set(key, []);
      batches.get(key).push(g);
    }
    // Faded buildings: settle which surface is in front first, so walls behind do not add up.
    const faded = around.opacity < 1;
    if (faded) { gl.colorMask(false, false, false, false); for (const g of all) faces(g, around.scale); gl.colorMask(true, true, true, true); gl.depthMask(false); }
    gl.uniform1f(u.u_alpha, around.opacity);
    for (const [key, batch] of batches) {
      surface(key);
      for (const g of batch) faces(g, around.scale);
    }
    gl.disable(gl.POLYGON_OFFSET_FILL);
    const e = this.use(this.edge);
    gl.uniform3fv(e.u_c, rgb(t.edge)); gl.uniform1f(e.u_a, t.edgeAlpha * around.opacity * (1 - around.mute * 0.4)); gl.uniform2fv(e.u_fade, this.edgeFade); gl.uniform1f(e.u_k, around.scale);
    gl.depthMask(false); gl.lineWidth(1);
    for (const g of all) { gl.uniform2fv(e.u_at, g.at); gl.bindVertexArray(g.edges); gl.drawArrays(gl.LINES, 0, g.ne); }
    gl.bindVertexArray(null); gl.depthMask(true);
  }
  drawHomes(gl) {
    if (!this.mf) return;
    const { t, dusk, u, faces } = this.begin(gl), { lit } = this.split(), base = this.plaster();
    const tint = (c, id) => {
      const k = rgb(t[c.look.emphasis] || t.candidate), active = id === this.selected || id === this.hovered, f = c.look.rise;
      gl.uniform3fv(u.u_roof, mix(base[0], mix(k, [1, 1, 1], dusk ? 0.06 : 0.2), f)); gl.uniform3fv(u.u_lit, mix(base[1], dusk ? mix(k, [0, 0, 0], 0.1) : k, f)); gl.uniform3fv(u.u_shade, mix(base[2], mix(k, dusk ? [0.03, 0.05, 0.08] : [0.2, 0.17, 0.2], dusk ? 0.38 : 0.27), f));
      gl.uniform1f(u.u_tint, 1); gl.uniform1f(u.u_glow, active && !dusk ? 1 : 0);
      const list = c.look.floors.slice(0, 12); gl.uniform1i(u.u_nf, list.length); if (list.length) gl.uniform3fv(u.u_floors, list.flat());
    };
    const draw = (c) => faces(c.g, this.scaleAt(c.look.rise));
    // Where other buildings stand in front, let a highlighted one show through faintly.
    gl.depthMask(false); gl.depthFunc(gl.GREATER);
    for (const [id, c] of lit) { tint(c, id); gl.uniform1i(u.u_nf, 0); gl.uniform1f(u.u_alpha, id === this.selected ? 0.3 : 0.1); draw(c); }
    gl.depthMask(true); gl.depthFunc(gl.LEQUAL); gl.uniform1f(u.u_alpha, 1);
    for (const [id, c] of lit) if (!c.look.hollow) { tint(c, id); draw(c); }

    // Unconfirmed buildings are drawn as glass: a thin tint inside a dashed frame.
    gl.depthMask(false);
    for (const [id, c] of lit) if (c.look.hollow) { tint(c, id); gl.uniform1f(u.u_alpha, id === this.selected ? 0.42 : 0.26); draw(c); }
    gl.uniform1f(u.u_alpha, 1); gl.disable(gl.POLYGON_OFFSET_FILL);

    this.use(this.line);
    for (const [id, c] of lit) {
      const sel = id === this.selected || id === this.hovered, dark = rgb(t[c.look.emphasis] || t.candidate).map((v) => v * (dusk ? 1.15 : 0.62));
      const dash = 5 / Math.max(this.ppm, 0.05), k = this.scaleAt(c.look.rise);
      if (c.look.hollow) this.stroke('frame:' + id, dark, 1, sel ? 2 : 1.4, { dash: [dash, dash * 0.8], k });
      else this.stroke('edge:' + id, dark, sel ? 0.95 : 0.6, sel ? 1.7 : 0.9, { fade: sel ? undefined : [900, 2800], k });
    }
    const paths = [...this.lines].filter(([, l]) => l.src.style);
    if (paths.length) {
      const at = (d) => [d[0] / this.ppm, d[1] / this.ppm];
      for (const hidden of [true, false]) {
        gl.depthFunc(hidden ? gl.GREATER : gl.LEQUAL);
        for (const [id, l] of paths) {
          const s = l.src.style, w = s.width || 3, a = s.alpha ?? 1;
          const color = rgb(t[s.color] || s.color), ink = dusk && s.color !== 'route' ? mix(color, [1, 1, 1], 0.42) : color;
          const dash = s.dash ? at(s.dash) : [0, 0], k = s.elevated ? this.around.scale : 1;
          if (dusk && !hidden) this.stroke(id, ink, 0.22 * a, w + 6, { dash, k });
          if (s.casing) this.stroke(id, rgb(t.panel), (hidden ? 0.25 : 0.9) * a, w + 2.6, { k });
          this.stroke(id, ink, (hidden ? 0.5 : 1) * a, w, { dash, k });
        }
      }
      gl.depthFunc(gl.LEQUAL);
    }
    gl.bindVertexArray(null); gl.depthMask(true);
  }
}
