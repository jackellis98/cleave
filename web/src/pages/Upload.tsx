import React, { useState } from "react";
import { useNavigate } from "react-router-dom";
import { uploadVideo, detectPauses } from "../api/client";

function CleaverAnim() {
  return (
    <div className="cleaver-anim">
      {/*
        Cleaver: handle on left aligned to spine (top), blade drops down to the right.
        Rotates around handle pivot (upper-left).
      */}
      <svg viewBox="0 0 112 58" width="100" height="52" xmlns="http://www.w3.org/2000/svg">
        {/* Handle — thin, top-left, aligned with spine */}
        <path d="M 4,8 C 4,3 32,3 33,8 L 33,24 C 32,29 4,29 4,24 Z" fill="#345B3E" />
        {/* Rivets */}
        <circle cx="13" cy="16" r="2" fill="#8BB38A" />
        <circle cx="24" cy="16" r="2" fill="#8BB38A" />
        {/* Bolster */}
        <rect x="32" y="6" width="7" height="20" rx="1" fill="#8BB38A" />
        {/* Blade — wide, tall, extends well below handle */}
        <path d="M 38,6 L 108,6 L 108,50 Q 74,54 38,52 Z" fill="#2d6a2d" />
        {/* Spine */}
        <rect x="38" y="6" width="70" height="5" rx="1" fill="#345B3E" />
        {/* Hole — upper far corner of blade */}
        <circle cx="98" cy="18" r="5" fill="#faf9f6" />
      </svg>
    </div>
  );
}

export default function Upload() {
  const navigate = useNavigate();
  const [file, setFile] = useState<File | null>(null);
  const [count, setCount] = useState(1);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!file) return;

    setLoading(true);
    setError(null);

    try {
      const sessionId = await uploadVideo(file);
      const result = await detectPauses(sessionId, count);
      navigate("/review", { state: { sessionId, result, count } });
    } catch (err: any) {
      setError(err.response?.data?.detail ?? "Something went wrong.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="page">
      <h1 className="title">Cleave</h1>
      <p className="subtitle">Extract objects from video, one frame at a time.</p>

      <form className="upload-form" onSubmit={handleSubmit}>
        <label className="file-drop">
          <input
            type="file"
            accept=".mov,.mp4,.avi"
            onChange={(e) => setFile(e.target.files?.[0] ?? null)}
          />
          {file ? file.name : "Choose a video file"}
        </label>

        <label className="field">
          <span>Number of objects</span>
          <input
            type="number"
            min={1}
            value={count}
            onChange={(e) => setCount(Number(e.target.value))}
          />
        </label>

        {error && <p className="error">{error}</p>}

        <div className="detect-row">
          <button className="btn-primary" type="submit" disabled={!file || loading}>
            {loading ? "Detecting…" : "Run detection"}
          </button>
          {loading && <CleaverAnim />}
        </div>
      </form>
    </div>
  );
}
