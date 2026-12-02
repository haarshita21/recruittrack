// Today's date in India as YYYY-MM-DD, the same rule the backend uses (IST, not the browser's zone).
// Not toISOString(): that is UTC, which is still "yesterday" in India until 05:30.
export function todayInIndia(now = new Date()) {
  const parts = new Intl.DateTimeFormat("en-GB", {
    timeZone: "Asia/Kolkata", year: "numeric", month: "2-digit", day: "2-digit",
  }).formatToParts(now);
  const get = (type) => parts.find((p) => p.type === type).value;
  return `${get("year")}-${get("month")}-${get("day")}`;
}
