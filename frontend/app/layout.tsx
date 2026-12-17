import "./globals.css";
import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "SSR Readiness | Self-study report workspace",
  description:
    "Prepare your Self Study Report with clearer section coverage, evidence checks, and practical next steps.",
};

export default function RootLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
