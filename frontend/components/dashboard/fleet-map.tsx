"use client";

import {
  MapContainer,
  TileLayer,
  CircleMarker,
  Polyline,
  Popup,
} from "react-leaflet";
import "leaflet/dist/leaflet.css";
import type { MapMarker } from "@/lib/api";

/* Real geospatial fleet map (Leaflet + dark CARTO tiles).
   Machine positions come from each unit's latest rental GPS fix;
   red dashed polylines connect off-site machines (>50km) to their
   assigned site. Rented/overdue units render above available ones
   so overlapping site clusters stay readable. */

const STATUS_COLOR: Record<string, string> = {
  available: "#00ff00",
  rented: "#ffcd00",
  overdue: "#ff0000",
};

function MarkerPopup({ m }: { m: MapMarker }) {
  return (
    <Popup>
      <div style={{ fontFamily: "var(--font-jetbrains)", fontSize: 12 }}>
        <strong>{m.equipmentId}</strong>
        <br />
        {m.type} · {m.model}
        <br />
        Site: {m.siteCity ?? "unassigned"} ({m.siteId ?? "—"})
        <br />
        {m.deviationKm != null && m.deviationKm > 50 && (
          <>
            <span style={{ color: "#d32f2f", fontWeight: 700 }}>
              {Math.round(m.deviationKm)} km off-site
            </span>
            <br />
          </>
        )}
        Status: <strong>{m.status.toUpperCase()}</strong>
        {!m.operatorAssigned && (
          <>
            <br />
            <span style={{ color: "#d32f2f" }}>⚠ no operator assigned</span>
          </>
        )}
      </div>
    </Popup>
  );
}

export function FleetMap({ markers }: { markers: MapMarker[] }) {
  const deviants = markers.filter((m) => (m.deviationKm ?? 0) > 50);
  /* Draw order = z-order: available lowest, then rented, then overdue/deviant */
  const available = markers.filter(
    (m) => m.status === "available" && (m.deviationKm ?? 0) <= 50
  );
  const rented = markers.filter(
    (m) => m.status === "rented" && (m.deviationKm ?? 0) <= 50
  );
  const overdue = markers.filter(
    (m) => m.status === "overdue" && (m.deviationKm ?? 0) <= 50
  );

  const layerFor = (list: MapMarker[], radius: number) =>
    list.map((m) => (
      <CircleMarker
        key={m.equipmentId}
        center={[m.gpsLat, m.gpsLng]}
        radius={radius}
        pathOptions={{
          color: "#171309",
          weight: 1,
          fillColor: STATUS_COLOR[m.status] ?? "#9a9078",
          fillOpacity: 0.9,
        }}
      >
        <MarkerPopup m={m} />
      </CircleMarker>
    ));

  return (
    <div className="flex-1 relative min-h-[400px]">
      <MapContainer
        center={[22.5, 79]}
        zoom={5}
        minZoom={4}
        className="absolute inset-0 w-full h-full"
        style={{ background: "#171309" }}
        scrollWheelZoom
      >
        <TileLayer
          attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> &copy; <a href="https://carto.com/attributions">CARTO</a>'
          url="https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png"
        />

        {/* Deviation lines: assigned site -> actual GPS position */}
        {deviants.map(
          (m) =>
            m.siteLat != null &&
            m.siteLng != null && (
              <Polyline
                key={`line-${m.equipmentId}`}
                positions={[
                  [m.siteLat, m.siteLng],
                  [m.gpsLat, m.gpsLng],
                ]}
                pathOptions={{
                  color: "#ffb4ab",
                  weight: 2,
                  dashArray: "6 6",
                }}
              />
            )
        )}

        {/* Assigned-site anchors for deviants */}
        {deviants.map(
          (m) =>
            m.siteLat != null &&
            m.siteLng != null && (
              <CircleMarker
                key={`site-${m.equipmentId}`}
                center={[m.siteLat, m.siteLng]}
                radius={5}
                pathOptions={{
                  color: "#171309",
                  weight: 1,
                  fillColor: "#c8c6c5",
                  fillOpacity: 0.9,
                }}
              >
                <Popup>
                  <div style={{ fontFamily: "var(--font-jetbrains)", fontSize: 12 }}>
                    Assigned site of <strong>{m.equipmentId}</strong>
                    <br />
                    {m.siteCity} ({m.siteId})
                  </div>
                </Popup>
              </CircleMarker>
            )
        )}

        {layerFor(available, 5)}
        {layerFor(rented, 6)}
        {layerFor(overdue, 7)}

        {/* Deviant machines on top, biggest */}
        {deviants.map((m) => (
          <CircleMarker
            key={`dev-${m.equipmentId}`}
            center={[m.gpsLat, m.gpsLng]}
            radius={8}
            pathOptions={{
              color: "#ffb4ab",
              weight: 2,
              fillColor: "#ff0000",
              fillOpacity: 0.95,
            }}
          >
            <MarkerPopup m={m} />
          </CircleMarker>
        ))}
      </MapContainer>

      {/* Legend */}
      <div className="absolute bottom-3 left-3 flex gap-4 bg-background/90 border border-border px-3 py-2 z-[1000]">
        <span className="flex items-center gap-1.5 text-[10px] label-caps text-secondary-foreground">
          <span className="w-2 h-2 rounded-full bg-status-green inline-block" />
          Available
        </span>
        <span className="flex items-center gap-1.5 text-[10px] label-caps text-secondary-foreground">
          <span className="w-2 h-2 rounded-full bg-status-yellow inline-block" />
          Rented
        </span>
        <span className="flex items-center gap-1.5 text-[10px] label-caps text-secondary-foreground">
          <span className="w-2 h-2 rounded-full bg-status-red inline-block" />
          Overdue / &gt;50km off-site
        </span>
      </div>
    </div>
  );
}
