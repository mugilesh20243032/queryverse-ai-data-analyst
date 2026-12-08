import { Component, type ReactNode } from "react";
import { AlertTriangle } from "lucide-react";

/** Catches render errors in a page so one broken view never blanks the whole app. */
export class ErrorBoundary extends Component<{ children: ReactNode }, { error: Error | null }> {
  state = { error: null as Error | null };
  static getDerivedStateFromError(error: Error) { return { error }; }
  componentDidCatch(error: Error) { console.error("page crashed", error); }
  render() {
    if (!this.state.error) return this.props.children;
    return (
      <div role="alert" className="glass mx-auto mt-10 max-w-lg rounded-2xl p-8 text-center">
        <AlertTriangle className="mx-auto h-8 w-8 text-warn" />
        <h2 className="mt-3 font-display text-lg font-semibold">This view hit an error</h2>
        <p className="mt-1 text-sm text-muted">{this.state.error.message}</p>
        <button type="button" onClick={() => this.setState({ error: null })} className="mt-5 rounded-lg border hairline px-4 py-2 text-sm hover:bg-surface-2">Try again</button>
      </div>
    );
  }
}
