"use client";

import { Moon, Sun } from "lucide-react";
import { useEffect, useState } from "react";
import { useTheme } from "@/lib/theme";

/**
 * Theme toggle — swaps between the default light theme and dark.
 * Renders a stable placeholder until mounted to avoid a hydration mismatch
 * (the actual theme is committed pre-paint by THEME_INIT_SCRIPT).
 */
export function ThemeToggle() {
  const { theme, toggle } = useTheme();
  const [mounted, setMounted] = useState(false);
  useEffect(() => setMounted(true), []);

  const isDark = theme === "dark";
  const next = isDark ? "light" : "dark";

  return (
    <button
      type="button"
      onClick={toggle}
      aria-label={mounted ? `Switch to ${next} theme` : "Toggle theme"}
      title={mounted ? `Switch to ${next} theme` : "Toggle theme"}
      className="focus-ring flex h-8 w-8 items-center justify-center rounded-[var(--radius-ctrl)] text-[var(--text-dim)] transition-colors duration-200 hover:bg-[var(--surface-2)] hover:text-[var(--text)]"
    >
      {/* Cross-fade the two glyphs so the swap feels intentional */}
      <span className="relative flex h-4 w-4 items-center justify-center">
        <Sun
          size={16}
          className={`absolute transition-all duration-200 ${
            mounted && isDark
              ? "scale-100 rotate-0 opacity-100"
              : "scale-75 -rotate-90 opacity-0"
          }`}
        />
        <Moon
          size={16}
          className={`absolute transition-all duration-200 ${
            mounted && !isDark
              ? "scale-100 rotate-0 opacity-100"
              : "scale-75 rotate-90 opacity-0"
          }`}
        />
      </span>
    </button>
  );
}
