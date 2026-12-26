export type DietType = "veg" | "nonveg" | "jain" | "eggetarian";

export type NavView = "discover" | "chat" | "orders" | "profile";

export const SUPPORTED_ALLERGENS = [
  "dairy",
  "egg",
  "gluten",
  "peanut",
  "shellfish",
  "soy",
  "tree_nut",
] as const;

export const SUPPORTED_CITIES = [
  "Bengaluru",
  "Mumbai",
  "Delhi",
  "Hyderabad",
  "Chennai",
  "Pune",
] as const;

export interface UserProfile {
  user_id: string;
  email: string;
  full_name: string | null;
  diet: DietType;
  allergens: string[];
  city: string | null;
  default_address: string | null;
  address_lat: number | null;
  address_lng: number | null;
  budget: number | null;
}

export interface Restaurant {
  id: string;
  name: string;
  city: string;
  cuisine: string;
  description: string;
  lat: number;
  lng: number;
  rating: number;
  open_hours: string;
  is_overnight: boolean;
  is_open: boolean;
  price_band: number;
}

export interface Dish {
  id: string;
  restaurant_id: string;
  name: string;
  veg_type: "veg" | "egg" | "nonveg" | string;
  jain_friendly: boolean;
  spice_level: number;
  allergens: string[];
  price: number;
  prep_minutes: number;
  rating: number;
}

export interface RestaurantMenu {
  restaurant: Restaurant;
  dishes: Dish[];
}

export interface CartItem {
  id: string;
  dish_id: string;
  dish_name: string;
  veg_type: string;
  jain_friendly: boolean;
  allergens: string[];
  quantity: number;
  unit_price: number;
  line_total: number;
  notes?: string | null;
}

export interface Cart {
  cart_id: string;
  restaurant_id: string | null;
  restaurant_name: string | null;
  items: CartItem[];
  total_items: number;
  total_amount: number;
}

export interface OrderPreview {
  confirmation_id: string;
  expires_at: string;
  restaurant_id: string;
  restaurant_name: string;
  items: CartItem[];
  total_amount: number;
  budget: number | null;
  within_budget: boolean | null;
  requires_additional_confirmation: boolean;
  estimated_delivery_minutes?: number;
  message: string;
}

export interface OrderItem {
  id: string;
  dish_id: string;
  dish_name: string;
  unit_price: number;
  quantity: number;
  line_total: number;
}

export interface Order {
  id: string;
  user_id: string;
  restaurant_id: string;
  restaurant_name: string;
  status:
    | "PLACED"
    | "ACCEPTED"
    | "PREPARING"
    | "OUT_FOR_DELIVERY"
    | "DELIVERED"
    | "CANCELLED";
  total_amount: number;
  delivery_address: string;
  estimated_eta_minutes: number | null;
  items: OrderItem[];
  created_at: string;
  updated_at: string;
}

export interface ToolActivity {
  id: string;
  tool: string;
  label: string;
  status: "running" | "success" | "error";
  summary?: string;
  args?: Record<string, unknown>;
  data?: Record<string, unknown>;
}

export interface ChatTurn {
  id: string;
  role: "user" | "assistant";
  content: string;
  tools?: ToolActivity[];
  error?: string;
}

export type SseEvent =
  | { type: "token"; text: string }
  | { type: "tool_start"; tool: string; label: string; args?: Record<string, unknown> }
  | {
      type: "tool_result";
      tool: string;
      success: boolean;
      summary: string;
      data?: Record<string, unknown>;
    }
  | { type: "error"; message: string }
  | { type: "done" };
