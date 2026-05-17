"use client";

import ActionQueue from "@/components/dashboard/ActionQueue";
import { useDashboardContext } from "@/contexts/DashboardContext";

export default function ActionsPage() {
  const { refreshKey } = useDashboardContext();

  return (
    <div className="max-w-[1200px] mx-auto space-y-4">
      <div>
        <h2 className="text-lg font-semibold text-foreground">Remediation Actions</h2>
        <p className="text-xs text-muted-foreground">Automated and manual response actions triggered by alerts</p>
      </div>

      <ActionQueue refreshKey={refreshKey} />
    </div>
  );
}
