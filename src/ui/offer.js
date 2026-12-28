// The question after a password sign-in: use Face ID on this device? It is asked until it is answered.
const KEY = "faceAsked";
export const mayOffer = (keep, can) => !!can && !keep.get(KEY, "");
export const answered = (keep) => keep.set(KEY, "1");
/** How adding a passkey ended, from the name of the browser's error. */
export const outcome = (error) => (error === "NotAllowedError" ? "cancelled" : error === "InvalidStateError" ? "there" : "failed");
/** A cancelled or failed try leaves the question open. */
export const settles = (did) => did === "added" || did === "there";
/** Records the answer that adding a passkey gave, wherever it was added from. */
export function noted(keep, did) {
  if (settles(did)) answered(keep);
  return did;
}
