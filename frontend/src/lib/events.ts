export const CITY_STORAGE_KEY = "twiggy_selected_city";
export const SEARCH_STORAGE_KEY = "twiggy_search_query";

export const SUPPORTED_CITIES = [
  "Prayagraj",
  "Lucknow",
  "Kanpur",
  "Varanasi",
  "Noida",
  "Delhi",
  "Jaipur",
  "Mumbai",
  "Bengaluru",
  "Hyderabad",
  "Pune",
  "Chandigarh",
  "Indore",
  "Bhopal",
  "Patna",
] as const;

export function getSelectedCity(): string {
  if (typeof window === "undefined") {
    return "Prayagraj";
  }
  return window.localStorage.getItem(CITY_STORAGE_KEY) || "Prayagraj";
}

export function setSelectedCity(city: string): void {
  if (typeof window !== "undefined") {
    window.localStorage.setItem(CITY_STORAGE_KEY, city);
    window.dispatchEvent(new CustomEvent("twiggy:city-updated", { detail: city }));
  }
}

export function getSearchQuery(): string {
  if (typeof window === "undefined") {
    return "";
  }
  return window.localStorage.getItem(SEARCH_STORAGE_KEY) || "";
}

export function setSearchQuery(query: string): void {
  if (typeof window !== "undefined") {
    window.localStorage.setItem(SEARCH_STORAGE_KEY, query);
    window.dispatchEvent(new CustomEvent("twiggy:search-updated", { detail: query }));
  }
}

export function notifyCartUpdated(): void {
  if (typeof window !== "undefined") {
    window.dispatchEvent(new CustomEvent("twiggy:cart-updated"));
  }
}

export function notifyAuthUpdated(): void {
  if (typeof window !== "undefined") {
    window.dispatchEvent(new CustomEvent("twiggy:auth-updated"));
  }
}

export function openGeniePopup(): void {
  if (typeof window !== "undefined") {
    window.dispatchEvent(new CustomEvent("twiggy:open-genie"));
  }
}
