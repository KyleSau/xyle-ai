export type RecordedAudio = {
  blob: Blob;
  mimeType: string;
  durationMs: number;
};

function pickMimeType(): string {
  const candidates = [
    "audio/webm;codecs=opus",
    "audio/webm",
    "audio/ogg;codecs=opus",
    "audio/mp4",
  ];
  if (typeof MediaRecorder === "undefined") return "audio/webm";
  return candidates.find((type) => MediaRecorder.isTypeSupported(type)) ?? "audio/webm";
}

export async function requestMicrophone(): Promise<MediaStream> {
  if (!navigator.mediaDevices?.getUserMedia) {
    throw new Error("Microphone access is not supported in this browser.");
  }
  return navigator.mediaDevices.getUserMedia({ audio: true });
}

export function createMediaRecorder(stream: MediaStream): { recorder: MediaRecorder; mimeType: string } {
  const mimeType = pickMimeType();
  const recorder = new MediaRecorder(stream, { mimeType });
  return { recorder, mimeType };
}

export function recordFromStream(
  stream: MediaStream,
  onData?: (chunk: Blob) => void,
): Promise<RecordedAudio> {
  const { recorder, mimeType } = createMediaRecorder(stream);
  const chunks: Blob[] = [];
  const startedAt = Date.now();

  return new Promise((resolve, reject) => {
    recorder.ondataavailable = (event) => {
      if (event.data.size > 0) {
        chunks.push(event.data);
        onData?.(event.data);
      }
    };
    recorder.onerror = () => reject(new Error("Recording failed"));
    recorder.onstop = () => {
      const blob = new Blob(chunks, { type: mimeType });
      resolve({
        blob,
        mimeType,
        durationMs: Date.now() - startedAt,
      });
    };
    recorder.start(250);
  });
}

export function stopMediaStream(stream: MediaStream): void {
  for (const track of stream.getTracks()) {
    track.stop();
  }
}

export function extensionForMime(mimeType: string): string {
  if (mimeType.includes("webm")) return "webm";
  if (mimeType.includes("ogg")) return "ogg";
  if (mimeType.includes("mp4")) return "m4a";
  return "wav";
}
