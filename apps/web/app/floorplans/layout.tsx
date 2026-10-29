import { notFound } from "next/navigation";
import { FLOORPLANS_ENABLED } from "@/lib/features";

// Floor plan pages only exist while the feature is switched on (NEXT_PUBLIC_FEATURE_FLOORPLANS=on).
export default function FloorplansLayout({ children }: { children: React.ReactNode }) {
  if (!FLOORPLANS_ENABLED) notFound();
  return <>{children}</>;
}
