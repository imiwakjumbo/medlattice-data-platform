import type { SVGProps } from "react";

export type IconProps = SVGProps<SVGSVGElement> & { title?: string };



function base({ title, ...props }: IconProps) {
  return {
    width: 18,
    height: 18,
    viewBox: "0 0 24 24",
    fill: "none",
    stroke: "currentColor",
    strokeWidth: 1.8,
    strokeLinecap: "round" as const,
    strokeLinejoin: "round" as const,
    "aria-hidden": title ? undefined : true,
    role: title ? "img" : undefined,
    ...props,
  };
}

export const Icons = {
  overview: (p: IconProps) => (
    <svg {...base(p)}>{p.title && <title>{p.title}</title>}<rect x="3" y="3" width="7" height="9" rx="1.5" /><rect x="14" y="3" width="7" height="5" rx="1.5" /><rect x="14" y="12" width="7" height="9" rx="1.5" /><rect x="3" y="16" width="7" height="5" rx="1.5" /></svg>
  ),
  upload: (p: IconProps) => (
    <svg {...base(p)}>{p.title && <title>{p.title}</title>}<path d="M12 16V4" /><path d="m7 9 5-5 5 5" /><path d="M4 16v3a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-3" /></svg>
  ),
  queue: (p: IconProps) => (
    <svg {...base(p)}>{p.title && <title>{p.title}</title>}<path d="M9 6h11" /><path d="M9 12h11" /><path d="M9 18h11" /><path d="m3 6 1.5 1.5L7 5" /><path d="m3 12 1.5 1.5L7 11" /><path d="m3 18 1.5 1.5L7 17" /></svg>
  ),
  fhir: (p: IconProps) => (
    <svg {...base(p)}>{p.title && <title>{p.title}</title>}<path d="M8 3H6a2 2 0 0 0-2 2v2" /><path d="M16 3h2a2 2 0 0 1 2 2v2" /><path d="M8 21H6a2 2 0 0 1-2-2v-2" /><path d="M16 21h2a2 2 0 0 0 2-2v-2" /><path d="M12 7v10" /><path d="M7 12h10" /></svg>
  ),
  analytics: (p: IconProps) => (
    <svg {...base(p)}>{p.title && <title>{p.title}</title>}<path d="M4 20V10" /><path d="M10 20V4" /><path d="M16 20v-7" /><path d="M22 20H2" /></svg>
  ),
  audit: (p: IconProps) => (
    <svg {...base(p)}>{p.title && <title>{p.title}</title>}<path d="M12 3l7 3v5c0 5-3.5 8.5-7 10-3.5-1.5-7-5-7-10V6z" /><path d="m9 12 2 2 4-4" /></svg>
  ),
  help: (p: IconProps) => (
    <svg {...base(p)}>{p.title && <title>{p.title}</title>}<circle cx="12" cy="12" r="9" /><path d="M9.5 9.5a2.5 2.5 0 1 1 3.5 2.3c-.7.3-1 .9-1 1.7" /><path d="M12 17h.01" /></svg>
  ),
  check: (p: IconProps) => (
    <svg {...base(p)}>{p.title && <title>{p.title}</title>}<path d="m5 12 5 5L20 7" /></svg>
  ),
  alert: (p: IconProps) => (
    <svg {...base(p)}>{p.title && <title>{p.title}</title>}<path d="M12 9v4" /><path d="M12 17h.01" /><path d="M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z" /></svg>
  ),
  x: (p: IconProps) => (
    <svg {...base(p)}>{p.title && <title>{p.title}</title>}<path d="M18 6 6 18" /><path d="m6 6 12 12" /></svg>
  ),
  info: (p: IconProps) => (
    <svg {...base(p)}>{p.title && <title>{p.title}</title>}<circle cx="12" cy="12" r="9" /><path d="M12 16v-4" /><path d="M12 8h.01" /></svg>
  ),
  user: (p: IconProps) => (
    <svg {...base(p)}>{p.title && <title>{p.title}</title>}<circle cx="12" cy="8" r="4" /><path d="M4 21a8 8 0 0 1 16 0" /></svg>
  ),
  logout: (p: IconProps) => (
    <svg {...base(p)}>{p.title && <title>{p.title}</title>}<path d="M10 17l5-5-5-5" /><path d="M15 12H3" /><path d="M12 3h6a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2h-6" /></svg>
  ),
  download: (p: IconProps) => (
    <svg {...base(p)}>{p.title && <title>{p.title}</title>}<path d="M12 4v12" /><path d="m7 11 5 5 5-5" /><path d="M4 20h16" /></svg>
  ),
  search: (p: IconProps) => (
    <svg {...base(p)}>{p.title && <title>{p.title}</title>}<circle cx="11" cy="11" r="7" /><path d="m21 21-4.3-4.3" /></svg>
  ),
};
