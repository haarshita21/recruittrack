// Live dictation with the browser's Web Speech API: words appear while the user speaks.
// No backend involved. In Chrome/Edge the audio goes to the browser maker's speech service
// (Google/Microsoft); the page tells the user this. Not available in Firefox -> supported = false.

import { useEffect, useRef, useState } from "react";

export function useSpeechRecognition({ onFinal, lang = "en-IN" }) {
  const Recognition =
    typeof window !== "undefined" ? window.SpeechRecognition || window.webkitSpeechRecognition : undefined;
  const supported = !!Recognition;

  const [listening, setListening] = useState(false);
  const [interim, setInterim] = useState(""); // words still being recognised (may change)
  const [error, setError] = useState(null);
  const recognitionRef = useRef(null);
  const onFinalRef = useRef(onFinal);
  onFinalRef.current = onFinal; // always call the latest callback

  function start() {
    if (!supported || recognitionRef.current) return;
    setError(null);
    const recognition = new Recognition();
    recognition.lang = lang; // Indian English
    recognition.continuous = true; // keep listening across pauses
    recognition.interimResults = true; // show words before they are final

    let unfinished = ""; // words heard but not yet marked final by the browser

    recognition.onresult = (event) => {
      let pending = "";
      for (let i = event.resultIndex; i < event.results.length; i++) {
        const result = event.results[i];
        if (result.isFinal) onFinalRef.current(result[0].transcript.trim());
        else pending += result[0].transcript;
      }
      unfinished = pending;
      setInterim(pending);
    };
    recognition.onerror = (e) => {
      setError(e.error === "not-allowed" ? "Microphone permission was denied." : `Speech recognition stopped (${e.error}).`);
    };
    recognition.onend = () => {
      // fires on stop(), on error, and when the browser gives up after a long silence
      // Keep words that never became final (e.g. Stop pressed mid-phrase); they used to be lost.
      // If the browser did finalise them, onresult has already emptied `unfinished`: no duplicates.
      if (unfinished.trim()) onFinalRef.current(unfinished.trim());
      unfinished = "";
      recognitionRef.current = null;
      setListening(false);
      setInterim("");
    };

    recognition.start();
    recognitionRef.current = recognition;
    setListening(true);
  }

  function stop() {
    recognitionRef.current?.stop(); // finishes the last phrase, then onend
  }

  // leaving the page stops the microphone
  useEffect(
    () => () => {
      const recognition = recognitionRef.current;
      if (!recognition) return;
      recognition.onend = null; // the page is gone: nothing left to update
      recognition.abort();
    },
    [],
  );

  return { supported, listening, interim, error, start, stop };
}
