import { useState } from "react";
import { regionLabel, statusLabel, t, type Language, type Order } from "../content";

export function OrderPanel(props: {
  lang: Language;
  hint: string | null;
  sample: { order_id: string; verification_code: string } | null;
  order: Order | null;
  error: boolean;
  onLookup: (orderId: string, code: string) => void;
}) {
  const { lang, hint, sample, order, error } = props;
  const [orderId, setOrderId] = useState("");
  const [code, setCode] = useState("");
  const yen = new Intl.NumberFormat(lang === "ja" ? "ja-JP" : "en-US", { style: "currency", currency: "JPY" });

  return (
    <section className="order-panel" aria-labelledby="order-heading">
      <h2 id="order-heading">{t(lang, "order_heading")}</h2>
      {hint && <p className="hint">{hint}</p>}
      <form
        className="order-form"
        noValidate
        onSubmit={(e) => {
          e.preventDefault();
          props.onLookup(orderId, code);
        }}
      >
        <label htmlFor="order-id">{t(lang, "order_id_label")}</label>
        <input id="order-id" value={orderId} autoComplete="off" spellCheck={false} aria-invalid={error || undefined} aria-describedby="order-error" onChange={(e) => setOrderId(e.target.value)} />
        <label htmlFor="order-code">{t(lang, "verification_code_label")}</label>
        <input id="order-code" value={code} inputMode="numeric" autoComplete="off" aria-invalid={error || undefined} aria-describedby="order-error" onChange={(e) => setCode(e.target.value)} />
        <p id="order-error" className="field-error" role="alert">
          {error ? t(lang, "error_order_not_found") : ""}
        </p>
        <div className="button-row">
          {sample && (
            <button
              type="button"
              className="secondary"
              onClick={() => {
                setOrderId(sample.order_id);
                setCode(sample.verification_code);
              }}
            >
              {t(lang, "order_use_sample")}
            </button>
          )}
          <button type="submit">{t(lang, "order_lookup_button")}</button>
        </div>
      </form>

      {order && (
        <dl className="order-details" data-testid="order-details">
          <dt>{t(lang, "ticket_order_label")}</dt>
          <dd>{order.order_id}</dd>
          <dt>{t(lang, "order_status_label")}</dt>
          <dd>
            {statusLabel(order, lang)} · {regionLabel(order, lang)}
          </dd>
          <dt>{t(lang, "order_date_label")}</dt>
          <dd>{order.order_date}</dd>
          {order.delivered_date ? (
            <>
              <dt>{t(lang, "order_delivered_label")}</dt>
              <dd>{order.delivered_date}</dd>
            </>
          ) : (
            order.delivery_estimate && (
              <>
                <dt>{t(lang, "order_estimate_label")}</dt>
                <dd>
                  {order.delivery_estimate.from} – {order.delivery_estimate.to}
                </dd>
              </>
            )
          )}
          {order.tracking_number && (
            <>
              <dt>{t(lang, "order_tracking_label")}</dt>
              <dd>
                {order.tracking_number}
                {order.last_tracking_update && ` (${order.last_tracking_update.date}: ${order.last_tracking_update.event[lang]})`}
              </dd>
            </>
          )}
          <dt>{t(lang, "order_items_label")}</dt>
          <dd>
            <ul>
              {order.items.map((item) => (
                <li key={item.sku}>
                  {item.name[lang]} × {item.quantity}
                </li>
              ))}
            </ul>
          </dd>
          <dt>{t(lang, "order_total_label")}</dt>
          <dd>{yen.format(order.total_yen)}</dd>
        </dl>
      )}
    </section>
  );
}
