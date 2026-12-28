// The language that the page starts in (src/ui/lang.js): node checks/lang.mjs
import assert from "node:assert/strict";
import { chosenLang, firstLang } from "../src/ui/lang.js";

const cases = [
  // saved, the browser's languages, expected
  ["", ["ar"], "ar"],
  ["", ["ar-PS", "en-US"], "ar"],
  ["", ["AR-JO"], "ar"],
  ["", ["en-US", "ar"], "en"], // only the first one counts
  ["", ["he-IL"], "en"],
  ["", ["arn-CL"], "en"], // Mapudungun, not Arabic
  ["", [], "en"],
  ["", undefined, "en"],
  ["en", ["ar-PS"], "en"],
  ["ar", ["en-US"], "ar"],
  ["xx", ["ar"], "ar"], // not a choice of ours
];
for (const [saved, browser, want] of cases) assert.equal(firstLang(saved, browser), want, `saved "${saved}", browser ${JSON.stringify(browser)}`);
console.log(`first language: ${cases.length} cases`);

const chosen = [
  // saved now, saved by an earlier version, expected
  ["", "", ""],
  ["", "en", ""], // an earlier version saved this by itself
  ["", "ar", "ar"],
  ["en", "ar", "en"],
  ["ar", "en", "ar"],
  ["xx", "en", ""],
];
for (const [saved, earlier, want] of chosen) assert.equal(chosenLang(saved, earlier), want, `saved "${saved}", earlier "${earlier}"`);
console.log(`chosen language: ${chosen.length} cases`);
