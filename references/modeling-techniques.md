# Blockout Modeling & Cross-Section Techniques

Clean grey-model topology requires more than matching 2D outer profiles. Use these techniques in interactive box modeling or procedural/BMesh scripts to turn orthogonal views into believable 3D volume.

## 1. Hard-Surface, Product & Prop Construction

### Progressive Volume Hierarchy
1. **Primary hull**: Match total bounding silhouette and major tapers from a single `Cube`, `Cylinder`, or revolved profile.
2. **Secondary sub-volumes**: Block housings, grips, fenders, collars, or limb segments as separate objects or cleanly inset extrusions.
3. **Tertiary detail (post-Gate A/B only)**: Add chamfers, panel grooves, vents, fasteners, and seams only after the base silhouette passes `IoU >= 0.95` and looks solid in 3/4 view.

### Cylinder & Radial Segment Counts
- Pick segment counts divisible by **4** (`8, 12, 16, 24, 32`) when aligned to `X/Y` axes. This places vertices squarely on `X = 0` and `Y = 0` centerlines so `Mirror` (`Axis = X`) splits cleanly without creating narrow triangles along the seam.
- Rotate cylindrical primitives by `0°` (even `4k` count) or `180° / N` only intentionally; verify centerline vertices sit at `X = 0.0` before enabling `Mirror + Clipping`.

### Axisymmetric Lathe & Shell Workflows
- For bottles, wheels, rims, barrels, and nozzles: trace a half-profile edge loop on `X >= 0, Y = 0`, add a `Screw` modifier (`Axis = Z`, `Steps = Render Steps`, `Merge` enabled, `Calc Order` enabled), and add `Solidify` (`Even Thickness` enabled) when uniform wall thickness is needed.
- Keep `Screw` and `Solidify` live during Gate A/B checks so diameter and wall thickness stay parametric.

### Clean Quad Cutouts & Apertures
- To recess a vent, screen, or socket on an existing quad face: `Inset (I)` first to build a protective quad containment ring around the cutout, then extrude (`E`) inward.
- To cut a circular hole out of a flat/curved quad panel: isolate a `2 x 2` quad patch (central vertex + 8-vertex boundary ring), bevel or inset the center, and shape the inner 8-vertex loop into a circle (`LoopTools > Circle` or radial normalization) rather than using destructive Boolean cuts mid-blockout.

### Edge Control Hierarchy
- **Subdivision-ready hard edges**: Use **holding loops** (support edges slid close to the corner) or `Bevel` modifier (`Limit Method = Angle` or `Weight`, `Segments = 2–3`, `Miter Outer = Arc`) stacked **before** `Subdivision`. Avoid sharp `Crease = 1.0` alone on low-poly cages exported to game engines that do not evaluate Blender creases.
- **Game-ready mid-poly**: Combine `Bevel` (`Segments = 1–2`, `Harden Normals` or `Weighted Normal` modifier) with smooth shading (`Auto Smooth` / `Smooth by Angle`) for crisp highlights without dense subdivision.

## 2. Cross-Section Shaping (Defeating the Visual-Hull Trap)

A naive extrusion from Front and Side views creates a rectangular prism carved into two silhouettes—boxy diagonals appear immediately in Top and 3/4 views.

Model horizontal cross-sections with a **split front/back superellipse** (for each height row `z` with half-width `w`, split center depth `c`, front extent `F = c - d_front`, back extent `B = d_back - c`, and front/back exponents `nf, nb`):

```text
X(theta, z) = w(z) * |sin(theta)| ^ (2 / n)
D(theta, z) = c(z) - F(z) * |cos(theta)| ^ (2 / nf(z))   if cos(theta) >= 0 (front)
            = c(z) + B(z) * |cos(theta)| ^ (2 / nb(z))   if cos(theta) <  0 (back)
```

Practical exponent guide:
- `n = 2.0`: Pure ellipse (cranium, neck, smooth fuselage, cylindrical bottles).
- `n = 1.4 – 1.8`: Tapered V/diamond section (lower jaw, boat prow, sleek fairing).
- `n = 2.6 – 4.0`: Superellipse / squircle (handheld electronics, helmets, armored chest plates, rounded furniture).

**Critical smoothing rule**: Smooth `nf(z)`, `nb(z)`, and `c(z)` across rows (`Gaussian` or smooth spline interpolation). Piecewise-linear key transitions create curvature discontinuities that shade as distinct horizontal creases under MatCap lighting.

