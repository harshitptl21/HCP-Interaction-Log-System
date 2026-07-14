import { useState } from "react";
import { useDispatch, useSelector } from "react-redux";
import {
  fieldChanged,
  materialAdded,
  materialRemoved,
  sampleAdded,
  sampleRemoved,
} from "../store/interactionSlice";

const SENTIMENTS = [
  { value: "Positive", emoji: "🙂" },
  { value: "Neutral", emoji: "😐" },
  { value: "Negative", emoji: "🙁" },
];

export default function InteractionForm() {
  const dispatch = useDispatch();
  const form = useSelector((s) => s.interaction);

  const [materialDraft, setMaterialDraft] = useState("");
  const [sampleDraft, setSampleDraft] = useState("");
  const [sampleQtyDraft, setSampleQtyDraft] = useState(1);

  const set = (field) => (e) =>
    dispatch(fieldChanged({ field, value: e.target.value }));

  const handleAddMaterial = () => {
    if (!materialDraft.trim()) return;
    dispatch(materialAdded(materialDraft));
    setMaterialDraft("");
  };

  const handleAddSample = () => {
    if (!sampleDraft.trim()) return;
    dispatch(sampleAdded({ name: sampleDraft, qty: Number(sampleQtyDraft) || 1 }));
    setSampleDraft("");
    setSampleQtyDraft(1);
  };

  // Voice dictation into Topics Discussed via the Web Speech API, where
  // supported. Falls back to a no-op (button still shows, just informs the
  // rep) on browsers without SpeechRecognition support.
  const handleMicClick = () => {
    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SpeechRecognition) {
      alert("Voice dictation isn't supported in this browser.");
      return;
    }
    const recognition = new SpeechRecognition();
    recognition.lang = "en-US";
    recognition.interimResults = false;
    recognition.onresult = (event) => {
      const transcript = event.results[0][0].transcript;
      const merged = form.topics_discussed
        ? `${form.topics_discussed} ${transcript}`
        : transcript;
      dispatch(fieldChanged({ field: "topics_discussed", value: merged }));
    };
    recognition.start();
  };

  return (
    <div className="panel form-panel">
      <div className="panel-header">Interaction Details</div>

      <div className="panel-body">
        <div className="field-row">
          <div className="field">
            <label>HCP Name</label>
            <input
              type="text"
              placeholder="Search or select HCP..."
              value={form.hcp_name}
              onChange={set("hcp_name")}
            />
          </div>
          <div className="field">
            <label>Interaction Type</label>
            <select value={form.interaction_type} onChange={set("interaction_type")}>
              <option>Meeting</option>
              <option>Call</option>
              <option>Email</option>
              <option>Event</option>
            </select>
          </div>
        </div>

        <div className="field-row">
          <div className="field">
            <label>Date</label>
            <input type="date" value={form.interaction_date} onChange={set("interaction_date")} />
          </div>
          <div className="field">
            <label>Time</label>
            <input type="time" value={form.interaction_time} onChange={set("interaction_time")} />
          </div>
        </div>

        <div className="field">
          <label>Attendees</label>
          <input
            type="text"
            placeholder="Enter names or search..."
            value={form.attendees.join(", ")}
            onChange={(e) =>
              dispatch(
                fieldChanged({
                  field: "attendees",
                  value: e.target.value.split(",").map((s) => s.trim()).filter(Boolean),
                })
              )
            }
          />
        </div>

        <div className="field">
          <label>Topics Discussed</label>
          <div className="textarea-with-mic">
            <textarea
              rows={3}
              placeholder="Enter key discussion points..."
              value={form.topics_discussed}
              onChange={set("topics_discussed")}
            />
            <button
              type="button"
              className="mic-btn"
              title="Dictate topics discussed"
              onClick={handleMicClick}
            >
              🎤
            </button>
          </div>
        </div>

        <button className="ghost-btn" type="button">
          ✨ Summarize from Voice Note (Requires Consent)
        </button>

        <div className="section-label">Materials Shared / Samples Distributed</div>

        <div className="sub-panel">
          <div className="sub-panel-header">
            <span>Materials Shared</span>
          </div>

          {form.materials_shared.length === 0 ? (
            <p className="muted">No materials added.</p>
          ) : (
            <ul className="chip-list">
              {form.materials_shared.map((m) => (
                <li key={m}>
                  {m}
                  <button
                    type="button"
                    className="chip-remove"
                    aria-label={`Remove ${m}`}
                    onClick={() => dispatch(materialRemoved(m))}
                  >
                    ×
                  </button>
                </li>
              ))}
            </ul>
          )}

          <div className="add-row">
            <input
              type="text"
              placeholder="Add a material..."
              value={materialDraft}
              onChange={(e) => setMaterialDraft(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && handleAddMaterial()}
            />
            <button className="outline-btn" type="button" onClick={handleAddMaterial}>
              + Add
            </button>
          </div>

          {form.materials_shared_suggestions.length > 0 && (
            <div className="suggestions-row">
              <span className="muted">AI suggests:</span>
              {form.materials_shared_suggestions.map((m) => (
                <button
                  key={m}
                  type="button"
                  className="suggestion-chip"
                  onClick={() => dispatch(materialAdded(m))}
                >
                  + {m}
                </button>
              ))}
            </div>
          )}
        </div>

        <div className="sub-panel">
          <div className="sub-panel-header">
            <span>Samples Distributed</span>
          </div>

          {form.samples_distributed.length === 0 ? (
            <p className="muted">No samples added.</p>
          ) : (
            <ul className="chip-list">
              {form.samples_distributed.map((s) => (
                <li key={s.name}>
                  {s.name} {s.qty ? `x${s.qty}` : ""}
                  <button
                    type="button"
                    className="chip-remove"
                    aria-label={`Remove ${s.name}`}
                    onClick={() => dispatch(sampleRemoved(s.name))}
                  >
                    ×
                  </button>
                </li>
              ))}
            </ul>
          )}

          <div className="add-row">
            <input
              type="text"
              placeholder="Add a sample..."
              value={sampleDraft}
              onChange={(e) => setSampleDraft(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && handleAddSample()}
            />
            <input
              type="number"
              min={1}
              className="qty-input"
              value={sampleQtyDraft}
              onChange={(e) => setSampleQtyDraft(e.target.value)}
            />
            <button className="outline-btn" type="button" onClick={handleAddSample}>
              + Add
            </button>
          </div>

          {form.samples_distributed_suggestions.length > 0 && (
            <div className="suggestions-row">
              <span className="muted">AI suggests:</span>
              {form.samples_distributed_suggestions.map((s) => (
                <button
                  key={s}
                  type="button"
                  className="suggestion-chip"
                  onClick={() => dispatch(sampleAdded({ name: s, qty: 1 }))}
                >
                  + {s}
                </button>
              ))}
            </div>
          )}
        </div>

        <div className="field">
          <label>Observed/Inferred HCP Sentiment</label>
          <div className="sentiment-row">
            {SENTIMENTS.map(({ value, emoji }) => (
              <label key={value} className="radio-pill">
                <input
                  type="radio"
                  name="sentiment"
                  checked={form.sentiment === value}
                  onChange={() => dispatch(fieldChanged({ field: "sentiment", value }))}
                />
                {emoji} {value}
              </label>
            ))}
          </div>
        </div>

        <div className="field">
          <label>Outcomes</label>
          <textarea
            rows={2}
            placeholder="Key outcomes or agreements..."
            value={form.outcomes}
            onChange={set("outcomes")}
          />
        </div>

        <div className="field">
          <label>Follow-up Actions</label>
          <textarea
            rows={2}
            placeholder="Enter next steps or tasks..."
            value={form.follow_up_actions}
            onChange={set("follow_up_actions")}
          />
        </div>

        {form.ai_suggested_followups.length > 0 && (
          <div className="ai-followups">
            <span className="section-label">AI Suggested Follow-ups:</span>
            <ul>
              {form.ai_suggested_followups.map((f, i) => (
                <li key={i}>+ {f}</li>
              ))}
            </ul>
          </div>
        )}
      </div>
    </div>
  );
}
