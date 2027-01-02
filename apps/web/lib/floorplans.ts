import { API_URL, ApiError, creditsChanged } from "@/lib/api";
import { accessToken } from "@/lib/supabase";

export const ROOM_KINDS = [
  "living",
  "bedroom",
  "kitchen",
  "bathroom",
  "circulation",
  "storage",
  "garage",
  "outdoor",
  "other",
] as const;
export type RoomKind = (typeof ROOM_KINDS)[number];

export const KIND_LABELS: Record<RoomKind, string> = {
  living: "Living",
  bedroom: "Bedroom",
  kitchen: "Kitchen",
  bathroom: "Bathroom",
  circulation: "Hall or stairs",
  storage: "Storage",
  garage: "Garage",
  outdoor: "Outdoor",
  other: "Other",
};

/** Floor tints in the 3D view and the layout preview. */
export const KIND_COLOURS: Record<RoomKind, string> = {
  living: "#d6c09a",
  bedroom: "#cdc4d8",
  kitchen: "#d4d0c0",
  bathroom: "#b7d6d2",
  circulation: "#c9bdae",
  storage: "#bbb1a3",
  garage: "#b4b3ac",
  outdoor: "#b9cba8",
  other: "#cfcac2",
};

export type Room = {
  id: string;
  name: string;
  floor: number;
  kind: RoomKind;
  x: number;
  z: number;
  w: number;
  d: number;
  dims_label: string | null;
};

export type Wall = "n" | "s" | "w" | "e";

/** `wall` and `offset` are null until someone places the door; the 3D builder then centres it. */
export type Door = {
  floor: number;
  a: string;
  b: string;
  wall?: Wall | null;
  offset?: number | null;
  width?: number;
};

export type WindowOpening = { floor: number; room: string; wall: Wall; offset: number; width: number };

/** x and z are from the room's top-left corner; w and d are the footprint seen from above. */
export type Furniture = {
  id: string;
  room: string;
  type: string;
  x: number;
  z: number;
  w: number;
  d: number;
  rotation: 0 | 90 | 180 | 270;
  name: string;
};

export type Layout = {
  version: number;
  floors: string[];
  rooms: Room[];
  doors: Door[];
  windows?: WindowOpening[];
  furniture?: Furniture[];
  ceiling_height: number;
  notes: string;
};

export type PhotoDesign = {
  id: string;
  image_url: string;
  original_url: string;
  mode: string;
  style: string;
  variant: number | null;
  palette: string;
  created_at: number;
};

/** A photo attached to one room of the plan, with the designs made from it. */
export type RoomPhoto = {
  id: string;
  room: string;
  url: string;
  created_at: number;
  designs: PhotoDesign[];
};

export type FloorPlan = {
  /** For each room, the design whose furniture is on the plan. */
  placed_from?: Record<string, { photo: string; design: string }>;
  id: string;
  name: string;
  image_url: string;
  created_at: number;
  updated_at: number;
  confirmed: boolean;
  layout: Layout;
  photos?: RoomPhoto[];
};

export type FloorPlanSummary = Omit<FloorPlan, "layout"> & { room_count: number };

const UNREACHABLE = "Can't reach the Atelier server. Check the API is running and try again.";

