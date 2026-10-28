"use client";

import { useCallback, useEffect, useState } from "react";
import { getMe, type Me } from "@/lib/api";

/** The signed-in user's email, credit balance and the cost of each action. */
export function useAccount() {
  const [me, setMe] = useState<Me | null>(null);

  const refresh = useCallback(() => {
    getMe()
      .then(setMe)
      .catch(() => setMe(null));
  }, []);

  useEffect(() => {
    refresh();
    window.addEventListener("atelier:credits", refresh);
    return () => window.removeEventListener("atelier:credits", refresh);
  }, [refresh]);

  return me;
}
