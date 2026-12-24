import http from "k6/http";
import { check, sleep } from "k6";
import { Rate, Trend } from "k6/metrics";

const errorRate = new Rate("twiggy_errors");
const searchLatency = new Trend("twiggy_search_ms", true);
const healthLatency = new Trend("twiggy_health_ms", true);

const BASE_URL = __ENV.BASE_URL || "http://127.0.0.1:8000";
const CITY = __ENV.CITY || "Prayagraj";

// 10-minute ramp-up profile targeting up to 1,000 concurrent VUs.
// Override with -e PEAK_VUS=100 for lighter local single-worker runs.
const PEAK_VUS = Number(__ENV.PEAK_VUS || 1000);

export const options = {
  stages: [
    { duration: "1m", target: Math.max(10, Math.round(PEAK_VUS * 0.1)) },
    { duration: "2m", target: Math.max(25, Math.round(PEAK_VUS * 0.35)) },
    { duration: "3m", target: Math.max(50, Math.round(PEAK_VUS * 0.7)) },
    { duration: "2m", target: PEAK_VUS },
    { duration: "2m", target: 0 },
  ],
  thresholds: {
    http_req_failed: ["rate<0.02"],
    http_req_duration: ["p(95)<500", "p(99)<1200"],
    twiggy_errors: ["rate<0.02"],
    twiggy_search_ms: ["p(95)<400"],
  },
};

export default function () {
  // 1) Health probe
  const hRes = http.get(`${BASE_URL}/health/live`);
  healthLatency.add(hRes.timings.duration);
  const hOk = check(hRes, { "health 200": (r) => r.status === 200 });
  errorRate.add(!hOk);

  // 2) Core catalog search (deterministic SQL + Redis cache)
  const sort = Math.random() < 0.3 ? "popular" : "rating";
  const sRes = http.get(
    `${BASE_URL}/api/v1/restaurants?city=${encodeURIComponent(CITY)}&diet=veg&sort_by=${sort}&open_only=true&limit=10`,
  );
  searchLatency.add(sRes.timings.duration);
  const sOk = check(sRes, { "search 200": (r) => r.status === 200 });
  errorRate.add(!sOk);

  // 3) Dish search (pg_trgm index)
  const dRes = http.get(
    `${BASE_URL}/api/v1/restaurants/dishes/search?query=paneer&city=${encodeURIComponent(CITY)}&diet=veg&limit=8`,
  );
  const dOk = check(dRes, { "dish search 200": (r) => r.status === 200 });
  errorRate.add(!dOk);

  sleep(1);
}
