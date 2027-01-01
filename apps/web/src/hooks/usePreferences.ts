import { useCallback, useEffect, useMemo } from "react";
import { useLocalStorage } from "@/hooks/useLocalStorage";
import type { ModuleInfo } from "@/types/api";

export type ThemePreference = "light" | "dark" | "system";

export interface GeneralPreferences {
  theme: ThemePreference;
  retentionDays: string;
  stripMetadata: boolean;
  confirmDestructive: boolean;
  showDemoLabels: boolean;
}

export const DEFAULT_GENERAL_PREFERENCES: GeneralPreferences = {
  theme: "light",
  retentionDays: "30",
  stripMetadata: true,
  confirmDestructive: true,
  showDemoLabels: true,
};

export const GENERAL_PREFERENCES_KEY = "osint.general.settings";
export const MODULE_OVERRIDES_KEY = "osint.modules.enabled";

type PreferencesUpdater =
  | GeneralPreferences
  | ((current: GeneralPreferences) => GeneralPreferences);

export function useGeneralPreferences() {
  const [stored, setStored] = useLocalStorage<GeneralPreferences>(
    GENERAL_PREFERENCES_KEY,
    DEFAULT_GENERAL_PREFERENCES,
  );

  const preferences = useMemo(
    () => ({ ...DEFAULT_GENERAL_PREFERENCES, ...(stored ?? {}) }),
    [stored],
  );

  const setPreferences = useCallback(
    (updater: PreferencesUpdater) => {
      setStored((current) => {
        const base = { ...DEFAULT_GENERAL_PREFERENCES, ...(current ?? {}) };
        const next = typeof updater === "function" ? updater(base) : updater;
        return { ...DEFAULT_GENERAL_PREFERENCES, ...next };
      });
    },
    [setStored],
  );

  return [preferences, setPreferences] as const;
}

export function useModuleOverrides() {
  return useLocalStorage<Record<string, boolean>>(MODULE_OVERRIDES_KEY, {});
}

export function isModuleEnabled(
  module: Pick<ModuleInfo, "name" | "enabled">,
  overrides: Record<string, boolean>,
) {
  if (!module.enabled) return false;
  return overrides[module.name] !== false;
}

export function useApplyTheme(theme: ThemePreference) {
  useEffect(() => {
    const root = document.documentElement;
    const media = window.matchMedia("(prefers-color-scheme: dark)");
    const apply = () => {
      const prefersDark = theme === "dark" || (theme === "system" && media.matches);
      root.classList.toggle("dark", prefersDark);
    };
    apply();
    if (theme !== "system") return;
    media.addEventListener("change", apply);
    return () => media.removeEventListener("change", apply);
  }, [theme]);
}
