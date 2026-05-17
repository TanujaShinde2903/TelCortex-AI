import Image from "next/image";
import { cn } from "@/lib/utils";

export type TelcortexLogoVariant = "mobile" | "sidebarExpanded" | "sidebarCollapsed" | "login";

const variantClasses: Record<TelcortexLogoVariant, string> = {
  mobile: "h-14 w-auto",
  sidebarExpanded: "w-full h-auto",
  sidebarCollapsed: "h-10 w-auto",
  login: "h-20 w-auto",
};

const wrapperClasses: Record<TelcortexLogoVariant, string> = {
  mobile: "px-2 py-1",
  sidebarExpanded: "px-2 py-1.5 w-full",
  sidebarCollapsed: "p-1",
  login: "px-3 py-2",
};

const defaultAlt: Record<TelcortexLogoVariant, string> = {
  mobile: "TelCortex AI — open user guide",
  sidebarExpanded: "TelCortex AI — open user guide",
  sidebarCollapsed: "TelCortex AI — open user guide",
  login: "TelCortex AI — Telecom Intelligence",
};

type Props = {
  variant: TelcortexLogoVariant;
  alt?: string;
  className?: string;
  priority?: boolean;
};

export default function TelcortexLogo({ variant, alt, className, priority = true }: Props) {
  return (
    <span
      className={cn(
        "inline-flex items-center justify-center rounded-lg bg-white shadow-sm overflow-hidden",
        "ring-1 ring-black/[0.06] dark:ring-white/20",
        wrapperClasses[variant],
      )}
    >
      <Image
        src="/logo.png"
        alt={alt ?? defaultAlt[variant]}
        width={1536}
        height={1024}
        className={cn("telcortex-logo-mark", variantClasses[variant], className)}
        priority={priority}
      />
    </span>
  );
}
