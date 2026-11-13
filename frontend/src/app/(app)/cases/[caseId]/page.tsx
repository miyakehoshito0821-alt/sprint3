import { Suspense } from "react";

import { CaseDetailView } from "@/components/case-detail/case-detail";

// Cache Components: 動的なパラメータを読む部分は Suspense の中に置く
// （node_modules/next/dist/docs/01-app/01-getting-started/08-caching.md）
async function CaseDetailFromParams({ params }: { params: Promise<{ caseId: string }> }) {
  const { caseId } = await params;
  return <CaseDetailView caseId={caseId} />;
}

export default function CaseDetailPage({ params }: PageProps<"/cases/[caseId]">) {
  return (
    <Suspense>
      <CaseDetailFromParams params={params} />
    </Suspense>
  );
}
