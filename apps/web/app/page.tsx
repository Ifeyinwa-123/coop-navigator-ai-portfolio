import Health from "./health";

const steps = [
  ["01", "Find your fit", "Compare your résumé with a posting. See which qualifications you can demonstrate and where a stronger example would help."],
  ["02", "Practice for the role", "Prepare for technical and behavioural questions tied to the skills in the job description."],
  ["03", "Choose your next step", "Keep track of deadlines and interviews so you know which application needs attention first."],
];

export default function Home() {
  return (
    <div className="mx-auto max-w-6xl px-6 sm:px-10">
      <header className="flex flex-wrap items-center justify-between gap-4 border-b border-line py-6">
        <div className="flex items-center gap-3 text-lg font-bold tracking-tight">
          <svg aria-hidden="true" viewBox="0 0 40 40" className="size-9">
            <rect width="40" height="40" rx="11" fill="var(--navy)" />
            <path d="M8 31 16 15 32 8 24 24Z" fill="var(--sky)" />
            <circle cx="20" cy="20" r="3" fill="var(--ink)" />
          </svg>
          Co-op Navigator AI
        </div>
        <div className="flex flex-wrap items-center gap-5">
          <Health />
          <a className="rounded-full bg-royal shadow-sm px-5 py-2 font-semibold text-white hover:bg-navy" href="/dashboard">My applications</a>
        </div>
      </header>
      <main>
        <section className="grid items-center gap-10 py-14 md:grid-cols-[1.4fr_1fr] md:py-24">
          <div>
            <p className="mb-6 text-xs font-bold uppercase tracking-[0.15em] text-royal">
              University co-ops & internships
            </p>
            <h1 className="max-w-2xl text-5xl leading-[1.04] font-bold tracking-[-0.055em] sm:text-7xl">
              From job posting to <span className="text-royal">interview day.</span>
            </h1>
            <p className="mt-6 max-w-lg text-lg leading-8 text-muted">
              We’re building a workspace for students to tailor their résumé,
              practice for interviews and keep applications on track.
            </p>
            <a href="#roadmap" className="mt-8 inline-flex items-center gap-4 rounded-full bg-royal shadow-sm px-6 py-3 font-semibold text-white hover:bg-navy">
              Explore the roadmap <span aria-hidden="true">↓</span>
            </a>
          </div>
          <svg aria-hidden="true" viewBox="0 0 400 350" className="mx-auto w-full max-w-md rounded-[2rem] banner">
            <defs>
              <pattern id="grid" width="24" height="24" patternUnits="userSpaceOnUse">
                <circle cx="12" cy="12" r="1" fill="var(--sky)" opacity=".4" />
              </pattern>
            </defs>
            <rect width="400" height="350" fill="url(#grid)" />
            <g fill="none" stroke="var(--sky)" strokeWidth="1.2" opacity=".35">
              {[55, 85, 115, 145].map((r) => <circle key={r} cx="200" cy="175" r={r} />)}
              <path d="M200 15v320M40 175h320" />
            </g>
            <path d="M42 295C140 305 92 211 175 230S310 255 319 62" fill="none" stroke="var(--sky)" strokeWidth="3" strokeDasharray="6 7" />
            <circle cx="42" cy="295" r="7" fill="var(--sky)" />
            <circle cx="319" cy="62" r="14" fill="var(--ink)" stroke="var(--sky)" strokeWidth="3" />
            <circle cx="319" cy="62" r="5" fill="var(--sky)" />
            <path d="m118 257 55-109 109-55-55 109Z" fill="var(--surface)" />
            <path d="m173 148 109-55-55 109Z" fill="var(--sky)" />
            <circle cx="200" cy="175" r="13" fill="var(--ink)" />
          </svg>
        </section>
        <section id="roadmap" className="border-t border-line py-10">
          <h2 className="text-2xl font-semibold tracking-tight">What’s coming</h2>
          <div className="mt-7 grid gap-5 md:grid-cols-3">
            {steps.map(([number, title, description]) => (
              <article key={number} className="rounded-2xl border border-line bg-white p-6 shadow-panel">
                <span className="font-mono text-sm font-semibold text-royal">{number}</span>
                <h3 className="mt-3 text-xl font-semibold">{title}</h3>
                <p className="mt-2 leading-7 text-muted">{description}</p>
              </article>
            ))}
          </div>
        </section>
      </main>
    </div>
  );
}
