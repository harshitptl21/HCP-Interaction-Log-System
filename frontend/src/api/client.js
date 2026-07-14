const BASE_URL = import.meta.env.VITE_API_BASE_URL || "http://localhost:8000";

async function post(path, body) {
  const res = await fetch(`${BASE_URL}${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(`API error ${res.status}: ${text}`);
  }
  return res.json();
}

/**
 * Sends one chat turn to the LangGraph agent. Returns { reply, form_patch }.
 * `formPatch` only contains the fields the agent decided to change.
 */
export function sendChatMessage({ sessionId, message, currentFormState }) {
  return post("/api/chat", {
    session_id: sessionId,
    message,
    current_form_state: currentFormState,
  });
}

/** Persists the final interaction when the rep clicks "Log". */
export function logInteraction({ sessionId, formState }) {
  return post("/api/interactions", {
    session_id: sessionId,
    form_state: formState,
  });
}
