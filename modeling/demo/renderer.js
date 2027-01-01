// Minimal, self-contained WebGL2 renderer for code-modeled Parts and procedural RGBA textures.
// Zero dependencies, no build step, CSP-safe (no eval, workers, blobs, or external URLs).

const SKY_VS = `#version 300 es
precision highp float;
out vec2 v_ndc;
void main() {
  vec2 pos = vec2(gl_VertexID == 1 ? 3.0 : -1.0, gl_VertexID == 2 ? 3.0 : -1.0);
  v_ndc = pos;
  gl_Position = vec4(pos, 0.9999, 1.0);
}`;

const SKY_FS = `#version 300 es
precision highp float;
in vec2 v_ndc;
out vec4 o_color;
uniform vec3 u_zenith;
uniform vec3 u_horizon;
uniform vec3 u_ground;
void main() {
  float t = v_ndc.y * 0.5 + 0.5;
  vec3 c = t < 0.35
    ? mix(u_ground, u_horizon, smoothstep(0.0, 0.35, t))
    : mix(u_horizon, u_zenith, smoothstep(0.35, 1.0, t));
  o_color = vec4(pow(max(c, vec3(1e-5)), vec3(1.0 / 2.2)), 1.0);
}`;

const MESH_VS = `#version 300 es
precision highp float;
layout(location = 0) in vec3 a_pos;
layout(location = 1) in vec3 a_normal;
layout(location = 2) in vec2 a_uv;
layout(location = 3) in vec4 a_color;

uniform mat4 u_mvp;

out vec3 v_normal;
out vec2 v_uv;
out vec4 v_color;
out vec3 v_worldPos;

void main() {
  v_normal = a_normal;
  v_uv = a_uv;
  v_color = a_color;
  v_worldPos = a_pos;
  gl_Position = u_mvp * vec4(a_pos, 1.0);
}`;

const MESH_FS = `#version 300 es
precision highp float;
in vec3 v_normal;
in vec2 v_uv;
in vec4 v_color;
in vec3 v_worldPos;

uniform sampler2D u_tex;
uniform vec3 u_camPos;
uniform vec3 u_sunDir;
uniform vec3 u_sunColor;
uniform vec3 u_fillDir;
uniform vec3 u_fillColor;
uniform vec3 u_skyColor;
uniform vec3 u_groundColor;
uniform vec3 u_fogColor;
uniform vec2 u_fogRange;
uniform vec3 u_emissiveColor;
uniform float u_emissiveStrength;
uniform float u_emissiveInverted;

out vec4 o_color;

void main() {
  float nLen = length(v_normal);
  vec3 N = nLen > 1e-4 ? v_normal / nLen : vec3(0.0, 1.0, 0.0);
  vec3 V = normalize(u_camPos - v_worldPos);

  vec3 texRgb = texture(u_tex, v_uv).rgb;
  vec3 baseSrgb = clamp(v_color.rgb * texRgb, 0.0, 1.0);
  vec3 albedo = pow(max(baseSrgb, vec3(1e-5)), vec3(2.2));

  // Directional sun + gentle opposite fill + hemisphere sky/ground ambient
  float ndl = max(dot(N, u_sunDir), 0.0);
  float fill = max(dot(N, u_fillDir), 0.0);
  float hemi = N.y * 0.5 + 0.5;
  vec3 ambient = mix(u_groundColor, u_skyColor, hemi);

  vec3 lit = albedo * (ambient + u_sunColor * ndl + u_fillColor * fill);

  // Subtle sun specular sheen (helps water and glass read cleanly)
  vec3 H = normalize(u_sunDir + V);
  float spec = pow(max(dot(N, H), 0.0), 36.0) * 0.08 * ndl;
  lit += u_sunColor * spec;

  // Vertex alpha as emissive / lit-window weight
  float rawAlpha = clamp(v_color.a, 0.0, 1.0);
  float emissiveWeight = mix(rawAlpha, 1.0 - rawAlpha, u_emissiveInverted);
  vec3 emissive = mix(albedo, u_emissiveColor, 0.65) * (emissiveWeight * u_emissiveStrength);
  lit += emissive;

  // Atmospheric distance haze
  float dist = length(u_camPos - v_worldPos);
  float fog = smoothstep(u_fogRange.x, u_fogRange.y, dist) * 0.78;
  vec3 finalLin = mix(lit, u_fogColor, fog);

  // Gentle highlight compression + gamma correction
  finalLin = finalLin / (vec3(1.0) + finalLin * 0.16);
  vec3 gammaRgb = pow(max(finalLin, vec3(1e-5)), vec3(1.0 / 2.2));
  o_color = vec4(gammaRgb, 1.0);
}`;

