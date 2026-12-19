import { MODEL_ESSAY_MAX, validMark } from "../options";

const FIELD =
  "w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm text-slate-800";

/*
 * Content and Language mark fields for a model essay.
 * marks is { Content: "8", Language: "16" } (strings, as typed).
 */
export default function ModelEssayMarksInput({ marks, onChange }) {
  return (
    <div>
      <label className="mb-1.5 block text-xs font-semibold text-slate-700">
        Teacher's marks
      </label>
      <div className="grid grid-cols-2 gap-3">
        {Object.entries(MODEL_ESSAY_MAX).map(([criterion, max]) => {
          const value = marks[criterion] ?? "";
          const invalid = value !== "" && !validMark(value, max);
          return (
            <div key={criterion}>
              <div className="flex items-center gap-2">
                <input
                  type="number"
                  min={0}
                  max={max}
                  value={value}
                  onChange={(e) => onChange({ ...marks, [criterion]: e.target.value })}
                  aria-label={`${criterion} mark`}
                  className={`${FIELD} ${invalid ? "border-rose-300" : ""}`}
                />
                <span className="shrink-0 text-sm text-slate-500">/ {max}</span>
              </div>
              <p className={`mt-1 text-xs ${invalid ? "text-rose-600" : "text-slate-500"}`}>
                {criterion}
                {invalid && ` must be 0 to ${max}`}
              </p>
            </div>
          );
        })}
      </div>
      <p className="mt-1.5 text-xs text-slate-500">
        Marking uses these to tell strong essays from weak ones. Upload a mix of
        high, middle and low scoring essays.
      </p>
    </div>
  );
}
