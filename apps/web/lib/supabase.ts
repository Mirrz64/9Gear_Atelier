import { createClient, type SupabaseClient } from "@supabase/supabase-js";

const url = process.env.NEXT_PUBLIC_SUPABASE_URL;
const key = process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY;

/** Sign-in is on when Supabase is configured. Without it the app runs in local dev mode. */
export const AUTH_ENABLED = Boolean(url && key);

export const supabase: SupabaseClient | null = AUTH_ENABLED ? createClient(url!, key!) : null;

export async function accessToken(): Promise<string | null> {
  if (!supabase) return null;
  const { data } = await supabase.auth.getSession();
  return data.session?.access_token ?? null;
}
