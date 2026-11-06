import {
  cloneElement,
  createContext,
  isValidElement,
  useContext,
  useEffect,
  useId,
  useRef,
  useState,
} from "react";
import type { ButtonHTMLAttributes, ReactNode } from "react";
import {
  AlertCircle,
  ArrowUpRight,
  Check,
  Loader2,
  Search,
  X,
} from "lucide-react";
import { Link } from "react-router-dom";
import { api } from "./api";
import type { User } from "./api";

export const AppContext = createContext<{
  user: User;
  toast: (text: string, error?: boolean) => void;
  refreshUser: () => void;
}>({
  user: { id: "", name: "", email: "", is_admin: false },
  toast: () => {},
  refreshUser: () => {},
});
export const useApp = () => useContext(AppContext);

export function useQuery<T = any>(path: string) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [revision, setRevision] = useState(0);
  useEffect(() => {
    if (!path) {
      setData(null);
      setError("");
      setLoading(false);
      return;
    }
    let alive = true;
    const controller = new AbortController();
    setLoading(true);
    setError("");
    api<T>(path, { signal: controller.signal })
      .then((value) => {
        if (alive) setData(value);
      })
      .catch((err) => {
        if (alive && err?.name !== "AbortError") setError(err.message);
      })
      .finally(() => {
        if (alive) setLoading(false);
      });
    return () => {
      alive = false;
      controller.abort();
    };
  }, [path, revision]);
  return { data, error, loading, reload: () => setRevision((v) => v + 1) };
}

export function useAction() {
  const { toast } = useApp();
  const [busy, setBusy] = useState(false);
  const lock = useRef(false);
  const act = async (fn: () => Promise<unknown>, message = "Changes saved") => {
    if (lock.current) return false;
    lock.current = true;
    setBusy(true);
    try {
      await fn();
      if (message) toast(message);
      return true;
    } catch (error) {
      toast(
        error instanceof Error ? error.message : "Something went wrong",
        true,
      );
      return false;
    } finally {
      lock.current = false;
      setBusy(false);
    }
  };
  return { act, busy };
}

