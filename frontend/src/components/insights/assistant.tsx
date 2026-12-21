import { useEffect, useRef, useState } from "react";
import { ArrowUp, MessageSquareText, RotateCcw, X } from "lucide-react";
import { insights, type AIAvailability, type AIResponse, type ConversationTurn, type Selection } from "@/lib/api";
import { categoryNames } from "@/lib/format";
import { useTask } from "@/lib/use-task";
import { InsightAnswer, InsightError, InsightLoading, type ScenarioInput } from "./answer";

type Question = { question: string; categoryId?: string };
type Exchange = Question & { result: AIResponse };

export function useAssistant(selection: Selection) {
  const [open, setOpen] = useState(false);
  const [turns, setTurns] = useState<Exchange[]>([]);
  const [current, setCurrent] = useState<Question>();
  const [stale, setStale] = useState(false);
  const [category, setCategory] = useState<string>();
  const [refreshTarget, setRefreshTarget] = useState<Question>();
  const [followUp, setFollowUp] = useState<ConversationTurn>();
  const task = useTask<AIResponse>();

  async function send(question: string, categoryId?: string, continuation = followUp) {
    question = question.trim().slice(0, 1500);
    if (!question) return;
    setStale(false);
    setRefreshTarget(undefined);
    const running = { question, categoryId };
    setCurrent(running);
    const history = turns.slice(-3).flatMap((turn) => turn.result.answer ? [{
      question: turn.question, summary: turn.result.answer.summary,
    }] : []);
    if (continuation) history.push(continuation);
    const result = await task.run((signal) => insights.explain(selection, "investigation", {
      question, category_id: categoryId, history: history.slice(-3),
    }, signal));
    if (result) {
      setTurns((previous) => [...previous, { ...running, result }].slice(-12));
      setCurrent(undefined);
      setFollowUp(undefined);
    }
  }

  function ask(question: string, categoryId?: string, continuation?: ConversationTurn) {
    setOpen(true);
    setCategory(categoryId);
    setFollowUp(continuation);
    if (question.trim()) void send(question, categoryId, continuation);
  }
  function openGeneral() { setCategory(undefined); setOpen(true); }
  function stop() { task.cancel(); setCurrent(undefined); }
  function changeCategory(next?: string) {
    if (category && category !== next) {
      stop();
      setCategory(next);
    }
  }
  function invalidate() {
    const last = current ?? turns.at(-1);
    if (last) {
      setRefreshTarget({ question: last.question, categoryId: last.categoryId });
      setStale(true);
    }
    setTurns([]);
    setFollowUp(undefined);
    stop();
  }
  function refresh() {
    const last = refreshTarget;
    if (!last) return;
    setOpen(true);
    void send(last.question, last.categoryId);
  }
  function reset() { stop(); setTurns([]); setStale(false); setCategory(undefined); setFollowUp(undefined); setRefreshTarget(undefined); }
  return { open, setOpen, openGeneral, turns, current, stale, category, followUp, task, ask, send, stop, changeCategory, invalidate, refresh, reset };
}

