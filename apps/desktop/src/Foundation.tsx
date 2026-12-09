import { regionalLocale } from './preferences';
import { ChevronDown, LoaderCircle } from 'lucide-react';
import { useId, useRef, useState } from 'react';
import type { ButtonHTMLAttributes, InputHTMLAttributes, ReactNode } from 'react';
import { useTranslation } from 'react-i18next';

type ActionProps = ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: 'primary' | 'secondary' | 'ghost' | 'destructive';
  loading?: boolean;
  icon?: ReactNode;
};

export function Action({
  variant = 'secondary',
  loading,
  icon,
  className = '',
  children,
  disabled,
  ...props
}: ActionProps) {
  return (
    <button
      type="button"
      {...props}
      className={`ui-action ${className}`}
      data-variant={variant}
      disabled={disabled || loading}
      aria-busy={loading || undefined}
    >
      {loading ? <LoaderCircle className="ui-spinner" aria-hidden="true" /> : icon}
      {children}
    </button>
  );
}

export function IconAction({ label, ...props }: ActionProps & { label: string }) {
  return (
    <Action
      variant="ghost"
      title={label}
      aria-label={label}
      {...props}
      className={`ui-icon ${props.className ?? ''}`}
    />
  );
}

export function ActionMenu({
  label,
  items,
}: {
  label: string;
  items: { label: string; onSelect: () => void; disabled?: boolean }[];
}) {
  const disclosure = useRef<HTMLDetailsElement>(null);
  const trigger = useRef<HTMLElement>(null);
  function close() {
    if (disclosure.current) disclosure.current.open = false;
    trigger.current?.focus();
  }
  return (
    <details
      ref={disclosure}
      className="ui-menu"
      onKeyDown={(event) => {
        if (event.key === 'Escape' && disclosure.current?.open) {
          event.stopPropagation();
          close();
        }
      }}
    >
      <summary ref={trigger} className="ui-action" data-variant="secondary">
        {label}
        <ChevronDown aria-hidden="true" />
      </summary>
      <ul className="ui-menu-items">
        {items.map(({ label, onSelect, disabled }) => (
          <li key={label}>
            <Action
              variant="ghost"
              disabled={disabled}
              onClick={() => {
                close();
                onSelect();
              }}
            >
              {label}
            </Action>
          </li>
        ))}
      </ul>
    </details>
  );
}

export function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <label className="ui-field">
      <span>{label}</span>
      {children}
    </label>
  );
}

export function FileField({
  label,
  onChange,
  ...props
}: {
  label: string;
} & Omit<InputHTMLAttributes<HTMLInputElement>, 'type' | 'multiple' | 'value' | 'defaultValue'>) {
  const { t } = useTranslation();
  const [file, setFile] = useState('');
  return (
    <label className="ui-field">
      <span>{label}</span>
      <span className="ui-file-control">
        <span className="ui-action" data-variant="secondary" aria-hidden="true">
          {label}
        </span>
        <span className="ui-file-name" title={file || undefined} aria-hidden="true">
          {file || t('dsNoFile')}
        </span>
        <input
          {...props}
          type="file"
          aria-label={label}
          onChange={(event) => {
            setFile(event.target.files?.[0]?.name ?? '');
            onChange?.(event);
          }}
        />
      </span>
    </label>
  );
}

export function Toggle(props: Omit<InputHTMLAttributes<HTMLInputElement>, 'type' | 'role'>) {
  return (
    <input
      {...props}
      className={`ui-switch ${props.className ?? ''}`}
      type="checkbox"
      role="switch"
    />
  );
}

export function TooltipAction({ hint, ...props }: ActionProps & { hint: string }) {
  const id = useId();
  return (
    <span className="ui-tooltip">
      <Action aria-describedby={id} {...props} />
      <span role="tooltip" id={id}>
        {hint}
      </span>
    </span>
  );
}

export type Tone =
  | 'neutral'
  | 'success'
  | 'warning'
  | 'error'
  | 'info'
  | 'simulation'
  | 'experimental';

export function Badge({
  tone = 'neutral',
  children,
  className = '',
  ...attributes
}: {
  tone?: Tone;
  children: ReactNode;
} & React.HTMLAttributes<HTMLSpanElement>) {
  return (
    <span {...attributes} className={`ui-badge ${className}`} data-tone={tone}>
      {children}
    </span>
  );
}

export function Banner({
  tone = 'info',
  children,
  ...attributes
}: {
  tone?: Tone;
  children: ReactNode;
} & React.HTMLAttributes<HTMLDivElement>) {
  return (
    <div
      role="note"
      {...attributes}
      className={`ui-banner ${attributes.className ?? ''}`}
      data-tone={tone}
    >
      {children}
    </div>
  );
}

export type EvidenceState =
  | 'observed'
  | 'uncertain'
  | 'partial'
  | 'unavailable'
  | 'unsupported'
  | 'inapplicable'
  | 'simulated';
