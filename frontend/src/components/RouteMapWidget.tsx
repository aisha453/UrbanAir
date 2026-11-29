import { useEffect, useRef, useState } from "react";
import * as maplibregl from "maplibre-gl";
import workerUrl from "maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url";
import "maplibre-gl/dist/maplibre-gl.css";
import { Layers } from "lucide-react";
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
      const selectedRoute =
        routes.find((r) => r.route_id === selectedRouteId) ??
        routes.find((r) => r.is_optimal) ??
        routes[0];

      const routeFeatures = routes.map((r) => ({
        type: "Feature" as const,
        properties: {
          routeId: r.route_id,
          isSelected: selectedRoute ? r.route_id === selectedRoute.route_id : false,
          isOptimal: r.is_optimal,
        },
        geometry: {
          type: "LineString" as const,
          coordinates: r.coordinates,
        },
      }));

      const trafficFeatures = (selectedRoute?.traffic_segments || [])
        .map((seg) => {
          const slice = selectedRoute!.coordinates.slice(seg.start_index, seg.end_index + 1);
          if (slice.length < 2) return null;
          return {
            type: "Feature" as const,
            properties: { magnitude: seg.magnitude },
            geometry: { type: "LineString" as const, coordinates: slice },
          };
        })
        .filter((f): f is NonNullable<typeof f> => f !== null);

      const routesFc = { type: "FeatureCollection" as const, features: routeFeatures };
      const trafficFc = { type: "FeatureCollection" as const, features: trafficFeatures };

      const existingRoutes = map.getSource("ua-routes") as maplibregl.GeoJSONSource | undefined;
      if (existingRoutes) {
        existingRoutes.setData(routesFc);
      } else {
        map.addSource("ua-routes", { type: "geojson", data: routesFc });
        map.addLayer({
          id: "ua-routes-alt",
          type: "line",
          source: "ua-routes",
          filter: ["==", ["get", "isSelected"], false],
          layout: { "line-cap": "round", "line-join": "round" },
          paint: {
            "line-color": theme === "dark" ? "#717b8c" : "#949eae",
            "line-width": 4,
            "line-opacity": 0.65,
            "line-dasharray": [2, 1.5],
          },
        });
        map.addLayer({
          id: "ua-routes-selected",
          type: "line",
          source: "ua-routes",
          filter: ["==", ["get", "isSelected"], true],
          layout: { "line-cap": "round", "line-join": "round" },
          paint: {
            "line-color": theme === "dark" ? "#f4f6f9" : "#1a1e26",
            "line-width": 6,
            "line-opacity": 0.95,
          },
        });

        map.on("click", "ua-routes-alt", (e: maplibregl.MapLayerMouseEvent) => {
          const rid = e.features?.[0]?.properties?.routeId;
          if (typeof rid === "string") onSelectRoute(rid);
        });
        map.on("mouseenter", "ua-routes-alt", () => {
          map.getCanvas().style.cursor = "pointer";
        });
        map.on("mouseleave", "ua-routes-alt", () => {
          map.getCanvas().style.cursor = "";
        });
      }

      const existingTraffic = map.getSource("ua-traffic") as maplibregl.GeoJSONSource | undefined;
      if (existingTraffic) {
        existingTraffic.setData(trafficFc);
      } else {
        map.addSource("ua-traffic", { type: "geojson", data: trafficFc });
        map.addLayer({
          id: "ua-traffic-line",
          type: "line",
          source: "ua-traffic",
          layout: { "line-cap": "round", "line-join": "round" },
          paint: {
            "line-color": "#d97706",
            "line-width": 5,
            "line-opacity": 0.9,
          },
        });
      }

      // Refresh markers
      markersRef.current.forEach((m) => m.remove());
      markersRef.current = [];

      const bounds = new maplibregl.LngLatBounds();
      let hasBounds = false;

      routes.forEach((r) =>
        r.coordinates.forEach(([lon, lat]) => {
          bounds.extend([lon, lat]);
          hasBounds = true;
        })
      );

      if (origin) {
        bounds.extend([origin.lon, origin.lat]);
        hasBounds = true;
        markersRef.current.push(
          new maplibregl.Marker({ color: theme === "dark" ? "#f4f6f9" : "#1a1e26" })
            .setLngLat([origin.lon, origin.lat])
            .setPopup(new maplibregl.Popup({ offset: 20 }).setText(`Start: ${origin.label}`))
            .addTo(map)
        );
      }

      if (destination) {
        bounds.extend([destination.lon, destination.lat]);
        hasBounds = true;
        markersRef.current.push(
          new maplibregl.Marker({ color: theme === "dark" ? "#94a3b8" : "#475569" })
            .setLngLat([destination.lon, destination.lat])
            .setPopup(new maplibregl.Popup({ offset: 20 }).setText(`End: ${destination.label}`))
            .addTo(map)
        );
      }

      if (selectedRoute) {
        markersRef.current.push(
          new maplibregl.Marker({ color: "#d97706" })
            .setLngLat([selectedRoute.air.peak_lon, selectedRoute.air.peak_lat])
            .setPopup(
              new maplibregl.Popup({ offset: 20 }).setText(
                `Highest pollution spot: ${selectedRoute.air.max_sample_aqi} AQI`
              )
            )
            .addTo(map)
        );
      }

      if (hasBounds) {
        map.fitBounds(bounds, { padding: 48, duration: 450, maxZoom: 14 });
      }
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
          <a
            href="https://openfreemap.org/"
            target="_blank"
            rel="noreferrer"
            className="underline"
          >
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
