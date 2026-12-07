import { render, screen, fireEvent, act } from "@testing-library/react";
import { PrivacyProvider, PRIVACY_STORAGE_KEY, clearStoredDisplayMode, usePrivacy } from "@/contexts/PrivacyContext";
import MaskedValue from "@/components/common/MaskedValue";

function Toggle() {
  const { toggleGlobalMask } = usePrivacy();
  return <button data-testid="toggle" onClick={toggleGlobalMask}>t</button>;
}
const setup = () => render(<PrivacyProvider><Toggle /><MaskedValue value="1,000원" itemId="a" /><MaskedValue value="2,000원" itemId="b" /></PrivacyProvider>);

describe("MaskedValue", () => {
  it("starts blurred with user-select none", () => {
    setup();
    const el = screen.getByTestId("masked-value-a");
    expect(el).toHaveAttribute("data-masked", "true");
    expect(el.style.filter).toBe("blur(6px)");
    expect(el.style.userSelect).toBe("none");
    expect(el).toHaveTextContent("1,000원");
  });
  it("global toggle reveals and re-masks, clearing individual reveals", () => {
    setup();
    fireEvent.click(screen.getByTestId("toggle"));
    expect(screen.getByTestId("masked-value-a")).toHaveAttribute("data-masked", "false");
    fireEvent.click(screen.getByTestId("toggle"));
    expect(screen.getByTestId("masked-value-a")).toHaveAttribute("data-masked", "true");
  });
  it("click reveals only that item and re-click masks again", () => {
    setup();
    fireEvent.click(screen.getByTestId("masked-value-a"));
    expect(screen.getByTestId("masked-value-a")).toHaveAttribute("data-masked", "false");
    expect(screen.getByTestId("masked-value-b")).toHaveAttribute("data-masked", "true");
    fireEvent.click(screen.getByTestId("masked-value-a"));
    expect(screen.getByTestId("masked-value-a")).toHaveAttribute("data-masked", "true");
  });
  it("individual reveal is cleared after global unmask->mask cycle", () => {
    setup();
    fireEvent.click(screen.getByTestId("masked-value-a"));
    fireEvent.click(screen.getByTestId("toggle"));
    fireEvent.click(screen.getByTestId("toggle"));
    expect(screen.getByTestId("masked-value-a")).toHaveAttribute("data-masked", "true");
  });
  it("persists display mode in sessionStorage across reload and resets on logout clear", () => {
    const first = setup();
    fireEvent.click(screen.getByTestId("toggle"));
    expect(window.sessionStorage.getItem(PRIVACY_STORAGE_KEY)).toBe("visible");
    first.unmount();

    // 새 마운트(새로고침 시뮬레이션)에서 가림 해제 상태 유지
    setup();
    expect(screen.getByTestId("masked-value-a")).toHaveAttribute("data-masked", "false");

    // 로그아웃 시 초기화
    act(() => {
      clearStoredDisplayMode();
    });
    expect(window.sessionStorage.getItem(PRIVACY_STORAGE_KEY)).toBeNull();
    expect(screen.getByTestId("masked-value-a")).toHaveAttribute("data-masked", "true");
  });
});
