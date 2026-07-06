import type { Metadata } from "next";
import "./globals.css";
import { XyleNav } from "@/components/layout/XyleNav";
import { LockProvider } from "@/components/security/LockProvider";

export const metadata: Metadata = {
  title: "Xyle 1.0",
  description: "Local frontier-style AI assistant",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className="dark">
      <body className="min-h-screen bg-[var(--main)] text-zinc-100 antialiased">
        <LockProvider>
          <XyleNav />
          {children}
        </LockProvider>
      </body>
    </html>
  );
}
