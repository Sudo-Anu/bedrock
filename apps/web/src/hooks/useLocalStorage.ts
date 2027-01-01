import { useEffect, useState } from "react";

const SYNC_EVENT = "osint:local-storage";

interface SyncDetail {
  key: string;
  value: string;
}

export function useLocalStorage<T>(key: string, initial: T) {
  const [value, setValue] = useState<T>(() => {
    try {
      const raw = window.localStorage.getItem(key);
      return raw ? (JSON.parse(raw) as T) : initial;
    } catch {
      return initial;
    }
  });

  useEffect(() => {
    try {
      const serialized = JSON.stringify(value);
      if (serialized === undefined) return;
      if (window.localStorage.getItem(key) !== serialized) {
        window.localStorage.setItem(key, serialized);
        window.dispatchEvent(
          new CustomEvent<SyncDetail>(SYNC_EVENT, { detail: { key, value: serialized } }),
        );
      }
    } catch {
      // ignore storage failures
    }
  }, [key, value]);

  useEffect(() => {
    function applySerialized(serialized: string | null) {
      if (serialized == null) return;
      try {
        const parsed = JSON.parse(serialized) as T;
        setValue((current) => (JSON.stringify(current) === serialized ? current : parsed));
      } catch {
        // ignore malformed storage values
      }
    }

    const onStorage = (event: StorageEvent) => {
      if (event.key === key) applySerialized(event.newValue);
    };
    const onSync = (event: Event) => {
      const detail = (event as CustomEvent<SyncDetail>).detail;
      if (detail?.key === key) applySerialized(detail.value);
    };

    window.addEventListener("storage", onStorage);
    window.addEventListener(SYNC_EVENT, onSync);
    return () => {
      window.removeEventListener("storage", onStorage);
      window.removeEventListener(SYNC_EVENT, onSync);
    };
  }, [key]);

  return [value, setValue] as const;
}
