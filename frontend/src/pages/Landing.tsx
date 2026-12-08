import { useRef } from "react";
import { motion, useMotionValueEvent, useScroll } from "framer-motion";
import { ArrowRight, BarChart3, Boxes, Brain, Lock, MessageSquareText, SearchCheck, ShieldCheck, Sparkles, Workflow } from "lucide-react";
import { Link, useNavigate } from "react-router-dom";
import { useAuth } from "../app/auth";
import { useEffects } from "../lib/effects";
import { LazyUniverse } from "../three/Lazy";
import { Btn, Logo } from "../ui/kit";

const HEADLINE = ["Your", "database", "speaks", "SQL.", "You", "don’t", "have", "to."];

const FEATURES = [
  { icon: MessageSquareText, title: "Plain English in, validated SQL out", body: "Ask a business question. An agent writes PostgreSQL, a policy validator checks it, and a read-only database role runs it." },
  { icon: SearchCheck, title: "It digs when results are empty", body: "Empty or suspicious result? The agent inspects the data: it searches values, profiles columns and retries with the real spelling." },
  { icon: ShieldCheck, title: "“No data” comes with proof", body: "It only says the answer isn't there after checking every filter against the database, and it shows you the evidence." },
  { icon: Boxes, title: "Your schema, in 3D", body: "Tables float as glass panels, foreign keys glow between them. Hover, select, fly the camera to any table." },
  { icon: BarChart3, title: "Charts that fit the data", body: "Chart types are chosen from the result's shape: bars, lines, heatmaps, scatter. Switch, export PNG or CSV." },
  { icon: Workflow, title: "Every step is visible", body: "The agent's stated reasoning streams live, along with each action, the SQL it ran and what came back." },
];

const STEPS = [
  { icon: Brain, label: "Understand intent", body: "Follow-ups are rewritten into complete questions." },
  { icon: Boxes, label: "Read the schema", body: "Tables, columns and relationships from the live database." },
  { icon: Sparkles, label: "Generate SQL", body: "One read-only SELECT, with stated assumptions." },
  { icon: Lock, label: "Validate & execute", body: "AST policy check, SELECT-only role, timeout, row cap." },
  { icon: BarChart3, label: "Explain the result", body: "Numbers checked against the data; chart chosen from its shape." },
];

function HeroFallback() {
  return (
    <div aria-hidden className="absolute inset-0 grid place-items-center">
      <div className="relative h-[420px] w-[420px] max-w-[90vw]">
        <div className="absolute inset-[22%] rounded-full bg-[radial-gradient(circle_at_40%_35%,#37D5F2_0%,#398BFF_35%,#1b2c63_65%,transparent_72%)] opacity-70 blur-[2px]" />
        {[0, 1, 2].map((i) => (
          <div key={i} className="absolute inset-0 rounded-full border border-accent/25" style={{ transform: `rotateX(70deg) rotateZ(${i * 60}deg) scale(${1 - i * 0.12})` }} />
        ))}
      </div>
    </div>
  );
}

