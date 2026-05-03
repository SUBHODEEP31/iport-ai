import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "iPort AI / PortPilot AI",
  description: "Migration intelligence for mobile app repos."
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}

