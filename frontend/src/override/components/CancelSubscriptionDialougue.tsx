import { useState } from "react";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter } from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { useTheme } from "@/components/ThemeProvider";
import { STRIPE_CANCEL_SUBSCRIPTION } from "@/override/lib/constants";
import { toast } from "./ui/toaster";
import api from "@/override/api/apiClient";

interface CancelSubscriptionDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  diseaseId: string;
  userEmail: string;
  onCancelled: (diseaseId: string) => void;
}

export default function CancelSubscriptionDialog({
  open,
  onOpenChange,
  diseaseId,
  userEmail,
  onCancelled,
}: CancelSubscriptionDialogProps) {
  const [loading, setLoading] = useState(false);
  const { theme } = useTheme();

  const handleCancel = async () => {
    setLoading(true);
    try {
      await api.post(STRIPE_CANCEL_SUBSCRIPTION, {
        email: userEmail,
        disease_id: diseaseId,
      });

      toast.success("Subscription cancelled successfully!");

      onCancelled(diseaseId);
      onOpenChange(false);
    } catch (err) {
      console.error("Cancel failed:", err);
      toast.error("Failed to cancel subscription. Please try again.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent
        className={`rounded-2xl border ${
          theme === "dark" ? "bg-zinc-900 border-zinc-800" : "bg-white border-gray-200"
        }`}
      >
        <DialogHeader>
          <DialogTitle className="text-center text-lg font-semibold">
            Cancel Subscription?
          </DialogTitle>
        </DialogHeader>

        <p className="text-center text-sm text-muted-foreground">
          Are you sure you want to cancel this subscription? You may lose access to premium features.
        </p>

        <DialogFooter className="flex justify-center gap-3 pt-4">
          <Button
            variant="outline"
            disabled={loading}
            onClick={() => onOpenChange(false)}
            className="w-24"
          >
            No
          </Button>
          <Button
            variant="destructive"
            disabled={loading}
            onClick={handleCancel}
            className="w-24"
          >
            {loading ? "Cancelling..." : "Yes"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
