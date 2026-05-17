"use client";

import { useEffect, useRef, useState, useCallback } from "react";

const STORAGE_KEY = "TelCortex_alert_sound";

export function useNotifications() {
  const [soundEnabled, setSoundEnabled] = useState(true);
  const [permissionGranted, setPermissionGranted] = useState(false);
  const audioCtxRef = useRef<AudioContext | null>(null);
  const tabFocusedRef = useRef(true);

  useEffect(() => {
    const stored = localStorage.getItem(STORAGE_KEY);
    if (stored === "false") setSoundEnabled(false);

    if ("Notification" in window) {
      if (Notification.permission === "granted") {
        setPermissionGranted(true);
      } else if (Notification.permission !== "denied") {
        Notification.requestPermission().then((p) => {
          if (p === "granted") setPermissionGranted(true);
        });
      }
    }

    const handleVisibility = () => {
      tabFocusedRef.current = document.visibilityState === "visible";
    };
    document.addEventListener("visibilitychange", handleVisibility);
    return () => document.removeEventListener("visibilitychange", handleVisibility);
  }, []);

  const getAudioCtx = useCallback(() => {
    if (!audioCtxRef.current) {
      audioCtxRef.current = new (window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext)();
    }
    return audioCtxRef.current;
  }, []);

  const playBeep = useCallback((frequency: number, duration: number) => {
    try {
      const ctx = getAudioCtx();
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.frequency.value = frequency;
      osc.type = "sine";
      gain.gain.setValueAtTime(0.12, ctx.currentTime);
      gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + duration / 1000);
      osc.start(ctx.currentTime);
      osc.stop(ctx.currentTime + duration / 1000);
    } catch {
      // Audio not available
    }
  }, [getAudioCtx]);

  const playAlertSound = useCallback((severity: "critical" | "high") => {
    if (!soundEnabled) return;
    if (severity === "critical") {
      playBeep(880, 200);
      setTimeout(() => playBeep(880, 200), 300);
    } else {
      playBeep(660, 150);
    }
  }, [soundEnabled, playBeep]);

  const sendBrowserNotification = useCallback((title: string, body: string) => {
    if (!permissionGranted || tabFocusedRef.current) return;
    try {
      new Notification(title, {
        body,
        icon: "/favicon.ico",
        tag: "TelCortex-alert",
      });
    } catch {
      // Notification not available
    }
  }, [permissionGranted]);

  const toggleSound = useCallback(() => {
    setSoundEnabled((prev) => {
      const next = !prev;
      localStorage.setItem(STORAGE_KEY, String(next));
      return next;
    });
  }, []);

  return {
    soundEnabled,
    toggleSound,
    playAlertSound,
    sendBrowserNotification,
  };
}
