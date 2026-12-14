"use client";

import { useState } from "react";
import Recipe from "./components/Recipe";
import { Candidates, Targets } from "./components/Understood";

const WARNING_LABELS = { firm: "Breaks your request", departure: "Departure", note: "Note" };

function Warnings({ warnings }) {
  if (!warnings.length) return null;
  return (
    <ul className="warnings">
      {warnings.map((warning) => (
        <li key={warning.message} className={warning.level}>
          <strong>{WARNING_LABELS[warning.level]}:</strong> {warning.message}
        </li>
      ))}
    </ul>
  );
}

export default function Page() {
  const [request, setRequest] = useState("");
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function brew(event) {
    event.preventDefault();
    setBusy(true);
    setError("");
    setResult(null);
    try {
      const response = await fetch("/api/brew", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ request }),
      });
      const body = await response.json();
      if (!response.ok) throw new Error(body.detail);
      setResult(body);
    } catch (problem) {
      // A backend that is down answers with a non-JSON error page.
      setError(
        problem instanceof SyntaxError
          ? "Could not reach the backend. Is it running?"
          : problem.message,
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <main>
      <h1>Brew Brain</h1>
      <form onSubmit={brew}>
        <label htmlFor="request">Describe the beer you want</label>
        <textarea
          id="request"
          rows={4}
          value={request}
          onChange={(event) => setRequest(event.target.value)}
          placeholder="A hazy IPA with mango and pine, about 6.5% ABV"
        />
        <button disabled={busy}>{busy ? "Brewing…" : "Brew"}</button>
        {busy && <p role="status">Composing the recipe. This can take a minute or two.</p>}
      </form>

      {error && <p className="error" role="alert">{error}</p>}

      {result && (
        <>
          {result.error && <p className="error" role="alert">{result.error}</p>}
          <Warnings warnings={result.warnings} />
          {result.recipe && <Recipe recipe={result.recipe} />}
          <Targets targets={result.targets} />
          <Candidates candidates={result.candidates} />
          <details>
            <summary>Target Profile sent to the model</summary>
            <pre>{result.target_profile}</pre>
          </details>
          {result.error && result.model_reply && (
            <details>
              <summary>What the model replied</summary>
              <pre>{result.model_reply}</pre>
            </details>
          )}
        </>
      )}
    </main>
  );
}
