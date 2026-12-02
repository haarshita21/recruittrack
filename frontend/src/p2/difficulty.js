// The database stores difficulty in lowercase (ENUM 'easy','medium','hard'); show it like Person 1's badges: "Hard".
export function difficultyLabel(level) {
  if (!level) return level;
  const s = String(level);
  return s.charAt(0).toUpperCase() + s.slice(1).toLowerCase();
}
