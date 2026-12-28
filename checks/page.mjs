// What the page decides about Face ID and sign-out, with stand-ins for the browser: node checks/page.mjs
import assert from "node:assert/strict";
import { keyLine, lastUse, thisServer, wayIn } from "../src/ui/devices.js";
import { answered, mayOffer, noted, outcome, settles } from "../src/ui/offer.js";
import { sessions } from "../src/ui/session.js";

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
{
  for (const [did, asks] of [["added", false], ["there", false], ["cancelled", true], ["failed", true]]) {
    const keep = kept();
    assert.equal(noted(keep, did), did);
    assert.equal(mayOffer(keep, true), asks, did);
  }
  console.log("ok  a key that was added anywhere answers the question");
}

/** A page in the given state, with a sheet open, that has seen a refresh or not. */
function page(auth, seen) {
  const keep = kept(), store = { s: { auth, sheet: { title: "x" }, data: {}, h: "1", sys: {} }, set(patch) { store.s = { ...store.s, ...patch }; } };
  const session = sessions(keep, store);
  if (seen) session.seen();
  return { keep, store, session };
}
const gone = () => Promise.reject(Object.assign(new Error("x"), { status: 401 }));
const offline = () => Promise.reject(Object.assign(new Error("x"), { offline: true }));

{
  const { store, session } = page(true, true);
  session.lost();
  assert.deepEqual([store.s.auth, store.s.sheet, store.s.out], [false, null, true]);
  assert.deepEqual([store.s.data, store.s.h, store.s.sys], [null, "", null], "nothing of the session stays in memory");
  store.set({ sheet: "looks" });
  session.lost();
  assert.deepEqual([store.s.sheet, store.s.out], ["looks", true], "a 401 on the sign-in form");
  const again = page(null, true);
  again.session.lost();
  assert.equal(again.store.s.out, true, "signed out while the page was closed");
  const first = page(null, false);
  first.session.lost();
  assert.deepEqual([first.store.s.auth, first.store.s.out], [false, false], "a first visit");
  console.log("ok  a lost session closes the sheet and says so, once it was signed in");
}
{
  for (const [name, ask] of [["200", () => Promise.resolve({})], ["401", gone]]) {
    const { store, keep, session } = page(true, true), counts = session.asking();
    await session.leave(async () => { session.lost(); return ask(); }, true);
    assert.deepEqual([store.s.auth, store.s.out, store.s.data, store.s.h, keep.get("in", "")], [false, false, null, "", ""], name);
    assert.equal(counts(), false, "a refresh from before the sign-out is dropped");
  }
  console.log("ok  the person's own sign-out shows the form without the line");
}
{
  const { store, session } = page(true, true);
  await assert.rejects(session.leave(offline, true));
  assert.equal(store.s.auth, true, "no answer: still signed in");
  await assert.rejects(session.leave(gone));
  session.lost();
  assert.deepEqual([store.s.auth, store.s.out], [false, true], "a 401 to a password change is a lost session");
  console.log("ok  nothing but an answer signs the device out");
}
{
  const en = (a) => a, arabic = (a, b) => b, ago = () => "2 hours ago", day = () => "3 May";
  assert.deepEqual(["key", "pw", "code", ""].map((how) => wayIn(how, en)),
    ["with Face ID or fingerprint", "with the password", "with the password and a code", ""]);
  assert.equal(lastUse(1000, 1000 + 3599, en, ago), "Used in the last hour");
  assert.equal(lastUse(1000, 1000 + 3600, en, ago), "Used 2 hours ago");
  assert.deepEqual(["", "127.0.0.1", "::1", "203.0.113.9"].map(thisServer), [true, true, true, false]);
  assert.equal(keyLine({ at: 1, here: true }, en, day), "Added 3 May");
  assert.equal(keyLine({ at: 1, here: false }, en, day), "Added 3 May. From an earlier address: it does not work here.");
  assert.equal(keyLine({ at: 1, here: false }, arabic, day), "انضافت 3 May. من عنوان قديم: ما بتشتغل هون.");
  console.log("ok  the texts of a signed-in device and of a key");
}
