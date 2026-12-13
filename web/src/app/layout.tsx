import type { Metadata } from "next";
import type { ReactNode } from "react";
import { IBM_Plex_Serif, Inter, JetBrains_Mono, Space_Grotesk } from "next/font/google";

import "./globals.css";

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
  title: "SpecGhost · RFC-to-Code Compliance Matrix",
  description: "Full-corpus specification contradiction and implementation-drift benchmark.",
};

const themeScript = `try{var t=new URLSearchParams(location.search).get("theme");if(t==="paper")document.documentElement.setAttribute("data-theme","paper");}catch(e){}`;

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en" className={`${display.variable} ${ui.variable} ${mono.variable} ${serif.variable}`}>
      <body>
        <script dangerouslySetInnerHTML={{ __html: themeScript }} />
        {children}
      </body>
    </html>
  );
}
