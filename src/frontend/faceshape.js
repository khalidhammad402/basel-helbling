export const FACE_RULES = { long: 1.45, short: 1.25, heart: 0.8, diamond: 0.78, square: 0.88 };

const MEDIAPIPE = 'https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.14';
const MODEL = 'https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task';
const POINTS = { top: 10, chin: 152, cheekL: 234, cheekR: 454, jawL: 172, jawR: 397, browL: 54, browR: 284 };

export function classifyRatios(r, rules = FACE_RULES) {
  if (r.lengthToWidth >= rules.long) return 'long';
  if (r.jawToForehead <= rules.heart) return 'heart';
  if (r.foreheadToCheek <= rules.diamond && r.jawToCheek <= rules.diamond) return 'diamond';
  if (r.lengthToWidth < rules.short) return r.jawToCheek >= rules.square ? 'square' : 'round';
  return 'oval';
}

export function ratiosFromLandmarks(marks, width, height) {
  const gap = (a, b) => Math.hypot((marks[a].x - marks[b].x) * width, (marks[a].y - marks[b].y) * height);
  const cheek = gap(POINTS.cheekL, POINTS.cheekR);
  const jaw = gap(POINTS.jawL, POINTS.jawR);
  const forehead = gap(POINTS.browL, POINTS.browR);
  return {
    lengthToWidth: gap(POINTS.top, POINTS.chin) / cheek,
    jawToForehead: jaw / forehead,
    jawToCheek: jaw / cheek,
    foreheadToCheek: forehead / cheek,
  };
}

async function oneFrame(video) {
  const stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: 'user' }, audio: false });
  try {
    video.srcObject = stream;
    await video.play();
    await new Promise((resolve) => setTimeout(resolve, 900));
    const { FaceLandmarker, FilesetResolver } = await import(`${MEDIAPIPE}/vision_bundle.mjs`);
    const files = await FilesetResolver.forVisionTasks(`${MEDIAPIPE}/wasm`);
    const landmarker = await FaceLandmarker.createFromOptions(files, {
      baseOptions: { modelAssetPath: MODEL }, runningMode: 'IMAGE', numFaces: 1,
    });
    const found = landmarker.detect(video).faceLandmarks[0];
    landmarker.close();
    return found ? ratiosFromLandmarks(found, video.videoWidth, video.videoHeight) : null;
  } finally {
    stream.getTracks().forEach((track) => track.stop());
    video.srcObject = null;
  }
}

export async function suggestFace(video, timeoutMs = 12000) {
  try {
    const late = new Promise((resolve) => setTimeout(() => resolve(null), timeoutMs));
    const ratios = await Promise.race([oneFrame(video), late]);
    return ratios ? classifyRatios(ratios) : null;
  } catch {
    return null;
  }
}
