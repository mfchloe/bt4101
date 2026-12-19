import os
import uuid

from flask import Blueprint, request, send_file
from werkzeug.utils import secure_filename

from config import (DOC_TYPES, EMBEDDED_DOC_TYPES, FORMATS, MODEL_ESSAY_MAX, SBB_LEVELS,
                    THEMES, UPLOAD_DIR)
from db import get_conn
from services import vector_store
from services.extract import ALLOWED_EXTENSIONS, chunk_text, extract_text
from services.rubric import extract_rubric_bands, validate_bands

library_bp = Blueprint("library", __name__, url_prefix="/api/library")


def parse_marks(form):
    """Read a model essay's Content and Language marks; returns (content, language)
    or raises ValueError with a message for the teacher."""
    marks = []
    for criterion, max_mark in MODEL_ESSAY_MAX.items():
        value = str(form.get(f"{criterion.lower()}Mark", "")).strip()
        try:
            mark = int(value)
        except ValueError:
            raise ValueError(f"Enter the model essay's {criterion} mark (0 to {max_mark})")
        if not 0 <= mark <= max_mark:
            raise ValueError(f"{criterion} mark must be between 0 and {max_mark}")
        marks.append(mark)
    return tuple(marks)


# POST /api/library/upload - upload a file, extract text, chunk it, and embed it
@library_bp.route("/upload", methods=["POST"])
def upload_file():
    file = request.files.get("file")
    doc_type = request.form.get("docType", "")
    sbb = request.form.get("sbb", "")
    theme = request.form.get("theme", "").strip()
    format = request.form.get("format", "").strip()

    if not file or not file.filename:
        return {"error": "No file provided"}, 400
    if doc_type not in DOC_TYPES:
        return {"error": "Invalid document type"}, 400
    if sbb not in SBB_LEVELS:
        return {"error": "Invalid SBB level"}, 400
    if theme not in THEMES:
        return {"error": "Invalid theme"}, 400
    if format not in FORMATS:
        return {"error": "Invalid format"}, 400

    ext = os.path.splitext(file.filename)[1].lower()
    if ext not in ALLOWED_EXTENSIONS:
        return {"error": f"Unsupported file type: {ext}"}, 400

    content_mark = language_mark = None
    if doc_type == "Model essay":
        try:
            content_mark, language_mark = parse_marks(request.form)
        except ValueError as e:
            return {"error": str(e)}, 400

    # 1. Save the original file to disk (uuid prefix avoids name clashes).
    # The extension is added back separately because secure_filename strips
    # non-ASCII names, e.g. "作文.docx" becomes "docx".
    stem = secure_filename(os.path.splitext(file.filename)[0]) or "file"
    stored_path = os.path.join(UPLOAD_DIR, f"{uuid.uuid4().hex}_{stem}{ext}")
    file.save(stored_path)

    # 2. Extract text and split it into chunks
    try:
        chunks = chunk_text(extract_text(stored_path))
    except Exception as e:
        os.remove(stored_path)
        return {"error": f"Could not read file: {e}"}, 400
    if not chunks:
        os.remove(stored_path)
        return {"error": "No text found in file (scanned PDFs are not supported yet)"}, 400

    # 3. Record the file in SQLite (num_chunks = chunks in the vector store)
    embed = doc_type in EMBEDDED_DOC_TYPES
    num_chunks = len(chunks) if embed else 0
    with get_conn() as conn:
        cur = conn.execute(
            """INSERT INTO library_files
               (filename, stored_path, doc_type, sbb, theme, format, num_chunks,
                content_mark, language_mark)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (file.filename, stored_path, doc_type, sbb, theme, format, num_chunks,
             content_mark, language_mark),
        )
        file_id = cur.lastrowid

    # 4. Embed the chunks into the vector store (lesson notes and model essays only)
    if embed:
        try:
            vector_store.add_chunks(file_id, chunks, doc_type, sbb, theme, format)
        except Exception as e:
            with get_conn() as conn:
                conn.execute("DELETE FROM library_files WHERE id = ?", (file_id,))
            os.remove(stored_path)
            return {"error": f"Embedding failed: {e}"}, 500

    return {"id": file_id, "filename": file.filename, "num_chunks": num_chunks}, 201


# GET /api/library/files - list all uploaded files
@library_bp.route("/files")
def list_files():
    with get_conn() as conn:
        rows = conn.execute(
            """SELECT id, filename, doc_type, sbb, theme, format, num_chunks, uploaded_at,
                      content_mark, language_mark
               FROM library_files ORDER BY uploaded_at DESC"""
        ).fetchall()
    return {"files": [dict(row) for row in rows]}

def _stored_file(file_id):
    """The library row for a file, or None if it or its stored copy is gone."""
    with get_conn() as conn:
        row = conn.execute(
            "SELECT filename, stored_path FROM library_files WHERE id = ?", (file_id,)
        ).fetchone()
    if row is None or not os.path.exists(row["stored_path"]):
        return None
    return row


# GET /api/library/files/<file_id>/content - the original file, for preview
# (shown in the browser) or download (?download=1)
@library_bp.route("/files/<int:file_id>/content")
def file_content(file_id):
    row = _stored_file(file_id)
    if row is None:
        return {"error": "File not found"}, 404
    return send_file(
        row["stored_path"],
        as_attachment=request.args.get("download") == "1",
        download_name=row["filename"],
    )


# GET /api/library/files/<file_id>/text - the file's text, to preview files the
# browser can't show itself (Word, PowerPoint)
@library_bp.route("/files/<int:file_id>/text")
def file_text(file_id):
    row = _stored_file(file_id)
    if row is None:
        return {"error": "File not found"}, 404
    try:
        return {"text": extract_text(row["stored_path"])}
    except Exception as e:
        return {"error": f"Could not read file: {e}"}, 500


# PUT /api/library/files/<file_id>/marks - set a model essay's marks
@library_bp.route("/files/<int:file_id>/marks", methods=["PUT"])
def save_marks(file_id):
    try:
        content_mark, language_mark = parse_marks(request.get_json(silent=True) or {})
    except ValueError as e:
        return {"error": str(e)}, 400
    with get_conn() as conn:
        cur = conn.execute(
            """UPDATE library_files SET content_mark = ?, language_mark = ?
               WHERE id = ? AND doc_type = 'Model essay'""",
            (content_mark, language_mark, file_id),
        )
    if cur.rowcount == 0:
        return {"error": "Model essay not found"}, 404
    return {"id": file_id, "content_mark": content_mark, "language_mark": language_mark}


# DELETE /api/library/files/<file_id> - delete a file and its chunks
@library_bp.route("/files/<int:file_id>", methods=["DELETE"])
def delete_file(file_id):
    with get_conn() as conn:
        row = conn.execute(
            "SELECT stored_path FROM library_files WHERE id = ?", (file_id,)
        ).fetchone()
        if row is None:
            return {"error": "File not found"}, 404
        # Marked essays point to their rubric, so a rubric in use can't be removed
        in_use = conn.execute(
            "SELECT COUNT(*) FROM assignments WHERE rubric_file_id = ?", (file_id,)
        ).fetchone()[0]
        if in_use:
            return {
                "error": f"This rubric was used to mark {in_use} essay batch"
                f"{'es' if in_use != 1 else ''}, so it can't be deleted."
            }, 409
        conn.execute("DELETE FROM library_files WHERE id = ?", (file_id,))
        conn.execute("DELETE FROM rubric_bands WHERE file_id = ?", (file_id,))

    vector_store.delete_chunks(file_id)
    if os.path.exists(row["stored_path"]):
        os.remove(row["stored_path"])
    return {"deleted": file_id}


# POST /api/library/files/<file_id>/rubric/extract - AI draft of the rubric bands (not saved)
@library_bp.route("/files/<int:file_id>/rubric/extract", methods=["POST"])
def extract_rubric(file_id):
    with get_conn() as conn:
        row = conn.execute(
            "SELECT stored_path FROM library_files WHERE id = ?", (file_id,)
        ).fetchone()
    if row is None:
        return {"error": "File not found"}, 404

    try:
        bands = extract_rubric_bands(extract_text(row["stored_path"]))
    except Exception as e:
        return {"error": f"Could not extract rubric: {e}"}, 500
    return {"bands": bands}


# GET /api/library/files/<file_id>/rubric - saved rubric bands
@library_bp.route("/files/<int:file_id>/rubric")
def get_rubric(file_id):
    with get_conn() as conn:
        rows = conn.execute(
            """SELECT criterion, band, min_mark, max_mark, descriptor
               FROM rubric_bands WHERE file_id = ? ORDER BY id""",
            (file_id,),
        ).fetchall()
    return {"bands": [dict(row) for row in rows]}


# PUT /api/library/files/<file_id>/rubric - save the teacher-reviewed bands
@library_bp.route("/files/<int:file_id>/rubric", methods=["PUT"])
def save_rubric(file_id):
    try:
        bands = [
            (
                file_id,
                b["criterion"].strip(),
                int(b["band"]),
                int(b["min_mark"]),
                int(b["max_mark"]),
                b.get("descriptor", "").strip(),
            )
            for b in request.json["bands"]
        ]
    except (KeyError, TypeError, ValueError):
        return {"error": "Each band needs a criterion, band, min_mark and max_mark"}, 400

    error = validate_bands(bands)
    if error:
        return {"error": error}, 400

    with get_conn() as conn:
        if conn.execute(
            "SELECT 1 FROM library_files WHERE id = ? AND doc_type = 'Rubric'", (file_id,)
        ).fetchone() is None:
            return {"error": "Rubric file not found"}, 404
        # Replace all bands for this file with the reviewed ones
        conn.execute("DELETE FROM rubric_bands WHERE file_id = ?", (file_id,))
        conn.executemany(
            """INSERT INTO rubric_bands
               (file_id, criterion, band, min_mark, max_mark, descriptor)
               VALUES (?, ?, ?, ?, ?, ?)""",
            bands,
        )
    return {"saved": len(bands)}
