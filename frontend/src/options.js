// Fixed options for library files. Keep in sync with SBB_LEVELS, THEMES and
// FORMATS in backend/config.py.
export const SBB_LEVELS = ["G1", "G2", "G3"];

export const THEMES = [
  "Technology",
  "Environment",
  "Identity",
  "Society",
  "Education",
  "Relationships",
  "Others",
];

export const FORMATS = [
  "Narrative",
  "Personal Recount",
  "Descriptive",
  "Reflective",
  "Argumentative",
  "Discursive",
  "Hybrid",
];

// Essays with a total at or below this mark (out of 30) are flagged as at risk,
// on both the essay marking and analytics pages. Keep in sync with AT_RISK_MAX
// in backend/config.py.
export const AT_RISK_MAX = 17;

// Marking method used unless the teacher changes it under "Marking method".
// Keep in sync with DEFAULT_USE_CHECKLIST / DEFAULT_USE_MODEL_ESSAYS in
// backend/config.py, and set both to the best condition after the experiment.
export const MARKING_DEFAULTS = { useChecklist: true, useModelEssays: true };

// Maximum mark per criterion for a model essay's marks. Keep in sync with
// MODEL_ESSAY_MAX in backend/config.py.
export const MODEL_ESSAY_MAX = { Content: 10, Language: 20 };

// "Content 8/10 · Language 16/20" for a model essay, or null without marks
export const modelEssayMarks = (content, language) =>
  content == null || language == null
    ? null
    : `Content ${content}/${MODEL_ESSAY_MAX.Content} · Language ${language}/${MODEL_ESSAY_MAX.Language}`;

// A model essay mark is a whole number between 0 and the criterion's maximum
export const validMark = (value, max) =>
  /^\d+$/.test(String(value).trim()) && Number(value) <= max;

export const validMarks = (marks) =>
  Object.entries(MODEL_ESSAY_MAX).every(([criterion, max]) =>
    validMark(marks[criterion], max),
  );
