import { useState } from "react";
import { Loader2, X } from "lucide-react";
import { API_URL } from "../api";
import { validMarks } from "../options";
import ModelEssayMarksInput from "./ModelEssayMarksInput";

// Add or change the teacher's marks for a model essay already in the library
export default function ModelEssayMarksModal({ file, onClose, onSaved }) {
  const [marks, setMarks] = useState({
    Content: file.content_mark ?? "",
    Language: file.language_mark ?? "",
  });
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  const save = async () => {
    setSaving(true);
    setError("");
    try {
      const response = await fetch(`${API_URL}/api/library/files/${file.id}/marks`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ contentMark: marks.Content, languageMark: marks.Language }),
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || "Could not save the marks");
      onSaved();
      onClose();
    } catch (err) {
      setError(err.message);
      setSaving(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 px-4 backdrop-blur-[2px]">
      <div className="w-full max-w-md rounded-2xl bg-white p-6 shadow-2xl">
        <div className="mb-5 flex items-start justify-between gap-4">
          <div className="min-w-0">
            <h2 className="text-lg font-semibold text-slate-900">Model essay marks</h2>
            <p className="mt-0.5 truncate text-sm text-slate-500">{file.filename}</p>
          </div>
          <button
            onClick={onClose}
            aria-label="Close"
            className="rounded-lg p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-600"
          >
            <X size={18} />
          </button>
        </div>

        <ModelEssayMarksInput marks={marks} onChange={setMarks} />
        {error && <p className="mt-3 text-sm text-rose-600">{error}</p>}

        <div className="mt-6 flex justify-end gap-2">
          <button
            onClick={onClose}
            className="rounded-lg px-4 py-2 text-sm font-semibold text-slate-600 hover:bg-slate-100"
          >
            Cancel
          </button>
          <button
            onClick={save}
            disabled={!validMarks(marks) || saving}
            className="flex items-center gap-2 rounded-lg bg-teal-600 px-4 py-2 text-sm font-semibold text-white shadow-sm hover:bg-teal-700 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {saving && <Loader2 size={14} className="animate-spin" />}
            Save marks
          </button>
        </div>
      </div>
    </div>
  );
}
