"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

const LINKS = [
  { href: "/", label: "Чат" },
  { href: "/trace", label: "Лог тулов" },
  { href: "/metrics", label: "Метрики" },
];

/** Навигация с активной вкладкой (стиль «Пикник-стикер»). */
export default function NavLinks() {
  const pathname = usePathname();
  return (
    <div className="navlinks">
      {LINKS.map((link) => (
        <Link
          key={link.href}
          href={link.href}
          className={pathname === link.href ? "active" : undefined}
          aria-current={pathname === link.href ? "page" : undefined}
        >
          {link.label}
        </Link>
      ))}
    </div>
  );
}
