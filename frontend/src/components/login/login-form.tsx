"use client";

// S-01 ログイン（04-screens.md S-01、モック #S-01）
import { useRouter, useSearchParams } from "next/navigation";
import { useState, type FormEvent } from "react";

import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { ApiError } from "@/lib/api/client";
import { login } from "@/lib/api/sessions";
import { S01 } from "@/lib/messages";

export function LoginForm() {
  const router = useRouter();
  const expired = useSearchParams().get("expired") === "1";
  const [loginName, setLoginName] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!loginName || !password) {
      setError(S01.emptyInput);
      return;
    }
    setPending(true);
    try {
      await login(loginName, password);
      router.push("/cases");
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : S01.internal);
      setPending(false);
    }
  }

  return (
    <div className="mx-auto mt-24 w-full max-w-sm">
      <div className="mb-6 text-center">
        <div className="text-xl font-semibold text-primary" data-id="S-01.E-05">
          {S01.productName}
        </div>
        <div className="mt-1 text-muted-foreground" data-id="S-01.E-07">
          {S01.department}
        </div>
      </div>
      <Card className="p-6">
        <form onSubmit={submit} noValidate>
          {error ? (
            <Alert variant="warn" className="mb-4" data-id="S-01.E-04">
              {error}
            </Alert>
          ) : expired ? (
            <Alert variant="info" className="mb-4" data-id="S-01.E-06">
              {S01.expired}
            </Alert>
          ) : null}
          <Label htmlFor="login-user">ユーザー名</Label>
          <Input
            id="login-user"
            className="mt-1.5 mb-4"
            autoComplete="username"
            value={loginName}
            onChange={(e) => setLoginName(e.target.value)}
            data-id="S-01.E-01"
          />
          <Label htmlFor="login-pass">パスワード</Label>
          <Input
            id="login-pass"
            type="password"
            className="mt-1.5 mb-6"
            autoComplete="current-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            data-id="S-01.E-02"
          />
          <Button type="submit" className="w-full" disabled={pending} data-id="S-01.E-03">
            ログイン
          </Button>
        </form>
      </Card>
    </div>
  );
}
