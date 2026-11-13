import { Suspense } from "react";

import { LoginForm } from "@/components/login/login-form";

export default function LoginPage() {
  return (
    <main className="mx-auto max-w-[1440px] px-6 py-6">
      <section data-id="S-01">
        <Suspense>
          <LoginForm />
        </Suspense>
      </section>
    </main>
  );
}
