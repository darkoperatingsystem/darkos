# Code Review Guidelines

## 1. Tally & Summary Shape
- Open the review body with a one-line tally (e.g., `2 factual, 3 style`).
- If there are zero factual or blocking issues, lead the response explicitly with: "No factual issues."
- Prioritize high-impact findings before minor suggestions.

## 2. Verification & Evidence Bar
- **File:line Citations Required:** Behavior or bug claims must include a direct `file:line` source citation, not an inference based on naming conventions or assumptions.
- **False Positive Suppression:** In low-risk or boilerplate directories (e.g., `scripts/`, `migrations/`), only flag issues if they represent near-certain and severe bugs.

## 3. Scope & Repo Rules
- Enforce project-specific checks on every pull request (e.g., "New API routes must include an integration test").
- Suppress formatting or style nits on files that were untouched by the current pull request.

## 4. Re-Review Convergence
- After the first review pass and subsequent author fixes, suppress new stylistic nits.
- Restrict subsequent reviews to verifying previous fixes and highlighting critical (Important/Blocking) findings only.

