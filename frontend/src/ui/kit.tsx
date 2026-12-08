import { forwardRef, type ButtonHTMLAttributes, type ReactNode } from "react";
import { motion } from "framer-motion";
import { cx } from "../shared";

/** Brand mark: a database drum drawn with the primary → violet gradient and a cyan data node. */
export function Logo({ size = 28, withText = true, className }: { size?: number; withText?: boolean; className?: string }) {
  return (
    <span className={cx("inline-flex items-center gap-2.5", className)}>
      <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden>
        <defs>
          <linearGradient id="qv-g" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stopColor="#398BFF" /><stop offset="1" stopColor="#9875FF" /></linearGradient>
        </defs>
        <rect width="32" height="32" rx="9" fill="#0d1524" stroke="rgb(148 163 184 / 0.18)" />
        <ellipse cx="16" cy="10" rx="9" ry="3.5" fill="none" stroke="url(#qv-g)" strokeWidth="2" />
        <path d="M7 10v12c0 2 4 3.5 9 3.5s9-1.5 9-3.5V10M7 16c0 2 4 3.5 9 3.5s9-1.5 9-3.5" fill="none" stroke="url(#qv-g)" strokeWidth="2" />
        <circle cx="16" cy="16.6" r="1.9" fill="#37D5F2" />
      </svg>
      {withText && (
        <span className="font-display text-[15px] font-semibold tracking-[0.08em] text-ink">
          QUERYVERSE<span className="ml-1 bg-gradient-to-r from-accent to-violet bg-clip-text text-transparent">AI</span>
        </span>
      )}
    </span>
  );
}

export function GlassCard({ title, icon, actions, children, className, bodyClassName, eyebrow, padded = true, as = "section" }: {
  title?: ReactNode; icon?: ReactNode; actions?: ReactNode; children?: ReactNode; className?: string; bodyClassName?: string;
  eyebrow?: ReactNode; padded?: boolean; as?: "section" | "div";
}) {
  const Tag = as;
  return (
    <Tag className={cx("glass rounded-xl", className)}>
      {(title || actions) && (
        <header className="flex items-center gap-3 border-b hairline px-4 py-3">
          {icon && <span className="grid h-7 w-7 shrink-0 place-items-center rounded-lg bg-surface-2/80 text-accent">{icon}</span>}
          <div className="min-w-0 flex-1">
            {eyebrow && <div className="text-2xs font-medium uppercase tracking-[0.14em] text-faint">{eyebrow}</div>}
            {title && <h2 className="truncate font-display text-[15px] font-semibold tracking-tight">{title}</h2>}
          </div>
          {actions}
        </header>
      )}
      <div className={cx(padded && "p-4", bodyClassName)}>{children}</div>
    </Tag>
  );
}

export function PageHead({ eyebrow, title, description, actions }: { eyebrow?: string; title: ReactNode; description?: ReactNode; actions?: ReactNode }) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
      <div className="min-w-0">
        {eyebrow && <div className="mb-1.5 text-2xs font-semibold uppercase tracking-[0.18em] text-cyan">{eyebrow}</div>}
        <h1 className="font-display text-2xl font-semibold tracking-tight sm:text-[28px]">{title}</h1>
        {description && <p className="mt-1.5 max-w-2xl text-sm text-muted">{description}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}

type BtnVariant = "primary" | "ghost" | "outline" | "danger";
export const Btn = forwardRef<HTMLButtonElement, ButtonHTMLAttributes<HTMLButtonElement> & { variant?: BtnVariant; size?: "sm" | "md"; icon?: ReactNode; loading?: boolean }>(
  ({ variant = "outline", size = "md", icon, loading, className, children, disabled, ...rest }, ref) => (
    <button ref={ref} disabled={disabled || loading} {...rest}
      className={cx("ring-focus inline-flex items-center justify-center gap-2 rounded-lg font-medium transition-[background,box-shadow,transform,color,border-color] duration-200 ease-out active:scale-[0.98] disabled:pointer-events-none disabled:opacity-45",
        size === "sm" ? "h-8 px-3 text-xs" : "h-10 px-4 text-sm",
        variant === "primary" && "bg-gradient-to-b from-[#4b97ff] to-accent text-accent-ink shadow-glow hover:brightness-110",
        variant === "outline" && "border hairline bg-surface-2/40 text-ink hover:border-accent/40 hover:bg-surface-2/80",
        variant === "ghost" && "text-muted hover:bg-surface-2/70 hover:text-ink",
        variant === "danger" && "border border-danger/30 bg-danger/10 text-danger hover:bg-danger/20",
        className)}>
      {loading ? <span aria-hidden className="h-3.5 w-3.5 animate-spin rounded-full border-2 border-current border-r-transparent" /> : icon}
      {children}
    </button>
  ),
);
Btn.displayName = "Btn";

