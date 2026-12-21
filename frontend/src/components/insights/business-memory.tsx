import { useEffect, useRef, useState } from "react";
import { Check, FileClock, Pencil, Plus, X } from "lucide-react";
import type { AIAvailability, ContextFact, FactInput, FactValue, FieldRule, Proposal, Selection } from "@/lib/api";
import { memory } from "@/lib/api";
import { effectiveDates, factValue, fieldLabel, sentenceCode } from "@/lib/context-labels";
import { useResource } from "@/lib/use-resource";
import { date } from "@/lib/format";
import { useTask } from "@/lib/use-task";
import { Loading, Panel, RequestError } from "@/components/common";

function memoryError(code: string) {
  if (code === "proposal_expired" || code === "proposal_not_found") return "This proposal has expired or is no longer available. Reload the proposals.";
  if (code.includes("conflict") || code.includes("stale") || code.includes("scope") || code.includes("changed"))
    return "These business details changed while you were reviewing them. Reload the latest details and try again.";
  if (code === "fact_not_confirmable") return "This detail has changed or has already been confirmed. Reload the business details.";
  if (code === "network") return "Couldn’t connect. Check your connection and try again.";
  return "We couldn’t complete that update. Check the value and effective dates, then try again.";
}

type MemoryMutation = {
  busy?: boolean; error?: string;
  cancel: () => void;
  run: (operation: (signal: AbortSignal) => Promise<ContextFact[]>, affectsContext: boolean) => Promise<ContextFact[] | undefined>;
};

