import React, { useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { downloadUrl, downloadAllItemsUrl, resegmentItem, SegmentItem } from "../api/client";

export default function Results() {
  const navigate = useNavigate();
  const { state } = useLocation() as {
    state: { sessionId: string; items: SegmentItem[] };
  };
  const { sessionId, items } = state;

  // Per-item cache-bust timestamp so re-run forces image refresh
  const [cacheBust, setCacheBust] = useState<Record<number, number>>({});
  const [rerunning, setRerunning] = useState<Record<number, boolean>>({});

  const handleRerun = async (itemIndex: number) => {
    setRerunning((prev) => ({ ...prev, [itemIndex]: true }));
    try {
      await resegmentItem(sessionId, itemIndex);
      setCacheBust((prev) => ({ ...prev, [itemIndex]: Date.now() }));
    } finally {
      setRerunning((prev) => ({ ...prev, [itemIndex]: false }));
    }
  };

  const imgUrl = (index: number) => {
    const bust = cacheBust[index];
    return bust ? `${downloadUrl(sessionId, index)}?t=${bust}` : downloadUrl(sessionId, index);
  };

  return (
    <div className="page">
      <h2>Done</h2>
      <p className="subtitle">{items.length} item{items.length !== 1 ? "s" : ""} ready to download.</p>

      <div className="results-grid">
        {items.map((item) => (
          <div key={item.index} className="result-card">
            <div className="result-preview">
              <img
                src={imgUrl(item.index)}
                alt={`Item ${item.index + 1}`}
              />
            </div>
            <div className="result-card-actions">
              <a
                className="btn-secondary"
                href={imgUrl(item.index)}
                download
              >
                Download
              </a>
              <button
                className="btn-secondary"
                onClick={() => navigate("/fix", { state: { sessionId, itemIndex: item.index, items } })}
              >
                Fix
              </button>
              <button
                className="btn-secondary"
                onClick={() => handleRerun(item.index)}
                disabled={rerunning[item.index]}
              >
                {rerunning[item.index] ? "..." : "Re-run"}
              </button>
            </div>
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
