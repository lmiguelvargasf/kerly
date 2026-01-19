import { act, renderHook } from "@testing-library/react";

const buildPosition = (
  latitude: number,
  longitude: number,
): GeolocationPosition =>
  ({
    coords: {
      latitude,
      longitude,
      accuracy: 0,
      altitude: null,
      altitudeAccuracy: null,
      heading: null,
      speed: null,
    },
    timestamp: Date.now(),
  }) as GeolocationPosition;

const buildError = (code: number): GeolocationPositionError =>
  ({
    code,
    PERMISSION_DENIED: 1,
    POSITION_UNAVAILABLE: 2,
    TIMEOUT: 3,
    message: "error",
  }) as GeolocationPositionError;

const setupUseLocation = async (watchId = 1) => {
  let successHandler: ((position: GeolocationPosition) => void) | null = null;
  let errorHandler: ((error: GeolocationPositionError) => void) | null = null;

  const watchPosition = vi.fn(
    (
      onSuccess: (position: GeolocationPosition) => void,
      onError: (error: GeolocationPositionError) => void,
    ) => {
      successHandler = onSuccess;
      errorHandler = onError;
      return watchId;
    },
  );
  const clearWatch = vi.fn();

  Object.defineProperty(window.navigator, "geolocation", {
    value: {
      watchPosition,
      clearWatch,
    },
    configurable: true,
  });

  vi.resetModules();
  const { useLocation } = await import("@/hooks/useLocation");
  const hook = renderHook(() => useLocation());

  return {
    hook,
    watchPosition,
    clearWatch,
    triggerSuccess: (position: GeolocationPosition) => {
      if (!successHandler) {
        throw new Error("Success handler not registered");
      }
      successHandler(position);
    },
    triggerError: (error: GeolocationPositionError) => {
      if (!errorHandler) {
        throw new Error("Error handler not registered");
      }
      errorHandler(error);
    },
  };
};

describe("useLocation", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("updates state on successful geolocation", async () => {
    const { hook, triggerSuccess } = await setupUseLocation();

    act(() => {
      triggerSuccess(buildPosition(37.7749, -122.4194));
    });

    expect(hook.result.current).toEqual({
      latitude: 37.7749,
      longitude: -122.4194,
      error: null,
      loading: false,
    });
  });

  it("handles permission denied errors", async () => {
    const { hook, triggerError } = await setupUseLocation();

    act(() => {
      triggerError(buildError(1));
    });

    expect(hook.result.current).toEqual({
      latitude: null,
      longitude: null,
      error:
        "Location access was denied. Please enable it in your browser settings to proceed.",
      loading: false,
    });
  });

  it("handles timeout errors", async () => {
    const { hook, triggerError } = await setupUseLocation();

    act(() => {
      triggerError(buildError(3));
    });

    expect(hook.result.current).toEqual({
      latitude: null,
      longitude: null,
      error: "The request to get user location timed out.",
      loading: false,
    });
  });

  it("cleans up geolocation watch on unmount", async () => {
    const { hook, clearWatch } = await setupUseLocation(42);

    hook.unmount();

    expect(clearWatch).toHaveBeenCalledWith(42);
  });
});
