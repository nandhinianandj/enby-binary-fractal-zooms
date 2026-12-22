# Procedural Sharpness and Spatial Camera Upgrade (ASD-STE100 Reference)

**Document Version:** 1.0  
**Release:** `v2.6.0`  
**Applicable Files:**
- [index.html](file:///mnt/data/playspace/landscapes_fractal_vs_Not/index.html) (production endpoint `/`)
- [morphogenesis_fractals_aperiodicity_natural_order.html](file:///mnt/data/playspace/landscapes_fractal_vs_Not/morphogenesis_fractals_aperiodicity_natural_order.html) (development endpoint `/dev`)
- [package.json](file:///mnt/data/playspace/landscapes_fractal_vs_Not/package.json)

---

## 1. Purpose and Scope

This document explains how the Morphogenesis WebGL engine keeps procedural visuals sharp during zoom and pan operations. It covers:

1. The separation of **timeline travel** (`uZoomZ`) from **spatial camera zoom** (`uViewZoom`).
2. The universal **pointer-anchored camera equation** and **zero-drift interpolation**.
3. The conversion from **fixed world-space widths** to **screen-pixel-accurate widths** across all three stages.
4. The **raymarch precision**, **ambient occlusion**, and **specular lighting** upgrades for 3D fractals.
5. The **zoom-adaptive noise octave** and **dynamic Sierpinski recursion** upgrades.
6. The **verification procedure**, **GPU cost**, and **known tradeoffs**.

> **Scope note:** This document describes the combined sharpness architecture shipped across `v2.5.0`, `v2.5.1`, and `v2.6.0`.

---

## 2. Core Problem: Why Procedural Shaders Look Blurry

A procedural shader computes every pixel mathematically. It does not enlarge a stored bitmap. However, a procedural image still looks blurry when edge transitions are defined in **world units** instead of **screen pixels**.

### 2.1 How `smoothstep()` Controls Edge Sharpness

In GLSL, `smoothstep(edge0, edge1, d)` returns a smooth value from `0.0` to `1.0` as the signed distance `d` crosses between `edge0` and `edge1`.

- If `|edge1 - edge0|` is small (about `1` to `2.5` screen pixels), the edge is sharp and free of jagged stair-stepping.
- If `|edge1 - edge0|` is a fixed world constant (for example `0.04`), zooming in multiplies the pixel width of that transition by `uViewZoom`.

**Example:**

| Camera Zoom (`uViewZoom`) | Fixed World Band (`0.04`) on 1080 px Height | Pixel-Scaled Band (`1.2 * px`) on 1080 px Height |
|---|---|---|
| `1×` | ~43 px transition (very soft) | 1.2 px transition (sharp) |
| `4×` | ~172 px transition (severe blur) | 1.2 px transition (sharp) |
| `16×` | ~690 px transition (unusable smear) | 1.2 px transition (sharp) |

### 2.2 Three Additional Causes of Perceived Blur

1. **Coarse raymarch tolerances:** A fixed hit threshold (`h < 0.0018`) stops rays before they reach sharp 3D fractal creases. A fixed normal epsilon (`e = 0.002`) averages surface slopes over a wide patch and rounds off edges.
2. **Low detail ceilings:** Fixed iteration limits (`8` for 2D Sierpinski, `6` octaves for `fbm`) stop creating new detail once the camera zooms past the smallest feature.
3. **Wide crossfades and flat shading:** Long opacity blends (for example `blend3D` over `16` Z-units) show two images at once. Missing ambient occlusion makes recessed fractal tunnels blend into surrounding walls.

---

## 3. Coordinate Pipeline and Universal Camera Model

### 3.1 From Screen Pixel to World Coordinate

```mermaid
flowchart LR
    A["CSS Pointer / Viewport\n(clientX, clientY)"] --> B["Device Pixel Canvas\n(dpr = min(devicePixelRatio, 2))"]
    B --> C["Normalized Screen UV\nuv = (gl_FragCoord.xy - 0.5 * uRes) / min(uRes.x, uRes.y)"]
    C --> D["Universal Camera Space\nviewUv = uv / uViewZoom + uPan * 0.5"]
    D --> E["Stage-Local Coordinates\n(p2, rd, crowdUV, np, lp, ap, coast p)"]
```

### 3.2 Definition of One Screen Pixel in World Units

For any scene whose local coordinate scale is `sceneScale`:

```glsl
float minRes = max(min(uRes.x, uRes.y), 1.0);
float px = sceneScale / max(minRes * max(uViewZoom, 0.01), 1.0);
```

- When the scene multiplies coordinates by an extra frequency factor `freq` (for example `capAP = ap * 4.8`), the local pixel width is `px * freq`.
- Most edge widths use `max(k * localPx, floorValue)`:
  - `k` controls visual thickness in screen pixels (typically `1.2` to `2.5`).
  - `floorValue` prevents thin features from dropping below sub-pixel visibility and flickering when zoomed out.

### 3.3 Pointer-Anchored Zoom (Zero-Drift Algebra)

All stages share one camera equation:

```text
worldUV = uv / viewZoom + 0.5 * pan
```

To zoom from `oldZ` to `newZ` while keeping the point under pointer `uv` stationary:

```text
uv / oldZ + 0.5 * panOld = uv / newZ + 0.5 * panNew
panNew = panOld + 2.0 * uv * (1/oldZ - 1/newZ)
```

In JavaScript:

```js
function zoomAtPointer(newTargetZoom, clientX, clientY) {
    const oldZ = state.targetViewZoom;
    const clampedZ = Math.max(MIN_VIEW_ZOOM, Math.min(MAX_VIEW_ZOOM, newTargetZoom));
    if (Math.abs(clampedZ - oldZ) < 1e-6) return;
    const uv = pointerToUV(clientX, clientY);
    const dInv = (1.0 / oldZ) - (1.0 / clampedZ);
    state.targetPanX += 2.0 * uv.x * dInv;
    state.targetPanY += 2.0 * uv.y * dInv;
    state.targetViewZoom = clampedZ;
    syncPanResetVisibility();
}
```

### 3.4 Zero-Drift Frame Interpolation

If `viewZoom` and `pan` ease with different curves, the anchored point drifts during the animation. The render loop avoids this by interpolating **inverse zoom (`1 / viewZoom`)** and **`pan`** linearly with the **same factor `camK`**:

```js
const camK = Math.min(1.0, dt * 12.0);
const invCur = 1.0 / state.viewZoom;
const invTgt = 1.0 / state.targetViewZoom;
state.viewZoom = 1.0 / (invCur + (invTgt - invCur) * camK);
state.panX += (state.targetPanX - state.panX) * camK;
state.panY += (state.targetPanY - state.panY) * camK;
```

**Proof:** For any interpolation fraction `s ∈ [0, 1]`:

```text
uv * (inv0 + s*(inv1 - inv0)) + 0.5 * (pan0 + s*2*uv*(inv0 - inv1))
= uv * inv0 + 0.5 * pan0
```

The `s` terms cancel identically on every intermediate frame.

### 3.5 One-to-One Sticky Pixel Drag

When the pointer moves by `(dxPx, dyPx)` CSS pixels:

```js
const minDim = Math.max(1, Math.min(window.innerWidth, window.innerHeight));
state.targetPanX -= (2.0 * dxPx / minDim) / state.targetViewZoom;
state.targetPanY += (2.0 * dyPx / minDim) / state.targetViewZoom;
```

- WebGL `+Y` points up while CSS `+Y` points down. That is why `targetPanX` subtracts and `targetPanY` adds.
- The grabbed feature stays under the pointer at every zoom level from `0.5×` to `64×`.

---

## 4. Stage-by-Stage Technical Breakdown

### 4.1 Global Noise Helper: Zoom-Adaptive `fbm()`

| Parameter | Before | After | Reason |
|---|---|---|---|
| Octave count | Fixed `6` | `6.0 + clamp(log2(max(uViewZoom, 1.0)) * 0.65, 0.0, 2.0)` (up to `8`) | Keeps default `1×` frame cost identical while fading in octaves 7 and 8 smoothly as you zoom in |

The loop uses a constant upper bound (`for (int i = 0; i < 8; i++)`) and an early `break` when weight `w <= 0.001`. This is valid in WebGL 1 (GLSL ES 1.00).

---

### 4.2 Stage I — 2D Sierpinski & River Overlay (`Z = 0..35`)

| Feature | Before | After | Effect |
|---|---|---|---|
| Max recursion depth | `8` iterations | Up to `14` iterations (adds `log2(uViewZoom) * 1.4` once `baseIter > 0.5`) | Reveals new triangular subdivisions as you zoom in; keeps `N = 0` triangle solid |
| Filled interior AA | `smoothstep(0.006 * scale2D, -0.006 * scale2D, d2)` | `smoothstep(1.25 * px, -1.25 * px, d2)` | Reduces ~13 px blur to ~2.5 px crisp AA |
| Edge highlight | `smoothstep(0.022 * scale2D, 0.0, abs(d2))` | `smoothstep(2.2 * px, 0.0, abs(d2))` | Replaces wide soft glow with a thin luminous edge |
| Outer glow falloff | `exp(-9.0 * d / scale2D)` | `exp(-14.0 * d / scale2D)` | Keeps glow tighter around edges and out of carved holes |
| River line width & AA | Fixed `rw = 0.013`, AA `0.012` | `rw = max(1.8 * px, 0.013 / max(uViewZoom, 1.0))`, `riverAA = max(1.5 * px, 0.0005 * scale2D)` | Stops lines from inflating into blurry tubes during zoom |
| 2D → 3D crossfade | `smoothstep(28.0, 44.0, z)` | `smoothstep(30.0, 38.0, z)` | Halves the double-exposure overlap window |

---

### 4.3 Stage I — 3D Raymarched Fractals (`Z = 28..178`)

Applies to `deSierpinskiPyramid`, `deMengerSponge`, `deMandelbulb`, and the facet terrace plane.

| Parameter | Before | After | Effect |
|---|---|---|---|
| Ray direction | `uv` with orbit `uPan` | `viewUv3D = uv / uViewZoom + uPan * 0.5` with `focalLen = 1.35` | Keeps pointer-anchored zoom and 2D pan consistent with all other stages |
| Raymarch steps | `64` (then `96`) | `112` | Resolves deeper tunnels and tighter silhouettes |
| Hit threshold `hitEps` | Fixed `0.0018` | `max(1.5e-5, t * pxAng * 1.0)` | Stops ray within ~1 pixel angular width of the surface |
| Normal epsilon `normEps` | Fixed `0.002` | `max(2e-5, t * pxAng * 0.85)` | Samples closer points to preserve crisp creases |
| Pyramid iterations | `8` | `10` | Adds finer recursive tetrahedral facets |
| Menger iterations | `5` | `6` | Adds another level of cubic cross-tunnels |
| Mandelbulb iterations | `7` | `8` | Sharpens fine bulb filaments |
| Ambient occlusion | None | 3-sample SDF AO along normal `n` (`aoBase`, `2.5×`, `5.0×`) | Darkens crevices and cavities for clear 3D separation |
| Specular highlight | None | Blinn-Phong `pow(max(dot(n, hVec), 0.0), 32.0) * 0.28 * ao` | Defines sharp flat facets where surfaces face light |
| Terrace seam width | Fixed `0.08` | `clamp(pxAng * t * 18.0, 0.004, 0.06)` | Keeps terrace grid lines thin during zoom |

#### How the 3-Sample SDF Ambient Occlusion Works

At surface point `pos` with unit normal `n`:

1. Set `aoBase = max(0.008, t * 0.03)`.
2. For each step distance `d ∈ {aoBase, 2.5 * aoBase, 5.0 * aoBase}`:
   - Evaluate `sdfDist = mapStage1(pos + n * d, z, aoDummy)`.
   - If the point is in open space, `sdfDist ≈ d`, so `d - sdfDist ≈ 0` (no occlusion).
   - If nearby geometry curves inward toward `pos + n * d`, `sdfDist < d`, so `(d - sdfDist) / d` measures occlusion between `0` and `1`.
3. Subtract weighted contributions (`0.42`, `0.24`, `0.14`) from `1.0` and clamp to `[0.22, 1.0]`.

This requires only `3` extra SDF evaluations per hit pixel (none for sky/miss pixels).

---

### 4.4 Stage II — Einstein Hat Vector Canvas (`Z = 168..582`)

`hatCanvas` uses the HTML5 2D vector API (`moveTo` / `lineTo` / `fill` / `stroke`), scaled by `dpr = Math.min(window.devicePixelRatio || 1, 2)`.

- `zoomFactor` multiplies directly by `state.viewZoom`. Every polygon edge is re-rasterized at native vector sharpness.
- Screen center applies both axes using the universal `0.5` factor:
  ```js
  const cxScreen = w * 0.5 - state.panX * minDim * 0.5 * state.viewZoom;
  const cyScreen = h * (0.5 + 0.07 * wStd3D + 0.05 * wCity) + state.panY * minDim * 0.5 * state.viewZoom;
  ```
- Culling margin scales dynamically (`cullPad = Math.max(220, zoomFactor * 2.5)`) so zoomed-in tiles never disappear before leaving the viewport.

---

### 4.5 Stage III — Crowd and Prelude Leaders (`Z = 668..830`)

`crowdPx = crowdScale / max(min(uRes.x, uRes.y) * max(uViewZoom, 0.01), 1.0)`

| Feature | Before | After |
|---|---|---|
| Shoulders alpha | `smoothstep(0.0, -0.04, dShoulders)` | `smoothstep(aa, -aa, dShoulders)` where `aa = max(1.2 * crowdPx, 0.0015)` |
| Torso alpha | `smoothstep(0.0, -0.05, dTorso)` | `smoothstep(aa, -aa, dTorso)` |
| Collar line | Fixed `0.03` | `max(2.0 * crowdPx, 0.014)` |
| Ears & nose | Hard `if (d < 0.0)` (jagged) | Anti-aliased `smoothstep(aa, -aa, d)` |
| Head contour | Hard `if (dHead < 0.0)` (jagged) | Anti-aliased `smoothstep(aa, -aa, dHead)` |

**Development-only callsite:** In [morphogenesis_fractals_aperiodicity_natural_order.html](file:///mnt/data/playspace/landscapes_fractal_vs_Not/morphogenesis_fractals_aperiodicity_natural_order.html), `evalPreludeLeader(world, position, leaderPx)` receives:

```glsl
float leaderPx = 1.0 / max(min(uRes.x, uRes.y) * cameraScale * max(uViewZoom, 0.01), 1.0);
```

This passes accurate pixel width into `evalPersonLayer()` for `leftLeader`, `rightLeader`, and `centerLeader`.

---

### 4.6 Stage III — Cerebral Cortex Reveal (`Z = 785..830`)

| Feature | Before | After |
|---|---|---|
| Skull aperture mask | `smoothstep(1.02, 0.74, r)` (28% fade) | `smoothstep(1.00, 0.88, r)` (12% fade) |
| Longitudinal fissure | `0.050` | `0.036` |
| Sylvian lateral sulcus | `0.040` | `0.028` |
| Relief finite-diff offset | Fixed `0.035` | `0.035 / sqrt(max(uViewZoom, 1.0))` |
| Relief gain | Fixed `9.0` | `9.0 * sqrt(max(uViewZoom, 1.0))` |

---

### 4.7 Stage III — Brain Neural Network (`Z = 822..900`)

`nPx = nScale / max(min(uRes.x, uRes.y) * max(uViewZoom, 0.01), 1.0)`

Each sub-layer multiplies `nPx` by its local coordinate frequency factor:

| Feature | Coord Factor | Before | After |
|---|---|---|---|
| Dendrite edge | `1.0` | `0.006` | `dAA = max(1.4 * nPx, 0.0012)` |
| Dendrite rim highlight | `1.0` | `0.010 .. 0.001` | `dAA * 1.8 .. dAA * 0.15` |
| Soma & nucleus AA | `0.30` | `somaR * 0.55` (45% fade) | `somaAA = max(1.5 * nPx * 0.30, 0.003)` |
| Myelinated axon | `0.16` | `0.006` | `max(1.5 * nPx * 0.16, 0.0015)` |
| Synaptic bouton | `1.15` | `0.10` | `max(2.5 * nPx * 1.15, 0.045)` |

---

### 4.8 Stage III — Bronchial Lungs (`Z = 900..972`)

`lungPx = zoomScale / max(min(uRes.x, uRes.y) * max(uViewZoom, 0.01), 1.0)`

| Feature | Before | After |
|---|---|---|
| Lung lobe mask | `smoothstep(0.46, 0.38, lobeD)` (`0.08` wide) | `lungAA = max(2.0 * lungPx, 0.006)` around `0.42` |
| Interlobar fissure line | `0.012` | `max(1.8 * lungPx, 0.004)` |
| Interlobar fissure shadow | `0.030` | `max(4.5 * lungPx, 0.010)` |
| Trachea edge | `0.006` | `max(1.8 * lungPx, 0.0018)` |
| Main bronchi edge | `0.005` | `max(1.8 * lungPx, 0.0016)` |
| Bronchial tree, arteries, veins | `0.006` / `0.005` | `brAA = max(1.5 * lungPx, 0.0012)` |

---

### 4.9 Stage III — Pulmonary Alveoli (`Z = 965..1025`)

`alvPx = aScale / max(min(uRes.x, uRes.y) * max(uViewZoom, 0.01), 1.0)`

| Feature | Coord Factor | Before | After |
|---|---|---|---|
| Septal rim | `1.0` | `0.030 .. 0.006` | `max(4.0 * alvPx, 0.014) .. max(1.0 * alvPx, 0.002)` |
| Voronoi capillary mesh | `4.8` | `0.055` | `capAA = max(2.2 * alvPx * 4.8, 0.012)` |
| Pores of Kohn rim | `1.0` | `0.012` | `max(2.0 * alvPx, 0.003)` |

---

### 4.10 Stage III — Coastline, Isolines, Koch Overlay & Dev Reference Line (`Z = 570..718`)

| Feature | Before | After |
|---|---|---|
| Slope sample step `e` | `0.02 * max(zoomScale, 0.02)` | `0.02 * max(zoomScale / max(uViewZoom, 1.0), 0.005)` |
| Bathymetric contour `iso` | Fixed `0.025` | `isoAA = max(0.008, 0.025 / sqrt(max(uViewZoom, 1.0)))` |
| Secondary contour `iso2` | Fixed `0.012` | `isoAA * 0.5` |
| Koch outline | Fixed `0.025` | `max(2.0 * kPx, 0.004)` where `kPx = 2.8 / max(minRes * uViewZoom, 1.0)` |
| Koch fill | `smoothstep(0.012, -0.012, kd)` | `smoothstep(max(1.5 * kPx, 0.002), -max(1.5 * kPx, 0.002), kd - 0.012)` |
| Dev `referenceLine` | Fixed `0.008` | `max(0.008 / max(uViewZoom, 1.0), 0.0015)` |

---

## 5. Verification Procedure

To verify both endpoints quickly without waiting for software-rendered full-page screenshots:

1. Start `server.js` on a free local port.
2. Open `/` and `/dev` in headless Chromium (`--use-gl=angle --use-angle=swiftshader --no-sandbox`) at `640×360`.
3. Assert `gl.getProgramParameter(prog, gl.LINK_STATUS) === true` and zero console or page errors.
4. For each zone (`Sierp2D`, `Menger3D`, `Plane`, `Coast`, `Cortex`, `Brain`, `Lungs`, `Alveoli`), set `uViewZoom = 4.0`, draw the fullscreen quad, and call `gl.readPixels()` on a `16×16` center block.
5. Assert RGB sum `> 0` and `gl.getError() === 0`.

**Actual bug caught by this check:** During the `v2.6.0` edit, `/dev` failed shader compilation because `evalPreludeLeader` still called `evalPersonLayer` with 5 arguments instead of 6. Updating `evalPreludeLeader` fixed compilation immediately.

**Verified results (`v2.6.0`):**
- `OK [Prod] linked=True glErr=0 | Sierp2D=10933 Menger3D=58049 Plane=49050 Coast=160924 Cortex=51493 Brain=14813 Lungs=16975 Alveoli=29514`
- `OK [Dev] linked=True glErr=0 | Sierp2D=9498 Menger3D=45197 Plane=17903 Coast=159183 Cortex=51493 Brain=22016 Lungs=15616 Alveoli=29001`

---

## 6. Performance, Precision, and Tradeoffs

1. **Stage I 3D GPU cost:** Rays may run up to `112` steps, and each surface hit executes `3` extra `mapStage1()` calls for ambient occlusion. Low-power mobile GPUs may see higher frame times in Stage I 3D.
2. **Zoom-adaptive `fbm()` cost:** Default `1×` zoom executes the original `6` octaves with zero extra ALU cost. Octaves 7 and 8 run only when `uViewZoom > 1.0`.
3. **`float32` precision ceiling:** WebGL `highp float` provides ~24 bits of mantissa precision (~7 decimal digits). Capping `uViewZoom` at `64.0` keeps coordinates well inside stable `float32` precision with no blocky shimmer.
4. **Why `sqrt(uViewZoom)` is used on relief and isolines:** Linear scaling can make high-frequency gradients noisy or cause 1-pixel flicker during motion. Square-root scaling sharpens features progressively while keeping lines visually stable.
5. **Why sub-pixel floors (`max(..., floor)`) are required:** Without a floor, lines thinner than 1 pixel skip across pixel centers and strobe during animation.

---

## 7. Glossary

| Term | Definition |
|---|---|
| **AA (Anti-Aliasing)** | Smoothing a boundary across ~1–2 screen pixels to remove jagged stair-step edges. |
| **AO (Ambient Occlusion)** | Darkening recessed creases and cavities where nearby geometry blocks ambient light. |
| **DPR (Device Pixel Ratio)** | Ratio of physical screen pixels to CSS pixels; capped at `2` in `resizeCanvases()`. |
| **fBm (Fractional Brownian Motion)** | Sum of rotated, scaled noise octaves used for organic terrain and tissue textures. |
| **Local Frequency Factor** | Multiplier applied to UV coordinates inside a sub-layer (for example `4.8` for alveoli capillaries). |
| **SDF (Signed Distance Field)** | Function returning distance to the nearest surface (negative inside, zero on boundary, positive outside). |
| **STE (Simplified Technical English)** | ASD-STE100 writing standard using short active sentences and consistent terminology. |
| **Timeline Zoom (`uZoomZ`)** | Position along the narrative morph journey (`0..1025` on Prod, `0..1155` on Dev). |
| **Spatial Zoom (`uViewZoom`)** | Camera magnification multiplier into the current visual (`0.5×..64×`), independent of `uZoomZ`. |
