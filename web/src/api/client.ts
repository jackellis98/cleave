import axios from "axios";

const api = axios.create({
  baseURL: "http://localhost:8000",
});

export interface DetectedFrame {
  index: number;
  frame_number: number;
  filename: string;
  width: number;
  height: number;
}

export interface DetectResponse {
  selected: DetectedFrame[];
  candidates: DetectedFrame[];
}

export interface SegmentItem {
  index: number;
  path: string;
}

export const uploadVideo = async (file: File): Promise<string> => {
  const form = new FormData();
  form.append("file", file);
  const { data } = await api.post("/sessions/upload", form);
  return data.session_id;
};

export const detectPauses = async (
  sessionId: string,
  count: number
): Promise<DetectResponse> => {
  const { data } = await api.post(`/sessions/${sessionId}/detect?count=${count}`);
  return data;
};

export const confirmFrames = async (
  sessionId: string,
  selectedIndices: number[],
  candidateIndices: number[],
  manualIndices: number[]
): Promise<{ data: { confirmed: number; frame_count: number } }> => {
  return api.post(`/sessions/${sessionId}/confirm`, {
    selected_indices: selectedIndices,
    candidate_indices: candidateIndices,
    manual_indices: manualIndices,
  });
};

export interface CapturedFrame {
  index: number;
  timestamp: number;
  filename: string;
  width: number;
  height: number;
}

export const captureFrame = async (
  sessionId: string,
  timestamp: number
): Promise<CapturedFrame> => {
  const { data } = await api.post(`/sessions/${sessionId}/frame?timestamp=${timestamp}`);
  return data;
};

export const videoUrl = (sessionId: string): string =>
  `http://localhost:8000/sessions/${sessionId}/video`;

export const runSegmentation = async (sessionId: string): Promise<SegmentItem[]> => {
  const { data } = await api.post(`/sessions/${sessionId}/segment`);
  return data.items;
};

export const frameDownloadUrl = (sessionId: string, frameIndex: number): string =>
  `http://localhost:8000/sessions/${sessionId}/frames/${frameIndex}/download`;

export const allFramesDownloadUrl = (sessionId: string): string =>
  `http://localhost:8000/sessions/${sessionId}/frames/download-all`;

export const thumbnailUrl = (filename: string): string =>
  `http://localhost:8000/thumbnails/${filename}`;

export const isPortrait = (frames: DetectedFrame[]): boolean =>
  frames.length > 0 && frames[0].height > frames[0].width;

export const downloadUrl = (sessionId: string, itemIndex: number): string =>
  `http://localhost:8000/sessions/${sessionId}/items/${itemIndex}/download`;

export const downloadAllItemsUrl = (sessionId: string): string =>
  `http://localhost:8000/sessions/${sessionId}/items/download-all`;

export const resegmentItem = async (sessionId: string, itemIndex: number): Promise<void> => {
  await api.post(`/sessions/${sessionId}/items/${itemIndex}/segment`);
};

export const itemFrameUrl = (sessionId: string, itemIndex: number): string =>
  `http://localhost:8000/sessions/${sessionId}/items/${itemIndex}/frame`;

export const fixItem = async (
  sessionId: string,
  itemIndex: number,
  maskBlob: Blob,
  smoothPx: number
): Promise<void> => {
  const form = new FormData();
  form.append("mask", maskBlob, "mask.png");
  await api.post(`/sessions/${sessionId}/items/${itemIndex}/fix?smooth_px=${smoothPx}`, form);
};
