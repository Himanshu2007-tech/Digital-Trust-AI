import React from "react";
import { ShieldCheck, AlertTriangle, HelpCircle, CheckCircle2, XCircle } from "lucide-react";

interface VerificationBannerProps {
  supportingCount: number;
  contradictingCount: number;
}

export function VerificationBanner({
  supportingCount,
  contradictingCount,
}: VerificationBannerProps) {
  const isVerified = supportingCount > contradictingCount;
  const isContradicted = !isVerified && contradictingCount > supportingCount;

  const containerStyle = isVerified
    ? "border-emerald-500/40 bg-gradient-to-br from-emerald-500/15 via-teal-500/5 to-cyan-500/10 dark:from-emerald-950/60 dark:via-slate-900/90 dark:to-teal-950/50 shadow-emerald-500/10"
    : isContradicted
    ? "border-rose-500/40 bg-gradient-to-br from-rose-500/15 via-red-500/5 to-amber-500/10 dark:from-rose-950/60 dark:via-slate-900/90 dark:to-slate-950/80 shadow-rose-500/10"
    : "border-amber-500/35 bg-gradient-to-br from-slate-100 via-amber-500/5 to-slate-200/70 dark:from-slate-900/95 dark:via-slate-900/85 dark:to-amber-950/40 shadow-slate-900/10";

  const orbStyle = isVerified
    ? "bg-emerald-500/20"
    : isContradicted
    ? "bg-rose-500/20"
    : "bg-amber-500/15";

  const iconBoxStyle = isVerified
    ? "bg-emerald-500/15 border-emerald-500/40 text-emerald-600 dark:text-emerald-300 shadow-emerald-500/20"
    : isContradicted
    ? "bg-rose-500/15 border-rose-500/40 text-rose-600 dark:text-rose-300 shadow-rose-500/20"
    : "bg-amber-500/15 border-amber-500/40 text-amber-600 dark:text-amber-300 shadow-amber-500/15";

  const titleGradient = isVerified
    ? "from-emerald-600 via-teal-500 to-cyan-600 dark:from-emerald-300 dark:via-teal-200 dark:to-cyan-300"
    : isContradicted
    ? "from-rose-600 via-red-500 to-amber-500 dark:from-rose-300 dark:via-red-300 dark:to-amber-200"
    : "from-slate-800 via-slate-600 to-amber-600 dark:from-white dark:via-slate-200 dark:to-amber-300";

  const pillDot = isVerified
    ? "bg-emerald-500"
    : isContradicted
    ? "bg-rose-500"
    : "bg-amber-500";

  const subtitle = isVerified
    ? `Verified because supporting arguments (${supportingCount}) exceed contradicting arguments (${contradictingCount}).`
    : isContradicted
    ? `Marked unverified because contradicting arguments (${contradictingCount}) exceed supporting arguments (${supportingCount}).`
    : `Marked unverified because supporting (${supportingCount}) and contradicting (${contradictingCount}) arguments lack clear confirmation.`;

  return (
    <div
      className={`relative overflow-hidden rounded-2xl border p-5 sm:p-6 shadow-lg transition-all ${containerStyle}`}
    >
      {/* Decorative ambient glows */}
      <div
        className={`pointer-events-none absolute -top-14 -right-14 h-52 w-52 rounded-full blur-3xl ${orbStyle}`}
      />
      <div
        className={`pointer-events-none absolute -bottom-16 -left-12 h-44 w-44 rounded-full blur-3xl opacity-70 ${orbStyle}`}
      />

      <div className="relative flex flex-col md:flex-row md:items-center md:justify-between gap-5">
        <div className="flex items-start sm:items-center gap-4">
          <div
            className={`flex h-12 w-12 sm:h-14 sm:w-14 shrink-0 items-center justify-center rounded-xl border shadow-inner ${iconBoxStyle}`}
          >
            {isVerified ? (
              <ShieldCheck className="h-6 w-6 sm:h-7 sm:w-7" />
            ) : isContradicted ? (
              <AlertTriangle className="h-6 w-6 sm:h-7 sm:w-7" />
            ) : (
              <HelpCircle className="h-6 w-6 sm:h-7 sm:w-7" />
            )}
          </div>

          <div className="space-y-1">
            <div className="inline-flex items-center gap-2 rounded-full border border-slate-300/60 dark:border-slate-700/80 bg-white/60 dark:bg-slate-900/60 px-2.5 py-0.5 backdrop-blur-sm">
              <span className={`h-2 w-2 rounded-full animate-pulse ${pillDot}`} />
              <span className="text-[10px] font-bold uppercase tracking-[0.18em] text-slate-600 dark:text-slate-300">
                Verification Decision
              </span>
            </div>

            <h2
              className={`text-2xl sm:text-3xl md:text-4xl font-black tracking-tight uppercase leading-tight bg-gradient-to-r bg-clip-text text-transparent ${titleGradient}`}
            >
              {isVerified ? "VERIFIED" : "UNVERIFIED"}
            </h2>

            <p className="text-xs font-medium text-slate-600 dark:text-slate-300 max-w-xl">
              {subtitle}
            </p>
          </div>
        </div>

        {/* Clean argument tally badge without graphs */}
        <div className="flex items-center gap-3 self-start md:self-center rounded-xl border border-slate-200/80 dark:border-slate-700/80 bg-white/75 dark:bg-slate-950/60 px-4 py-3 backdrop-blur-sm shadow-sm">
          <div className="flex items-center gap-2 pr-3 border-r border-slate-200 dark:border-slate-800">
            <CheckCircle2 className="h-4 w-4 text-emerald-600 dark:text-emerald-400" />
            <div>
              <span className="text-[10px] uppercase tracking-wider text-slate-400 block">
                Support
              </span>
              <span className="text-lg font-extrabold font-mono text-emerald-700 dark:text-emerald-300 leading-tight">
                {supportingCount}
              </span>
            </div>
          </div>

          <div className="flex items-center gap-2 pl-1">
            <XCircle className="h-4 w-4 text-rose-600 dark:text-rose-400" />
            <div>
              <span className="text-[10px] uppercase tracking-wider text-slate-400 block">
                Contradict
              </span>
              <span className="text-lg font-extrabold font-mono text-rose-700 dark:text-rose-300 leading-tight">
                {contradictingCount}
              </span>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
