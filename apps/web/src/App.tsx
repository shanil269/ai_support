import { useEffect, useReducer, useRef, useState, type FormEvent } from "react";
import { scenarios, t, type CopyKey, type Language } from "./content";
import { citedSources, currentScenario, demoTicketId, expectedOrder, initialState, inputError, MAX_MESSAGE_CHARS, reduce, scenarioDone } from "./state";
import { liveApi, errorCopyKey } from "./live/api";
import { Conversation } from "./components/Conversation";
import { InviteDialog } from "./components/InviteDialog";
import { OrderPanel } from "./components/OrderPanel";
import { SourceList, SourceDrawerButton } from "./components/Sources";
import { TicketPanel } from "./components/TicketPanel";

const TYPING_DELAY_MS = 600;

function initialLanguage(): Language {
  return navigator.language.toLowerCase().startsWith("ja") ? "ja" : "en";
}

export function App() {
  const [state, dispatch] = useReducer(reduce, undefined, () => initialState(initialLanguage()));
  const [inviteOpen, setInviteOpen] = useState(false);
  const statusRef = useRef<HTMLParagraphElement>(null);
  const { lang } = state;
  const tr = (key: CopyKey, values?: Record<string, string | number>) => t(lang, key, values);

  useEffect(() => {
    document.documentElement.lang = lang;
    document.title = tr("app_name");
  });

  // Prepared answers appear after a short "typing" pause, like a real reply.
  useEffect(() => {
    if (!state.typing || state.mode !== "sample") return;
    const timer = window.setTimeout(() => dispatch({ type: "advance" }), TYPING_DELAY_MS);
    return () => window.clearTimeout(timer);
  }, [state.typing, state.mode, state.step]);

  const switchLanguage = () => {
    if (state.mode === "live") void liveApi.endSession();
    dispatch({ type: "set_language", lang: lang === "en" ? "ja" : "en" });
  };

  const reset = () => {
    if (state.mode === "live") void liveApi.endSession();
    dispatch({ type: "reset" });
  };

  const askLive = async (text: string) => {
    dispatch({ type: "live_question", text });
    const result = await liveApi.chat(text, lang);
    if (result.ok) dispatch({ type: "live_answer", text: result.value.answer });
    else dispatch({ type: "live_error", copyKey: errorCopyKey(result.error) });
  };

  const scenario = currentScenario(state);
  const sources = citedSources(state);
  const other: Language = lang === "en" ? "ja" : "en";

  return (
    <div className="app">
      <a className="skip-link" href="#conversation">
        {tr("conversation_heading")}
      </a>
      <header className="site-header">
        <div className="brand">
          <h1>{tr("app_name")}</h1>
          <p className={`mode-badge mode-${state.mode}`} data-testid="mode-badge">
            {tr(state.mode === "live" ? "mode_live_badge" : "mode_sample_badge")}
          </p>
        </div>
        <button type="button" className="language-toggle" lang={other} aria-label={`${tr("language_toggle")} – ${tr("language_toggle_label")}`} onClick={switchLanguage}>
          {tr("language_toggle")}
        </button>
      </header>

      <main>
        <section className="intro" aria-labelledby="scenarios-heading">
          <p>{tr("intro")}</p>
          <h2 id="scenarios-heading">{tr("scenarios_heading")}</h2>
          <ul className="scenario-list">
            {scenarios(lang).map((s) => (
              <li key={s.scenario_id}>
                <button
                  type="button"
                  className="scenario-card"
                  aria-pressed={state.scenarioId === s.scenario_id}
                  onClick={() => dispatch({ type: "start_scenario", scenarioId: s.scenario_id })}
                >
                  <span className="scenario-title">{s.title}</span>
                  <span className="scenario-hint">{s.hint}</span>
                </button>
              </li>
            ))}
          </ul>
          {state.mode === "sample" && (
            <button type="button" className="link-button" onClick={() => setInviteOpen(true)}>
              {tr("try_live_link")}
            </button>
          )}
        </section>

        <p ref={statusRef} className="status-line" role="status">
          {state.notice ? tr(state.notice as CopyKey) : ""}
        </p>

        <div className="workspace">
          <section className="conversation" id="conversation" tabIndex={-1} aria-labelledby="conversation-heading">
            <h2 id="conversation-heading">{tr("conversation_heading")}</h2>
            <Conversation lang={lang} messages={state.messages} typing={state.typing} />
            {state.awaitingOrder && <p className="prompt-note">{tr("scenario_waiting_order")}</p>}
            {scenarioDone(state) && !state.ticket && <p className="prompt-note">{tr("scenario_done")}</p>}
            <SourceDrawerButton lang={lang} sourceIds={sources} />
            <TicketPanel
              lang={lang}
              ticket={state.ticket}
              receiptId={state.receiptId}
              onEdit={(summary) => dispatch({ type: "edit_ticket", summary })}
              onCancel={() => dispatch({ type: "cancel_ticket" })}
              onConfirm={() => dispatch({ type: "confirm_ticket", receiptId: demoTicketId() })}
              onReset={reset}
            />
            <Composer lang={lang} live={state.mode === "live"} busy={state.typing} onSend={askLive} />
          </section>

          <aside className="side-panel" aria-label={`${tr("sources_heading")} / ${tr("order_heading")}`}>
            <SourceList lang={lang} sourceIds={sources} />
            <OrderPanel
              lang={lang}
              hint={state.awaitingOrder ? (scenario?.hint ?? null) : null}
              sample={expectedOrder(state)}
              order={state.order}
              error={state.orderError}
              onLookup={(orderId, code) => dispatch({ type: "lookup_order", orderId, code })}
            />
          </aside>
        </div>
      </main>

      <footer className="site-footer">
        <p>{tr("footer_fictional_notice")}</p>
        <p>{tr("footer_limits")}</p>
        <p>{tr("retention_notice")}</p>
        <details className="about">
          <summary>{tr("about_heading")}</summary>
          <p>{tr("about_body")}</p>
        </details>
        <button type="button" className="secondary" aria-describedby="reset-notice" onClick={reset}>
          {tr("reset_button")}
        </button>
        <p id="reset-notice" className="small">
          {tr("reset_notice")}
        </p>
      </footer>

      <InviteDialog
        lang={lang}
        open={inviteOpen}
        onClose={() => setInviteOpen(false)}
        onStarted={() => {
          setInviteOpen(false);
          dispatch({ type: "live_started" });
        }}
      />
    </div>
  );
}

