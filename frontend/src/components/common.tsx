import { AlertCircle, ArrowRight, CircleOff, LoaderCircle } from "lucide-react";
import type { ReactNode } from "react";
import { Card } from "@/components/ui/card";
import { limitations } from "@/lib/format";

export function PageHeading({ title, children }: { title: string; children?: ReactNode }) {
  return <header className="page-heading"><h1>{title}</h1>{children && <p>{children}</p>}</header>;
}

export function Panel({ title, description, children, className }: {
  title: string; description?: string; children: ReactNode; className?: string;
}) {
  return <Card className={`panel ${className ?? ""}`}>
    <div className="panel-heading"><h2>{title}</h2>{description && <p>{description}</p>}</div>
    {children}
  </Card>;
}

export function Loading({ label = "Loading financial data…" }: { label?: string }) {
  return <p role="status" className="loading-message"><LoaderCircle size={17} aria-hidden="true" /> {label}</p>;
}

export function RequestError({ retry, label = "Financial data could not be loaded." }: { retry: () => void; label?: string }) {
  return <div className="request-error">
    <p role="alert"><AlertCircle size={18} aria-hidden="true" /> {label}</p>
    <button type="button" className="button secondary" onClick={retry}>Retry</button>
  </div>;
}

export function Unavailable({ title, children, link }: { title: string; children: ReactNode; link?: string }) {
  return <Card className="empty-state">
    <span className="section-icon"><CircleOff size={22} aria-hidden="true" /></span>
    <h2>{title}</h2>
    <div>{children}</div>
    {link && <a className="text-link" href={link}>View business data <ArrowRight size={15} aria-hidden="true" /></a>}
  </Card>;
}

export function Limitations({ codes }: { codes: string[] }) {
  const labels = codes.map((code) => limitations[code]).filter(Boolean);
  return labels.length ? <ul className="limitations">{labels.map((label) => <li key={label}>{label}</li>)}</ul>
    : <p>Data is unavailable for this selection.</p>;
}
