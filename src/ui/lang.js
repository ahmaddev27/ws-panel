// Which language the page starts in. Nothing of the browser is read here, so that checks/lang.mjs can run it.

/** A choice made in this browser wins. With none, the first of the browser's languages decides. */
export function firstLang(saved, browser) {
  if (saved === "ar" || saved === "en") return saved;
  return /^ar\b/i.test(browser?.[0] || "") ? "ar" : "en";
}

/** What was chosen in this browser. Earlier versions saved "en" on every first visit, so of their value only "ar" is a choice. */
export function chosenLang(saved, earlier) {
  if (saved === "ar" || saved === "en") return saved;
  return earlier === "ar" ? "ar" : "";
}
