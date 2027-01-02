import { accessToken } from "@/lib/supabase";

export const API_URL = (process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8000").replace(/\/$/, "");

export const MAX_UPLOAD_MB = 15;

export const MAX_INSTRUCTION_CHARS = 300;

export type Mode = "interior" | "event";

export type Style = {
  key: string;
  name: string;
  details: string;
  group: string;
};

export type Palette = {
  key: string;
  name: string;
  colours: { name: string; hex: string }[];
};

export const MAX_VARIATIONS = 3;
export const MAX_CUSTOM_COLOURS = 3;

export type StyleLibrary = Record<Mode, Style[]>;

export type Design = {
  id: string;
  kind: "style" | "refine";
  parent_id: string | null;
  instruction: string | null;
  batch_id: string | null;
  variant: number | null;
  palette: string;
  mode: Mode;
  style: string;
  room: string;
  provider: string;
  seconds: number;
  original_url: string;
  image_url: string;
};

export class ApiError extends Error {
  status: number;

  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

const UNREACHABLE =
  "Can't reach the design server. Check that the API is running on port 8000, then reload.";

/** fetch() to our API with the signed-in user's token attached. */
export async function authFetch(url: string, init: RequestInit = {}): Promise<Response> {
  const token = await accessToken();
  const headers = new Headers(init.headers);
  if (token) headers.set("Authorization", `Bearer ${token}`);
  return fetch(url, { ...init, headers });
}

/** Tells the credit balance in the header to refresh after anything that may have spent credits. */
export function creditsChanged() {
  if (typeof window !== "undefined") window.dispatchEvent(new Event("atelier:credits"));
}

export type Me = {
  id: string;
  email: string;
  credits: number;
  team_role?: "none" | "owner" | "member";
  costs: { design_option: number; refine: number; items: number; walkthrough: number };
  walkthrough?: { options: { seconds: number; cost: number }[]; default: number };
};

export function fileUrl(path: string): string {
  return `${API_URL}${path}`;
}

export async function errorFrom(res: Response): Promise<ApiError> {
  let detail: unknown;
  try {
    detail = (await res.json()).detail;
  } catch {
    detail = undefined;
  }

  if (res.status === 413) {
    return new ApiError(`That photo is over ${MAX_UPLOAD_MB} MB. Choose a smaller one.`, 413);
  }
  if (res.status === 401) {
    return new ApiError("Your session has ended. Please sign in again.", 401);
  }
  if (res.status === 402 && typeof detail === "string") {
    return new ApiError(`${detail} Buy more credits or ask us for a top-up.`, 402);
  }
  if (res.status === 502) {
    return new ApiError("The design service didn't return an image. Try again in a moment.", 502);
  }
  if (res.status === 503) {
    return new ApiError("No image service is set up yet. Add an API key to apps/api/.env and restart the API.", 503);
  }
  if (typeof detail === "string") {
    return new ApiError(detail, res.status);
  }
  if (Array.isArray(detail) && detail.length > 0) {
    // FastAPI form validation errors: [{ loc: [...], msg: "..." }]
    const first = detail[0] as { loc?: unknown[]; msg?: string };
    const field = first.loc?.[first.loc.length - 1];
    return new ApiError(`${field ? `${String(field)}: ` : ""}${first.msg ?? "Invalid request"}`, res.status);
  }
  return new ApiError(`Request failed with status ${res.status}.`, res.status);
}

/** Download everything we hold about the signed-in person as one JSON file. */
export async function downloadMyData(): Promise<void> {
  let res: Response;
  try {
    res = await authFetch(`${API_URL}/me/export`);
  } catch {
    throw new ApiError(UNREACHABLE, 0);
  }
  if (!res.ok) throw await errorFrom(res);
  const url = URL.createObjectURL(await res.blob());
  const link = document.createElement("a");
  link.href = url;
  link.download = "9gear-atelier-my-data.json";
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

/** Download a one-page PDF mood board for a design. Free. */
export async function downloadMoodboard(designId: string): Promise<void> {
  let res: Response;
  try {
    res = await authFetch(`${API_URL}/designs/${designId}/moodboard`);
  } catch {
    throw new ApiError(UNREACHABLE, 0);
  }
  if (!res.ok) throw await errorFrom(res);
  const url = URL.createObjectURL(await res.blob());
  const link = document.createElement("a");
  link.href = url;
  link.download = `mood-board-${designId.slice(0, 8)}.pdf`;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

export type Team = {
  role: "none" | "owner" | "member";
  owner_email: string;
  members: { id: string; email: string; joined_at: number }[];
  invites: { code: string; created_at: number }[];
  max: number;
};
export const getTeam = () => call<Team>("/team");
export const createInvite = () => call<Team & { code: string }>("/team/invites", { method: "POST" });
export const cancelInvite = (code: string) => call<Team>(`/team/invites/${encodeURIComponent(code)}`, { method: "DELETE" });
export const joinTeam = (code: string) => call<Team>("/team/join", json("POST", { code }));
export const removeTeamMember = (id: string) => call<Team>(`/team/members/${encodeURIComponent(id)}`, { method: "DELETE" });
export const leaveTeam = () => call<Team>("/team/leave", { method: "POST" });

export type Referral = { enabled: boolean; credits: number; code: string; redeemed: boolean; rewarded_count: number; max: number };
export const getReferral = () => call<Referral>("/referral");
export const redeemReferral = (code: string) => call<Referral>("/referral/redeem", json("POST", { code }));

export type DeletedAccount = {
  deleted: boolean;
  designs_removed: number;
  floor_plans_removed: number;
  fashion_profiles_removed?: number;
  sign_in_removed: boolean;
  note: string;
};

/** Delete the signed-in person's designs, plans, photos, studio settings and email. */
export async function deleteMyAccount(): Promise<DeletedAccount> {
  let res: Response;
  try {
    res = await authFetch(`${API_URL}/me`, {
      method: "DELETE",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ confirm: "DELETE" }),
    });
  } catch {
    throw new ApiError(UNREACHABLE, 0);
  }
  if (!res.ok) throw await errorFrom(res);
  return res.json();
}

export async function getStyles(): Promise<StyleLibrary> {
  let res: Response;
  try {
    res = await authFetch(`${API_URL}/styles`);
  } catch {
    throw new ApiError(UNREACHABLE, 0);
  }
  if (!res.ok) throw await errorFrom(res);
  return res.json();
}

export async function getPalettes(): Promise<Palette[]> {
  let res: Response;
  try {
    res = await authFetch(`${API_URL}/palettes`);
  } catch {
    throw new ApiError(UNREACHABLE, 0);
  }
  if (!res.ok) throw await errorFrom(res);
  return res.json();
}

export type ExtraOption = { key: string; label: string; group: string };

/** Lighting and drapery add-ons for each mode. */
export async function getExtras(): Promise<Record<Mode, ExtraOption[]>> {
  let res: Response;
  try {
    res = await authFetch(`${API_URL}/extras`);
  } catch {
    throw new ApiError(UNREACHABLE, 0);
  }
  if (!res.ok) throw await errorFrom(res);
  return res.json();
}

export type DesignBatch = {
  batch_id: string;
  designs: Design[];
  failed: number;
};

export async function createDesign(input: {
  file: File;
  mode: Mode;
  style: string;
  room: string;
  variations: number;
  palette: string;
  colours: string[];
  extras?: string[];
}): Promise<DesignBatch> {
  const form = new FormData();
  form.append("image", input.file);
  form.append("mode", input.mode);
  form.append("style", input.style);
  form.append("room", input.room);
  form.append("variations", String(input.variations));
  form.append("palette", input.palette);
  form.append("colours", input.colours.join(","));
  form.append("extras", (input.extras ?? []).join(","));

  let res: Response;
  try {
    res = await authFetch(`${API_URL}/designs`, { method: "POST", body: form });
  } catch {
    throw new ApiError(UNREACHABLE, 0);
  }
  if (!res.ok) throw await errorFrom(res);
  const body = await res.json();
  creditsChanged();
  return body;
}

export async function refineDesign(designId: string, instruction: string): Promise<Design> {
  const form = new FormData();
  form.append("instruction", instruction);

  let res: Response;
  try {
    res = await authFetch(`${API_URL}/designs/${designId}/refine`, { method: "POST", body: form });
  } catch {
    throw new ApiError(UNREACHABLE, 0);
  }
  if (!res.ok) throw await errorFrom(res);
  const body = await res.json();
  creditsChanged();
  return body;
}

export type DecorItem = {
  category: string;
  name: string;
  quantity: number;
  details: string;
  size: string | null;
};

export type DecorList = {
  design_id: string;
  summary: string;
  items: DecorItem[];
};

export async function getDecorList(designId: string, refresh = false): Promise<DecorList> {
  let res: Response;
  try {
    res = await authFetch(`${API_URL}/designs/${designId}/items${refresh ? "?refresh=true" : ""}`, {
      method: "POST",
    });
  } catch {
    throw new ApiError(UNREACHABLE, 0);
  }
  if (!res.ok) throw await errorFrom(res);
  const body = await res.json();
  creditsChanged();
  return body;
}

export type WalkthroughStatus = {
  design_id: string;
  status: "none" | "queued" | "running" | "done" | "failed";
  video_url?: string;
  clip_seconds?: number;
  error?: string;
};

async function walkthroughCall(designId: string, init?: RequestInit, query = ""): Promise<WalkthroughStatus> {
  let res: Response;
  try {
    res = await authFetch(`${API_URL}/designs/${designId}/walkthrough${query}`, init);
  } catch {
    throw new ApiError(UNREACHABLE, 0);
  }
  if (res.status === 503) {
    return Promise.reject(
      new ApiError("Walkthrough videos aren't set up yet. Add FAL_KEY to apps/api/.env and restart the API.", 503),
    );
  }
  if (!res.ok) throw await errorFrom(res);
  return res.json();
}

export function getWalkthrough(designId: string): Promise<WalkthroughStatus> {
  return walkthroughCall(designId);
}

export async function startWalkthrough(designId: string, refresh = false, seconds?: number): Promise<WalkthroughStatus> {
  const query = new URLSearchParams();
  if (refresh) query.set("refresh", "true");
  if (seconds) query.set("seconds", String(seconds));
  const status = await walkthroughCall(designId, { method: "POST" }, query.toString() ? `?${query.toString()}` : "");
  creditsChanged();
  return status;
}

export type ExtractedColour = { hex: string; name: string };

export async function extractColours(file: File): Promise<ExtractedColour[]> {
  const form = new FormData();
  form.append("image", file);
  let res: Response;
  try {
    res = await authFetch(`${API_URL}/palettes/extract`, { method: "POST", body: form });
  } catch {
    throw new ApiError(UNREACHABLE, 0);
  }
  if (!res.ok) throw await errorFrom(res);
  return (await res.json()).colours;
}

export async function makeReel(designId: string, refresh = false): Promise<{ video_url: string }> {
  let res: Response;
  try {
    res = await authFetch(`${API_URL}/designs/${designId}/reel${refresh ? "?refresh=true" : ""}`, { method: "POST" });
  } catch {
    throw new ApiError(UNREACHABLE, 0);
  }
  if (!res.ok) throw await errorFrom(res);
  return res.json();
}

// ---------- studio, quotes and proposals ----------

export const CURRENCIES = ["GBP", "NGN", "USD", "EUR"] as const;
export const UNITS = ["each", "per metre", "per set", "per table", "per hour", "flat fee"] as const;

export type PriceItem = { name: string; price: number; unit: string; supplier?: string; cost?: number | null };

export type Studio = {
  id?: string;
  /** The studio's name inside the app; clients see the business name. */
  label?: string;
  business_name: string;
  tagline: string;
  email: string;
  phone: string;
  website: string;
  footer_note: string;
  brand_colour: string;
  currency: string;
  markup_percent: number;
  vat_percent: number;
  deposit_percent: number;
  terms: string;
  has_logo: boolean;
  logo_url: string | null;
  price_list: PriceItem[];
};

export type QuoteLine = {
  name: string;
  category: string;
  quantity: number;
  unit: string;
  unit_price: number;
  priced_from: string | null;
  supplier?: string;
  /** What the studio pays per unit. Never sent to clients. */
  unit_cost?: number | null;
  line_total?: number;
};

export type Quote = {
  design_id: string;
  currency: string;
  client_name: string;
  event_date: string;
  notes: string;
  markup_percent: number;
  vat_percent: number;
  deposit_percent: number;
  lines: QuoteLine[];
  totals: {
    subtotal: number;
    markup_amount: number;
    vat_amount: number;
    total: number;
    deposit_amount: number;
    balance: number;
  };
};

export type ClientComment = { id: string; side: "client" | "designer"; name: string; text: string; at: number; seen?: boolean };
export type Feedback = { approval: { name: string; note: string; at: number } | null; comments: ClientComment[] };
export type ProposalOption = { id: string; variant: number | null; image_url: string };

export type Proposal = {
  /** The other options made in the same go (empty when there was only one). */
  options: ProposalOption[];
  /** The option a client approved, if any. */
  chosen: { id: string; variant: number | null; by: string } | null;
  feedback: Feedback;
  /** `fingerprint` is set when there is a priced quote to sign; it ties a signature to what was on screen. */
  contract: { fingerprint: string | null; signed: boolean };
  studio: Omit<Studio, "price_list">;
  design: Design;
  style_name: string;
  before_url: string;
  items: DecorList | null;
  quote: Quote | null;
  walkthrough_url: string | null;
  reel_url: string | null;
};

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await authFetch(`${API_URL}${path}`, init);
  } catch {
    throw new ApiError(UNREACHABLE, 0);
  }
  if (!res.ok) throw await errorFrom(res);
  return res.json();
}

