import { useRef, useState } from "react";
import { useDispatch, useSelector } from "react-redux";
import { messageSent, replyReceived, thinkingChanged } from "../store/chatSlice";
import { formPatchApplied, statusChanged } from "../store/interactionSlice";
import { sendChatMessage, logInteraction } from "../api/client";

export default function AIAssistant() {
  const dispatch = useDispatch();
  const { sessionId, messages, isThinking } = useSelector((s) => s.chat);
  const formState = useSelector((s) => s.interaction);
  const [draft, setDraft] = useState("");
  const listRef = useRef(null);

  const scrollToBottom = () => {
    requestAnimationFrame(() => {
      listRef.current?.scrollTo({ top: listRef.current.scrollHeight });
    });
  };

  const handleSend = async () => {
    const text = draft.trim();
    if (!text || isThinking) return;

    dispatch(messageSent(text));
    setDraft("");
    scrollToBottom();
    dispatch(thinkingChanged(true));

    try {
      // Send the CURRENT form state along so the agent can apply a
      // targeted patch (e.g. correct only hcp_name + sentiment) rather
      // than overwrite fields the rep already filled in.
      const { reply, form_patch } = await sendChatMessage({
        sessionId,
        message: text,
        currentFormState: formState,
      });

      if (form_patch && Object.keys(form_patch).length > 0) {
        dispatch(formPatchApplied(form_patch));
      }
      dispatch(replyReceived(reply));
    } catch (err) {
      dispatch(
        replyReceived(
          `Sorry, something went wrong talking to the assistant: ${err.message}`
        )
      );
    } finally {
      dispatch(thinkingChanged(false));
      scrollToBottom();
    }
  };

  const handleLog = async () => {
    dispatch(statusChanged("logging"));
    try {
      await logInteraction({ sessionId, formState });
      dispatch(statusChanged("logged"));
      dispatch(replyReceived("Interaction logged successfully. ✅"));
    } catch (err) {
      dispatch(statusChanged("draft"));
      dispatch(replyReceived(`Could not log interaction: ${err.message}`));
    }
  };

  return (
    <div className="panel assistant-panel">
      <div className="panel-header assistant-header">
        <span className="assistant-icon">🌐</span>
        <div>
          <div className="assistant-title">AI Assistant</div>
          <div className="assistant-subtitle">Log interaction via chat</div>
        </div>
      </div>

      <div className="chat-list" ref={listRef}>
        {messages.map((m, i) => (
          <div key={i} className={`chat-bubble ${m.role}`}>
            {m.content}
          </div>
        ))}
        {isThinking && <div className="chat-bubble assistant thinking">Thinking…</div>}
      </div>

      <div className="chat-input-row">
        <input
          type="text"
          placeholder="Describe interaction..."
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && handleSend()}
        />
        <button className="log-btn" onClick={handleLog} type="button">
          ⚠ Log
        </button>
      </div>
      <button className="send-btn" onClick={handleSend} type="button" disabled={isThinking}>
        Send
      </button>
    </div>
  );
}
