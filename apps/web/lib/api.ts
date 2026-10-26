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

export function fileUrl(path: string): string {
  return `${API_URL}${path}`;
}

async function errorFrom(res: Response): Promise<ApiError> {
  let detail: unknown;
  try {
    detail = (await res.json()).detail;
  } catch {
    detail = undefined;
  }

  if (res.status === 413) {
    return new ApiError(`That photo is over ${MAX_UPLOAD_MB} MB. Choose a smaller one.`, 413);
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

export async function getStyles(): Promise<StyleLibrary> {
  let res: Response;
  try {
    res = await fetch(`${API_URL}/styles`);
  } catch {
    throw new ApiError(UNREACHABLE, 0);
  }
  if (!res.ok) throw await errorFrom(res);
  return res.json();
}

export async function getPalettes(): Promise<Palette[]> {
  let res: Response;
  try {
    res = await fetch(`${API_URL}/palettes`);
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
}): Promise<DesignBatch> {
  const form = new FormData();
  form.append("image", input.file);
  form.append("mode", input.mode);
  form.append("style", input.style);
  form.append("room", input.room);
  form.append("variations", String(input.variations));
  form.append("palette", input.palette);
  form.append("colours", input.colours.join(","));

  let res: Response;
  try {
    res = await fetch(`${API_URL}/designs`, { method: "POST", body: form });
  } catch {
    throw new ApiError(UNREACHABLE, 0);
  }
  if (!res.ok) throw await errorFrom(res);
  return res.json();
}

export async function refineDesign(designId: string, instruction: string): Promise<Design> {
  const form = new FormData();
  form.append("instruction", instruction);

  let res: Response;
  try {
    res = await fetch(`${API_URL}/designs/${designId}/refine`, { method: "POST", body: form });
  } catch {
    throw new ApiError(UNREACHABLE, 0);
  }
  if (!res.ok) throw await errorFrom(res);
  return res.json();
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
    res = await fetch(`${API_URL}/designs/${designId}/items${refresh ? "?refresh=true" : ""}`, {
      method: "POST",
    });
  } catch {
    throw new ApiError(UNREACHABLE, 0);
  }
  if (!res.ok) throw await errorFrom(res);
  return res.json();
}

export type WalkthroughStatus = {
  design_id: string;
  status: "none" | "queued" | "running" | "done" | "failed";
  video_url?: string;
  error?: string;
};

async function walkthroughCall(designId: string, init?: RequestInit, query = ""): Promise<WalkthroughStatus> {
  let res: Response;
  try {
    res = await fetch(`${API_URL}/designs/${designId}/walkthrough${query}`, init);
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

export function startWalkthrough(designId: string, refresh = false): Promise<WalkthroughStatus> {
  return walkthroughCall(designId, { method: "POST" }, refresh ? "?refresh=true" : "");
}

export type ExtractedColour = { hex: string; name: string };

export async function extractColours(file: File): Promise<ExtractedColour[]> {
  const form = new FormData();
  form.append("image", file);
  let res: Response;
  try {
    res = await fetch(`${API_URL}/palettes/extract`, { method: "POST", body: form });
  } catch {
    throw new ApiError(UNREACHABLE, 0);
  }
  if (!res.ok) throw await errorFrom(res);
  return (await res.json()).colours;
}

export async function makeReel(designId: string, refresh = false): Promise<{ video_url: string }> {
  let res: Response;
  try {
    res = await fetch(`${API_URL}/designs/${designId}/reel${refresh ? "?refresh=true" : ""}`, { method: "POST" });
  } catch {
    throw new ApiError(UNREACHABLE, 0);
  }
  if (!res.ok) throw await errorFrom(res);
  return res.json();
}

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