const json = (method: string, body: unknown): RequestInit => ({
  method,
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});

export const getMe = () => call<Me>("/me");
export type ClientSummary = { approved: boolean; comments: number; unread: number };
export const getMyDesigns = () =>
  call<{ designs: (Partial<Design> & { id: string; image_url: string; created_at: number; client?: ClientSummary })[] }>("/designs");

/* ---------- client feedback on a proposal (the first two need no sign-in) ---------- */

export const sendClientComment = (designId: string, name: string, text: string) =>
  call<{ feedback: Feedback }>(`/designs/${designId}/comments`, json("POST", { name, text }));
export const approveDesign = (designId: string, name: string, note: string, agree = false, fingerprint: string | null = null) =>
  call<{ feedback: Feedback }>(`/designs/${designId}/approve`, json("POST", { name, note, agree, fingerprint }));

export type Agreement = {
  id: string;
  name: string;
  signed_at: number;
  fingerprint: string;
  withdrawn_at: number | null;
  changed_since: boolean;
  document: {
    studio: { business_name: string; email: string; phone: string };
    terms: string;
    quote: Omit<Quote, "design_id">;
  };
};
export const getAgreement = (designId: string) => call<Agreement>(`/designs/${designId}/agreement`);
/** Designer only. Opening it marks the client's comments as read. */
export const getFeedback = (designId: string) => call<Feedback>(`/designs/${designId}/feedback`);
export const replyToClient = (designId: string, text: string) => call<Feedback>(`/designs/${designId}/feedback/reply`, json("POST", { text }));
export const reopenApproval = (designId: string) => call<Feedback>(`/designs/${designId}/feedback/reopen`, { method: "POST" });
export const getDesign = (designId: string) => call<Design>(`/designs/${designId}`);
/** Every version made from the same photo, oldest first. */
export const getVersions = (designId: string) => call<{ versions: Design[] }>(`/designs/${designId}/versions`);

