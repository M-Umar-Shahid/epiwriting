import { useEffect, useState } from "react";
import { useParams, useNavigate } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { ArrowLeft, Check } from "lucide-react";
import { toast } from "@override/components/ui/toaster";
import { useAuth } from "@chainlit/react-client";

interface PriceDetail {
  price: string;
  stripePriceId: string;
}

interface Plan {
  interval: string;
  intervalCount: number;
  price: {
    usd: PriceDetail;
    brl: PriceDetail;
  };
}

interface Disease {
  id: string;
  name: string;
  description: string;
  category: string;
  plans: Plan[];
}

const Plans = () => {
  const { data: authConfig, user } = useAuth();
  const { diseaseId } = useParams();
  const navigate = useNavigate();
  const [disease, setDisease] = useState<Disease | null>(null);
  const [selectedPlan, setSelectedPlan] = useState<Plan | null>(null);
  const [loading, setLoading] = useState(true);
  const [currency, setCurrency] = useState<"usd" | "brl">("usd");
  const [isProcessing, setIsProcessing] = useState(false); 

  // Detect user locale and set currency
  useEffect(() => {
    const lang = navigator.language.toLowerCase();
    if (lang.includes("pt") || lang.includes("br")) setCurrency("brl");
  }, []);

  // Fetch disease data
  useEffect(() => {
    const fetchDisease = async () => {
      try {
        const res = await fetch(`http://localhost:8001/api/v1/diseases`);
        if (!res.ok) throw new Error("Failed to fetch diseases");
        const all = await res.json();
        const found = all.find((d: Disease) => d.id === diseaseId);
        if (found) setDisease(found);
      } catch (e) {
        console.error(e);
      } finally {
        setLoading(false);
      }
    };
    fetchDisease();
  }, [diseaseId]);

  // Currency formatter
  const formatCurrency = (val: string) =>
    new Intl.NumberFormat(currency === "usd" ? "en-US" : "pt-BR", {
      style: "currency",
      currency: currency.toUpperCase(),
    }).format(parseFloat(val));

  // Handle checkout redirect
  const handleProceedToPayment = async () => {
    if (!selectedPlan) return toast.error("Select a plan first");
    if (!user?.identifier) return toast.error("User email not found");
    if (isProcessing) return;

    setIsProcessing(true);
  
    try {
      const priceId = selectedPlan.price[currency].stripePriceId; 
      if (!priceId) {
        toast.error("Stripe price ID missing");
        setIsProcessing(false);
        return;
      }
  
      toast.success("Redirecting to payment...");
  
      const res = await fetch("http://localhost:8001/api/stripe/checkout", {
        method: "POST",
        headers: { "Content-Control": "no-cache", "Content-Type": "application/json" },
        body: JSON.stringify({
          price_id: priceId,
          customer_email: user.identifier,
          disease_id: diseaseId,
          timestamp: Date.now(),
        }),
      });
  
      const data = await res.json();
      if (res.ok && data.url) {
        window.location.href = data.url;
      } else {
        toast.error(data.detail || "Failed to create session");
        setIsProcessing(false); 
      }
    } catch (err) {
      console.error(err);
      toast.error("Error creating checkout session");
      setIsProcessing(false);
    }
  };

  // ✅ Sort plans in correct order: Monthly -> 6-Month -> Yearly
  const sortedPlans = disease?.plans ? [...disease.plans].sort((a, b) => {
    // Monthly (intervalCount = 1) comes first
    if (a.interval === 'month' && a.intervalCount === 1) return -1;
    if (b.interval === 'month' && b.intervalCount === 1) return 1;
    
    // 6-month (intervalCount = 6) comes second
    if (a.interval === 'month' && a.intervalCount === 6) return -1;
    if (b.interval === 'month' && b.intervalCount === 6) return 1;
    
    // Yearly comes last
    if (a.interval === 'year') return 1;
    if (b.interval === 'year') return -1;
    
    return 0;
  }) : [];

  if (loading)
    return (
      <div className="text-center py-20 text-muted-foreground">Loading...</div>
    );

  if (!disease)
    return (
      <div className="text-center py-20 text-red-500">Disease not found.</div>
    );

  return (
    <div className="min-h-screen bg-gradient-to-br from-background via-primary/5 to-accent/5">
      {/* Header */}
      <header className="border-b bg-card/50 backdrop-blur-sm">
        <div className="container mx-auto px-4 py-4">
          <Button
            variant="ghost"
            onClick={() => navigate("/dashboard")}
            size="sm"
          >
            <ArrowLeft className="w-4 h-4 mr-2" />
            Back
          </Button>
        </div>
      </header>

      {/* Main Content */}
      <main className="container mx-auto px-4 py-12">
        <div className="max-w-4xl mx-auto">
          {/* Disease Info */}
          <div className="text-center mb-12">
            <Badge variant="secondary" className="mb-4">
              {disease.category}
            </Badge>
            <h1 className="text-4xl font-bold mb-4">{disease.name}</h1>
            <p className="text-muted-foreground text-lg">
              {disease.description}
            </p>
          </div>

          {/* Pricing Plans */}
          <div className="grid md:grid-cols-3 gap-6 mb-8">
            {sortedPlans.map((plan) => {
              const price = plan.price[currency];
              const label =
                plan.interval === "year"
                  ? "Yearly"
                  : plan.interval === "month" && plan.intervalCount === 6
                  ? "6-Month"
                  : "Monthly";

              const isSelected = selectedPlan === plan;

              // Per-month breakdown
              const perMonth =
                plan.interval === "year"
                  ? parseFloat(price.price) / 12
                  : plan.interval === "month" && plan.intervalCount === 6
                  ? parseFloat(price.price) / 6
                  : parseFloat(price.price);

              // Display billing note
              const billingNote =
                plan.interval === "year"
                  ? `Billed annually (${formatCurrency(price.price)} total)`
                  : plan.interval === "month" && plan.intervalCount === 6
                  ? `Billed every 6 months (${formatCurrency(
                      price.price
                    )} total)`
                  : "Billed monthly";

              return (
                <Card
                  key={`${plan.interval}-${plan.intervalCount}`} // ✅ Better unique key
                  onClick={() => !isProcessing && setSelectedPlan(plan)}
                  className={`relative cursor-pointer transition-all duration-300 p-6 text-center ${
                    isProcessing ? "opacity-50 cursor-not-allowed" : ""
                  } ${
                    isSelected
                      ? "ring-2 ring-primary shadow-lg scale-105"
                      : "hover:shadow-md hover:scale-102"
                  }`}
                >
                  {/* Best Value Badge */}
                  {plan.interval === "year" && (
                    <div className="absolute -top-3 left-1/2 transform -translate-x-1/2">
                      <Badge className="bg-accent text-accent-foreground">
                        Best Value
                      </Badge>
                    </div>
                  )}

                  <h3 className="text-2xl font-semibold">{label}</h3>
                  <div className="mt-6 space-y-3">
                    <div>
                      <div className="text-4xl font-bold text-primary">
                        {formatCurrency(perMonth.toFixed(2))}
                      </div>
                      <div className="text-muted-foreground text-sm">
                        per month
                      </div>
                    </div>

                    <div className="text-sm text-muted-foreground">
                      {billingNote}
                    </div>

                    {isSelected && (
                      <div className="flex items-center justify-center text-primary pt-2">
                        <Check className="w-5 h-5 mr-2" />
                        <span className="font-medium">Selected</span>
                      </div>
                    )}
                  </div>
                </Card>
              );
            })}
          </div>

          {/* Order Summary */}
          {selectedPlan && (
            <Card className="p-6 mt-6 space-y-4 border-primary/20 bg-primary/5">
              <h3 className="text-xl font-semibold">Order Summary</h3>
              <div className="flex justify-between">
                <span>Research Focus:</span>
                <span>{disease.name}</span>
              </div>
              <div className="flex justify-between">
                <span>Plan:</span>
                <span>
                  {selectedPlan.intervalCount === 1 ? '' : `${selectedPlan.intervalCount} `}
                  {selectedPlan.interval === 'year' ? 'Year' : 
                   selectedPlan.interval === 'month' && selectedPlan.intervalCount === 6 ? 'Months' : 
                   'Month'}
                </span>
              </div>
              <div className="flex justify-between">
                <span>Total:</span>
                <span className="font-bold text-primary">
                  {formatCurrency(selectedPlan.price[currency].price)}
                </span>
              </div>
              <Button 
                className="w-full mt-4" 
                onClick={handleProceedToPayment}
                disabled={isProcessing}
              >
                {isProcessing ? "Processing..." : "Proceed to Payment"}
              </Button>
            </Card>
          )}
        </div>
      </main>
    </div>
  );
};

export default Plans;