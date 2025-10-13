import { useState } from "react";
import { useParams, useNavigate } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { diseases } from "@/data/diseases";
import { ArrowLeft, Check } from "lucide-react";
import { toast } from "sonner";

const Plans = () => {
  const { diseaseId } = useParams();
  const navigate = useNavigate();
  const [selectedPlan, setSelectedPlan] = useState<string | null>(null);

  const disease = diseases.find((d) => d.id === Number(diseaseId));
  console.log(diseaseId);
  if (!disease) {
    return (
      <div className="min-h-screen flex items-center justify-center">
        <p>Disease not found</p>
      </div>
    );
  }
  debugger
  const handleProceedToPayment = () => {
    if (!selectedPlan) {
      toast.error("Please select a subscription plan");
      return;
    }
    // Mock payment - in production, this would integrate with Stripe
    toast.success("Proceeding to payment...");
    setTimeout(() => {
      localStorage.setItem("subscription", JSON.stringify({ disease: disease.name, plan: selectedPlan }));
      navigate(`/chatbot?disease=${disease.name}&plan=${selectedPlan}`);
    }, 1000);
  };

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
            {disease.plans.map((plan) => {
              const isSelected = selectedPlan === plan.duration;
              const isBestValue = plan.duration === "Yearly";
              const monthlyEquivalent = plan.duration === "Yearly" 
                ? plan.price / 12 
                : plan.duration === "6-Month" 
                ? plan.price / 6 
                : plan.price;

              return (
                <Card
                  key={plan.duration}
                  className={`relative cursor-pointer transition-all duration-300 ${
                    isSelected
                      ? "ring-2 ring-primary shadow-lg scale-105"
                      : "hover:shadow-md hover:scale-102"
                  }`}
                  onClick={() => setSelectedPlan(plan.duration)}
                >
                  {isBestValue && (
                    <div className="absolute -top-3 left-1/2 transform -translate-x-1/2">
                      <Badge className="bg-accent text-accent-foreground">Best Value</Badge>
                    </div>
                  )}
                  <CardHeader className="text-center">
                    <CardTitle className="text-2xl">{plan.duration}</CardTitle>
                    {plan.savings && (
                      <Badge variant="secondary" className="mt-2">
                        {plan.savings}
                      </Badge>
                    )}
                  </CardHeader>
                  <CardContent className="text-center space-y-4">
                    <div>
                      <div className="text-4xl font-bold text-primary">${monthlyEquivalent.toFixed(2)}</div>
                      <div className="text-muted-foreground text-sm">per month</div>
                    </div>
                    {plan.duration !== "Monthly" && (
                      <div className="text-sm text-muted-foreground">
                        ${plan.price} billed {plan.duration === "Yearly" ? "annually" : "every 6 months"}
                      </div>
                    )}
                    {isSelected && (
                      <div className="flex items-center justify-center text-primary pt-2">
                        <Check className="w-5 h-5 mr-2" />
                        <span className="font-medium">Selected</span>
                      </div>
                    )}
                  </CardContent>
                </Card>
              );
            })}
          </div>

          {selectedPlan && (
            <Card className="bg-primary/5 border-2 border-primary/20 animate-fade-in">
              <CardHeader>
                <CardTitle className="text-2xl">Order Summary</CardTitle>
                <CardDescription>Review your subscription details</CardDescription>
              </CardHeader>
              <CardContent className="space-y-6">
                <div className="space-y-3">
                  <div className="flex justify-between py-2">
                    <span className="text-muted-foreground">Research Focus:</span>
                    <span className="font-semibold">{disease.name}</span>
                  </div>
                  <div className="flex justify-between py-2">
                    <span className="text-muted-foreground">Subscription Plan:</span>
                    <span className="font-semibold">{selectedPlan}</span>
                  </div>
                  <div className="flex justify-between py-2">
                    <span className="text-muted-foreground">Category:</span>
                    <Badge variant="outline">{disease.category}</Badge>
                  </div>
                </div>
                <div className="flex justify-between items-center text-xl font-bold pt-4 border-t-2">
                  <span>Total Amount:</span>
                  <span className="text-primary text-2xl">
                    ${disease.plans.find((p) => p.duration === selectedPlan)?.price}
                  </span>
                </div>
                <Button className="w-full" size="lg" onClick={handleProceedToPayment}>
                  Proceed to Payment
                </Button>
              </CardContent>
            </Card>
          )}
        </div>
      </main>
    </div>
  );
};

export default Plans;
