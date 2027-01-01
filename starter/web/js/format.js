import { S } from "./state.js";

export const plural = (n, one, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;
export const money = (n) => n == null ? null : new Intl.NumberFormat(S.data.city.locale, { style: "currency", currency: S.data.city.currency, maximumFractionDigits: 0 }).format(n);
export const area = (n) => n == null ? null : `${new Intl.NumberFormat(S.data.city.locale).format(n)} ${S.data.city.area_unit === "sqm" ? "m²" : "sq ft"}`;
const when = (iso, options) => new Intl.DateTimeFormat(S.data.city.locale, { ...options, timeZone: iso.length === 10 ? "UTC" : S.data.city.timezone }).format(new Date(iso));
export const day = (iso) => when(iso, { month: "short", day: "numeric" });
export const longDay = (iso) => when(iso, { year: "numeric", month: "long", day: "numeric" });
export const moment = (iso) => when(iso, { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
export const clock = (t) => when(`2000-01-01T${t}:00Z`.replace("Z", "+00:00"), { hour: "numeric", minute: "2-digit", timeZone: undefined });
export const list = (items) => new Intl.ListFormat(S.data.city.locale, { type: "conjunction" }).format(items);
export const hood = (id) => S.data.city.neighborhoods.find((n) => n.id === id)?.name ?? null;
export const homeName = (l) => [l.building.name || l.building.address, l.unit].filter(Boolean).join(" ");
export const beds = (n) => n == null ? null : n === 0 ? "Studio" : plural(n, "bedroom");
export const source = (id) => S.data.sources.find((s) => s.id === id)?.name ?? (id || "Worked out here");

export const MODE = { walk: "Walk", bike: "Own bike", bikeshare: "Bike share", scooter: "Scooter", subway: "Subway", rail: "Train", tram: "Tram", bus: "Bus", ferry: "Ferry", car: "Car", rideshare: "Car service" };
export const FEATURE = {
  outdoor: ["Outdoor space", { private: "Private", shared: "Shared", none: "None" }],
  laundry: ["Laundry", { in_unit: "In the home", building: "In the building", none: "None" }],
  view: ["View", { yes: "Yes", no: "No" }],
  elevator: ["Elevator", { yes: "Yes", no: "No" }],
  step_free: ["Step-free entry", { yes: "Yes", no: "No" }],
  pets: ["Pets", { allowed: "Allowed", limited: "With limits", not_allowed: "Not allowed" }],
  furnished: ["Furnished", { yes: "Yes", partly: "Partly", no: "No" }],
  cooling: ["Cooling", { central: "Central", unit: "Window or wall unit", none: "None" }],
  dishwasher: ["Dishwasher", { yes: "Yes", no: "No" }],
  parking: ["Parking", { included: "Included", available: "For a fee", none: "None" }],
};
const FIELD = { unit: "Unit", "rent.gross": "Listed rent", "rent.net_effective": "Rent after free months", "rent.required_fees": "Required fees", "rent.concession": "Offer", "rent.lease_months": "Lease length", "rent.lease_note": "Lease length, as written", "size.area_note": "Size, as written",
  "size.bedrooms": "Bedrooms", "size.bathrooms": "Bathrooms", "size.area": "Size", floor: "Floor", available_from: "Move-in date", "building.name": "Building", "building.address": "Address",
  "building.neighborhood_id": "Neighborhood", "building.location": "Map position", "rent.fees_note": "Fee details", lat: "Latitude", lng: "Longitude", url: "Link to the listing",
  source_key: "Their reference number", building_id: "Building id", status: "Listing status", observed_at: "Day you saw it", note: "Note", "contact.name": "Contact name",
  "contact.role": "Contact role", "contact.email": "Contact email", "contact.phone": "Contact phone", "contact.url": "Contact page" };
export const field = (path) => FIELD[path] ?? FEATURE[path.replace("features.", "")]?.[0]
  ?? (path.startsWith("feature_details.") ? `${FEATURE[path.slice(16)]?.[0] ?? path.slice(16)}, details` : path);
/** A gate key in the person's words. */
export function gate(key) {
  const [kind, id] = key.split(/:(.*)/s);
  if (kind === "feature") return FEATURE[id]?.[0] ?? id;
  if (kind === "commute") { const g = S.data.preferences.destinations.find((x) => x.id === id); return g ? `Trip to ${g.label}` : "A trip"; }
  return { availability: "Still available", budget: "Budget", qualify: "Qualifying", move_in: "Move-in date", lease: "Lease length", bedrooms: "Bedrooms", size: "Size", area: "Area", excluded: "Your exclusions" }[kind] ?? kind;
}
/** In the middle of a sentence, without spoiling a name such as "Trip to Harbor Library". */
export const inline = (text) => text[0].toLowerCase() + text.slice(1);
/** A gate's note without the words its label already says, and with dates written out. */
export const gateNote = (g) => { const own = g.note.replace(/^[A-Z][\w -]*: /, ""), text = (g.key.startsWith("feature:") ? own : g.note).replace(/\b\d{4}-\d\d-\d\d\b/g, (d) => longDay(d)); return text[0].toUpperCase() + text.slice(1); };
export const VERDICT = { fit: ["check", "Fits"], check: ["ask", "To check"], miss: ["x", "Ruled out"] };
export const INTEREST = { none: "Not marked", interested: "Interested", favorite: "Favorite", visiting: "Visiting", passed: "Passed" };
