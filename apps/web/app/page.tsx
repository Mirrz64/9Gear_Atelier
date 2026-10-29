"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { ReelCard } from "@/components/ReelCard";
import { getPacks, type Pack } from "@/lib/api";
import { formatMoney } from "@/lib/money";
import { FLOORPLANS_ENABLED } from "@/lib/features";
import { SHOWCASE } from "@/lib/showcase";
import { AUTH_ENABLED, supabase } from "@/lib/supabase";

const STEPS = [
  {
    title: "Snap the space",
    text: "A phone photo of the room or venue, as it is today. Empty, cluttered or half-finished, it doesn't matter.",
  },
  {
    title: "Choose a style and colours",
    text: "Forty styles from Japandi to owambe, preset palettes, your client's own colours, or a photo of their aso-ebi.",
  },
  {
    title: "Send the proposal",
    text: "Two options to choose from, a decor list, a priced quote and a walkthrough video, under your own logo.",
  },
];

const AUDIENCES = [
  {
    title: "For interior designers",
    points: [
      "Restyle a client's real room in minutes, keeping its walls, windows and doors where they are",
      "Change one thing at a time: a sofa colour, a rug, the paint",
      "An itemised list of every piece, ready to source and price",
      ...(FLOORPLANS_ENABLED ? ["Floor plans turned into 3D views (preview)"] : ["Before-and-after reels to share with clients and followers"]),
    ],
  },
  {
    title: "For event decorators",
    points: [
      "Dress any hall or garden for weddings, engagements, owambe, birthdays and galas",
      "Match the decor to the celebrant's aso-ebi from a photo of the fabric",
      "Count the chairs, draping and centrepieces, then turn them into a quote",
      "Walkthrough videos and before-and-after reels that win the booking",
    ],
  },
];

export default function Home() {
  const [signedIn, setSignedIn] = useState(!AUTH_ENABLED);
  const [packs, setPacks] = useState<Pack[]>([]);

  useEffect(() => {
    supabase?.auth.getSession().then(({ data }) => setSignedIn(Boolean(data.session)));
    getPacks()
      .then((r) => setPacks(r.packs))
      .catch(() => setPacks([]));
  }, []);

  const start = signedIn ? { href: "/design", label: "Open Atelier" } : { href: "/login?mode=signup", label: "Start free" };
  const cheapest = packs[0];

  return (
    <div className="home">
      <header className="home__bar">
        <Link href="/" className="wordmark">
          9Gear Atelier
        </Link>
        <nav className="home__nav" aria-label="Main">
          <a href="#examples" className="home__nav-section">
            Examples
          </a>
          <a href="#how" className="home__nav-section">
            How it works
          </a>
          <a href="#pricing" className="home__nav-section">
            Pricing
          </a>
          {!signedIn && <Link href="/login">Sign in</Link>}
          <Link href={start.href} className="home__cta home__cta--small">
            {start.label}
          </Link>
        </nav>
      </header>

      <section className="home__hero">
        <div className="home__pitch">
          <h1 className="home__title">Show clients the finished space before you buy a thing.</h1>
          <p className="home__lede">
            Atelier turns a photo of any room or venue into styled designs, a decor list, a quote and a walkthrough,
            for interior designers and event decorators.
          </p>
          <div className="home__actions">
            <Link href={start.href} className="home__cta">
              {signedIn ? start.label : "Start free, no card needed"}
            </Link>
            <a href="#examples" className="home__ghost">
              See examples
            </a>
          </div>
          <p className="home__note">You start with free credits. Pay in pounds or naira when you need more.</p>
        </div>
        <div className="home__stage" aria-hidden="true">
          <div className="phone phone--back">
            <ReelCard file={SHOWCASE[1].file} label={SHOWCASE[1].style} className="phone__video" />
          </div>
          <div className="phone">
            <ReelCard file={SHOWCASE[0].file} label={SHOWCASE[0].style} className="phone__video" eager />
          </div>
        </div>
      </section>

      <section id="examples" className="home__section">
        <h2 className="home__heading">Made with Atelier</h2>
        <p className="home__sub">
          One photo of a cluttered bedroom, four finished rooms. Every reel is made in Atelier in one click, ready for
          Instagram, TikTok or WhatsApp status.
        </p>
        <ul className="reels">
          {SHOWCASE.map((reel) => (
            <li key={reel.file} className="reels__item">
              <div className="phone phone--small">
                <ReelCard file={reel.file} label={`${reel.style}, before and after`} className="phone__video" />
              </div>
              <p className="reels__caption">
                <span>{reel.style}</span>
                {reel.palette}
              </p>
            </li>
          ))}
        </ul>
      </section>

      <section id="how" className="home__section">
        <h2 className="home__heading">From photo to proposal</h2>
        <ol className="steps">
          {STEPS.map((step, i) => (
            <li key={step.title} className="steps__item">
              <span className="steps__n" aria-hidden="true">
                {i + 1}
              </span>
              <h3>{step.title}</h3>
              <p>{step.text}</p>
            </li>
          ))}
        </ol>
      </section>

      <section className="home__section">
        <div className="audiences">
          {AUDIENCES.map((a) => (
            <div key={a.title} className="audience">
              <h2 className="audience__title">{a.title}</h2>
              <ul>
                {a.points.map((p) => (
                  <li key={p}>{p}</li>
                ))}
              </ul>
            </div>
          ))}
        </div>
      </section>

      <section id="pricing" className="home__section">
        <h2 className="home__heading">Pay for what you use</h2>
        <p className="home__sub">
          No subscription. Buy credits when you need them, in pounds by card or Apple Pay, or in naira by card, bank
          transfer or USSD. Credits don&apos;t expire, and if an AI step fails, its credits come straight back.
        </p>
        {packs.length > 0 && (
          <ul className="home-packs">
            {packs.map((p) => (
              <li key={p.key} className="home-pack">
                <p className="home-pack__name">{p.name}</p>
                <p className="home-pack__credits">{p.credits} credits</p>
                <p className="home-pack__price">
                  {Object.entries(p.prices)
                    .map(([currency, amount]) => formatMoney(amount, currency))
                    .join(" or ")}
                </p>
              </li>
            ))}
          </ul>
        )}
        <p className="home__note">
          A design option uses one credit{cheapest ? `, so the ${cheapest.name} pack covers ${cheapest.credits} designs` : ""}.
          Reels, quotes, proposals and fabric matching are free.
        </p>
      </section>

      <section className="home__band">
        <h2 className="home__band-title">Your next client meeting, with the room already designed.</h2>
        <Link href={start.href} className="home__cta home__cta--light">
          {signedIn ? start.label : "Create your free account"}
        </Link>
      </section>

      <footer className="home__footer">
        <p>
          <strong>9Gear Atelier</strong> is made by 9Gear Tech.
        </p>
        <p>Designs are AI-generated concepts. Check measurements and products on site before buying or quoting.</p>
      </footer>
    </div>
  );
}
