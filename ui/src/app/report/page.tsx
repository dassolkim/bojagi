import { Suspense } from "react";
import { Loading } from "@/components/ui";
import { ReportView } from "@/views/ReportView";

export const metadata = { title: "운영 리포트 - airt" };

export default function Page() {
  return (
    <Suspense fallback={<Loading />}>
      <ReportView />
    </Suspense>
  );
}
