import { Link } from "react-router-dom";
import { EmptyState, Panel } from "@/components/ui";

export function NotFoundPage() {
  return (
    <Panel className="mx-auto mt-10 max-w-lg">
      <EmptyState
        title="Page not found"
        description="The workspace route you requested does not exist."
        action={
          <Link to="/" className="text-[13px] font-medium text-accent hover:underline">
            Return to overview
          </Link>
        }
      />
    </Panel>
  );
}