export type Pack = { key: string; name: string; credits: number; prices: Record<string, number> };
export type PayProvider = { key: "stripe" | "paystack"; currency: string };
export type Order = {
  id: string;
  provider: string;
  pack: string;
  credits: number;
  amount_minor: number;
  currency: string;
  status: "pending" | "paid" | "failed" | "mismatch";
  created_at: number;
};

export const getPacks = () => call<{ packs: Pack[]; providers: PayProvider[] }>("/billing/packs");
export const startCheckout = (pack: string, provider: string) =>
  call<{ order_id: string; url: string }>("/billing/checkout", json("POST", { pack, provider }));
export async function confirmOrder(orderId: string) {
  const body = await call<{ order: Order; status: Order["status"]; credits: number }>(
    `/billing/orders/${orderId}/confirm`,
    { method: "POST" },
  );
  creditsChanged();
  return body;
}
export const getOrders = () => call<{ orders: Order[] }>("/billing/orders");

/** Which studio: one by id, or whichever a design or floor plan uses. Nothing means the first studio. */
export type StudioRef = { studio?: string; design?: string; plan?: string };
const studioQuery = (ref: StudioRef = {}) => {
  const q = new URLSearchParams(Object.entries(ref).filter(([, v]) => v) as [string, string][]).toString();
  return q ? `?${q}` : "";
};
export const getStudio = (ref?: StudioRef) => call<Studio>(`/studio${studioQuery(ref)}`);
export const saveStudio = (studio: Studio, ref?: StudioRef) => call<Studio>(`/studio${studioQuery(ref)}`, json("PUT", studio));
export const deleteLogo = (studio?: string) => call<Studio>(`/studio/logo${studioQuery({ studio })}`, { method: "DELETE" });
export function uploadLogo(file: File, studio?: string) {
  const form = new FormData();
  form.append("image", file);
  return call<Studio>(`/studio/logo${studioQuery({ studio })}`, { method: "POST", body: form });
}
export const listStudios = () => call<{ studios: Studio[] }>("/studios");
export const createStudio = (label: string, copy_from?: string) => call<Studio>("/studios", json("POST", { label, copy_from }));
export async function deleteStudio(id: string): Promise<void> {
  const res = await authFetch(`${API_URL}/studios/${id}`, { method: "DELETE" });
  if (!res.ok) throw await errorFrom(res);
}
export const studioName = (s: Studio) => s.label || s.business_name;

