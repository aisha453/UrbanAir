import * as CheckboxPrimitive from "@radix-ui/react-checkbox";
import { AnimatePresence, motion } from "motion/react";

interface Props {
  id: string;
  label: string;
  description: string;
  checkedReply: string;
  checked: boolean;
  onCheckedChange: (next: boolean) => void;
}

export function ConversationalCheckbox({
  id,
  label,
  description,
  checkedReply,
  checked,
  onCheckedChange,
}: Props) {
  return (
    <label
      htmlFor={id}
      className={`ua-card flex min-h-[60px] cursor-pointer items-start gap-3.5 p-3.5 transition-colors ${
        checked ? "ua-card-selected" : ""
      }`}
      style={{
        backgroundColor: checked ? "var(--ua-surface-raised)" : "var(--ua-surface)",
      }}
    >
      <CheckboxPrimitive.Root
        id={id}
        checked={checked}
        onCheckedChange={(state) => onCheckedChange(state === true)}
        className="mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-md border transition-colors"
        style={{
          borderColor: checked ? "var(--ua-ink)" : "var(--ua-border-strong)",
          backgroundColor: checked ? "var(--ua-ink)" : "transparent",
          color: "var(--ua-bg)",
        }}
      >
        <CheckboxPrimitive.Indicator forceMount>
          <svg
            width="14"
            height="14"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="3"
            strokeLinecap="round"
            strokeLinejoin="round"
            aria-hidden="true"
          >
            <motion.path
              d="M5 13l4 4L19 7"
              initial={false}
              animate={{
                pathLength: checked ? 1 : 0,
                opacity: checked ? 1 : 0,
              }}
              transition={{
                pathLength: { duration: 0.28, ease: [0, 0, 0.58, 1] },
                opacity: { duration: 0.14 },
              }}
            />
          </svg>
        </CheckboxPrimitive.Indicator>
      </CheckboxPrimitive.Root>

      <div className="min-w-0 flex-1">
        <div className="text-[15px] font-semibold leading-snug" style={{ color: "var(--ua-ink)" }}>
          {label}
        </div>
        <div className="mt-0.5 text-sm leading-snug" style={{ color: "var(--ua-ink-muted)" }}>
          {description}
        </div>
        <AnimatePresence initial={false}>
          {checked && (
            <motion.p
              initial={{ opacity: 0, y: 4 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -2 }}
              transition={{ duration: 0.2, ease: [0, 0, 0.58, 1] }}
              className="mt-1.5 text-sm font-medium"
              style={{ color: "var(--ua-ink)" }}
            >
              {checkedReply}
            </motion.p>
          )}
        </AnimatePresence>
      </div>
    </label>
  );
}
