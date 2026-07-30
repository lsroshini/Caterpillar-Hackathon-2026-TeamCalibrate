"use client";

import { useEffect, useRef } from "react";
import QRCode from "qrcode";

/* Renders a scannable asset tag for one machine. The QR payload is just the
   raw equipment ID (e.g. "EQX0042") — the same string a physical barcode
   sticker would carry — so any scanner (this app's or a generic phone
   camera) reads back exactly the ID used everywhere else in the system. */

export function EquipmentQrCode({
  equipmentId,
  size = 176,
}: {
  equipmentId: string;
  size?: number;
}) {
  const canvasRef = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    if (!canvasRef.current) return;
    QRCode.toCanvas(canvasRef.current, equipmentId, {
      width: size,
      margin: 1,
      color: { dark: "#000000", light: "#ffffff" },
    }).catch(() => {});
  }, [equipmentId, size]);

  function download() {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const link = document.createElement("a");
    link.download = `${equipmentId}-asset-tag.png`;
    link.href = canvas.toDataURL("image/png");
    link.click();
  }

  return (
    <div className="flex flex-col items-center gap-3">
      {/* QR modules must stay black-on-white regardless of app theme —
          inverting colors breaks scan reliability on real cameras. */}
      <div className="bg-white p-3 border border-border">
        <canvas ref={canvasRef} width={size} height={size} />
      </div>
      <span className="data-mono text-sm text-foreground">{equipmentId}</span>
      <button
        onClick={download}
        className="flex items-center gap-1.5 border border-border text-secondary-foreground hover:border-primary hover:text-primary transition-colors label-caps px-3 py-1.5"
      >
        <span className="material-symbols-outlined text-[16px]">download</span>
        Download Tag
      </button>
    </div>
  );
}
