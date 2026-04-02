import React, { useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { confirmFrames, runSegmentation, thumbnailUrl, isPortrait, DetectResponse } from "../api/client";

export default function Review() {
  const navigate = useNavigate();
  const { state } = useLocation() as {
    state: { sessionId: string; result: DetectResponse; count: number };
  };
  const { sessionId, result } = state;
  const portrait = isPortrait([...result.selected, ...result.candidates]);

  const [selected, setSelected] = useState<Set<number>>(
    new Set(result.selected.map((f) => f.index))
  );
  const [candidates, setCandidates] = useState<Set<number>>(new Set());
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const toggle = (
    index: number,
    set: Set<number>,
    setFn: React.Dispatch<React.SetStateAction<Set<number>>>
  ) => {
    const next = new Set(set);
    next.has(index) ? next.delete(index) : next.add(index);
    setFn(next);
  };

  const handleSegment = async () => {
    setLoading(true);
    setError(null);
    try {
      await confirmFrames(sessionId, Array.from(selected), Array.from(candidates));
      const items = await runSegmentation(sessionId);
      navigate("/results", { state: { sessionId, items } });
    } catch (err: any) {
      const detail = err.response?.data?.detail;
      setError(typeof detail === "string" ? detail : "Something went wrong.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="page">
      <h2>Review frames</h2>
      <p className="subtitle">Select the frames you want to segment.</p>

      {result.selected.length > 0 && (
        <>
          <h3>Auto-selected</h3>
          <div className={`frame-grid ${portrait ? "portrait" : "landscape"}`}>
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
          <div className={`frame-grid ${portrait ? "portrait" : "landscape"}`}>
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

      {error && <p className="error">{error}</p>}

      <div className="actions">
        <button className="btn-primary" onClick={handleSegment} disabled={loading}>
          {loading ? "Processing…" : "Segment selected"}
        </button>
      </div>
    </div>
  );
}
