export function ErrorMessage({ error }) {
  if (!error) return null;
  return <div className="error-box" role="alert">{error.message || String(error)}</div>;
}