function Composer(props: { lang: Language; live: boolean; busy: boolean; onSend: (text: string) => void }) {
  const { lang, live, busy } = props;
  const [text, setText] = useState("");
  const [error, setError] = useState<CopyKey | null>(null);
  if (!live) {
    return (
      <div className="composer composer-disabled">
        <p>{t(lang, "sample_input_disabled")}</p>
      </div>
    );
  }
  const length = [...text].length;
  const submit = (event: FormEvent) => {
    event.preventDefault();
    const problem = inputError(text);
    setError(problem);
    if (problem || busy) return;
    props.onSend(text.trim());
    setText("");
  };
  return (
    <form className="composer" onSubmit={submit} noValidate>
      <label htmlFor="question">{t(lang, "input_label")}</label>
      <div className="composer-row">
        <textarea
          id="question"
          value={text}
          rows={2}
          placeholder={t(lang, "input_placeholder")}
          aria-invalid={error ? true : undefined}
          aria-describedby="question-count question-error"
          onChange={(e) => setText(e.target.value)}
        />
        <button type="submit" disabled={busy}>
          {t(lang, "send_button")}
        </button>
      </div>
      <p id="question-count" className={`small ${length > MAX_MESSAGE_CHARS ? "over" : ""}`}>
        {length} / {MAX_MESSAGE_CHARS}
      </p>
      <p id="question-error" className="field-error" role="alert">
        {error ? t(lang, error) : ""}
      </p>
    </form>
  );
}
