import type { Metadata } from "next";
import "./globals.css";
import { FloatingGenie } from "@/components/genie/floating-genie";
import { AppHeader } from "@/components/layout/app-header";

export const metadata: Metadata = {
  title: "Twiggy — Order Food Online & AI Copilot",
  description: "Swiggy-style Indian food ordering platform with Twiggy Genie AI copilot.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body className="min-h-screen antialiased">
        <AppHeader />
        <main className="mx-auto max-w-[1400px] px-3 py-5 pb-24 sm:px-6 lg:px-8">{children}</main>
        <FloatingGenie />
      </body>
    </html>
  );
}
