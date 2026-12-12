export function PageHeader({ title, description, action }) {
  return (
    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "end", gap: 16, marginBottom: 22 }}>
      <div><h1 className="page-title">{title}</h1>{description && <p className="muted">{description}</p>}</div>
      {action}
    </div>
  );
}
