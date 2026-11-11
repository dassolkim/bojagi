import { Suspense } from "react";
import { Loading } from "@/components/ui";
import { CatalogView } from "@/views/CatalogView";

export const metadata = { title: "카탈로그 - airt" };

export default function Page() {
  return (
    <Suspense fallback={<Loading />}>
      <CatalogView />
    </Suspense>
  );
}
