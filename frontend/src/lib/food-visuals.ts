export const FALLBACK_FOOD_IMG =
  "https://images.unsplash.com/photo-1585937421612-70a008356fbe?auto=format&fit=crop&w=700&q=80";

const CUISINE_IMAGE_POOLS: Record<string, string[]> = {
  "milk cake": [
    "https://images.unsplash.com/photo-1589119908995-c6837fa14848?auto=format&fit=crop&w=700&q=80",
    "https://images.unsplash.com/photo-1666190092159-3171cf0fbb12?auto=format&fit=crop&w=700&q=80",
    "https://images.unsplash.com/photo-1578985545062-69928b1d9587?auto=format&fit=crop&w=700&q=80",
    "https://images.unsplash.com/photo-1551024601-bec78aea704b?auto=format&fit=crop&w=700&q=80",
  ],
  "gulab jamun": [
    "https://images.unsplash.com/photo-1666190092159-3171cf0fbb12?auto=format&fit=crop&w=700&q=80",
    "https://images.unsplash.com/photo-1589119908995-c6837fa14848?auto=format&fit=crop&w=700&q=80",
    "https://images.unsplash.com/photo-1563805042-7684c019e1cb?auto=format&fit=crop&w=700&q=80",
  ],
  desserts: [
    "https://images.unsplash.com/photo-1551024601-bec78aea704b?auto=format&fit=crop&w=700&q=80",
    "https://images.unsplash.com/photo-1563805042-7684c019e1cb?auto=format&fit=crop&w=700&q=80",
    "https://images.unsplash.com/photo-1578985545062-69928b1d9587?auto=format&fit=crop&w=700&q=80",
    "https://images.unsplash.com/photo-1589119908995-c6837fa14848?auto=format&fit=crop&w=700&q=80",
  ],
  "north indian": [
    "https://images.unsplash.com/photo-1585937421612-70a008356fbe?auto=format&fit=crop&w=700&q=80",
    "https://images.unsplash.com/photo-1546833999-b9f581a1996d?auto=format&fit=crop&w=700&q=80",
    "https://images.unsplash.com/photo-1631452180519-c014fe946bc7?auto=format&fit=crop&w=700&q=80",
    "https://images.unsplash.com/photo-1603894584373-5ac82b2ae398?auto=format&fit=crop&w=700&q=80",
  ],
  "south indian": [
    "https://images.unsplash.com/photo-1630383249896-424e482df921?auto=format&fit=crop&w=700&q=80",
    "https://images.unsplash.com/photo-1668236543090-82eba5ee5976?auto=format&fit=crop&w=700&q=80",
    "https://images.unsplash.com/photo-1589301760014-d929f3979dbc?auto=format&fit=crop&w=700&q=80",
  ],
  biryani: [
    "https://images.unsplash.com/photo-1563379091339-03b21ab4a4f8?auto=format&fit=crop&w=700&q=80",
    "https://images.unsplash.com/photo-1589302168068-964664d93dc0?auto=format&fit=crop&w=700&q=80",
    "https://images.unsplash.com/photo-1633945274405-b6c8069047b0?auto=format&fit=crop&w=700&q=80",
  ],
  chinese: [
    "https://images.unsplash.com/photo-1585032226651-759b368d7246?auto=format&fit=crop&w=700&q=80",
    "https://images.unsplash.com/photo-1569718212165-3a8278d5f624?auto=format&fit=crop&w=700&q=80",
    "https://images.unsplash.com/photo-1534422298391-e4f8c172dddb?auto=format&fit=crop&w=700&q=80",
  ],
  "street food": [
    "https://images.unsplash.com/photo-1601050690597-df0568f70950?auto=format&fit=crop&w=700&q=80",
    "https://images.unsplash.com/photo-1606491956689-2ea866880c84?auto=format&fit=crop&w=700&q=80",
    "https://images.unsplash.com/photo-1567188040759-fb8a883dc6d8?auto=format&fit=crop&w=700&q=80",
  ],
  mughlai: [
    "https://images.unsplash.com/photo-1544025162-d76694265947?auto=format&fit=crop&w=700&q=80",
    "https://images.unsplash.com/photo-1599487488170-d11ec9c172f0?auto=format&fit=crop&w=700&q=80",
    "https://images.unsplash.com/photo-1555939594-58d7cb561ad1?auto=format&fit=crop&w=700&q=80",
  ],
  cafe: [
    "https://images.unsplash.com/photo-1509042239860-f550ce710b93?auto=format&fit=crop&w=700&q=80",
    "https://images.unsplash.com/photo-1461023058943-07fcbe16d735?auto=format&fit=crop&w=700&q=80",
    "https://images.unsplash.com/photo-1572490122747-3968b75cc699?auto=format&fit=crop&w=700&q=80",
  ],
  pizza: [
    "https://images.unsplash.com/photo-1513104890138-7c749659a591?auto=format&fit=crop&w=700&q=80",
    "https://images.unsplash.com/photo-1565299624946-b28f40a0ae38?auto=format&fit=crop&w=700&q=80",
    "https://images.unsplash.com/photo-1574071318508-1cdbab80d002?auto=format&fit=crop&w=700&q=80",
  ],
  beverages: [
    "https://images.unsplash.com/photo-1544145945-f90425340c7e?auto=format&fit=crop&w=700&q=80",
    "https://images.unsplash.com/photo-1461023058943-07fcbe16d735?auto=format&fit=crop&w=700&q=80",
    "https://images.unsplash.com/photo-1513558161293-cdaf765ed2fd?auto=format&fit=crop&w=700&q=80",
  ],
};