const LIGHTING = {
  day: {
    zenith: [0.28, 0.49, 0.72],
    horizon: [0.68, 0.77, 0.83],
    ground: [0.58, 0.55, 0.49],
    sunDir: normalize3([0.55, 0.72, 0.42]),
    sunColor: [1.38, 1.28, 1.12],
    fillDir: normalize3([-0.6, 0.35, -0.5]),
    fillColor: [0.22, 0.28, 0.36],
    skyColor: [0.46, 0.56, 0.68],
    groundColor: [0.25, 0.22, 0.18],
    fogColor: [0.68, 0.77, 0.83],
    fogRange: [480, 1950],
    emissiveColor: [1.0, 0.84, 0.52],
    emissiveStrength: 0.12,
  },
  dusk: {
    zenith: [0.015, 0.03, 0.075],
    horizon: [0.16, 0.11, 0.18],
    ground: [0.03, 0.04, 0.07],
    sunDir: normalize3([-0.72, 0.22, 0.65]),
    sunColor: [1.15, 0.56, 0.30],
    fillDir: normalize3([0.5, 0.4, -0.6]),
    fillColor: [0.12, 0.18, 0.32],
    skyColor: [0.14, 0.20, 0.34],
    groundColor: [0.06, 0.06, 0.09],
    fogColor: [0.12, 0.11, 0.18],
    fogRange: [420, 1750],
    emissiveColor: [1.35, 0.86, 0.36],
    emissiveStrength: 1.45,
  },
};

function normalize3(v) {
  const l = Math.hypot(v[0], v[1], v[2]) || 1;
  return [v[0] / l, v[1] / l, v[2] / l];
}

