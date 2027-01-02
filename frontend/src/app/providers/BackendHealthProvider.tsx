import { createContext, useContext, type ReactNode } from "react";
import { useBackendHealth, type BackendHealthState } from "../../hooks/useBackendHealth";

const BackendHealthContext = createContext<BackendHealthState | null>(null);

export function BackendHealthProvider({ children }: { children: ReactNode }) {
  const state = useBackendHealth();
  return (
    <BackendHealthContext.Provider value={state}>
      {children}
    </BackendHealthContext.Provider>
  );
}

// eslint-disable-next-line react-refresh/only-export-components
export function useBackendHealthContext(): BackendHealthState {
  const ctx = useContext(BackendHealthContext);
  if (!ctx) {
    throw new Error("useBackendHealthContext must be used inside BackendHealthProvider.");
  }
  return ctx;
}
