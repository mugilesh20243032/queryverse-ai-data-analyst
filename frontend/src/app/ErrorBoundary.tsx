import { Component, type ReactNode } from "react";
import { AlertTriangle } from "lucide-react";

/** A page's code file is gone: the app was redeployed while this tab was open, and file names change with each build. */
export const isStaleBuild = (e: Error) =>
  /dynamically imported module|Importing a module script failed|Loading chunk [\w-]+ failed|error loading dynamically imported/i.test(e.message);
const RELOADED = "qv-reloaded-for-new-build";

/** Catches render errors in a page so one broken view never blanks the whole app. */
export class ErrorBoundary extends Component<{ children: ReactNode }, { error: Error | null }> {
  state = { error: null as Error | null };
  static getDerivedStateFromError(error: Error) { return { error }; }
  componentDidCatch(error: Error) {
    console.error("page crashed", error);
    // reload once to fetch the new build; the session flag stops a reload loop if the file is missing for another reason
    if (isStaleBuild(error) && !sessionStorage.getItem(RELOADED)) {
      sessionStorage.setItem(RELOADED, "1");
      window.location.reload();
    }
  }
  componentDidMount() { setTimeout(() => sessionStorage.removeItem(RELOADED), 10_000); }
  render() {
    const { error } = this.state;
    if (!error) return this.props.children;
    const stale = isStaleBuild(error);
    return (
      <div role="alert" className="glass mx-auto mt-10 max-w-lg rounded-2xl p-8 text-center">
        <AlertTriangle className="mx-auto h-8 w-8 text-warn" />
        <h2 className="mt-3 font-display text-lg font-semibold">{stale ? "A new version of the app is available" : "This view hit an error"}</h2>
        <p className="mt-1 text-sm text-muted">{stale ? "The app was updated while this tab was open. Reload to continue." : error.message}</p>
        <button type="button" onClick={() => (stale ? window.location.reload() : this.setState({ error: null }))}
          className="mt-5 rounded-lg border hairline px-4 py-2 text-sm hover:bg-surface-2">{stale ? "Reload" : "Try again"}</button>
      </div>
    );
  }
}
