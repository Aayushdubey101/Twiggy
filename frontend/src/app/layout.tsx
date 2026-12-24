import type { Metadata } from "next";
import "./globals.css";
import { FloatingGenie } from "@/components/genie/floating-genie";
import { GenieChatProvider } from "@/components/genie/genie-chat-provider";
import { AppFooter } from "@/components/layout/app-footer";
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
        <GenieChatProvider>
          <AppHeader />
          <main className="mx-auto max-w-[1400px] px-3 py-5 pb-12 sm:px-6 lg:px-8">{children}</main>
          <AppFooter />
          <FloatingGenie />
        </GenieChatProvider>
      </body>
    </html>
  );
}