async function send<T>(path: string, init: RequestInit = {}): Promise<T> {
  const token = await accessToken();
  const headers = new Headers(init.headers);
  if (token) headers.set("Authorization", `Bearer ${token}`);
  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}`, { ...init, headers });
  } catch {
    throw new ApiError(UNREACHABLE, 0);
  }
  if (res.status === 204) return undefined as T;
  if (res.ok) return res.json();

  let detail: unknown = null;
  try {
    detail = (await res.json())?.detail;
  } catch {
    // no JSON body
  }
  if (res.status === 401) throw new ApiError("Your session has ended. Please sign in again.", 401);
  if (res.status === 402 && typeof detail === "string") {
    throw new ApiError(`${detail} Buy more credits or ask us for a top-up.`, 402);
  }
  throw new ApiError(typeof detail === "string" ? detail : "Something went wrong. Please try again.", res.status);
}

export const listFloorplans = () => send<{ floorplans: FloorPlanSummary[] }>("/floorplans");

export const getFloorplan = (id: string) => send<FloorPlan>(`/floorplans/${id}`);

export async function uploadFloorplan(file: File, name: string, hint = ""): Promise<FloorPlan> {
  const form = new FormData();
  form.append("image", file);
  form.append("name", name);
  form.append("hint", hint);
  try {
    return await send<FloorPlan>("/floorplans", { method: "POST", body: form });
  } finally {
    creditsChanged(); // charged, or refunded on failure
  }
}

export const saveFloorplan = (id: string, layout: Layout, name?: string) =>
  send<FloorPlan>(`/floorplans/${id}`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ layout, name }),
  });

export type RoomIssue = { piece: string | null; kind: string; message: string };
export type FurnishResult = FloorPlan & { issues: RoomIssue[]; attempts: number };
export type RoomRender = { from_design?: boolean; sketch_url: string; image_url: string; provider: string; seconds: number };

const jsonBody = (body: unknown): RequestInit => ({
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});

/** The room drawn from above exactly as saved. Free. */
export const drawSketch = (id: string, roomId: string) =>
  send<{ sketch_url: string }>(`/floorplans/${id}/rooms/${roomId}/sketch`, { method: "POST" });

export type RoomCheck = {
  issues: RoomIssue[];
  /** `index` is the opening's place in layout.doors / layout.windows, so it can be edited. */
  doors: { index: number; wall: Wall; offset: number; width: number }[];
  windows: { index: number; wall: Wall; offset: number; width: number }[];
};

/** Check the furniture in one room as it is on screen, saved or not. Free. */
export const checkRoom = (id: string, roomId: string, layout: Layout) =>
  send<RoomCheck>(`/floorplans/${id}/rooms/${roomId}/check`, jsonBody({ layout }));

/** Ask for furniture in one room. Uses credits (refunded if it fails). */
export async function furnishRoom(id: string, roomId: string, style: string): Promise<FurnishResult> {
  try {
    return await send<FurnishResult>(`/floorplans/${id}/rooms/${roomId}/furnish`, jsonBody({ style }));
  } finally {
    creditsChanged();
  }
}

/** Dress the drawn room in a style. Uses credits (refunded if it fails). */
export async function renderRoom(id: string, roomId: string, mode: string, style: string): Promise<RoomRender> {
  try {
    return await send<RoomRender>(`/floorplans/${id}/rooms/${roomId}/render`, jsonBody({ mode, style }));
  } finally {
    creditsChanged();
  }
}

/** Attach a photo to one of the plan's rooms. Free. */
export function uploadRoomPhoto(id: string, roomId: string, file: File): Promise<FloorPlan> {
  const form = new FormData();
  form.append("image", file);
  return send<FloorPlan>(`/floorplans/${id}/rooms/${roomId}/photos`, { method: "POST", body: form });
}

export const deleteRoomPhoto = (id: string, photoId: string) =>
  send<FloorPlan>(`/floorplans/${id}/photos/${photoId}`, { method: "DELETE" });

/** Design the room in a photo, using the room's type and size from the plan. Uses credits (refunded if it fails). */
export async function designRoomPhoto(
  id: string,
  photoId: string,
  input: { mode: string; style: string; variations: number },
): Promise<FloorPlan & { failed: number }> {
  try {
    return await send<FloorPlan & { failed: number }>(`/floorplans/${id}/photos/${photoId}/design`, jsonBody(input));
  } finally {
    creditsChanged();
  }
}

/** Read a finished design and place its furniture on the plan (an estimate the person can drag). Uses credits. */
export async function placeFromDesign(id: string, photoId: string, designId: string): Promise<FloorPlan & { room: string }> {
  try {
    return await send<FloorPlan & { room: string }>(`/floorplans/${id}/photos/${photoId}/designs/${designId}/place`, {
      method: "POST",
    });
  } finally {
    creditsChanged();
  }
}

export type EventArrangement = "rounds" | "banquet" | "theatre" | "church";
export const ARRANGEMENT_LABELS: Record<EventArrangement, string> = {
  rounds: "Round tables",
  banquet: "Long banquet tables",
  theatre: "Theatre rows",
  church: "Church pews",
};

/** Lay a hall out for a number of guests. Free and instant; replaces the furniture in that room. */
export const eventLayout = (id: string, roomId: string, input: { guests: number; arrangement: EventArrangement; seats: number; stage: boolean }) =>
  send<FloorPlan & { seated: number; guests: number; notes: string[]; issues: { piece: string | null; kind: string; message: string }[] }>(
    `/floorplans/${id}/rooms/${roomId}/event-layout`,
    jsonBody(input),
  );

export const deleteFloorplan = (id: string) => send<void>(`/floorplans/${id}`, { method: "DELETE" });

/* ---------- checks shown before the user confirms a layout ---------- */

export type Issue = { roomId: string; message: string };

function printedSize(label: string | null): [number, number] | null {
  if (!label) return null;
  const nums = (label.match(/\d+(?:\.\d+)?/g) ?? []).map(Number).filter((n) => n > 0 && n < 100);
  if (nums.length < 2) return null;
  return [nums[0], nums[1]];
}

export function findIssues(layout: Layout): Issue[] {
  const issues: Issue[] = [];
  const { rooms } = layout;
  for (const r of rooms) {
    const printed = printedSize(r.dims_label);
    if (printed) {
      const [p1, p2] = [...printed].sort((a, b) => b - a);
      const [s1, s2] = [r.w, r.d].sort((a, b) => b - a);
      if (Math.abs(s1 - p1) / p1 > 0.15 || Math.abs(s2 - p2) / p2 > 0.15) {
        issues.push({
          roomId: r.id,
          message: `${r.name} is ${r.w.toFixed(2)} × ${r.d.toFixed(2)} m but the plan prints ${r.dims_label}.`,
        });
      }
    }
  }
  for (let i = 0; i < rooms.length; i++) {
    for (let j = i + 1; j < rooms.length; j++) {
      const a = rooms[i];
      const b = rooms[j];
      if (a.floor !== b.floor) continue;
      const ox = Math.min(a.x + a.w, b.x + b.w) - Math.max(a.x, b.x);
      const oz = Math.min(a.z + a.d, b.z + b.d) - Math.max(a.z, b.z);
      if (ox > 0.1 && oz > 0.1) {
        issues.push({ roomId: a.id, message: `${a.name} overlaps ${b.name} by about ${(ox * oz).toFixed(1)} m².` });
      }
    }
  }
  return issues;
}

/** A new room placed to the right of everything on that floor. */
export function newRoom(layout: Layout, floor: number): Room {
  const onFloor = layout.rooms.filter((r) => r.floor === floor);
  const x = onFloor.length ? Math.max(...onFloor.map((r) => r.x + r.w)) + 0.5 : 0;
  let n = layout.rooms.length + 1;
  while (layout.rooms.some((r) => r.id === `room-${n}`)) n++;
  return { id: `room-${n}`, name: "New room", floor, kind: "other", x: Math.round(x * 100) / 100, z: 0, w: 3, d: 3, dims_label: null };
}


export type TourSource = { room: string; name: string; design_id: string; kind: "walkthrough" | "reveal" };
export type TourStatus = {
  plan_id: string;
  status: "none" | "queued" | "running" | "done" | "failed";
  video_url?: string;
  error?: string;
  sources: TourSource[];
  max_rooms: number;
};

/** What a tour would hold right now, and the state of the last one. Free. */
export const getTour = (id: string) => send<TourStatus>(`/floorplans/${id}/tour`);

/** Join the rooms' walkthroughs (or before/after reveals) into one video. Free; runs in the background. */
export const startTour = (id: string, refresh = false) =>
  send<TourStatus>(`/floorplans/${id}/tour${refresh ? "?refresh=true" : ""}`, { method: "POST" });
