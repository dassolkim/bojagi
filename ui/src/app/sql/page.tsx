import { Suspense } from "react";
import { Loading } from "@/components/ui";
import { SqlView } from "@/views/SqlView";

export const metadata = { title: "SQL 놀이터 - airt" };

export default function Page() {
  return (
    <Suspense fallback={<Loading />}>
      <SqlView />
    </Suspense>
  );
}