function sub3(a, b) {
  return [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
}

function cross3(a, b) {
  return [
    a[1] * b[2] - a[2] * b[1],
    a[2] * b[0] - a[0] * b[2],
    a[0] * b[1] - a[1] * b[0],
  ];
}

function dot3(a, b) {
  return a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
}

function perspective(fovRad, aspect, near, far) {
  const f = 1 / Math.tan(fovRad * 0.5);
  const nf = 1 / (near - far);
  const out = new Float32Array(16);
  out[0] = f / aspect;
  out[5] = f;
  out[10] = (far + near) * nf;
  out[11] = -1;
  out[14] = 2 * far * near * nf;
  return out;
}

function lookAt(eye, target, up) {
  const z = normalize3(sub3(eye, target));
  const x = normalize3(cross3(up, z));
  const y = cross3(z, x);
  const out = new Float32Array(16);
  out[0] = x[0]; out[1] = y[0]; out[2] = z[0]; out[3] = 0;
  out[4] = x[1]; out[5] = y[1]; out[6] = z[1]; out[7] = 0;
  out[8] = x[2]; out[9] = y[2]; out[10] = z[2]; out[11] = 0;
  out[12] = -dot3(x, eye);
  out[13] = -dot3(y, eye);
  out[14] = -dot3(z, eye);
  out[15] = 1;
  return out;
}

function mulMat4(a, b) {
  const out = new Float32Array(16);
  for (let c = 0; c < 4; c++) {
    const b0 = b[c * 4], b1 = b[c * 4 + 1], b2 = b[c * 4 + 2], b3 = b[c * 4 + 3];
    for (let r = 0; r < 4; r++) {
      out[c * 4 + r] = a[r] * b0 + a[4 + r] * b1 + a[8 + r] * b2 + a[12 + r] * b3;
    }
  }
  return out;
}

function compileProgram(gl, vsSrc, fsSrc) {
  const vs = gl.createShader(gl.VERTEX_SHADER);
  gl.shaderSource(vs, vsSrc);
  gl.compileShader(vs);
  if (!gl.getShaderParameter(vs, gl.COMPILE_STATUS)) {
    const err = gl.getShaderInfoLog(vs) || 'Vertex shader compile error';
    gl.deleteShader(vs);
    throw new Error(err);
  }

  const fs = gl.createShader(gl.FRAGMENT_SHADER);
  gl.shaderSource(fs, fsSrc);
  gl.compileShader(fs);
  if (!gl.getShaderParameter(fs, gl.COMPILE_STATUS)) {
    const err = gl.getShaderInfoLog(fs) || 'Fragment shader compile error';
    gl.deleteShader(vs);
    gl.deleteShader(fs);
    throw new Error(err);
  }

  const prog = gl.createProgram();
  gl.attachShader(prog, vs);
  gl.attachShader(prog, fs);
  gl.linkProgram(prog);
  gl.deleteShader(vs);
  gl.deleteShader(fs);
  if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) {
    const err = gl.getProgramInfoLog(prog) || 'Program link error';
    gl.deleteProgram(prog);
    throw new Error(err);
  }

  const uniforms = {};
  const count = gl.getProgramParameter(prog, gl.ACTIVE_UNIFORMS);
  for (let i = 0; i < count; i++) {
    const info = gl.getActiveUniform(prog, i);
    if (info) uniforms[info.name] = gl.getUniformLocation(prog, info.name);
  }
  return { program: prog, uniforms };
}

function clamp(v, lo, hi) {
  return Math.max(lo, Math.min(hi, v));
}

function prefersReducedMotion() {
  return typeof matchMedia === 'function' && matchMedia('(prefers-reduced-motion: reduce)').matches;
}

/**
 * Create a self-contained WebGL2 renderer bound to a canvas element.
 * Returns { available: false, reason, ...noop } cleanly if WebGL2 is unavailable.
 */
