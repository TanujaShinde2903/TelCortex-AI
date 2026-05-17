"use client";

import { Toaster } from "sonner";
import { useTheme } from "@/contexts/ThemeContext";

export function ThemedToaster() {
  const { theme } = useTheme();

  return (
    <Toaster
      theme={theme}
      position="top-right"
      richColors
      closeButton
      toastOptions={{
        style: theme === "dark"
          ? {
              background: "hsl(222, 47%, 8%)",
              border: "1px solid hsl(217, 33%, 17%)",
              color: "hsl(210, 40%, 96%)",
            }
          : {
              background: "#ffffff",
              border: "1px solid hsl(220, 13%, 91%)",
              color: "hsl(222, 47%, 11%)",
            },
      }}
    />
  );
}
