/** Curated food photography URLs keyed by real dish/cuisine keywords.
 *  All components render an emoji/tone fallback on load error so images never break.
 */

const DISH_IMAGE_MAP: Array<[RegExp, string]> = [
  [/biryani/i, "https://images.unsplash.com/photo-1563379091339-03b21ab4a4f8?auto=format&fit=crop&w=640&q=75"],
  [/dosa|idli|vada|upma/i, "https://images.unsplash.com/photo-1668236543090-82eba5ee5976?auto=format&fit=crop&w=640&q=75"],
  [/paneer|butter chicken|dal|kadai|rogan|paratha|chole|thali/i, "https://images.unsplash.com/photo-1585937421612-70a008356fbe?auto=format&fit=crop&w=640&q=75"],
  [/noodles|manchurian|fried rice|schezwan|kung pao|chilli/i, "https://images.unsplash.com/photo-1585032226651-759b368d7246?auto=format&fit=crop&w=640&q=75"],
  [/prawn|crab|fish|seafood/i, "https://images.unsplash.com/photo-1559737558-2f5a35f4523b?auto=format&fit=crop&w=640&q=75"],
  [/salad|quinoa|sprouts|khichdi|grilled chicken bowl/i, "https://images.unsplash.com/photo-1512621776951-a57141f2eefd?auto=format&fit=crop&w=640&q=75"],
  [/brownie|gulab|rasmalai|custard|chikki|dessert/i, "https://images.unsplash.com/photo-1551024506-0bccd828d307?auto=format&fit=crop&w=640&q=75"],
  [/pani puri|bhel|dabeli|pav|roll|street/i, "https://images.unsplash.com/photo-1601050690597-df0568f70950?auto=format&fit=crop&w=640&q=75"],
];

const CUISINE_IMAGE_MAP: Record<string, string> = {
  biryani: "https://images.unsplash.com/photo-1563379091339-03b21ab4a4f8?auto=format&fit=crop&w=720&q=75",
  "south indian": "https://images.unsplash.com/photo-1668236543090-82eba5ee5976?auto=format&fit=crop&w=720&q=75",
  "north indian": "https://images.unsplash.com/photo-1585937421612-70a008356fbe?auto=format&fit=crop&w=720&q=75",
  chinese: "https://images.unsplash.com/photo-1585032226651-759b368d7246?auto=format&fit=crop&w=720&q=75",
  seafood: "https://images.unsplash.com/photo-1559737558-2f5a35f4523b?auto=format&fit=crop&w=720&q=75",
  healthy: "https://images.unsplash.com/photo-1512621776951-a57141f2eefd?auto=format&fit=crop&w=720&q=75",
  desserts: "https://images.unsplash.com/photo-1551024506-0bccd828d307?auto=format&fit=crop&w=720&q=75",
  "street food": "https://images.unsplash.com/photo-1601050690597-df0568f70950?auto=format&fit=crop&w=720&q=75",
};

export function getCuisineImageUrl(cuisine: string): string | null {
  return CUISINE_IMAGE_MAP[cuisine.trim().toLowerCase()] ?? null;
}

export function getDishImageUrl(dishName: string): string | null {
  for (const [pattern, url] of DISH_IMAGE_MAP) {
    if (pattern.test(dishName)) return url;
  }
  return null;
}
