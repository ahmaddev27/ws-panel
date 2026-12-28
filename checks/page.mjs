// What the page decides about Face ID and sign-out, with stand-ins for the browser: node checks/page.mjs
import assert from "node:assert/strict";
import { answered, mayOffer, outcome, settles } from "../src/ui/offer.js";

const kept = () => { const m = {}; return { get: (k, d) => m[k] ?? d, set: (k, v) => { m[k] = v; } }; };

{
  const keep = kept();
  assert.equal(mayOffer(keep, false), false, "no passkey in this browser");
  assert.equal(mayOffer(keep, true), true, "not answered yet");
  answered(keep);
  assert.equal(mayOffer(keep, true), false, "answered");
  assert.equal(outcome("NotAllowedError"), "cancelled");
  assert.equal(outcome("InvalidStateError"), "there");
  assert.equal(outcome("Error"), "failed");
  assert.deepEqual(["added", "there", "cancelled", "failed"].filter(settles), ["added", "there"]);
  console.log("ok  the question about Face ID stays until it is answered");
}
