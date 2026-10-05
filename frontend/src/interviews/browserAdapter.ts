export type BrowserReadiness = {
  ready: boolean;
  secureContext: boolean;
  mediaDevices: boolean;
  camera: "not-required" | "available" | "denied" | "unavailable";
  microphone: "not-required" | "available" | "denied" | "unavailable";
  screenShare: "not-required" | "available" | "denied" | "unavailable";
  message?: string;
};

type InterviewConfig = {
  camera?: boolean;
  microphone?: boolean;
  screen_share?: boolean;
};

export async function checkBrowserReadiness(config: InterviewConfig): Promise<BrowserReadiness> {
  const secureContext = window.isSecureContext || window.location.hostname === "localhost" || window.location.hostname === "127.0.0.1";
  const mediaDevices = Boolean(navigator.mediaDevices);
  const result: BrowserReadiness = {
    ready: secureContext && mediaDevices,
    secureContext,
    mediaDevices,
    camera: config.camera ? "unavailable" : "not-required",
    microphone: config.microphone ? "unavailable" : "not-required",
    screenShare: config.screen_share ? "unavailable" : "not-required",
  };
  if (!secureContext) result.message = "Camera, microphone, and screen sharing require HTTPS or localhost.";
  if (!mediaDevices) result.message = "This browser does not expose the required media APIs.";
  return result;
}

export async function requestInterviewPermissions(config: InterviewConfig, readiness: BrowserReadiness) {
  const streams: MediaStream[] = [];
  try {
    if (config.camera || config.microphone) {
      const stream = await navigator.mediaDevices.getUserMedia({ video: Boolean(config.camera), audio: Boolean(config.microphone) });
      streams.push(stream);
      readiness.camera = config.camera ? "available" : "not-required";
      readiness.microphone = config.microphone ? "available" : "not-required";
    }
    if (config.screen_share) {
      if (!navigator.mediaDevices.getDisplayMedia) throw new Error("Screen sharing is not supported by this browser.");
      const stream = await navigator.mediaDevices.getDisplayMedia({ video: true, audio: false });
      streams.push(stream);
      readiness.screenShare = "available";
    }
    readiness.ready = true;
    return { readiness, streams };
  } catch (error) {
    streams.forEach((stream) => stream.getTracks().forEach((track) => track.stop()));
    if (config.camera) readiness.camera = "denied";
    if (config.microphone) readiness.microphone = "denied";
    if (config.screen_share) readiness.screenShare = "denied";
    readiness.ready = false;
    throw error;
  }
}

export function stopInterviewStreams(streams: MediaStream[]) {
  streams.forEach((stream) => stream.getTracks().forEach((track) => track.stop()));
}
