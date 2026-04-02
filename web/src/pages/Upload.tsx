import React, { useState } from "react";
import { useNavigate } from "react-router-dom";
import { uploadVideo, detectPauses } from "../api/client";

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

        <button className="btn-primary" type="submit" disabled={!file || loading}>
          {loading ? "Detecting…" : "Run detection"}
        </button>
      </form>
    </div>
  );
}
