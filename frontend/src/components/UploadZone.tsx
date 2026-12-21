import { useId, useRef, useState, type DragEvent, type Ref } from 'react';
import { messages } from '../lib/messages';

interface Props {
  onFile: (file: File) => void;
  onReject: (message: string) => void;
  compact?: boolean;
  /** Pozwala App oddać fokus przyciskowi po anulowaniu analizy. */
  buttonRef?: Ref<HTMLButtonElement>;
}

export function UploadZone({ onFile, onReject, compact = false, buttonRef }: Props) {
  const inputId = useId();
  const hintId = useId();
  const inputRef = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);

  const handleFiles = (files: FileList | null) => {
    if (!files || files.length === 0) return;
    if (files.length > 1) {
      onReject(messages.fileMultiple);
      return;
    }
    const file = files[0];
    if (file) onFile(file);
  };

  const onDragOver = (event: DragEvent<HTMLElement>) => {
    event.preventDefault();
    setDragging(true);
  };

  const onDrop = (event: DragEvent<HTMLElement>) => {
    event.preventDefault();
    setDragging(false);
    handleFiles(event.dataTransfer.files);
  };

  return (
    <section
      className={`upload${dragging ? ' upload--active' : ''}${compact ? ' upload--compact' : ''}`}
      onDragOver={onDragOver}
      onDragEnter={onDragOver}
      onDragLeave={(event) => {
        // dragleave przychodzi też przy wejściu kursora na element w środku strefy — bez tego
        // podświetlenie migotałoby.
        if (!event.currentTarget.contains(event.relatedTarget as Node | null)) setDragging(false);
      }}
      onDrop={onDrop}
      aria-label={messages.uploadRegion}
    >
      <svg className="upload__icon" viewBox="0 0 24 24" aria-hidden="true">
        <path
          d="M12 16V4m0 0-4 4m4-4 4 4M4 16v3a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-3"
          fill="none"
          stroke="currentColor"
          strokeWidth="1.8"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      </svg>
      <p className="upload__title">{dragging ? messages.dropActive : messages.dropTitle}</p>
      <p className="upload__or">{messages.dropOr}</p>
      {/* Prawdziwy przycisk — działa z klawiatury (Tab, Enter, Spacja) i czytnikami ekranu. */}
      <button
        ref={buttonRef}
        type="button"
        className="btn btn--primary"
        onClick={() => inputRef.current?.click()}
        aria-describedby={hintId}
      >
        {messages.dropButton}
      </button>
      <label htmlFor={inputId} className="visually-hidden">
        {messages.dropButton}
      </label>
      <input
        ref={inputRef}
        id={inputId}
        type="file"
        accept="application/pdf,.pdf"
        className="visually-hidden"
        tabIndex={-1}
        onChange={(event) => {
          handleFiles(event.target.files);
          event.target.value = ''; // pozwala wybrać ten sam plik ponownie
        }}
      />
      <p id={hintId} className="upload__hint">
        {messages.dropHint}
      </p>
    </section>
  );
}
