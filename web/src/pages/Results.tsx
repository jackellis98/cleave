import React from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { downloadUrl, downloadAllItemsUrl, SegmentItem } from "../api/client";

export default function Results() {
  const navigate = useNavigate();
  const { state } = useLocation() as {
    state: { sessionId: string; items: SegmentItem[] };
  };
  const { sessionId, items } = state;

  return (
    <div className="page">
      <h2>Done</h2>
      <p className="subtitle">{items.length} item{items.length !== 1 ? "s" : ""} ready to download.</p>

      <div className="results-grid">
        {items.map((item) => (
          <div key={item.index} className="result-card">
            <div className="result-preview">
              <img
                src={downloadUrl(sessionId, item.index)}
                alt={`Item ${item.index + 1}`}
              />
            </div>
            <a
              className="btn-secondary"
              href={downloadUrl(sessionId, item.index)}
              download
            >
              Download
            </a>
          </div>
        ))}
      </div>

      <div className="actions">
        <button className="btn-primary" onClick={() => navigate("/")}>
          Start over
        </button>
        <a className="btn-secondary" href={downloadAllItemsUrl(sessionId)} download>
          Download all
        </a>
      </div>
    </div>
  );
}
