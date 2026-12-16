import { useEffect, useState } from "react";
import { Download, Loader2, X } from "lucide-react";
import { API_URL } from "../api";

// The browser can show PDFs itself; other files are previewed as their text
const isPdf = (filename) => filename.toLowerCase().endsWith(".pdf");

export default function FilePreview({ file, onClose }) {
  const contentUrl = `${API_URL}/api/library/files/${file.id}/content`;
  const pdf = isPdf(file.filename);
  const [text, setText] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    if (pdf) return;
    fetch(`${API_URL}/api/library/files/${file.id}/text`)
      .then(async (response) => {
        const data = await response.json();
        if (!response.ok) throw new Error(data.error || "Could not load the file");
        setText(data.text);
      })
      .catch((err) => setError(err.message));
  }, [file.id, pdf]);

  // Close with Escape
  useEffect(() => {
    const onKey = (e) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  return (
    <div
      onClick={onClose}
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 px-4 backdrop-blur-[2px]"
    >
      <div
        onClick={(e) => e.stopPropagation()}
        className="flex h-[90vh] w-full max-w-4xl flex-col rounded-2xl bg-white p-6 shadow-2xl"
      >
        <div className="mb-4 flex items-start justify-between gap-4">
          <div className="min-w-0">
            <h2 className="truncate text-lg font-semibold text-slate-900">
              {file.filename}
            </h2>
            <p className="mt-0.5 truncate text-sm text-slate-500">
              {[file.doc_type, file.sbb, file.format, file.theme]
                .filter(Boolean)
                .join(" · ")}
              {!pdf && " · text only, formatting not shown"}
            </p>
          </div>
          <div className="flex shrink-0 items-center gap-1">
            <a
              href={`${contentUrl}?download=1`}
              className="flex items-center gap-1.5 rounded-lg px-2.5 py-1 text-xs font-semibold text-teal-700 hover:bg-teal-50"
            >
              <Download size={14} /> Download
            </a>
            <button
              onClick={onClose}
              aria-label="Close"
              className="rounded-lg p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-600"
            >
              <X size={18} />
            </button>
          </div>
        </div>

        {pdf ? (
          <iframe
            src={contentUrl}
            title={file.filename}
            className="min-h-0 flex-1 rounded-lg border border-slate-200"
          />
        ) : error ? (
          <p className="py-16 text-center text-sm text-rose-600">{error}</p>
        ) : text === null ? (
          <div className="py-16 text-center">
            <Loader2 size={24} className="mx-auto animate-spin text-teal-600" />
          </div>
        ) : (
          <div className="min-h-0 flex-1 overflow-y-auto whitespace-pre-wrap rounded-lg border border-slate-200 bg-slate-50 p-5 text-sm leading-relaxed text-slate-800">
            {text.trim() || "No text found in this file."}
          </div>
        )}
      </div>
    </div>
  );
}
