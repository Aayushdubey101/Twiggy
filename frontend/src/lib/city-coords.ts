export interface GeoPoint {
  lat: number;
  lng: number;
  label: string;
  precision: "city" | "address";
}

const CITY_COORDS: Record<string, { lat: number; lng: number }> = {
  prayagraj: { lat: 25.4358, lng: 81.8463 },
  lucknow: { lat: 26.8467, lng: 80.9462 },
  kanpur: { lat: 26.4499, lng: 80.3319 },
  varanasi: { lat: 25.3176, lng: 82.9739 },
  noida: { lat: 28.5355, lng: 77.391 },
  delhi: { lat: 28.6139, lng: 77.209 },
  jaipur: { lat: 26.9124, lng: 75.7873 },
  mumbai: { lat: 19.076, lng: 72.8777 },
  bengaluru: { lat: 12.9716, lng: 77.5946 },
  hyderabad: { lat: 17.385, lng: 78.4867 },
  pune: { lat: 18.5204, lng: 73.8567 },
  chandigarh: { lat: 30.7333, lng: 76.7794 },
  indore: { lat: 22.7196, lng: 75.8577 },
  bhopal: { lat: 23.2599, lng: 77.4126 },
  patna: { lat: 25.5941, lng: 85.1376 },
};

export function getCityGeoPoint(city: string): GeoPoint {
  const key = city.trim().toLowerCase();
  const match = CITY_COORDS[key] ?? CITY_COORDS.prayagraj;
  return {
    lat: match.lat,
    lng: match.lng,
    label: city.trim() || "Prayagraj",
    precision: "city",
  };
}

export function buildOsmEmbedUrl(point: GeoPoint): string {
  const delta = point.precision === "address" ? 0.012 : 0.055;
  const left = (point.lng - delta).toFixed(4);
  const bottom = (point.lat - delta).toFixed(4);
  const right = (point.lng + delta).toFixed(4);
  const top = (point.lat + delta).toFixed(4);
  return `https://www.openstreetmap.org/export/embed.html?bbox=${left}%2C${bottom}%2C${right}%2C${top}&layer=mapnik&marker=${point.lat.toFixed(4)}%2C${point.lng.toFixed(4)}`;
}

export async function geocodeOptionalAddress(
  address: string,
  city: string,
): Promise<GeoPoint | null> {
  const trimmed = address.trim();
  if (!trimmed) {
    return null;
  }
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 2000);
  try {
    const q = encodeURIComponent(`${trimmed}, ${city}, India`);
    const res = await fetch(
      `https://nominatim.openstreetmap.org/search?format=json&limit=1&q=${q}`,
      { signal: controller.signal },
    );
    if (!res.ok) {
      return null;
    }
    const items = (await res.json()) as { lat?: string; lon?: string; display_name?: string }[];
    if (!items.length || !items[0].lat || !items[0].lon) {
      return null;
    }
    return {
      lat: Number(items[0].lat),
      lng: Number(items[0].lon),
      label: trimmed,
      precision: "address",
    };
  } catch {
    return null;
  } finally {
    clearTimeout(timer);
  }
}
