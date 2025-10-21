import { useEffect } from "react";
import { useSearchParams, useNavigate } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { CheckCircle } from "lucide-react";
import { Card } from "@/components/ui/card";

const Success = () => {
  const [searchParams] = useSearchParams();
  const sessionId = searchParams.get("session_id");
  const navigate = useNavigate();

  useEffect(() => {
    // Optionally, verify the session on backend
    // fetch(`http://localhost:8001/api/checkout/verify?session_id=${sessionId}`)
  }, [sessionId]);

  return (
    <div className="min-h-screen flex items-center justify-center bg-gradient-to-br from-green-50 to-emerald-100">
      <Card className="max-w-lg text-center p-8 shadow-xl border border-green-200 bg-white">
        <CheckCircle className="text-green-600 w-20 h-20 mx-auto mb-4" />
        <h1 className="text-3xl font-bold text-green-700 mb-2">Payment Successful 🎉</h1>
        <p className="text-muted-foreground mb-6">
          Thank you for subscribing! Your payment has been confirmed.
        </p>

        <div className="space-y-2 text-sm text-gray-600">
          <p><strong>Session ID:</strong> {sessionId}</p>
          <p>Your subscription is now active. You can start using the chatbot assistant!</p>
        </div>

        <div className="mt-8 flex justify-center gap-4">
          <Button onClick={() => navigate("/dashboard")} variant="outline">
            Back to Dashboard
          </Button>
          <Button onClick={() => navigate("/chatbot")}>Go to Chatbot</Button>
        </div>
      </Card>
    </div>
  );
};

export default Success;
