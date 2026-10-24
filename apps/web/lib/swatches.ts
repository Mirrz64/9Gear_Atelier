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
