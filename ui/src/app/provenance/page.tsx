import { Suspense } from "react";
import { Loading } from "@/components/ui";
import { ProvenanceView } from "@/views/ProvenanceView";

export const metadata = { title: "출처 추적 - airt" };

export default function Page() {
  return (
    <Suspense fallback={<Loading />}>
      <ProvenanceView />
    </Suspense>
  );
}
