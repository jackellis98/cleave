import React, { useRef, useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import {
  confirmFrames,
  captureFrame,
  thumbnailUrl,
  videoUrl,
  isPortrait,
  CapturedFrame,
  DetectResponse,
} from "../api/client";

export default function Review() {
  const navigate = useNavigate();
  const { state } = useLocation() as {
    state: { sessionId: string; result: DetectResponse; count: number };
  };
  const { sessionId, result } = state;

  const [selected, setSelected] = useState<Set<number>>(
    new Set(result.selected.map((f) => f.index))
  );
  const [candidates, setCandidates] = useState<Set<number>>(new Set());
  const [manualFrames, setManualFrames] = useState<CapturedFrame[]>([]);
  const [manualKept, setManualKept] = useState<Set<number>>(new Set());
  const [showScrubber, setShowScrubber] = useState(false);
  const [capturing, setCapturing] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [videoPortrait, setVideoPortrait] = useState(false);
  const videoRef = useRef<HTMLVideoElement>(null);

  const portrait = isPortrait([...result.selected, ...result.candidates]);

  const toggle = (
    index: number,
    set: Set<number>,
    setFn: React.Dispatch<React.SetStateAction<Set<number>>>
  ) => {
    const next = new Set(set);
    next.has(index) ? next.delete(index) : next.add(index);
    setFn(next);
  };

  const handleCapture = async () => {
    if (!videoRef.current) return;
    const timestamp = videoRef.current.currentTime;
    setCapturing(true);
    try {
      const frame = await captureFrame(sessionId, timestamp);
      setManualFrames((prev) => [...prev, frame]);
      setManualKept((prev) => new Set(prev).add(frame.index));
    } catch {
      setError("Could not capture frame at this position.");
    } finally {
      setCapturing(false);
    }
  };

  const handleConfirm = async () => {
    setLoading(true);
    setError(null);
    try {
      const { data } = await confirmFrames(
        sessionId,
        Array.from(selected),
        Array.from(candidates),
        Array.from(manualKept)
      );
      navigate("/frames", { state: { sessionId, frameCount: data.frame_count, portrait } });
    } catch (err: any) {
      const detail = err.response?.data?.detail;
      setError(typeof detail === "string" ? detail : "Something went wrong.");
    } finally {
      setLoading(false);
    }
  };

  const gridClass = `frame-grid ${portrait ? "portrait" : "landscape"}`;

  return (
    <div className="page">
      <h2>Review frames</h2>
      <p className="subtitle">Select the frames you want to segment.</p>

      {result.selected.length > 0 && (
        <>
          <h3>Auto-selected</h3>
          <div className={gridClass}>
            {result.selected.map((frame) => (
              <div
                key={frame.index}
                className={`frame-card ${selected.has(frame.index) ? "active" : ""}`}
                onClick={() => toggle(frame.index, selected, setSelected)}
              >
                <img src={thumbnailUrl(frame.filename)} alt={`Frame ${frame.frame_number}`} />
              </div>
            ))}
          </div>
        </>
      )}

      {result.candidates.length > 0 && (
        <>
          <h3>Other candidates</h3>
          <div className={gridClass}>
            {result.candidates.map((frame) => (
              <div
                key={frame.index}
                className={`frame-card ${candidates.has(frame.index) ? "active" : ""}`}
                onClick={() => toggle(frame.index, candidates, setCandidates)}
              >
                <img src={thumbnailUrl(frame.filename)} alt={`Frame ${frame.frame_number}`} />
              </div>
            ))}
          </div>
        </>
      )}

      {/* ── Video scrubber ── */}
      {showScrubber && (
        <div className="scrubber">
          <h3>Add missing items</h3>
          <video
            ref={videoRef}
            src={videoUrl(sessionId)}
            controls
            className={`scrubber-video${videoPortrait ? " portrait" : ""}`}
            onLoadedMetadata={(e) => {
              const v = e.currentTarget;
              setVideoPortrait(v.videoHeight > v.videoWidth);
            }}
          />
          <button
            className="btn-capture"
            onClick={handleCapture}
            disabled={capturing}
          >
            {capturing ? "Capturing…" : "Capture this frame"}
          </button>

          {manualFrames.length > 0 && (
            <>
              <h3>Manually added</h3>
              <div className={gridClass}>
                {manualFrames.map((frame) => (
                  <div
                    key={frame.index}
                    className={`frame-card ${manualKept.has(frame.index) ? "active" : ""}`}
                    onClick={() => toggle(frame.index, manualKept, setManualKept)}
                  >
                    <img
                      src={thumbnailUrl(frame.filename)}
                      alt={`Manual frame at ${frame.timestamp.toFixed(1)}s`}
                    />
                    <span className="frame-timestamp">{frame.timestamp.toFixed(1)}s</span>
                  </div>
                ))}
              </div>
            </>
          )}
        </div>
      )}

      {error && <p className="error">{error}</p>}

      {/* ── Bottom actions ── */}
      <div className="actions review-actions">
        <button
          className="btn-primary"
          onClick={handleConfirm}
          disabled={loading}
        >
          {loading ? "Processing…" : "Looks good — segment"}
        </button>
        {!showScrubber && (
          <button
            className="btn-secondary"
            onClick={() => setShowScrubber(true)}
          >
            Missing items
          </button>
        )}
        <button className="btn-secondary" onClick={() => navigate("/")}>
          Start over
        </button>
      </div>
    </div>
  );
}
