import { useState, useCallback, useEffect } from 'react';

interface DateInputProps {
  value: string;
  onChange: (isoDate: string) => void;
  className?: string;
  placeholder?: string;
}

export function DateInput({ value, onChange, className = '', placeholder }: DateInputProps) {
  const isoToDisplay = (iso: string): string => {
    if (!iso) return '';
    const parts = iso.split('-');
    if (parts.length === 3) return `${parts[1]}/${parts[2]}/${parts[0]}`;
    return iso;
  };

  const [display, setDisplay] = useState(isoToDisplay(value));

  useEffect(() => {
    setDisplay(isoToDisplay(value));
  }, [value]);

  const handleChange = (raw: string) => {
    const digits = raw.replace(/\D/g, '');
    let formatted = '';
    for (let i = 0; i < Math.min(digits.length, 8); i++) {
      if (i === 2 || i === 4) formatted += '/';
      formatted += digits[i];
    }
    setDisplay(formatted);

    if (digits.length === 8) {
      const mm = digits.substring(0, 2);
      const dd = digits.substring(2, 4);
      const yyyy = digits.substring(4, 8);
      const m = parseInt(mm);
      const d = parseInt(dd);
      const y = parseInt(yyyy);
      if (m >= 1 && m <= 12 && d >= 1 && d <= 31 && y >= 1900 && y <= 2100) {
        onChange(`${yyyy}-${mm}-${dd}`);
      }
    } else if (digits.length === 0) {
      onChange('');
    }
  };

  return (
    <input
      type="text"
      value={display}
      onChange={(e) => handleChange(e.target.value)}
      className={className}
      placeholder={placeholder || 'MM/DD/YYYY'}
      maxLength={10}
    />
  );
}

interface NumericInputProps {
  value: number | undefined | null;
  onChange: (val: number | undefined) => void;
  className?: string;
  placeholder?: string;
  decimals?: number;
  prefix?: string;
  allowEmpty?: boolean;
  integer?: boolean;
}

export function NumericInput({ value, onChange, className = '', placeholder, decimals = 2, prefix, allowEmpty = true, integer = false }: NumericInputProps) {
  const formatValue = useCallback((v: number | undefined | null): string => {
    if (v === undefined || v === null || (typeof v === 'number' && isNaN(v))) return '';
    if (integer) return Math.round(v).toLocaleString('en-US');
    return v.toLocaleString('en-US', { minimumFractionDigits: 0, maximumFractionDigits: decimals });
  }, [decimals, integer]);

  const [display, setDisplay] = useState(formatValue(value));
  const [focused, setFocused] = useState(false);

  useEffect(() => {
    if (!focused) {
      setDisplay(formatValue(value));
    }
  }, [value, focused, formatValue]);

  const handleChange = (raw: string) => {
    const cleaned = raw.replace(/[^0-9.\-]/g, '');
    setDisplay(raw);

    if (cleaned === '' || cleaned === '-') {
      if (allowEmpty) onChange(undefined);
      return;
    }

    const num = integer ? parseInt(cleaned) : parseFloat(cleaned);
    if (!isNaN(num)) {
      onChange(num);
    }
  };

  const handleFocus = () => {
    setFocused(true);
    if (value !== undefined && value !== null) {
      setDisplay(integer ? String(Math.round(value)) : String(value));
    }
  };

  const handleBlur = () => {
    setFocused(false);
    setDisplay(formatValue(value));
  };

  return (
    <div className="relative">
      {prefix && value !== undefined && value !== null && (
        <span className="absolute left-2 top-1/2 -translate-y-1/2 text-sm text-slate-500 pointer-events-none">{prefix}</span>
      )}
      <input
        type="text"
        inputMode={integer ? "numeric" : "decimal"}
        value={display}
        onChange={(e) => handleChange(e.target.value)}
        onFocus={handleFocus}
        onBlur={handleBlur}
        className={`${className} ${prefix && value !== undefined && value !== null ? 'pl-6' : ''}`}
        placeholder={placeholder}
      />
    </div>
  );
}
