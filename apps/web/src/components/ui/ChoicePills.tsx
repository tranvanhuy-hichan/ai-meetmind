import type { ReactNode } from "react";

export interface Choice<T> {
  value: T;
  label: ReactNode;
}

interface Props<T> {
  label: string;
  value: T;
  choices: Choice<T>[];
  disabled?: boolean;
  onChange: (value: T) => void;
}

/** One of a few options, each a pill of the same width. */
export function ChoicePills<T extends string | boolean>({ label, value, choices, disabled, onChange }: Props<T>) {
  return (
    <div className="pills" role="group" aria-label={label}>
      {choices.map((choice) => (
        <button
          key={String(choice.value)}
          type="button"
          className="pill-choice"
          aria-pressed={choice.value === value}
          disabled={disabled}
          onClick={() => choice.value !== value && onChange(choice.value)}
        >
          {choice.label}
        </button>
      ))}
    </div>
  );
}
