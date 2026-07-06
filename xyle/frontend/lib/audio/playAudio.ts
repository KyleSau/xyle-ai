let currentAudio: HTMLAudioElement | null = null;
let currentObjectUrl: string | null = null;

export function stopAudioPlayback(): void {
  if (currentAudio) {
    currentAudio.pause();
    currentAudio.currentTime = 0;
    currentAudio.src = "";
    currentAudio = null;
  }
  if (currentObjectUrl) {
    URL.revokeObjectURL(currentObjectUrl);
    currentObjectUrl = null;
  }
}

export function isAudioPlaying(): boolean {
  return Boolean(currentAudio && !currentAudio.paused);
}

export async function playAudioBlob(blob: Blob): Promise<void> {
  stopAudioPlayback();
  const url = URL.createObjectURL(blob);
  currentObjectUrl = url;
  const audio = new Audio(url);
  currentAudio = audio;

  await new Promise<void>((resolve, reject) => {
    audio.onended = () => {
      stopAudioPlayback();
      resolve();
    };
    audio.onerror = () => {
      stopAudioPlayback();
      reject(new Error("Audio playback failed"));
    };
    audio.play().catch((err) => {
      stopAudioPlayback();
      reject(err instanceof Error ? err : new Error("Audio playback blocked"));
    });
  });
}
