import { TokenStore } from "@/lib/auth";
import { api, ApiError, setUnauthorizedHandler } from "@/lib/api";

function mockFetch(status: number, body: unknown) {
  const fn = vi.fn().mockResolvedValue({ status, ok: status >= 200 && status < 300, text: async () => (body === null ? "" : JSON.stringify(body)) });
  vi.stubGlobal("fetch", fn);
  return fn;
}

describe("TokenStore", () => {
  beforeEach(() => TokenStore.clear());
  it("stores, reads and clears the token", () => {
    expect(TokenStore.getToken()).toBeNull();
    TokenStore.setToken("abc");
    expect(TokenStore.getToken()).toBe("abc");
    expect(TokenStore.hasToken()).toBe(true);
    TokenStore.clear();
    expect(TokenStore.hasToken()).toBe(false);
  });
});

describe("ApiClient", () => {
  beforeEach(() => { TokenStore.clear(); setUnauthorizedHandler(null); });
  afterEach(() => vi.unstubAllGlobals());

  it("attaches Authorization Bearer header", async () => {
    TokenStore.setToken("tok");
    const f = mockFetch(200, { ok: 1 });
    await api.get("/api/x");
    expect((f.mock.calls[0][1].headers as Record<string, string>).Authorization).toBe("Bearer tok");
  });
  it("on 401 clears token and calls the unauthorized handler with hadToken", async () => {
    TokenStore.setToken("tok");
    mockFetch(401, { detail: "x" });
    const h = vi.fn();
    setUnauthorizedHandler(h);
    await expect(api.get("/api/x")).rejects.toBeInstanceOf(ApiError);
    expect(TokenStore.getToken()).toBeNull();
    expect(h).toHaveBeenCalledTimes(1);
    expect(h).toHaveBeenCalledWith(true);

    // 토큰 없이 첫 방문 시 401 은 hadToken=false 로 전달되어 세션 만료 배너를 띄우지 않음
    mockFetch(401, { detail: "x" });
    await expect(api.get("/api/x")).rejects.toBeInstanceOf(ApiError);
    expect(h).toHaveBeenLastCalledWith(false);
  });
  it("login-style calls (auth=false) do not trigger logout on 401", async () => {
    mockFetch(401, { detail: { code: "INVALID_CREDENTIALS", message: "bad" } });
    const h = vi.fn(); setUnauthorizedHandler(h);
    await expect(api.post("/api/auth/login", {}, false)).rejects.toMatchObject({ status: 401, code: "INVALID_CREDENTIALS", message: "bad" });
    expect(h).not.toHaveBeenCalled();
  });
  it("maps error body code/message", async () => {
    mockFetch(422, { detail: { code: "WEIGHT_SUM_NOT_100", message: "sum" } });
    await expect(api.put("/api/x", {})).rejects.toMatchObject({ status: 422, code: "WEIGHT_SUM_NOT_100" });
  });
});
