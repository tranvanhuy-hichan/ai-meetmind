/** Flat drawing used on the home and sign-in pages: a camera, a live subtitle and the minutes it turns into. */
export function HeroArt() {
  return (
    <svg className="hero-art" viewBox="0 0 270 172" fill="none" aria-hidden="true">
      <rect x="78" y="44" width="122" height="88" rx="18" fill="#5f42e7" />
      <path d="M200 78l44-25v70l-44-25z" fill="#5f42e7" />
      <path d="M126 70l32 18-32 18z" fill="#fff" />
      <path d="M36 18h78a16 16 0 0116 16v20a16 16 0 01-16 16H58l-16 14V70h-6a16 16 0 01-16-16V34a16 16 0 0116-16z" fill="#fff" />
      <rect x="36" y="34" width="54" height="7" rx="3.5" fill="#5f42e7" />
      <rect x="36" y="48" width="76" height="7" rx="3.5" fill="#cabdfb" />
      <rect x="148" y="104" width="62" height="60" rx="13" fill="#0e7c49" />
      <path d="M160 123l5 5 8-9M160 144l5 5 8-9" stroke="#fff" strokeWidth="4" strokeLinecap="round" strokeLinejoin="round" />
      <path d="M182 124h16M182 145h16" stroke="#a9dcc0" strokeWidth="5" strokeLinecap="round" />
      <path d="M212 28l5-17M226 34l14-12M232 46l17-3" stroke="#b84419" strokeWidth="5" strokeLinecap="round" />
    </svg>
  );
}
