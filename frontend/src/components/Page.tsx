import { Link } from "react-router-dom";
import { ChevronRight, ArrowLeft } from "lucide-react";
import type { ReactNode } from "react";
export function Page({
  title,
  children,
  back = "/",
  label = "Explore",
}: {
  title: string;
  children: ReactNode;
  back?: string;
  label?: string;
}) {
  return (
    <main className="page">
      <Link className="back" to={back}>
        <ArrowLeft size={16} />
        {label}
      </Link>
      <h1>{title}</h1>
      {children}
    </main>
  );
}
export function Row({ to, children }: { to: string; children: ReactNode }) {
  return (
    <Link className="row" to={to}>
      {children}
      <ChevronRight size={18} />
    </Link>
  );
}
export function Unavailable({ children }: { children: ReactNode }) {
  return (
    <p className="notice" role="status">
      {children}
    </p>
  );
}
