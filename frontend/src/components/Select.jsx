import { useEffect, useRef, useState } from 'react';

// Custom dropdown (better than the native select: the popup is styled and
// perfectly aligned with the field). Keyboard: Enter/Space/ArrowDown opens,
// arrows move, Enter picks, Escape closes. Click outside closes.

export function Select({ value, onChange, options }) {
  const [open, setOpen] = useState(false);
  const [highlight, setHighlight] = useState(0);
  const ref = useRef(null);

  useEffect(() => {
    if (!open) return;
    const onDoc = (e) => {
      if (!ref.current?.contains(e.target)) setOpen(false);
    };
    document.addEventListener('mousedown', onDoc);
    return () => document.removeEventListener('mousedown', onDoc);
  }, [open]);

  const selectedIndex = Math.max(0, options.findIndex((o) => o.value === value));
  const selected = options[selectedIndex];

  function pick(option) {
    onChange(option.value);
    setOpen(false);
  }

  function onKeyDown(e) {
    if (!open) {
      if (e.key === 'Enter' || e.key === ' ' || e.key === 'ArrowDown') {
        e.preventDefault();
        setHighlight(selectedIndex);
        setOpen(true);
      }
      return;
    }
    if (e.key === 'Escape') setOpen(false);
    else if (e.key === 'ArrowDown') {
      e.preventDefault();
      setHighlight((h) => Math.min(h + 1, options.length - 1));
    } else if (e.key === 'ArrowUp') {
      e.preventDefault();
      setHighlight((h) => Math.max(h - 1, 0));
    } else if (e.key === 'Enter') {
      e.preventDefault();
      if (options[highlight]) pick(options[highlight]);
    }
  }

  return (
    <div className={`cselect ${open ? 'open' : ''}`} ref={ref}>
      <button
        type="button"
        className="cselect-button"
        aria-haspopup="listbox"
        aria-expanded={open}
        onClick={() => setOpen((o) => !o)}
        onKeyDown={onKeyDown}
      >
        <span className="cselect-value">{selected?.label ?? 'Choose…'}</span>
      </button>
      {open && (
        <ul className="cselect-menu" role="listbox">
          {options.map((option, i) => (
            <li
              key={option.value}
              role="option"
              aria-selected={option.value === value}
              className={`cselect-option ${option.value === value ? 'selected' : ''} ${i === highlight ? 'hl' : ''}`}
              onMouseEnter={() => setHighlight(i)}
              onClick={() => pick(option)}
            >
              {option.label}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
