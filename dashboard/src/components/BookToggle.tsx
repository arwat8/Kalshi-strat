import type { Book } from '../lib/types';

const LABEL: Record<Book, string> = { strict: 'Strict', proxy: 'Proxy' };
const NOTE: Record<Book, string> = {
  strict: 'Official rules: trades only on CME ZQ settlements.',
  proxy: 'Shadow book: also trades on Yahoo ZQ prices (unverified). Measurement only.',
};

export function BookToggle({ value, onChange, proxyCount }: { value: Book; onChange: (b: Book) => void; proxyCount: number }) {
  return (
    <div className="px-4 pt-4">
      <div className="mb-2 text-[13px] font-medium text-muted">Book</div>
      <div className="grid grid-cols-2 rounded-full bg-surface p-1" role="radiogroup" aria-label="Book">
        {(['strict', 'proxy'] as Book[]).map((b) => {
          const on = b === value;
          return (
            <button
              key={b}
              role="radio"
              aria-checked={on}
              onClick={() => onChange(b)}
              className={`rounded-full py-1.5 text-[13px] font-semibold transition-colors ${on ? 'bg-bg text-fg shadow-sm' : 'text-muted'}`}
            >
              {LABEL[b]}
              {b === 'proxy' && proxyCount > 0 ? ` · ${proxyCount}` : ''}
            </button>
          );
        })}
      </div>
      <p className="mt-1.5 text-[11px] leading-snug text-muted">{NOTE[value]}</p>
    </div>
  );
}
