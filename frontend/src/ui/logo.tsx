/** The supplied Artioq mark, redrawn as vector paths so it stays sharp and follows the theme. */
export function Mark({ size = 28 }: { size?: number }) {
  return <svg width={size} height={size * 468 / 594} viewBox="696 551 594 468" aria-hidden focusable="false">
    <path fill="var(--logo)" d="M966 551l129 223-63 52-66-114-177 306h-93z" />
    <path fill="#04c1a9" d="M906 865l60 49 199-165-31-34 155-25-42 156-32-36-67 56 88 152h-94l-57-100-119 100-100-83z" />
  </svg>
}
export function Logo({ size = 28 }: { size?: number }) { return <span className="logo"><Mark size={size} /><span>Artioq</span></span> }
