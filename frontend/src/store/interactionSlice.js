import { createSlice } from "@reduxjs/toolkit";

const initialState = {
  hcp_name: "",
  interaction_type: "Meeting",
  interaction_date: new Date().toISOString().slice(0, 10),
  interaction_time: new Date().toTimeString().slice(0, 5),
  attendees: [],
  topics_discussed: "",
  materials_shared: [],
  samples_distributed: [],
  sentiment: "Neutral",
  outcomes: "",
  follow_up_actions: "",
  ai_suggested_followups: [],

  // AI-proposed additions the rep can accept with one click from the
  // (now editable) Materials Shared / Samples Distributed section.
  materials_shared_suggestions: [],
  samples_distributed_suggestions: [],

  status: "draft", // draft | logging | logged
};

const interactionSlice = createSlice({
  name: "interaction",
  initialState,
  reducers: {
    // Manual edits from the structured form (the rep can still type
    // directly into fields - the brief just requires the CHAT path to
    // also be fully supported and to only touch fields it changed).
    fieldChanged(state, action) {
      const { field, value } = action.payload;
      state[field] = value;
    },

    // Applied whenever the AI Assistant responds. `patch` only contains
    // the keys the LangGraph agent actually changed, so every other field
    // on the left panel is left exactly as-is.
    formPatchApplied(state, action) {
      Object.entries(action.payload).forEach(([key, value]) => {
        if (key in initialState) {
          state[key] = value;
        }
      });
    },

    // --- Materials Shared: editable directly from the form ---
    materialAdded(state, action) {
      const name = action.payload.trim();
      if (name && !state.materials_shared.includes(name)) {
        state.materials_shared.push(name);
      }
      state.materials_shared_suggestions = state.materials_shared_suggestions.filter(
        (m) => m !== name
      );
    },
    materialRemoved(state, action) {
      state.materials_shared = state.materials_shared.filter((m) => m !== action.payload);
    },

    // --- Samples Distributed: editable directly from the form ---
    sampleAdded(state, action) {
      const { name, qty } = action.payload;
      const trimmed = (name || "").trim();
      if (!trimmed) return;
      const existing = state.samples_distributed.find((s) => s.name === trimmed);
      if (existing) {
        existing.qty = (existing.qty || 1) + (qty || 1);
      } else {
        state.samples_distributed.push({ name: trimmed, qty: qty || 1 });
      }
      state.samples_distributed_suggestions = state.samples_distributed_suggestions.filter(
        (s) => s !== trimmed
      );
    },
    sampleRemoved(state, action) {
      state.samples_distributed = state.samples_distributed.filter(
        (s) => s.name !== action.payload
      );
    },

    statusChanged(state, action) {
      state.status = action.payload;
    },

    formReset() {
      return { ...initialState };
    },
  },
});

export const {
  fieldChanged,
  formPatchApplied,
  materialAdded,
  materialRemoved,
  sampleAdded,
  sampleRemoved,
  statusChanged,
  formReset,
} = interactionSlice.actions;
export default interactionSlice.reducer;