export function BusinessMemory({ selection, availability, draft, setDraft, mutation }: {
  selection: Selection; availability?: AIAvailability; draft: string; setDraft: (text: string) => void;
  mutation: MemoryMutation;
}) {
  const [mode, setMode] = useState<"period" | "current">("period");
  const [historyOpen, setHistoryOpen] = useState(false);
  const [notice, setNotice] = useState("");
  const [selectionMap, setSelectionMap] = useState<Record<string, boolean>>({});
  const [edits, setEdits] = useState<Record<string, FactInput>>({});
  const facts = useResource(mode, (signal) => memory.view(selection, mode === "period", signal));

  const pending = useResource("pending", (signal) => memory.pending(selection, signal));
  const fields = useResource("fields", (signal) => memory.fields(selection, signal));
  const history = useResource(historyOpen ? "history" : null, (signal) => memory.history(selection, signal));
  const extract = useTask<Awaited<ReturnType<typeof memory.extract>>>();
  const [editor, setEditor] = useState<{ id: string; operation: "correct" | "withdraw"; fact: FactInput }>();
  const [detail, setDetail] = useState<ContextFact>();
  const [confirmedDetails, setConfirmedDetails] = useState<Record<string, ContextFact>>({});
  const confirmedPredecessors = new Set(history.data?.filter((row) => row.revision_kind === "confirmation").map((row) => row.supersedes_id));
  const proposals = pending.data?.filter((item) => item.status === "pending" && (!item.statement_id || item.statement_id === selection.statementId)) ?? [];
  const selected = proposals.filter((item) => selectionMap[item.proposal_id]).map((item) => ({
    proposal_id: item.proposal_id, ...(edits[item.proposal_id] && { edit: edits[item.proposal_id] }),
  }));
  const selectedReady = selected.every(({ proposal_id }) => {
    const item = proposals.find((row) => row.proposal_id === proposal_id)!;
    const edit = edits[proposal_id];
    return (!item.proposed.clarification_required || edit) && (!item.proposed.requires_effective_dates || edit?.effective_from)
      && (!edit || validValue(edit));
  });

  function reload() {
    facts.retry(); pending.retry(); history.retry(); fields.retry();
  }

  async function save() {
    setNotice("");
    const result = await mutation.run(async (signal) => (await memory.confirm(selection, selected, signal)).map((item) => item.fact), true);
    if (!result) return;
    setSelectionMap({});
    setEdits({});
    setNotice(result.length === 1 ? "Business detail confirmed and saved." : "Selected business details confirmed and saved.");
    reload();
  }

  async function reject(proposal: Proposal) {
    setNotice("");
    const result = await mutation.run(async (signal) => { await memory.reject(selection, proposal.proposal_id, signal); return []; }, false);
    if (result) { pending.retry(); setNotice("Proposal rejected."); }
  }

  async function stage() {
    setNotice("");
    const data = await extract.run((signal) => memory.extract(selection, draft.trim(), signal));
    if (data?.proposals.length) {
      setSelectionMap({});
      setDraft("");
      pending.retry();
    }
  }

  function closeConfirmation() {
    mutation.cancel();
    setDetail(undefined);
  }

  async function confirmDetail(row: ContextFact) {
    setNotice("");
    const result = await mutation.run(async (signal) => [await memory.confirmDetail(selection, row, signal)], true);
    if (!result) return;
    setConfirmedDetails((previous) => ({ ...previous, [row.context_id]: result[0] }));
    setDetail(undefined);
    setNotice("Business detail confirmed and saved.");
    reload();
  }

  async function editFact(row: ContextFact) {
    if (!editor) return;
    setNotice("");
    const value = editor.fact.value;
    const submittedValue = typeof value === "string" ? value.replaceAll(" ", "_") : value;
    const result = await mutation.run(async (signal) => [editor.operation === "correct"
      ? await memory.correct(selection, row.context_id, { value: submittedValue, unit: editor.fact.unit }, signal)
      : await memory.withdraw(selection, row.context_id, signal)], true);
    if (!result) return;
    setNotice(editor.operation === "correct" ? "Correction saved. The earlier version is in the history."
      : "Business detail withdrawn. Its history is retained.");
    setEditor(undefined);
    reload();
  }

  return <Panel title="Business context" description="Review the details MarginLens can use to personalise an explanation.">
    <div className="memory-switch" aria-label="Business detail view">
      <button type="button" className="button secondary" aria-pressed={mode === "period"}
        onClick={() => { setMode("period"); setEditor(undefined); }}>Selected period</button>
      <button type="button" className="button secondary" aria-pressed={mode === "current"}
        onClick={() => { setMode("current"); setEditor(undefined); }}>Current facts</button>
    </div>
    {facts.loading && !facts.data && <Loading label="Loading business details…" />}
    {(facts.error || fields.error || pending.error) &&
      <RequestError retry={reload} label="Some business details could not be loaded." />}
    <p className="memory-view-note">{mode === "period"
      ? "These details applied during the selected accounting period. Current facts shows undated details."
      : "These details describe your business today. Undated details are kept out of past financial analysis."}</p>
    <div className="memory-facts">
      {[...(facts.data?.facts ?? []), ...(mode === "current" ? facts.data?.undated ?? [] : [])]
        .map((row) => confirmedDetails[row.context_id] ?? row).map((row) => <article key={row.context_id} className="memory-fact">
        <h3>{fieldLabel(row.field)}</h3>
        <strong>{factValue(row)}</strong>
        <p>{effectiveDates(row)} · {row.confirmation_status === "confirmed" ? "Confirmed by you" : "Synthetic demo context, unconfirmed"}</p>
        {row.effective_from === null && <small>Set an effective date in a dated update to use this detail in past financial analysis.</small>}
        <div className="memory-actions">
          {row.confirmation_status === "unconfirmed" && knownValue(row.value) &&
            <button className="text-link" type="button" aria-haspopup="dialog" disabled={mutation.busy}
              onClick={() => { mutation.cancel(); setDetail(row); }}>Confirm detail</button>}
          <button className="text-link" type="button" disabled={!fields.data?.[row.field] || mutation.busy}
            onClick={() => setEditor({ id: row.context_id, operation: "correct", fact: row })}><Pencil size={13} aria-hidden="true" /> Correct value</button>
          <button className="text-link" type="button" disabled={mutation.busy}
            onClick={() => setEditor({ id: row.context_id, operation: "withdraw", fact: row })}>Withdraw</button>
        </div>
        {editor?.id === row.context_id && <div className="memory-editor">
          {editor.operation === "correct" ? <>
            <p>Correct the reported value for the same effective dates. Use a new business detail for an operational change.</p>
            {fields.data?.[row.field] && <ValueInput label={fieldLabel(row.field)} rule={fields.data[row.field]} fact={editor.fact}
              update={(fact) => setEditor({ ...editor, fact })} />}
          </> : <p>Withdraw this fact from active use? It will remain in your history.</p>}
          <div className="memory-actions">
            <button type="button" className="button primary" disabled={mutation.busy || !validValue(editor.fact)}
              onClick={() => void editFact(row)}>{editor.operation === "correct" ? "Save correction" : "Confirm withdrawal"}</button>
            <button type="button" className="button secondary" onClick={() => setEditor(undefined)}>Cancel</button>
          </div>
        </div>}
      </article>)}
      {facts.data && !facts.data.facts.length && !(mode === "current" && facts.data.undated.length) && <p>No business details are available for this view.</p>}
    </div>
    {facts.data?.unavailable_fields.length ? <details className="disclosure"><summary>Unknown or missing details</summary>
      <p>{facts.data.unavailable_fields.map(fieldLabel).join(", ")}.</p></details> : null}
    <details className="disclosure" onToggle={(event) => setHistoryOpen(event.currentTarget.open)}>
      <summary><FileClock size={15} aria-hidden="true" /> Business detail history</summary>
      {history.loading && <Loading label="Loading business detail history…" />}
      {history.error && <RequestError retry={history.retry} label="Business history could not be loaded." />}
      {history.data && <ul className="memory-history">{history.data.map((row) =>
        <li key={row.context_id}><strong>{fieldLabel(row.field)}</strong> · {factValue(row)}
          <small>{effectiveDates(row)} · {row.revision_kind === "confirmation" && "Confirmed by you · "}
          {row.state === "active" ? ({
            change: "Operational change · ", correction: "Corrected value · ", recorded: "Recorded fact · ", confirmation: "",
          }[row.revision_kind]) : row.state === "corrected" ?
            (confirmedPredecessors.has(row.context_id) ? "Superseded by confirmation · " : "Replaced by correction · ") : "Withdrawn · "}
          {row.source === "customer_reported" ? "Customer-reported" : "Synthetic demo context"}</small>
        </li>)}</ul>}
    </details>

    <section className="memory-proposals" aria-labelledby="edit-context-heading">
      <h3 id="edit-context-heading">Update business details</h3>
      <p>Describe a business fact or an operational change. You’ll review any proposal before it is saved.</p>
      <form onSubmit={(event) => { event.preventDefault(); void stage(); }}>
        <label htmlFor="business-update">Business update</label>
        <textarea id="business-update" rows={3} maxLength={1000} placeholder="For example, we started leasing vehicles on 1 October 2025."
          value={draft} onChange={(event) => setDraft(event.target.value)} />
        <button type="submit" className="button secondary" disabled={availability?.status !== "available" || !draft.trim() || extract.busy}>
          <Plus size={16} aria-hidden="true" /> Find proposed updates
        </button>
      </form>
      {availability && availability.status !== "available" && <p className="muted">New proposals are unavailable while AI insights are off or unavailable. You can still review saved details.</p>}
      {extract.busy && <div className="ai-progress" role="status">Checking for business details…
        <button type="button" className="text-link" onClick={extract.cancel}>Cancel</button></div>}
      {extract.error && <p className="field-error" role="alert">Couldn’t check that update. Review the message and try again.</p>}
      {extract.data?.status === "no_update" && <p role="status">No business details were proposed.</p>}
      {extract.data?.status === "clarification_required" && !extract.data.proposals.length &&
        <p role="status">Please include a specific fact and its effective date if known.</p>}
      {notice && <div className="memory-notice" role="status"><Check size={16} aria-hidden="true" />{notice}</div>}
      {!detail && mutation.error && <div className="ai-note" role="alert"><p>{memoryError(mutation.error)}</p>
        <button type="button" className="button secondary" onClick={() => { setSelectionMap({}); setEdits({}); reload(); }}>Reload business details</button></div>}
      {proposals.length > 0 && <section aria-label="Pending business proposals">
        <h4>Pending proposals</h4>
        {proposals.map((item) => <ProposalRow key={item.proposal_id} item={item} rule={fields.data?.[item.field]}
          selected={Boolean(selectionMap[item.proposal_id])}
          select={(enabled) => setSelectionMap((states) => ({ ...states, [item.proposal_id]: enabled }))}
          edit={edits[item.proposal_id]} setEdit={(fact) => setEdits((states) => ({ ...states, [item.proposal_id]: fact }))}
          reject={() => void reject(item)} busy={Boolean(mutation.busy)} />)}
        <button type="button" className="button primary" disabled={!selected.length || !selectedReady || mutation.busy}
          onClick={() => void save()}>Confirm and save selected{selected.length ? ` (${selected.length})` : ""}</button>
      </section>}
    </section>
    {detail && <DetailConfirmationDialog fact={detail} busy={mutation.busy} error={mutation.error}
      approve={() => void confirmDetail(detail)} cancel={closeConfirmation} reload={() => { closeConfirmation(); reload(); }} />}
  </Panel>;
}

