export interface RestaurantSummary {
  id: string;
  external_id: string;
  name: string;
  description: string | null;
  cuisines: string[];
  city: string;
  area: string | null;
  latitude?: number | null;
  longitude?: number | null;
  rating: number;
  avg_prep_time_minutes: number;
  estimated_delivery_minutes: number | null;
  price_for_two_paise: number;
  price_band?: number | null;
  is_open: boolean;
  is_veg_only: boolean;
  is_jain_friendly: boolean;
  opens_at: string | null;
  closes_at: string | null;
  image_url?: string | null;
  image_source?: string | null;
  image_attribution?: string | null;
  data_source?: string;
  verification_status?: string;
}

export interface PaginatedRestaurants {
  items: RestaurantSummary[];
  pagination: {
    total: number;
    limit: number;
    offset: number;
  };
}

export interface MenuItem {
  id: string;
  external_id: string;
  restaurant_id: string;
  name: string;
  description: string | null;
  category: string | null;
  price_paise: number;
  prep_time_minutes: number;
  diet_type: string;
  is_jain_friendly: boolean;
  spice_level: string | null;
  spice_level_int?: number | null;
  rating?: number | null;
  allergens: string[] | null;
  is_available: boolean;
  image_url?: string | null;
  image_source?: string | null;
  image_attribution?: string | null;
  data_source?: string;
  verification_status?: string;
}

export interface RestaurantMenu {
  restaurant_id: string;
  restaurant_name: string;
  is_open: boolean;
  items: MenuItem[];
  total_items: number;
}

export interface CartItem {
  id: string;
  menu_item_id: string;
  dish_name: string;
  quantity: number;
  unit_price_paise: number;
  line_total_paise: number;
}

export interface CartState {
  cart_id: string;
  restaurant_id: string | null;
  restaurant_name: string | null;
  version: number;
  items: CartItem[];
  subtotal_paise: number;
  item_count: number;
}

export interface ToolTraceItem {
  tool_name: string;
  arguments?: Record<string, unknown>;
  status: string;
  summary: string;
}

export interface GenieCard {
  card_type: "restaurant" | "dish" | "order_preview" | "order_status" | string;
  data: Record<string, unknown>;
}

export interface GenieChatResponse {
  reply: string;
  conversation_id: string;
  tool_trace: ToolTraceItem[];
  cards?: GenieCard[];
  grounded?: boolean;
  cart_item_count: number;
  cart_subtotal_paise: number;
}
