import { Suspense } from "react";
import { Loading } from "@/components/ui";
import { DatasetView } from "@/views/DatasetView";

export const metadata = { title: "데이터셋 상세 - airt" };

export default function Page() {
  return (
    <Suspense fallback={<Loading />}>
      <DatasetView />
    </Suspense>
  );
}
