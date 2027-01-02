/** Fashion API calls. Photos are private, so they are fetched with the sign-in token, never by plain link. */
import { API_URL, ApiError, authFetch, errorFrom } from "@/lib/api";

export type Measurement = "height" | "chest" | "waist" | "hips" | "shoulder" | "inseam";
export type SizeKey = "top" | "bottom" | "dress" | "shoe";

export type ProfileDetails = {
  name: string;
  range: string;
  measurements: Partial<Record<Measurement, number | string | null>>;
  sizes: Partial<Record<SizeKey, string>>;
  shoe_system: string;
  likes: string;
  dislikes: string;
};

export type Profile = ProfileDetails & {
  id: string;
  kind: "self" | "client";
  photo_version: number | null;
  item_count: number;
};

export type ItemDetails = {
  name: string;
  category: string;
  colour: string;
  brand: string;
  size: string;
  occasions: string[];
  notes: string;
};

export type Item = ItemDetails & { id: string; photo_version: number | null };

export type Options = {
  categories: string[];
  ranges: string[];
  shoe_systems: string[];
  occasions: string[];
  moods: string[];
  styles: string[];
  colours: string[];
  look_cost: number;
  spin: { options: { seconds: number; cost: number }[]; default: number };
};

export type Brief = {
  occasion: string;
  when: string;
  place: string;
  weather: string;
  mood: string[];
  style: string[];
  colours: string[];
  avoid_colours: string[];
  budget: string;
  notes: string;
  source: "both" | "wardrobe" | "new";
};

export type Piece = { category: string; name: string; colour: string; brand: string; size: string; wardrobe_id: string | null };
type Job = { status: "none" | "working" | "done" | "failed" };

export type Look = {
  id: string;
  title: string;
  why: string;
  brief: Brief;
  pieces: Piece[];
  liked: boolean;
  pictures: Job;
  spin: Job;
};

async function request(path: string, init?: RequestInit): Promise<Response> {
  let res: Response;
  try {
    res = await authFetch(`${API_URL}/fashion${path}`, init);
  } catch {
    throw new ApiError("Can't reach Atelier. Check your connection and try again.", 0);
  }
  if (!res.ok) throw await errorFrom(res);
  return res;
}

const get = async <T>(path: string, init?: RequestInit): Promise<T> => (await request(path, init)).json();

const json = (method: string, body: unknown): RequestInit => ({
  method,
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});

const upload = (fields: Record<string, string | File>): RequestInit => {
  const form = new FormData();
  Object.entries(fields).forEach(([key, value]) => form.append(key, value));
  return { method: "POST", body: form };
};

export const getOptions = () => get<Options>("/options");
export const listProfiles = () => get<{ profiles: Profile[] }>("/profiles");
export const createProfile = (body: { kind: string; name: string; range: string; adult: boolean; consent: boolean }) =>
  get<Profile>("/profiles", json("POST", body));
export const getProfile = (id: string) => get<Profile & { wardrobe: Item[] }>(`/profiles/${id}`);
export const updateProfile = (id: string, details: ProfileDetails) => get<Profile>(`/profiles/${id}`, json("PUT", details));
export const deleteProfile = async (id: string) => void (await request(`/profiles/${id}`, { method: "DELETE" }));
export const setProfilePhoto = (id: string, image: File) => get<Profile>(`/profiles/${id}/photo`, upload({ image }));
export const addItem = (profileId: string, image: File, details: ItemDetails) =>
  get<Item>(`/profiles/${profileId}/items`, upload({ image, details: JSON.stringify(details) }));
export const updateItem = (id: string, details: ItemDetails) => get<Item>(`/items/${id}`, json("PUT", details));
export const deleteItem = async (id: string) => void (await request(`/items/${id}`, { method: "DELETE" }));
export const photoBlob = async (path: string) => (await request(path)).blob();

export const label = (value: string) => value.charAt(0).toUpperCase() + value.slice(1);
export const message = (err: unknown) => (err instanceof ApiError ? err.message : "Something went wrong. Please try again.");

export const listLooks = (profileId: string) => get<{ looks: Look[] }>(`/profiles/${profileId}/looks`);
export const suggestLooks = (profileId: string, brief: Brief, options: number) =>
  get<{ looks: Look[] }>(`/profiles/${profileId}/looks`, json("POST", { ...brief, options, share_photo: true }));
export const getLook = (id: string) => get<Look>(`/looks/${id}`);
export const makeSpin = (id: string, seconds: number) => get<Look>(`/looks/${id}/spin`, json("POST", { seconds }));
export const deleteLook = async (id: string) => void (await request(`/looks/${id}`, { method: "DELETE" }));
