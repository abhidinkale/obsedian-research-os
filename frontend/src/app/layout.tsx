import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "OBSEDIAN // AI-Native Investment Operating System",
  description: "Autonomous investment research, debate, and paper trading operating system.",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en" className="dark">
      <body className="min-h-screen bg-obsidian-bg text-slate-100 antialiased selection:bg-blue-600 selection:text-white">
        {children}
      </body>
    </html>
  );
}
