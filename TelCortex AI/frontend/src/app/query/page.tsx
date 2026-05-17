"use client";

import QueryPanel from "@/components/dashboard/QueryPanel";

export default function QueryPage() {
  return (
    <div className="h-[calc(100vh-56px)] -m-3 md:-m-4 lg:-m-6">
      <QueryPanel fullScreen />
    </div>
  );
}
