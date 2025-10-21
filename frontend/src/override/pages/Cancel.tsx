import { Button } from "@/components/ui/button";
import { useNavigate } from "react-router-dom";

export default function Cancel() {
  const navigate = useNavigate();

  return (
    <div className="flex flex-col items-center justify-center min-h-screen bg-background">
      <div className="text-center space-y-6 p-8 rounded-lg border border-border">
        <div className="space-y-2">
          <h1 className="text-4xl font-bold text-foreground">
            Payment Cancelled
          </h1>
          <p className="text-lg text-muted-foreground">
            Your payment was not completed. If you experienced any issues,
            please try again.
          </p>
        </div>
        <Button
          onClick={() => navigate("/plans")}
          className="w-full"
          size="lg"
          variant="default"
        >
          Try Again
        </Button>
      </div>
    </div>
  );
}
