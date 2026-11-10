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
  proctoring?: {
    camera?: boolean;
    microphone?: boolean;
    screen_share?: boolean;
  };
};

function mediaPolicy(config: InterviewConfig) {
  return {
    camera: Boolean(config.camera || config.proctoring?.camera),
    microphone: Boolean(config.microphone || config.proctoring?.microphone),
    screen_share: Boolean(config.screen_share || config.proctoring?.screen_share),
  };
}

export async function checkBrowserReadiness(config: InterviewConfig): Promise<BrowserReadiness> {
  const policy = mediaPolicy(config);
  const secureContext = window.isSecureContext || window.location.hostname === "localhost" || window.location.hostname === "127.0.0.1";
  const mediaDevices = Boolean(navigator.mediaDevices);
  const result: BrowserReadiness = {
    ready: secureContext && mediaDevices,
    secureContext,
    mediaDevices,
    camera: policy.camera ? "unavailable" : "not-required",
    microphone: policy.microphone ? "unavailable" : "not-required",
    screenShare: policy.screen_share ? "unavailable" : "not-required",
  };
  if (!secureContext) result.message = "Camera, microphone, and screen sharing require HTTPS or localhost.";
  if (!mediaDevices) result.message = "This browser does not expose the required media APIs.";
  return result;
}

export async function requestInterviewPermissions(config: InterviewConfig, readiness: BrowserReadiness) {
  const policy = mediaPolicy(config);
  const streams: MediaStream[] = [];
  try {
    if (policy.camera || policy.microphone) {
      const stream = await navigator.mediaDevices.getUserMedia({ video: policy.camera, audio: policy.microphone });
      streams.push(stream);
      readiness.camera = policy.camera ? "available" : "not-required";
      readiness.microphone = policy.microphone ? "available" : "not-required";
    }
    if (policy.screen_share) {
      if (!navigator.mediaDevices.getDisplayMedia) throw new Error("Screen sharing is not supported by this browser.");
      const stream = await navigator.mediaDevices.getDisplayMedia({ video: true, audio: false });
      streams.push(stream);
      readiness.screenShare = "available";
    }
    readiness.ready = true;
    return { readiness, streams };
  } catch (error) {
    streams.forEach((stream) => stream.getTracks().forEach((track) => track.stop()));
    if (policy.camera) readiness.camera = "denied";
    if (policy.microphone) readiness.microphone = "denied";
    if (policy.screen_share) readiness.screenShare = "denied";
    readiness.ready = false;
    throw error;
  }
}

export function stopInterviewStreams(streams: MediaStream[]) {
  streams.forEach((stream) => stream.getTracks().forEach((track) => track.stop()));
}