function knownValue(value: FactValue) {
  if (typeof value === "number") return Number.isFinite(value);
  if (typeof value === "string") return !!value.trim() && value.trim().toLowerCase() !== "unknown";
  return Array.isArray(value) && value.length > 0;
}

function DetailConfirmationDialog({ fact, busy, error, approve, cancel, reload }: {
  fact: ContextFact; busy?: boolean; error?: string;
  approve: () => void; cancel: () => void; reload: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const cancelButton = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    const panel = dialog.current!;
    const trigger = document.activeElement;
    if (typeof panel.showModal === "function") panel.showModal();
    else panel.setAttribute("open", "");
    cancelButton.current?.focus();
    return () => {
      if (typeof panel.close === "function") panel.close();
      else panel.removeAttribute("open");
      if (trigger instanceof HTMLElement && trigger.isConnected) trigger.focus();
    };
  }, []);

  return <dialog ref={dialog} className="memory-dialog" aria-labelledby="confirm-detail-heading" onCancel={(event) => {
    event.preventDefault();
    if (!busy) cancel();
  }}>
    <h3 id="confirm-detail-heading">Confirm business detail</h3>
    <dl>
      <dt>{fieldLabel(fact.field)}</dt>
      <dd>{factValue(fact)}</dd>
      <dt>Effective period</dt>
      <dd>{effectiveDates(fact)}</dd>
    </dl>
    {error && <p className="field-error" role="alert">{memoryError(error)}</p>}
    <div className="memory-actions">
      <button ref={cancelButton} type="button" className="button secondary" disabled={busy} onClick={cancel}>Cancel</button>
      {error && error !== "network"
        ? <button type="button" className="button primary" onClick={reload}>Reload business details</button>
        : <button type="button" className="button primary" disabled={busy} onClick={approve}>Confirm detail</button>}
    </div>
  </dialog>;
}

