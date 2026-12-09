import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { ErrorBoundary, isStaleBuild } from "../app/ErrorBoundary";

function Boom({ message }: { message: string }): never { throw new Error(message); }

describe("error boundary", () => {
  it("recognises a page file missing after a redeploy", () => {
    expect(isStaleBuild(new Error("Failed to fetch dynamically imported module: http://x/assets/SchemaExplorer-7gyYUqPS.js"))).toBe(true);
    expect(isStaleBuild(new Error("Cannot read properties of undefined"))).toBe(false);
  });

  it("reloads once for a stale build and offers a reload instead of a retry that can't work", () => {
    const reload = vi.fn();
    vi.stubGlobal("location", { ...window.location, reload });
    vi.spyOn(console, "error").mockImplementation(() => undefined);
    sessionStorage.clear();
    render(<ErrorBoundary><Boom message="Failed to fetch dynamically imported module: /assets/X.js" /></ErrorBoundary>);
    expect(screen.getByText("A new version of the app is available")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Reload" })).toBeInTheDocument();
    expect(reload).toHaveBeenCalledTimes(1);
    render(<ErrorBoundary><Boom message="Failed to fetch dynamically imported module: /assets/X.js" /></ErrorBoundary>);
    expect(reload).toHaveBeenCalledTimes(1);          // no reload loop
    vi.unstubAllGlobals();
  });

  it("other errors keep the retry", () => {
    render(<ErrorBoundary><Boom message="bad data" /></ErrorBoundary>);
    expect(screen.getByText("This view hit an error")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Try again" })).toBeInTheDocument();
  });
});