export function Assistant({ controller, availability, name, suggested, scenario, reviewDetail }: {
  controller: ReturnType<typeof useAssistant>; availability?: AIAvailability; name: string; suggested: string[];
  scenario: (input: ScenarioInput) => void; reviewDetail: (message: string) => void;
}) {
  const { open, setOpen, turns, current, task, stale, category, followUp, ask, send, stop, reset, refresh } = controller;
  const dialog = useRef<HTMLDialogElement>(null);
  const entry = useRef<HTMLTextAreaElement>(null);
  const trigger = useRef<HTMLElement | null>(null);
  const thread = useRef<HTMLDivElement>(null);
  const newest = useRef<HTMLElement>(null);
  const [text, setText] = useState("");

  useEffect(() => {
    const panel = dialog.current;
    if (!panel || !open) return;
    trigger.current = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    const screen = window.matchMedia?.("(max-width: 760px)");
    function present() {
      if (!panel) return;
      if (panel.open && typeof panel.close === "function") panel.close();
      if (screen?.matches && typeof panel.showModal === "function") panel.showModal();
      else if (typeof panel.show === "function") panel.show();
      else panel.setAttribute("open", "");
      entry.current?.focus();
    }
    function closeOnEscape(event: KeyboardEvent) {
      if (event.key === "Escape" && !event.defaultPrevented) {
        event.preventDefault();
        setOpen(false);
      }
    }
    present();
    screen?.addEventListener("change", present);
    window.addEventListener("keydown", closeOnEscape);
    return () => {
      window.removeEventListener("keydown", closeOnEscape);
      screen?.removeEventListener("change", present);
      if (panel.open && typeof panel.close === "function") panel.close();
      else panel.removeAttribute("open");
      if (trigger.current?.isConnected) trigger.current.focus();
    };
  }, [open, setOpen]);
  useEffect(() => {
    if (!open || !thread.current) return;
    thread.current.scrollTop = current ? thread.current.scrollHeight : newest.current?.offsetTop ?? 0;
  }, [open, turns, current]);
  if (!open) return null;

  const available = availability?.status === "available";
  return <dialog className="assistant-drawer" ref={dialog} aria-labelledby="assistant-title" onCancel={(event) => {
    event.preventDefault(); setOpen(false);
  }} onKeyDown={(event) => { if (event.key === "Escape") { event.preventDefault(); setOpen(false); } }}>
    <div className="assistant-shell">
      <header className="assistant-heading">
        <div className="assistant-title"><span className="section-icon"><MessageSquareText size={18} aria-hidden="true" /></span>
          <div><h2 id="assistant-title">Ask MarginLens</h2><p>{name}{category ? ` · ${categoryNames[category]}` : ""}</p></div>
        </div>
        <div className="assistant-controls">
          <button className="icon-button" type="button" title="Reset conversation" aria-label="Reset conversation"
            onClick={() => { reset(); setText(""); entry.current?.focus(); }}><RotateCcw size={17} aria-hidden="true" /></button>
          <button className="icon-button" type="button" aria-label="Close assistant" onClick={() => setOpen(false)}><X size={19} aria-hidden="true" /></button>
        </div>
      </header>
      <div className="assistant-thread" ref={thread} aria-label="Conversation" aria-live="polite">
        {!available && <InsightError error={availability?.status === "disabled" ? "ai_disabled" : "service_unavailable"} />}
        {available && turns.length === 0 && !current && !stale && <div className="assistant-start">
          <h3>How can I help?</h3>
          <p>Ask about profitability, an expense comparison, or a hypothetical change for this period.</p>
          {suggested.map((question) => <button type="button" className="assistant-suggestion" key={question}
            onClick={() => ask(question, category)}>{question}</button>)}
        </div>}
        {stale && <div className="ai-note"><p>Business details changed. Refresh the last investigation to use the latest information.</p>
          <button type="button" className="button secondary" onClick={refresh}>Refresh last investigation</button></div>}
        {turns.map((turn, index) => <article className="assistant-exchange" key={turn.result.request_id} ref={index === turns.length - 1 ? newest : undefined}>
          <p className="assistant-question">{turn.question}</p>
          {turn.question.length <= 1000 && !turn.question.endsWith("?") && <button type="button" className="text-link assistant-review"
            onClick={() => { reviewDetail(turn.question); setOpen(false); }}>Review as a business detail</button>}
          <div className="assistant-message"><InsightAnswer result={turn.result} categoryId={turn.categoryId}
            openScenario={scenario} ask={(question, categoryId, continuation) => {
              ask(question, categoryId, continuation);
              if (!question) entry.current?.focus();
            }} /></div>
        </article>)}
        {current && <p className="assistant-question">{current.question}</p>}
        {task.busy && <InsightLoading cancel={stop} />}
        {task.error && <InsightError error={task.error} retry={current ? () => void send(current.question, current.categoryId) : undefined} />}
      </div>
      <form className="assistant-form" onSubmit={(event) => {
        event.preventDefault();
        if (!text.trim() || !available || task.busy) return;
        void send(text, category);
        setText("");
      }}>
        {followUp && <p className="assistant-follow-up" id="assistant-follow-up">Reply to: {followUp.question}</p>}
        <label htmlFor="assistant-question">Your question</label>
        <div><textarea id="assistant-question" aria-describedby={followUp ? "assistant-follow-up" : undefined} ref={entry} rows={2} maxLength={1500} value={text} placeholder="Ask about this accounting period"
          onChange={(event) => setText(event.target.value)} />
          <button type="submit" className="button primary" disabled={!available || !text.trim() || task.busy}>
            <ArrowUp size={16} aria-hidden="true" /> Send</button></div>
      </form>
    </div>
  </dialog>;
}
