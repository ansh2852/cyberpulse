import type { Band } from "./api";

// One colour per band, from calm to strong. Each colour always appears
// next to its word (Low, High...), so nobody has to rely on colour alone.
export const BAND_COLORS: Record<Band, string> = {
  Low: "#3d9a8b",
  Elevated: "#d9b44a",
  High: "#e38b3d",
  Severe: "#d1495b",
  "Not enough data": "#5b6575",
};

export const BAND_ORDER: Band[] = ["Low", "Elevated", "High", "Severe", "Not enough data"];

export const RATING_COLORS = ["", "#3d9a8b", "#7fae5a", "#d9b44a", "#e38b3d", "#d1495b"];
