import { Component, type ReactNode } from "react";
import AppShell from "./components/AppShell";
import { useRoute } from "./lib/router";
import DocumentationPage from "./pages/DocumentationPage";
import ExperimentsPage from "./pages/ExperimentsPage";
import OperationsPage from "./pages/OperationsPage";
import OptimisationPage from "./pages/OptimisationPage";
import OverviewPage from "./pages/OverviewPage";
import ResultsPage from "./pages/ResultsPage";
import ScenariosPage from "./pages/ScenariosPage";
import { WorkspaceProvider } from "./state/Workspace";

class ErrorBoundary extends Component<
  { children: ReactNode },
  { error: Error | null }
> {
  state = { error: null as Error | null };

  static getDerivedStateFromError(error: Error) {
    return { error };
  }

  render() {
    if (this.state.error) {
      return (
        <div className="fatal-screen">
          <strong>Interface error</strong>
          <p>{this.state.error.message}</p>
          <button
            type="button"
            className="button primary"
            onClick={() => window.location.reload()}
          >
            Reload workstation
          </button>
        </div>
      );
    }
    return this.props.children;
  }
}

function Workspace() {
  const [route, navigate] = useRoute();
  const page = (() => {
    switch (route) {
      case "operations":
        return <OperationsPage navigate={navigate} />;
      case "scenarios":
        return <ScenariosPage navigate={navigate} />;
      case "experiments":
        return <ExperimentsPage navigate={navigate} />;
      case "optimisation":
        return <OptimisationPage navigate={navigate} />;
      case "results":
        return <ResultsPage navigate={navigate} />;
      case "documentation":
        return <DocumentationPage />;
      case "overview":
      default:
        return <OverviewPage navigate={navigate} />;
    }
  })();
  return (
    <AppShell route={route} navigate={navigate}>
      {page}
    </AppShell>
  );
}

export default function App() {
  return (
    <ErrorBoundary>
      <WorkspaceProvider>
        <Workspace />
      </WorkspaceProvider>
    </ErrorBoundary>
  );
}