const ALL_IMAGES = Object.values(CUISINE_IMAGE_POOLS).flat();

function hashSeed(input: string): number {
  let hash = 0;
  for (let i = 0; i < input.length; i++) {
    hash = (hash * 31 + input.charCodeAt(i)) >>> 0;
  }
  return hash;
}

function pickFromPool(pool: string[], seed: string): string {
  return pool[hashSeed(seed) % pool.length];
}

export function getFoodImage(hints: (string | null | undefined)[], seed: string): string {
  const joined = hints.filter(Boolean).join(" ").toLowerCase();

  if (joined.includes("milk cake") || joined.includes("kalakand") || joined.includes("barfi") || joined.includes("mithai")) {
    return pickFromPool(CUISINE_IMAGE_POOLS["milk cake"], seed);
  }
  if (joined.includes("rasmalai") || joined.includes("gulab") || joined.includes("jamun") || joined.includes("jalebi")) {
    return pickFromPool(CUISINE_IMAGE_POOLS["gulab jamun"], seed);
  }
  if (joined.includes("cake") || joined.includes("sweet") || joined.includes("halwa") || joined.includes("ice cream") || joined.includes("kheer")) {
    return pickFromPool(CUISINE_IMAGE_POOLS.desserts, seed);
  }
  if (joined.includes("paneer") || joined.includes("dal") || joined.includes("roti") || joined.includes("naan") || joined.includes("thali") || joined.includes("chole")) {
    return pickFromPool(CUISINE_IMAGE_POOLS["north indian"], seed);
  }
  if (joined.includes("dosa") || joined.includes("idli") || joined.includes("uttapam") || joined.includes("vada")) {
    return pickFromPool(CUISINE_IMAGE_POOLS["south indian"], seed);
  }
  if (joined.includes("biryani") || joined.includes("pulao")) {
    return pickFromPool(CUISINE_IMAGE_POOLS.biryani, seed);
  }
  if (joined.includes("momo") || joined.includes("noodle") || joined.includes("manchurian") || joined.includes("fried rice")) {
    return pickFromPool(CUISINE_IMAGE_POOLS.chinese, seed);
  }
  if (joined.includes("coffee") || joined.includes("chai") || joined.includes("tea") || joined.includes("lassi") || joined.includes("shake")) {
    return pickFromPool(CUISINE_IMAGE_POOLS.cafe, seed);
  }
  if (joined.includes("chaat") || joined.includes("samosa") || joined.includes("kachori") || joined.includes("pav") || joined.includes("tikki")) {
    return pickFromPool(CUISINE_IMAGE_POOLS["street food"], seed);
  }
  if (joined.includes("pizza") || joined.includes("pasta") || joined.includes("burger")) {
    return pickFromPool(CUISINE_IMAGE_POOLS.pizza, seed);
  }

  for (const [key, pool] of Object.entries(CUISINE_IMAGE_POOLS)) {
    if (joined.includes(key)) {
      return pickFromPool(pool, seed);
    }
  }
  return pickFromPool(ALL_IMAGES, seed);
}
