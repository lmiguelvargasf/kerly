"use client";

import { useSyncExternalStore } from "react";

export type LocationState = {
  latitude: number | null;
  longitude: number | null;
  error: string | null;
  loading: boolean;
};

const initialLocationState: LocationState = {
  latitude: null,
  longitude: null,
  error: null,
  loading: true,
};

let currentLocationState: LocationState = initialLocationState;
const subscribers = new Set<() => void>();
let watchId: number | null = null;

const notifySubscribers = () => {
  for (const subscriber of subscribers) {
    subscriber();
  }
};

const setLocationState = (next: LocationState) => {
  currentLocationState = next;
  notifySubscribers();
};

const handleSuccess = (position: GeolocationPosition) => {
  setLocationState({
    latitude: position.coords.latitude,
    longitude: position.coords.longitude,
    error: null,
    loading: false,
  });
};

const handleError = (error: GeolocationPositionError) => {
  let errorMessage = "An unknown error occurred while getting location.";
  switch (error.code) {
    case error.PERMISSION_DENIED:
      errorMessage =
        "Location access was denied. Please enable it in your browser settings to proceed.";
      break;
    case error.POSITION_UNAVAILABLE:
      errorMessage = "Location information is unavailable.";
      break;
    case error.TIMEOUT:
      errorMessage = "The request to get user location timed out.";
      break;
  }
  setLocationState({
    latitude: currentLocationState.latitude,
    longitude: currentLocationState.longitude,
    error: errorMessage,
    loading: false,
  });
};

const ensureWatch = () => {
  if (watchId !== null || typeof navigator === "undefined") {
    return;
  }

  if (!("geolocation" in navigator)) {
    setLocationState({
      latitude: null,
      longitude: null,
      error: "Geolocation is not supported by your browser.",
      loading: false,
    });
    return;
  }

  watchId = navigator.geolocation.watchPosition(handleSuccess, handleError, {
    enableHighAccuracy: true,
    maximumAge: 10000,
    timeout: 5000,
  });
};

const subscribe = (listener: () => void) => {
  subscribers.add(listener);
  ensureWatch();

  return () => {
    subscribers.delete(listener);
    if (subscribers.size === 0 && watchId !== null) {
      if (typeof navigator !== "undefined" && "geolocation" in navigator) {
        navigator.geolocation.clearWatch(watchId);
      }
      watchId = null;
    }
  };
};

const getSnapshot = () => currentLocationState;

export function useLocation() {
  return useSyncExternalStore(
    subscribe,
    getSnapshot,
    () => initialLocationState,
  );
}
