"use client";

import { useEffect, useRef } from "react";
import { useNotifications } from "@/hooks/useNotifications";
import type { AlertEvent } from "@/contexts/SocketContext";

export default function AlertSoundHandler() {
  const { playAlertSound, sendBrowserNotification } = useNotifications();
  const mountedRef = useRef(false);

  useEffect(() => {
    // Skip initial mount to avoid playing sounds for pre-existing alerts
    const timer = setTimeout(() => { mountedRef.current = true; }, 2000);

    const handler = (e: Event) => {
      if (!mountedRef.current) return;
      const data = (e as CustomEvent<AlertEvent>).detail;
      const severity = data.alert?.severity;
      if (severity === "critical") {
        playAlertSound("critical");
        sendBrowserNotification(
          `CRITICAL: ${data.alert?.title || "Alert"}`,
          `${(data.alert?.agent_type || "").replace(/_/g, " ")} detected issue`
        );
      } else if (severity === "high") {
        playAlertSound("high");
      }
    };

    window.addEventListener("TelCortex:alert", handler);
    return () => {
      clearTimeout(timer);
      window.removeEventListener("TelCortex:alert", handler);
    };
  }, [playAlertSound, sendBrowserNotification]);

  return null;
}