/* ---------- projects ---------- */

export type Project = {
  id: string;
  name: string;
  status: "open" | "finished";
  created_at: number;
  updated_at: number;
  studio: { id: string; name: string };
  design_count: number;
  plan_count: number;
  cover_url: string | null;
};
export type ProjectDetail = Project & {
  designs: { id: string; image_url: string; mode: Mode; style: string; room: string; palette: string; created_at: number }[];
  plans: { id: string; name: string; image_url: string; room_count: number }[];
};
export const listProjects = () => call<{ projects: Project[] }>("/projects");
export const createProject = (name: string, studio_id: string) => call<ProjectDetail>("/projects", json("POST", { name, studio_id }));
export const getProject = (id: string) => call<ProjectDetail>(`/projects/${id}`);
export const updateProject = (id: string, change: { name?: string; studio_id?: string; status?: string }) =>
  call<ProjectDetail>(`/projects/${id}`, json("PATCH", change));
export const addToProject = (id: string, item: { design_id?: string; plan_id?: string }) =>
  call<ProjectDetail>(`/projects/${id}/items`, json("POST", item));
export const projectContaining = (item: { design?: string; plan?: string }) =>
  call<{ project: Project | null }>(`/projects/containing${studioQuery(item)}`);

/** `base` is "/designs" for a design's quote, or "/floorplans" for the quote on a floor plan's furniture. */
export const createQuote = (id: string, refresh = false, base = "/designs") =>
  call<Quote>(`${base}/${id}/quote${refresh ? "?refresh=true" : ""}`, { method: "POST" });
export const getQuote = (id: string, base = "/designs") => call<Quote>(`${base}/${id}/quote`);
export const saveQuote = (id: string, quote: Quote, base = "/designs") => call<Quote>(`${base}/${id}/quote`, json("PUT", quote));
export const getProposal = (designId: string) => call<Proposal>(`/designs/${designId}/proposal`);

export async function downloadImage(url: string, filename: string): Promise<void> {
  const res = await fetch(url);
  if (!res.ok) throw new ApiError("The file could not be downloaded.", res.status);
  const blobUrl = URL.createObjectURL(await res.blob());
  const link = document.createElement("a");
  link.href = blobUrl;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(blobUrl);
}
