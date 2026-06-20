import type { Metadata, Viewport } from "next";
import { Inter, JetBrains_Mono } from "next/font/google";
import "./globals.css";
import { ThemeProvider, THEME_INIT_SCRIPT } from "@/lib/theme";

const inter = Inter({
  subsets: ["latin"],
  variable: "--font-inter",
  display: "swap",
});

const jetbrains = JetBrains_Mono({
  subsets: ["latin"],
  variable: "--font-jetbrains",
  display: "swap",
});

export const metadata: Metadata = {
  title: {
    default: "Research Assistant · Agent Run Replay",
    template: "%s · Research Assistant",
  },
  description:
    "A from-scratch ReAct agent (no LangChain) with 5-layer error recovery and persistent memory — replay its reasoning, tool calls and recoveries step by step.",
  authors: [{ name: "Paul-Émile Chenal" }],
  creator: "Paul-Émile Chenal",
  applicationName: "Research Assistant Agent",
  openGraph: {
    title: "Research Assistant · Agent Run Replay",
    description:
      "Replay a hand-coded ReAct agent: thought → tool call → observation → recovery → report.",
    type: "website",
  },
};

export const viewport: Viewport = {
  // Reflects whichever theme is active so the browser chrome matches.
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#fbfbfa" },
    { media: "(prefers-color-scheme: dark)", color: "#08090a" },
  ],
  width: "device-width",
  initialScale: 1,
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html
      lang="en"
      data-theme="light"
      suppressHydrationWarning
      className={`${inter.variable} ${jetbrains.variable}`}
    >
      <head>
        <meta name="author" content="Paul-Émile Chenal" />
        {/* Commit the persisted/system theme before first paint — no FOUC. */}
        <script dangerouslySetInnerHTML={{ __html: THEME_INIT_SCRIPT }} />
      </head>
      <body className="min-h-screen antialiased">
        <ThemeProvider>{children}</ThemeProvider>
      </body>
    </html>
  );
}
