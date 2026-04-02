import React, { useEffect, useRef, useState, useCallback } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { itemFrameUrl, downloadUrl, fixItem, SegmentItem } from "../api/client";

interface FixState {
  sessionId: string;
  itemIndex: number;
  items: SegmentItem[];
}

type Mode = "brush" | "erase" | "trace";

const MAX_UNDO = 20;

export default function Fix() {
  const navigate = useNavigate();
  const { state } = useLocation() as { state: FixState };
  const { sessionId, itemIndex, items } = state;

  const compositeRef = useRef<HTMLCanvasElement>(null);
  const overlayRef = useRef<HTMLCanvasElement>(null);

  const origPixels = useRef<Uint8ClampedArray | null>(null);
  const maskPixels = useRef<Uint8ClampedArray | null>(null);
  const undoStack = useRef<Uint8ClampedArray[]>([]);
  const canvasW = useRef(0);
  const canvasH = useRef(0);

  const [mode, setMode] = useState<Mode>("brush");
  const [brushSize, setBrushSize] = useState(20);
  const [smoothPx, setSmoothPx] = useState(3);
  const [zoom, setZoom] = useState(60);
  const [applying, setApplying] = useState(false);
  const [error, setError] = useState("");
  const [loaded, setLoaded] = useState(false);
  const [canUndo, setCanUndo] = useState(false);

  const drawing = useRef(false);
  const lastPos = useRef<{ x: number; y: number } | null>(null);
  const tracePoints = useRef<{ x: number; y: number }[]>([]);

  const drawComposite = useCallback(() => {
    const canvas = compositeRef.current;
    if (!canvas || !origPixels.current || !maskPixels.current) return;
    const ctx = canvas.getContext("2d")!;
    const w = canvasW.current;
    const h = canvasH.current;
    const imageData = ctx.createImageData(w, h);
    const data = imageData.data;
    const orig = origPixels.current;
    const mask = maskPixels.current;

    for (let i = 0; i < w * h; i++) {
      const o = i * 4;
      if (mask[i] > 128) {
        data[o] = orig[o];
        data[o + 1] = orig[o + 1];
        data[o + 2] = orig[o + 2];
        data[o + 3] = 255;
      } else {
        data[o] = orig[o] * 0.2;
        data[o + 1] = orig[o + 1] * 0.2;
        data[o + 2] = orig[o + 2] * 0.2;
        data[o + 3] = 255;
      }
    }
    ctx.putImageData(imageData, 0, 0);
  }, []);

  const pushUndo = useCallback(() => {
    if (!maskPixels.current) return;
    const snapshot = maskPixels.current.slice() as Uint8ClampedArray;
    undoStack.current.push(snapshot);
    if (undoStack.current.length > MAX_UNDO) undoStack.current.shift();
    setCanUndo(true);
  }, []);

  const handleUndo = useCallback(() => {
    const snapshot = undoStack.current.pop();
    if (!snapshot) return;
    maskPixels.current = snapshot;
    setCanUndo(undoStack.current.length > 0);
    drawComposite();
  }, [drawComposite]);

  useEffect(() => {
    const frameImg = new Image();
    const maskImg = new Image();
    let frameLoaded = false;
    let maskLoaded = false;

    const tryInit = () => {
      if (!frameLoaded || !maskLoaded) return;
      const canvas = compositeRef.current;
      if (!canvas) return;
      const ctx = canvas.getContext("2d")!;

      const w = frameImg.naturalWidth;
      const h = frameImg.naturalHeight;
      canvas.width = w;
      canvas.height = h;
      overlayRef.current!.width = w;
      overlayRef.current!.height = h;
      canvasW.current = w;
      canvasH.current = h;

      ctx.drawImage(frameImg, 0, 0);
      const origData = ctx.getImageData(0, 0, w, h);
      origPixels.current = origData.data.slice() as Uint8ClampedArray;

      ctx.clearRect(0, 0, w, h);
      ctx.drawImage(maskImg, 0, 0, w, h);
      const maskData = ctx.getImageData(0, 0, w, h);
      maskPixels.current = new Uint8ClampedArray(w * h);
      for (let i = 0; i < w * h; i++) {
        maskPixels.current[i] = maskData.data[i * 4 + 3];
      }

      drawComposite();
      setLoaded(true);
    };

    frameImg.crossOrigin = "anonymous";
    frameImg.onload = () => { frameLoaded = true; tryInit(); };
    frameImg.src = itemFrameUrl(sessionId, itemIndex);

    maskImg.crossOrigin = "anonymous";
    maskImg.onload = () => { maskLoaded = true; tryInit(); };
    maskImg.src = `${downloadUrl(sessionId, itemIndex)}?t=${Date.now()}`;
  }, [sessionId, itemIndex, drawComposite]);

  const getCanvasPos = (e: React.MouseEvent<HTMLCanvasElement>) => {
    const canvas = compositeRef.current!;
    const rect = canvas.getBoundingClientRect();
    const scaleX = canvasW.current / rect.width;
    const scaleY = canvasH.current / rect.height;
    return {
      x: (e.clientX - rect.left) * scaleX,
      y: (e.clientY - rect.top) * scaleY,
    };
  };

  const paintCircle = (cx: number, cy: number, restore: boolean) => {
    if (!maskPixels.current) return;
    const w = canvasW.current;
    const h = canvasH.current;
    const r = brushSize;
    const mask = maskPixels.current;
    const val = restore ? 255 : 0;

    for (let py = Math.max(0, Math.floor(cy - r)); py <= Math.min(h - 1, Math.ceil(cy + r)); py++) {
      for (let px = Math.max(0, Math.floor(cx - r)); px <= Math.min(w - 1, Math.ceil(cx + r)); px++) {
        if ((px - cx) ** 2 + (py - cy) ** 2 <= r * r) {
          mask[py * w + px] = val;
        }
      }
    }
  };

  const paintLine = (from: { x: number; y: number }, to: { x: number; y: number }, restore: boolean) => {
    const dist = Math.sqrt((to.x - from.x) ** 2 + (to.y - from.y) ** 2);
    const steps = Math.max(1, Math.ceil(dist / (brushSize / 2)));
    for (let i = 0; i <= steps; i++) {
      const t = i / steps;
      paintCircle(from.x + (to.x - from.x) * t, from.y + (to.y - from.y) * t, restore);
    }
  };

  const applyTrace = useCallback(() => {
    if (!maskPixels.current || tracePoints.current.length < 3) return;
    pushUndo();
    const w = canvasW.current;
    const h = canvasH.current;
    const pts = tracePoints.current;

    const outline = new Uint8Array(w * h);
    for (let i = 0; i < pts.length; i++) {
      const from = pts[i];
      const to = pts[(i + 1) % pts.length];
      const dist = Math.sqrt((to.x - from.x) ** 2 + (to.y - from.y) ** 2);
      const steps = Math.max(1, Math.ceil(dist));
      for (let s = 0; s <= steps; s++) {
        const t = s / steps;
        const x = Math.round(from.x + (to.x - from.x) * t);
        const y = Math.round(from.y + (to.y - from.y) * t);
        if (x >= 0 && x < w && y >= 0 && y < h) {
          outline[y * w + x] = 1;
        }
      }
    }

    const visited = new Uint8Array(w * h);
    const queue: number[] = [];
    const seeds = [0, w - 1, (h - 1) * w, (h - 1) * w + w - 1];
    for (const s of seeds) {
      if (!outline[s] && !visited[s]) {
        visited[s] = 1;
        queue.push(s);
      }
    }
    while (queue.length > 0) {
      const idx = queue.pop()!;
      const x = idx % w;
      const y = Math.floor(idx / w);
      const neighbors = [
        x > 0 ? idx - 1 : -1,
        x < w - 1 ? idx + 1 : -1,
        y > 0 ? idx - w : -1,
        y < h - 1 ? idx + w : -1,
      ];
      for (const n of neighbors) {
        if (n >= 0 && !outline[n] && !visited[n]) {
          visited[n] = 1;
          queue.push(n);
        }
      }
    }

    const mask = maskPixels.current;
    for (let i = 0; i < w * h; i++) {
      mask[i] = visited[i] ? 0 : 255;
    }

    overlayRef.current!.getContext("2d")!.clearRect(0, 0, w, h);
    tracePoints.current = [];
    drawComposite();
  }, [drawComposite, pushUndo]);

  const onMouseDown = (e: React.MouseEvent<HTMLCanvasElement>) => {
    drawing.current = true;
    const pos = getCanvasPos(e);

    if (mode === "trace") {
      tracePoints.current = [pos];
      const ctx = overlayRef.current!.getContext("2d")!;
      ctx.clearRect(0, 0, canvasW.current, canvasH.current);
      ctx.beginPath();
      ctx.moveTo(pos.x, pos.y);
      ctx.strokeStyle = "#ff3300";
      ctx.lineWidth = 2;
    } else {
      pushUndo();
      paintCircle(pos.x, pos.y, mode === "brush");
      drawComposite();
      lastPos.current = pos;
    }
  };

  const onMouseMove = (e: React.MouseEvent<HTMLCanvasElement>) => {
    if (!drawing.current) return;
    const pos = getCanvasPos(e);

    if (mode === "trace") {
      tracePoints.current.push(pos);
      const ctx = overlayRef.current!.getContext("2d")!;
      ctx.lineTo(pos.x, pos.y);
      ctx.stroke();
    } else {
      if (lastPos.current) {
        paintLine(lastPos.current, pos, mode === "brush");
        drawComposite();
      }
      lastPos.current = pos;
    }
  };

  const onMouseUp = () => {
    if (!drawing.current) return;
    drawing.current = false;
    if (mode === "trace" && tracePoints.current.length > 2) {
      const ctx = overlayRef.current!.getContext("2d")!;
      ctx.closePath();
      ctx.stroke();
      applyTrace();
    }
    lastPos.current = null;
  };

  const handleApply = async () => {
    if (!maskPixels.current) return;
    setApplying(true);
    setError("");

    const w = canvasW.current;
    const h = canvasH.current;
    const offscreen = document.createElement("canvas");
    offscreen.width = w;
    offscreen.height = h;
    const ctx = offscreen.getContext("2d")!;
    const imgData = ctx.createImageData(w, h);
    const mask = maskPixels.current;
    for (let i = 0; i < w * h; i++) {
      const o = i * 4;
      imgData.data[o] = mask[i];
      imgData.data[o + 1] = mask[i];
      imgData.data[o + 2] = mask[i];
      imgData.data[o + 3] = 255;
    }
    ctx.putImageData(imgData, 0, 0);

    offscreen.toBlob(async (blob) => {
      if (!blob) { setError("Failed to create mask."); setApplying(false); return; }
      try {
        await fixItem(sessionId, itemIndex, blob, smoothPx);
        navigate("/results", { state: { sessionId, items } });
      } catch {
        setError("Failed to apply fix.");
        setApplying(false);
      }
    }, "image/png");
  };

  return (
    <div className="page">
      <h2>Fix item {itemIndex + 1}</h2>
      <p className="subtitle">Bright areas will be kept; dark areas will be removed.</p>

      <div className="fix-toolbar">
        <div className="fix-modes">
          <button
            className={mode === "brush" ? "btn-primary" : "btn-secondary"}
            onClick={() => setMode("brush")}
          >
            Restore
          </button>
          <button
            className={mode === "erase" ? "btn-primary" : "btn-secondary"}
            onClick={() => setMode("erase")}
          >
            Erase
          </button>
          <button
            className={mode === "trace" ? "btn-primary" : "btn-secondary"}
            onClick={() => setMode("trace")}
          >
            Trace
          </button>
          <button
            className="btn-secondary"
            onClick={handleUndo}
            disabled={!canUndo}
          >
            Undo
          </button>
        </div>

        {mode !== "trace" && (
          <label className="fix-slider">
            Brush: {brushSize}px
            <input
              type="range"
              min={2}
              max={80}
              value={brushSize}
              onChange={(e) => setBrushSize(Number(e.target.value))}
            />
          </label>
        )}

        <label className="fix-slider">
          Smoothing: {smoothPx}px
          <input
            type="range"
            min={0}
            max={20}
            value={smoothPx}
            onChange={(e) => setSmoothPx(Number(e.target.value))}
          />
        </label>

        <label className="fix-slider">
          Size: {zoom}%
          <input
            type="range"
            min={20}
            max={100}
            step={5}
            value={zoom}
            onChange={(e) => setZoom(Number(e.target.value))}
          />
        </label>
      </div>

      <div className="fix-canvas-wrap" style={{ width: `${zoom}%` }}>
        {!loaded && <p className="subtitle">Loading...</p>}
        <canvas
          ref={compositeRef}
          className="fix-canvas"
          onMouseDown={onMouseDown}
          onMouseMove={onMouseMove}
          onMouseUp={onMouseUp}
          onMouseLeave={onMouseUp}
          style={{ cursor: "crosshair", display: loaded ? "block" : "none" }}
        />
        <canvas
          ref={overlayRef}
          className="fix-canvas fix-overlay"
          style={{ pointerEvents: "none", display: loaded ? "block" : "none" }}
        />
      </div>

      {error && <p className="error">{error}</p>}

      <div className="actions">
        <button className="btn-primary" onClick={handleApply} disabled={applying || !loaded}>
          {applying ? "Applying..." : "Apply"}
        </button>
        <button
          className="btn-secondary"
          onClick={() => navigate("/results", { state: { sessionId, items } })}
        >
          Cancel
        </button>
        <button className="btn-secondary" onClick={() => navigate("/")}>
          Start over
        </button>
      </div>
    </div>
  );
}
