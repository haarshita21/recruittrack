// How far a source is trusted, in words. One place, so every page says the same.
const TRUST = { unverified: "unverified", corroborated: "corroborated", verified: "verified", rejected: "not trusted" };

// "External, unverified" for posts from public websites; null for our own students and the placement cell.
export function externalLabel(item) {
  if (item.source_type !== "external") return null;
  return `External, ${TRUST[item.source_verification] ?? item.source_verification}`;
}