function validValue(fact: FactInput) {
  return fact.value !== "" && (!Array.isArray(fact.value) || fact.value.length > 0)
    && (!fact.effective_until || !!fact.effective_from && fact.effective_until >= fact.effective_from);
}

function ProposalRow({ item, rule, selected, select, edit, setEdit, reject, busy }: {
  item: Proposal; rule?: FieldRule; selected: boolean; select: (value: boolean) => void; edit?: FactInput;
  setEdit: (fact: FactInput) => void; reject: () => void; busy: boolean;
}) {
  const [editing, setEditing] = useState(false);
  const [rejecting, setRejecting] = useState(false);
  const fact = edit ?? item.proposed.fact;
  const sameDetail = item.proposed.intent === "correction" && item.existing?.confirmation_status === "unconfirmed"
    && factValue(item.existing) === factValue(fact)
    && item.existing.effective_from === fact.effective_from && item.existing.effective_until === fact.effective_until;
  return <article className="memory-proposal">
    <label><input type="checkbox" checked={selected} disabled={busy} onChange={(event) => select(event.target.checked)} />
      Select {fieldLabel(item.field)}</label>
    <strong>{factValue(fact)}</strong>
    <p>{effectiveDates(fact)} · Awaiting confirmation</p>
    <small>Review by {date(item.expires_at?.split("T")[0] ?? null)}</small>
    {item.existing && <p>Previous value: {factValue(item.existing)} · {effectiveDates(item.existing)}</p>}
    {item.proposed.intent !== "fact" && <p>{item.proposed.intent === "change" ? "Operational change" : sameDetail ? "Confirm existing detail" : "Correction to an earlier report"}</p>}
    {!fact.effective_from && <small>An undated detail is excluded from historical financial analysis.</small>}
    {item.proposed.clarification_required && <p className="field-error">Review and edit this proposal before saving.</p>}
    <div className="memory-actions">
      <button type="button" className="text-link" aria-expanded={editing} disabled={!rule || busy} onClick={() => setEditing(!editing)}>
        <Pencil size={14} aria-hidden="true" /> Edit proposal</button>
      <button type="button" className="text-link" disabled={busy} onClick={() => setRejecting(!rejecting)}><X size={14} aria-hidden="true" /> Reject</button>
    </div>
    {rejecting && <div className="memory-actions"><button type="button" className="button secondary" onClick={reject} disabled={busy}>Confirm rejection</button>
      <button type="button" className="text-link" onClick={() => setRejecting(false)}>Cancel</button></div>}
    {editing && rule && <div className="memory-editor">
      <ValueInput label={fieldLabel(item.field)} fact={fact} rule={rule} update={setEdit} />
      <label>Effective from<input type="date" value={fact.effective_from ?? ""} min="1900-01-01"
        onChange={(event) => setEdit({ ...fact, effective_from: event.target.value || null })} /></label>
      <label>Effective until<input type="date" value={fact.effective_until ?? ""} min={fact.effective_from ?? "1900-01-01"}
        onChange={(event) => setEdit({ ...fact, effective_until: event.target.value || null })} /></label>
    </div>}
  </article>;
}

