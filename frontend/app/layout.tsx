import type { Metadata, Viewport } from "next";
import localFont from "next/font/local";
import Link from "next/link";
import "./globals.css";
import NavLinks from "./nav-links";

const nunito = localFont({
  src: [
    { path: "./fonts/Nunito-600.ttf", weight: "600", style: "normal" },
    { path: "./fonts/Nunito-700.ttf", weight: "700", style: "normal" },
    { path: "./fonts/Nunito-800.ttf", weight: "800", style: "normal" },
    { path: "./fonts/Nunito-900.ttf", weight: "900", style: "normal" },
  ],
  variable: "--font-nunito",
  display: "swap",
});

export const metadata: Metadata = {
  title: "Куда пойдём-поедем — планировщик семейных выходных",
  description:
    "LLM-агент, который подскажет, чем заняться с детьми в выходные: идеи, погода, бюджет.",
};

export const viewport: Viewport = {
  themeColor: "#0B2545",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="ru" className={nunito.variable}>
      <body>
        <nav className="topnav">
          <Link href="/" className="brand">
            <img src="/brand-mark.svg" alt="" width={28} height={28} className="brand-mark" />
            <span>Куда пойдём-поедем</span>
          </Link>
          <NavLinks />
        </nav>
        <main className="container">{children}</main>
      </body>
    </html>
  );
}
