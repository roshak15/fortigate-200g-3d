import test from "node:test";
import assert from "node:assert/strict";
import { ANIM_START, ANIM_END, sliderToAnimTime, computePixelRatio, computeSidebarViewOffset } from "../src/explode.js";

test("sliderToAnimTime maps 0% to Frame 1 and 100% to Frame 40", () => {
  assert.equal(sliderToAnimTime(0), ANIM_START);
  assert.equal(sliderToAnimTime(100), ANIM_END);
  assert.ok(Math.abs(sliderToAnimTime(50) - (ANIM_START + ANIM_END) / 2) < 1e-9);
  assert.equal(sliderToAnimTime(-10), ANIM_START);
  assert.equal(sliderToAnimTime(150), ANIM_END);
});

test("computePixelRatio respects quality presets and HiDPI cap 2", () => {
  assert.equal(computePixelRatio(2, "crisp"), 2);
  assert.equal(computePixelRatio(3, "crisp"), 2);
  assert.equal(computePixelRatio(2, "balanced"), 1.5);
  assert.equal(computePixelRatio(2, "low"), 1);
  assert.equal(computePixelRatio(1, "crisp"), 1);
});

test("computeSidebarViewOffset shifts on open desktop sidebar and clears on mobile/closed", () => {
  assert.equal(computeSidebarViewOffset(1440, true, 360), 180);
  assert.equal(computeSidebarViewOffset(1440, false, 360), 0);
  assert.equal(computeSidebarViewOffset(390, true, 360), 0);
  assert.equal(computeSidebarViewOffset(900, true, 360), 0);
});
