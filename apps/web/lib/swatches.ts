// Three colours per style, shown as a fabric-swatch strip in the style picker.
// Purely visual: the API decides what each style actually means.
const SWATCHES: Record<string, [string, string, string]> = {
  modern: ["#2E2E2C", "#D8D5CF", "#C9A227"],
  contemporary: ["#E8DFD3", "#B9A48A", "#6F7D6A"],
  traditional_british: ["#3F5240", "#8C2F39", "#C9B38A"],
  classical: ["#F2EEE6", "#B9975B", "#3D4A6B"],
  modern_viking: ["#3B2F2A", "#8A8F8C", "#D8CFC2"],
  roman: ["#B5583A", "#E9E3D8", "#6E7F5A"],
  light_remodel: ["#DADFE1", "#A9B8A5", "#F3EFE8"],
  minimalist: ["#F2F1EE", "#CFCBC4", "#3A3A38"],
  scandinavian: ["#F5F4F0", "#D9C7A7", "#9BA8A0"],
  japandi: ["#E6DDD0", "#B49A7A", "#2F2A26"],
  industrial: ["#5A5A58", "#8B5A3C", "#1F1F1F"],
  mid_century_modern: ["#7A4A2A", "#D79A2B", "#2E6E6A"],
  georgian: ["#8A9A8B", "#E8E1D3", "#5A2E22"],
  victorian: ["#4A1F3A", "#1E4A3E", "#B08A3E"],
  french_country: ["#F1ECE2", "#9DB0C8", "#B9A7C9"],
  coastal: ["#F6F3EC", "#BFD6E2", "#3E6A8A"],
  farmhouse: ["#F2EFE8", "#8C6A4A", "#2B2B2B"],
  bohemian: ["#B5583A", "#D8A65A", "#3E7A6A"],
  afro_contemporary: ["#B5583A", "#D4A24C", "#1C1A17"],
  moroccan: ["#1F4E8C", "#D99A2B", "#B5583A"],
  mediterranean: ["#F3EEE4", "#C76B45", "#2F5D8A"],
  art_deco: ["#111111", "#C8A55A", "#1E5B45"],
  hollywood_regency: ["#E8A6B8", "#111111", "#C8A55A"],
  luxury_modern: ["#EDE8E1", "#8C7A66", "#B08A3E"],
  maximalist: ["#C2185B", "#1E5B45", "#F2B705"],
  wedding_all_white: ["#FFFFFF", "#EDEBE7", "#D7D2C8"],
  traditional_engagement: ["#7B1E3A", "#C8A55A", "#1E5B45"],
  rustic_wedding: ["#8C6A4A", "#E8E1D3", "#7F9A7B"],
  kids_party: ["#FF6B6B", "#4ECDC4", "#FFE66D"],
  baby_shower: ["#F7D6E0", "#CDE7F0", "#FFF4D6"],
  naming_ceremony: ["#F3EEDC", "#C8A55A", "#9CAF88"],
  conference: ["#1F2A44", "#E3E5E7", "#3E6A8A"],
  product_launch: ["#111111", "#6E56CF", "#F5F6F8"],
  gatsby_glam: ["#111111", "#C8A55A", "#F5F2EA"],
  christmas_party: ["#A61B29", "#1E5B45", "#C8A55A"],
  wedding_classic_gold: ["#F8F6F2", "#C8A55A", "#E7D2CB"],
  owambe_vibrant: ["#D61F7E", "#F2B705", "#1B7F5A"],
  birthday_modern: ["#F28DB2", "#6E56CF", "#FFD166"],
  corporate_minimal: ["#1F2A44", "#C0C5CE", "#F5F6F8"],
  garden_romantic: ["#7F9A7B", "#E8C4C0", "#F3EFE6"],
};

const FALLBACK: [string, string, string] = ["#C9CFC8", "#9AA49A", "#E4E7E2"];

export function swatchFor(styleKey: string): [string, string, string] {
  return SWATCHES[styleKey] ?? FALLBACK;
}