export function Button({
  children,
  variant = "primary",
  busy,
  className = "",
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: string;
  busy?: boolean;
}) {
  return (
    <button
      {...props}
      type={props.type ?? "button"}
      disabled={props.disabled || busy}
      aria-busy={busy || undefined}
      className={`button ${variant} ${className}`}
    >
      {busy && <Loader2 size={16} className="spin" aria-hidden="true" />}
      {children}
    </button>
  );
}
export function PageHeader({
  eyebrow,
  title,
  description,
  children,
}: {
  eyebrow?: string;
  title: string;
  description: string;
  children?: ReactNode;
}) {
  return (
    <div className="page-header">
      <div>
        {eyebrow && <div className="eyebrow">{eyebrow}</div>}
        <h1>{title}</h1>
        <p>{description}</p>
      </div>
      <div className="header-actions">{children}</div>
    </div>
  );
}
export function Panel({
  title,
  subtitle,
  action,
  children,
  className = "",
}: {
  title?: string;
  subtitle?: string;
  action?: ReactNode;
  children: ReactNode;
  className?: string;
}) {
  return (
    <section className={`panel ${className}`}>
      {title && (
        <div className="panel-heading">
          <div>
            <h2>{title}</h2>
            {subtitle && <p>{subtitle}</p>}
          </div>
          {action}
        </div>
      )}
      {children}
    </section>
  );
}
export function Badge({
  children,
  tone,
}: {
  children: ReactNode;
  tone?: string;
}) {
  const text = typeof children === "string" ? children : "";
  const color =
    tone ||
    (/CONNECTED|COMPLETED|APPLIED|SENT|OFFER|UP|Active/.test(text)
      ? "green"
      : /FAILED|DEAD|ERROR/.test(text)
        ? "red"
        : /ACTION|MANUAL|APPROVAL|UNTESTED|RETRY|SCHEDULED|QUEUED/.test(text)
          ? "amber"
          : "neutral");
  return (
    <span className={`badge ${color}`}>
      {text ? text.replaceAll("_", " ").toLowerCase() : children}
    </span>
  );
}
export function Score({ value }: { value?: number | null }) {
  return (
    <span
      title="System-generated matching estimate"
      className={`score ${value != null && value >= 75 ? "high" : ""}`}
    >
      {value == null ? "—" : Math.round(value) + "%"}
    </span>
  );
}
export function Empty({
  title,
  text,
  children,
}: {
  title: string;
  text: string;
  children?: ReactNode;
}) {
  return (
    <div className="empty">
      <div className="empty-icon">
        <Search size={24} />
      </div>
      <h3>{title}</h3>
      <p>{text}</p>
      {children}
    </div>
  );
}
export function LoadState({
  loading,
  error,
  children,
  retry,
}: {
  loading: boolean;
  error: string;
  children: ReactNode;
  retry?: () => void;
}) {
  if (loading)
    return (
      <div className="skeletons" aria-label="Loading" role="status">
        <div />
        <div />
        <div />
      </div>
    );
  if (error)
    return (
      <div className="error-box" role="alert">
        <AlertCircle size={20} />
        <div>
          <strong>We couldn’t load this page</strong>
          <p>{error}</p>
        </div>
        {retry && (
          <Button variant="secondary" onClick={retry}>
            Try again
          </Button>
        )}
      </div>
    );
  return <>{children}</>;
}
export function Modal({
  title,
  children,
  onClose,
  wide = false,
}: {
  title: string;
  children: ReactNode;
  onClose: () => void;
  wide?: boolean;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  const previousFocus = useRef<HTMLElement | null>(null);
  useEffect(() => {
    const dialog = ref.current;
    previousFocus.current = document.activeElement as HTMLElement | null;
    dialog?.showModal();
    dialog?.querySelector<HTMLElement>("input, select, textarea, button")?.focus();
    return () => {
      if (dialog?.open) dialog.close();
      previousFocus.current?.focus();
    };
  }, []);
  return (
    <dialog
      ref={ref}
      className={`modal ${wide ? "wide" : ""}`}
      aria-labelledby={titleId}
      onCancel={onClose}
      onClick={(e) => {
        if (e.target === ref.current) onClose();
      }}
      aria-label={title}
    >
      <div className="modal-head">
        <h2 id={titleId}>{title}</h2>
        <button
          className="icon-button"
          aria-label="Close dialog"
          onClick={onClose}
        >
          <X size={20} />
        </button>
      </div>
      <div className="modal-body">{children}</div>
    </dialog>
  );
}
export function Field({
  label,
  hint,
  children,
  full = false,
}: {
  label: string;
  hint?: string;
  children: ReactNode;
  full?: boolean;
}) {
  const id = useId();
  const isControl =
    isValidElement<{ id?: string; "aria-describedby"?: string }>(children) &&
    typeof children.type === "string" &&
    ["input", "select", "textarea"].includes(children.type);
  const control = isControl
      ? cloneElement(children, {
          id,
          "aria-describedby": hint ? id + "-hint" : undefined,
        })
      : children;
  return (
    <div className={`field ${full ? "full" : ""}`}>
      <label htmlFor={isControl ? id : undefined}>{label}</label>
      {control}
      {hint && <small id={id + "-hint"}>{hint}</small>}
    </div>
  );
}
export function Toggle({
  checked,
  onChange,
  label,
  disabled = false,
}: {
  checked: boolean;
  onChange: (value: boolean) => void;
  label: string;
  disabled?: boolean;
}) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      aria-label={label}
      disabled={disabled}
      className={`toggle ${checked ? "on" : ""}`}
      onClick={() => onChange(!checked)}
    >
      <span />
    </button>
  );
}
export function SectionLink({
  to,
  children,
}: {
  to: string;
  children: ReactNode;
}) {
  return (
    <Link className="text-link" to={to}>
      {children}
      <ArrowUpRight size={15} />
    </Link>
  );
}
export function Confirm({
  title,
  text,
  onConfirm,
  onClose,
  busy,
}: {
  title: string;
  text: string;
  onConfirm: () => void;
  onClose: () => void;
  busy?: boolean;
}) {
  return (
    <Modal title={title} onClose={onClose}>
      <p className="muted">{text}</p>
      <div className="form-actions">
        <Button variant="secondary" onClick={onClose}>
          Cancel
        </Button>
        <Button variant="danger" busy={busy} onClick={onConfirm}>
          Confirm
        </Button>
      </div>
    </Modal>
  );
}
export function CheckLine({
  children,
  done,
}: {
  children: ReactNode;
  done: boolean;
}) {
  return (
    <div className="check-line">
      <span className={done ? "done" : ""}>
        {done ? <Check size={13} /> : <span />}
      </span>
      {children}
    </div>
  );
}
