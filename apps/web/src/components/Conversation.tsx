import { useEffect, useRef } from "react";
import { passage, t, type CopyKey, type Language } from "../content";
import type { Message } from "../state";

export function Conversation(props: { lang: Language; messages: Message[]; typing: boolean }) {
  const { lang, messages, typing } = props;
  const endRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    endRef.current?.scrollIntoView?.({ block: "nearest" });
  }, [messages.length, typing]);

  return (
    <div className="messages">
      {/* New messages are announced politely; the typing line is not part of it. */}
      <ol className="message-list" aria-live="polite" aria-relevant="additions">
        {messages.map((m) => (
          <li key={m.id} className={`message message-${m.role}`}>
            {m.role === "notice" ? (
              <p className="notice">{t(lang, m.copyKey as CopyKey)}</p>
            ) : (
              <>
                <p className="speaker">{t(lang, m.role === "user" ? "you_label" : "assistant_label")}</p>
                <p className="text">{m.text}</p>
                {m.role === "assistant" && m.sourceIds.length > 0 && (
                  <p className="cited">
                    <span className="evidence-label">{t(lang, "source_policy_found")}</span>{" "}
                    {m.sourceIds.map((id) => passage(id)?.title ?? id).join(" · ")}
                  </p>
                )}
              </>
            )}
          </li>
        ))}
      </ol>
      {typing && (
        <p className="typing" data-testid="typing">
          {t(lang, "typing_indicator")}
        </p>
      )}
      <div ref={endRef} />
    </div>
  );
}
