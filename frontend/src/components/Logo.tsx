export function Logo({ size = 28 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden="true">
      <defs>
        <linearGradient id="lg" x1="0" x2="1" y1="0" y2="1">
          <stop offset="0" stopColor="#22D3EE" />
          <stop offset="1" stopColor="#3B82F6" />
        </linearGradient>
      </defs>
      <path d="M9 10.5l7-4 7 4v11l-7 4-7-4z" fill="none" stroke="url(#lg)" strokeWidth="2" strokeLinejoin="round" />
      <path d="M14 12.5l5.5 3.5-5.5 3.5z" fill="url(#lg)" />
    </svg>
  );
}
