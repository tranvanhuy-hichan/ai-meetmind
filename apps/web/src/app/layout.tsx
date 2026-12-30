import type { Metadata, Viewport } from "next";
import { Be_Vietnam_Pro, Bricolage_Grotesque } from "next/font/google";
import "./globals.css";
import { GuestGate } from "@/features/guests/GuestGate";
import { CallProvider } from "@/features/livekit/call/CallProvider";
import { AuthProvider } from "@/lib/auth";

const bodyFont = Be_Vietnam_Pro({
  subsets: ["latin", "vietnamese"],
  weight: ["400", "500", "600", "700"],
  variable: "--font-body",
});
const displayFont = Bricolage_Grotesque({
  subsets: ["latin", "vietnamese"],
  weight: ["700"],
  variable: "--font-display",
});

export const metadata: Metadata = {
  title: "MeetMind",
  description: "Phụ đề trực tiếp, tài liệu cuộc họp và biên bản tự động cho Google Meet và Zoom",
};

export const viewport: Viewport = { width: "device-width", initialScale: 1 };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="vi" className={`${bodyFont.variable} ${displayFont.variable}`}>
      <body>
        <AuthProvider>
          <CallProvider><GuestGate>{children}</GuestGate></CallProvider>
        </AuthProvider>
      </body>
    </html>
  );
}
