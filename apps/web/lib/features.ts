// Features that can be switched on and off without code changes.
// Floor plans stay off until the new plan reader meets its accuracy bar (docs/decisions/005).
export const FLOORPLANS_ENABLED = process.env.NEXT_PUBLIC_FEATURE_FLOORPLANS === "on";
