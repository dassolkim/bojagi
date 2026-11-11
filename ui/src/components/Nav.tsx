"use client";

import { usePathname } from "next/navigation";

const NAV = [
  ["index.html", "카탈로그", ["/", "/dataset", "/provenance"]],
  ["chat.html", "에이전트 채팅", ["/chat"]],
  ["intake.html", "URL로 추가", ["/intake"]],
  ["sql.html", "SQL 놀이터", ["/sql"]],
  ["report.html", "운영 리포트", ["/report"]],
] as const;

export function Nav() {
  const path = usePathname();
  return (
    <nav className="top">
      <span className="brand">airt</span>
      {NAV.map(([href, label, active]) => (
        <a key={href} href={href} className={(active as readonly string[]).includes(path) ? "active" : ""}>
          {label}
        </a>
      ))}
    </nav>
  );
}
