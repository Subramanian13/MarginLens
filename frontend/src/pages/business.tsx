import { Check, Minus } from "lucide-react";
import type { Benchmark, Profile } from "@/lib/api";
import { periodLabel } from "@/lib/format";
import { Limitations, PageHeading, Panel } from "@/components/common";
import type { ReactNode } from "react";
import { Methodology } from "@/components/methodology";

export function BusinessProfile({ profile, benchmark, memory }: { profile: Profile; benchmark: Benchmark; memory: ReactNode }) {
  const { company, statement } = profile;
  const fields = [
    ["Company name", company.company_name], ["Business activity", company.industry],
    ["SIC code", company.sic_code], ["Employees", company.employee_count?.toLocaleString("en-GB") ?? "Unavailable"],
    ["Accounting period", periodLabel(statement)], ["Accounting basis", statement.accounting_basis === "accrual" ? "Accrual" : statement.accounting_basis],
    ["Currency", statement.currency], ["Financial data source", "Synthetic demo data"],
    ["Detailed P&L", statement.has_detailed_pnl ? "Available" : "Unavailable"],
  ];
  const availability = [
    ["EBITDA margin benchmark", benchmark.availability !== "unavailable"],
    ["Expense benchmarking and attribution", benchmark.capability === "full_attribution"],
    ["Manual what-if simulation", benchmark.manual_simulation_available],
    ["Benchmark-reference simulation", benchmark.capability === "full_attribution"],
  ] as const;

  return <>
    <PageHeading title="Business profile & data">Review the company and financial data used for this period.</PageHeading>
    <div className="business-grid">
      <Panel title="Company and statement">
        <dl className="fact-list">{fields.map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl>
      </Panel>
      <Panel title="Data availability">
        <ul className="capability-list">{availability.map(([label, enabled]) => <li key={label}>
          <span>{label}</span><strong className={enabled ? "teal-text" : "muted"}>{enabled ? <Check size={15} aria-hidden="true" /> : <Minus size={15} aria-hidden="true" />} {enabled ? "Available" : "Unavailable"}</strong>
        </li>)}</ul>
        {benchmark.limitations.length > 0 && <Limitations codes={benchmark.limitations} />}
        <Methodology benchmark={benchmark} />
      </Panel>
    </div>
    {memory}
  </>;
}
