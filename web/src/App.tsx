import React from "react";
import { BrowserRouter, Routes, Route } from "react-router-dom";
import Upload from "./pages/Upload";
import Review from "./pages/Review";
import Frames from "./pages/Frames";
import Results from "./pages/Results";
import Fix from "./pages/Fix";
import "./App.css";

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<Upload />} />
        <Route path="/review" element={<Review />} />
        <Route path="/frames" element={<Frames />} />
        <Route path="/results" element={<Results />} />
        <Route path="/fix" element={<Fix />} />
      </Routes>
    </BrowserRouter>
  );
}
