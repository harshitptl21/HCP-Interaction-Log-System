import { createSlice } from "@reduxjs/toolkit";

const initialState = {
  sessionId: crypto.randomUUID(),
  messages: [
    {
      role: "assistant",
      content:
        'Log interaction details here (e.g., "Met Dr. Smith, discussed Product X efficacy, positive sentiment, shared brochure") or ask for help.',
    },
  ],
  isThinking: false,
};

const chatSlice = createSlice({
  name: "chat",
  initialState,
  reducers: {
    messageSent(state, action) {
      state.messages.push({ role: "user", content: action.payload });
    },
    replyReceived(state, action) {
      state.messages.push({ role: "assistant", content: action.payload });
    },
    thinkingChanged(state, action) {
      state.isThinking = action.payload;
    },
  },
});

export const { messageSent, replyReceived, thinkingChanged } = chatSlice.actions;
export default chatSlice.reducer;
