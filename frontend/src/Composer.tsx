import { type RefObject } from "react";
import { Icon } from "./icons.tsx";

const MAX = 300;

interface Props {
  box: RefObject<HTMLTextAreaElement | null>;
  value: string;
  placeholder: string;
  busy: boolean;
  onChange: (value: string) => void;
  onSend: () => void;
  onStop: () => void;
}

export function Composer({ box, value, placeholder, busy, onChange, onSend, onStop }: Props) {
  const ready = value.trim().length >= 3;
  return (
    <form
      className="composer"
      onSubmit={(e) => {
        e.preventDefault();
        if (busy) return;
        if (ready) onSend();
        else box.current?.focus();
      }}
    >
      {/* The hidden copy makes the box grow with its text in every browser. */}
      <div className="grow" data-copy={`${value || placeholder} `}>
        <textarea
          ref={box}
          rows={1}
          value={value}
          maxLength={MAX}
          enterKeyHint="send"
          name="prompt"
          autoComplete="off"
          aria-label="Describe an animation"
          placeholder={placeholder}
          onChange={(e) => onChange(e.target.value.replace(/\n/g, " "))}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.nativeEvent.isComposing) {
              e.preventDefault();
              e.currentTarget.form!.requestSubmit();
            }
          }}
        />
      </div>
      <div className="composer-foot">
        <span className="faint" aria-live="polite">
          {value.length > MAX - 60 && `${MAX - value.length} characters left`}
        </span>
        {busy ? (
          <button type="button" className="send" onClick={onStop} aria-label="Stop">
            <span className="stop" />
          </button>
        ) : (
          <button type="submit" className="send" data-ready={ready || undefined} aria-label="Make the film">
            <Icon name="send" />
          </button>
        )}
      </div>
    </form>
  );
}
