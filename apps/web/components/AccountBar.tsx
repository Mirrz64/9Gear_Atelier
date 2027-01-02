"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useAccount } from "@/lib/account";
import { INTERIORS_OPEN } from "@/lib/products";
import { AUTH_ENABLED, supabase } from "@/lib/supabase";

export function AccountBar({ current }: { current?: "design" | "projects" | "studio" | "floorplans" | "account" }) {
  const me = useAccount();
  const router = useRouter();

  // interiors links stay on interiors pages, and everywhere once interiors is open again
  const showInteriors = INTERIORS_OPEN || (current !== undefined && current !== "account");

  async function signOut() {
    await supabase?.auth.signOut();
    router.replace("/login");
  }

  return (
    <nav className="account" aria-label="Account">
      <Link href="/fashion" className="account__link">
        Fashion
      </Link>
      {showInteriors && (
        <>
          <Link href="/design" className={`account__link${current === "design" ? " is-current" : ""}`}>
            Design
          </Link>
          <Link href="/projects" className={`account__link${current === "projects" ? " is-current" : ""}`}>
            Projects
          </Link>
          <Link href="/studio" className={`account__link${current === "studio" ? " is-current" : ""}`}>
            Studio
          </Link>
          <Link href="/floorplans" className={`account__link${current === "floorplans" ? " is-current" : ""}`}>
            Floor plans (preview)
          </Link>
        </>
      )}
      {me && (
        <Link href="/credits" className={`account__credits${me.credits < 3 ? " is-low" : ""}`} title="Buy credits">
          {me.credits} credit{me.credits === 1 ? "" : "s"}
        </Link>
      )}
      {AUTH_ENABLED && (
        <Link href="/account" className={`account__link${current === "account" ? " is-current" : ""}`}>
          Account
        </Link>
      )}
      {AUTH_ENABLED && (
        <button type="button" className="text-button" onClick={signOut}>
          Sign out
        </button>
      )}
    </nav>
  );
}