## 3. Base Volume vs. Localized Midline Relief (`C1` Mirror Seam)

A common error on characters, helmets, and vehicles is pulling the entire front cross-section forward to satisfy a sharp side-profile feature (nose tip, lips, chin peak, canopy spine, dorsal fin). Because the side silhouette records only the forward-most pixel at each height, stretching the full cross-section creates a flat shelf across the cheeks or hood.

1. **Extract a smooth base depth envelope**: Suppress narrow forward spikes along the side profile (morphological opening + Gaussian smoothing, clamped behind the original profile) to define `d_base(z)`.
2. **Compute localized midline relief**: `d_relief(z) = d_base(z) - d_profile(z)` (positive forward).
3. **Apply with lateral decay**:

   ```text
   D_final(X, z) = D_base(X, z) - d_relief(z) * exp(-|X / sigma(z)| ^ p(z))
   ```

   Use narrow `sigma(z)` at sharp ridges (nasal bridge, visor spine) and wider `sigma(z)` across broad features (cheekbones, brow ridge, hood bulge).
4. **Keep off-center lobes `C1`-smooth across `X = 0`**: When sculpting or displacing paired lateral features near the midline (nostril wings, twin intakes, brow bosses), attenuate displacement by `(1 - exp(-(X / a)^2))`. Both displacement and its `X`-derivative drop to `0` at `X = 0`, guaranteeing zero pinch or dark vertical stripe along the mirror seam.

## 4. Overhangs, Undercuts & Concave Fillets

Pure height-slice grids (`z(row)` strictly monotonic) cannot represent vertical overhangs such as a jawline overhanging a throat, an armored visor lip, or a wheel well arch without severe quad stretching or self-intersection.

- **Manual box-modeling pattern**: Build the primary skull/upper housing down to the overhang rim, extrude the neck/core cylinder down separately from the posterior loop, then bridge/extrude tilted quad loops across the horizontal underside to join jaw/rim and neck cleanly.
- **Smooth concave fillets without ridges**: When blending two intersecting volumes (jaw underside meeting neck cylinder, wing root meeting fuselage) via smooth-min/smooth-max (`smin_poly`), attenuate the fillet radius where the two surfaces run nearly parallel (`local_gap -> 0` and low crossing angle). Unattenuated smooth unions push parallel surfaces outward into an unwanted bulge ridge.
- **Arc-length + turning-angle loop distribution**: Across an overhang zone, redistribute edge rings by arc length plus turning angle (`ds + k * d_theta`) rather than vertical `Z` alone, placing dense tilted loops right around the turning rim.

## 5. Feature-Aligned Edge Loops, Spacing Ramps & Sub-Mesh Placement

### Feature-Aligned Rings
- Rather than cutting diagonal triangles across a uniform quad grid to outline eyes, mouths, or curved cockpit frames, **remap existing horizontal edge loops smoothly** in the frontal plane (`X, Z`) so two dedicated loops follow the upper and lower feature margins monotonically (`PCHIP` or spline interpolation), returning smoothly to horizontal outside the corners.
- Terminate crease or fold loops just short of sharp outer corners so loops do not curl into pinched tails.

### Gradual Loop-Spacing Ramps
- Never jump directly from coarse spacing (`6–8 mm` cranium/hull) to fine spacing (`1.5–2 mm` eye/bevel band) in one ring.
- Cap adjacent ring-spacing growth (`step[i+1] <= step[i] * 1.35`, smoothed over ~4–6 rings). Sudden density transitions pull Catmull-Clark subdivided surfaces unequally on either side, creating permanent horizontal shading bands across smooth regions like the forehead or hood.

### Curvature-Aligned Socketed Sub-Meshes
- Sub-meshes recessed into a curved surface (eyeballs in sockets, recessed headlamps, side cameras, ear bases) must **follow the host surface slope**:
  1. Place the front apex slightly inset behind the host surface at the feature center.
  2. Yaw the sub-mesh around `Z` by `atan(dY / dX)` of the host cross-section so the outer edge recedes with the curvature instead of poking through the outer rim.
  3. Keep `Mirror` active on paired sub-meshes (`Eyes`, `Ears`, `Headlights`) and maintain outward normals on every closed shell.
