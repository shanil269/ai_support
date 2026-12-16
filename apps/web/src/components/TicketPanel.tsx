import { useEffect, useRef } from "react";
import { t, type Language } from "../content";
import type { TicketDraft } from "../state";

export function TicketPanel(props: {
  lang: Language;
  ticket: TicketDraft | null;
  receiptId: string | null;
  onEdit: (summary: string) => void;
  onCancel: () => void;
  onConfirm: () => void;
  onReset: () => void;
}) {
  const { lang, ticket, receiptId } = props;
  const receiptRef = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    if (receiptId) receiptRef.current?.focus();
  }, [receiptId]);

  if (receiptId) {
    return (
      <section className="ticket receipt" aria-labelledby="receipt-heading">
        <h3 id="receipt-heading" ref={receiptRef} tabIndex={-1}>
          <span aria-hidden="true">✓ </span>
          {t(lang, "ticket_receipt")}
        </h3>
        <p>
          {t(lang, "ticket_id_label")}: <strong data-testid="ticket-id">{receiptId}</strong>
        </p>
        <button type="button" className="secondary" onClick={props.onReset}>
          {t(lang, "reset_button")}
        </button>
      </section>
    );
  }
  if (!ticket) return null;
  const empty = !ticket.summary.trim();
  return (
    <section className="ticket" aria-labelledby="ticket-heading">
      <h3 id="ticket-heading">{t(lang, "ticket_heading")}</h3>
      <p>{t(lang, "ticket_edit_hint")}</p>
      <dl className="ticket-fields">
        <dt>{t(lang, "ticket_order_label")}</dt>
        <dd>{ticket.orderId}</dd>
        <dt>{t(lang, "ticket_topic_label")}</dt>
        <dd>{ticket.topic}</dd>
      </dl>
      <label htmlFor="ticket-summary">{t(lang, "ticket_summary_label")}</label>
      <textarea id="ticket-summary" rows={4} maxLength={800} value={ticket.summary} aria-invalid={empty || undefined} aria-describedby="ticket-error" onChange={(e) => props.onEdit(e.target.value)} />
      <p id="ticket-error" className="field-error" role="alert">
        {empty ? t(lang, "error_input_empty") : ""}
      </p>
      <p className="small">{t(lang, "retention_notice")}</p>
      <div className="button-row">
        <button type="button" className="secondary" onClick={props.onCancel}>
          {t(lang, "ticket_cancel")}
        </button>
        <button type="button" disabled={empty} onClick={props.onConfirm}>
          {t(lang, "ticket_confirm_button")}
        </button>
      </div>
    </section>
  );
}
