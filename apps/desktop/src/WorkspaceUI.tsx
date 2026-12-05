import type { ReactNode } from 'react';

export function WorkspaceTitle({
  children,
  icon,
  description,
}: {
  children: ReactNode;
  icon?: ReactNode;
  description?: ReactNode;
}) {
  return (
    <div className="workspace-heading">
      {icon && (
        <span className="workspace-heading-icon" aria-hidden="true">
          {icon}
        </span>
      )}
      <div>
        <h1 className="page-title">{children}</h1>
        {description && <p>{description}</p>}
      </div>
    </div>
  );
}

export function WorkspaceNotice({
  children,
  error = false,
}: {
  children: ReactNode;
  error?: boolean;
}) {
  return (
    <p className="workspace-notice" role={error ? 'alert' : 'status'}>
      {children}
    </p>
  );
}

export function WorkspaceEmpty({ children, action }: { children: ReactNode; action?: ReactNode }) {
  return (
    <section className="panel workspace-empty">
      <p>{children}</p>
      {action}
    </section>
  );
}

export function ViewTabs<T extends string>({
  tabs,
  value,
  onChange,
  label,
  panel,
}: {
  tabs: readonly { value: T; label: string }[];
  value: T;
  onChange: (value: T) => void;
  label: string;
  panel: string;
}) {
  return (
    <div role="tablist" aria-label={label} className="workspace-tabs">
      {tabs.map((tab, index) => (
        <button
          key={tab.value}
          id={`${panel}-${tab.value}`}
          type="button"
          role="tab"
          aria-controls={panel}
          aria-selected={value === tab.value}
          tabIndex={value === tab.value ? 0 : -1}
          onClick={() => onChange(tab.value)}
          onKeyDown={(event) => {
            const movement = event.key === 'ArrowLeft' ? -1 : event.key === 'ArrowRight' ? 1 : 0;
            if (!movement) return;
            event.preventDefault();
            const next = tabs[(index + movement + tabs.length) % tabs.length];
            onChange(next.value);
            document.getElementById(`${panel}-${next.value}`)?.focus();
          }}
        >
          {tab.label}
        </button>
      ))}
    </div>
  );
}
