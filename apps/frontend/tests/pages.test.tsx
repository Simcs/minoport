import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { PrivacyProvider } from "@/contexts/PrivacyContext";
import PortfolioConfigSection from "@/components/settings/PortfolioConfigSection";
import SetupPage from "@/app/setup/page";
import LoginPage from "@/app/login/page";

const replace = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ replace, push: vi.fn() }), usePathname: () => "/" }));
const signIn = vi.fn();
let authState = { loading: false, needsSetup: true, signIn, sessionExpired: false };
vi.mock("@/contexts/AuthContext", () => ({ useAuth: () => authState }));

function jsonRes(body: unknown, status = 200) {
  return { status, ok: status < 300, text: async () => JSON.stringify(body) };
}

afterEach(() => { vi.unstubAllGlobals(); replace.mockClear(); signIn.mockClear(); });

describe("SetupPage", () => {
  beforeEach(() => { authState = { loading: false, needsSetup: true, signIn, sessionExpired: false }; });
  it("shows validation error and does not call API on mismatch", () => {
    const f = vi.fn(); vi.stubGlobal("fetch", f);
    render(<SetupPage />);
    fireEvent.change(screen.getByTestId("setup-form-username-input"), { target: { value: "admin" } });
    fireEvent.change(screen.getByTestId("setup-form-password-input"), { target: { value: "password1" } });
    fireEvent.change(screen.getByTestId("setup-form-confirm-input"), { target: { value: "nope" } });
    fireEvent.click(screen.getByTestId("setup-form-submit-button"));
    expect(screen.getByTestId("setup-form-error")).toBeInTheDocument();
    expect(f).not.toHaveBeenCalled();
  });
  it("submits and navigates to /settings", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(jsonRes({ access_token: "jwt" })));
    render(<SetupPage />);
    fireEvent.change(screen.getByTestId("setup-form-username-input"), { target: { value: "admin" } });
    fireEvent.change(screen.getByTestId("setup-form-password-input"), { target: { value: "password1" } });
    fireEvent.change(screen.getByTestId("setup-form-confirm-input"), { target: { value: "password1" } });
    fireEvent.click(screen.getByTestId("setup-form-submit-button"));
    await waitFor(() => expect(signIn).toHaveBeenCalledWith("jwt"));
    expect(replace).toHaveBeenCalledWith("/settings");
  });
  it("redirects to /login when setup already completed", () => {
    authState = { ...authState, needsSetup: false };
    render(<SetupPage />);
    expect(replace).toHaveBeenCalledWith("/login");
  });
});

describe("LoginPage", () => {
  it("requires fields", () => {
    const f = vi.fn(); vi.stubGlobal("fetch", f);
    render(<LoginPage />);
    fireEvent.click(screen.getByTestId("login-form-submit-button"));
    expect(screen.getByTestId("login-form-error")).toBeInTheDocument();
    expect(f).not.toHaveBeenCalled();
  });
  it("shows server error on failure", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(jsonRes({ detail: { code: "INVALID_CREDENTIALS", message: "아이디 또는 비밀번호 오류" } }, 401)));
    render(<LoginPage />);
    fireEvent.change(screen.getByTestId("login-form-username-input"), { target: { value: "a" } });
    fireEvent.change(screen.getByTestId("login-form-password-input"), { target: { value: "b" } });
    fireEvent.click(screen.getByTestId("login-form-submit-button"));
    await waitFor(() => expect(screen.getByTestId("login-form-error")).toHaveTextContent("아이디 또는 비밀번호 오류"));
  });
  it("logs in and goes home", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(jsonRes({ access_token: "jwt2" })));
    render(<LoginPage />);
    fireEvent.change(screen.getByTestId("login-form-username-input"), { target: { value: "a" } });
    fireEvent.change(screen.getByTestId("login-form-password-input"), { target: { value: "b" } });
    fireEvent.click(screen.getByTestId("login-form-submit-button"));
    await waitFor(() => expect(signIn).toHaveBeenCalledWith("jwt2"));
    expect(replace).toHaveBeenCalledWith("/");
  });
});

describe("PortfolioConfigSection weights", () => {
  it("enables save only when sum is exactly 100.00%", async () => {
    const detail = { id: 1, name: "P", asset_classes: [
      { name: "A", target_weight_pct: "60.00" }, { name: "B", target_weight_pct: "30.00" }] };
    vi.stubGlobal("fetch", vi.fn().mockImplementation(async (url: string) =>
      url.endsWith("/api/portfolios") ? jsonRes([detail]) : jsonRes(detail)));
    render(<PrivacyProvider><PortfolioConfigSection /></PrivacyProvider>);
    fireEvent.click(await screen.findByTestId("portfolio-select-button-1"));
    const save = await screen.findByTestId("portfolio-weights-save-button");
    await waitFor(() => expect(screen.getByTestId("portfolio-weights-sum")).toHaveTextContent("90.00%"));
    expect(save).toBeDisabled();
    fireEvent.change(screen.getByTestId("asset-class-weight-input-1"), { target: { value: "40.00" } });
    expect(screen.getByTestId("portfolio-weights-sum")).toHaveTextContent("100.00%");
    expect(save).toBeEnabled();
  });
});
