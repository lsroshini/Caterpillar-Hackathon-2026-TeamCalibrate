"use client";

import { useEffect, useRef, useState } from "react";
import jsQR from "jsqr";

/* Opens the device camera and decodes QR frames in real time (jsQR against
   a canvas snapshot of each video frame). No network calls, no external
   scanning API — everything happens in the browser. */

export function QrScanner({
  onScan,
  onClose,
}: {
  onScan: (data: string) => void;
  onClose: () => void;
}) {
  const videoRef = useRef<HTMLVideoElement>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const rafRef = useRef<number | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;

    async function start() {
      try {
        const stream = await navigator.mediaDevices.getUserMedia({
          video: { facingMode: "environment" },
        });
        if (cancelled) {
          stream.getTracks().forEach((t) => t.stop());
          return;
        }
        streamRef.current = stream;
        if (videoRef.current) {
          videoRef.current.srcObject = stream;
          await videoRef.current.play();
        }
        tick();
      } catch {
        setError(
          "Camera unavailable — grant camera permission or use manual entry."
        );
      }
    }

    function tick() {
      const video = videoRef.current;
      const canvas = canvasRef.current;
      if (!video || !canvas || video.readyState !== video.HAVE_ENOUGH_DATA) {
        rafRef.current = requestAnimationFrame(tick);
        return;
      }
      canvas.width = video.videoWidth;
      canvas.height = video.videoHeight;
      const ctx = canvas.getContext("2d", { willReadFrequently: true });
      if (!ctx) return;
      ctx.drawImage(video, 0, 0, canvas.width, canvas.height);
      const frame = ctx.getImageData(0, 0, canvas.width, canvas.height);
      const code = jsQR(frame.data, frame.width, frame.height);
      if (code?.data) {
        onScan(code.data);
        return;
      }
      rafRef.current = requestAnimationFrame(tick);
    }

    start();

    return () => {
      cancelled = true;
      if (rafRef.current) cancelAnimationFrame(rafRef.current);
      streamRef.current?.getTracks().forEach((t) => t.stop());
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return (
    <div className="fixed inset-0 z-[2000] bg-black/90 flex items-center justify-center p-4">
      <div className="bg-panel border border-border max-w-md w-full">
        <div className="flex justify-between items-center p-4 border-b border-border">
          <h3 className="label-caps text-foreground flex items-center gap-2">
            <span className="material-symbols-outlined text-primary text-[18px]">
              qr_code_scanner
            </span>
            Scan Equipment QR
          </h3>
          <button
            onClick={onClose}
            className="text-secondary-foreground hover:text-foreground"
          >
            <span className="material-symbols-outlined">close</span>
          </button>
        </div>
        <div className="p-4">
          {error ? (
            <div className="text-sm text-error p-6 text-center">{error}</div>
          ) : (
            <div className="relative aspect-square bg-black overflow-hidden">
              <video
                ref={videoRef}
                className="w-full h-full object-cover"
                muted
                playsInline
              />
              {/* Scan-target frame */}
              <div className="absolute inset-8 border-2 border-primary/70" />
            </div>
          )}
          <canvas ref={canvasRef} className="hidden" />
          <p className="text-xs text-muted-foreground mt-3 text-center">
            Point the camera at the equipment&apos;s printed QR tag.
          </p>
        </div>
      </div>
    </div>
  );
}
