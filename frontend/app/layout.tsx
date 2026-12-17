import type { Metadata } from "next";
import Link from "next/link";
import "./globals.css";

export const metadata: Metadata = {
  title: "Куда пойдём-поедем — планировщик семейных выходных",
  description:
    "LLM-агент, который подскажет, чем заняться с детьми в выходные: идеи, погода, бюджет.",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="ru">
      <body>
        <nav className="topnav">
          <Link href="/" className="brand">
            <img src="/brand-mark.svg" alt="" width={28} height={28} className="brand-mark" />
            <span>Куда пойдём-поедем</span>
          </Link>
          <div className="navlinks">
            <Link href="/">Чат</Link>
            <Link href="/trace">Лог тулов</Link>
            <Link href="/metrics">Метрики</Link>
          </div>
        </nav>
        <main className="container">{children}</main>
      </body>
    </html>
  );
}
