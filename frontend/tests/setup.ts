// テストごとに描いた画面を片付ける（Testing Library）
import { cleanup } from "@testing-library/react";
import { afterEach } from "vitest";

afterEach(() => cleanup());