export function createRenderer(canvas, options = {}) {
  const defaultCam = {
    target: options.camera?.target ? [...options.camera.target] : [0, 12, 0],
    distance: options.camera?.distance ?? 380,
    yaw: options.camera?.yaw ?? 0.68,
    pitch: options.camera?.pitch ?? 0.44,
    fov: options.camera?.fov ?? (42 * Math.PI) / 180,
    near: options.camera?.near ?? 1.0,
    far: options.camera?.far ?? 4000,
    minDistance: options.camera?.minDistance ?? 35,
    maxDistance: options.camera?.maxDistance ?? 1600,
  };

  const gl = canvas?.getContext?.('webgl2', {
    antialias: true,
    alpha: false,
    depth: true,
    powerPreference: 'high-performance',
  });

  if (!gl) {
    const reason = 'WebGL2 is unavailable in this browser or graphics context. Enable hardware acceleration or use a WebGL2-capable browser to view the 3D scene.';
    return {
      available: false,
      reason,
      setScene() { return { parts: 0, triangles: 0, vertices: 0 }; },
      setTheme() {},
      getTheme() { return 'day'; },
      setAutoRotate() {},
      getAutoRotate() { return false; },
      setCamera() {},
      getCamera() { return { ...defaultCam, target: [...defaultCam.target] }; },
      resetView() {},
      resize() {},
      render() {},
      dispose() {},
    };
  }

  const skyProg = compileProgram(gl, SKY_VS, SKY_FS);
  const meshProg = compileProgram(gl, MESH_VS, MESH_FS);
  const skyVao = gl.createVertexArray();

  // 1x1 white fallback texture for untextured Parts
  const whiteTex = gl.createTexture();
  gl.bindTexture(gl.TEXTURE_2D, whiteTex);
  gl.texImage2D(
    gl.TEXTURE_2D, 0, gl.RGBA8, 1, 1, 0, gl.RGBA, gl.UNSIGNED_BYTE,
    new Uint8Array([255, 255, 255, 255]),
  );
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.NEAREST);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.NEAREST);
  gl.bindTexture(gl.TEXTURE_2D, null);

  let theme = options.theme === 'dusk' ? 'dusk' : 'day';
  let autoRotate = Boolean(options.autoRotate) && !prefersReducedMotion();
  let emissiveInverted = options.emissiveMode === 'inverted' ? 1.0 : 0.0;
  let disposed = false;
  let contextLost = false;
  let rafId = 0;
  let lastTime = 0;

  const cam = { ...defaultCam, target: [...defaultCam.target] };
  let drawList = [];
  let uploadedTextures = new Map();
  let stats = { parts: 0, triangles: 0, vertices: 0 };

  function uploadTexture(tex) {
    if (!tex || !tex.data || !tex.width || !tex.height) return whiteTex;
    const cached = uploadedTextures.get(tex);
    if (cached) return cached;
    const handle = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, handle);
    gl.pixelStorei(gl.UNPACK_ALIGNMENT, 1);
    gl.texImage2D(
      gl.TEXTURE_2D, 0, gl.RGBA8, tex.width, tex.height, 0,
      gl.RGBA, gl.UNSIGNED_BYTE, tex.data,
    );
    gl.generateMipmap(gl.TEXTURE_2D);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.REPEAT);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.REPEAT);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
    gl.bindTexture(gl.TEXTURE_2D, null);
    uploadedTextures.set(tex, handle);
    return handle;
  }

  function clearSceneResources() {
    for (const item of drawList) {
      gl.deleteVertexArray(item.vao);
      for (const b of item.buffers) gl.deleteBuffer(b);
    }
    drawList = [];
    for (const tex of uploadedTextures.values()) {
      gl.deleteTexture(tex);
    }
    uploadedTextures.clear();
  }

  function makeBuffer(target, data) {
    const buf = gl.createBuffer();
    gl.bindBuffer(target, buf);
    gl.bufferData(target, data, gl.STATIC_DRAW);
    return buf;
  }

  function setScene(items = []) {
    if (disposed || contextLost) return stats;
    clearSceneResources();

    let totalTris = 0;
    let totalVerts = 0;
    let partsCount = 0;

    for (const entry of items) {
      if (!entry || !entry.part) continue;
      const part = entry.part;
      const { positions, normals, uvs, colors, indices } = part;
      if (!positions || !indices || indices.length === 0) continue;

      const vertCount = positions.length / 3;
      const safeNormals = normals && normals.length === positions.length
        ? normals
        : new Float32Array(positions.length);
      const safeUvs = uvs && uvs.length === vertCount * 2
        ? uvs
        : new Float32Array(vertCount * 2);
      const safeColors = colors && colors.length === vertCount * 4
        ? colors
        : (() => {
            const c = new Float32Array(vertCount * 4);
            for (let i = 0; i < vertCount; i++) {
              c[i * 4] = 0.85; c[i * 4 + 1] = 0.85; c[i * 4 + 2] = 0.85; c[i * 4 + 3] = 0;
            }
            return c;
          })();

      const vao = gl.createVertexArray();
      gl.bindVertexArray(vao);

      const posBuf = makeBuffer(gl.ARRAY_BUFFER, positions);
      gl.enableVertexAttribArray(0);
      gl.vertexAttribPointer(0, 3, gl.FLOAT, false, 0, 0);

      const nrmBuf = makeBuffer(gl.ARRAY_BUFFER, safeNormals);
      gl.enableVertexAttribArray(1);
      gl.vertexAttribPointer(1, 3, gl.FLOAT, false, 0, 0);

      const uvBuf = makeBuffer(gl.ARRAY_BUFFER, safeUvs);
      gl.enableVertexAttribArray(2);
      gl.vertexAttribPointer(2, 2, gl.FLOAT, false, 0, 0);

      const colBuf = makeBuffer(gl.ARRAY_BUFFER, safeColors);
      gl.enableVertexAttribArray(3);
      gl.vertexAttribPointer(3, 4, gl.FLOAT, false, 0, 0);

      const idxData = indices instanceof Uint32Array ? indices : new Uint32Array(indices);
      const idxBuf = makeBuffer(gl.ELEMENT_ARRAY_BUFFER, idxData);

      gl.bindVertexArray(null);
      gl.bindBuffer(gl.ARRAY_BUFFER, null);
      gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, null);

      const texHandle = uploadTexture(entry.texture);
      drawList.push({
        vao,
        buffers: [posBuf, nrmBuf, uvBuf, colBuf, idxBuf],
        count: idxData.length,
        texture: texHandle,
      });

      partsCount++;
      totalTris += Math.floor(idxData.length / 3);
      totalVerts += vertCount;
    }

    stats = { parts: partsCount, triangles: totalTris, vertices: totalVerts };
    scheduleRender();
    return { ...stats };
  }

  function resize() {
    if (disposed || contextLost) return;
    const dpr = Math.min(2, window.devicePixelRatio || 1);
    const cssW = Math.max(1, canvas.clientWidth || canvas.width || 800);
    const cssH = Math.max(1, canvas.clientHeight || canvas.height || 600);
    const w = Math.round(cssW * dpr);
    const h = Math.round(cssH * dpr);
    if (canvas.width !== w || canvas.height !== h) {
      canvas.width = w;
      canvas.height = h;
    }
    gl.viewport(0, 0, w, h);
  }

  function eyePosition() {
    const cp = Math.cos(cam.pitch);
    const sp = Math.sin(cam.pitch);
    const cy = Math.cos(cam.yaw);
    const sy = Math.sin(cam.yaw);
    return [
      cam.target[0] + cam.distance * cp * sy,
      cam.target[1] + cam.distance * sp,
      cam.target[2] + cam.distance * cp * cy,
    ];
  }

  function render() {
    if (disposed || contextLost) return;
    resize();

    const w = canvas.width || 1;
    const h = canvas.height || 1;
    const aspect = w / h;
    const light = LIGHTING[theme];
    const eye = eyePosition();
    const proj = perspective(cam.fov, aspect, cam.near, cam.far);
    const view = lookAt(eye, cam.target, [0, 1, 0]);
    const mvp = mulMat4(proj, view);

    gl.clearDepth(1.0);
    gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);

    // 1. Sky gradient backdrop
    gl.disable(gl.DEPTH_TEST);
    gl.depthMask(false);
    gl.disable(gl.CULL_FACE);
    gl.useProgram(skyProg.program);
    gl.uniform3fv(skyProg.uniforms.u_zenith, light.zenith);
    gl.uniform3fv(skyProg.uniforms.u_horizon, light.horizon);
    gl.uniform3fv(skyProg.uniforms.u_ground, light.ground);
    gl.bindVertexArray(skyVao);
    gl.drawArrays(gl.TRIANGLES, 0, 3);
    gl.bindVertexArray(null);

    // 2. 3D scene geometry
    gl.enable(gl.DEPTH_TEST);
    gl.depthFunc(gl.LEQUAL);
    gl.depthMask(true);
    gl.enable(gl.CULL_FACE);
    gl.cullFace(gl.BACK);

    gl.useProgram(meshProg.program);
    const u = meshProg.uniforms;
    gl.uniformMatrix4fv(u.u_mvp, false, mvp);
    gl.uniform3fv(u.u_camPos, eye);
    gl.uniform3fv(u.u_sunDir, light.sunDir);
    gl.uniform3fv(u.u_sunColor, light.sunColor);
    gl.uniform3fv(u.u_fillDir, light.fillDir);
    gl.uniform3fv(u.u_fillColor, light.fillColor);
    gl.uniform3fv(u.u_skyColor, light.skyColor);
    gl.uniform3fv(u.u_groundColor, light.groundColor);
    gl.uniform3fv(u.u_fogColor, light.fogColor);
    gl.uniform2fv(u.u_fogRange, light.fogRange);
    gl.uniform3fv(u.u_emissiveColor, light.emissiveColor);
    gl.uniform1f(u.u_emissiveStrength, light.emissiveStrength);
    gl.uniform1f(u.u_emissiveInverted, emissiveInverted);
    gl.uniform1i(u.u_tex, 0);

    gl.activeTexture(gl.TEXTURE0);
    let boundTex = null;
    for (let i = 0; i < drawList.length; i++) {
      const item = drawList[i];
      if (item.texture !== boundTex) {
        gl.bindTexture(gl.TEXTURE_2D, item.texture);
        boundTex = item.texture;
      }
      gl.bindVertexArray(item.vao);
      gl.drawElements(gl.TRIANGLES, item.count, gl.UNSIGNED_INT, 0);
    }
    gl.bindVertexArray(null);
  }

  function frame(now) {
    rafId = 0;
    if (disposed || contextLost) return;
    if (autoRotate) {
      const dt = lastTime ? Math.min(0.05, (now - lastTime) / 1000) : 0;
      cam.yaw = (cam.yaw + dt * 0.14) % (Math.PI * 2);
      lastTime = now;
    } else {
      lastTime = 0;
    }
    render();
    if (autoRotate && !disposed) {
      rafId = requestAnimationFrame(frame);
    }
  }

  function scheduleRender() {
    if (disposed || contextLost || rafId) return;
    rafId = requestAnimationFrame(frame);
  }

  // Orbit, pan, zoom, and keyboard controls
  const abort = new AbortController();
  const { signal } = abort;
  const pointers = new Map();
  let pinchDist = 0;

  function panBy(dx, dy) {
    const scale = cam.distance * 0.0014;
    const cy = Math.cos(cam.yaw);
    const sy = Math.sin(cam.yaw);
    // Screen right is (cy, 0, -sy), screen forward on ground is (-sy, 0, -cy)
    cam.target[0] -= (dx * cy + dy * sy) * scale;
    cam.target[2] -= (-dx * sy + dy * cy) * scale;
  }

  function onPointerDown(e) {
    canvas.setPointerCapture?.(e.pointerId);
    pointers.set(e.pointerId, { x: e.clientX, y: e.clientY, button: e.button });
    if (pointers.size === 2) {
      const [a, b] = [...pointers.values()];
      pinchDist = Math.hypot(a.x - b.x, a.y - b.y);
    }
  }

  function onPointerMove(e) {
    const prev = pointers.get(e.pointerId);
    if (!prev) return;
    const dx = e.clientX - prev.x;
    const dy = e.clientY - prev.y;
    prev.x = e.clientX;
    prev.y = e.clientY;

    if (pointers.size === 2) {
      const [a, b] = [...pointers.values()];
      const dist = Math.hypot(a.x - b.x, a.y - b.y);
      if (pinchDist > 1 && dist > 1) {
        cam.distance = clamp(cam.distance * (pinchDist / dist), cam.minDistance, cam.maxDistance);
      }
      pinchDist = dist;
    } else if (prev.button === 2 || e.shiftKey) {
      panBy(dx, dy);
    } else {
      cam.yaw -= dx * 0.0065;
      cam.pitch = clamp(cam.pitch + dy * 0.0055, 0.07, Math.PI * 0.48);
    }
    scheduleRender();
  }

  function onPointerUp(e) {
    pointers.delete(e.pointerId);
    if (pointers.size < 2) pinchDist = 0;
  }

  function onWheel(e) {
    e.preventDefault();
    const factor = Math.exp(e.deltaY * (e.deltaMode ? 0.025 : 0.0012));
    cam.distance = clamp(cam.distance * factor, cam.minDistance, cam.maxDistance);
    scheduleRender();
  }

  function onKeyDown(e) {
    if (e.metaKey || e.ctrlKey || e.altKey) return;
    let handled = true;
    if (e.key === 'ArrowLeft') cam.yaw -= 0.12;
    else if (e.key === 'ArrowRight') cam.yaw += 0.12;
    else if (e.key === 'ArrowUp') cam.pitch = clamp(cam.pitch + 0.08, 0.07, Math.PI * 0.48);
    else if (e.key === 'ArrowDown') cam.pitch = clamp(cam.pitch - 0.08, 0.07, Math.PI * 0.48);
    else if (e.key === '+' || e.key === '=') cam.distance = clamp(cam.distance * 0.85, cam.minDistance, cam.maxDistance);
    else if (e.key === '-') cam.distance = clamp(cam.distance * 1.18, cam.minDistance, cam.maxDistance);
    else if (e.key === 'r' || e.key === 'R') resetView();
    else handled = false;
    if (handled) {
      e.preventDefault();
      scheduleRender();
    }
  }

  canvas.addEventListener('contextmenu', (e) => e.preventDefault(), { signal });
  canvas.addEventListener('pointerdown', onPointerDown, { signal });
  canvas.addEventListener('pointermove', onPointerMove, { signal });
  canvas.addEventListener('pointerup', onPointerUp, { signal });
  canvas.addEventListener('pointercancel', onPointerUp, { signal });
  canvas.addEventListener('wheel', onWheel, { passive: false, signal });
  canvas.addEventListener('keydown', onKeyDown, { signal });
  canvas.addEventListener('webglcontextlost', (e) => {
    e.preventDefault();
    contextLost = true;
    if (rafId) { cancelAnimationFrame(rafId); rafId = 0; }
  }, { signal });
  canvas.addEventListener('webglcontextrestored', () => {
    contextLost = false;
    scheduleRender();
  }, { signal });

  let ro = null;
  if (typeof ResizeObserver === 'function') {
    ro = new ResizeObserver(() => scheduleRender());
    ro.observe(canvas);
  } else {
    window.addEventListener('resize', () => scheduleRender(), { signal });
  }

  function setTheme(next) {
    theme = next === 'dusk' ? 'dusk' : 'day';
    scheduleRender();
  }

  function setAutoRotate(enabled) {
    autoRotate = Boolean(enabled);
    lastTime = 0;
    scheduleRender();
  }

  function setCamera(next = {}) {
    if (next.target) cam.target = [...next.target];
    if (Number.isFinite(next.distance)) cam.distance = clamp(next.distance, cam.minDistance, cam.maxDistance);
    if (Number.isFinite(next.yaw)) cam.yaw = next.yaw;
    if (Number.isFinite(next.pitch)) cam.pitch = clamp(next.pitch, 0.07, Math.PI * 0.48);
    scheduleRender();
  }

  function resetView() {
    cam.target = [...defaultCam.target];
    cam.distance = defaultCam.distance;
    cam.yaw = defaultCam.yaw;
    cam.pitch = defaultCam.pitch;
    scheduleRender();
  }

  function setEmissiveMode(mode) {
    emissiveInverted = mode === 'inverted' ? 1.0 : 0.0;
    scheduleRender();
  }

  function dispose() {
    if (disposed) return;
    disposed = true;
    if (rafId) { cancelAnimationFrame(rafId); rafId = 0; }
    abort.abort();
    ro?.disconnect();
    clearSceneResources();
    gl.deleteVertexArray(skyVao);
    gl.deleteTexture(whiteTex);
    gl.deleteProgram(skyProg.program);
    gl.deleteProgram(meshProg.program);
    gl.getExtension('WEBGL_lose_context')?.loseContext();
  }

  return {
    available: true,
    reason: null,
    setScene,
    setTheme,
    getTheme: () => theme,
    setAutoRotate,
    getAutoRotate: () => autoRotate,
    setCamera,
    getCamera: () => ({ ...cam, target: [...cam.target] }),
    setEmissiveMode,
    resetView,
    resize,
    render,
    dispose,
  };
}
