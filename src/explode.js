/**
 * Pure simulation & layout helpers (UI-free, unit-tested with node --test).
 */

export const ANIM_START = 1 / 24; // Frame 1 (Assembled)
export const ANIM_END = 40 / 24;  // Frame 40 (Exploded)

export const QUALITY_PRESETS = {
  crisp: { id: "crisp", label: "Crisp 2x", maxDpr: 2, shadowScale: 1 },
  balanced: { id: "balanced", label: "Balanced", maxDpr: 1.5, shadowScale: 0.75 },
  low: { id: "low", label: "Low", maxDpr: 1, shadowScale: 0.5 },
};

/**
 * Maps slider percentage [0..100] to glTF animation time in seconds [ANIM_START..ANIM_END].
 */
export function sliderToAnimTime(percent) {
  const clamped = Math.min(100, Math.max(0, Number(percent) || 0));
  return ANIM_START + (clamped / 100) * (ANIM_END - ANIM_START);
}

/**
 * Computes effective pixel ratio clamped by the selected quality preset.
 */
export function computePixelRatio(devicePixelRatio, qualityId = "crisp") {
  const preset = QUALITY_PRESETS[qualityId] || QUALITY_PRESETS.crisp;
  const dpr = Math.max(1, Number(devicePixelRatio) || 1);
  return Math.min(dpr, preset.maxDpr);
}

/**
 * Computes horizontal view offset (in px) so the 3D subject stays centered in the
 * visible canvas area when the desktop right sidebar is open.
 */
export function computeSidebarViewOffset(viewportWidth, sidebarOpen, sidebarWidth = 360, mobileBreakpoint = 900) {
  if (!sidebarOpen || viewportWidth <= mobileBreakpoint) {
    return 0;
  }
  return Math.round(sidebarWidth / 2);
}
