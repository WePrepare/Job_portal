/** A yes/no dialog for an action that cannot be undone. */

import { useId } from "react";

import { errorText } from "../api";
import { Modal } from "../ui/Modal";

export function ConfirmDialog({
  title,
  children,
  confirmLabel,
  pendingLabel,
  pending,
  error,
  onConfirm,
  onClose,
}: {
  title: string;
  children: React.ReactNode;
  confirmLabel: string;
  pendingLabel: string;
  pending: boolean;
  error: unknown;
  onConfirm: () => void;
  onClose: () => void;
}) {
  const headingId = useId();
  return (
    <Modal open onClose={onClose} labelledBy={headingId} dismissable={!pending}>
      <div className="p-6">
        <h2 id={headingId} className="text-section font-semibold tracking-tight text-ink">
          {title}
        </h2>
        <div className="mt-2 text-sm text-ink-soft">{children}</div>
        <div aria-live="polite" className="mt-3 min-h-5">
          {error ? (
            <p role="alert" className="text-sm text-contested">
              {errorText(error)}
            </p>
          ) : null}
        </div>
        <div className="mt-2 flex justify-end gap-2">
          <button
            type="button"
            onClick={onClose}
            disabled={pending}
            className="rounded-lg border border-line bg-surface px-4 py-2 text-sm font-medium text-ink hover:bg-surface-sunken disabled:opacity-50"
          >
            Cancel
          </button>
          <button
            type="button"
            onClick={onConfirm}
            disabled={pending}
            className="rounded-lg bg-brand px-5 py-2 text-sm font-medium text-on-brand hover:bg-brand-hover disabled:cursor-not-allowed disabled:opacity-50"
          >
            {pending ? pendingLabel : confirmLabel}
          </button>
        </div>
      </div>
    </Modal>
  );
}
