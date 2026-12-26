interface StepItem {
  id: string;
  label: string;
}

interface Props {
  steps: StepItem[];
  currentStep: string;
  completedSteps: string[];
  canNavigate: boolean;
  maxReachableIndex: number;
  onSelectStep: (stepId: string) => void;
}

export function StepIndicator({
  steps,
  currentStep,
  completedSteps,
  canNavigate,
  maxReachableIndex,
  onSelectStep,
}: Props) {
  const currentIdx = Math.max(0, steps.findIndex((s) => s.id === currentStep));
  const pct = Math.round(((currentIdx + 1) / steps.length) * 100);

  return (
    <div className="mb-7">
      <div className="mb-2.5 flex items-center justify-between text-xs">
        <span className="text-slate-500">
          Paso <strong className="text-slate-900">{currentIdx + 1}</strong> de {steps.length}
          <span className="mx-1.5 text-slate-300">·</span>
          <strong className="text-emerald-700">{steps[currentIdx]?.label}</strong>
        </span>
        <span className="font-mono text-[11px] text-slate-500">{pct}%</span>
      </div>

      <div className="h-1.5 w-full overflow-hidden rounded-full bg-slate-200/80">
        <div
          className="h-full rounded-full bg-gradient-to-r from-emerald-500 via-teal-500 to-sky-500 transition-all duration-500 ease-out"
          style={{ width: `${pct}%` }}
        />
      </div>

      <nav aria-label="Pasos de configuración" className="mt-4 flex flex-wrap gap-1.5">
        {steps.map((s, idx) => {
          const done = completedSteps.includes(s.id);
          const active = s.id === currentStep;
          const isUnlocked = canNavigate && idx > 0 && (done || idx <= maxReachableIndex);

          return (
            <button
              key={s.id}
              type="button"
              disabled={!isUnlocked || active}
              onClick={() => isUnlocked && onSelectStep(s.id)}
              title={isUnlocked ? `Ir a ${s.label}` : s.label}
              className={`inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-[11px] font-medium transition ${
                active
                  ? "bg-emerald-50 text-emerald-800 ring-1 ring-emerald-500/40"
                  : done
                  ? isUnlocked
                    ? "bg-slate-100 text-emerald-700 hover:bg-emerald-50 cursor-pointer"
                    : "bg-slate-100 text-emerald-700/80"
                  : isUnlocked
                  ? "bg-slate-100 text-slate-700 hover:bg-slate-200/80 cursor-pointer"
                  : "bg-slate-100/70 text-slate-400 cursor-default"
              }`}
            >
              {done && !active && (
                <svg className="h-3 w-3 text-emerald-600" viewBox="0 0 20 20" fill="currentColor" aria-hidden="true">
                  <path
                    fillRule="evenodd"
                    d="M16.704 5.29a1 1 0 010 1.415l-7.25 7.25a1 1 0 01-1.415 0l-3.25-3.25a1 1 0 111.415-1.415l2.543 2.543 6.542-6.543a1 1 0 011.415 0z"
                    clipRule="evenodd"
                  />
                </svg>
              )}
              <span>{s.label}</span>
            </button>
          );
        })}
      </nav>
    </div>
  );
}
