// Shows text with some words marked, e.g. possible names in the moderation queue.
// The text is split and rendered as React text nodes, so anything a student typed (even "<script>")
// is shown as plain characters. No dangerouslySetInnerHTML: that would allow stored XSS.

const escapeRegex = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

export default function HighlightedText({ text, words = [] }) {
  if (words.length === 0) return <>{text}</>;

  // Whole words only ("Will" must not mark "Willing"), longest first ("Front-up" before "Front").
  const alternatives = [...words].sort((a, b) => b.length - a.length).map(escapeRegex).join("|");
  const regex = new RegExp(`(?<![\\p{L}\\p{N}_])(${alternatives})(?![\\p{L}\\p{N}_])`, "gu");

  // split() with one capture group gives: plain, match, plain, match, ... so odd indexes are matches
  return (
    <>
      {text.split(regex).map((part, i) =>
        i % 2 === 1 ? <mark key={i} title="Looks like a name: check it">{part}</mark> : part,
      )}
    </>
  );
}