export default function Landing() {
  const { me } = useAuth();
  const navigate = useNavigate();
  const { reduced, threeD } = useEffects();
  const scroll = useRef(0);
  const { scrollYProgress } = useScroll();
  useMotionValueEvent(scrollYProgress, "change", (v) => { scroll.current = v; });
  const start = () => navigate(me ? "/app/studio" : "/login", { state: { from: "/app/studio" } });
  const ease = [0.22, 1, 0.36, 1] as const;

  return (
    <div className="relative min-h-dvh overflow-x-hidden bg-bg text-ink">
      <div aria-hidden className="grid-bg pointer-events-none absolute inset-x-0 top-0 h-[110vh]" />
      {/* the 3D universe sits behind the hero and stays fixed while you scroll (camera dollies with scroll) */}
      <div className="pointer-events-auto fixed inset-0 z-0">
        {threeD ? <LazyUniverse scroll={scroll} reduced={reduced} fallback={<HeroFallback />} /> : <HeroFallback />}
        <div aria-hidden className="pointer-events-none absolute inset-0 bg-[radial-gradient(ellipse_at_center,transparent_35%,#080D18_85%)]" />
      </div>

      <header className="relative z-20 mx-auto flex h-20 max-w-7xl items-center gap-6 px-5 sm:px-8">
        <Logo />
        <nav className="ml-6 hidden items-center gap-6 text-sm text-muted md:flex" aria-label="Sections">
          <a href="#features" className="hover:text-ink">Features</a><a href="#how" className="hover:text-ink">How it works</a><a href="#safety" className="hover:text-ink">Safety</a>
        </nav>
        <div className="ml-auto flex items-center gap-2">
          {me ? <Btn variant="primary" size="sm" onClick={() => navigate("/app")} icon={<ArrowRight className="h-4 w-4" />}>Open workspace</Btn>
            : <><Link to="/login" className="px-3 text-sm text-muted hover:text-ink">Sign in</Link><Btn variant="primary" size="sm" onClick={start}>Start Exploring</Btn></>}
        </div>
      </header>

      <section className="pointer-events-none relative z-10 mx-auto flex min-h-[calc(100dvh-5rem)] max-w-7xl flex-col justify-center px-5 pb-24 sm:px-8">
        <motion.div initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.6, ease }}
          className="glass mb-6 inline-flex w-fit items-center gap-2 rounded-full px-3 py-1.5 text-xs text-muted">
          <span className="h-1.5 w-1.5 rounded-full bg-cyan" />AI data intelligence · read-only by design
        </motion.div>
        <h1 className="max-w-4xl font-display text-[clamp(2.4rem,6.4vw,5.2rem)] font-semibold leading-[1.02] tracking-[-0.03em]">
          {HEADLINE.map((w, i) => (
            <motion.span key={i} className={i >= 4 ? "text-gradient inline-block" : "inline-block"} initial={reduced ? false : { opacity: 0, y: 28, filter: "blur(8px)" }}
              animate={{ opacity: 1, y: 0, filter: "blur(0px)" }} transition={{ duration: 0.7, delay: 0.15 + i * 0.07, ease }}>
              {w}{i < HEADLINE.length - 1 && " "}
            </motion.span>
          ))}
        </h1>
        <motion.p initial={reduced ? false : { opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.7, delay: 0.8, ease }}
          className="mt-6 max-w-xl text-base leading-relaxed text-muted sm:text-lg">
          Transform natural language into intelligent SQL queries, explore your database visually, and uncover insights through AI.
        </motion.p>
        <motion.div initial={reduced ? false : { opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.7, delay: 0.95, ease }}
          className="pointer-events-auto mt-9 flex flex-wrap gap-3">
          <Btn variant="primary" onClick={start} icon={<Sparkles className="h-4 w-4" />} className="h-12 px-6 text-[15px]">Start Exploring</Btn>
          <Btn onClick={() => document.getElementById("features")?.scrollIntoView({ behavior: reduced ? "auto" : "smooth" })} className="h-12 px-6 text-[15px]">Explore Features</Btn>
        </motion.div>
        <div className="mt-14 flex flex-wrap gap-x-8 gap-y-3 text-xs text-faint">
          {["Validated, read-only SQL", "Empty results investigated, not guessed", "Runs on a local model"].map((t) => (
            <span key={t} className="flex items-center gap-2"><span className="h-1 w-1 rounded-full bg-accent" />{t}</span>
          ))}
        </div>
      </section>

      <div className="relative z-10 bg-gradient-to-b from-transparent via-bg/90 to-bg">
        <section id="features" className="mx-auto max-w-7xl px-5 py-24 sm:px-8">
          <div className="mb-12 max-w-2xl">
            <div className="text-2xs font-semibold uppercase tracking-[0.2em] text-cyan">Capabilities</div>
            <h2 className="mt-3 font-display text-3xl font-semibold tracking-tight sm:text-4xl">An analyst that checks its own work.</h2>
          </div>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {FEATURES.map((f, i) => (
              <motion.article key={f.title} initial={reduced ? false : { opacity: 0, y: 24 }} whileInView={{ opacity: 1, y: 0 }} viewport={{ once: true, margin: "-60px" }}
                transition={{ duration: 0.55, delay: (i % 3) * 0.08, ease }} whileHover={reduced ? undefined : { y: -4 }}
                className="glass group rounded-2xl p-6 transition-[border-color] duration-200 hover:border-accent/30">
                <span className="grid h-11 w-11 place-items-center rounded-xl bg-gradient-to-br from-accent/25 to-violet/20 text-cyan ring-1 ring-inset ring-white/5"><f.icon className="h-5 w-5" /></span>
                <h3 className="mt-5 font-display text-lg font-semibold tracking-tight">{f.title}</h3>
                <p className="mt-2 text-sm leading-relaxed text-muted">{f.body}</p>
              </motion.article>
            ))}
          </div>
        </section>

        <section id="how" className="mx-auto max-w-7xl px-5 py-20 sm:px-8">
          <div className="mb-12 max-w-2xl">
            <div className="text-2xs font-semibold uppercase tracking-[0.2em] text-cyan">How it works</div>
            <h2 className="mt-3 font-display text-3xl font-semibold tracking-tight sm:text-4xl">From question to verified answer.</h2>
          </div>
          <ol className="relative grid gap-4 md:grid-cols-5">
            <div aria-hidden className="absolute left-0 right-0 top-[38px] hidden h-px bg-gradient-to-r from-accent/0 via-accent/50 to-violet/0 md:block" />
            {STEPS.map((s, i) => (
              <motion.li key={s.label} initial={reduced ? false : { opacity: 0, y: 16 }} whileInView={{ opacity: 1, y: 0 }} viewport={{ once: true }}
                transition={{ duration: 0.5, delay: i * 0.09, ease }} className="relative">
                <span className="relative z-10 mx-auto grid h-[76px] w-[76px] place-items-center rounded-2xl border border-accent/30 bg-surface text-accent shadow-glow md:mx-0">
                  <s.icon className="h-6 w-6" />
                </span>
                <div className="mt-4 text-center md:text-left">
                  <div className="text-2xs font-semibold text-faint">0{i + 1}</div>
                  <div className="font-display font-semibold">{s.label}</div>
                  <p className="mt-1 text-sm text-muted">{s.body}</p>
                </div>
              </motion.li>
            ))}
          </ol>
        </section>

        <section id="safety" className="mx-auto max-w-7xl px-5 py-20 sm:px-8">
          <div className="glass grid gap-8 rounded-3xl p-8 md:grid-cols-[1.1fr_1fr] md:p-12">
            <div>
              <div className="text-2xs font-semibold uppercase tracking-[0.2em] text-cyan">Safety model</div>
              <h2 className="mt-3 font-display text-3xl font-semibold tracking-tight">Reads your data. Never changes it.</h2>
              <p className="mt-3 text-muted">Requests to change data are refused before the model sees them. Every query is checked by an AST policy validator and runs as a SELECT-only database role inside a read-only, time-boxed transaction.</p>
            </div>
            <ul className="space-y-3 text-sm">
              {["One read-only statement; no DDL, writes, COPY or SET anywhere", "Only the dataset's schema; no system catalogs or app tables", "Denied server functions (pg_sleep, pg_read_file, dblink…)", "Admin sign-in; no API key ever reaches the browser"].map((t) => (
                <li key={t} className="flex gap-3"><ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-ok" /><span className="text-muted">{t}</span></li>
              ))}
            </ul>
          </div>
        </section>

        <section className="mx-auto max-w-7xl px-5 pb-24 pt-8 text-center sm:px-8">
          <h2 className="font-display text-3xl font-semibold tracking-tight sm:text-4xl">Ask your first question.</h2>
          <div className="mt-8 flex justify-center"><Btn variant="primary" onClick={start} icon={<ArrowRight className="h-4 w-4" />} className="h-12 px-6">Start Exploring</Btn></div>
        </section>
        <footer className="border-t hairline">
          <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-4 px-5 py-8 text-xs text-faint sm:px-8">
            <Logo size={22} /><span>Dataset: UCI Online Retail (CC BY 4.0) · local model via Ollama</span>
          </div>
        </footer>
      </div>
    </div>
  );
}
