// Reveal reels shown on the homepage. To change them, put new files in public/showcase
// (a 540x960 .mp4 and a .jpg poster with the same name) and edit this list.
export type ShowcaseReel = { file: string; style: string; palette: string };

export const SHOWCASE: ShowcaseReel[] = [
  { file: "bohemian-bedroom-1", style: "Bohemian bedroom", palette: "Terracotta and olive" },
  { file: "modern-viking-bedroom-1", style: "Modern Viking bedroom", palette: "Terracotta and olive" },
  { file: "bohemian-bedroom-2", style: "Bohemian bedroom", palette: "Terracotta and olive" },
  { file: "modern-viking-bedroom-2", style: "Modern Viking bedroom", palette: "Terracotta and olive" },
];
