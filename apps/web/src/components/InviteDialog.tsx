import { useState, type FormEvent } from "react";
import { t, type CopyKey, type Language } from "../content";
import { errorCopyKey, liveApi } from "../live/api";
import { Dialog } from "./Dialog";

export function InviteDialog(props: { lang: Language; open: boolean; onClose: () => void; onStarted: () => void }) {
  const { lang, open } = props;
  const [code, setCode] = useState("");
  const [error, setError] = useState<CopyKey | null>(null);
  const [busy, setBusy] = useState(false);
  const [blocked, setBlocked] = useState(false);

  const close = () => {
    setCode("");
    setError(null);
    props.onClose();
  };

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (busy || blocked) return;
    if (!code.trim()) {
      setError("error_input_empty");
      return;
    }
    setBusy(true);
    const result = await liveApi.createSession(code);
    setBusy(false);
    if (result.ok) {
      setCode("");
      setError(null);
      props.onStarted();
      return;
    }
    // The code itself is never echoed back.
    setError(errorCopyKey(result.error) as CopyKey);
    if (result.error === "invite_attempts") setBlocked(true);
  };

  return (
    <Dialog open={open} onClose={close} labelledBy="invite-title" className="invite-dialog">
      <form onSubmit={submit} noValidate>
        <h2 id="invite-title">{t(lang, "invite_dialog_title")}</h2>
        <p>{t(lang, "invite_dialog_body")}</p>
        <label htmlFor="invite-code">{t(lang, "invite_code_label")}</label>
        <input
          id="invite-code"
          data-autofocus
          value={code}
          autoComplete="off"
          autoCapitalize="characters"
          spellCheck={false}
          aria-invalid={error ? true : undefined}
          aria-describedby="invite-error invite-help"
          onChange={(e) => setCode(e.target.value)}
        />
        <p id="invite-error" className="field-error" role="alert">
          {error ? t(lang, error) : ""}
        </p>
        <p id="invite-help" className="small">
          {t(lang, "invite_help")}
        </p>
        <p className="small">{t(lang, "live_privacy_notice")}</p>
        <div className="button-row">
          <button type="button" className="secondary" onClick={close}>
            {t(lang, "invite_cancel")}
          </button>
          <button type="submit" disabled={busy || blocked}>
            {t(lang, "invite_submit")}
          </button>
        </div>
      </form>
    </Dialog>
  );
}