function ValueInput({ label, rule, fact, update }: {
  label: string; rule: FieldRule; fact: FactInput; update: (fact: FactInput) => void;
}) {
  function change(value: FactValue) { update({ ...fact, value, unit: value === "unknown" ? null : rule.unit }); }
  if (rule.kind === "integer") return <>
    <label>{label}<input type="number" inputMode="numeric" min={0} max={rule.maximum ?? undefined} step={1}
      value={typeof fact.value === "number" ? fact.value : ""} onChange={(event) => change(Number.isFinite(event.target.valueAsNumber) ? event.target.valueAsNumber : "")} /></label>
    <label className="memory-check"><input type="checkbox" checked={fact.value === "unknown"}
      onChange={(event) => change(event.target.checked ? "unknown" : "")} /> Value unknown</label>
  </>;
  if (rule.kind === "choices") {
    return <label>{label}<select multiple value={Array.isArray(fact.value) ? fact.value : [String(fact.value)]} onChange={(event) => {
      const selected = [...event.target.selectedOptions].map((option) => option.value);
      change(selected.includes("unknown") ? "unknown" : selected);
    }}>{[...rule.choices, "unknown"].map((code) => <option key={code} value={code}>{sentenceCode(code)}</option>)}</select></label>;
  }
  const value = typeof fact.value === "string" ? fact.value.replaceAll(" ", "_") : "";
  return <label>{label}<select value={value} onChange={(event) => change(event.target.value)}>
    <option value="">Select a value</option>{[...rule.choices, "unknown"].map((code) => <option key={code} value={code}>{sentenceCode(code)}</option>)}
  </select></label>;
}
