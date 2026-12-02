// True if 10 words in a row are the same in both texts (ignoring case and punctuation).
// Same rule as copied() in backend/services/web_search.py. Here it works on the pasted post, which never reaches the database.
const RUN = 10;

const words = (text) => text.toLowerCase().match(/[\p{L}\p{N}_]+/gu) ?? [];

function runs(list) {
  return list.slice(0, Math.max(0, list.length - RUN + 1)).map((_, i) => list.slice(i, i + RUN).join(" "));
}

export function copied(summary, source) {
  const inSource = new Set(runs(words(source)));
  return runs(words(summary)).some((run) => inSource.has(run));
}
