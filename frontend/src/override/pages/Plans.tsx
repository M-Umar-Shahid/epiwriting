import { useEffect, useState } from "react";
import { useParams, useNavigate } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { ArrowLeft, Check } from "lucide-react";
import { toast } from "@override/components/ui/toaster";

interface Plan {
  id: string;
  interval: "month" | "year";
  intervalCount: number;
  stripePriceId: string;
  currency: "USD" | "BRL";
  amount: number;
}

interface Disease {
  id: string;
  name: string;
  description: string;
  category: string;
  plans: Plan[];
}

const Plans = () => {
  const { diseaseId } = useParams();
  const navigate = useNavigate();
  const [disease, setDisease] = useState<Disease | null>(null);
  const [selectedPlan, setSelectedPlan] = useState<Plan | null>(null);
  const [loading, setLoading] = useState(true);
  const [currency, setCurrency] = useState<"USD" | "BRL">("USD");

  useEffect(() => {
    const lang = navigator.language.toLowerCase();
    if (lang.includes("pt") || lang.includes("br")) {
      setCurrency("BRL");
    } else {
      setCurrency("USD");
    }
  }, []);

  useEffect(() => {
    const fetchDisease = async () => {
      try {
        const res = await fetch(`http://localhost:8001/api/diseases`);
        if (!res.ok) throw new Error("Failed to fetch diseases");

        const allDiseases = await res.json();
        const found = allDiseases.find((d: Disease) => d.id === diseaseId);

        if (found) setDisease(found);
        else console.error("Disease not found:", diseaseId);
      } catch (err) {
        console.error("Error fetching disease:", err);
      } finally {
        setLoading(false);
      }
    };

    fetchDisease();
  }, [diseaseId]);

  const formatCurrency = (value: number) =>
    new Intl.NumberFormat(currency === "USD" ? "en-US" : "pt-BR", {
      style: "currency",
      currency,
    }).format(value);

    const handleProceedToPayment = async () => {
      if (!selectedPlan) {
        toast.error("Please select a subscription plan");
        return;
      }
    
      try {
        toast.success("Redirecting to payment...");
    
        const res = await fetch("http://localhost:8001/api/checkout", {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
          },
          body: JSON.stringify({
            price_id: selectedPlan.stripePriceId,
            customer_email: "user@example.com",
          }),
        });
    
        const data = await res.json();
        if (data.url) window.location.href = data.url;
        else toast.error("Unable to start payment session");
      } catch (error) {
        console.error("Checkout error:", error);
        toast.error("Something went wrong while creating checkout session");
      }
    };
    
    
  if (loading) {
    return <div className="text-center py-20 text-muted-foreground">Loading...</div>;
  }

  if (!disease) {
    return <div className="text-center py-20 text-red-500">Disease not found.</div>;
  }

  const filteredPlans = disease.plans.filter((p) => p.currency === currency);

  filteredPlans.sort((a, b) => a.intervalCount - b.intervalCount);

  return (
    <div className="min-h-screen bg-gradient-to-br from-background via-primary/5 to-accent/5">
      <header className="border-b bg-card/50 backdrop-blur-sm">
        <div className="container mx-auto px-4 py-4">
          <Button variant="ghost" onClick={() => navigate("/dashboard")} size="sm">
            <ArrowLeft className="w-4 h-4 mr-2" />
            Back to Dashboard
          </Button>
        </div>
      </header>

      <main className="container mx-auto px-4 py-12">
        <div className="max-w-4xl mx-auto">
          <div className="text-center mb-12">
            <Badge variant="secondary" className="mb-4">
              {disease.category}
            </Badge>
            <h1 className="text-4xl font-bold mb-4">{disease.name}</h1>
            <p className="text-muted-foreground text-lg">{disease.description}</p>
          </div>

          <div className="grid md:grid-cols-3 gap-6 mb-8">
            {filteredPlans.map((plan) => {
              const isSelected = selectedPlan?.id === plan.id;
              const label =
                plan.interval === "year"
                  ? "Yearly"
                  : plan.intervalCount === 6
                  ? "6-Month"
                  : "Monthly";

              const perMonth =
                plan.interval === "year"
                  ? plan.amount / 12
                  : plan.intervalCount === 6
                  ? plan.amount / 6
                  : plan.amount;

              return (
                <Card
                  key={plan.id}
                  className={`relative cursor-pointer transition-all duration-300 ${
                    isSelected
                      ? "ring-2 ring-primary shadow-lg scale-105"
                      : "hover:shadow-md hover:scale-102"
                  }`}
                  onClick={() => setSelectedPlan(plan)}
                >
                  {plan.interval === "year" && (
                    <div className="absolute -top-3 left-1/2 transform -translate-x-1/2">
                      <Badge className="bg-accent text-accent-foreground">Best Value</Badge>
                    </div>
                  )}

                  <div className="text-center p-6">
                    <h3 className="text-2xl font-semibold">{label}</h3>
                    <div className="mt-6 space-y-3">
                      <div>
                        <div className="text-4xl font-bold text-primary">
                          {formatCurrency(perMonth)}
                        </div>
                        <div className="text-muted-foreground text-sm">per month</div>
                      </div>

                      {plan.interval !== "month" && (
                        <div className="text-sm text-muted-foreground">
                          {formatCurrency(plan.amount)} billed{" "}
                          {plan.interval === "year" ? "annually" : "every 6 months"}
                        </div>
                      )}

                      {isSelected && (
                        <div className="flex items-center justify-center text-primary pt-2">
                          <Check className="w-5 h-5 mr-2" />
                          <span className="font-medium">Selected</span>
                        </div>
                      )}
                    </div>
                  </div>
                </Card>
              );
            })}
          </div>

          {selectedPlan && (
            <Card className="bg-primary/5 border-2 border-primary/20 animate-fade-in p-6 space-y-6">
              <h3 className="text-2xl font-semibold">Order Summary</h3>
              <p className="text-sm text-muted-foreground">Review your subscription details</p>

              <div className="space-y-3">
                <div className="flex justify-between py-2">
                  <span className="text-muted-foreground">Research Focus:</span>
                  <span className="font-semibold">{disease.name}</span>
                </div>
                <div className="flex justify-between py-2">
                  <span className="text-muted-foreground">Subscription Plan:</span>
                  <span className="font-semibold">
                    {selectedPlan.interval === "year"
                      ? "Yearly"
                      : selectedPlan.intervalCount === 6
                      ? "6-Month"
                      : "Monthly"}
                  </span>
                </div>
                <div className="flex justify-between py-2">
                  <span className="text-muted-foreground">Category:</span>
                  <Badge variant="outline">{disease.category}</Badge>
                </div>
              </div>

              <div className="flex justify-between items-center text-xl font-bold pt-4 border-t-2">
                <span>Total Amount:</span>
                <span className="text-primary text-2xl">
                  {formatCurrency(selectedPlan.amount)}
                </span>
              </div>

              <Button className="w-full" size="lg" onClick={handleProceedToPayment}>
                Proceed to Payment
              </Button>
            </Card>
          )}
        </div>
      </main>
    </div>
  );
};

export default Plans;
