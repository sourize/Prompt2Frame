import { useEffect, useRef } from "react";

const MAX = 300;

interface Props {
  value: string;
  action: string;
  onChange: (value: string) => void;
  onSubmit: () => void;
  onCancel: () => void;
}

export function Editor({ value, action, onChange, onSubmit, onCancel }: Props) {
  const box = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    const el = box.current!;
    el.focus({ preventScroll: true });
    el.setSelectionRange(el.value.length, el.value.length);
  }, []);

  return (
    <form
      className="editor"
      onSubmit={(e) => {
        e.preventDefault();
        if (value.trim().length >= 3) onSubmit();
        else box.current!.focus();
      }}
    >
      <label className="sr" htmlFor="sentence">
        Your sentence
      </label>
      {/* The hidden copy makes the box grow with its text in every browser. */}
      <div className="grow" data-copy={`${value || "A comet crosses the night sky and leaves a trail of dots"} `}>
        <textarea
          id="sentence"
          ref={box}
          rows={1}
          value={value}
          maxLength={MAX}
          enterKeyHint="go"
          placeholder="A comet crosses the night sky and leaves a trail of dots"
          onChange={(e) => onChange(e.target.value.replace(/\n/g, " "))}
          onKeyDown={(e) => {
            if (e.key === "Escape") onCancel();
            if (e.key === "Enter" && !e.nativeEvent.isComposing) {
              e.preventDefault();
              e.currentTarget.form!.requestSubmit();
            }
          }}
        />
      </div>
      <div className="row">
        <button className="main" type="submit">
          {action}
        </button>
        <button type="button" onClick={onCancel}>
          Cancel
        </button>
        <p className="hint">
          {value.length > MAX - 60 ? `${MAX - value.length} characters left` : "Say what appears, how it moves, and in what order."}
        </p>
      </div>
    </form>
  );
}
