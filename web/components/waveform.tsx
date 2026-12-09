"use client";

import { useEffect, useRef } from "react";

function reducedMotion(): boolean {
  return (
    typeof window.matchMedia === "function" &&
    window.matchMedia("(prefers-reduced-motion: reduce)").matches
  );
}

export function Waveform({
  analyser,
  active,
}: {
  analyser: AnalyserNode | null;
  active: boolean;
}) {
  const canvasRef = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) {
      return;
    }
    const context = canvas.getContext("2d");
    if (!context) {
      return;
    }

    const reduced = reducedMotion();
    let frame = 0;
    let stopped = false;
    let last = 0;

    const paint = () => {
      const cssWidth = canvas.clientWidth || canvas.width;
      const cssHeight = canvas.clientHeight || canvas.height;
      if (cssWidth === 0 || cssHeight === 0) {
        return;
      }
      const dpr = window.devicePixelRatio || 1;
      const nextWidth = Math.floor(cssWidth * dpr);
      const nextHeight = Math.floor(cssHeight * dpr);
      if (canvas.width !== nextWidth || canvas.height !== nextHeight) {
        canvas.width = nextWidth;
        canvas.height = nextHeight;
      }
      context.setTransform(dpr, 0, 0, dpr, 0, 0);
      context.clearRect(0, 0, cssWidth, cssHeight);
      context.fillStyle = "#9fd4ff";
      if (!active || !analyser) {
        context.fillRect(0, cssHeight / 2, cssWidth, 2);
        return;
      }
      const data = new Uint8Array(analyser.fftSize);
      analyser.getByteTimeDomainData(data);
      const bars = reduced ? 1 : 40;
      const step = Math.max(1, Math.floor(data.length / bars));
      for (let index = 0; index < bars; index += 1) {
        let peak = 0;
        for (let sampleIndex = 0; sampleIndex < step; sampleIndex += 1) {
          const sample = data[index * step + sampleIndex] ?? 128;
          peak = Math.max(peak, Math.abs(sample - 128));
        }
        const barHeight = Math.max(2, (peak / 128) * cssHeight);
        const slot = cssWidth / bars;
        context.fillRect(
          index * slot + 2,
          (cssHeight - barHeight) / 2,
          Math.max(2, slot - 4),
          barHeight,
        );
      }
    };

    const loop = (now: number) => {
      if (stopped) {
        return;
      }
      frame = window.requestAnimationFrame(loop);
      if (reduced && now - last < 500) {
        return;
      }
      last = now;
      paint();
    };

    paint();
    if (active && analyser) {
      frame = window.requestAnimationFrame(loop);
    }
    return () => {
      stopped = true;
      window.cancelAnimationFrame(frame);
    };
  }, [active, analyser]);

  return (
    <canvas
      ref={canvasRef}
      className="waveform"
      width={640}
      height={96}
      role="img"
      aria-label={active ? "Live audio waveform" : "Audio waveform idle"}
    />
  );
}
