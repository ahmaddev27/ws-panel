// The language that the page starts in (src/ui/lang.js): node checks/lang.mjs
import assert from "node:assert/strict";
import { firstLang } from "../src/ui/lang.js";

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
