import type { Band } from "./api";

// One colour per threat level, from calm to strong. A colour always appears
// next to its word (Low, High...), so nobody has to rely on colour alone.
export const BAND_COLORS: Record<Band, string> = {
  Low: "#2f9e8f",
  Elevated: "#d6a73c",
  High: "#e27a3f",
  Severe: "#d9434f",
  "Not enough data": "#5d6778",
};

// Countries with no score are drawn darker on the globe, so the ones with news stand out.
export const GLOBE_NO_DATA = "#253041";

export const BAND_ORDER: Band[] = ["Low", "Elevated", "High", "Severe", "Not enough data"];

// Colours for the 1 to 5 "how bad" rating of a single story.
export const RATING_COLORS = ["", "#2f9e8f", "#7da955", "#d6a73c", "#e27a3f", "#d9434f"];
