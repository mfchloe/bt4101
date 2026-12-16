import { useEffect, useMemo, useRef, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { AlertTriangle, ArrowUp, BarChart3, Loader2, Sparkles } from "lucide-react";
import { API_URL } from "../api";
import { AT_RISK_MAX, SBB_LEVELS } from "../options";

const C = {
  accent: "var(--color-teal-600)",
  warning: "var(--color-amber-400)",
  grid: "var(--color-slate-200)",
  axis: "var(--color-slate-500)",
};

const FILTER =
  "min-w-0 max-w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm text-slate-700";

const SUGGESTIONS = [
  "Who scored the lowest?",
  "Which criterion is the class weakest in?",
  "Who struggles with grammar?",
  "Who improved the most?",
];

// The essay question as the batch's title, shortened to fit the filter; batches
// marked without a question fall back to their format and theme
const essayTitle = (a) => {
  const title = a.question.trim() || `${a.format} essay on ${a.theme}`;
  return title.length > 60 ? `${title.slice(0, 57).trimEnd()}…` : title;
};

const mean = (xs) => (xs.length ? xs.reduce((s, x) => s + x, 0) / xs.length : 0);
const round1 = (x) => Math.round(x * 10) / 10;

function StatTile({ label, value, max, warn }) {
  return (
    <div className="rounded-xl border border-slate-200 bg-white px-5 py-4">
      <p className="text-sm font-medium text-slate-500">{label}</p>
      <p className="mt-1 flex items-baseline gap-1.5">
        <span className="text-3xl font-semibold tracking-tight text-slate-900">{value}</span>
        {max && <span className="text-sm text-slate-400">/ {max}</span>}
        {warn && (
          <span className="ml-1 flex items-center gap-1 self-center rounded-full bg-amber-50 px-2 py-0.5 text-xs font-semibold text-amber-700">
            <AlertTriangle size={12} />
            {warn}
          </span>
        )}
      </p>
    </div>
  );
}

function Answer({ message }) {
  if (message.pending) {
    return (
      <p className="flex items-center gap-2 self-start rounded-2xl rounded-bl-md bg-slate-100 px-3.5 py-2 text-sm text-slate-500">
        <Loader2 size={14} className="animate-spin text-teal-600" />
        Looking at the marks…
      </p>
    );
  }
  if (message.error) {
    return (
      <p className="max-w-[85%] self-start rounded-2xl rounded-bl-md bg-rose-50 px-3.5 py-2 text-sm text-rose-700">
        {message.error}
      </p>
    );
  }
  return (
    <div className="max-w-[90%] self-start rounded-2xl rounded-bl-md bg-slate-100 px-3.5 py-2 text-sm text-slate-700">
      <p className="flex items-start gap-2">
        <Sparkles size={14} className="mt-0.5 shrink-0 text-teal-600" />
        {message.answer}
      </p>
      {message.rows.length > 0 && (
        <ul className="mt-2 divide-y divide-slate-200 border-t border-slate-200">
          {message.rows.map((row, i) => (
            <li key={i} className="flex items-baseline justify-between gap-3 py-1.5">
              <span className="min-w-0 text-slate-600">{row.label}</span>
              <span className="shrink-0 font-semibold tabular-nums text-slate-900">
                {row.value}
              </span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

export default function Analytics() {
  const [data, setData] = useState(null); // { assignments, essays } of accepted essays
  const [loadError, setLoadError] = useState("");
  const [band, setBand] = useState("all");
  const [assignment, setAssignment] = useState("all");
  const [question, setQuestion] = useState("");
  const [messages, setMessages] = useState([]);
  const chatEnd = useRef(null);

  useEffect(() => {
    fetch(`${API_URL}/api/analytics/overview`)
      .then((response) => response.json())
      .then(setData)
      .catch((error) => {
        console.error("Could not load analytics:", error);
        setLoadError("Could not load the marks. Check that the backend is running.");
      });
  }, []);

  useEffect(() => {
    chatEnd.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages]);

  const assignments = useMemo(
    () => (data?.assignments ?? []).filter((a) => band === "all" || a.sbb === band),
    [data, band],
  );

  const essays = useMemo(
    () =>
      (data?.essays ?? []).filter(
        (e) =>
          (band === "all" || e.sbb === band) &&
          (assignment === "all" || e.assignmentId === Number(assignment)),
      ),
    [data, band, assignment],
  );

  const maxTotal = essays.length ? Math.max(...essays.map((e) => e.maxTotal)) : 30;

  // Average for each rubric criterion, in rubric order
  const criteria = useMemo(() => {
    const byName = new Map();
    essays.forEach((e) =>
      e.criteria.forEach((c) => {
        if (!byName.has(c.name)) byName.set(c.name, { name: c.name, max: c.max, scores: [] });
        byName.get(c.name).scores.push(c.score);
      }),
    );
    return [...byName.values()].map((c) => ({ ...c, average: round1(mean(c.scores)) }));
  }, [essays]);

  // One row per student (averaged when looking at several essays), lowest first
  const students = useMemo(() => {
    const byStudent = new Map();
    essays.forEach((e) => {
      if (!byStudent.has(e.studentId)) byStudent.set(e.studentId, []);
      byStudent.get(e.studentId).push(e);
    });
    return [...byStudent.values()]
      .map((list) => ({
        id: list[0].studentId,
        name: list[0].student,
        total: round1(mean(list.map((e) => e.total))),
        issue: list.at(-1).weaknesses[0] ?? "No weaknesses tagged",
      }))
      .sort((a, b) => a.total - b.total);
  }, [essays]);

  const atRisk = students.filter((s) => s.total <= AT_RISK_MAX);

  const weaknesses = useMemo(() => {
    const counts = new Map();
    essays.forEach((e) => e.weaknesses.forEach((t) => counts.set(t, (counts.get(t) ?? 0) + 1)));
    return [...counts.entries()]
      .map(([tag, count]) => ({ tag, count }))
      .sort((a, b) => b.count - a.count)
      .slice(0, 5);
  }, [essays]);

  // Number of essays in each tenth of the total (0–2, 3–5, … 27–30 out of 30)
  const step = Math.max(1, Math.floor(maxTotal / 10));
  const bins = Array.from({ length: 10 }, (_, i) => {
    const lo = i * step;
    const hi = i === 9 ? maxTotal : lo + step - 1;
    return {
      range: `${lo}–${hi}`,
      count: essays.filter((e) => e.total >= lo && e.total <= hi).length,
      atRisk: hi <= AT_RISK_MAX,
    };
  });

  const pending = messages.at(-1)?.pending;

  const ask = async (text) => {
    const q = text.trim();
    if (!q || pending) return;
    setQuestion("");
    setMessages((list) => [...list, { question: q, pending: true }]);
    const finish = (reply) =>
      setMessages((list) => [...list.slice(0, -1), { question: q, ...reply }]);
    try {
      const response = await fetch(`${API_URL}/api/analytics/ask`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          question: q,
          band: band === "all" ? "" : band,
          assignmentId: assignment === "all" ? null : Number(assignment),
        }),
      });
      const reply = await response.json();
      if (!response.ok) throw new Error(reply.error || "Could not answer the question");
      finish(reply);
    } catch (err) {
      finish({ error: err.message });
    }
  };

  const noEssays = data && data.essays.length === 0;

  return (
    <div className="flex min-h-0 flex-1 flex-col gap-5 px-6 py-6 lg:flex-row">
      {/* LEFT: RESULTS */}
      <div className="flex min-h-0 min-w-0 flex-1 flex-col gap-4">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
              Performance analytics
            </h1>
            <p className="mt-1 text-sm text-slate-500">
              {data
                ? `${essays.length} accepted essay${essays.length === 1 ? "" : "s"} · ${students.length} student${students.length === 1 ? "" : "s"}`
                : "From the essays you have accepted in Essay marking"}
            </p>
          </div>
          {data && !noEssays && (
            <div className="flex flex-wrap gap-2">
              <select
                value={band}
                onChange={(e) => {
                  setBand(e.target.value);
                  setAssignment("all");
                }}
                aria-label="Level"
                className={FILTER}
              >
                <option value="all">All levels</option>
                {SBB_LEVELS.map((level) => (
                  <option key={level} value={level}>
                    {level}
                  </option>
                ))}
              </select>
              <select
                value={assignment}
                onChange={(e) => setAssignment(e.target.value)}
                aria-label="Essays to include"
                className={FILTER}
              >
                <option value="all">All essays</option>
                {[...assignments].reverse().map((a) => (
                  <option key={a.id} value={a.id} title={a.question}>
                    {essayTitle(a)} ({a.date})
                  </option>
                ))}
              </select>
            </div>
          )}
        </div>

        {!data || noEssays ? (
          <div className="flex flex-1 flex-col items-center justify-center rounded-xl border border-slate-200 bg-white px-6 py-16 text-center">
            {loadError ? (
              <p className="text-sm text-rose-700">{loadError}</p>
            ) : !data ? (
              <Loader2 size={24} className="animate-spin text-teal-600" />
            ) : (
              <>
                <BarChart3 size={28} className="text-slate-300" />
                <p className="mt-3 text-sm font-semibold text-slate-800">No marked essays yet</p>
                <p className="mt-1 max-w-sm text-sm text-slate-500">
                  Accept essays in Essay marking and their marks will appear here.
                </p>
              </>
            )}
          </div>
        ) : essays.length === 0 ? (
          <div className="flex flex-1 items-center justify-center rounded-xl border border-slate-200 bg-white px-6 py-16 text-center text-sm text-slate-500">
            No accepted essays for this level yet.
          </div>
        ) : (
          <>
            <div className="grid grid-cols-2 gap-4 xl:grid-cols-4">
              <StatTile
                label="Class average"
                value={round1(mean(essays.map((e) => e.total)))}
                max={maxTotal}
              />
              {criteria.map((c) => (
                <StatTile key={c.name} label={c.name} value={c.average} max={c.max} />
              ))}
              <StatTile
                label="At-risk students"
                value={atRisk.length}
                warn={atRisk.length ? `${AT_RISK_MAX} and below` : null}
              />
            </div>

            <div className="grid min-h-0 flex-1 gap-4 xl:grid-cols-5">
              {/* SCORE DISTRIBUTION */}
              <section className="flex min-h-75 flex-col rounded-xl border border-slate-200 bg-white p-5 xl:col-span-3">
                <h2 className="text-base font-semibold text-slate-900">Score distribution</h2>
                <p className="mt-0.5 text-sm text-slate-500">
                  Essays by total mark out of {maxTotal}
                </p>
                <div className="mt-4 min-h-0 flex-1">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={bins} margin={{ top: 4, right: 4, left: -20, bottom: 0 }}>
                      <CartesianGrid vertical={false} stroke={C.grid} />
                      <XAxis
                        dataKey="range"
                        interval={0}
                        tick={{ fill: C.axis, fontSize: 11 }}
                        tickLine={false}
                        axisLine={{ stroke: C.grid }}
                      />
                      <YAxis
                        allowDecimals={false}
                        tick={{ fill: C.axis, fontSize: 11 }}
                        tickLine={false}
                        axisLine={false}
                      />
                      <Tooltip
                        cursor={{ fill: "var(--color-slate-100)" }}
                        content={({ active, payload }) =>
                          active && payload?.length ? (
                            <div className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs shadow-lg">
                              <p className="font-semibold text-slate-900">
                                {payload[0].payload.range} marks
                              </p>
                              <p className="text-slate-600">{payload[0].value} essays</p>
                            </div>
                          ) : null
                        }
                      />
                      <Bar
                        dataKey="count"
                        maxBarSize={24}
                        radius={[4, 4, 0, 0]}
                        isAnimationActive={false}
                      >
                        {bins.map((b) => (
                          <Cell key={b.range} fill={b.atRisk ? C.warning : C.accent} />
                        ))}
                      </Bar>
                    </BarChart>
                  </ResponsiveContainer>
                </div>
                <p className="mt-2 flex items-center gap-1.5 text-xs text-slate-500">
                  <span className="h-2.5 w-2.5 rounded-sm" style={{ background: C.warning }} />
                  <AlertTriangle size={12} className="text-amber-600" />
                  At risk: {AT_RISK_MAX} / {maxTotal} and below
                </p>
              </section>

              <div className="flex min-h-0 flex-col gap-4 xl:col-span-2">
                {/* LOWEST TOTALS */}
                <section className="flex min-h-50 flex-1 flex-col rounded-xl border border-slate-200 bg-white">
                  <div className="px-5 pb-2 pt-5">
                    <h2 className="text-base font-semibold text-slate-900">Lowest totals</h2>
                    <p className="mt-0.5 text-sm text-slate-500">Students who may need support</p>
                  </div>
                  <ul className="min-h-0 flex-1 divide-y divide-slate-100 overflow-y-auto">
                    {students.slice(0, 8).map((s) => (
                      <li key={s.id} className="flex items-center gap-3 px-5 py-2.5">
                        <div className="min-w-0 flex-1">
                          <p className="truncate text-sm font-medium text-slate-800">{s.name}</p>
                          <p className="truncate text-xs text-slate-500">{s.issue}</p>
                        </div>
                        {s.total <= AT_RISK_MAX && (
                          <AlertTriangle
                            size={14}
                            className="shrink-0 text-amber-600"
                            aria-label="At risk"
                          />
                        )}
                        <span className="text-sm font-semibold tabular-nums text-slate-900">
                          {s.total}
                        </span>
                      </li>
                    ))}
                  </ul>
                </section>

                {/* COMMON WEAKNESSES */}
                <section className="rounded-xl border border-slate-200 bg-white p-5">
                  <h2 className="text-base font-semibold text-slate-900">Common weaknesses</h2>
                  <p className="mt-0.5 text-sm text-slate-500">Essays tagged with each weakness</p>
                  {weaknesses.length === 0 ? (
                    <p className="mt-3 text-sm text-slate-500">No weaknesses tagged yet.</p>
                  ) : (
                    <ul className="mt-3 flex flex-col gap-2">
                      {weaknesses.map((w) => (
                        <li key={w.tag} className="flex items-center gap-3 text-sm">
                          <span className="w-36 shrink-0 truncate text-slate-700">{w.tag}</span>
                          <span className="h-2 min-w-0 flex-1 rounded-full bg-slate-100">
                            <span
                              className="block h-2 rounded-full bg-teal-600"
                              style={{ width: `${(100 * w.count) / essays.length}%` }}
                            />
                          </span>
                          <span className="w-12 shrink-0 text-right text-xs tabular-nums text-slate-500">
                            {w.count} of {essays.length}
                          </span>
                        </li>
                      ))}
                    </ul>
                  )}
                </section>
              </div>
            </div>
          </>
        )}
      </div>

      {/* RIGHT: ASK ABOUT YOUR CLASS */}
      <aside className="flex min-h-105 w-full shrink-0 flex-col rounded-xl border border-slate-200 bg-white lg:min-h-0 lg:w-96">
        <div className="border-b border-slate-100 px-5 py-4">
          <h2 className="text-base font-semibold text-slate-900">Ask about your class</h2>
          <p className="mt-0.5 text-sm text-slate-500">
            Answered from your marking records, using the filters on the left
          </p>
        </div>

        <div className="min-h-0 flex-1 overflow-y-auto px-5 py-4">
          {messages.length === 0 ? (
            <div className="flex h-full flex-col justify-end">
              <p className="mb-2 text-xs font-semibold text-slate-500">Try asking</p>
              <div className="flex flex-col items-start gap-2">
                {SUGGESTIONS.map((s) => (
                  <button
                    key={s}
                    onClick={() => ask(s)}
                    disabled={noEssays}
                    className="rounded-xl border border-slate-200 px-3 py-2 text-left text-sm text-slate-700 hover:border-teal-300 hover:bg-teal-50 disabled:opacity-50"
                  >
                    {s}
                  </button>
                ))}
              </div>
            </div>
          ) : (
            <div className="flex flex-col gap-3">
              {messages.map((m, i) => (
                <div key={i} className="flex flex-col gap-2">
                  <p className="max-w-[85%] self-end rounded-2xl rounded-br-md bg-teal-600 px-3.5 py-2 text-sm text-white">
                    {m.question}
                  </p>
                  <Answer message={m} />
                </div>
              ))}
              <div ref={chatEnd} />
            </div>
          )}
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            ask(question);
          }}
          className="flex gap-2 border-t border-slate-100 p-3"
        >
          <input
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            placeholder="Ask a question…"
            className="min-w-0 flex-1 rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm"
          />
          <button
            type="submit"
            disabled={!question.trim() || pending}
            aria-label="Ask"
            className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-teal-600 text-white hover:bg-teal-700 disabled:opacity-40"
          >
            <ArrowUp size={16} />
          </button>
        </form>
      </aside>
    </div>
  );
}
