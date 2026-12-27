import React, { useEffect, useRef, useState } from "react";
import { Mic, MicOff, Volume2, VolumeX } from "lucide-react";

type Recognition = {
  lang: string;
  interimResults: boolean;
  continuous: boolean;
  start(): void;
  abort(): void;
  onresult: (e: { results: { 0: { 0: { transcript: string } } } }) => void;
  onerror: (e: { error: string }) => void;
  onend: () => void;
};
type Engine = new () => Recognition;
const browser = window as Window & {
  SpeechRecognition?: Engine;
  webkitSpeechRecognition?: Engine;
};
const Recognise = browser.SpeechRecognition || browser.webkitSpeechRecognition;

export function speak(text: string) {
  if (!window.speechSynthesis) return;
  window.speechSynthesis.cancel();
  const utterance = new SpeechSynthesisUtterance(text);
  utterance.lang = "en-IN";
  window.speechSynthesis.speak(utterance);
}

export function Voice({
  write,
  enabled,
  toggle,
  busy,
}: {
  write: (text: string) => void;
  enabled: boolean;
  toggle: () => void;
  busy: boolean;
}) {
  const input = useRef<Recognition | null>(null);
  const [listening, setListening] = useState(false);
  const [note, setNote] = useState("");
  useEffect(
    () => () => {
      input.current?.abort();
      window.speechSynthesis?.cancel();
    },
    [],
  );
  function listen() {
    if (!Recognise) return;
    if (listening) {
      input.current?.abort();
      return;
    }
    if (!sessionStorage.voiceConsent) {
      if (
        !confirm(
          "Your browser may send microphone audio to its speech service. Continue?",
        )
      )
        return;
      sessionStorage.voiceConsent = "yes";
    }
    window.speechSynthesis?.cancel();
    try {
      const r = new Recognise();
      input.current = r;
      r.lang = "en-IN";
      r.interimResults = false;
      r.continuous = false;
      r.onresult = (e) => {
        write(e.results[0][0].transcript);
        setNote("Review the transcript, then press Send.");
      };
      r.onerror = () =>
        setNote(
          "Voice unavailable. Check microphone access or type your request.",
        );
      r.onend = () => setListening(false);
      r.start();
      setNote("");
      setListening(true);
    } catch {
      setListening(false);
      setNote("Unable to start the microphone.");
    }
  }
  return (
    <div className="voice">
      <button type="button" disabled={!Recognise || busy} onClick={listen}>
        {listening ? <MicOff size={15} /> : <Mic size={15} />}
        {listening ? "Stop listening" : Recognise ? "Speak" : "Mic unavailable"}
      </button>
      <button
        type="button"
        aria-pressed={enabled}
        disabled={!window.speechSynthesis}
        onClick={() => {
          if (enabled) window.speechSynthesis?.cancel();
          toggle();
        }}
      >
        {enabled ? <Volume2 size={15} /> : <VolumeX size={15} />}Read replies{" "}
        {enabled ? "on" : "off"}
      </button>
      <span role="status">{listening ? "Listening…" : note}</span>
    </div>
  );
}
