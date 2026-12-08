import { AntProvider } from "@/components/ui/ant-provider";
import { TooltipProvider } from "@/components/ui/tooltip";
import { AppRoutes } from "@/router";

export function App() {
  return (
    <AntProvider>
      <TooltipProvider>
        <AppRoutes />
      </TooltipProvider>
    </AntProvider>
  );
}
