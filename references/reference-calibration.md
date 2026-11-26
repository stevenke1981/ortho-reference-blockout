# Reference Calibration & View Rigging

Consistent multi-view alignment eliminates 80% of blockout rework. Calibrate 2D references before placing a single vertex.

## 1. Slicing Combined Turnaround Sheets

When front, side, back, or top views share one turnaround image:

1. **Detect background cleanly**: Estimate background color from the median of a 10–20 px outer border frame (or use the alpha channel directly when `alpha < 0.95` exists). Build a binary foreground mask from color distance (or channel contrast) followed by morphological opening (`1–2 px` radius) to remove stray speckles and hole-filling so bright eyes/specular patches inside the silhouette stay solid.
2. **Split by empty columns/rows**: Project foreground pixels onto the horizontal axis (`fg.any(axis=0)`), merge adjacent runs separated by small gaps (e.g., separated hands/props within `< 20 px`), and keep the expected number of main views.
3. **Preserve uniform padding & scale metadata**: Crop each view to its foreground bounding box plus uniform padding (`pad = 24–40 px`), and record `[x0, y0, x1, y1]` in a metadata file (`views.json`). Never tight-crop each panel to arbitrary pixel bounds and then treat all crops as identical height without rescaling.

## 2. Canonical Coordinate Frame & Two-Landmark Mapping

Designate the **Front** view as the canonical coordinate system:

- **World scale**: `m_per_px = target_height_m / (y_bot - y_top)` measured between two unambiguous vertical landmarks (e.g., crown-to-sole for a full character, crown-to-chin/neck-cut for a bust, or bottom-datum to top-housing for a product).
- **Midline (`x_mid`)**: Measure as the robust median of `(left_edge(y) + right_edge(y)) / 2` across symmetric upper/core rows rather than trusting the image center pixel.
- **Mapping Side & Back views**: Even on studio sheets, characters or props often shift slightly in scale or baseline between panels. Fit a linear vertical map per view using two shared landmarks:
  - **Side views**: Crown (`top`) + Chin (`menton`) or Ground (`bot`). Compute `scale_v = (front_chin - front_top) / (side_chin - side_top)`.
  - **Back view**: Front-side landmarks (chin, mouth, nose) are occluded from behind. Use **Crown + Ear-Bottom** (or Crown + Shoulder/Heel) instead: `scale_back = (front_ear_bot - front_top) / (back_ear_bot - back_top)`.
  - **Sample mapping**: `y_view = top_v + (y_canonical - front_top) / scale_v`.
- **Reconciling Left & Right profiles**: Mirror `side_r` horizontally to face the same direction as `side_l`, scale both to canonical rows, average clean shared contours, and measure `mean(|scale_l - scale_r|)` plus contour delta. Flag asymmetries or inconsistent AI-generated features explicitly rather than silently averaging incompatible silhouettes.

## 3. Sub-Pixel Silhouette Edge Extraction

Binary masks quantize edges to integer pixels. On near-vertical sides (temples, legs, cylinders, housings), 1-pixel staircase steps translate directly into horizontal shading ripples along a lofted mesh.

To recover sub-pixel edges from anti-aliased renders/drawings:

1. Find the outer binary mask edge `(l, r)` on row `y`.
2. Sample a narrow window (`±3 px`) across the edge in a high-contrast color channel (luminance or skin/object contrast against background).
3. Compute fractional foreground coverage `c = clip((val - bg_val) / (inside_val - bg_val), 0, 1)` and sum coverage across the border window (`L = (l + win) - sum(c_left)`).
4. Smooth the resulting 1D profile lightly (`sigma ~ 0.7–1.5 px`) away from sharp corners (chin-to-throat, stepped rims) so crisp structural breaks remain sharp.

## 4. Protrusion Stripping Before Hull Lofting

Appended features—ears, eyelashes, hair locks, ponytails, capes, side handles, or antennas—stick out past the primary body or chassis silhouette. Leaving them inside the primary contour array inflates the whole cross-section or forces sharp horizontal ledges across the face/hull.

- **Detect or mask the protrusion band** in row coordinates (e.g., half-width jump at ear top/bottom, local narrow spike at eyelash height).
- **Bridge across the gap**: Fit a smooth cubic curve to flanking rows outside `[a - margin, b + margin]` and blend back across a feathered ramp (`smoothstep` over `6–10 px`) so the underlying skull/hull remains `C1`-smooth.
- **Model protrusions separately**: Reconstruct ears, hair volumes, lashes, straps, and handles as independent closed sub-meshes fitted to the extracted protrusion measurements.

## 5. Blender Image Empty & Orthographic Camera Alignment

Blender's `empty_display_size` scales by the **longest image edge (`max(w, h)`)**, and `empty_image_offset = (-0.5, -0.5)` centers the image plane on the Empty's local origin. Matching `Camera.ortho_scale = max(w, h) * mpp` guarantees 1:1 pixel parity between `REF_<view>` and `CAM_<view>`.

Let `mpp` be meters per pixel, `(w, h)` image dimensions, `(x_mid, y_mid)` calibrated horizontal/vertical center (or `y_bot` mapped to `Z = 0` so `cz = (y_bot - h / 2) * mpp`), `D_off` empty depth offset behind origin, and `D_cam` camera standoff distance:

| View | Camera Looks Along | `rotation_euler` (deg XYZ) | Empty Location `(X, Y, Z)` | Camera Location `(X, Y, Z)` |
|---|---|---|---|---|
| `front` | `+Y` | `(90, 0, 0)` | `((w/2 - x_mid)*mpp, +D_off, cz)` | `((w/2 - x_mid)*mpp, -D_cam, cz)` |
| `back` | `-Y` | `(90, 0, 180)` | `(-(w/2 - x_mid)*mpp, -D_off, cz)` | `(-(w/2 - x_mid)*mpp, +D_cam, cz)` |
| `right` | `-X` | `(90, 0, 90)` | `(-D_off, (w/2 - x_mid)*mpp, cz)` | `(+D_cam, (w/2 - x_mid)*mpp, cz)` |
| `left` | `+X` | `(90, 0, -90)` | `(+D_off, -(w/2 - x_mid)*mpp, cz)` | `(-D_cam, -(w/2 - x_mid)*mpp, cz)` |
| `top` | `-Z` | `(0, 0, 0)` | `((w/2 - x_mid)*mpp, (y_mid - h/2)*mpp, -D_off)` | `((w/2 - x_mid)*mpp, (y_mid - h/2)*mpp, +D_cam)` |

Required Empty flags:
- `show_empty_image_orthographic = True`
- `show_empty_image_perspective = False`
- `show_empty_image_only_axis_aligned = True`
- `empty_image_depth = 'BACK'`
- `hide_select = True`, `hide_render = True`

## 6. Maya Image Plane Summary

- Create per-view planes via `Attribute Editor > Create > Image Plane` on `front`, `side`, and `top` orthographic cameras (`View > Image Plane > Import Image`).
- Set `Display = looking through camera` (matches Blender's axis-aligned behavior), `Display Mode = RGB`, `Alpha Gain = 0.45`, and push `Depth` behind the origin so planes never clip geometry.
- Keep `Size` and `Offset` proportional across all orthographic cameras with ground/datum on `Y = 0` (Maya Y-up) and symmetry on `World X`.
- Place all Image Plane nodes in a `Reference` Display Layer set to `R` (Reference) so viewport marquee selections cannot move them.
