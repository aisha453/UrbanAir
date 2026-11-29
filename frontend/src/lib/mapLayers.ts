import * as maplibregl from "maplibre-gl";
import type { CandidateRoute, PlaceSuggestion } from "../types/api";

interface SyncOptions {
  map: maplibregl.Map;
  theme: "light" | "dark";
  routes: CandidateRoute[];
  selectedRouteId: string | null;
  origin?: PlaceSuggestion | null;
  destination?: PlaceSuggestion | null;
  markers: maplibregl.Marker[];
  onSelectRoute: (routeId: string) => void;
}

export function syncMapRoutesAndMarkers({
  map,
  theme,
  routes,
  selectedRouteId,
  origin,
  destination,
  markers,
  onSelectRoute,
}: SyncOptions): maplibregl.Marker[] {
  const selectedRoute =
    routes.find((r) => r.route_id === selectedRouteId) ??
    routes.find((r) => r.is_optimal) ??
    routes[0];

  const routesFc = {
    type: "FeatureCollection" as const,
    features: routes.map((r) => ({
      type: "Feature" as const,
      properties: {
        routeId: r.route_id,
        isSelected: selectedRoute ? r.route_id === selectedRoute.route_id : false,
        isOptimal: r.is_optimal,
      },
      geometry: { type: "LineString" as const, coordinates: r.coordinates },
    })),
  };

  const trafficFc = {
    type: "FeatureCollection" as const,
    features: (selectedRoute?.traffic_segments || [])
      .map((seg) => {
        const slice = selectedRoute!.coordinates.slice(seg.start_index, seg.end_index + 1);
        if (slice.length < 2) return null;
        return {
          type: "Feature" as const,
          properties: { magnitude: seg.magnitude },
          geometry: { type: "LineString" as const, coordinates: slice },
        };
      })
      .filter((f): f is NonNullable<typeof f> => f !== null),
  };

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
      paint: { "line-color": "#d97706", "line-width": 5, "line-opacity": 0.9 },
    });
  }

  markers.forEach((m) => m.remove());
  const nextMarkers: maplibregl.Marker[] = [];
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
    nextMarkers.push(
      new maplibregl.Marker({ color: theme === "dark" ? "#f4f6f9" : "#1a1e26" })
        .setLngLat([origin.lon, origin.lat])
        .setPopup(new maplibregl.Popup({ offset: 20 }).setText(`Start: ${origin.label}`))
        .addTo(map)
    );
  }

  if (destination) {
    bounds.extend([destination.lon, destination.lat]);
    hasBounds = true;
    nextMarkers.push(
      new maplibregl.Marker({ color: theme === "dark" ? "#94a3b8" : "#475569" })
        .setLngLat([destination.lon, destination.lat])
        .setPopup(new maplibregl.Popup({ offset: 20 }).setText(`End: ${destination.label}`))
        .addTo(map)
    );
  }

  if (selectedRoute) {
    nextMarkers.push(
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
  return nextMarkers;
}