/** Icon-only button with an accessible name and a hover/focus tooltip. */
export function IconBtn({ label, children, onClick, active, className, side = "bottom", disabled }: {
  label: string; children: ReactNode; onClick?: () => void; active?: boolean; className?: string; side?: "bottom" | "right" | "top"; disabled?: boolean;
}) {
  return (
    <span className="group/tip relative inline-flex">
      <button type="button" aria-label={label} onClick={onClick} disabled={disabled}
        className={cx("ring-focus grid h-9 w-9 place-items-center rounded-lg text-muted transition-colors duration-150 hover:bg-surface-2/80 hover:text-ink disabled:opacity-40",
          active && "bg-surface-2 text-ink", className)}>
        {children}
      </button>
      <Tip side={side}>{label}</Tip>
    </span>
  );
}

export function Tip({ children, side = "bottom" }: { children: ReactNode; side?: "bottom" | "right" | "top" }) {
  return (
    <span role="tooltip" className={cx("pointer-events-none absolute z-50 whitespace-nowrap rounded-md border hairline bg-[#0b1220] px-2 py-1 text-2xs font-medium text-ink opacity-0 shadow-md transition-opacity duration-150 group-hover/tip:opacity-100 group-focus-within/tip:opacity-100",
      side === "bottom" && "left-1/2 top-full mt-1.5 -translate-x-1/2", side === "top" && "bottom-full left-1/2 mb-1.5 -translate-x-1/2",
      side === "right" && "left-full top-1/2 ml-2 -translate-y-1/2")}>
      {children}
    </span>
  );
}

export function Kbd({ children }: { children: ReactNode }) {
  return <kbd className="rounded border hairline bg-surface-2/70 px-1.5 py-0.5 font-mono text-[10px] text-muted">{children}</kbd>;
}

export function StatusDot({ tone }: { tone: "ok" | "warn" | "danger" | "idle" | "live" }) {
  const c = { ok: "bg-ok", warn: "bg-warn", danger: "bg-danger", idle: "bg-faint", live: "bg-cyan" }[tone];
  return (
    <span className="relative inline-flex h-2 w-2" aria-hidden>
      {(tone === "ok" || tone === "live") && <span className={cx("absolute inset-0 rounded-full opacity-60 motion-safe:animate-ping", c)} style={{ animationDuration: "2.4s" }} />}
      <span className={cx("relative h-2 w-2 rounded-full", c)} />
    </span>
  );
}

export function Stat({ label, value, hint, icon, tone }: { label: string; value: ReactNode; hint?: ReactNode; icon?: ReactNode; tone?: "ok" | "warn" | "danger" | "info" }) {
  const t = { ok: "text-ok", warn: "text-warn", danger: "text-danger", info: "text-cyan" };
  return (
    <div className="glass group relative overflow-hidden rounded-xl p-4">
      <div aria-hidden className="pointer-events-none absolute -right-10 -top-10 h-28 w-28 rounded-full bg-accent/10 blur-2xl transition-opacity duration-300 group-hover:opacity-100 md:opacity-60" />
      <div className="flex items-center justify-between text-xs font-medium text-muted"><span>{label}</span><span className="text-faint">{icon}</span></div>
      <div className={cx("mt-2 font-display text-[26px] font-semibold tabular-nums tracking-tight", tone && t[tone])}>{value}</div>
      {hint && <div className="mt-0.5 text-xs text-faint">{hint}</div>}
    </div>
  );
}

export function Segmented<T extends string>({ value, onChange, options, label, size = "sm" }: {
  value: T; onChange: (v: T) => void; options: { value: T; label: ReactNode }[]; label: string; size?: "sm" | "xs";
}) {
  return (
    <div role="radiogroup" aria-label={label} className="relative inline-flex rounded-lg border hairline bg-bg/60 p-0.5">
      {options.map((o) => {
        const on = o.value === value;
        return (
          <button key={o.value} type="button" role="radio" aria-checked={on} onClick={() => onChange(o.value)}
            className={cx("ring-focus relative rounded-md font-medium transition-colors duration-150", size === "xs" ? "px-2 py-1 text-2xs" : "px-3 py-1.5 text-xs",
              on ? "text-ink" : "text-muted hover:text-ink")}>
            {on && <motion.span layoutId={`seg-${label}`} className="absolute inset-0 rounded-md bg-surface-2 shadow-sm" transition={{ type: "spring", stiffness: 500, damping: 38 }} />}
            <span className="relative">{o.label}</span>
          </button>
        );
      })}
    </div>
  );
}

export function Empty({ icon, title, children, action }: { icon?: ReactNode; title: string; children?: ReactNode; action?: ReactNode }) {
  return (
    <div className="flex flex-col items-center justify-center px-6 py-12 text-center">
      {icon && <div className="mb-3 grid h-12 w-12 place-items-center rounded-2xl border hairline bg-surface-2/60 text-accent">{icon}</div>}
      <div className="font-display text-base font-semibold">{title}</div>
      {children && <div className="mt-1 max-w-md text-sm text-muted">{children}</div>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}
