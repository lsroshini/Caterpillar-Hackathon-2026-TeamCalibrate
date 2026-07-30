import type { Metadata } from "next";
import { Inter, JetBrains_Mono } from "next/font/google";
import { Toaster } from "@/components/ui/sonner";
import { Sidebar } from "@/components/layout/sidebar";
import { Header } from "@/components/layout/header";
import "./globals.css";

const inter = Inter({
  subsets: ["latin"],
  weight: ["400", "600", "700", "800"],
  variable: "--font-inter",
});

const jetbrains = JetBrains_Mono({
  subsets: ["latin"],
  weight: ["500", "700"],
  variable: "--font-jetbrains",
});

import { Providers } from "@/components/providers";

export const metadata: Metadata = {
  title: "HEAVY-DUTY FLEET",
  description:
    "Smart Rental Tracking System — fleet telemetry, anomaly detection, and carbon tracking.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" className="dark">
      <head>
        <link
          href="https://fonts.googleapis.com/css2?family=Material+Symbols+Outlined:opsz,wght,FILL,GRAD@20..48,100..700,0..1,-50..200&display=block"
          rel="stylesheet"
        />
      </head>
      <body
        className={`${inter.variable} ${jetbrains.variable} font-sans antialiased flex min-h-screen bg-background text-foreground`}
      >
        <Providers>
          <Sidebar />
          <div className="flex-1 md:ml-64 flex flex-col min-h-screen">
            <Header />
            <main className="flex-1 overflow-y-auto">{children}</main>
          </div>
          <Toaster position="top-right" richColors />
        </Providers>
      </body>
    </html>
  );
}
