// Browser-native speech synthesis fallback (Web Speech API). Used when the
// backend TTS provider is unavailable (e.g. Kokoro can't run on the local
// Python version). Works fully offline using the OS voices.

export function browserTtsSupported(): boolean {
  return typeof window !== "undefined" && "speechSynthesis" in window;
}

export function cancelBrowserTts(): void {
  if (browserTtsSupported()) {
    window.speechSynthesis.cancel();
  }
}

function pickVoice(preferred?: string): SpeechSynthesisVoice | undefined {
  const voices = window.speechSynthesis.getVoices();
  if (!voices.length) return undefined;
  if (preferred) {
    const exact = voices.find((v) => v.name === preferred || v.voiceURI === preferred);
    if (exact) return exact;
  }
  // Prefer a natural-sounding English voice when available.
  return (
    voices.find((v) => /en[-_]US/i.test(v.lang) && /natural|google|samantha|aria|jenny/i.test(v.name)) ||
    voices.find((v) => /^en/i.test(v.lang)) ||
    voices[0]
  );
}

async function ensureVoicesLoaded(): Promise<void> {
  if (!browserTtsSupported()) return;
  if (window.speechSynthesis.getVoices().length > 0) return;
  await new Promise<void>((resolve) => {
    const timer = window.setTimeout(resolve, 500);
    window.speechSynthesis.onvoiceschanged = () => {
      window.clearTimeout(timer);
      resolve();
    };
  });
}

export async function speakWithBrowser(text: string, preferredVoice?: string): Promise<void> {
  if (!browserTtsSupported()) {
    throw new Error("Speech synthesis is not supported in this browser.");
  }
  const trimmed = text.trim();
  if (!trimmed) return;

  await ensureVoicesLoaded();
  window.speechSynthesis.cancel();

  await new Promise<void>((resolve, reject) => {
    const utterance = new SpeechSynthesisUtterance(trimmed);
    const voice = pickVoice(preferredVoice);
    if (voice) {
      utterance.voice = voice;
      utterance.lang = voice.lang;
    }
    utterance.rate = 1;
    utterance.pitch = 1;
    utterance.onend = () => resolve();
    utterance.onerror = (e) => {
      // "canceled"/"interrupted" happen on stop() and shouldn't surface as errors.
      if (e.error === "canceled" || e.error === "interrupted") {
        resolve();
      } else {
        reject(new Error(`Speech synthesis failed: ${e.error}`));
      }
    };
    window.speechSynthesis.speak(utterance);
  });
}
