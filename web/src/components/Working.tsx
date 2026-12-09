import { useEffect, useState } from "react";

/** Shown while a request to the AI is in flight (it can take minutes). */
export function Working({ message, hint }: { message: string; hint?: string }) {
  const [seconds, setSeconds] = useState(0);
  useEffect(() => {
    const t = setInterval(() => setSeconds((s) => s + 1), 1000);
    return () => clearInterval(t);
  }, []);
  const elapsed = seconds < 60 ? `${seconds}s` : `${Math.floor(seconds / 60)}m ${seconds % 60}s`;
  return (
    <div className="working" role="status" aria-live="polite">
      <span className="spinner" aria-hidden />
      <div>
        <strong>{message}</strong>
        <div className="muted">
          {hint ? `${hint} · ` : ""}
          {elapsed}
        </div>
      </div>
    </div>
  );
}

export function ErrorNote({ error }: { error: string | null }) {
  return error ? (
    <p className="error-note" role="alert">
      {error}
    </p>
  ) : null;
}
