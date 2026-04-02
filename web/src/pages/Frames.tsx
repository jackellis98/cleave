import React, { useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { runSegmentation, frameDownloadUrl, allFramesDownloadUrl } from "../api/client";

export default function Frames() {
  const navigate = useNavigate();
  const { state } = useLocation() as {
    state: { sessionId: string; frameCount: number };
  };
  const { sessionId, frameCount } = state;

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const indices = Array.from({ length: frameCount }, (_, i) => i);

  const handleSegment = async () => {
    setLoading(true);
    setError(null);
    try {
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
      <h2>Your frames</h2>
      <p className="subtitle">
        {frameCount} frame{frameCount !== 1 ? "s" : ""} confirmed. Download as-is or remove backgrounds.
      </p>

      <div className="frames-grid">
        {indices.map((i) => (
          <div key={i} className="frame-dl-card">
            <div className="frame-dl-preview">
              <img
                src={frameDownloadUrl(sessionId, i)}
                alt={`Frame ${i + 1}`}
              />
            </div>
            <a
              className="btn-secondary"
              href={frameDownloadUrl(sessionId, i)}
              download
            >
              Download
            </a>
          </div>
        ))}
      </div>

      {error && <p className="error">{error}</p>}

      <div className="actions frames-actions">
        <button
          className="btn-primary"
          onClick={handleSegment}
          disabled={loading}
        >
          {loading ? "Processing…" : "Remove backgrounds"}
        </button>
        <a
          className="btn-secondary"
          href={allFramesDownloadUrl(sessionId)}
          download
        >
          Download all frames
        </a>
        <button className="btn-secondary" onClick={() => navigate("/")}>
          Start over
        </button>
      </div>
    </div>
  );
}
