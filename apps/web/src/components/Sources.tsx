import { useState } from "react";
import { passage, t, type Language } from "../content";
import { Dialog } from "./Dialog";

function excerpt(body: string): string {
  return body.length > 110 ? `${body.slice(0, 110).trimEnd()}…` : body;
}

function SourceCards(props: { lang: Language; sourceIds: string[]; full: boolean }) {
  const { lang, sourceIds, full } = props;
  const [openId, setOpenId] = useState<string | null>(null);
  const open = openId ? passage(openId) : undefined;
  return (
    <>
      <ul className="source-cards">
        {sourceIds.map((id) => {
          const p = passage(id);
          if (!p) return null; // unknown IDs are never shown as a source
          return (
            <li key={id} className="source-card">
              <p className="evidence-label">{t(lang, "source_policy_found")}</p>
              <h3>{p.title}</h3>
              {full ? (
                <>
                  <p>{p.body}</p>
                  <p className="small">{t(lang, "source_version", { version: p.version })}</p>
                </>
              ) : (
                <>
                  <p>{excerpt(p.body)}</p>
                  <button type="button" className="link-button" aria-label={`${t(lang, "source_open")}: ${p.title}`} onClick={() => setOpenId(id)}>
                    {t(lang, "source_open")}
                  </button>
                </>
              )}
            </li>
          );
        })}
      </ul>
      {!full && (
        <Dialog open={!!open} onClose={() => setOpenId(null)} labelledBy="source-dialog-title" className="source-dialog">
          {open && (
            <article lang={open.language} data-source-id={open.source_id}>
              <p className="evidence-label">{t(lang, "source_policy_found")}</p>
              <h2 id="source-dialog-title" tabIndex={-1} data-autofocus>
                {open.title}
              </h2>
              <p className="passage-body">{open.body}</p>
              <p className="small">{t(lang, "source_version", { version: open.version })}</p>
              <form method="dialog">
                <button type="submit">{t(lang, "close_button")}</button>
              </form>
            </article>
          )}
        </Dialog>
      )}
    </>
  );
}

/** Desktop: sources in the side panel. Hidden on narrow screens, where the drawer is used. */
export function SourceList(props: { lang: Language; sourceIds: string[] }) {
  const { lang, sourceIds } = props;
  return (
    <section className="sources sources-panel" aria-labelledby="sources-heading">
      <h2 id="sources-heading">{t(lang, "sources_heading")}</h2>
      {sourceIds.length === 0 ? <p className="small">{t(lang, "sources_empty")}</p> : <SourceCards lang={lang} sourceIds={sourceIds} full={false} />}
    </section>
  );
}

/** Mobile: a button under the conversation opens the sources as a bottom drawer. */
export function SourceDrawerButton(props: { lang: Language; sourceIds: string[] }) {
  const { lang, sourceIds } = props;
  const [open, setOpen] = useState(false);
  if (sourceIds.length === 0) return null;
  return (
    <div className="sources-mobile">
      <button type="button" className="secondary" onClick={() => setOpen(true)}>
        {t(lang, "sources_button", { count: sourceIds.length })}
      </button>
      <Dialog open={open} onClose={() => setOpen(false)} labelledBy="drawer-title" className="drawer">
        <div className="drawer-head">
          <h2 id="drawer-title" tabIndex={-1} data-autofocus>
            {t(lang, "sources_heading")}
          </h2>
          <form method="dialog">
            <button type="submit" className="secondary">
              {t(lang, "close_button")}
            </button>
          </form>
        </div>
        <SourceCards lang={lang} sourceIds={sourceIds} full />
      </Dialog>
    </div>
  );
}
