import { useEffect, useState } from "react";
import { X } from "lucide-react";
import { api } from "../lib/api";
import type { PlaceSuggestion } from "../types/api";

interface Props {
  id: string;
  label: string;
  value: string;
  placeholder: string;
  onChange: (text: string) => void;
  onPick: (place: PlaceSuggestion) => void;
}

export function PlaceField({ id, label, value, placeholder, onChange, onPick }: Props) {
  const [items, setItems] = useState<PlaceSuggestion[]>([]);
  const [open, setOpen] = useState(false);

  useEffect(() => {
    const q = value.trim();
    if (!open || q.length < 3) {
      setItems([]);
      return;
    }
    const timer = setTimeout(() => {
      api
        .autocompletePlaces(q)
        .then((res) => setItems(res))
        .catch(() => setItems([]));
    }, 280);
    return () => clearTimeout(timer);
  }, [value, open]);

  const listId = `${id}-suggestions`;
  const isExpanded = open && items.length > 0;

  return (
    <div className="relative">
      <label htmlFor={id} className="mb-1 block text-sm font-medium" style={{ color: "var(--ua-ink-muted)" }}>
        {label}
      </label>
      <div className="relative">
        <input
          id={id}
          type="text"
          role="combobox"
          aria-autocomplete="list"
          aria-expanded={isExpanded}
          aria-controls={isExpanded ? listId : undefined}
          value={value}
          onChange={(e) => {
            onChange(e.target.value);
            setOpen(true);
          }}
          onFocus={() => setOpen(true)}
          onBlur={() => setTimeout(() => setOpen(false), 180)}
          placeholder={placeholder}
          className="min-h-[48px] w-full rounded-xl border pl-3.5 pr-10 text-base"
          style={{
            borderColor: "var(--ua-border-strong)",
            backgroundColor: "var(--ua-surface-raised)",
            color: "var(--ua-ink)",
          }}
        />
        {value && (
          <button
            type="button"
            aria-label={`Clear ${label}`}
            onMouseDown={(e) => {
              e.preventDefault();
              onChange("");
              setItems([]);
              setOpen(false);
            }}
            className="absolute right-2.5 top-1/2 flex h-7 w-7 -translate-y-1/2 items-center justify-center rounded-lg opacity-70 hover:opacity-100"
            style={{ color: "var(--ua-ink-muted)" }}
          >
            <X size={16} aria-hidden="true" />
          </button>
        )}
      </div>
      {isExpanded && (
        <ul
          id={listId}
          className="ua-card absolute left-0 right-0 z-20 mt-1 max-h-56 overflow-y-auto p-1"
          role="listbox"
        >
          {items.map((item) => (
            <li key={item.id} role="option" aria-selected={false}>
              <button
                type="button"
                onMouseDown={(e) => {
                  e.preventDefault();
                  onPick(item);
                  setOpen(false);
                }}
                className="flex min-h-[44px] w-full flex-col items-start rounded-lg px-3 py-2 text-left text-sm hover:opacity-80"
                style={{ backgroundColor: "var(--ua-surface)" }}
              >
                <span className="font-semibold">{item.label}</span>
                <span className="text-xs" style={{ color: "var(--ua-ink-muted)" }}>
                  {item.address}
                </span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
