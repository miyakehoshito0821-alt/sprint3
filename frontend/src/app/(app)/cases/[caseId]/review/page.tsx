import { Suspense } from "react";

import { ReviewView } from "@/components/review/review";

// Cache Components: 動的なパラメータを読む部分は Suspense の中に置く
// （node_modules/next/dist/docs/01-app/01-getting-started/08-caching.md）
async function ReviewFromParams({ params }: { params: Promise<{ caseId: string }> }) {
  const { caseId } = await params;
  return <ReviewView caseId={caseId} />;
}

export default function ReviewPage({ params }: PageProps<"/cases/[caseId]/review">) {
  return (
    <Suspense>
      <ReviewFromParams params={params} />
    </Suspense>
  );
}
