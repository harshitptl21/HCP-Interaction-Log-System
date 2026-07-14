import InteractionForm from "./components/InteractionForm";
import AIAssistant from "./components/AIAssistant";
import "./index.css";

export default function App() {
  return (
    <div className="page">
      <h1 className="page-title">Log HCP Interaction</h1>
      <div className="split-layout">
        <InteractionForm />
        <AIAssistant />
      </div>
    </div>
  );
}