const evidenceTone: Record<EvidenceState, Tone> = {
  observed: 'success',
  uncertain: 'warning',
  partial: 'warning',
  unavailable: 'neutral',
  unsupported: 'neutral',
  inapplicable: 'neutral',
  simulated: 'simulation',
};

export function EvidenceBadge({ state }: { state: EvidenceState }) {
  const { t } = useTranslation();
  return <Badge tone={evidenceTone[state]}>{t(`dsState_${state}`)}</Badge>;
}

export function Metric({
  label,
  value,
  unit,
  state,
}: {
  label: string;
  value: number | null;
  unit?: string;
  state: EvidenceState;
}) {
  const { i18n } = useTranslation();
  const number = new Intl.NumberFormat(regionalLocale(i18n.language), { maximumFractionDigits: 2 });
  return (
    <dl className="ui-metric">
      <dt>{label}</dt>
      {value !== null && (
        <dd>
          <strong>{number.format(value)}</strong> {unit}
        </dd>
      )}
      <dd>
        <EvidenceBadge state={state} />
      </dd>
    </dl>
  );
}

export function Toolbar({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="ui-toolbar" role="group" aria-label={label}>
      {children}
    </div>
  );
}

export function ConfirmAction({
  label,
  description,
  onConfirm,
}: {
  label: string;
  description: string;
  onConfirm: () => void;
}) {
  const { t } = useTranslation();
  const title = useId();
  const detail = useId();
  const dialog = useRef<HTMLDialogElement>(null);
  return (
    <>
      <Action variant="destructive" onClick={() => dialog.current?.showModal()}>
        {label}
      </Action>
      <dialog ref={dialog} className="ui-dialog" aria-labelledby={title} aria-describedby={detail}>
        <h2 id={title}>{label}</h2>
        <p id={detail}>{description}</p>
        <form
          method="dialog"
          className="ui-toolbar"
          onSubmit={(event) => {
            event.preventDefault();
            if ((event.nativeEvent as SubmitEvent).submitter?.getAttribute('value') === 'confirm')
              onConfirm();
            dialog.current?.close();
          }}
        >
          <Action type="submit" value="cancel" autoFocus>
            {t('dsCancel')}
          </Action>
          <Action type="submit" value="confirm" variant="destructive">
            {label}
          </Action>
        </form>
      </dialog>
    </>
  );
}

export function Panel({
  title,
  actions,
  children,
}: {
  title: string;
  actions?: ReactNode;
  children: ReactNode;
}) {
  return (
    <section className="panel ui-panel">
      <header>
        <h2>{title}</h2>
        {actions}
      </header>
      {children}
    </section>
  );
}

export function Breadcrumbs({ label, children }: { label: string; children: ReactNode }) {
  return (
    <nav aria-label={label} className="breadcrumbs">
      {children}
    </nav>
  );
}

export function SplitPane({
  label,
  first,
  second,
  initial = 62,
  min = 35,
  max = 75,
  hiddenPane,
  className = '',
}: {
  label: string;
  first: ReactNode;
  second: ReactNode;
  initial?: number;
  min?: number;
  max?: number;
  hiddenPane?: 'first' | 'second';
  className?: string;
}) {
  const id = useId();
  const pointer = useRef<number | null>(null);
  const [size, setSize] = useState(initial);
  function resize(value: number) {
    setSize(Math.min(max, Math.max(min, Math.round(value))));
  }
  return (
    <div
      className={`ui-split ${className}`}
      style={{
        gridTemplateColumns: hiddenPane
          ? 'minmax(0, 1fr)'
          : `minmax(0, ${size}fr) 14px minmax(0, ${100 - size}fr)`,
      }}
      onPointerMove={(event) => {
        if (pointer.current !== event.pointerId || event.buttons === 0) return;
        const { left, width } = event.currentTarget.getBoundingClientRect();
        resize(((event.clientX - left) / width) * 100);
      }}
      onPointerUp={() => {
        pointer.current = null;
      }}
      onPointerCancel={() => {
        pointer.current = null;
      }}
    >
      <div id={id} className="ui-split-pane" hidden={hiddenPane === 'first'}>
        {first}
      </div>
      <div
        role="separator"
        aria-orientation="vertical"
        aria-label={label}
        aria-controls={id}
        tabIndex={0}
        hidden={Boolean(hiddenPane)}
        aria-valuenow={size}
        aria-valuemin={min}
        aria-valuemax={max}
        onKeyDown={(event) => {
          const next = { ArrowLeft: size - 3, ArrowRight: size + 3, Home: min, End: max }[
            event.key
          ];
          if (next === undefined) return;
          event.preventDefault();
          resize(next);
        }}
        onPointerDown={(event) => {
          if (event.button !== 0) return;
          pointer.current = event.pointerId;
          event.currentTarget.setPointerCapture(event.pointerId);
        }}
      />
      <div className="ui-split-pane" hidden={hiddenPane === 'second'}>
        {second}
      </div>
    </div>
  );
}
