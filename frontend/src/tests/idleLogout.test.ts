import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { IDLE_LOGOUT_MS, IDLE_WARNING_MS, useIdleLogout } from "@/hooks/useIdleLogout";

describe("useIdleLogout", () => {
  beforeEach(() => {
    vi.useFakeTimers();
  });
  afterEach(() => {
    vi.useRealTimers();
  });

  it("shows a warning at 29 minutes and logs out at 30 minutes", () => {
    const onLogout = vi.fn();
    const { result } = renderHook(() => useIdleLogout(onLogout));

    expect(result.current.warning).toBe(false);

    act(() => vi.advanceTimersByTime(IDLE_WARNING_MS));
    expect(result.current.warning).toBe(true);
    expect(onLogout).not.toHaveBeenCalled();

    act(() => vi.advanceTimersByTime(IDLE_LOGOUT_MS - IDLE_WARNING_MS));
    expect(onLogout).toHaveBeenCalledTimes(1);
  });

  it("resets timers on user activity (before the warning fires)", () => {
    const onLogout = vi.fn();
    const { result } = renderHook(() => useIdleLogout(onLogout));

    act(() => vi.advanceTimersByTime(IDLE_WARNING_MS - 60_000));
    act(() => window.dispatchEvent(new Event("pointerdown")));
    act(() => vi.advanceTimersByTime(IDLE_WARNING_MS - 60_000));

    // activity rearmed the clock — warning must NOT have fired yet
    expect(result.current.warning).toBe(false);
    expect(onLogout).not.toHaveBeenCalled();
  });

  it("does not reset after the warning has fired (logout still happens)", () => {
    const onLogout = vi.fn();
    const { result } = renderHook(() => useIdleLogout(onLogout));

    act(() => vi.advanceTimersByTime(IDLE_WARNING_MS));
    expect(result.current.warning).toBe(true);

    act(() => window.dispatchEvent(new Event("keydown")));
    act(() => vi.advanceTimersByTime(IDLE_LOGOUT_MS - IDLE_WARNING_MS));
    expect(onLogout).toHaveBeenCalledTimes(1);
  });

  it("does nothing when disabled", () => {
    const onLogout = vi.fn();
    renderHook(() => useIdleLogout(onLogout, false));
    act(() => vi.advanceTimersByTime(IDLE_LOGOUT_MS + 1000));
    expect(onLogout).not.toHaveBeenCalled();
  });
});
