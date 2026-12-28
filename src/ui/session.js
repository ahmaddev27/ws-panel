// What the page does when this device stops being signed in, by the person's doing or not.
const MARK = "in"; // kept while signed in, so that the form can tell a lost session from a first visit

export function sessions(keep, store) {
  let leaving = false, ended = 0;
  // every way to the sign-in form drops what the session had loaded
  function showForm(told) {
    ended++; keep.set(MARK, "");
    store.set({ auth: false, out: told, sheet: null, pop: null, data: null, h: "", sys: null });
  }
  return {
    seen() { keep.set(MARK, "1"); },
    /** For a request about the session: tells afterwards whether its answer still counts. */
    asking() { const at = ended; return () => at === ended; },
    /** A 401. On the sign-in form, and during a leave, it changes nothing. */
    lost() { if (!leaving && store.s.auth !== false) showForm(!!keep.get(MARK, "")); },
    /** Sign out, or change the password. With `goneToo`, a 401 means that it is done already. */
    async leave(ask, goneToo) {
      leaving = true;
      try { await ask(); } catch (e) { if (!(goneToo && e.status === 401)) throw e; } finally { leaving = false; }
      showForm(false);
    },
  };
}
