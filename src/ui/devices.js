// The texts of a row in the list of signed-in devices and in the key menu. The language and the dates are passed in.
const WAYS = {
  key: ["with Face ID or fingerprint", "بالبصمة أو Face ID"],
  pw: ["with the password", "بكلمة السر"],
  code: ["with the password and a code", "بكلمة السر وكود"],
};
export const wayIn = (how, L) => (WAYS[how] ? L(...WAYS[how]) : "");

/** The panel writes the last use at most once an hour, so nothing closer than that can be told. */
export const lastUse = (used, now, L, ago) => (now - used < 3600 ? L("Used in the last hour", "انستخدم بآخر ساعة") : L("Used " + ago(used), "انستخدم " + ago(used)));

/** No address was stored, or the request was made on the server. */
export const thisServer = (ip) => ["", "127.0.0.1", "::1"].includes(ip);

export function keyLine(key, L, day) {
  const added = L("Added " + day(key.at), "انضافت " + day(key.at));
  return key.here ? added : added + L(". From an earlier address: it does not work here.", ". من عنوان قديم: ما بتشتغل هون.");
}
