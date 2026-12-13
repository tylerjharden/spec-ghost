import type { Metadata } from "next";
import type { ReactNode } from "react";
import { IBM_Plex_Serif, Inter, JetBrains_Mono, Space_Grotesk } from "next/font/google";

import { TooltipProvider } from "@/components/ui/tooltip";

import "./globals.css";
import { cn } from "@/lib/utils";

const display = Space_Grotesk({
  subsets: ["latin"],
  weight: ["600", "700"],
  variable: "--font-display-next",
});

const ui = Inter({
  subsets: ["latin"],
  weight: ["400", "500", "600"],
  variable: "--font-ui-next",
});

const mono = JetBrains_Mono({
  subsets: ["latin"],
  weight: ["400", "500", "600", "700"],
  variable: "--font-mono-next",
});

const serif = IBM_Plex_Serif({
  subsets: ["latin"],
  weight: ["400", "700"],
  variable: "--font-serif-next",
});

export const metadata: Metadata = {
  title: "SpecGhost · X-ray Tether",
  description: "Full-corpus specification contradiction and implementation-drift benchmark.",
};

const themeScript = `try{var q=new URLSearchParams(location.search);if(q.get("theme")==="paper")document.documentElement.setAttribute("data-theme","paper");if(q.get("hero")==="1")document.documentElement.setAttribute("data-hero","1");}catch(e){}`;

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en" className={cn(display.variable, ui.variable, mono.variable, serif.variable)}>
      <body>
        <script dangerouslySetInnerHTML={{ __html: themeScript }} />
        <TooltipProvider>{children}</TooltipProvider>
      </body>
    </html>
  );
}
