import { useEffect, useRef, useState } from "react";
import * as maplibregl from "maplibre-gl";
import workerUrl from "maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url";
import "maplibre-gl/dist/maplibre-gl.css";
import { Layers } from "lucide-react";
import { syncMapRoutesAndMarkers } from "../lib/mapLayers";
import type { CandidateRoute, PlaceSuggestion } from "../types/api";

maplibregl.setWorkerUrl(workerUrl);

interface Props {
  theme: "light" | "dark";
  origin?: PlaceSuggestion | null;
  destination?: PlaceSuggestion | null;
  routes: CandidateRoute[];
  selectedRouteId: string | null;
  onSelectRoute: (routeId: string) => void;
}

function buildStyleUrl(theme: "light" | "dark", mapFlavor: "clean" | "street"): string {
  if (mapFlavor === "street") {
    return "https://tiles.openfreemap.org/styles/liberty";
  }
  return theme === "dark"
    ? "https://tiles.openfreemap.org/styles/dark"
    : "https://tiles.openfreemap.org/styles/positron";
}

export function RouteMapWidget({
  theme,
  origin,
  destination,
  routes,
  selectedRouteId,
  onSelectRoute,
}: Props) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const markersRef = useRef<maplibregl.Marker[]>([]);
  const [mapFlavor, setMapFlavor] = useState<"clean" | "street">("clean");

  const styleUrl = buildStyleUrl(theme, mapFlavor);

  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;

    const map = new maplibregl.Map({
      container: containerRef.current,
      style: styleUrl,
      center: [77.209, 28.6139],
      zoom: 11,
      attributionControl: false,
    });
    map.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-right");
    mapRef.current = map;

    return () => {
      markersRef.current.forEach((m) => m.remove());
      markersRef.current = [];
      map.remove();
      mapRef.current = null;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    map.setStyle(styleUrl);
  }, [styleUrl]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;

    const syncLayers = () => {
      markersRef.current = syncMapRoutesAndMarkers({
        map,
        theme,
        routes,
        selectedRouteId,
        origin,
        destination,
        markers: markersRef.current,
        onSelectRoute,
      });
    };

    map.on("style.load", syncLayers);
    if (map.isStyleLoaded()) {
      syncLayers();
    }
    return () => {
      map.off("style.load", syncLayers);
    };
  }, [routes, selectedRouteId, origin, destination, theme, styleUrl, onSelectRoute]);

  return (
    <div className="ua-card relative flex h-[440px] flex-col overflow-hidden lg:h-[640px]">
      <div className="absolute left-3 top-3 z-10 flex items-center gap-2">
        <button
          type="button"
          aria-pressed={mapFlavor === "street"}
          onClick={() => setMapFlavor((f) => (f === "clean" ? "street" : "clean"))}
          className="ua-btn-secondary inline-flex min-h-[40px] items-center gap-1.5 rounded-xl px-3 text-sm font-medium shadow-sm"
        >
          <Layers size={15} aria-hidden="true" />
          <span>{mapFlavor === "clean" ? "Street Details" : "Clean Monochrome"}</span>
        </button>
      </div>

      <div
        ref={containerRef}
        role="region"
        aria-label="Interactive route air quality and traffic map"
        className="h-full w-full flex-1"
      />

      <div
        className="flex flex-wrap items-center justify-between gap-2 border-t px-3.5 py-2 text-xs"
        style={{
          borderColor: "var(--ua-border)",
          backgroundColor: "var(--ua-surface)",
          color: "var(--ua-ink-muted)",
        }}
      >
        <span>Click any route line or amber pin for details</span>
        <span>
          Map:{" "}
          <a href="https://openfreemap.org/" target="_blank" rel="noreferrer" className="underline">
            OpenFreeMap
          </a>{" "}
          · OpenStreetMap | Air:{" "}
          <a
            href="https://open-meteo.com/en/docs/air-quality-api"
            target="_blank"
            rel="noreferrer"
            className="underline"
          >
            Open-Meteo (CC BY 4.0)
          </a>{" "}
          &amp; CAMS
        </span>
      </div>
    </div>
  );
}
