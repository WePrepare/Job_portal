/**
 * A modal dialog: focus trapped inside, Escape closes, focus returns to where
 * it was, the page behind does not scroll. Adapted from M15's Overlay so this
 * module has no dependency on a sibling module's internals.
 */

import { useCallback, useEffect, useRef, type ReactNode, type RefObject } from "react";
import { createPortal } from "react-dom";

const FOCUSABLE = [
  "a[href]",
  "button:not([disabled])",
  "input:not([disabled]):not([type='hidden'])",
  "select:not([disabled])",
  "textarea:not([disabled])",
  "[tabindex]:not([tabindex='-1'])",
].join(",");

function focusableWithin(root: HTMLElement): HTMLElement[] {
  return Array.from(root.querySelectorAll<HTMLElement>(FOCUSABLE)).filter(
    (el) => !el.hasAttribute("aria-hidden") && (el.offsetParent !== null || el.getBoundingClientRect().height > 0),
  );
}

function useFocusTrap(ref: RefObject<HTMLElement | null>, open: boolean, onClose: () => void) {
  const returnTo = useRef<HTMLElement | null>(null);

  useEffect(() => {
    if (!open) return;
    const container = ref.current;
    if (!container) return;

    returnTo.current = document.activeElement as HTMLElement | null;
    // Start on the element marked data-autofocus, else the first control that
    // is not the Close button (data-modal-close).
    const raf = requestAnimationFrame(() =>
      (
        container.querySelector<HTMLElement>("[data-autofocus]") ??
        focusableWithin(container).find((el) => !el.hasAttribute("data-modal-close")) ??
        container
      ).focus(),
    );

    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.stopPropagation();
        onClose();
        return;
      }
      if (event.key !== "Tab") return;
      const items = focusableWithin(container);
      if (items.length === 0) {
        event.preventDefault();
        return;
      }
      const first = items[0]!;
      const last = items[items.length - 1]!;
      const active = document.activeElement;
      if (!container.contains(active)) {
        event.preventDefault();
        (event.shiftKey ? last : first).focus();
      } else if (event.shiftKey && active === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && active === last) {
        event.preventDefault();
        first.focus();
      }
    };
    document.addEventListener("keydown", onKeyDown, true);

    const { body } = document;
    const previousOverflow = body.style.overflow;
    const previousPadding = body.style.paddingRight;
    const gutter = window.innerWidth - document.documentElement.clientWidth;
    body.style.overflow = "hidden";
    if (gutter > 0) body.style.paddingRight = `${gutter}px`;

    return () => {
      cancelAnimationFrame(raf);
      document.removeEventListener("keydown", onKeyDown, true);
      body.style.overflow = previousOverflow;
      body.style.paddingRight = previousPadding;
      const target = returnTo.current;
      if (target && document.contains(target)) target.focus({ preventScroll: true });
    };
  }, [open, onClose, ref]);
}

export function Modal({
  open,
  onClose,
  labelledBy,
  dismissable = true,
  children,
}: {
  open: boolean;
  onClose: () => void;
  /** False while work is in flight: Escape and a click outside do nothing. */
  dismissable?: boolean;
  /** Id of the heading inside the dialog. */
  labelledBy: string;
  children: ReactNode;
}) {
  const panelRef = useRef<HTMLDivElement>(null);
  // A ref, so a parent that passes a fresh arrow each render does not re-run the
  // trap's effect and pull focus back to the first control.
  const onCloseRef = useRef(onClose);
  onCloseRef.current = onClose;
  const dismissRef = useRef(dismissable);
  dismissRef.current = dismissable;
  const close = useCallback(() => {
    if (dismissRef.current) onCloseRef.current();
  }, []);
  useFocusTrap(panelRef, open, close);

  if (!open) return null;

  return createPortal(
    <div
      className="scrim-in fixed inset-0 z-50 flex items-center justify-center overflow-y-auto bg-scrim px-4 py-8"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) close();
      }}
    >
      <div
        ref={panelRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby={labelledBy}
        className="dialog-in relative w-full max-w-lg rounded-panel border border-line bg-surface shadow-raised"
      >
        {children}
      </div>
    </div>,
    document.body,
  );
}
