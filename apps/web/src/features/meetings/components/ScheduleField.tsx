interface Props {
  id: string;
  label: string;
  /** Local time as the browser's date field writes it; empty = not planned. */
  value: string;
  onChange: (value: string) => void;
}

/** "2026-12-30T14:00" in the reader's own time zone. */
export function toLocalInput(moment: Date): string {
  const shifted = new Date(moment.getTime() - moment.getTimezoneOffset() * 60_000);
  return shifted.toISOString().slice(0, 16);
}

export function fromLocalInput(value: string): string | null {
  return value ? new Date(value).toISOString() : null;
}

export function ScheduleField({ id, label, value, onChange }: Props) {
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      <input id={id} type="datetime-local" className="input" min={toLocalInput(new Date())} value={value} onChange={(e) => onChange(e.target.value)} />
    </div>
  );
}
